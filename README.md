# Bussage and Chalford for BeamNG.drive

![Bussage and Chalford atlas](previews/bussage.jpg)

An 8.192 km square of Gloucestershire around Bussage. Free Roam starts on The Hawthorns, facing along the road. Eleven native starting points cover Bussage, Chalford, Chalford Hill and France Lynch, including Beaudesert Park School and Stroud High School.

## Install

Download **bussage-open-v0.4.2.zip** from the [playable release](https://github.com/sdjayna/bussage-beamng/releases/tag/v0.4.2). Copy the unopened ZIP into the current BeamNG user folder's `mods` directory. Select **Bussage and Chalford | Open Edition** in Free Roam. Mapped land use and Natural England habitats supply ground colours. A personal aerial-imagery edition can coexist under its separate level ID.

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

The road surface is fitted to the level's own terrain frame and a two-metre game grid after smoothing at sigma 8 m. Across ground-level roads, the 95th percentile deviation from the midpoint of a four-metre chord fell from 47.3 mm to 18.0 mm (median 18.5 to 8.2 mm; 99th 1,706.9 to 1,434.0 mm); within 600 m of Beaudesert from 58.2 to 22.2 mm (99th 188.7 to 114.8 mm). Terrain chord deviation fell from 245.5 to 58.2 mm at the 95th percentile (median 33.0 to 6.6 mm). Of the 76 bridge-deck mouths, 75 sit at or below their deck surface; the four open MeshRoad ends meet terrain within 2 mm. The 1,434 mm maximum is a short service-road stub climbing to a bridge deck. [Validation](VALIDATION.md)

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
python sign_inventory.py landmarks.zip bussage-open-v0.4.2.zip dft-images
```

MapNG must be checked out at `01ba2a9`; the driver rejects any other build. Put the DfT warning, regulatory, information, speed-limit and traffic-calming JPG archives in `dft-images` with their supplied filenames. [DfT road sign artwork](https://www.gov.uk/guidance/traffic-sign-images) · [MapNG](https://github.com/nikkiluzader/mapng)

The **Build open edition** workflow runs the same sequence on every push to `main` and on manual dispatch. It uploads the ZIP, its MapNG provenance and `SHA256SUMS.txt` as the `bussage-open-edition` artifact.

For a personal imagery build, pass `uk-signs.zip` directly to `road_surface.py`. Use a distinct output filename. Confirm source imagery rights before distributing a personal build. [Credits and data licences](ATTRIBUTION.md)

## Validate

Run `python -m unittest discover -s tests -v`. To measure the rendered kerb faces on the distribution itself, run the following command. It samples every four metres and reports how many profiles intersect a kerb on both sides. Open junctions and unkerbed verges need separate review.

```powershell
python road_widths.py bussage-open-v0.4.2.zip The_Hawthorns The_Hawthorns_2 Tanglewood_Way The_Ridgeway Knapp_Lane
```

[Road width, surface and signage checks](VALIDATION.md) · [Sources for higher-fidelity reconstruction](DATA_SOURCES.md)
