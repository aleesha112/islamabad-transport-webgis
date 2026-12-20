import json
import time
from pathlib import Path

import requests
from osm2geojson import json2geojson

BASE = Path(__file__).resolve().parent.parent
RAW = BASE / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

# south, west, north, east (covers the whole Islamabad Capital Territory)
BBOX = "33.45,72.82,33.82,73.38"

MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
HEADERS = {"User-Agent": "MET418-Islamabad-Transport-WebGIS/1.0 (student project)"}

# Sector names look like "F-6", "G-10/1" or "Sector E-11"
NAME_REGEX = "^(Sector )?[A-I]-[0-9]{1,2}(/[0-9])?$"

QUERY = """
[out:json][timeout:240];
(
  relation["name"~"__REGEX__"](__BBOX__);
  way["name"~"__REGEX__"](__BBOX__);
);
out geom;
""".replace("__REGEX__", NAME_REGEX).replace("__BBOX__", BBOX)


def run_query():
    for attempt in range(1, 4):
        for url in MIRRORS:
            try:
                print(f"attempt {attempt} -> {url}")
                r = requests.post(url, data={"data": QUERY}, headers=HEADERS, timeout=300)
                if r.status_code == 200:
                    return r.json()
                print(f"   status {r.status_code}, trying the next mirror...")
            except Exception as e:
                print(f"   error: {e}")
            time.sleep(3)
        time.sleep(10)
    return None


def main():
    data = run_query()
    if data is None:
        print("FAILED. Please try again in a few minutes.")
        return

    gj = json2geojson(data)

    # Keep only polygons; lines cannot represent a sector area
    polygons, others = [], []
    for ft in gj["features"]:
        geom = ft.get("geometry")
        if geom and geom["type"] in ("Polygon", "MultiPolygon"):
            polygons.append(ft)
        else:
            others.append(ft)

    with open(RAW / "sectors_osm.geojson", "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": polygons}, f, ensure_ascii=False)

    names = sorted(ft["properties"].get("tags", {}).get("name", "-") for ft in polygons)
    print(f"\nPolygons saved : {len(polygons)}")
    print(f"Not polygons   : {len(others)} (lines or points, skipped)")
    print("Sector names   :", ", ".join(names))


if __name__ == "__main__":
    main()