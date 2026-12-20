import json
import math
import re
from pathlib import Path

from shapely.geometry import MultiLineString, shape, mapping
from shapely.ops import linemerge

BASE = Path(__file__).resolve().parent.parent
SRC = BASE / "data" / "raw" / "bus_routes.geojson"
OUT = BASE / "data" / "clean" / "bus_routes.geojson"
OUT.parent.mkdir(parents=True, exist_ok=True)


def route_identity(tags):
    """Route ka angrezi naam, code aur type nikalta hai (Urdu naam bhi sambhalta hai)."""
    name = (tags.get("name") or "").strip()
    ref = (tags.get("ref") or "").strip()
    low = name.lower()

    if "ریڈ" in name or "red" in low:
        return "Red Line", "RED", "Metrobus"
    if "اورینج" in name or "orange" in low:
        return "Orange Line", "ORANGE", "Metrobus"
    if "گرین" in name or "green" in low:
        return "Green Line", "GREEN", "Metrobus"
    if "بلو" in name or "blue" in low:
        return "Blue Line", "BLUE", "Metrobus"

    m = re.search(r"FR[-\s]?0*(\d+)\s*([A-Za-z]?)", name, flags=re.I) or \
        re.search(r"^0*(\d+)\s*([A-Za-z]?)$", ref)
    if m:
        code = f"FR-{int(m.group(1)):02d}{m.group(2).upper()}"
        return code, code, "Feeder"

    return name or "Unknown", ref or "UNK", "Other"


def length_km(geom):
    total = 0.0
    lines = geom.geoms if geom.geom_type == "MultiLineString" else [geom]
    for ln in lines:
        c = list(ln.coords)
        for (x1, y1), (x2, y2) in zip(c[:-1], c[1:]):
            p1, p2 = math.radians(y1), math.radians(y2)
            dl = math.radians(x2 - x1)
            h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
            total += 2 * 6371.0 * math.asin(math.sqrt(h))
    return total


def main():
    with open(SRC, encoding="utf-8") as f:
        gj = json.load(f)

    features = []
    for ft in gj["features"]:
        if not ft.get("geometry"):
            continue
        tags = ft["properties"].get("tags", {})
        geom = shape(ft["geometry"])

        # Tooti hui lines ko jahan mumkin ho jor do
        if geom.geom_type == "MultiLineString":
            geom = linemerge(geom)
        if geom.geom_type == "LineString":
            geom = MultiLineString([geom])
        if geom.geom_type != "MultiLineString":
            continue

        name_en, code, rtype = route_identity(tags)
        features.append({
            "type": "Feature",
            "properties": {
                "route_code": code,
                "route_name": name_en,
                "route_type": rtype,
                "from_stop": tags.get("from", ""),
                "to_stop": tags.get("to", ""),
                "network": tags.get("network", ""),
                "name_original": tags.get("name", ""),
                "osm_id": ft["properties"].get("id"),
                "length_km": round(length_km(geom), 2),
                "source": "OpenStreetMap route relation",
            },
            "geometry": mapping(geom),
        })

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": features}, f, ensure_ascii=False)

    print(f"Saved {len(features)} route features -> data/clean/bus_routes.geojson\n")
    print(f"{'code':<8} {'name':<12} {'type':<9} {'from':<26} {'to':<26} km")
    print("-" * 90)
    for ft in features:
        p = ft["properties"]
        print(f"{p['route_code']:<8} {p['route_name']:<12} {p['route_type']:<9} "
              f"{p['from_stop']:<26} {p['to_stop']:<26} {p['length_km']}")


if __name__ == "__main__":
    main()