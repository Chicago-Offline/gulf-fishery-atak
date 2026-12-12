#!/usr/bin/env python3
"""Pull Gulf of Mexico Fishery Management Council regulated areas + FMA boundaries
from the Council's public ArcGIS Server into GeoJSON.

Endpoint is public, unauthenticated, ArcGIS 10.91:
    https://portal.gulfcouncil.org/arcgis/rest/services/Gulf_Regulations/MapServer

GOTCHA: this server rejects 'resultRecordCount' with
    {"error":{"code":400,"message":"Pagination is not supported."}}
and ArcGIS returns that as HTTP 200, so a naive wrapper reads it as zero features.
Always check for an "error" key before trusting "features". Do not add pagination params.

Usage:  python3 scripts/fetch_gmfmc.py [outdir]     (default: sources/gulf-regs)
"""
import json
import os
import sys
import time
import urllib.request

BASE = "https://portal.gulfcouncil.org/arcgis/rest/services/Gulf_Regulations/MapServer"

DISCLAIMER = (
    "Informational only - NOT FOR LEGAL USE. Authoritative boundaries are the text of "
    "50 CFR Part 622. Source: Gulf of Mexico Fishery Management Council / NOAA SERO."
)

# Layer ids under group layer 0, "Regulated Areas".
# Labels are corrected here; several are misspelled upstream
# (e.g. "King Mackarel", "Tortugas Shrimp Sancturary").
CLOSURES = {
    1: "Gulf Hogfish Management Area",
    2: "King Mackerel Winter",
    3: "King Mackerel Summer",
    4: "Shallow Water Grouper Seasonal Closure",
    5: "Shallow Water Grouper Seasonal Open Area",
    6: "Shrimp / Stone Crab Separation Zone",
    7: "Spanish Mackerel Gulf",
    8: "Southwest Florida Seasonal Trawl Closure",
    9: "Texas Closure",
    10: "Reef Fish Stressed Area",
    11: "Tortugas Shrimp Sanctuary",
    12: "Reef Fish Longline and Buoy Gear Restricted Area",
    13: "Reef Fish Bottom Longline Seasonal Prohibition",
    14: "Gulf Shrimp Closure for Red Snapper",
}

# Layer ids under group layer 15, "Fisheries Management Areas".
FMA = {
    16: "Alabama Special Management Zone",
    17: "East Flower Garden Banks",
    18: "Florida Middle Grounds",
    19: "Madison-Swanson",
    20: "McGrail Bank",
    21: "Pulley Ridge",
    22: "Steamboat Lumps",
    23: "Stetson Bank",
    24: "Tortugas",
    25: "The Edges",
    26: "West Flower Garden Banks",
}


def fetch_layer(layer_id, retries=3):
    url = (
        BASE + "/" + str(layer_id) + "/query"
        "?where=1%3D1&outFields=*&returnGeometry=true&outSR=4326&f=geojson"
    )
    last = None
    for _ in range(retries):
        try:
            raw = urllib.request.urlopen(url, timeout=120).read().decode()
            data = json.loads(raw)
            if "error" in data:
                raise RuntimeError(data["error"])
            return data
        except Exception as exc:  # noqa: BLE001
            last = exc
            print("  retry layer %s: %s" % (layer_id, exc), file=sys.stderr)
            time.sleep(3)
    raise SystemExit("FAILED layer %s: %s" % (layer_id, last))


def vertex_count(geom):
    if not geom:
        return 0
    kind = geom["type"]
    coords = geom["coordinates"]
    if kind == "Polygon":
        return sum(len(ring) for ring in coords)
    if kind == "MultiPolygon":
        return sum(len(ring) for poly in coords for ring in poly)
    if kind == "LineString":
        return len(coords)
    if kind == "MultiLineString":
        return sum(len(line) for line in coords)
    if kind == "Point":
        return 1
    if kind == "MultiPoint":
        return len(coords)
    return -1


def bbox(features):
    xs, ys = [], []

    def walk(node):
        if isinstance(node[0], (int, float)):
            xs.append(node[0])
            ys.append(node[1])
        else:
            for child in node:
                walk(child)

    for feat in features:
        if feat.get("geometry"):
            walk(feat["geometry"]["coordinates"])
    if not xs:
        return None
    return [round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4)]


def build(spec, out_path, category):
    features, report = [], []
    for layer_id, label in spec.items():
        collection = fetch_layer(layer_id)
        feats = collection.get("features", [])
        types = sorted({f["geometry"]["type"] for f in feats if f.get("geometry")})
        nulls = sum(1 for f in feats if not f.get("geometry"))
        verts = sum(vertex_count(f.get("geometry")) for f in feats)

        for index, feat in enumerate(feats):
            upstream = feat.get("properties") or {}
            # build_packages.py resolves a placemark name from title -> name ->
            # GNIS_NAME -> FULLNAME, and otherwise falls back to the FILE STEM,
            # which would give every placemark the same name. Set it explicitly.
            name = label if len(feats) == 1 else "%s (%d of %d)" % (label, index + 1, len(feats))
            props = {
                "name": name,
                "title": name,
                "category": category,
                "gmfmc_layer_id": layer_id,
                "gmfmc_layer_name": label,
                "source": "GMFMC ArcGIS Gulf_Regulations/MapServer",
                "disclaimer": DISCLAIMER,
            }
            for key, value in upstream.items():
                if key not in ("name", "title"):
                    props[key] = value
            feat["properties"] = props

        features += feats
        report.append({
            "id": layer_id, "label": label, "features": len(feats),
            "null_geom": nulls, "types": types, "vertices": verts,
        })
        print("  %2d %-44s f=%3d null=%d vtx=%6d %s"
              % (layer_id, label[:44], len(feats), nulls, verts, types))

    with open(out_path, "w") as handle:
        json.dump({"type": "FeatureCollection", "features": features}, handle)

    total_f = sum(r["features"] for r in report)
    total_v = sum(r["vertices"] for r in report)
    print("  -> %s: %d features, %d vertices, bbox=%s\n"
          % (out_path, total_f, total_v, bbox(features)))
    return {"layers": report, "features": total_f, "vertices": total_v,
            "bbox": bbox(features)}


def main():
    outdir = sys.argv[1] if len(sys.argv) > 1 else os.path.join("sources", "gulf-regs")
    os.makedirs(outdir, exist_ok=True)
    print("== closures ==")
    closures = build(CLOSURES, os.path.join(outdir, "closures.geojson"),
                     "Regulated Area / Closure")
    print("== fma ==")
    fma = build(FMA, os.path.join(outdir, "fma.geojson"), "Fishery Management Area")
    with open(os.path.join(outdir, "_fetch_report.json"), "w") as handle:
        json.dump({"closures": closures, "fma": fma}, handle, indent=1)
    print("TOTAL features: %d  vertices: %d"
          % (closures["features"] + fma["features"],
             closures["vertices"] + fma["vertices"]))


if __name__ == "__main__":
    main()
