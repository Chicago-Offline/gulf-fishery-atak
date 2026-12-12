# Gulf of Mexico fishery GIS — source survey

Endpoints below were probed live on 2026-12-12. Everything here is public and
unauthenticated unless noted.

## 1. GMFMC ArcGIS Server (primary source for this repo)

```
https://portal.gulfcouncil.org/arcgis/rest/services
```

ArcGIS 10.91. Folders: Biodiversity, CoralWorkingGroup, CouncilBoundary, Drafts,
EFH, Hosted, LobsterTrapGearCache, ManagementMaps, Monitoring, Utilities.

26 root-level MapServers:

`CMPEFH`, `Coral_Ecosystem_Indicators`, `CoralEFH`, `FMA_Boundaries`,
`GoM5kGridPoly`, `GOM_Deepwater_Bathymetry_BOEM`, `GOM_Mangrove_Areas_FC`,
`GRSC_Natural_Reefs_Areas`, `Gulf_Coral_Distribution_Models`,
`Gulf_Coral_Habitat_Change`, `Gulf_Coral_SDM`,
`Gulf_Corals_Predicted_Habitat_Change_Map`, `Gulf_Regulations`,
`GulfHogFishManagementArea`, `Lobster`, `Predicted_Gulf_Coral_Habitats`,
`RedDrumEFH`, `ReefEFH`, `Sampling_Sites`, `ShrimpEFH`,
`Species_Density_Heatmaps`, `Species_Diversity_Maps`, `Species_Hotspots`,
`VMS_Aggregated_5k_ReefFish_Grid`, `VMS_ReefFIsh_Aggregated_5k_Grid_Keys`,
`VMS_ReefFish_Aggregated_5k`

### Gulf_Regulations/MapServer

27 layers in two groups. This repo consumes both groups.

Group 0, *Regulated Areas* → layers 1–14:

| id | upstream name |
|---|---|
| 1 | Gulf Hogfish Management Area |
| 2 | King Mackarel Winter *(sic)* |
| 3 | King Mackarel Summer *(sic)* |
| 4 | Seasonal Shallow Water Grouper Closure - Closed |
| 5 | Seasonal Shallow Water Grouper Closure - Open |
| 6 | Shrimp Stone Crab Separation Zone |
| 7 | Spanish Mackerel Gulf |
| 8 | Southwest Florida Seasonal Trawl Closure |
| 9 | Texas Closure |
| 10 | Reef Fish Stressed Area |
| 11 | Tortugas Shrimp Sancturary *(sic)* |
| 12 | Reef Fish Longline and Buoy Gear Restricted Area |
| 13 | Reef Fish Bottom Longline Seasonal Prohibition |
| 14 | Gulf Shrimp Closure for Red Snapper |

Group 15, *Fisheries Management Areas* → layers 16–26: Alabama Special Management
Zone, East Flower Garden Banks, Florida Middle Grounds, Madison-Swanson, McGrail
Bank, Pulley Ridge, Steamboat Lumps, Stetson Bank, Tortugas, TheEdges, West Flower
Garden Banks.

### FMA_Boundaries/MapServer

Group 0 → 6 layers: `FMA_TheEdges`, `FMA_MadisonSwanson`, `FMA_Steamboat`,
`FMA_FGB_West`, `FMA_FGB_East`, `FMA_StetsonBank`.

These overlap the 11 areas in `Gulf_Regulations` group 15, which is the richer set.
This repo uses group 15 and ignores `FMA_Boundaries`.

### Service traits

Both services: `capabilities = Map,Query,Data`, `supportedQueryFormats = JSON,
geoJSON, PBF`, `maxRecordCount = 2000`, `singleFusedMapCache = false`,
**`exportTilesAllowed = false`**.

So vectors come out through `/query`, and there is no tile cache to harvest — a
raster would have to go through `/export`.

The service `spatialReference` is 102100 (Web Mercator), but `f=geojson` returns
WGS84 lon/lat. Do not reproject. `outSR=4326` is accepted and harmless.

### The pagination trap

`resultRecordCount` returns, inside an HTTP 200:

```json
{"error":{"code":400,"message":"Pagination is not supported."}}
```

Any client that trusts the status code sees zero features on every layer and
writes an empty result without raising. Check for the `error` key.

Useful sanity probes: `&returnCountOnly=true&f=pjson`, `&returnIdsOnly=true&f=pjson`.

### Other Council web properties

- Fishery Management Areas viewer — `https://portal.gulfcouncil.org/FisheryManagementAreas.html`
- CCC-ABM EEZ Fisheries Conservation Area app —
  `https://experience.arcgis.com/experience/96b7123be3fc401b9142aaf7bb385cd0/page/GMFMC`

## 2. NOAA SERO — authoritative shapefiles and KMZ

[InPort 22172](https://www.fisheries.noaa.gov/inport/item/22172), *Gulf of Mexico
Seasonal and/or Area Closures GIS Data*.

21 geographic areas drawn from 50 CFR Part 622 subparts B (reef fish), C (shrimp),
D (coral), Q (coastal migratory pelagics) and R (spiny lobster). Published as
shapefiles with metadata, static maps, **and Google Earth KML/KMZ layers**.

The KMZ files import into ATAK directly with no conversion, which is the
zero-effort alternative to this repo if you only need the closures and do not care
about styling, naming, markers or package structure.

Access constraints: none, public domain. Use constraint: *NOT FOR LEGAL USE*.

Essential Fish Habitat: [InPort 23734](https://www.fisheries.noaa.gov/inport/item/23734),
plus per-FMP EFH pages for reef fish, coastal migratory pelagics, shrimp, red drum,
coral and spiny lobster.

## 3. NOAA NCEI Gulf Data Atlas (mirror)

```
https://gis.ngdc.noaa.gov/arcgis/rest/services/GulfDataAtlas/FMAs/MapServer
https://gis.ngdc.noaa.gov/arcgis/rest/services/GulfDataAtlas/EssentialFishHabitats/MapServer
```

## Licensing

All of the above is US federal or Council public domain — no share-alike
obligations. The *NOT FOR LEGAL USE* constraint and the 50 CFR 622 citation are
conditions of use and must travel with any derived product.
