-- Bussage measured traffic. P and R are embedded above by traffic_profile.py.
-- Pick the nearest measured named road, then the nearest count point on it.
-- One active vehicle per minute of measured flow, capped by the player's traffic amount.
-- Every call is guarded: if traffic, time or the player is missing, stock traffic stays untouched.
local M = {}
local CHECK_S, STEP_S, WINDOW_S = 1, 5, 60
local state = {base = nil, seen = nil, touched = false, paused = false, target = nil,
               lastCheck = -1e300, lastStep = -1e300}

function M.hour(time)
  time = tonumber(time)
  if not time then return nil end
  return ((time + 0.5) % 1) * 24
end

function M.nearestRoad(segments, x, y)
  if type(segments) ~= "table" then return nil end
  x, y = tonumber(x), tonumber(y)
  if not x or not y then return nil end
  local best, bd = nil, math.huge
  for i = 1, #segments do
    local s = segments[i]
    local dx, dy = s[3] - s[1], s[4] - s[2]
    local length2 = dx * dx + dy * dy
    local t = 0
    if length2 > 0 then
      t = ((x - s[1]) * dx + (y - s[2]) * dy) / length2
      if t < 0 then t = 0 elseif t > 1 then t = 1 end
    end
    local px, py = s[1] + t * dx, s[2] + t * dy
    local d = (px - x) * (px - x) + (py - y) * (py - y)
    if d < bd then best, bd = s[5], d end
  end
  if best then return best, math.sqrt(bd) end
  return nil
end

function M.pickOnRoad(profiles, group, x, y)
  if type(profiles) ~= "table" then return nil end
  group, x, y = tonumber(group), tonumber(x), tonumber(y)
  if not group or not x or not y then return nil end
  local best, bd = nil, math.huge
  for i = 1, #profiles do
    local p = profiles[i]
    if p.g == group then
      local dx, dy = p.x - x, p.y - y
      local d = dx * dx + dy * dy
      if d < bd or (d == bd and (p.yr or 0) > (best.yr or 0)) then
        best, bd = p, d
      end
    end
  end
  return best
end

function M.pick(profiles, x, y)
  if type(profiles) ~= "table" then return nil end
  x, y = tonumber(x), tonumber(y)
  if not x or not y then return nil end
  local best, bd = nil, math.huge
  for i = 1, #profiles do
    local p = profiles[i]
    local dx, dy = p.x - x, p.y - y
    local d = dx * dx + dy * dy
    if d < bd then best, bd = p, d end
  end
  return best
end

function M.target(vph, cap)
  vph, cap = tonumber(vph), tonumber(cap)
  if not vph or not cap then return nil end
  local n = 0
  if vph >= 1 then n = math.max(1, math.floor(vph / WINDOW_S + 0.5)) end
  if n > cap then n = math.floor(cap) end
  if n < 0 then n = 0 end
  return n
end

function M.step(current, target)
  current, target = tonumber(current), tonumber(target)
  if not current or not target then return nil end
  if current < target then return current + 1 elseif current > target then return current - 1 end
  return current
end

local function trafficSystem()
  local gt = rawget(_G, "gameplay_traffic")
  if not gt or not gt.getState then return nil end
  local ok, st = pcall(gt.getState)
  if ok and st == "on" then return gt end
  return nil
end

local function trafficVars(gt)
  if not gt.getTrafficVars then return nil end
  local ok, v = pcall(gt.getTrafficVars)
  if ok and type(v) == "table" then return v end
  return nil
end

local function setAmount(gt, n)
  if not gt.setActiveAmount then return false end
  return pcall(gt.setActiveAmount, n)
end

local function playerPosition()
  local get = rawget(_G, "getPlayerVehicle")
  local v = get and get(0) or nil
  if not v then
    local be = rawget(_G, "be")
    local id = be and be.getPlayerVehicleID and be:getPlayerVehicleID(0) or -1
    local byId = rawget(_G, "getObjectByID")
    v = id and id >= 0 and byId and byId(id) or nil
  end
  if v and v.getPosition then
    local ok, p = pcall(v.getPosition, v)
    if ok then return p end
  end
  return nil
end

local function hourNow()
  local ce = rawget(_G, "core_environment")
  if not ce or not ce.getTimeOfDay then return nil end
  local ok, tod = pcall(ce.getTimeOfDay)
  if ok and tod then return M.hour(tod.time) end
  return nil
end

local function capFor(gt)
  local base = state.base
  if not base then return nil end
  if base == math.huge then
    local ok, n = pcall(gt.getNumOfTraffic)
    return ok and tonumber(n) or nil
  end
  return base
end

function M.onClientStartMission()
  state = {base = nil, seen = nil, touched = false, paused = false, target = nil,
           lastCheck = -1e300, lastStep = -1e300}
end

function M.onUpdate(dt)
  local now = os.clock()
  if now - state.lastCheck < CHECK_S then return end
  state.lastCheck = now
  local gt = trafficSystem()
  if not gt then return end
  local vars = trafficVars(gt)
  if not vars then return end
  local cur = tonumber(vars.activeAmount)
  if cur == nil then return end
  if state.seen == nil or cur ~= state.seen then
    if cur == 0 then
      state.paused = true
    else
      state.base = cur
      state.paused = false
    end
    state.seen = cur
  end
  if state.paused then return end
  local cap = capFor(gt)
  if not cap then return end
  local pos = playerPosition()
  if not pos then return end
  local hour = hourNow()
  if not hour then return end
  if not P then return end
  local profile
  if R then
    local group = M.nearestRoad(R, pos.x, pos.y)
    if group then profile = M.pickOnRoad(P, group, pos.x, pos.y) end
  end
  if not profile then profile = M.pick(P, pos.x, pos.y) end
  if not profile then return end
  local vph = profile.v[math.floor((hour + 1e-6) % 24) + 1]
  local target = M.target(vph, cap)
  if not target then return end
  state.target = target
  if now - state.lastStep < STEP_S then return end
  if cur == target then return end
  local nextAmount = M.step(cur, target)
  if not nextAmount then return end
  if setAmount(gt, nextAmount) then
    state.seen = nextAmount
    state.touched = true
    state.lastStep = now
  end
end

return M
