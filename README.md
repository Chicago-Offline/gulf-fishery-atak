# gulf-fishery-atak

Gulf of Mexico fishery closures, regulated areas and Fishery Management Areas as
ATAK data packages — plus the reproducible builder that pulls them from the
Gulf of Mexico Fishery Management Council's own public ArcGIS server.

**49 polygons · 25 labelled pins · 4 packages · ~215 KB · no API key required**

---

## ⚠️ NOT FOR LEGAL USE

The authoritative definition of every boundary here is the text of
**[50 CFR Part 622](https://www.ecfr.gov/current/title-50/chapter-VI/part-622)**.

Do not navigate, fish, or enforce against these polygons. Boundary geometry has
additionally been simplified to ~55 m for mobile use (see *Simplification* below),
so it is not even a faithful copy of the source, let alone of the regulation.

This disclaimer rides in the package README, in every marker's remarks field, and
in every feature's `disclaimer` property. Keep it there in any rebuild or fork.

---

## What's in the box

| Package | Contents |
|---|---|
| `gulf-regs_closures_overlay.zip` | 37 polygons — 14 regulated areas / seasonal closures |
| `gulf-regs_fma_overlay.zip` | 12 polygons — 11 Fishery Management Areas |
| `gulf-regs_Gulf_Closures_and_Regulated_Areas.zip` | 14 pins, red, at closure centroids |
| `gulf-regs_Gulf_Fishery_Management_Areas.zip` | 11 pins, amber, at FMA centroids |

Prebuilt in [`build/gulf-regs/`](build/gulf-regs/). Import all four: the overlays
draw the shapes, the marker packages make them searchable and tappable.

**Closures / regulated areas (14).** Gulf Hogfish Management Area · King Mackerel
Winter · King Mackerel Summer · Shallow Water Grouper Seasonal Closure · Shallow
Water Grouper Seasonal Open Area · Shrimp / Stone Crab Separation Zone · Spanish
Mackerel Gulf · Southwest Florida Seasonal Trawl Closure · Texas Closure · Reef Fish
Stressed Area · Tortugas Shrimp Sanctuary · Reef Fish Longline and Buoy Gear
Restricted Area · Reef Fish Bottom Longline Seasonal Prohibition · Gulf Shrimp
Closure for Red Snapper

**Fishery Management Areas (11).** Alabama Special Management Zone · East Flower
Garden Banks · Florida Middle Grounds · Madison-Swanson · McGrail Bank · Pulley
Ridge · Steamboat Lumps · Stetson Bank · Tortugas · The Edges · West Flower Garden
Banks

## Install

1. Copy the four `.zip` files to the device.
2. ATAK → ☰ → **Import Manager** → *Local SD* → select each zip → Import.
3. Overlays appear under **Overlay Manager → KML/Data Packages**; pins appear in
   two named layers.

No server required. ATAK imports a data package straight from local storage.

## Rebuild

```bash
./build.sh
```

Python 3 standard library only — no shapely, no GDAL, no pip install.

| Step | Script |
|---|---|
| 1. Pull 25 layers as GeoJSON | `scripts/fetch_gmfmc.py` |
| 2. Douglas-Peucker to ~55 m | `scripts/simplify_rdp.py` |
| 3. Centroid pins → markers.csv | `scripts/build_markers.py` |
| 4. Assemble KML + MANIFEST → zip | `scripts/build_packages.py` |

`scripts/build_packages.py` is vendored from
[`emuehlstein/stag-pond-atak`](https://github.com/emuehlstein/stag-pond-atak) at
commit `89c31af`. It is shared ATAK tooling, not specific to this dataset.

## Source

The Council runs its own public, unauthenticated ArcGIS Server (10.91):

```
https://portal.gulfcouncil.org/arcgis/rest/services/Gulf_Regulations/MapServer
  group 0  "Regulated Areas"           -> layers 1-14
  group 15 "Fisheries Management Areas" -> layers 16-26
```

Query shape that works:

```
/{layerId}/query?where=1=1&outFields=*&returnGeometry=true&outSR=4326&f=geojson
```

**Do not add `resultRecordCount`.** This server answers it with
`{"error":{"code":400,"message":"Pagination is not supported."}}` — *inside an
HTTP 200*. A wrapper that trusts the status code reads it as zero features across
every layer and writes an empty file without complaining. Check for an `error` key
before trusting `features`.

More endpoint notes, including the Council's other 24 services (EFH by FMP, coral
habitat models, species density rasters, aggregated reef-fish VMS effort) and the
NOAA SERO shapefile/KMZ mirror, are in [`docs/RESEARCH.md`](docs/RESEARCH.md).

## Simplification

The raw pull is **34.4 MB / 831,255 vertices**. The migratory-species layers trace
the entire shoreline at full resolution. Douglas-Peucker at 0.0005° (~55 m):

| | before | after |
|---|---|---|
| vertices | 831,255 | **12,235** (1.5%) |
| closures.geojson | 34.4 MB | **0.53 MB** |
| features | 49 | **49** |

Feature count is a hard post-condition — a polygon whose outer ring collapses keeps
its original geometry rather than being dropped. Vertex parity is deliberately *not*
a post-condition here, unlike elsewhere in the pipeline.

Raw output is parked in `sources/gulf-regs/_raw/` and gitignored; regenerate with
`scripts/fetch_gmfmc.py`.

## Known quirks in the upstream data

- **The mackerel layers run up the Atlantic to ~41°N**, well outside the Gulf. That
  is correct: the King and Spanish Mackerel migratory groups are defined Gulf *and*
  Atlantic. It looks like a bug on screen and is not.
- Several upstream layer names are misspelled (`King Mackarel`, `Tortugas Shrimp
  Sancturary`). Corrected in `scripts/fetch_gmfmc.py`; the original ids are
  preserved in each feature's `gmfmc_layer_id`.

## License

Code: MIT. Data: US federal / Council public domain, carrying the **NOT FOR LEGAL
USE** constraint above. See [LICENSE](LICENSE).
