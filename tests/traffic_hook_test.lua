-- Pure and wired tests for traffic_hook.lua. Run: lua tests/traffic_hook_test.lua
P = {
  {cp = 1, x = 0, y = 0, v = {0.2,0.2,0.2,0.2,0.2,0.2,100,100,100,100,100,100,
                              100,100,100,100,100,100,100,100,100,100,100,0.2}},
  {cp = 2, x = 1000, y = 0, v = {0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,
                                 0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2,0.2}}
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

eq(M.pick(P, 10, 0).cp, 1, "nearest profile")
eq(M.pick(P, 990, 0).cp, 2, "nearest far profile")
eq(M.pick(P, 500, 0).cp, 1, "midpoint picks first")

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
local pos = {x = 0, y = 0, z = 0}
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
fake = 6
M.onUpdate(0)
eq(gt.activeAmount, 8, "second update steps down")
for _ = 1, 8 do fake = fake + 6; M.onUpdate(0) end
eq(gt.activeAmount, 2, "reaches 18:00 target")
gt.activeAmount = 0
fake = fake + 6
M.onUpdate(0)
eq(gt.activeAmount, 0, "player traffic off is left alone")
gt.activeAmount = 10
fake = fake + 6
M.onUpdate(0)
eq(gt.activeAmount, 9, "player amount back becomes the ceiling")
tod.time = 0.5
fake = fake + 6
M.onUpdate(0)
eq(gt.activeAmount, 8, "midnight steps down toward the night target")
os.clock = realClock

print("traffic hook tests passed")
