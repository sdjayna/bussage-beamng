# Data sources for the next survey pass

## Road heights

The Environment Agency's 2022 composite DTM is available on a one-metre British National Grid under the Open Government Licence. The source describes vertical accuracy of approximately 15 cm RMSE. A one-metre sampling interval describes the grid spacing. The uncertainty in a kerb, bridge soffit or local crossfall can be larger. [Defra catalogue and licence](https://environment.data.gov.uk/dataset/13787b9a-26a4-4775-8523-806d13af58fc)

The following 48 m square GeoTIFF requests were tested against Defra's WCS. All three returned 48 × 48 populated elevation cells. Coordinates are rounded EPSG:27700 centres. The sampled range includes surrounding ground within each square.

| Place | Easting | Northing | Height range in the sample |
| --- | ---: | ---: | ---: |
| Bussage | 388480 | 203617 | 189.16–197.35 m |
| Chalford village | 389793 | 202560 | 73.54–91.61 m |
| Beaudesert Park School area | 385407 | 200271 | 182.04–189.87 m |

Use the coverage identifier ending in `Lidar_Composite_Elevation_DTM_1m`, with `subset=E(min,max)`, `subset=N(min,max)` and `format=image/tiff`. The local test verified coverage. The release's terrain still starts from the existing Mapterhorn-derived heights and fits the road surface on a two-metre grid. [WCS capabilities](https://environment.data.gov.uk/spatialdata/lidar-composite-digital-terrain-model-dtm-1m-2022/wcs?service=WCS&version=2.0.1&request=GetCapabilities)

For an underpass, use the classified point cloud and return metadata to identify ground, superstructure and gaps in the survey. Acquire the survey date and examine cross-sections perpendicular to the road. Airborne surveys can have almost no line of sight beneath a deck. Supplement the approaches with lawful ground-level reference measurements. Stroud District Council's planning record identifies the A419 and London–Gloucester railway above the Knapp Lane access and records 3.6 m bridge height in 2003. The game geometry remains an approximation. [National LiDAR Programme](https://www.data.gov.uk/dataset/f0db0249-f17b-4036-9e65-309148c97ce4/lidar-composite-dtm) · [Council planning record, page 55](https://stroud.moderngov.co.uk/Data/Development%20Control%20Committee/200304291000/Agenda/sch04-03.pdf#page=55)

## Carriageway widths and signs

OS MasterMap Highways Network Roads supplies average carriageway width, an optional minimum and a confidence level where attributed. Use a licensed extract for the individual road links, and confirm the permitted use before publishing derived geometry. A width averaged over a road link can mask a pinch point or a flared junction. [OS RoadWidthType specification](https://docs.os.uk/os-downloads/products/transport-network-portfolio/os-mastermap-highways-network-roads/os-mastermap-highways-network-roads-technical-specification/structured-data-types/roadwidthtype)

OS Open Roads supplies an open, generalised network for cross-checking topology and road identifiers. Gloucestershire County Council's highway records show maintenance status and general highway extents. Those extents may include footways and verges. Use measured carriageway edges for a kerb-to-kerb reconstruction. [OS Open Roads](https://www.ordnancesurvey.co.uk/products/os-open-roads) · [Gloucestershire highway records](https://www.gloucestershire.gov.uk/highwayrecords/)

Preserve the street name from the underlying named road. Bus itineraries, walking events and destination descriptions can be inherited from route relations in generated map data. Keep them off street-name plates. Use DfT artwork for standard signs. Original local photographs can establish the position, orientation and condition of individual signs where their reuse terms permit. [DfT source artwork](https://www.gov.uk/guidance/traffic-sign-images)
