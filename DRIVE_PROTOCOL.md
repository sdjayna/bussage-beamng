# Bussage drive protocol

Measure what a driver feels and separate the map's surface from the car's tuning. Geometry statistics cannot settle a bumpiness complaint; this protocol produces the acceleration, contact and mouth evidence that can.

## Fixed conditions

Record these on every run, or the comparison is void.

| Condition | Value |
| --- | --- |
| Game | BeamNG.drive 0.40.6.0 |
| Weather | Dry, daylight, fixed time 12:00 |
| Traffic | Off for routes R1 to R4; on for R5 |
| Camera | Driver view, same spawn, same direction |
| Tyres | Preset defaults, unchanged between runs |
| Map revision | The installed ZIP's version and SHA-256 |
| Car revision | The preset's version and SHA-256 |

Two cars run every surface route: the UK Santa Fe preset and a stock BeamNG vehicle as control (ETK 800-series, default setup). The control isolates the map. A failure that appears only in the Santa Fe is the car's tuning, not the road.

## Routes and gates

| Route | Start and direction | Speed | Gate |
| --- | --- | --- | --- |
| R1 | The Hawthorns to The Ridgeway | 30 mph | Control p95 vertical acceleration no more than 25% above its R3 reference; zero chassis contacts |
| R2 | Knapp Lane bridge approaches and both underpass portals | 20 and 30 mph | Zero contacts; no acceleration sample above 3.0 m/s² within 20 m of a deck mouth |
| R3 | A419 east of Toadsmoor Road | 30 and 50 mph | Smoothness reference; zero contacts |
| R4 | The Hawthorns kerb at a mapped driveway | 10 mph | All four mounts climb without stopping; zero chassis contacts |
| R5 | Free Roam at 08:24 with AI traffic | Traffic speed | One simulated hour across 17 junctions; zero deadlocks; queue under five vehicles at each stop line |

The bumpiness gate is relative, so it cannot drift with hardware or game version: R1 is the village surface under test, R3 is the smooth reference in the same session. The Santa Fe's 9.6% stiffer springs and dampers can raise its own numbers; the control's numbers decide whether the map is at fault.

## Recorder

The `bussage-drive-recorder.zip` mod supplies `lua/ge/extensions/bussage_drive.lua`. It samples the player vehicle at 100 Hz and prints one line per sample:

```
BSGD,D,<route>,<t>,<x>,<y>,<z>,<vx>,<vy>,<vz>,<rx>,<ry>,<rz>,
  <wheelspeed>,<rpmTacho>,<gearIndex>,<odometer>,<fuel>,
  <w0speed>,<w0radius>,<w0displacement>,<w1...>,<w2...>,<w3...>
```

Missing values are blank, not zero. The first line after start lists the fields the vehicle actually exposes, so a missing method is visible before the run ends. Load and drive from the console:

```
extensions.load('bussage_drive')
extensions.bussage_drive.start('R1')
extensions.bussage_drive.stop()
```

Copy every `BSGD` line from the game's console log into `run-R1.log`. `drive_report.py` reads those lines and writes `run-R1.json`: p95 vertical acceleration per route, airborne intervals, mouth spikes and contact counts.

## Evidence

Store each run in `~/laptops/evidence/bussage-drive-<yyyy-mm-dd>/`:

- `run-<route>.log` and `run-<route>.json`
- game build, map revision and SHA-256, car revision, route, direction, speed
- eye-height screenshots at the twelve landmarks, named by landmark
- one line per run: what changed, what passed, what failed

## Failure taxonomy

| Word | Meaning | Owner |
| --- | --- | --- |
| bump | Vertical acceleration above the relative gate | Map surface |
| lip | Terrain above a deck surface at a mouth | Map surface |
| drop | Terrain more than 80 mm below a deck surface at a mouth | Map surface |
| scrape | Chassis contact on road, deck or portal | Map collision |
| kerb | A mount fails at 10 mph | Map kerb or car clearance |
| clearance | Underpass contact | Map collision |
| car | Only the Santa Fe fails; the control passes | Car tuning |

## Order

1. Control car on R1 and R3 at v0.4.2: the baseline.
2. Control car on R1 and R3 at v0.4.3: the map fix, if any.
3. Santa Fe on the same routes: the car's contribution.
4. R2, R4, R5: mouths, kerbs and traffic.
5. Compare only runs with identical conditions. Fix map-owned failures; report car-owned ones against the Santa Fe preset.

A mouth lip or drop is a geometry defect the audit can see before the drive. The drive decides whether a 50 mm clearance or a 20 mm lip is felt at 30 mph; the audit decides whether the surface is smooth at physics scale.
