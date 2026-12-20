from flask_sqlalchemy import SQLAlchemy
from geoalchemy2 import Geometry

db = SQLAlchemy()


class StudyBoundary(db.Model):
    """Islamabad Capital Territory boundary."""
    __tablename__ = "study_boundary"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.Text, nullable=False)
    geom = db.Column(Geometry("MULTIPOLYGON", srid=4326), nullable=False)


class Sector(db.Model):
    """Sector polygons (F-6, G-10/1 ...)."""
    __tablename__ = "sectors"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.Text, nullable=False)
    osm_id = db.Column(db.BigInteger)
    geom = db.Column(Geometry("MULTIPOLYGON", srid=4326), nullable=False)


class Stop(db.Model):
    """Metro stations, bus stops, bus terminals and railway stations."""
    __tablename__ = "stops"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.Text, nullable=False)
    category = db.Column(db.Text, nullable=False)
    platform_count = db.Column(db.SmallInteger, nullable=False, default=1)
    source = db.Column(db.Text)
    name_original = db.Column(db.Text)
    in_study_area = db.Column(db.Boolean, nullable=False, default=False)
    sector_id = db.Column(db.Integer, db.ForeignKey("sectors.id"))
    geom = db.Column(Geometry("POINT", srid=4326), nullable=False)


class Route(db.Model):
    """Metrobus lines and feeder routes (one row per direction)."""
    __tablename__ = "routes"
    id = db.Column(db.Integer, primary_key=True)
    route_code = db.Column(db.Text, nullable=False)
    route_name = db.Column(db.Text, nullable=False)
    route_type = db.Column(db.Text, nullable=False)
    from_stop = db.Column(db.Text)
    to_stop = db.Column(db.Text)
    network = db.Column(db.Text)
    source = db.Column(db.Text)
    geom = db.Column(Geometry("MULTILINESTRING", srid=4326), nullable=False)


class RouteStop(db.Model):
    """Many-to-many link between routes and the stops they serve."""
    __tablename__ = "route_stops"
    route_id = db.Column(db.Integer, db.ForeignKey("routes.id"), primary_key=True)
    stop_id = db.Column(db.Integer, db.ForeignKey("stops.id"), primary_key=True)
    distance_m = db.Column(db.Float)