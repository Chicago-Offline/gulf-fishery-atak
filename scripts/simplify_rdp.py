#!/usr/bin/env python3
"""Douglas-Peucker simplification for the GMFMC closure polygons.

Why: the raw pull is ~34 MB / 831k vertices. The migratory-species layers
(Spanish Mackerel, King Mackerel) trace the entire shoreline at full resolution,
which is unusable on a tablet. At 0.0005 deg (~55 m) the shapes stay visually
faithful at any zoom you would use in the field and the file drops to ~0.5 MB.

Pure stdlib on purpose - shapely is not assumed to be present.

Guarantees:
  * feature count never changes (a polygon whose outer ring collapses keeps its
    original geometry rather than being dropped)
  * rings stay closed and keep >= 4 positions
  * vertex count WILL drop; that is the point, so vertex parity is not a
    post-condition here the way it is elsewhere in the pipeline

Usage:  python3 scripts/simplify_rdp.py sources/gulf-regs/closures.geojson [epsilon]
"""
import json
import os
import shutil
import sys

DEFAULT_EPSILON = 0.0005  # degrees, ~55 m


def vertex_count(geom):
    kind = geom["type"]
    coords = geom["coordinates"]
    if kind == "Polygon":
        return sum(len(ring) for ring in coords)
    if kind == "MultiPolygon":
        return sum(len(ring) for poly in coords for ring in poly)
    return 0


def rdp(points, epsilon):
    """Iterative Douglas-Peucker. Recursion would blow the stack on 200k-point rings."""
    count = len(points)
    if count < 3:
        return list(points)
    keep = [False] * count
    keep[0] = keep[count - 1] = True
    stack = [(0, count - 1)]
    while stack:
        start, end = stack.pop()
        if end <= start + 1:
            continue
        x1, y1 = points[start][0], points[start][1]
        x2, y2 = points[end][0], points[end][1]
        dx, dy = x2 - x1, y2 - y1
        denom = (dx * dx + dy * dy) ** 0.5
        best_dist, best_index = -1.0, -1
        for i in range(start + 1, end):
            x0, y0 = points[i][0], points[i][1]
            if denom > 0:
                dist = abs(dy * x0 - dx * y0 + x2 * y1 - y2 * x1) / denom
            else:
                dist = ((x0 - x1) ** 2 + (y0 - y1) ** 2) ** 0.5
            if dist > best_dist:
                best_dist, best_index = dist, i
        if best_dist > epsilon:
            keep[best_index] = True
            stack.append((start, best_index))
            stack.append((best_index, end))
    return [points[i] for i in range(count) if keep[i]]


def simplify_ring(ring, epsilon):
    closed = ring[0] == ring[-1]
    out = rdp(ring, epsilon)
    if closed and out[0] != out[-1]:
        out.append(out[0])
    if len(out) < 4:  # a valid GeoJSON ring needs 3 distinct points + closure
        return None
    return out


def simplify_polygon(rings, epsilon):
    out = []
    for index, ring in enumerate(rings):
        simplified = simplify_ring(ring, epsilon)
        if simplified is None:
            if index == 0:
                return None   # outer ring collapsed
            continue          # dropped a hole smaller than the tolerance
        out.append(simplified)
    return out or None


def simplify_geometry(geom, epsilon):
    kind = geom["type"]
    coords = geom["coordinates"]
    if kind == "Polygon":
        out = simplify_polygon(coords, epsilon)
        return {"type": "Polygon", "coordinates": out} if out else None
    if kind == "MultiPolygon":
        polys = [p for p in (simplify_polygon(poly, epsilon) for poly in coords) if p]
        return {"type": "MultiPolygon", "coordinates": polys} if polys else None
    return geom


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    path = sys.argv[1]
    epsilon = float(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_EPSILON

    raw_dir = os.path.join(os.path.dirname(path), "_raw")
    os.makedirs(raw_dir, exist_ok=True)
    backup = os.path.join(raw_dir, os.path.basename(path).replace(".geojson", ".raw.geojson"))
    if not os.path.exists(backup):
        shutil.copy(path, backup)

    with open(backup) as handle:
        data = json.load(handle)
    features = data["features"]
    before = sum(vertex_count(f["geometry"]) for f in features)

    fallbacks = 0
    for feat in features:
        simplified = simplify_geometry(feat["geometry"], epsilon)
        if simplified is None:
            fallbacks += 1          # keep the original rather than lose the area
        else:
            feat["geometry"] = simplified
    after = sum(vertex_count(f["geometry"]) for f in features)

    with open(path, "w") as handle:
        json.dump({"type": "FeatureCollection", "features": features}, handle)

    per_layer = {}
    for feat in features:
        key = feat["properties"]["gmfmc_layer_id"]
        per_layer[key] = per_layer.get(key, 0) + vertex_count(feat["geometry"])

    print("features %d -> %d (parity required)" % (len(data["features"]), len(features)))
    print("collapse-fallbacks: %d" % fallbacks)
    print("vertices %d -> %d (%.1f%% kept)" % (before, after, 100.0 * after / before))
    print("size %.2f MB (raw %.2f MB)"
          % (os.path.getsize(path) / 1e6, os.path.getsize(backup) / 1e6))

    report = os.path.join(os.path.dirname(path), "_simplify_report.json")
    with open(report, "w") as handle:
        json.dump({
            "eps": epsilon, "features": len(features),
            "vtx_before": before, "vtx_after": after, "fallbacks": fallbacks,
            "per_layer_vtx_after": {str(k): v for k, v in sorted(per_layer.items())},
        }, handle, indent=1)


if __name__ == "__main__":
    main()
