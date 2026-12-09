# Bussage and Chalford for BeamNG.drive

![Bussage and Chalford atlas](previews/bussage.jpg)

An 8.192 km square of Gloucestershire around Bussage. Free Roam starts on The Hawthorns, facing along the road. Eleven native starting points cover Bussage, Chalford, Chalford Hill and France Lynch, including Beaudesert Park School and Stroud High School.

## Install

Download **bussage-open-v0.4.3.zip** from the [playable release](https://github.com/sdjayna/bussage-beamng/releases/tag/v0.4.3). Copy the unopened ZIP into the current BeamNG user folder's `mods` directory. Select **Bussage and Chalford | Open Edition** in Free Roam. Mapped land use and Natural England habitats supply ground colours. A personal aerial-imagery edition can coexist under its separate level ID.

## What the build contains

| Asset | Measured in the 7 December 2026 build |
| --- | ---: |
| Terrain | 8,192 m square, 2,048 lidar samples per side at 4 m, smoothed at sigma 8 m, upsampled to a 4,096-sample game grid |
| Trees | 212,502 canopy instances across 31 species, including 5,037 planted inside Natural England woodland polygons, plus 4 mapped rocks |
| Mapped features | 103,269 roads, buildings, paths and land-use polygons from OpenStreetMap and Overture |
| Street plates | 1,882 plates on 584 named streets |
| Traffic signs | 5 placed assemblies, 2,106 inferred bend boards removed, 30 materials from DfT artwork |
| Signals | 17 junctions, 29 light controllers, 26 pedestrian gaps, UK 18 s main and 10 s side green |
| Parking | 2,423 bays in `city.sites.json` |
| Backdrop | One 30 m mesh and nine tile textures |
| Starts | 11, with previews from an original local road atlas |

The road surface is fitted to the level's own terrain frame and a two-metre game grid after smoothing at sigma 8 m. The 9 December 2026 crown build raises each non-deck carriageway centreline by 2.5% of half-width after the across-way solve. The crown build's audit measures crown at 2.13% at the 95th percentile and 2.42% at the 99th (centre against points at 55% of half-width), with left-right bank 19.9% and 29.9%. Bilinear sampling of the two-metre grid smooths the crest, so the measured crown sits below the design. The crown costs longitudinal smoothness: chord deviation is 15.6 mm at the 95th percentile and 22.9 mm at the 99th across ground-level roads, against 8.3 and 18.1 mm before the crown; within 600 m of Beaudesert 16.6 and 25.8 mm, against 9.9 and 22.4. Facet change is 0.88 deg at the 95th percentile and 1.29 at the 99th, both under the 1.0 and 2.0 deg gates. Terrain chord deviation fell from 245.5 to 58.2 mm at the 95th percentile (median 33.0 to 6.6 mm). All 76 bridge-deck mouths sit 48-50 mm below their deck surface, none above; the four open MeshRoad ends meet terrain within 2 mm. The 1,352.7 mm maximum is a short service-road stub climbing to a bridge deck. The v0.4.3 release carries the pre-crown surface; the 9 December CI build carries the crown and awaits a Windows drive. [Validation](VALIDATION.md)

## Traffic by time of day

The traffic candidate carries 34 measured DfT count-point profiles inside the square. Thirty-three have a complete 07:00-18:00 manual count; one A46 point uses its road-type average shape. Each curve sums to that point's annual average daily flow. Daytime shape comes from the local count; the 19:00-06:00 shape comes from DfT's 2025 automatic-counter distribution, where 80.7% of the day passes in 07:00-18:00 and 19.3% in the other 12 hours.

At 08:00 the A419 at London Road measures 571 vehicles/hour (count point 92146, AADF 7,093 in 2023); the A46 measures 1,675 (count point 75012, AADF 20,511 in 2018). Claypits Lane peaks at 8.2 vehicles/hour at 15:00 (count point 801923, AADF 80 in 2018). At 02:00 the A419 falls to 19 vehicles/hour and Claypits Lane to 0.2.

The level hook converts measured flow to active cars: one car per minute of flow, at least one above 1 vehicle/hour, none below. It picks the nearest measured named road first, then the nearest count point on that road: 30 groups from 467 drivable DecalRoads, decimated at 40 m to 1,244 segments. A lane count point cannot override an A-road. The player's traffic amount is the ceiling, so the map reduces traffic at night and on quiet lanes but never exceeds the player's setting. The candidate is `bussage-traffic-v0.4.3.zip` in the CI artifact, separate from the v0.4.3 release. Its `mainLevel.lua` hook is tested against stubs on Lua 5.4 and 5.5 but has not yet run in BeamNG on Windows. Day-of-week rural indices (Saturday 0.90, Sunday 0.79 of an average day) are recorded in `traffic_profile.json`, but game time exposes the hour only, so they are not selected live. [Traffic profile data](traffic_profile.json)

## Build from first principles

Every input is public. MapNG at commit `01ba2a9` generates terrain from Mapterhorn lidar, ESA WorldCover and OpenStreetMap; the repo supplies the DfT sign archives. `map-settings.json` fixes the square, resolution and build, and `mapng-options.json` fixes the content settings. No fixture or reduced export stands in for the real area.

Use Python 3.10 or later with Pillow and NumPy, and Node.js 26. The bundled `fonts/DejaVuSans-Bold.ttf` supplies the plates.

```powershell
python -m pip install -r requirements.txt
node mapng_export.mjs --mapng ../mapng --out bussage-export.zip
python refine.py bussage-export.zip local-base.zip
python build.py local-base.zip street-names.zip
python uk_signs.py street-names.zip uk-signs.zip dft-images
python open_edition.py uk-signs.zip open-base.zip
python road_surface.py open-base.zip graded.zip
python points_of_interest.py graded.zip landmarks.zip
python sign_inventory.py landmarks.zip bussage-open-v0.4.3.zip dft-images
python traffic_profile.py bussage-open-v0.4.3.zip bussage-traffic-v0.4.3.zip
```

MapNG must be checked out at `01ba2a9`; the driver rejects any other build. Put the DfT warning, regulatory, information, speed-limit and traffic-calming JPG archives in `dft-images` with their supplied filenames. [DfT road sign artwork](https://www.gov.uk/guidance/traffic-sign-images) · [MapNG](https://github.com/nikkiluzader/mapng)

The **Build open edition** workflow runs the same sequence on every push to `main` and on manual dispatch. It uploads the release ZIP, the traffic candidate, its MapNG provenance and `SHA256SUMS.txt` as the `bussage-open-edition` artifact.

For a personal imagery build, pass `uk-signs.zip` directly to `road_surface.py`. Use a distinct output filename. Confirm source imagery rights before distributing a personal build. [Credits and data licences](ATTRIBUTION.md)

## Validate

Run `python -m unittest discover -s tests -v`. To measure the rendered kerb faces on the distribution itself, run the following command. It samples every four metres and reports how many profiles intersect a kerb on both sides. Open junctions and unkerbed verges need separate review.

```powershell
python road_widths.py bussage-open-v0.4.3.zip The_Hawthorns The_Hawthorns_2 Tanglewood_Way The_Ridgeway Knapp_Lane
python audit_surface.py bussage-open-v0.4.3.zip --gate --datasheet road-datasheet.csv
```

`audit_surface.py` reads the shipped ZIP, measures every deck mouth, the facet change between consecutive two-metre segments, left-right crossfall and centre crown, and fails on a lip, a mouth deeper than 80 mm, a mouth off the 50 mm clearance by more than 5 mm, facet p95 above 1.0 deg, facet p99 above 2.0 deg, crossfall p99 above 35.0%, crown p95 below 2.0% or crown p99 above 4.0%. The crossfall gate covers hillside footways as well as carriageways; the released surface measures 29.9% at the 99th percentile, so the gate sits just beyond it. The build workflow runs the same gate on every push and uploads the report and per-road datasheet.

[Road width, surface and signage checks](VALIDATION.md) · [Sources for higher-fidelity reconstruction](DATA_SOURCES.md)
