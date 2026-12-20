import json
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw" / "bus_routes.geojson"

with open(RAW, encoding="utf-8") as f:
    gj = json.load(f)

print("Total routes:", len(gj["features"]))
print("-" * 90)
for ft in gj["features"]:
    tags = ft["properties"].get("tags", {})
    geom = ft["geometry"]["type"] if ft.get("geometry") else "none"
    print(
        f"ref={tags.get('ref', '-'):<8} | name={tags.get('name', '-')} | "
        f"from={tags.get('from', '-')} | to={tags.get('to', '-')} | "
        f"network={tags.get('network', '-')} | {geom}"
    )