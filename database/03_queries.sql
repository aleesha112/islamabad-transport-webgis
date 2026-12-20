-- =====================================================================
-- 03_queries.sql
-- Reference spatial queries. Run them one by one in pgAdmin (Query Tool).
-- The Flask API will use the same SQL later.
-- Sample point used below: lon 73.0594, lat 33.7117 (central Islamabad).
-- =====================================================================

-- Q1: Nearest 5 stops to a point.
-- Step 1 uses the GiST index (KNN operator <->) to pick 20 candidates quickly.
-- Step 2 re-ranks them by the true distance in metres (ST_Distance on geography).
WITH candidates AS (
    SELECT s.id, s.name, s.category,
           ST_Distance(s.geom::geography,
                       ST_SetSRID(ST_MakePoint(73.0594, 33.7117), 4326)::geography) AS distance_m
    FROM stops s
    WHERE s.in_study_area
    ORDER BY s.geom <-> ST_SetSRID(ST_MakePoint(73.0594, 33.7117), 4326)
    LIMIT 20
)
SELECT id, name, category, ROUND(distance_m::numeric) AS distance_m
FROM candidates
ORDER BY distance_m
LIMIT 5;

-- Q2: All stops within 500 m of the sample point (ST_DWithin on geography)
SELECT s.id, s.name, s.category
FROM stops s
WHERE s.in_study_area
  AND ST_DWithin(s.geom::geography,
                 ST_SetSRID(ST_MakePoint(73.0594, 33.7117), 4326)::geography, 500)
ORDER BY s.name;

-- Q3: Number of bus stops within 500 m of each Metrobus station
SELECT m.name AS metro_station,
       COUNT(b.id) AS bus_stops_within_500m
FROM stops m
LEFT JOIN stops b
       ON b.category = 'bus_stop'
      AND ST_DWithin(m.geom::geography, b.geom::geography, 500)
WHERE m.category = 'metro_station' AND m.in_study_area
GROUP BY m.id, m.name
ORDER BY bus_stops_within_500m DESC;

-- Q4: Stops and stop density per sector (view built on ST_Intersects)
SELECT id, name, area_km2, stops_count, metro_stations, bus_stops, stops_per_km2
FROM sector_summary
ORDER BY stops_count DESC;

-- Q5: Routes that pass through a given sector (ST_Intersects between line and polygon)
SELECT DISTINCT r.route_code, r.route_name, r.route_type
FROM routes r
JOIN sectors sc ON ST_Intersects(r.geom, sc.geom)
WHERE sc.name = 'F-7/1'
ORDER BY r.route_code;

-- Q6: Underserved areas: grid cells whose nearest stop is more than 1 km away
SELECT id, nearest_stop_m, nearest_metro_m, stops_500m
FROM grid_accessibility
WHERE nearest_stop_m > 1000
ORDER BY nearest_stop_m DESC;

-- Q7: Route length inside the Islamabad boundary (ST_Intersection + ST_Length)
SELECT route_code, route_name, route_type, total_km, inside_boundary_km
FROM route_lengths
ORDER BY route_code;

-- Q8: Stops served by each route (result of the 50 m spatial join)
SELECT r.route_code, r.route_name, COUNT(rs.stop_id) AS stops_served
FROM routes r
LEFT JOIN route_stops rs ON rs.route_id = r.id
GROUP BY r.id, r.route_code, r.route_name
ORDER BY r.route_code;

-- Q9: Stops that fall outside the study area (kept in the table but hidden from the map)
SELECT id, name, category
FROM stops
WHERE NOT in_study_area
ORDER BY name;
