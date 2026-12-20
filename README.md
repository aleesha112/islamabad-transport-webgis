# Islamabad Mobility Atlas

Web GIS for Islamabad's public transport: Metrobus stations, feeder routes and bus stops, with live PostGIS spatial queries.

**Course:** Web GIS Applications (MET418), BS Remote Sensing and GIS, COMSATS University Islamabad
**Group 6:** Muqadas Nadeem, Alesha Afzal, Laiba Pervaiz

## Features
- Interactive map with layer control, popups and stop search
- Routes and the stops they serve
- Nearby stops: nearest 5, or everything inside a radius
- Filters: stop categories, clip routes and stops to the Islamabad boundary
- Accessibility grid (1 km) showing the distance to the nearest stop

## Spatial queries (PostGIS)
| Query | Used for |
|---|---|
| `ST_Distance` + KNN (`<->`) | Nearest stops to a clicked point |
| `ST_DWithin` | Stops within a chosen radius; stops that serve a route |
| `ST_Intersects` | Hide stops outside Islamabad; assign stops to sectors |
| `ST_Intersection` | Clip routes to the Islamabad boundary |

## Tech stack
PostgreSQL + PostGIS, Flask + GeoAlchemy2 (REST API), Leaflet, HTML5, CSS3, JavaScript.

## Run locally
1. Create the database `islamabad_transport` and copy `.env.example` to `.env` (add your password).
2. Install and import:
   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r backend/requirements.txt pandas
   python scripts/run_sql.py database/01_schema.sql
   python scripts/import_data.py
   python scripts/run_sql.py database/02_post_import.sql
   ```
3. Start the server: `python backend/app.py`, then open http://127.0.0.1:5000

## Folder structure
```
backend/    Flask REST API (app.py, models.py, config.py)
frontend/   index.html, css/, js/, assets/
database/   01_schema.sql, 02_post_import.sql, 03_queries.sql
data/       raw, manual and clean data (GeoJSON, CSV, KML)
scripts/    data cleaning and import scripts
```

Map data © OpenStreetMap contributors.
