-- PortalPro - stats: every portal ask, where to and where from, so you know where it pays to stand.
local ADDON, ns = ...
local PP = ns.PP
local isSecret = ns.isSecret
local unitFor = ns.unitFor

-- ---------------------------------------------------------------------------------------
-- the ask log: DB.asks, one entry per order { t = time(), n = name, d = city key, o = the asker's zone }.
-- The city and the zone are filled in as they become known.

local ASKS_MAX = 5000
local FRESH = 600   -- an ask's zone is looked for this long (after that they may have moved)

local function str(v) return not isSecret(v) and type(v) == "string" and v ~= "" and v or nil end

-- the zone a channel line came from: "General - Ashenvale" -> Ashenvale; Trade ("Trade - City") is heard in
-- the city you stand in; a channel without a zone (World, LookingForGroup) says nothing
local function zoneFromChannel(base, full)
  for _, s in ipairs({ str(base) or "", str(full) or "" }) do
    local z = string.match(s, " %- (.+)$")
    if z then
      if z == "City" then return str(GetRealZoneText and GetRealZoneText()) end
      return z
    end
  end
  return nil
end

local function myZone() return str(GetRealZoneText and GetRealZoneText()) end

-- the zone of someone in your group
local function unitZone(unit)
  if not unit then return nil end
  if IsInRaid and IsInRaid() and GetRaidRosterInfo then
    local i = tonumber(string.match(unit, "^raid(%d+)$"))
    if i then
      local ok, _, _, _, _, _, _, zone = pcall(GetRaidRosterInfo, i)
      if ok and str(zone) then return zone end
    end
  end
  if C_Map and C_Map.GetBestMapForUnit and C_Map.GetMapInfo then
    local ok, id = pcall(C_Map.GetBestMapForUnit, unit)
    if ok and type(id) == "number" then
      local ok2, info = pcall(C_Map.GetMapInfo, id)
      if ok2 and type(info) == "table" then return str(info.name) end
    end
  end
  return nil
end

local function asks()
  ns.DB.asks = ns.DB.asks or {}
  return ns.DB.asks
end

-- b's entry: the one it links to, else (within FRESH) the newest of that name
local function entryOf(b, anyRecent)
  local A = asks()
  for i = #A, 1, -1 do
    local e = A[i]
    if e.n == b.name then
      if b.askT and e.t == b.askT then return e end
      if anyRecent and time() - (e.t or 0) < FRESH then return e end
    end
    if time() - (A[i].t or 0) > 86400 then break end
  end
  return nil
end

-- an ask (from Buyers.request). fresh: "new" (a buyer not on the list - maybe removed and back within minutes,
-- the same ask), "again" (back after a portal: a new order), nil (more from a waiting buyer).
-- zone: where they asked from, when the line says.
local function noteAsk(b, zone, fresh)
  if not ns.DB or not b or not b.name then return end
  local e
  if fresh ~= "again" then e = (not fresh and b.askT and entryOf(b)) or entryOf(b, true) end
  if not e then
    local A = asks()
    e = { t = time(), n = b.name }
    A[#A + 1] = e
    while #A > ASKS_MAX do table.remove(A, 1) end
  end
  b.askT = e.t
  if b.city then e.d = b.city end
  if not e.o then e.o = zone or (time() - e.t < FRESH and unitZone(unitFor(b.name))) or nil end
  if PP.statsRefresh then PP.statsRefresh() end
end

-- what's learned later: the city (they named it, or took a portal), the zone (they joined the group)
local function askUpdate(b)
  if not ns.DB or not b or not b.askT then return end
  local e = entryOf(b)
  if not e then return end
  if b.city then e.d = b.city end
  -- where they are now is where they asked from - until they went through the portal
  if not e.o and b.state ~= "done" and time() - e.t < FRESH then e.o = unitZone(b.unit or unitFor(b.name)) end
  if PP.statsRefresh then PP.statsRefresh() end
end

-- the counts from `since` (a time()) on, or all time
local function ranked(counts, field)
  local list = {}
  for k, n in pairs(counts) do list[#list + 1] = { [field] = k, n = n } end
  table.sort(list, function(a, b)
    if a.n ~= b.n then return a.n > b.n end
    return tostring(a[field]) < tostring(b[field])
  end)
  return list
end

local function pending()
  local n, t = 0, time()
  local A = asks()
  for i = #A, 1, -1 do
    local e = A[i]
    if t - (e.t or 0) >= FRESH then break end
    if not e.o and not (PP.whoTries and (PP.whoTries[e] or 0) >= 2) then n = n + 1 end
  end
  return n
end

local function askStats(since)
  local s = { total = 0, nodest = 0, unknown = 0 }
  local dest, from, routes = {}, {}, {}
  for _, e in ipairs(asks()) do
    if not since or (e.t or 0) >= since then
      s.total = s.total + 1
      if e.d then dest[e.d] = (dest[e.d] or 0) + 1 else s.nodest = s.nodest + 1 end
      if e.o then from[e.o] = (from[e.o] or 0) + 1 else s.unknown = s.unknown + 1 end
      if e.d and e.o then local k = e.o .. "\1" .. e.d; routes[k] = (routes[k] or 0) + 1 end
    end
  end
  s.dest, s.from = ranked(dest, "key"), ranked(from, "zone")
  s.routes = {}
  for _, r in ipairs(ranked(routes, "k")) do
    local o, d = string.match(r.k, "^(.-)\1(.+)$")
    s.routes[#s.routes + 1] = { zone = o, key = d, n = r.n }
  end
  s.pending = pending()
  return s
end

ns.zoneFromChannel = zoneFromChannel
ns.myZone = myZone
ns.unitZone = unitZone
ns.noteAsk = noteAsk
ns.askUpdate = askUpdate
ns.askStats = askStats
ns.askFresh = FRESH
