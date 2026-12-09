-- Pure and wired tests for traffic_hook.lua. Run: lua tests/traffic_hook_test.lua
P = {
  {cp = 1, x = 0, y = 0, g = 1, yr = 2018,
   v = {0.2,0.2,0.2,0.2,0.2,0.2,0.2,100,100,100,100,100,100,100,100,100,100,100,
        100,100,100,100,100,100}},
  {cp = 2, x = 500, y = 100, g = 2, yr = 2018,
   v = {0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,
        0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2}}
}
R = {
  {0,0,1000,0,1},
  {0,100,1000,100,2}
}
local M = dofile("traffic_hook.lua")

local function eq(got, want, label)
  if got ~= want then error(label .. ": got " .. tostring(got) .. ", want " .. tostring(want)) end
end
local function near(got, want, label)
  if math.abs(got - want) > 1e-9 then error(label .. ": got " .. tostring(got)) end
end

near(M.hour(0), 12, "time 0 is noon")
near(M.hour(0.5), 0, "time 0.5 is midnight")
near(M.hour(0.25), 18, "time 0.25 is 18:00")
near(M.hour(0.75), 6, "time 0.75 is 06:00")

local group, distance = M.nearestRoad(R, 500, 20)
eq(group, 1, "road at 20 m from A road")
near(distance, 20, "distance to A road")
group, distance = M.nearestRoad(R, 500, 80)
eq(group, 2, "road at 20 m from lane")
near(distance, 20, "distance to lane")
group = M.nearestRoad(R, 500, 50)
eq(group, 1, "midpoint picks first road")
eq(M.nearestRoad(nil, 0, 0), nil, "no road table")
eq(M.pickOnRoad(P, 1, 500, 20).cp, 1, "nearest profile on group 1")
eq(M.pickOnRoad(P, 2, 500, 20).cp, 2, "nearest profile on group 2")
eq(M.pickOnRoad(P, 99, 0, 0), nil, "group without profile")
eq(M.pick(P, 500, 20).cp, 2, "nearest count point is the lane")
eq(M.pick(P, 10, 0).cp, 1, "nearest count point near A road")

eq(M.target(0.2, 20), 0, "below one vph")
eq(M.target(1.3, 20), 1, "one car floor")
eq(M.target(8.2, 20), 1, "quiet lane")
eq(M.target(570.9, 20), 10, "A419 peak")
eq(M.target(1675.1, 20), 20, "A46 capped by player")
eq(M.target(570.9, 5), 5, "player ceiling")
eq(M.target(570.9, 0), 0, "traffic off")
eq(M.step(10, 5), 9, "step down")
eq(M.step(1, 3), 2, "step up")
eq(M.step(4, 4), 4, "hold")

-- Wired loop with stubs.
local fake = 0
local realClock = os.clock
os.clock = function() return fake end
local tod = {time = 0.25}
core_environment = {getTimeOfDay = function() return tod end}
local pos = {x = 500, y = 20, z = 0}
getPlayerVehicle = function() return {getPosition = function() return pos end} end
local gt = {activeAmount = 10}
function gt.getState() return "on" end
function gt.getTrafficVars() return {activeAmount = gt.activeAmount} end
function gt.setActiveAmount(n) gt.activeAmount = n end
function gt.getNumOfTraffic() return gt.activeAmount end
gameplay_traffic = gt
M.onClientStartMission()
M.onUpdate(0)
eq(gt.activeAmount, 9, "first update steps down")
for _ = 1, 7 do fake = fake + 6; M.onUpdate(0) end
eq(gt.activeAmount, 2, "reaches the A-road peak target")
eq(M.pick(P, pos.x, pos.y).cp, 2, "point distance would choose the lane")
eq(gt.activeAmount, 2, "road-first selection keeps the A-road profile")

gt.activeAmount = 0
fake = fake + 6
M.onUpdate(0)
eq(gt.activeAmount, 0, "player traffic off is left alone")
gt.activeAmount = 10
fake = fake + 6
M.onUpdate(0)
eq(gt.activeAmount, 9, "player amount back becomes the ceiling")

pos.y = 150
for _ = 1, 9 do fake = fake + 6; M.onUpdate(0) end
eq(gt.activeAmount, 0, "lane road target reaches zero")
pos.y = 20
gt.activeAmount = 10
fake = fake + 6
M.onUpdate(0)
eq(gt.activeAmount, 9, "back on the A road steps down from ten")
tod.time = 0.5
for _ = 1, 9 do fake = fake + 6; M.onUpdate(0) end
eq(gt.activeAmount, 0, "midnight target reaches zero")

-- 08:00 normalized time lands at 7.999999999999998 in Lua; the hour must not floor to 07:00.
tod.time = 8/24 - 0.5 + 1
pos.y = 20
gt.activeAmount = 30
M.onClientStartMission()
M.onUpdate(0)
for _ = 1, 11 do fake = fake + 6; M.onUpdate(0) end
eq(gt.activeAmount, 18, "08:00 boundary keeps the 08:00 target")
os.clock = realClock

print("traffic hook tests passed")
