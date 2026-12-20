"""
Add the points from data/manual/new_points.kml to the existing stops.

- Old stop IDs (1..202) are NOT changed, because route_stops and routes use them.
- New points get IDs after the last old ID.
- Same name + same category + within 150 m  ->  one stop with platform_count 2.
- Points with no name are skipped and printed, so you can name them in My Maps.
- Safe to run again: points already added (source = 'Google My Maps (new points)') are replaced.
"""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from clean_kml import categorize_name, clean_name, dist_m, same_name

BASE = Path(__file__).resolve().parent.parent
KML = BASE / "data" / "manual" / "new_points.kml"
CSV = BASE / "data" / "clean" / "transport_points.csv"
GEOJSON = BASE / "data" / "clean" / "transport_points.geojson"
SOURCE = "Google My Maps (new points)"
MERGE_M = 150
NS = "{http://www.opengis.net/kml/2.2}"


def read_new():
    pts, unnamed = [], []
    for pm in ET.parse(KML).getroot().iter(NS + "Placemark"):
        c = pm.find(f"{NS}Point/{NS}coordinates")
        if c is None:
            continue
        lon, lat = [float(x) for x in c.text.strip().split(",")[:2]]
        name = (pm.findtext(NS + "name") or "").strip()
        if not name:
            unnamed.append((lat, lon))
            continue
        cat = categorize_name(name)
        if cat == "railway_station" and "crossing" in name.lower():
            cat = "bus_stop"   # a railway crossing is a bus stop, not a station
        pts.append({"name_original": name, "lat": lat, "lon": lon, "category": cat})
    return pts, unnamed


def main():
    old = pd.read_csv(CSV, encoding="utf-8-sig")
    old = old[old["source"] != SOURCE]          # lets you run the script again safely
    next_id = int(old["id"].max()) + 1

    pts, unnamed = read_new()
    pts = [p for p in pts if p["category"] != "depot"]

    clusters = []
    for p in pts:
        for c in clusters:
            if (c["category"] == p["category"] and same_name(c["name"], p["name_original"])
                    and dist_m(c, p) <= MERGE_M):
                c["members"].append(p)
                c["lat"] = sum(m["lat"] for m in c["members"]) / len(c["members"])
                c["lon"] = sum(m["lon"] for m in c["members"]) / len(c["members"])
                break
        else:
            clusters.append({"name": p["name_original"], "category": p["category"],
                             "lat": p["lat"], "lon": p["lon"], "members": [p]})

    rows = []
    for c in clusters:
        # skip if this exact stop is already in the old data
        dup = old[(old["category"] == c["category"])].apply(
            lambda o: dist_m(c, {"lat": o["lat"], "lon": o["lon"]}) <= 30, axis=1)
        if dup.any():
            print("Already exists, skipped:", c["name"])
            continue
        rows.append({
            "id": next_id, "name": clean_name(c["name"]), "category": c["category"],
            "platform_count": len(c["members"]), "lat": round(c["lat"], 6),
            "lon": round(c["lon"], 6), "source": SOURCE,
            "name_original": " | ".join(sorted({m["name_original"] for m in c["members"]})),
        })
        next_id += 1

    out = pd.concat([old, pd.DataFrame(rows)], ignore_index=True)
    out.to_csv(CSV, index=False, encoding="utf-8-sig")

    feats = [{"type": "Feature",
              "properties": {k: (None if pd.isna(v) else (v.item() if hasattr(v, "item") else v))
                             for k, v in r.items() if k not in ("lat", "lon")},
              "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]}}
             for r in out.to_dict("records")]
    with open(GEOJSON, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": feats}, f, ensure_ascii=False, indent=2)

    print(f"Old stops kept   : {len(old)}")
    print(f"New stops added  : {len(rows)}  (from {len(pts)} named points)")
    print(f"Total now        : {len(out)}")
    print(out["category"].value_counts().to_string())
    if unnamed:
        print(f"\nSkipped {len(unnamed)} points with no name (add names in My Maps):")
        for la, lo in unnamed:
            print(f"   lat {la}, lon {lo}")


if __name__ == "__main__":
    main()
