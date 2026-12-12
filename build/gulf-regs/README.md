# GULF-REGS-DEMO — Gulf of Mexico Fishery Management Council data for ATAK

Built 2026-12-12 by Cartographer. Demo package showing GMFMC published GIS in ATAK.

## ⚠️ DISCLAIMER — READ FIRST
**Informational only — NOT FOR LEGAL USE.**
The authoritative definition of every boundary here is the text of **50 CFR Part 622**.
Do not navigate, fish, or enforce against these polygons. Source: Gulf of Mexico Fishery
Management Council / NOAA Southeast Regional Office, public domain.

## What's in the box — 4 ATAK data packages

| File | Contents | Size |
|---|---|---|
| `gulf-regs_closures_overlay.zip` | 37 polygons — 14 regulated areas / seasonal closures | 204 KB |
| `gulf-regs_fma_overlay.zip` | 12 polygons — 11 Fishery Management Areas | 4 KB |
| `gulf-regs_Gulf_Closures_and_Regulated_Areas.zip` | 14 labeled markers at closure centroids | 3 KB |
| `gulf-regs_Gulf_Fishery_Management_Areas.zip` | 11 labeled markers at FMA centroids | 2 KB |

Import all four. Overlays draw the shapes; marker packages give searchable, tappable
pins with the regulation name and the disclaimer in the remarks field.

### Closures / regulated areas (14)
Gulf Hogfish Management Area · King Mackerel Winter · King Mackerel Summer ·
Shallow Water Grouper Seasonal Closure · Shallow Water Grouper Seasonal Open Area ·
Shrimp / Stone Crab Separation Zone · Spanish Mackerel Gulf ·
Southwest Florida Seasonal Trawl Closure · Texas Closure · Reef Fish Stressed Area ·
Tortugas Shrimp Sanctuary · Reef Fish Longline and Buoy Gear Restricted Area ·
Reef Fish Bottom Longline Seasonal Prohibition · Gulf Shrimp Closure for Red Snapper

### Fishery Management Areas (11)
Alabama Special Management Zone · East Flower Garden Banks · Florida Middle Grounds ·
Madison-Swanson · McGrail Bank · Pulley Ridge · Steamboat Lumps · Stetson Bank ·
Tortugas · The Edges · West Flower Garden Banks

## Install on an Android tablet/phone running ATAK
1. Copy the four `.zip` files to the device (USB, Drive, or the TAK server).
2. ATAK → ☰ → **Import Manager** → *Local SD* → select each zip → Import.
3. Overlays appear under **Overlay Manager → KML/Data Packages**.
4. Markers appear in two layers: "Gulf Closures & Regulated Areas" and
   "Gulf Fishery Management Areas".

## Provenance
Pulled live 2026-12-12 from the Council's own public ArcGIS Server (no key required):
`https://portal.gulfcouncil.org/arcgis/rest/services/Gulf_Regulations/MapServer`
Query shape: `/{layerId}/query?where=1=1&outFields=*&returnGeometry=true&outSR=4326&f=geojson`

Boundary geometry was simplified with Douglas-Peucker at 0.0005° (~55 m) to fit a mobile
device: **831,255 → 12,235 vertices (34.4 MB → 0.53 MB)**. All 49 features preserved;
no area was dropped. Unsimplified source retained at `sources/gulf-regs/_raw/`.
At ~55 m tolerance the shapes are visually faithful at any zoom you'd use on a tablet,
but they are **not** survey-accurate — another reason this is informational only.

Note: the King Mackerel and Spanish Mackerel layers legitimately extend around Florida
and up the Atlantic to ~41°N, because those migratory groups are defined Gulf + Atlantic.
That is upstream data, not an error.

## Rebuild
```
cd ~/.openclaw/workspace/projects/stag-pond-atak
python3 scripts/build_packages.py gulf-regs
```
