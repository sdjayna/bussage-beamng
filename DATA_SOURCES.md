# Data sources for the next survey pass

## Road heights

The Environment Agency's 2022 composite DTM is available on a one-metre British National Grid under the Open Government Licence. The source describes vertical accuracy of approximately 15 cm RMSE. A one-metre sampling interval describes the grid spacing. The uncertainty in a kerb, bridge soffit or local crossfall can be larger. [Defra catalogue and licence](https://environment.data.gov.uk/dataset/13787b9a-26a4-4775-8523-806d13af58fc)

The following 48 m square GeoTIFF requests were tested against Defra's WCS. All three returned 48 × 48 populated elevation cells. Coordinates are rounded EPSG:27700 centres. The sampled range includes surrounding ground within each square.

| Place | Easting | Northing | Height range in the sample |
| --- | ---: | ---: | ---: |
| Bussage | 388480 | 203617 | 189.16 to 197.35 m |
| Chalford village | 389793 | 202560 | 73.54 to 91.61 m |
| Beaudesert Park School area | 385407 | 200271 | 182.04 to 189.87 m |

Use the coverage identifier ending in `Lidar_Composite_Elevation_DTM_1m`, with `subset=E(min,max)`, `subset=N(min,max)` and `format=image/tiff`. The local test verified coverage. The 0.4.0 build uses Mapterhorn lidar directly at 4 m per sample (42 z14 tiles fetched on 6 December 2026) and fits the road surface on a two-metre grid. The Environment Agency DTM remains the next refinement reference. [WCS capabilities](https://environment.data.gov.uk/spatialdata/lidar-composite-digital-terrain-model-dtm-1m-2022/wcs?service=WCS&version=2.0.1&request=GetCapabilities)

For an underpass, use the classified point cloud and return metadata to identify ground, superstructure and gaps in the survey. Acquire the survey date and examine cross-sections perpendicular to the road. Airborne surveys can have almost no line of sight beneath a deck. Supplement the approaches with lawful ground-level reference measurements. Stroud District Council's planning record identifies the A419 and London-Gloucester railway above the Knapp Lane access and records 3.6 m bridge height in 2003. The game geometry remains an approximation. [National LiDAR Programme](https://www.data.gov.uk/dataset/f0db0249-f17b-4036-9e65-309148c97ce4/lidar-composite-dtm) · [Council planning record, page 55](https://stroud.moderngov.co.uk/Data/Development%20Control%20Committee/200304291000/Agenda/sch04-03.pdf#page=55)

## Carriageway widths and signs

OS MasterMap Highways Network Roads supplies average carriageway width, an optional minimum and a confidence level where attributed. Use a licensed extract for the individual road links, and confirm the permitted use before publishing derived geometry. A width averaged over a road link can mask a pinch point or a flared junction. [OS RoadWidthType specification](https://docs.os.uk/os-downloads/products/transport-network-portfolio/os-mastermap-highways-network-roads/os-mastermap-highways-network-roads-technical-specification/structured-data-types/roadwidthtype)

OS Open Roads supplies an open, generalised network for cross-checking topology and road identifiers. Gloucestershire County Council's highway records show maintenance status and general highway extents. Those extents may include footways and verges. Use measured carriageway edges for a kerb-to-kerb reconstruction. [OS Open Roads](https://www.ordnancesurvey.co.uk/products/os-open-roads) · [Gloucestershire highway records](https://www.gloucestershire.gov.uk/highwayrecords/)

Preserve the street name from the underlying named road. Bus itineraries, walking events and destination descriptions can be inherited from route relations in generated map data. Keep them off street-name plates. Use DfT artwork for standard signs. Original local photographs can establish the position, orientation and condition of individual signs where their reuse terms permit. [DfT source artwork](https://www.gov.uk/guidance/traffic-sign-images)

## Woodland, ground cover and buildings

MapNG builds the canopy from ESA WorldCover's 10 m tree class and from mapped OpenStreetMap woods, then places native BeamNG tree species. The vegetation pass removes trees on roads and buildings, thins fern understory, and fills woodland gaps from Natural England's Priority Habitats Inventory. The open edition plants the same inventory's DWOOD polygons on a 14 m grid and paints grassland and orchard codes as ground colours. The inventory is served keyless by Natural England's ArcGIS endpoint under the Open Government Licence v3.0; `sources/natural-england-habitats.geojson` and its `.meta.json` record the 6 December 2026 extract of 990 features. [Priority Habitats Inventory](https://services.arcgis.com/JJzESW51TqeY9uat/arcgis/rest/services/Priority_Habitats_Inventory_England/FeatureServer/0) · [Natural England open data](https://www.gov.uk/government/publications/priority-habitats-inventory-england)

Building footprints and heights come from Overture's buildings theme and its upstream sources, with OpenStreetMap tags supplying names and access. A future pass can use Overture's height and subtype fields where they are populated, and canopy height from the Environment Agency's LIDAR Vegetation Object Model or the 30 m Woodland Structure in England product derived from it. [Overture buildings theme](https://docs.overturemaps.org/guides/buildings/) · [Environment Agency VOM](https://data.gov.uk/dataset/227ab487-e8f2-4cbb-b26a-9e6d3b662265/lidar-vegetation-object-model-vom) · [Woodland Structure in England](https://data.gov.uk/dataset/woodland-structure-in-england)

## Traffic by time of day

DfT's road traffic statistics API supplies count-point coordinates, annual average daily flow and raw counts. The 9 December 2026 extract covered Gloucestershire local authority 70: 520 count points, 6,727 AADF rows across all years and 6,312 raw hourly rows for the 54 points within 8 km of the map centre. Raw manual counts cover 07:00-18:00 on weekdays between March and November, outside public and school holidays. Thirty-four count points lie inside the square; 33 have a complete 12-hour count and one uses its road-type average shape. [Road traffic statistics API](https://roadtraffic.dft.gov.uk/api) · [DfT road traffic statistics](https://roadtraffic.dft.gov.uk)

The full-day split and night shape use TRA0307, traffic distribution by time of day and day of the week, 2025 weekday average from DfT automatic traffic counters: 80.7% of flow in 07:00-18:00, 19.3% in 19:00-06:00. Day-of-week indices use TRA0306, rural road, 2025: Saturday 0.900 and Sunday 0.791 against an average day of 1.000. Those indices are recorded, not selected live, because the game clock exposes the hour only. [TRA0307](https://assets.publishing.service.gov.uk/media/6a0b7e78c510c3913d8267ce/tra0307-traffic-distribution-by-time-of-day.ods) · [TRA0306](https://assets.publishing.service.gov.uk/media/6a0b7d8dc510c3913d8267cd/tra0306-traffic-distribution-by-day-of-week.ods)

Each curve is anchored to the AADF for the count's own year where available. The count day's absolute 12-hour total can differ from the annual average day, so the local count supplies the daytime proportions, not the whole-day total. Night flow is national measured shape applied to the local AADF. A one-minute window converts flow to active cars; the window is a stated model constant, not a DfT field. Weekend shape remains modelled by the day-of-week index until the game can select a weekday.

The runtime road layer is not a DfT field. Each count point was matched to the nearest drivable DecalRoad in the build ZIP, 0 to 9 m away, and grouped by the road name before its numeric suffix. Thirty groups cover 467 base DecalRoads and 42,583 m; their base sections are decimated at 40 m to 1,244 segments. Bath Road, London Road and Folly Lane hold more than one count point. The hook picks the nearest group to the player, then the nearest count point on it. Paint and edge layers (`ebl`, `ebr`, `cl`, `ell`, `elr`) are excluded; base sections (`_b`, `_bN`, `_lN`) are kept, with `_ai` only where no base exists.
