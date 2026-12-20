import sys
from pathlib import Path

import pandas as pd

POINTS = Path(__file__).resolve().parent.parent / "data" / "clean" / "transport_points.csv"

if len(sys.argv) < 2:
    print('Istemal: python scripts/find_stop.py "naam"')
    sys.exit(1)

query = " ".join(sys.argv[1:]).lower()
df = pd.read_csv(POINTS)
mask = df["name"].str.lower().str.contains(query, na=False) | \
       df["name_original"].str.lower().str.contains(query, na=False)
res = df[mask][["id", "name", "category", "lat", "lon"]]

if res.empty:
    print(f"'{query}' naam ka koi point nahi mila.")
else:
    print(res.to_string(index=False))