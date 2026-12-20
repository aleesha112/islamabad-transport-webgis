import json
import warnings
from pathlib import Path

import pandas as pd
import shapefile  # pyshp
from pyproj import CRS, Transformer
from shapely.geometry import Point, mapping, shape
from shapely.ops import transform, unary_union

# Hide harmless library deprecation warnings so the output stays readable
warnings.filterwarnings("ignore")

BASE = Path(__file__).resolve().parent.parent
BOUNDARY_DIR = BASE / "data" / "manual" / "boundary"
OUT_DIR = BASE / "data" / "clean"
POINTS_CSV = OUT_DIR / "transport_points.csv"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def find_shapefile():
    """Return the first readable .shp found inside the boundary folder."""
    for shp in sorted(BOUNDARY_DIR.rglob("*.shp")):
        try:
            reader = shapefile.Reader(str(shp))
            _ = reader.bbox  # forces the header to be read
            print(f"Using shapefile: {shp.name}")
            return shp, reader
        except Exception as e:
            print(f"Skipping {shp.name}: {e}")
    return None, None


def main():
    shp, reader = find_shapefile()
    if shp is None:
        print(f"No readable .shp found in {BOUNDARY_DIR}")
        return

    # Read the source CRS from the .prj file
    prj = shp.with_suffix(".prj")
    if not prj.exists():
        print("The .prj file is missing, so the coordinate system is unknown.")
        return
    src_crs = CRS.from_wkt(prj.read_text())
    print(f"Source CRS: {src_crs.name} (EPSG: {src_crs.to_epsg()})")

    to_wgs84 = Transformer.from_crs(src_crs, "EPSG:4326", always_xy=True).transform
    to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True).transform

    # Show the attribute table so we can tell what the layer contains
    fields = [f[0] for f in reader.fields[1:]]
    print(f"Records: {len(reader)} | Fields: {fields}")
    for rec in list(reader.records())[:10]:
        print("   ", rec.as_dict())

    # Reproject every feature to WGS84 (lat/lon)
    features, geoms = [], []
    for sr in reader.shapeRecords():
        geom = transform(to_wgs84, shape(sr.shape.__geo_interface__))
        geoms.append(geom)
        features.append({
            "type": "Feature",
            "properties": {k: (v if isinstance(v, (int, float, str)) or v is None else str(v))
                           for k, v in sr.record.as_dict().items()},
            "geometry": mapping(geom),
        })

    with open(OUT_DIR / "boundary_features.geojson", "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": features}, f, ensure_ascii=False)

    # Dissolve everything into a single boundary polygon
    boundary = unary_union(geoms)
    area_km2 = transform(to_utm, boundary).area / 1e6
    minx, miny, maxx, maxy = boundary.bounds
    print(f"\nDissolved boundary: {boundary.geom_type}, area approx. {area_km2:.0f} km2")
    print(f"Bounds (lon/lat): {minx:.4f}, {miny:.4f}, {maxx:.4f}, {maxy:.4f}")

    with open(OUT_DIR / "islamabad_boundary.geojson", "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": [{
            "type": "Feature",
            "properties": {"name": "Islamabad boundary", "source": shp.name},
            "geometry": mapping(boundary),
        }]}, f, ensure_ascii=False)

    # Check which transport points fall outside the boundary
    pts = pd.read_csv(POINTS_CSV)
    inside = [boundary.intersects(Point(lon, lat)) for lon, lat in zip(pts["lon"], pts["lat"])]
    pts["inside_boundary"] = inside
    outside = pts[~pts["inside_boundary"]]

    print(f"\nPoints inside the boundary : {sum(inside)}")
    print(f"Points OUTSIDE the boundary: {len(outside)}")
    for r in outside.itertuples():
        print(f"   id={r.id:<4} {r.name[:34]:<34} {r.category:<16} {r.lat:.5f}, {r.lon:.5f}")

    outside.to_csv(OUT_DIR / "points_outside_boundary.csv", index=False, encoding="utf-8-sig")
    print("\nSaved: islamabad_boundary.geojson, boundary_features.geojson, points_outside_boundary.csv")


if __name__ == "__main__":
    main()