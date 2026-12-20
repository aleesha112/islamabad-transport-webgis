import getpass
import json
import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import dotenv_values, load_dotenv

BASE = Path(__file__).resolve().parent.parent
CLEAN = BASE / "data" / "clean"
RAW = BASE / "data" / "raw"

# Read the database settings from the .env file in the project root
ENV_FILE = BASE / ".env"
# override=True makes the .env value win over any old system environment variable
load_dotenv(ENV_FILE, override=True)

DB_PARAMS = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": os.getenv("DB_PORT", "5432"),
    "dbname": os.getenv("DB_NAME", "islamabad_transport"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", ""),
}


def check_env():
    """Show what was read from .env and ask for the password if it is missing."""
    print(f".env path  : {ENV_FILE}")
    print(f".env exists: {ENV_FILE.exists()}")
    if ENV_FILE.exists():
        found = dotenv_values(ENV_FILE)
        print("Keys found in .env (value length in brackets, passwords are never printed):")
        if not found:
            print("   (none - the file is empty, not saved, or every line is a comment)")
        for key, value in found.items():
            print(f"   {key!r}: {len(value) if value else value}")

    # If .env gave no usable password, ask for it in the terminal (typing is hidden)
    if not DB_PARAMS["password"] or DB_PARAMS["password"] == "YOUR_POSTGRES_PASSWORD":
        print("\nNo usable DB_PASSWORD was found in .env.")
        DB_PARAMS["password"] = getpass.getpass("Type your PostgreSQL password (hidden) and press Enter: ")
    if not DB_PARAMS["password"]:
        raise SystemExit("ERROR: no password was given.")

    print(f"\nConnecting as user '{DB_PARAMS['user']}' to database '{DB_PARAMS['dbname']}' "
          f"on {DB_PARAMS['host']}:{DB_PARAMS['port']} (password length: {len(DB_PARAMS['password'])})")


def read_geojson(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["features"]


def import_boundary(conn):
    features = read_geojson(CLEAN / "islamabad_boundary.geojson")
    for ft in features:
        conn.execute(
            "INSERT INTO study_boundary (name, geom) VALUES (%s, "
            "ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(%s::text), 4326)))",
            (ft["properties"].get("name", "Islamabad boundary"), json.dumps(ft["geometry"])),
        )
    print(f"Imported boundary: {len(features)} feature(s)")


def import_sectors(conn):
    path = RAW / "sectors_osm.geojson"
    if not path.exists():
        print("No sectors file found, skipping sectors")
        return
    count = 0
    for ft in read_geojson(path):
        props = ft.get("properties", {})
        name = props.get("tags", {}).get("name")
        if not name or not ft.get("geometry"):
            continue
        conn.execute(
            "INSERT INTO sectors (name, osm_id, geom) VALUES (%s, %s, "
            "ST_Multi(ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%s::text), 4326))))",
            (name.replace("Sector ", "").strip(), props.get("id"), json.dumps(ft["geometry"])),
        )
        count += 1
    print(f"Imported sectors: {count}")


def import_stops(conn):
    df = pd.read_csv(CLEAN / "transport_points.csv")
    for r in df.itertuples():
        conn.execute(
            "INSERT INTO stops (id, name, category, platform_count, source, name_original, geom) "
            "VALUES (%s, %s, %s, %s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326))",
            (int(r.id), r.name, r.category, int(r.platform_count), r.source,
             r.name_original, float(r.lon), float(r.lat)),
        )
    print(f"Imported stops: {len(df)}")


def import_routes(conn):
    total = 0
    for fname in ["bus_routes.geojson", "bus_routes_generated.geojson"]:
        path = CLEAN / fname
        if not path.exists():
            print(f"{fname} not found, skipping")
            continue
        for ft in read_geojson(path):
            p = ft["properties"]
            conn.execute(
                "INSERT INTO routes (route_code, route_name, route_type, from_stop, to_stop, "
                "network, name_original, osm_id, source, geom) VALUES "
                "(%s, %s, %s, %s, %s, %s, %s, %s, %s, "
                "ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(%s::text), 4326)))",
                (p["route_code"], p["route_name"], p["route_type"], p.get("from_stop"),
                 p.get("to_stop"), p.get("network"), p.get("name_original"), p.get("osm_id"),
                 p.get("source"), json.dumps(ft["geometry"])),
            )
            total += 1
    print(f"Imported routes: {total}")


def print_summary(conn):
    print("\n--- Row counts ---")
    for table in ["study_boundary", "sectors", "stops", "routes"]:
        n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"{table:<16}{n}")
    print("\nStops by category:")
    for cat, n in conn.execute(
        "SELECT category, COUNT(*) FROM stops GROUP BY category ORDER BY category"
    ).fetchall():
        print(f"  {cat:<16}{n}")


def connect():
    """Online database (DATABASE_URL, e.g. Neon) or the local one from .env."""
    url = os.getenv("DATABASE_URL")
    if url:
        print("Using DATABASE_URL (online database)")
        return psycopg.connect(url, autocommit=True)
    check_env()
    # Passing the settings as keyword arguments also works for passwords with spaces or symbols
    return psycopg.connect(**DB_PARAMS, autocommit=True)


def main():
    with connect() as conn:
        # Empty the tables first so the import can be repeated safely
        conn.execute(
            "TRUNCATE route_stops, grid_cells, stops, routes, sectors, study_boundary "
            "RESTART IDENTITY CASCADE"
        )
        import_boundary(conn)
        import_sectors(conn)
        import_stops(conn)
        import_routes(conn)
        print_summary(conn)
    print("\nData import finished. Next: run database/02_post_import.sql in pgAdmin.")


if __name__ == "__main__":
    main()