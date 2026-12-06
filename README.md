# Bussage and Chalford for BeamNG.drive

![Bussage and Chalford atlas](previews/bussage.jpg)

An 8.192 km square of Gloucestershire around Bussage. Free Roam starts on The Hawthorns, facing along the road. Eleven native starting points cover Bussage, Chalford, Chalford Hill and France Lynch, including Beaudesert Park School and Stroud High School.

## Install

Download **bussage-open-v0.4.0.zip** from the [playable release](https://github.com/sdjayna/bussage-beamng/releases/tag/v0.4.0). Copy the unopened ZIP into the current BeamNG user folder's `mods` directory. Select **Bussage and Chalford | Open Edition** in Free Roam. Mapped land use and Natural England habitats supply ground colours. A personal aerial-imagery edition can coexist under its separate level ID.

## What the build contains

| Asset | Measured in the 6 December 2026 build |
| --- | ---: |
| Terrain | 8,192 m square, 2,048 lidar samples per side at 4 m, upsampled to a 4,096-sample game grid |
| Trees | 212,502 canopy instances across 31 species, including 5,037 planted inside Natural England woodland polygons |
| Mapped features | 103,269 roads, buildings, paths and land-use polygons from OpenStreetMap and Overture |
| Street plates | 1,882 plates on 584 named streets |
| Traffic signs | 5 placed assemblies, 2,106 inferred bend boards removed, 30 materials from DfT artwork |
| Starts | 11, with previews from an original local road atlas |

The road surface is fitted to a two-metre game grid. Across ground-level roads, the 95th percentile deviation from the midpoint of a four-metre chord fell from 47.7 mm to 17.0 mm; within 600 m of Beaudesert it fell from 57.1 mm to 18.0 mm. One protected bridge deck keeps a 2,039 mm residual. [Validation](VALIDATION.md)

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
python sign_inventory.py landmarks.zip bussage-open-v0.4.0.zip dft-images
```

MapNG must be checked out at `01ba2a9`; the driver rejects any other build. Put the DfT warning, regulatory, information, speed-limit and traffic-calming JPG archives in `dft-images` with their supplied filenames. [DfT road sign artwork](https://www.gov.uk/guidance/traffic-sign-images) · [MapNG](https://github.com/nikkiluzader/mapng)

The **Build open edition** workflow runs the same sequence on every push to `main` and on manual dispatch. It uploads the ZIP, its MapNG provenance and `SHA256SUMS.txt` as the `bussage-open-edition` artifact.

For a personal imagery build, pass `uk-signs.zip` directly to `road_surface.py`. Use a distinct output filename. Confirm source imagery rights before distributing a personal build. [Credits and data licences](ATTRIBUTION.md)

## Validate

Run `python -m unittest discover -s tests -v`. To measure the rendered kerb faces on the distribution itself, run the following command. It samples every four metres and reports how many profiles intersect a kerb on both sides. Open junctions and unkerbed verges need separate review.

```powershell
python road_widths.py bussage-open-v0.4.0.zip The_Hawthorns The_Hawthorns_2 Tanglewood_Way The_Ridgeway Knapp_Lane
```

[Road width, surface and signage checks](VALIDATION.md) · [Sources for higher-fidelity reconstruction](DATA_SOURCES.md)
