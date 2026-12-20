import json
import time
from pathlib import Path

import requests
from osm2geojson import json2geojson

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

# south, west, north, east
BBOX = "33.45,72.80,33.85,73.35"

MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
HEADERS = {"User-Agent": "MET418-Islamabad-Transport-WebGIS/1.0 (student project)"}

QUERY = f"""
[out:json][timeout:240];
relation["type"="route"]["route"~"bus|trolleybus|share_taxi"]({BBOX});
out geom;
"""


def run_query():
    for attempt in range(1, 4):
        for url in MIRRORS:
            try:
                print(f"attempt {attempt} -> {url}")
                r = requests.post(url, data={"data": QUERY}, headers=HEADERS, timeout=300)
                if r.status_code == 200:
                    return r.json()
                print(f"   status {r.status_code}, agla mirror...")
            except Exception as e:
                print(f"   error: {e}")
            time.sleep(3)
        time.sleep(10)
    return None


def main():
    data = run_query()
    if data is None:
        print("FAILED. Thori der baad dobara chalayein.")
        return

    with open(RAW / "bus_routes_osm.json", "w", encoding="utf-8") as f:
        json.dump(data, f)

    gj = json2geojson(data)
    with open(RAW / "bus_routes.geojson", "w", encoding="utf-8") as f:
        json.dump(gj, f, ensure_ascii=False)

    print(f"Saved {len(gj['features'])} routes -> data/raw/bus_routes.geojson")


if __name__ == "__main__":
    main()