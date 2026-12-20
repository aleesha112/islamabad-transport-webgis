-- =====================================================================
-- 01_schema.sql
-- Schema for the Islamabad Public Transport and Mobility Web GIS.
-- All geometries are stored in EPSG:4326 (WGS84 lon/lat).
-- This file can be re-run safely: it drops and recreates every object.
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS postgis;

-- Drop in dependency order so the script is repeatable
DROP VIEW IF EXISTS sector_summary, grid_accessibility, route_lengths CASCADE;
DROP TABLE IF EXISTS route_stops, grid_cells, stops, routes, sectors, study_boundary CASCADE;

-- ---------------------------------------------------------------------
-- Islamabad Capital Territory boundary (a single polygon)
-- ---------------------------------------------------------------------
CREATE TABLE study_boundary (
    id   SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    geom geometry(MultiPolygon, 4326) NOT NULL
);

-- ---------------------------------------------------------------------
-- Sector polygons (F-6, G-10/1 ...). Incomplete in OSM, so more can be
-- added later without changing the schema.
-- ---------------------------------------------------------------------
CREATE TABLE sectors (
    id     SERIAL PRIMARY KEY,
    name   TEXT NOT NULL,
    osm_id BIGINT,
    geom   geometry(MultiPolygon, 4326) NOT NULL
);

-- ---------------------------------------------------------------------
-- Stops: metro stations, bus stops, bus terminals and railway stations
-- ---------------------------------------------------------------------
CREATE TABLE stops (
    id             INTEGER PRIMARY KEY,
    name           TEXT NOT NULL,
    category       TEXT NOT NULL
                   CHECK (category IN ('metro_station', 'bus_stop', 'bus_terminal', 'railway_station')),
    platform_count SMALLINT NOT NULL DEFAULT 1,
    source         TEXT,
    name_original  TEXT,
    in_study_area  BOOLEAN NOT NULL DEFAULT FALSE,   -- filled in 02_post_import.sql
    sector_id      INTEGER REFERENCES sectors (id) ON DELETE SET NULL,
    geom           geometry(Point, 4326) NOT NULL
);

-- ---------------------------------------------------------------------
-- Routes: Metrobus lines and feeder routes (one row per direction)
-- ---------------------------------------------------------------------
CREATE TABLE routes (
    id            SERIAL PRIMARY KEY,
    route_code    TEXT NOT NULL,
    route_name    TEXT NOT NULL,
    route_type    TEXT NOT NULL CHECK (route_type IN ('Metrobus', 'Feeder', 'Other')),
    from_stop     TEXT,
    to_stop       TEXT,
    network       TEXT,
    name_original TEXT,
    osm_id        BIGINT,
    source        TEXT,
    geom          geometry(MultiLineString, 4326) NOT NULL
);

-- ---------------------------------------------------------------------
-- Which stops are served by which route (many-to-many).
-- Filled automatically with a spatial query in 02_post_import.sql.
-- ---------------------------------------------------------------------
CREATE TABLE route_stops (
    route_id   INTEGER NOT NULL REFERENCES routes (id) ON DELETE CASCADE,
    stop_id    INTEGER NOT NULL REFERENCES stops (id) ON DELETE CASCADE,
    distance_m REAL,
    PRIMARY KEY (route_id, stop_id)
);

-- ---------------------------------------------------------------------
-- 1 km x 1 km grid used for the accessibility analysis
-- ---------------------------------------------------------------------
CREATE TABLE grid_cells (
    id     SERIAL PRIMARY KEY,
    geom   geometry(Polygon, 4326) NOT NULL,
    center geometry(Point, 4326) NOT NULL
);

-- ---------------------------------------------------------------------
-- Spatial (GiST) indexes: needed for fast ST_Intersects / ST_DWithin / KNN
-- ---------------------------------------------------------------------
CREATE INDEX idx_boundary_geom ON study_boundary USING GIST (geom);
CREATE INDEX idx_sectors_geom  ON sectors        USING GIST (geom);
CREATE INDEX idx_stops_geom    ON stops          USING GIST (geom);
CREATE INDEX idx_routes_geom   ON routes         USING GIST (geom);
CREATE INDEX idx_grid_geom     ON grid_cells     USING GIST (geom);
CREATE INDEX idx_grid_center   ON grid_cells     USING GIST (center);

-- Regular indexes for common filters
CREATE INDEX idx_stops_category ON stops (category);
CREATE INDEX idx_stops_area     ON stops (in_study_area);
CREATE INDEX idx_stops_sector   ON stops (sector_id);