import json
import math
import time
from pathlib import Path

import pandas as pd
import requests

BASE = Path(__file__).resolve().parent.parent
POINTS = BASE / "data" / "clean" / "transport_points.csv"
ROUTE_STOPS = BASE / "data" / "manual" / "route_stops.csv"
OUT = BASE / "data" / "clean" / "bus_routes_generated.geojson"

OSRM = "https://router.project-osrm.org/route/v1/driving/{coords}?overview=full&geometries=geojson"
CHUNK = 20  # ek dafa mein itne waypoints


def length_km(coords):
    total = 0.0
    for (x1, y1), (x2, y2) in zip(coords[:-1], coords[1:]):
        p1, p2 = math.radians(y1), math.radians(y2)
        dl = math.radians(x2 - x1)
        h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        total += 2 * 6371.0 * math.asin(math.sqrt(h))
    return total


def snap_to_road(coords):
    """coords = [[lon, lat], ...] -> sadak ke mutabiq line ke coordinates"""
    line = []
    for i in range(0, len(coords) - 1, CHUNK - 1):
        part = coords[i:i + CHUNK]
        if len(part) < 2:
            break
        s = ";".join(f"{lon},{lat}" for lon, lat in part)
        r = requests.get(OSRM.format(coords=s), timeout=60,
                         headers={"User-Agent": "MET418-Islamabad-Transport-WebGIS/1.0"})
        r.raise_for_status()
        geom = r.json()["routes"][0]["geometry"]["coordinates"]
        line.extend(geom if not line else geom[1:])
        time.sleep(1)
    return line


def main():
    pts = pd.read_csv(POINTS).set_index("id")
    rs = pd.read_csv(ROUTE_STOPS)
    rs.columns = [c.strip() for c in rs.columns]

    features = []
    for (code, name, rtype), grp in rs.groupby(["route_code", "route_name", "route_type"]):
        grp = grp.sort_values("seq")
        missing = [i for i in grp["stop_id"] if i not in pts.index]
        if missing:
            print(f"[{code}] ye id points mein nahi mili: {missing} -> route chhor diya")
            continue

        coords = [[float(pts.loc[i, "lon"]), float(pts.loc[i, "lat"])] for i in grp["stop_id"]]

        try:
            line = snap_to_road(coords)
            method = "generated: ordered stops snapped to road network (OSRM / OpenStreetMap), approximate"
        except Exception as e:
            print(f"[{code}] OSRM fail ({e}) -> seedhi line bana di")
            line = coords
            method = "generated: straight lines between ordered stops, simplified"

        first = pts.loc[grp["stop_id"].iloc[0], "name"]
        last = pts.loc[grp["stop_id"].iloc[-1], "name"]
        features.append({
            "type": "Feature",
            "properties": {
                "route_code": code,
                "route_name": name,
                "route_type": rtype,
                "from_stop": first,
                "to_stop": last,
                "network": "",
                "name_original": name,
                "osm_id": None,
                "length_km": round(length_km(line), 2),
                "source": method,
            },
            "geometry": {"type": "MultiLineString", "coordinates": [line]},
        })
        print(f"[{code}] {len(grp)} stops -> {len(line)} line points, {round(length_km(line), 1)} km")

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": features}, f, ensure_ascii=False)
    print(f"\nSaved {len(features)} routes -> {OUT.name}")


if __name__ == "__main__":
    main()