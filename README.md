# Bussage and Chalford for BeamNG.drive

![Road atlas of Bussage and Chalford](previews/bussage.jpg)

An 8.192 km square driving map in Gloucestershire, centred on Bussage. Start on The Hawthorns and follow the road towards The Ridgeway. This project adds local street-name plates to a georeferenced BeamNG level, fits British traffic signs and keeps each sign image on disk for offline play.

## Build the local edition

1. Export a Bussage level with MapNG, using the centre and resolution in `map-settings.json`. Keep the embedded map data and use `bussage_and_chalford` as the level folder. The sign pass reads the exported height field, road widths, building polygons and forestry to place the plates.
2. Install Python 3.10 or newer and Pillow. Obtain the warning, regulatory, information and traffic-calming JPG archives using the [UK Department for Transport download page](https://www.gov.uk/guidance/traffic-sign-images). Keep their download names and place the ZIPs together in `dft-images`.
3. Run the commands below, then copy the finished ZIP into the BeamNG user folder's `mods` directory. Keep only one active edition of the level.
4. Select **Bussage and Chalford** in Free Roam. 

```powershell
python -m pip install Pillow
python build.py bussage-export.zip bussage-street-names.zip
python uk_signs.py bussage-street-names.zip bussage-uk.zip dft-images
```

The December 2026 local export produced 1,602 street-name plates covering 483 named streets. Sign placement is generated from road geometry. The UK symbols use DfT artwork and a drawn chevron. Signs and road widths have not been field-surveyed. The Hawthorns uses a generated 5.5 m carriageway where the source contains no width tag.

See [data credits and reproduction terms](ATTRIBUTION.md). The source kit can be shared under the included licences. Reuse of imagery in a personal MapNG export depends on its supplier terms.

