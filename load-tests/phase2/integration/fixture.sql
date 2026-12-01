-- Applied after the C fixture. Separate trips keep search results stable during writes.
INSERT INTO locations (name, province, address) VALUES
    ('Integration Search Origin', 'Benchmark Province', 'Origin address'),
    ('Integration Search Destination', 'Benchmark Province', 'Destination address');

INSERT INTO routes (origin_id, destination_id, estimated_duration_minutes, status)
SELECT origin.id, destination.id, 120, 'ACTIVE'
FROM locations AS origin CROSS JOIN locations AS destination
WHERE origin.name LIKE 'Integration Search %'
  AND destination.name LIKE 'Integration Search %' AND origin.id <> destination.id;

INSERT INTO trips (route_id, vehicle_id, departure_time, arrival_time, price, available_seats, status)
SELECT route.id, vehicle.id, departure.departure_time, departure.departure_time + INTERVAL '2 hours',
       150000, vehicle.seat_capacity, 'SCHEDULED'
FROM routes AS route
JOIN locations AS origin ON origin.id = route.origin_id
CROSS JOIN vehicles AS vehicle
CROSS JOIN LATERAL generate_series(
    1, CASE WHEN origin.name = 'Integration Search Origin' THEN 40 ELSE 246 END
) AS series(n)
CROSS JOIN LATERAL (VALUES (TIMESTAMP '2038-06-15 08:00:00' + (series.n / 2) * INTERVAL '1 minute'))
    AS departure(departure_time)
WHERE origin.name LIKE 'Integration Search %' AND vehicle.license_plate = 'BENCH-C-40';

INSERT INTO trips (route_id, vehicle_id, departure_time, arrival_time, price, available_seats, status)
SELECT route.id, vehicle.id, departure.departure_time, departure.departure_time + INTERVAL '2 hours',
       150000, vehicle.seat_capacity, 'SCHEDULED'
FROM routes AS route
JOIN locations AS origin ON origin.id = route.origin_id
CROSS JOIN vehicles AS vehicle
CROSS JOIN generate_series(1, 26000) AS series(n)
CROSS JOIN LATERAL (VALUES (TIMESTAMP '2037-01-01' + series.n * INTERVAL '17 minutes')) AS departure(departure_time)
WHERE origin.name LIKE 'Integration Search %' AND vehicle.license_plate = 'BENCH-C-40';
