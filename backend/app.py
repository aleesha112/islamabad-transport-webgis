import json
import sys
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from geoalchemy2 import Geography
from sqlalchemy import cast, func, text

# Make "python backend/app.py" work from the project root
sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import Config  # noqa: E402
from models import Route, RouteStop, Sector, Stop, StudyBoundary, db  # noqa: E402

CATEGORIES = ("metro_station", "bus_stop", "bus_terminal", "railway_station")

app = Flask(__name__, static_folder=Config.FRONTEND_DIR, static_url_path="")
app.config.from_object(Config)
db.init_app(app)

# Stats and the accessibility grid never change while the server runs, so cache them
_grid_cache = {}


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------
def feature(geometry_json, properties):
    """Build one GeoJSON Feature from a geometry string and a dict of properties."""
    return {"type": "Feature", "geometry": json.loads(geometry_json), "properties": properties}


def collection(features):
    return {"type": "FeatureCollection", "features": features}


def point_from_args():
    """Read lat/lon (and optional limit/radius) from the query string."""
    try:
        lat = float(request.args["lat"])
        lon = float(request.args["lon"])
    except (KeyError, ValueError):
        return None
    return lat, lon


def make_point(lat, lon):
    return func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326)


def only_inside(query):
    """If ?clip=1 is sent, keep only stops that lie inside the Islamabad boundary.

    Spatial query: ST_Intersects(stop point, boundary polygon).
    Without it, stops up to 1 km outside the boundary are also shown.
    """
    if request.args.get("clip") == "1":
        boundary_union = db.session.query(func.ST_Union(StudyBoundary.geom)).scalar_subquery()
        query = query.filter(func.ST_Intersects(Stop.geom, boundary_union))
    return query


def stop_properties(row):
    return {
        "id": row.id,
        "name": row.name,
        "category": row.category,
        "platform_count": row.platform_count,
        "sector_id": row.sector_id,
    }


# ---------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------
@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


# ---------------------------------------------------------------------
# API: general
# ---------------------------------------------------------------------
@app.route("/api/health")
def health():
    """Quick check that the server can talk to PostGIS."""
    version = db.session.execute(text("SELECT PostGIS_Version()")).scalar()
    return jsonify({"status": "ok", "postgis": version})


@app.route("/api/stats")
def stats():
    """Headline numbers computed from the database (used on the landing page)."""
    if "stats" in _grid_cache:
        return jsonify(_grid_cache["stats"])
    by_category = dict(
        db.session.query(Stop.category, func.count(Stop.id))
        .filter(Stop.in_study_area.is_(True))
        .group_by(Stop.category)
        .all()
    )
    area_km2 = db.session.query(
        func.sum(func.ST_Area(cast(StudyBoundary.geom, Geography))) / 1e6
    ).scalar()
    grid = db.session.execute(text("""
        SELECT COUNT(*) AS cells,
               COUNT(*) FILTER (WHERE stops_500m > 0)      AS covered_500m,
               COUNT(*) FILTER (WHERE nearest_stop_m > 1000) AS underserved
        FROM grid_accessibility
    """)).mappings().one()
    cells = grid["cells"] or 0
    result = {
        "stops_total": sum(by_category.values()),
        "stops_by_category": {c: by_category.get(c, 0) for c in CATEGORIES},
        "routes": db.session.query(func.count(func.distinct(Route.route_code))).scalar(),
        "sectors": db.session.query(func.count(Sector.id)).scalar(),
        "area_km2": round(float(area_km2 or 0), 1),
        "grid_cells": cells,
        "underserved_cells": grid["underserved"],
        "coverage_500m_pct": round(100 * grid["covered_500m"] / cells, 1) if cells else 0,
    }
    _grid_cache["stats"] = result
    return jsonify(result)


@app.route("/api/boundary")
def boundary():
    """Islamabad boundary, lightly simplified to keep the response small."""
    geom = func.ST_AsGeoJSON(func.ST_SimplifyPreserveTopology(StudyBoundary.geom, 0.0005), 5)
    rows = db.session.query(StudyBoundary.name, geom).all()
    return jsonify(collection([feature(g, {"name": n}) for n, g in rows]))


# ---------------------------------------------------------------------
# API: stops
# ---------------------------------------------------------------------
@app.route("/api/stops")
def stops():
    """All stops in the study area. Optional filters: category, sector_id, q (name search)."""
    q = db.session.query(
        Stop.id, Stop.name, Stop.category, Stop.platform_count, Stop.sector_id,
        func.ST_AsGeoJSON(Stop.geom, 6).label("gj"),
    ).filter(Stop.in_study_area.is_(True))

    q = only_inside(q)
    category = request.args.get("category")
    if category:
        q = q.filter(Stop.category.in_(category.split(",")))
    if request.args.get("sector_id"):
        q = q.filter(Stop.sector_id == int(request.args["sector_id"]))
    if request.args.get("q"):
        q = q.filter(Stop.name.ilike(f"%{request.args['q']}%"))

    rows = q.order_by(Stop.name).all()
    return jsonify(collection([feature(r.gj, stop_properties(r)) for r in rows]))


@app.route("/api/stops/<int:stop_id>")
def stop_detail(stop_id):
    """One stop with its sector and the routes that serve it."""
    stop = db.session.get(Stop, stop_id)
    if stop is None:
        return jsonify({"error": "stop not found"}), 404

    sector = db.session.get(Sector, stop.sector_id) if stop.sector_id else None
    routes = (
        db.session.query(Route.id, Route.route_code, Route.route_name, Route.route_type)
        .join(RouteStop, RouteStop.route_id == Route.id)
        .filter(RouteStop.stop_id == stop_id)
        .order_by(Route.route_code)
        .all()
    )
    gj = db.session.query(func.ST_AsGeoJSON(Stop.geom, 6)).filter(Stop.id == stop_id).scalar()
    props = {
        "id": stop.id, "name": stop.name, "category": stop.category,
        "platform_count": stop.platform_count, "source": stop.source,
        "sector": sector.name if sector else None,
        "routes": [{"id": r.id, "code": r.route_code, "name": r.route_name, "type": r.route_type}
                   for r in routes],
    }
    return jsonify(feature(gj, props))


@app.route("/api/search")
def search():
    """Stop name search for the search box (max 10 results)."""
    term = (request.args.get("q") or "").strip()
    if len(term) < 2:
        return jsonify([])
    q = (
        db.session.query(Stop.id, Stop.name, Stop.category,
                         func.ST_Y(Stop.geom).label("lat"), func.ST_X(Stop.geom).label("lon"))
        .filter(Stop.in_study_area.is_(True), Stop.name.ilike(f"%{term}%"))
    )
    rows = only_inside(q).order_by(Stop.name).limit(10).all()
    return jsonify([{"id": r.id, "name": r.name, "category": r.category,
                     "lat": r.lat, "lon": r.lon} for r in rows])


# ---------------------------------------------------------------------
# API: spatial queries
# ---------------------------------------------------------------------
@app.route("/api/nearest")
def nearest():
    """Spatial query 1: the N nearest stops to a point (KNN index + ST_Distance)."""
    p = point_from_args()
    if p is None:
        return jsonify({"error": "lat and lon are required"}), 400
    lat, lon = p
    limit = min(int(request.args.get("limit", 5)), 20)
    pt = make_point(lat, lon)
    dist = func.ST_Distance(cast(Stop.geom, Geography), cast(pt, Geography))

    q = db.session.query(
        Stop.id, Stop.name, Stop.category, Stop.platform_count, Stop.sector_id,
        func.ST_AsGeoJSON(Stop.geom, 6).label("gj"), dist.label("distance_m"),
    ).filter(Stop.in_study_area.is_(True))
    q = only_inside(q)
    if request.args.get("category"):
        q = q.filter(Stop.category == request.args["category"])

    # Step 1: the GiST index (KNN operator <->) quickly picks a pool of candidates.
    # The operator ranks by degrees, which is only approximately metres, so
    # step 2 re-ranks the pool by the true distance in metres (geography).
    pool = q.order_by(Stop.geom.op("<->")(pt)).limit(max(limit * 4, 20)).subquery()
    rows = db.session.query(pool).order_by(pool.c.distance_m).limit(limit).all()

    feats = []
    for r in rows:
        props = stop_properties(r)
        props["distance_m"] = round(r.distance_m)
        feats.append(feature(r.gj, props))
    return jsonify(collection(feats))


@app.route("/api/within")
def within():
    """Spatial query 2: every stop within a radius of a point (ST_DWithin on geography)."""
    p = point_from_args()
    if p is None:
        return jsonify({"error": "lat and lon are required"}), 400
    lat, lon = p
    radius = min(float(request.args.get("radius", 500)), 5000)
    pt = make_point(lat, lon)
    dist = func.ST_Distance(cast(Stop.geom, Geography), cast(pt, Geography))

    q = (
        db.session.query(
            Stop.id, Stop.name, Stop.category, Stop.platform_count, Stop.sector_id,
            func.ST_AsGeoJSON(Stop.geom, 6).label("gj"), dist.label("distance_m"),
        )
        .filter(Stop.in_study_area.is_(True),
                func.ST_DWithin(cast(Stop.geom, Geography), cast(pt, Geography), radius))
    )
    rows = only_inside(q).order_by(dist).all()
    feats = []
    for r in rows:
        props = stop_properties(r)
        props["distance_m"] = round(r.distance_m)
        feats.append(feature(r.gj, props))
    return jsonify({"radius_m": radius, "count": len(feats), **collection(feats)})


# ---------------------------------------------------------------------
# API: routes
# ---------------------------------------------------------------------
@app.route("/api/routes")
def routes():
    """Route lines. ?clip=1 cuts them to the Islamabad boundary (ST_Intersection)."""
    if request.args.get("clip") == "1":
        boundary_union = db.session.query(func.ST_Union(StudyBoundary.geom)).scalar_subquery()
        geom = func.ST_AsGeoJSON(
            func.ST_CollectionExtract(func.ST_Intersection(Route.geom, boundary_union), 2), 6)
    else:
        geom = func.ST_AsGeoJSON(Route.geom, 6)

    stops_count = (
        db.session.query(func.count(RouteStop.stop_id))
        .filter(RouteStop.route_id == Route.id)
        .correlate(Route)
        .scalar_subquery()
    )
    rows = db.session.query(
        Route.id, Route.route_code, Route.route_name, Route.route_type,
        Route.from_stop, Route.to_stop, geom.label("gj"), stops_count.label("stops_count"),
    ).order_by(Route.route_code, Route.id).all()

    feats = []
    for r in rows:
        if not r.gj:
            continue
        feats.append(feature(r.gj, {
            "id": r.id, "code": r.route_code, "name": r.route_name, "type": r.route_type,
            "from": r.from_stop, "to": r.to_stop, "stops_count": r.stops_count,
        }))
    return jsonify(collection(feats))


@app.route("/api/routes/<int:route_id>/stops")
def route_stops(route_id):
    """Stops served by one route, nearest-to-line information included."""
    rows = (
        db.session.query(
            Stop.id, Stop.name, Stop.category, Stop.platform_count, Stop.sector_id,
            func.ST_AsGeoJSON(Stop.geom, 6).label("gj"), RouteStop.distance_m,
        )
        .join(RouteStop, RouteStop.stop_id == Stop.id)
        .filter(RouteStop.route_id == route_id)
        .order_by(Stop.name)
        .all()
    )
    feats = []
    for r in rows:
        props = stop_properties(r)
        props["distance_to_route_m"] = round(r.distance_m or 0)
        feats.append(feature(r.gj, props))
    return jsonify(collection(feats))


# ---------------------------------------------------------------------
# API: sectors and accessibility
# ---------------------------------------------------------------------
@app.route("/api/sectors")
def sectors():
    """Sector polygons with stop counts and density (from the sector_summary view)."""
    rows = db.session.execute(text("""
        SELECT id, name, area_km2, stops_count, metro_stations, bus_stops, stops_per_km2,
               ST_AsGeoJSON(geom, 6) AS gj
        FROM sector_summary
        ORDER BY name
    """)).mappings().all()
    feats = [feature(r["gj"], {
        "id": r["id"], "name": r["name"], "area_km2": float(r["area_km2"] or 0),
        "stops_count": r["stops_count"], "metro_stations": r["metro_stations"],
        "bus_stops": r["bus_stops"],
        "stops_per_km2": float(r["stops_per_km2"]) if r["stops_per_km2"] is not None else None,
    }) for r in rows]
    return jsonify(collection(feats))


def access_class(nearest_m):
    """Turn the distance to the nearest stop into a label used for the map colours."""
    if nearest_m is None:
        return "none"
    if nearest_m <= 300:
        return "excellent"
    if nearest_m <= 500:
        return "good"
    if nearest_m <= 1000:
        return "moderate"
    return "poor"


@app.route("/api/accessibility")
def accessibility():
    """1 km grid with distance to the nearest stop and Metrobus station (cached)."""
    if "grid" not in _grid_cache:
        rows = db.session.execute(text("""
            SELECT id, stops_500m, nearest_stop_m, nearest_metro_m, ST_AsGeoJSON(geom, 5) AS gj
            FROM grid_accessibility
        """)).mappings().all()
        feats = []
        for r in rows:
            nearest = float(r["nearest_stop_m"]) if r["nearest_stop_m"] is not None else None
            metro = float(r["nearest_metro_m"]) if r["nearest_metro_m"] is not None else None
            feats.append(feature(r["gj"], {
                "id": r["id"], "stops_500m": r["stops_500m"], "nearest_stop_m": nearest,
                "nearest_metro_m": metro, "class": access_class(nearest),
            }))
        _grid_cache["grid"] = collection(feats)
    return jsonify(_grid_cache["grid"])


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
