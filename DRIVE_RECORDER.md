# Bussage drive recorder

`bussage-drive-recorder.zip` is a small BeamNG mod, loaded beside the map, that samples the player vehicle at 100 Hz during a drive protocol route. It writes one CSV-style line per sample to the game console log; `drive_report.py` turns those lines into the route report.

The recorder is read-only with respect to the map and the car. It measures, it does not tune.

## Files

```
bussage-drive-recorder.zip
  mod_info/bussage_drive/info.json
  lua/ge/extensions/bussage_drive.lua
  README.md
```

`info.json`:

```json
{
  "name": "Bussage drive recorder",
  "version": "1.0.0",
  "author": "Stephen Jayna",
  "description": "100 Hz vehicle sampler for the Bussage drive protocol"
}
```

The mod carries no map assets, no vehicle setup and no gameplay change. It can load in any level; it only records when started.

## Sampler

`bussage_drive.lua` registers an `onUpdate` hook and, while running, samples the player vehicle every physics tick. At 100 Hz it prints one line:

```
BSGD,D,<route>,<t>,<x>,<y>,<z>,<vx>,<vy>,<vz>,<rx>,<ry>,<rz>,
  <wheelspeed>,<rpmTacho>,<gearIndex>,<odometer>,<fuel>,
  <w0speed>,<w0radius>,<w0displacement>,<w1...>,<w2...>,<w3...>
```

- `route` is the string passed to `start`.
- `t` is seconds since start, five decimals.
- `x,y,z` and `rx,ry,rz` are the vehicle's world position and rotation from `veh:getPosition()` and `veh:getRotation()`.
- `vx,vy,vz` are `veh:getVelocity()` components in m/s.
- `wheelspeed` is `veh.wheelspeed` or the wheel-average velocity, whichever the vehicle exposes.
- `rpmTacho`, `gearIndex`, `odometer`, `fuel` come from `veh:getElectrics()` where available.
- `w0..w3` are per-wheel `speed`, `radius`, `displacement` from `veh.wheels[i]`; `displacement` is the suspension travel, the compression signal the bump gate needs.

A value the vehicle does not expose is printed as an empty field, never as zero. The first line after `start` is a header:

```
BSGD,H,<route>,<fields present>,<fields missing>
```

so a missing method is visible before the run ends, not discovered after it.

## Console use

```
extensions.load('bussage_drive')
extensions.bussage_drive.start('R1')
extensions.bussage_drive.stop()
```

`start(route)` clears the previous run, prints the header line and begins sampling. `stop()` stops sampling and prints one summary line:

```
BSGD,S,<route>,<samples>,<seconds>,<maxAbsVz>,<airborneSeconds>,<wheelContactSeconds>
```

## Lines the report reads

Only lines starting `BSGD,` are read. Everything else in the console log is ignored, so the game's own logging does not need filtering.

| Line | Fields | Used for |
| --- | --- | --- |
| `H` | route, present, missing | proves the sampler saw the vehicle's methods |
| `D` | the sample row above | acceleration, contact, speed, suspension |
| `S` | sample count, duration, maxima | run completeness |

## Report

`drive_report.py` computes per route:

- p50, p95 and p99 of vertical acceleration, from `vz` differences over `t` differences
- airborne intervals: samples where all four `displacement` values sit at their extension limit
- wheel-contact fraction per wheel
- maximum vertical acceleration within 20 m of each deck mouth, matched by x/y
- chassis contact count, from the game's own collision messages if present, else from a `z` jump above 0.05 m in one tick
- distance travelled and mean speed, to prove the route ran as specified

The report is JSON, one file per route, with the map revision and SHA-256 copied from the run header the driver records by hand.

## Build

The ZIP will be built by `drive_recorder.py` in the repository root, from the `drive_recorder/` directory. It is a pure-Python zip of three files, no BeamNG export step, so it can be rebuilt and checked on this Mac without the game.

## Gate

The recorder is not a test gate. The drive protocol's gates decide pass or fail; the recorder supplies the numbers. A route report without a header line, or with a sample count below 90% of `duration * 100`, is rejected as incomplete.
