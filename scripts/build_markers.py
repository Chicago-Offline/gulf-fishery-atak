#!/usr/bin/env python3
"""Generate markers.csv: one labelled pin per GMFMC layer, at that layer's centroid.

Two reasons this exists:

1. It is genuinely useful. Polygons alone are not searchable in ATAK; a named pin
   with the regulation in its remarks is how you actually find an area in the field.

2. build_packages.py returns early when sources/<area>/markers.csv is absent, so an
   overlay-only area silently builds nothing. Generating real markers is the honest
   fix; patching the shared builder is not.

Usage:  python3 scripts/build_markers.py [sourcedir]   (default: sources/gulf-regs)
"""
import csv
import json
import os
import sys

DISCLAIMER = (
    "Informational only - NOT FOR LEGAL USE. Authoritative boundaries are the text of "
    "50 CFR Part 622. Source: Gulf of Mexico Fishery Management Council / NOAA SERO."
)

LAYERS = [
    ("closures.geojson", "Gulf Closures & Regulated Areas",
     "Transportation", "FishingBoat.png", "ffff3030"),
    ("fma.geojson", "Gulf Fishery Management Areas",
     "Hunting", "fish.png", "ffffa500"),
]

COLUMNS = ["name", "lat", "lon", "layer", "iconset", "icon_group",
           "icon_file", "color_argb", "remarks", "cot_type"]


def outer_rings(geom):
    kind = geom["type"]
    coords = geom["coordinates"]
    if kind == "Polygon":
        return [coords[0]]
    if kind == "MultiPolygon":
        return [poly[0] for poly in coords]
    return []


def ring_centroid(ring):
    """Shoelace centroid plus |area|, so callers can pick the dominant ring."""
    area = cx = cy = 0.0
    for i in range(len(ring) - 1):
        x0, y0 = ring[i][0], ring[i][1]
        x1, y1 = ring[i + 1][0], ring[i + 1][1]
        cross = x0 * y1 - x1 * y0
        area += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if area == 0:  # degenerate ring: fall back to the mean position
        xs = [p[0] for p in ring]
        ys = [p[1] for p in ring]
        return sum(xs) / len(xs), sum(ys) / len(ys), 0.0
    area *= 0.5
    return cx / (6 * area), cy / (6 * area), abs(area)


def layer_centroid(features):
    """Centroid of the largest outer ring. A multi-part area gets one pin, on its
    dominant polygon, rather than a pin floating in the sea between the parts."""
    best = None
    for feat in features:
        for ring in outer_rings(feat["geometry"]):
            candidate = ring_centroid(ring)
            if best is None or candidate[2] > best[2]:
                best = candidate
    return best[1], best[0]  # lat, lon


def main():
    srcdir = sys.argv[1] if len(sys.argv) > 1 else os.path.join("sources", "gulf-regs")
    rows = []
    for filename, layer, icon_group, icon_file, color in LAYERS:
        with open(os.path.join(srcdir, filename)) as handle:
            data = json.load(handle)
        grouped = {}
        for feat in data["features"]:
            grouped.setdefault(feat["properties"]["gmfmc_layer_name"], []).append(feat)
        for name, feats in grouped.items():
            lat, lon = layer_centroid(feats)
            count = len(feats)
            rows.append({
                "name": name,
                "lat": "%.6f" % lat,
                "lon": "%.6f" % lon,
                "layer": layer,
                "iconset": "Default",
                "icon_group": icon_group,
                "icon_file": icon_file,
                "color_argb": color,
                "remarks": "%s. %d polygon%s in this area. GMFMC layer id %s. %s" % (
                    name, count, "s" if count > 1 else "",
                    feats[0]["properties"]["gmfmc_layer_id"], DISCLAIMER),
                "cot_type": "a-f-G-U-C-I",
            })

    out = os.path.join(srcdir, "markers.csv")
    with open(out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print("wrote %d markers to %s" % (len(rows), out))


if __name__ == "__main__":
    main()
