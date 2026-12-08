# Driving validation

## The Hawthorns to The Ridgeway

Use the same spawn, car, camera and dry daylight conditions when comparing versions. Record the game build, mod revision and route direction. A section that feels too narrow can reflect a carriageway error, the wrong driver's eye point or a bend whose radius was lost in resampling.

| Check | Current evidence | Next reference |
| --- | --- | --- |
| Carriageway width | The Hawthorns uses 5.5 m. Its three mapped ways have no width tag. Two-lane tags alone do not establish the width of The Ridgeway. | Compare perpendicular kerb-to-kerb sections on survey-grade highway polygons or recent, georeferenced orthophotography with known accuracy. Record source date, uncertainty, which edges were measured and where parking reduces usable width. |
| Corner geometry | Centrelines and decal-road splines describe the route. | Compare the inside kerb radius and swept path at the junction. Two roads with the same width can require different steering. |
| Road surface | Four-metre source heights are fitted to a two-metre game grid. | Compare longitudinal profile and crossfall with native one-metre ground returns and surveyed breaklines, including raised kerbs and driveway cuts. |
| Driver sightlines | Mapped building outlines and generated vegetation provide the street enclosure. | Match eye-height views at three repeatable landmarks. Check hedge height, wall offsets, parked cars, mirror visibility and whether the driver can see across the junction. |
| Traffic and signage | Sign faces use British artwork and generated placements. | Check sign orientation, give-way lines, priority, left-side passing and two oncoming vehicles meeting at a parked car. |
| Performance | The public build groups geographic meshes into tiles. | Repeat the same route and camera with an agreed traffic count. Record frame-time percentiles, physics frame time and new missing-asset messages. |

Use original or expressly licensed survey material. Keep private reference photos out of public commits. Record which geometry changed and reproduce the approach before and after each correction.

## Measurements on the open edition

The generated kerb faces were intersected every four metres along a road section, perpendicular to its local tangent. The width is the distance between the nearest kerb faces on opposite sides. This measures rendered geometry in world metres. Open junctions can widen a cross-section substantially.

| Section | Road definition | Median gap between kerb faces | Two-sided samples |
| --- | ---: | ---: | ---: |
| The Hawthorns, first section | 5.50 m | 5.503 m | 21 of 21 |
| The Hawthorns, second section | 5.50 m | 5.524 m | 33 of 33 |
| Tanglewood Way, first section | 5.50 m | 5.495 m | 19 of 20 |
| The Ridgeway, one-way junction branch | 4.40 m | 4.419 m | 6 of 9 |
| Knapp Lane, northern approach | 3.50 m | 3.565 m | 13 of 14 |

Across the full named groups, The Ridgeway varies from 4.4 to 5.5 m, Toadsmoor Road and Knapp Lane each vary from 3.5 to 5.5 m, and all nine Common Road sections use 5.5 m. The A419 above Knapp Lane uses 7.3 m. Of the export's 5,278 road and path features, 42 have an explicit width. Two sections on Bussage Hill carry a 2 m source width and render at 2.5 m. Historical council evidence gives about 5.5–6 m for the general route across the commons and identifies a short 5.5 m pinch on the A419 east of Toadsmoor Road. It does not establish the width of individual driveways on The Hawthorns. [Gloucestershire Traffic Regulation Committee report, paragraphs 7.4–7.6](https://gloucestershire.moderngov.co.uk/CeConvert2PDF.aspx?A=1&F=Proposed+75+tonne+maximum+gross+weight+restriction+Minchinhampton+and+Rodborough+Commons.pdf&MID=6587&R=0)

The 0.4.2 build (8 December 2026) decodes the terrain in the level's own block frame (`-1.165` m plus `maxHeight` 234 m), smooths the 4 m Mapterhorn lidar terrain with a Gaussian of sigma 8 m, then fits the road surface to the game's two-metre grid. Terrain chord deviation fell from 245.5 mm to 58.2 mm at the 95th percentile (median 33.0 to 6.6 mm; 99th 555.2 to 95.2 mm). Across ground-level roads, deviation from the midpoint of a four-metre chord fell from 47.3 mm to 18.0 mm at the 95th percentile (median 18.5 to 8.2 mm); within 600 m of Beaudesert from 58.2 to 22.2 mm (median 25.2 to 9.9 mm; 99th 188.7 to 114.8 mm). The 1,434 mm network maximum is a ten-metre service-road stub climbing to a bridge deck.

Bridge decks keep the elevation MapNG solved: 185 bridge and backdrop objects are held at source height, so the deck mesh and its road heights stay together. Of the 76 deck mouths, 75 sit at or below their deck surface (median 50 mm below, deepest 151 mm below); one sits 68 mm above. The four open MeshRoad ends (both approach ribbons' outer ends and the overbridge's two ends) meet terrain within 2 mm. Both approach portals join the underpass floor exactly; the floor's two ends sit 12-13 cm above the terrain beneath them as built tunnel surfaces. The 212,506 forest placements follow the smoothed surface (median 1 mm, 90th percentile 3 mm), and 2,423 parking bays follow it (median 1 mm, 90th percentile 27 mm).

This statistic describes terrain geometry. Tyre, suspension and seat acceleration need separate in-game measurements. BeamNG returned 3.96 m minimum centreline headroom on the sampled underpass profile. The historic bridge figure is 3.6 m.

The sign pass removes 2,106 bend boards inferred by the generator, replaces one inferred sign, places three sign assemblies at mapped nodes with recorded bearings, and adds a reconstructed low-bridge warning on each Knapp Lane approach: five placed assemblies in total. The 11 ft 9 in legend comes from the mapped restriction. The metric legend and post positions are reconstructed. Junction signs and street plates elsewhere include generated placements. [Sign inventory and provenance](sign_locations.json)

On BeamNG 0.40.6.0 the 0.3.0 scene contained all five new sign assemblies and nine native points of interest. A separate Santa Fe started on the north approach and drove south under both crossings with throttle and steering inputs, passing the south portal at about 4.4 m/s. This check exercised the private edition built from the same road and sign passes. The open edition was separately checked for native fast travel, preview images and underpass collision geometry. The 0.4.2 lidar build repeats the same passes and awaits the same in-game drive.
