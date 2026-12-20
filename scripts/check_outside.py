import json
import warnings
from pathlib import Path

import pandas as pd
from pyproj import Transformer
from shapely.geometry import Point, shape
from shapely.ops import transform

# Hide harmless library deprecation warnings so the output stays readable
warnings.filterwarnings("ignore")

BASE = Path(__file__).resolve().parent.parent
CLEAN = BASE / "data" / "clean"
BORDER_M = 1000  # a point within this distance of the boundary counts as a border case

# Load the dissolved Islamabad boundary (lon/lat)
with open(CLEAN / "islamabad_boundary.geojson", encoding="utf-8") as f:
    boundary = shape(json.load(f)["features"][0]["geometry"])

# Work in metres (UTM zone 43N) so distances are meaningful
to_utm = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True).transform
boundary_m = transform(to_utm, boundary)

pts = pd.read_csv(CLEAN / "points_outside_boundary.csv")
rows = []
for r in pts.itertuples():
    d = boundary_m.distance(transform(to_utm, Point(r.lon, r.lat)))
    rows.append({
        "id": r.id, "name": r.name, "category": r.category,
        "distance_m": round(d),
        "verdict": "BORDER (keep)" if d <= BORDER_M else "OUTSIDE (remove or flag)",
    })

res = pd.DataFrame(rows).sort_values("distance_m")
print(res.to_string(index=False))
res.to_csv(CLEAN / "points_outside_with_distance.csv", index=False, encoding="utf-8-sig")
print("\nSaved: points_outside_with_distance.csv")