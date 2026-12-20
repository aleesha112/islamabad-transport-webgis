import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

BASE = Path(__file__).resolve().parent.parent
KML = BASE / "data" / "manual" / "islambad_transport.kml"
XLSX = BASE / "data" / "manual" / "Islamabad_Transport_Points.xlsx"
OUT = BASE / "data" / "clean"
OUT.mkdir(parents=True, exist_ok=True)

MERGE_M = 150      # ek hi naam ke points is faasle ke andar ek ho jayenge
SAME_NAME_M = 2000  # Excel aur KML ka ek jaisa naam is faasle tak ho to ek hi stop maana jayega
EXCEL_ADD_M = 100  # Excel ka point tab add hoga jab KML ka koi point 100 m mein na ho
REVIEW_M = 80      # alag naam lekin itne qareeb: haath se check karne ke liye print

# Wo stations jin ke naam mein "Metro" nahi likha magar Metrobus stations hain
METRO_NAMES = {"pak secretariat", "aabpara", "katchery"}

KML_NS = "{http://www.opengis.net/kml/2.2}"


def dist_m(a, b):
    r = 6371000
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dp = p2 - p1
    dl = math.radians(b["lon"] - a["lon"])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def clean_name(name):
    n = re.sub(r"\b(metro\s*bus\s*station|metrobus\s*station|metro\s*station|bus\s*stop)\b",
               "", name, flags=re.I)
    n = re.sub(r"\s+", " ", n).strip(" ,-")
    return n if n else name.strip()


def name_key(name):
    n = clean_name(name).lower()
    n = re.sub(r"\bstation\b", "", n)
    n = re.sub(r"[^a-z0-9]", "", n)
    # aam spelling farq
    return n.replace("khanna", "khana").replace("morr", "mor").replace("morh", "mor")


def same_name(a, b):
    ka, kb = name_key(a), name_key(b)
    if not ka or not kb:
        return False
    if ka == kb:
        return True
    short, long_ = sorted([ka, kb], key=len)
    return len(short) >= 4 and long_.startswith(short)


def categorize_name(name):
    t = name.lower().strip()
    if "depot" in t:
        return "depot"
    if "railway" in t:
        return "railway_station"
    if "terminal" in t and not re.search(r"\bmetro(bus)?\b", t):
        return "bus_terminal"
    if re.search(r"\bmetro(bus)?\b", t) or t in METRO_NAMES:
        return "metro_station"
    return "bus_stop"


def categorize_excel_type(t, name=""):
    n = str(name).lower().strip()
    if n in METRO_NAMES:
        return "metro_station"
    t = str(t).strip().lower()
    if "railway" in t:
        return "railway_station"
    if "metrobus" in t or "subway" in t:
        return "metro_station"
    if "terminal" in t or "bus/wagon" in t or "bus station" in t:
        return "bus_terminal"
    return "bus_stop"


def read_kml():
    pts = []
    root = ET.parse(KML).getroot()
    for pm in root.iter(KML_NS + "Placemark"):
        c = pm.find(f"{KML_NS}Point/{KML_NS}coordinates")
        if c is None:
            continue
        lon, lat = [float(x) for x in c.text.strip().split(",")[:2]]
        name = (pm.findtext(KML_NS + "name") or "").strip()
        pts.append({"name_original": name, "lat": lat, "lon": lon, "source": "Google My Maps (manual)"})
    return pts


def read_excel():
    df = pd.read_excel(XLSX, sheet_name="All_Points")
    df.columns = [c.strip().lower() for c in df.columns]
    pts = []
    for r in df.to_dict("records"):
        pts.append({
            "name_original": str(r["name"]).strip(),
            "lat": float(r["lat"]), "lon": float(r["lon"]),
            "source": "Excel (manual)",
            "category": categorize_excel_type(r["type"], r["name"]),
        })
    return pts


def main():
    kml_pts = read_kml()
    print(f"KML points: {len(kml_pts)}")

    unnamed = []
    for p in kml_pts:
        if not p["name_original"]:
            p["name_original"] = "Unnamed stop (check)"
            unnamed.append(p)
        p["category"] = categorize_name(p["name_original"])

    depots = [p for p in kml_pts if p["category"] == "depot"]
    kml_pts = [p for p in kml_pts if p["category"] != "depot"]
    print(f"Depot hata diye: {[d['name_original'] for d in depots]}")

    # Excel ke wo points jo KML ke qareeb nahi
    added = []
    skipped = []
    for e in read_excel():
        if "depot" in e["name_original"].lower():
            continue
        same_cat = [k for k in kml_pts if k["category"] == e["category"]]
        near = [k for k in same_cat if dist_m(e, k) <= EXCEL_ADD_M]
        same = [k for k in same_cat if same_name(e["name_original"], k["name_original"])
                and dist_m(e, k) <= SAME_NAME_M]
        if near or same:
            m = (near or same)[0]
            skipped.append((e["name_original"], m["name_original"], round(dist_m(e, m))))
        else:
            added.append(e)
    print(f"Excel ke points jo KML mein pehle se hain (skip): {len(skipped)}")
    for a, b, d in skipped:
        if d > EXCEL_ADD_M:
            print(f"   ~ Excel '{a}' ~ KML '{b}' ({d} m door, ek hi maana)")
    print(f"Excel se naye points add hue: {len(added)}")
    for a in added:
        print(f"   + {a['name_original']}  ({a['category']})")

    all_pts = kml_pts + added

    # Ek naam + ek category + MERGE_M ke andar wale points ek kar do
    clusters = []
    merges = []
    for p in all_pts:
        key = name_key(p["name_original"])
        for c in clusters:
            if c["category"] == p["category"] and same_name(c["name"], p["name_original"]) and dist_m(c, p) <= MERGE_M:
                c["members"].append(p)
                c["lat"] = sum(m["lat"] for m in c["members"]) / len(c["members"])
                c["lon"] = sum(m["lon"] for m in c["members"]) / len(c["members"])
                break
        else:
            clusters.append({"key": key, "name": p["name_original"], "category": p["category"], "lat": p["lat"],
                             "lon": p["lon"], "members": [p]})

    for c in clusters:
        if len(c["members"]) > 1:
            merges.append([m["name_original"] for m in c["members"]])
    print(f"\nMerge hue groups: {len(merges)}")
    for m in merges:
        print("   ", m)

    rows = []
    for i, c in enumerate(clusters, 1):
        first = c["members"][0]
        rows.append({
            "id": i,
            "name": clean_name(first["name_original"]),
            "category": c["category"],
            "platform_count": len(c["members"]),
            "lat": round(c["lat"], 6),
            "lon": round(c["lon"], 6),
            "source": first["source"],
            "name_original": " | ".join(sorted({m["name_original"] for m in c["members"]})),
        })

    # Alag naam, magar bohat qareeb: haath se dekhne ke liye
    print(f"\nAlag naam lekin {REVIEW_M} m se qareeb (review karein):")
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            if rows[i]["category"] == rows[j]["category"]:
                d = dist_m(rows[i], rows[j])
                if d < REVIEW_M:
                    print(f"   {round(d):>3} m  #{rows[i]['id']} {rows[i]['name']}  <->  #{rows[j]['id']} {rows[j]['name']}")

    if unnamed:
        print(f"\nBina naam wale points: {len(unnamed)} -> My Maps mein naam daalein")

    df = pd.DataFrame(rows)
    df.to_csv(OUT / "transport_points.csv", index=False, encoding="utf-8-sig")

    features = []
    for r in rows:
        props = {k: v for k, v in r.items() if k not in ("lat", "lon")}
        features.append({"type": "Feature", "properties": props,
                         "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]}})
    with open(OUT / "transport_points.geojson", "w", encoding="utf-8") as f:
        json.dump({"type": "FeatureCollection", "features": features}, f, ensure_ascii=False, indent=2)

    print(f"\nFINAL: {len(rows)} points saved")
    print(df["category"].value_counts())
    print(df["source"].value_counts())


if __name__ == "__main__":
    main()
