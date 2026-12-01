"""Compare main and the integrated Phase 2 backend on identical PostgreSQL snapshots."""

import argparse
import base64
import os
import platform
import secrets
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from threading import Barrier, local
from time import perf_counter

import psycopg
import requests
from psycopg import sql
from psycopg.rows import dict_row


HERE = Path(__file__).resolve().parent
C_HARNESS = HERE.parent / "c"
sys.path.insert(0, str(C_HARNESS))
from benchmark import API, POOL, PRICE, backend, login, percentile, queries, sha256, sql_delta, utc, write_csv, write_json


SEARCH_DAY = "2038-06-15"
PAGE_SIZE = 20
WORKLOADS = ("search-full", "search-page", "create", "retry", "mixed")
REQUEST_FIELDS = ("operation", "intent", "attempt", "started_s", "finished_s", "duration_ms", "status",
                  "booking_id", "bytes", "error")
METRICS = ("p50_ms", "p95_ms", "p99_ms", "successful_rps", "mean_bytes", "sql_calls_per_booking",
           "relation_selects_per_booking", "replay_200", "duplicate_bookings", "extra_seats")
SUMMARY_FIELDS = ("trial", "users", "workload", "variant", "operation", "requests", "errors", "elapsed_s",
                  "bookings", "expected_bookings", "concurrent_pairs", "overlapping_pairs", "checked",
                  *METRICS)


def booking_jobs(prefix, trips, per_trip):
    return [{"intent": f"{prefix}-{i:04d}-{seat:02d}", "trip": trip["id"], "user": (i + seat) % 4}
            for i, trip in enumerate(trips) for seat in range(per_trip)]


def single_attempt(jobs):
    return [(("create", job, "first", False),) for job in jobs]


def retry_attempts(jobs):
    plans = []
    for i, job in enumerate(jobs):
        first = ("retry", job, "first", True)
        if i % 10 == 0:
            plans.append((first, ("retry", job, "sequential", True)))
        elif i % 10 == 1:
            shared = Barrier(2, timeout=90)
            plans.extend([((*first, shared),), (("retry", job, "concurrent", True, shared),)])
        else:
            plans.append((first,))
    return plans


def search_plan(i):
    return (("search-route" if i % 2 else "search-date", None, "", False),)


def plans_for(workload, trips, scale):
    if workload.startswith("search-"):
        return [search_plan(i) for i in range(200 * scale)], []
    if workload == "create":
        jobs = booking_jobs("create", trips[:5 * scale], 40)
        return single_attempt(jobs), jobs
    jobs = booking_jobs(workload, trips[:10 * scale], 20)
    plans = retry_attempts(jobs)
    if workload == "mixed":
        # Leave the barrier partners adjacent, even when search jobs are interleaved.
        plans = [item for i, plan in enumerate(plans) for item in (
            (plan,) if plan[0][2] == "concurrent" else (search_plan(i), search_plan(i + 1), plan))]
    return plans, jobs


def search_params(route, paged=False):
    params = {"departureDate": SEARCH_DAY, **(route or {})}
    return {**params, "page": 0, "size": PAGE_SIZE} if paged else params


def search_preflight(connection, route, variant):
    cases = {}
    for name, filters in (("date", {}), ("route", route)):
        ids = connection.execute("""
            SELECT t.id FROM trips t JOIN routes r ON r.id = t.route_id
            WHERE t.departure_time >= %s::date AND t.departure_time < %s::date + 1
              AND (%s OR (r.origin_id = %s AND r.destination_id = %s))
            ORDER BY t.departure_time, t.id
            """, (SEARCH_DAY, SEARCH_DAY, not filters, route["originId"], route["destinationId"])).fetchall()
        expected = [row["id"] for row in ids]
        response = requests.get(f"{API}/api/trips", params=search_params(filters), timeout=30)
        response.raise_for_status()
        raw = response.json()
        full = sorted(raw, key=lambda trip: (trip["departureTime"], trip["id"]))
        if len(expected) != (286 if name == "date" else 40) or [trip["id"] for trip in full] != expected:
            raise RuntimeError(f"{variant}: unexpected full search results for {name}")
        if variant == "ABC":
            page = requests.get(f"{API}/api/trips", params=search_params(filters, paged=True), timeout=30)
            page.raise_for_status()
            if raw != full or page.json() != full[:PAGE_SIZE]:
                raise RuntimeError(f"{variant}: unstable ordering or incorrect first page for {name}")
        cases[name] = full
    return cases


def run_load(plans, users, tokens, route, paged):
    worker = local()
    sessions = []

    def initialize():
        worker.session = requests.Session()
        worker.session.trust_env = False
        sessions.append(worker.session)

    def request(operation, job, attempt, send_key, gate=None):
        headers = {}
        options = {}
        if job:
            headers["Authorization"] = f"Bearer {tokens[job['user']]}"
            if send_key:
                headers["Idempotency-Key"] = job["intent"]
            options["json"] = {"tripId": job["trip"], "passengerName": job["intent"],
                               "passengerPhone": "0901234567", "quantity": 1}
        else:
            options["params"] = search_params(route if operation == "search-route" else None, paged)

        row = {"operation": operation, "intent": job["intent"] if job else "", "attempt": attempt,
               "booking_id": None, "status": 0, "bytes": 0, "error": ""}
        if gate:
            gate.wait()
        started = perf_counter()
        try:
            response = worker.session.request("POST" if job else "GET",
                                              f"{API}/api/{'bookings' if job else 'trips'}",
                                              headers=headers, timeout=(5, 60), **options)
        except requests.RequestException as error:
            finished = perf_counter()
            row["error"] = type(error).__name__
        else:
            finished = perf_counter()
            row.update(status=response.status_code, bytes=len(response.content))
            if response.status_code not in ((200, 201) if job else (200,)):
                row["error"] = response.text[:500] or f"HTTP {response.status_code}"
            elif job:
                try:
                    row["booking_id"] = response.json()["id"]
                    if not isinstance(row["booking_id"], int):
                        row["error"] = "Invalid booking id"
                except (KeyError, TypeError, ValueError):
                    row["error"] = "Missing booking id"
        row.update(started_s=started, finished_s=finished, duration_ms=(finished - started) * 1000)
        return row

    def execute(plan):
        return [request(*attempt) for attempt in plan]

    try:
        with ThreadPoolExecutor(max_workers=users, initializer=initialize) as pool:
            rows = [row for result in pool.map(execute, plans) for row in result]
    finally:
        for session in sessions:
            session.close()
    start = min(row["started_s"] for row in rows)
    elapsed = max(row["finished_s"] for row in rows) - start
    for row in rows:
        row["started_s"] -= start
        row["finished_s"] -= start
    return rows, elapsed


def reconcile(connection, variant, jobs, requests_log, trips):
    request_groups = defaultdict(list)
    for row in requests_log:
        if row["intent"]:
            request_groups[row["intent"]].append(row)
    trip_ids = sorted({job["trip"] for job in jobs})
    bookings = defaultdict(list)
    bookings_by_trip = Counter()
    if trip_ids:
        for row in connection.execute("""
            SELECT b.id, trip_id, passenger_name, quantity, unit_price, total_amount, b.status, u.email
            FROM bookings b JOIN users u ON u.id = b.user_id WHERE b.trip_id = ANY(%s)
            """, (trip_ids,)):
            bookings[row["passenger_name"]].append(row)
            bookings_by_trip[row["trip_id"]] += row["quantity"]
    expected_by_trip = Counter(job["trip"] for job in jobs)
    expected_bookings = concurrent_pairs = overlapping_pairs = 0
    issues = []
    for job in jobs:
        intent = job["intent"]
        responses = request_groups[intent]
        expected_count = len(responses) if variant == "main" else 1
        expected_bookings += expected_count
        db_rows = bookings[intent]
        expected_status = [201] * expected_count
        if variant == "ABC" and len(responses) == 2:
            expected_status = [200, 201]
        if (len(db_rows) != expected_count or sorted(row["status"] for row in responses) != expected_status
                or {row["booking_id"] for row in responses} != {row["id"] for row in db_rows}
                or any(row["trip_id"] != job["trip"] or row["quantity"] != 1 or row["status"] != "CONFIRMED"
                       or row["unit_price"] != PRICE or row["total_amount"] != PRICE
                       or row["email"] != f"phase2-c-{job['user'] + 1}@example.test" for row in db_rows)):
            issues.append(f"Booking or response does not match: {intent}")
        if any(row["attempt"] == "concurrent" for row in responses):
            concurrent_pairs += 1
            if max(row["started_s"] for row in responses) < min(row["finished_s"] for row in responses):
                overlapping_pairs += 1

    seats_before = {row["id"]: row["available_seats"] for row in trips}
    seats_used = 0
    if trip_ids:
        for row in connection.execute("SELECT id, available_seats FROM trips WHERE id = ANY(%s)", (trip_ids,)):
            deducted = seats_before[row["id"]] - row["available_seats"]
            seats_used += deducted
            if row["available_seats"] < 0 or deducted != bookings_by_trip[row["id"]]:
                issues.append(f"Seat count does not match: trip {row['id']}")
    count = sum(map(len, bookings.values()))
    if count != expected_bookings:
        issues.append(f"Expected {expected_bookings} bookings, found {count}")
    if concurrent_pairs and not overlapping_pairs:
        issues.append("No concurrent retry requests overlapped")
    return {"bookings": count, "expected_bookings": expected_bookings,
            "duplicate_bookings": count - len(jobs), "extra_seats": seats_used - sum(expected_by_trip.values()),
            "replay_200": sum(row["status"] == 200 for rows in request_groups.values() for row in rows),
            "concurrent_pairs": concurrent_pairs, "overlapping_pairs": overlapping_pairs, "issues": issues}


def trial(connection, app_user, variant, workload, users, scale, trips, warmup, route, output):
    tokens = login()
    paged = variant == "ABC" and workload in ("search-page", "mixed")
    create_warmup = single_attempt(booking_jobs("warmup", warmup, 10))
    retry_warmup = retry_attempts(booking_jobs("warmretry", warmup, 10))
    search_warmup = [search_plan(i) for i in range(120)]
    warmup_plans = {"search-full": search_warmup, "search-page": search_warmup, "create": create_warmup,
                   "retry": retry_warmup, "mixed": search_warmup + retry_warmup}
    warmed, _ = run_load(warmup_plans[workload], users, tokens, route, paged)
    write_csv(output / "warmup.csv", REQUEST_FIELDS, warmed)
    if any(row["error"] for row in warmed):
        raise RuntimeError(f"Warm-up failed: {output / 'warmup.csv'}")
    plans, jobs = plans_for(workload, trips, scale)
    before = queries(connection, app_user)
    rows, elapsed = run_load(plans, users, tokens, route, paged)
    statements = sql_delta(before, queries(connection, app_user))
    write_csv(output / "requests.csv", REQUEST_FIELDS, rows)
    write_csv(output / "sql.csv", ("queryid", "kind", "group", "tables", "query", "calls", "exec_ms", "rows"), statements)
    check = reconcile(connection, variant, jobs, rows, trips)
    if workload == "create":
        calls = Counter()
        for statement in statements:
            calls[statement["group"]] += statement["calls"]
        check["sql_calls_per_booking"] = sum(calls.values()) / len(jobs)
        check["relation_selects_per_booking"] = calls["relation_select"] / len(jobs)
        if variant == "ABC" and calls["relation_select"]:
            check["issues"].append("Integrated create path still ran relation SELECTs")
    if any(row["error"] for row in rows):
        check["issues"].append("At least one HTTP request failed")
    write_json(output / "checks.json", check)

    groups = defaultdict(list)
    for row in rows:
        groups[row["operation"]].append(row)
        if row["attempt"] in ("sequential", "concurrent"):
            groups[f"retry-{row['attempt']}"].append(row)
    groups["all"] = rows
    summary = []
    for operation, group in sorted(groups.items()):
        durations = [row["duration_ms"] for row in group if not row["error"]]
        summary.append({"operation": operation, "requests": len(group), "errors": len(group) - len(durations),
                        "elapsed_s": elapsed, "successful_rps": len(durations) / elapsed,
                        "p50_ms": percentile(durations, 50), "p95_ms": percentile(durations, 95),
                        "p99_ms": percentile(durations, 99), "mean_bytes": sum(row["bytes"] for row in group) / len(group),
                        "checked": not check["issues"], **(check if operation == "all" else {})})
    return summary, not check["issues"]


def compare(summary, output):
    samples = defaultdict(lambda: defaultdict(list))
    for row in summary:
        for metric in METRICS:
            if row.get(metric) is not None:
                key = (row["users"], row["workload"], row["operation"], metric)
                samples[key][row["variant"]].append(row[metric])
    fields = ("users", "workload", "operation", "metric", "trials", "main_median", "main_min", "main_max",
              "abc_median", "abc_min", "abc_max", "change_pct")
    rows = []
    for (users, workload, operation, metric), variants in sorted(samples.items()):
        main, abc = variants["main"], variants["ABC"]
        if not main or len(main) != len(abc):
            continue
        before, after = median(main), median(abc)
        rows.append(dict(zip(fields, (users, workload, operation, metric, len(main), before, min(main), max(main),
                                      after, min(abc), max(abc), (after / before - 1) * 100 if before else None))))
    write_csv(output / "comparison.csv", fields, rows)


def create_fixture(connection):
    connection.execute("CREATE EXTENSION pg_stat_statements")
    connection.execute((C_HARNESS / "fixture.sql").read_text(encoding="utf-8"))
    connection.execute((HERE / "fixture.sql").read_text(encoding="utf-8"))
    connection.execute("VACUUM ANALYZE")
    trips = connection.execute("""
        SELECT t.id, t.available_seats FROM trips t JOIN vehicles v ON v.id = t.vehicle_id
        WHERE v.license_plate = 'BENCH-C-40' AND t.departure_time >= TIMESTAMP '2036-01-01'
          AND t.departure_time < TIMESTAMP '2037-01-01' ORDER BY t.departure_time, t.id
        """).fetchall()
    route = connection.execute("""
        SELECT r.origin_id AS "originId", r.destination_id AS "destinationId"
        FROM routes r JOIN locations o ON o.id = r.origin_id WHERE o.name = 'Integration Search Origin'
        """).fetchone()
    if len(trips) != 110 or any(row["available_seats"] != 40 for row in trips) or not route:
        raise RuntimeError("Invalid integration fixture")
    return trips[:100], trips[100:], route


def verify_migrations(connection, variant):
    versions = connection.execute("""
        SELECT max(version::int) AS version FROM flyway_schema_history WHERE success AND version IS NOT NULL
        """).fetchone()
    if versions["version"] != {"main": 16, "ABC": 18}[variant]:
        raise RuntimeError(f"Unexpected Flyway version for {variant}: {versions['version']}")


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    session = secrets.token_hex(4)
    base, db, app_user = (f"busb_abc_{purpose}_{session}" for purpose in ("base", "run", "app"))
    password = secrets.token_urlsafe(30)

    def connect(database="postgres"):
        return psycopg.connect(host="127.0.0.1", port=args.pg_port, dbname=database, user="postgres",
                               password=os.environ["PHASE2_PG_PASSWORD"], autocommit=True, row_factory=dict_row)

    environment = {key: value for key, value in os.environ.items() if key != "PHASE2_PG_PASSWORD"}
    environment.update(SPRING_PROFILES_ACTIVE="dev", SERVER_PORT="8085", SERVER_ADDRESS="127.0.0.1",
                       SPRING_DATASOURCE_HIKARI_MAXIMUM_POOL_SIZE=str(POOL), BOOTSTRAP_SUPER_ADMIN_ENABLED="false",
                       SPRING_JPA_SHOW_SQL="false", JWT_SECRET=base64.b64encode(secrets.token_bytes(32)).decode(),
                       EMAIL_OTP_SECRET=base64.b64encode(secrets.token_bytes(32)).decode())
    artifacts = {"main": (args.main_jar, args.main_sha), "ABC": (args.abc_jar, args.abc_sha)}
    manifest = {"started_utc": utc(), "platform": platform.platform(), "logical_cpus": os.cpu_count(),
                "java": subprocess.run([str(args.java), "-version"], capture_output=True, text=True, check=True).stderr.strip(),
                "users": args.users, "repetitions": args.repetitions, "scale": args.scale, "workloads": args.workloads,
                "pool": POOL, "page_size": PAGE_SIZE, "search_day": SEARCH_DAY,
                "artifacts": {name: {"commit": commit, "jar_sha256": sha256(jar)}
                              for name, (jar, commit) in artifacts.items()},
                "script_sha256": {str(path.relative_to(HERE.parent)): sha256(path) for path in (
                    HERE / "compare.py", HERE / "fixture.sql", C_HARNESS / "benchmark.py", C_HARNESS / "fixture.sql")}}
    if args.main_sha == args.abc_sha or manifest["artifacts"]["main"]["jar_sha256"] == manifest["artifacts"]["ABC"]["jar_sha256"]:
        raise RuntimeError("Expected distinct main and ABC builds")
    summary = []
    with connect() as admin:
        manifest["postgresql"] = admin.execute("SELECT version() AS version").fetchone()["version"]
        write_json(args.output / "manifest.json", manifest)
        admin.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(app_user), sql.Literal(password)))
        try:
            admin.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(sql.Identifier(base), sql.Identifier(app_user)))
            with backend(args, args.main_jar, base, app_user, password, args.output / "snapshot.log", environment):
                pass
            with connect(base) as connection:
                verify_migrations(connection, "main")
                trips, warmup, route = create_fixture(connection)
            preflight = {}
            for repetition in range(1, args.repetitions + 1):
                order = ("main", "ABC") if repetition % 2 else ("ABC", "main")
                for users in args.users:
                    for workload in args.workloads:
                        for variant in order:
                            output = args.output / f"{repetition:02d}_u{users}_{workload}_{variant}"
                            output.mkdir()
                            print(output.name, flush=True)
                            admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {} OWNER {}").format(
                                sql.Identifier(db), sql.Identifier(base), sql.Identifier(app_user)))
                            try:
                                with backend(args, artifacts[variant][0], db, app_user, password,
                                             output / "backend.log", environment), connect(db) as connection:
                                    verify_migrations(connection, variant)
                                    if variant not in preflight:
                                        preflight[variant] = search_preflight(connection, route, variant)
                                        write_json(args.output / f"search-{variant}.json", preflight[variant])
                                        if len(preflight) == 2 and preflight["main"] != preflight["ABC"]:
                                            raise RuntimeError("Main and ABC search JSON differ")
                                    rows, checked = trial(connection, app_user, variant, workload, users, args.scale,
                                                          trips, warmup, route, output)
                            finally:
                                admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(db)))
                            summary.extend({**row, "trial": repetition, "users": users, "workload": workload,
                                            "variant": variant} for row in rows)
                            write_csv(args.output / "summary.csv", SUMMARY_FIELDS, summary)
                            if not checked:
                                raise RuntimeError(f"Reconciliation failed: {output / 'checks.json'}")
        finally:
            admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(base)))
            admin.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(app_user)))
    compare(summary, args.output)
    write_json(args.output / "manifest.json", {**manifest, "completed_utc": utc()})


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("java", "main-jar", "abc-jar", "output"):
        parser.add_argument(f"--{name}", type=lambda path: Path(path).resolve(), required=True)
    for name in ("main-sha", "abc-sha"):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--pg-port", type=int, required=True)
    parser.add_argument("--users", type=lambda value: [int(item) for item in value.split(",")], default=[10, 20])
    parser.add_argument("--workloads", nargs="+", choices=WORKLOADS, default=WORKLOADS)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--scale", type=int, choices=range(1, 11), default=5)
    args = parser.parse_args()
    if any(users < 2 for users in args.users) or args.repetitions < 1:
        parser.error("Use at least two workers for concurrent retries and at least one repetition")
    return args


if __name__ == "__main__":
    run(parse_args())
