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

Across the full named groups, The Ridgeway varies from 4.4 to 5.5 m, Toadsmoor Road and Knapp Lane each vary from 3.5 to 5.5 m, and all nine Common Road sections use 5.5 m. The A419 above Knapp Lane uses 7.3 m. Of the export's 5,278 road and path features, 42 have an explicit width. Two sections on Bussage Hill carry a 2 m source width and render at 2.5 m. Historical council evidence gives about 5.5-6 m for the general route across the commons and identifies a short 5.5 m pinch on the A419 east of Toadsmoor Road. It does not establish the width of individual driveways on The Hawthorns. [Gloucestershire Traffic Regulation Committee report, paragraphs 7.4-7.6](https://gloucestershire.moderngov.co.uk/CeConvert2PDF.aspx?A=1&F=Proposed+75+tonne+maximum+gross+weight+restriction+Minchinhampton+and+Rodborough+Commons.pdf&MID=6587&R=0)

The 0.4.3 release (9 December 2026) decodes the terrain in the level's own block frame (`-1.165` m plus `maxHeight` 234 m), smooths the 4 m Mapterhorn lidar terrain with a Gaussian of sigma 8 m, then fits the road surface to the game's two-metre grid. Terrain chord deviation fell from 245.5 mm to 58.2 mm at the 95th percentile (median 33.0 to 6.6 mm; 99th 555.2 to 95.2 mm). Across ground-level roads, deviation from the midpoint of a four-metre chord fell from 18.5 to 8.3 mm at the 95th percentile, from 47.3 to 18.1 mm at the 99th and from 1,706.9 to 1,358.1 mm at the maximum; within 600 m of Beaudesert from 25.2 to 9.9 mm at the 95th percentile, 58.2 to 22.4 at the 99th and 188.7 to 113.3 at the maximum. The 9 December crown build measures 15.6 and 22.9 mm at the 95th and 99th percentiles (16.6 and 25.8 mm near Beaudesert, maximum 1,352.7 mm), because a crown sampled at two metres adds longitudinal variation. The network maximum is a ten-metre service-road stub climbing to a bridge deck, 1,358.1 mm on the release and 1,352.7 mm on the crown build.

Bridge decks keep the elevation MapNG solved: 185 bridge and backdrop objects are held at source height, so the deck mesh and its road heights stay together. All 76 deck mouths sit within 2 mm of the designed 50 mm clearance (range 48.2-50.1 mm below their deck surface; none above). The four open MeshRoad ends (both approach ribbons' outer ends and the overbridge's two ends) meet terrain within 2 mm. Both approach portals join the underpass floor exactly; the floor's two ends sit 93-95 mm above the terrain beneath them as built tunnel surfaces. The 212,506 forest placements follow the smoothed surface (median 1.3 mm, 90th percentile 2.8 mm), and 2,423 parking bays follow it (median 3.2 mm, 90th percentile 77.0 mm).

The surface audit reads the shipped ZIP, not the pre-build export: 76 mouths, 216,298 two-metre facets and 227,610 crossfall and crown samples on the 9 December 2026 crown build. Facet change between consecutive two-metre segments is 0.88 deg at the 95th percentile and 1.29 at the 99th on the crown build, against 0.47 and 1.02 before; both sit under the 1.0 and 2.0 deg gates. Crossfall here is left-right bank in percent: the released surface is 19.9% at the 95th percentile and 29.9% at the 99th across every drivable surface, including hillside footways. The earlier 0.2% and 0.3% were fractions misread as percent. A symmetric crown reads zero in that statistic, so the audit measures the centre against points at 55% of half-width: the crown build is 2.13% at the 95th percentile and 2.42% at the 99th, against 0.34% and 0.58% before. The design raises each non-deck carriageway centreline by 2.5% of half-width after the across-way solve; bilinear sampling of the two-metre grid smooths the crest, so the measured crown sits below design. Deck roads keep MapNG elevation and mouth pads overwrite the crown at bridge ends. Build gate: no mouth above deck or deeper than 80 mm, every mouth within 5 mm of the 50 mm clearance, facet p95 no more than 1.0 deg, facet p99 no more than 2.0 deg, crossfall p99 no more than 35.0%, crown p95 at least 2.0% and crown p99 no more than 4.0%. The crown build passes all gates; the v0.4.3 release predates the crown.

This statistic describes terrain geometry. Tyre, suspension and seat acceleration need separate in-game measurements. BeamNG returned 3.96 m minimum centreline headroom on the sampled underpass profile. The historic bridge figure is 3.6 m.

## Traffic profile on the candidate

The traffic candidate (9 December 2026) embeds 34 DfT count points that sit inside the 8,192 m square. Thirty-three have a complete 07:00-18:00 count; one A46 point uses its road-type average shape and is marked modelled. Every 24-hour curve sums to the point's annual average daily flow within 2 vehicles/hour. The daytime proportions come from the local manual count. The night proportions come from DfT TRA0307 2025 weekday automatic-counter data: 80.7% of the day passes in 07:00-18:00 and 19.3% in 19:00-06:00.

| Count point | Road | AADF (year) | Peak | 02:00 |
| --- | --- | ---: | ---: | ---: |
| 92146 | A419, London Road | 7,093 (2023) | 571 at 08:00 | 19 |
| 75012 | A46 | 20,511 (2018) | 1,675 at 08:00 | 55 |
| 801923 | Claypits Lane | 80 (2018) | 8.2 at 15:00 | 0.2 |
| 947218 | Dr Middletons Road | 137 (2019) | 22.8 at 15:00 | 0.4 |

Flow is measured in vehicles/hour. The hook converts it to active cars at one per minute of flow, with at least one above 1 vehicle/hour and none below. It chooses a road group before a count point: 30 named road groups from 467 drivable DecalRoads in the source ZIP, decimated at 40 m to 1,244 segments. Each count point sits 0 to 9 m from its named carriageway; the build gate allows 10 m or less. Bath Road carries three profiles, London Road two and Folly Lane two; the hook then takes the nearest count point on the chosen road. A road with no count point takes the nearest measured road's profile. The player's traffic amount is the ceiling. Rural day-of-week indices are stored (Saturday 0.900, Sunday 0.791 of an average day; weekdays 1.017-1.110), but the game clock exposes hour only, so the live hook uses the average-day curve.

The hook is tested against stubbed traffic and time APIs on Lua 5.4 and 5.5. The generated level Lua compiles and reaches the A46 08:00 target at a Bath Road point where the nearest count point is a lane, and reaches the A419 08:00 target at London Road. It has not run in BeamNG on Windows. The next gate is a drive at 08:00, 18:00 and 02:00 on the A419 and A46, recording active traffic count and observed flow before the candidate can enter a release.

The sign pass removes 2,106 bend boards inferred by the generator, replaces one inferred sign, places three sign assemblies at mapped nodes with recorded bearings, and adds a reconstructed low-bridge warning on each Knapp Lane approach: five placed assemblies in total. The 11 ft 9 in legend comes from the mapped restriction. The metric legend and post positions are reconstructed. Junction signs and street plates elsewhere include generated placements. [Sign inventory and provenance](sign_locations.json)

On BeamNG 0.40.6.0 the 0.3.0 scene contained all five new sign assemblies and nine native points of interest. A separate Santa Fe started on the north approach and drove south under both crossings with throttle and steering inputs, passing the south portal at about 4.4 m/s. This check exercised the private edition built from the same road and sign passes. The open edition was separately checked for native fast travel, preview images and underpass collision geometry. The 0.4.3 lidar build repeats the same passes and awaits the same in-game drive.
