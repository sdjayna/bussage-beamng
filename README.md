# Bussage and Chalford for BeamNG.drive

![Bussage and Chalford atlas](previews/bussage.jpg)

An 8.192 km square around Bussage in Gloucestershire. Free Roam starts on The Hawthorns, facing along the road. Nine native starting points and fast-travel locations cover Bussage, Chalford, Chalford Hill and France Lynch.

## Install

Download **bussage-open-v0.3.0.zip** from the [playable release](https://github.com/sdjayna/bussage-beamng/releases/tag/v0.3.0). Copy the unopened ZIP into the current BeamNG user folder’s `mods` directory. Select **Bussage and Chalford | Open Edition** in Free Roam. Mapped land use supplies ground colours. A personal aerial-imagery edition can coexist under its separate level ID.

The map includes a two-metre fitted road surface, the reconstructed Knapp Lane underpass beneath the A419, 1,549 street-name plates covering 477 names and British traffic-sign artwork. The nine start previews use an original local road atlas.

## Build

Use Python 3.10 or later, Pillow, NumPy and Node.js 22. Export the area in `map-settings.json` with MapNG, keep the embedded map data and use the level folder `bussage_and_chalford`. The local export contains 2,048 terrain samples per side. Obtain the warning, regulatory, information, speed-limit and traffic-calming JPG archives from DfT and keep their supplied filenames together in `dft-images`. [DfT road sign artwork](https://www.gov.uk/guidance/traffic-sign-images)

```powershell
python -m pip install Pillow numpy
python refine.py bussage-export.zip local-base.zip
python build.py local-base.zip street-names.zip
python uk_signs.py street-names.zip uk-signs.zip dft-images
python open_edition.py uk-signs.zip open-base.zip
python road_surface.py open-base.zip graded.zip
python points_of_interest.py graded.zip landmarks.zip
python sign_inventory.py landmarks.zip bussage-open-v0.3.0.zip dft-images
```

For a personal imagery build, pass `uk-signs.zip` directly to `road_surface.py`. Use a distinct output filename. Confirm source imagery rights before distributing a personal build. [Credits and data licences](ATTRIBUTION.md)

## Validate

Run `python -m unittest discover -s tests -v`. To measure the rendered kerb faces on the distribution itself, run the following command. It samples every four metres and reports how many profiles intersect a kerb on both sides. Open junctions and unkerbed verges need separate review.

```powershell
python road_widths.py bussage-open-v0.3.0.zip The_Hawthorns The_Hawthorns_2 Tanglewood_Way The_Ridgeway Knapp_Lane
```

[Road width, surface and signage checks](VALIDATION.md) · [Sources for higher-fidelity reconstruction](DATA_SOURCES.md)
