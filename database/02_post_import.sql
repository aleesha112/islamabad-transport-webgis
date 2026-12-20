-- =====================================================================
-- 02_post_import.sql
-- Runs AFTER the data has been imported. Everything here is a spatial
-- query, so this file also demonstrates PostGIS analysis in the report.
-- =====================================================================

-- 1) Study area flag: a stop belongs to the study area if it is inside the
--    Islamabad boundary or within 1 km of it (keeps border stations such as
--    Faizabad). ST_DWithin on geography measures the distance in metres.
UPDATE stops s
SET in_study_area = EXISTS (
    SELECT 1
    FROM study_boundary b
    WHERE ST_DWithin(b.geom::geography, s.geom::geography, 1000)
);

-- 2) Assign each stop to the sector polygon that contains it (ST_Intersects).
--    Stops outside every known sector keep sector_id = NULL.
UPDATE stops s
SET sector_id = (
    SELECT sc.id
    FROM sectors sc
    WHERE ST_Intersects(sc.geom, s.geom)
    ORDER BY sc.id
    LIMIT 1
);

-- 3) Link stops to routes: a stop is served by a route if it lies within
--    50 m of the route line (ST_DWithin on geography, distance in metres).
TRUNCATE route_stops;
INSERT INTO route_stops (route_id, stop_id, distance_m)
SELECT r.id, s.id, ST_Distance(r.geom::geography, s.geom::geography)
FROM routes r
JOIN stops s
  ON ST_DWithin(r.geom::geography, s.geom::geography, 50)
WHERE s.in_study_area;

-- 4) Build the 1 km grid in UTM zone 43N (metres), keep only the cells that
--    touch the Islamabad boundary, then store them in lon/lat.
TRUNCATE grid_cells RESTART IDENTITY;
WITH b AS (
    SELECT ST_Transform(ST_Union(geom), 32643) AS g FROM study_boundary
),
ext AS (
    SELECT g,
           (floor(ST_XMin(g) / 1000) * 1000)::int AS x0,
           (ceil(ST_XMax(g)  / 1000) * 1000)::int AS x1,
           (floor(ST_YMin(g) / 1000) * 1000)::int AS y0,
           (ceil(ST_YMax(g)  / 1000) * 1000)::int AS y1
    FROM b
),
cells AS (
    SELECT ST_MakeEnvelope(x, y, x + 1000, y + 1000, 32643) AS geom, ext.g
    FROM ext,
         generate_series(ext.x0, ext.x1 - 1000, 1000) AS x,
         generate_series(ext.y0, ext.y1 - 1000, 1000) AS y
)
INSERT INTO grid_cells (geom, center)
SELECT ST_Transform(geom, 4326),
       ST_Transform(ST_Centroid(geom), 4326)
FROM cells
WHERE ST_Intersects(geom, g);

-- ---------------------------------------------------------------------
-- Views used by the API
-- ---------------------------------------------------------------------

-- Accessibility of every grid cell, measured from the cell centre
CREATE OR REPLACE VIEW grid_accessibility AS
SELECT
    c.id,
    c.geom,
    -- number of stops within 500 m
    (SELECT COUNT(*)
       FROM stops s
      WHERE s.in_study_area
        AND ST_DWithin(s.geom::geography, c.center::geography, 500)) AS stops_500m,
    -- distance in metres to the nearest stop (exact, measured on the geography type)
    (SELECT ROUND(MIN(ST_Distance(s.geom::geography, c.center::geography))::numeric)
       FROM stops s
      WHERE s.in_study_area) AS nearest_stop_m,
    -- distance in metres to the nearest Metrobus station
    (SELECT ROUND(MIN(ST_Distance(s.geom::geography, c.center::geography))::numeric)
       FROM stops s
      WHERE s.in_study_area AND s.category = 'metro_station') AS nearest_metro_m
FROM grid_cells c;

-- Summary per sector: area, number of stops and stop density
CREATE OR REPLACE VIEW sector_summary AS
SELECT
    sc.id,
    sc.name,
    ROUND((ST_Area(sc.geom::geography) / 1e6)::numeric, 3) AS area_km2,
    COUNT(st.id)                                            AS stops_count,
    COUNT(st.id) FILTER (WHERE st.category = 'metro_station') AS metro_stations,
    COUNT(st.id) FILTER (WHERE st.category = 'bus_stop')      AS bus_stops,
    ROUND((COUNT(st.id) / NULLIF(ST_Area(sc.geom::geography) / 1e6, 0))::numeric, 1) AS stops_per_km2,
    sc.geom
FROM sectors sc
LEFT JOIN stops st ON st.sector_id = sc.id
GROUP BY sc.id, sc.name, sc.geom;

-- Route length: full length and the part inside the Islamabad boundary
CREATE OR REPLACE VIEW route_lengths AS
SELECT
    r.id,
    r.route_code,
    r.route_name,
    r.route_type,
    ROUND((ST_Length(r.geom::geography) / 1000)::numeric, 2) AS total_km,
    ROUND((ST_Length(
        ST_CollectionExtract(ST_Intersection(r.geom, b.geom), 2)::geography
    ) / 1000)::numeric, 2) AS inside_boundary_km
FROM routes r
CROSS JOIN (SELECT ST_Union(geom) AS geom FROM study_boundary) b;
