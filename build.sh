#!/usr/bin/env bash
# Full rebuild, network -> ATAK data packages. Python 3 stdlib only.
set -euo pipefail
cd "$(dirname "$0")"

echo "==> 1/4 fetch from GMFMC ArcGIS"
python3 scripts/fetch_gmfmc.py sources/gulf-regs

echo "==> 2/4 simplify closure polygons (~34 MB -> ~0.5 MB)"
python3 scripts/simplify_rdp.py sources/gulf-regs/closures.geojson

echo "==> 3/4 build centroid markers"
python3 scripts/build_markers.py sources/gulf-regs

echo "==> 4/4 assemble ATAK data packages"
# build_packages.py globs sources/<area>/*.geojson, so the 34 MB raw backup must
# stay out of that directory. simplify_rdp.py parks it in sources/gulf-regs/_raw/.
python3 scripts/build_packages.py gulf-regs

echo
echo "==> output"
ls -la build/gulf-regs/*.zip
