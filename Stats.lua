-- PortalPro - stats: every portal ask, where to and where from, so you know where it pays to stand.
local ADDON, ns = ...
local PP = ns.PP
local isSecret = ns.isSecret
local unitFor = ns.unitFor

-- ---------------------------------------------------------------------------------------
-- the ask log: DB.asks, one entry per order { t = time(), n = name, d = city key, o = the asker's zone,
-- f = true once they went through a portal (the order is over: no /who, a new ask is a new order) }.
-- The city and the zone are filled in as they become known.

local ASKS_MAX = 5000
local FRESH = 600   -- an ask's zone is looked for this long (after that they may have moved)

local function str(v) return not isSecret(v) and type(v) == "string" and v ~= "" and v or nil end

-- the zone a channel line came from: only the zone channels say one - "General - Ashenvale", "LocalDefense - ...",
-- "Trade (Local) - Orgrimmar"; "Trade - City" is heard in the city you stand in. Others carry a name that isn't a
-- zone ("Trade - French 34", "Trade (Services) - French 34") or none (World, LookingForGroup).
local ZONE_CHANNELS = { general = true, localdefense = true, ["trade (local)"] = true }
local function zoneFromChannel(base, full)
  for _, s in ipairs({ str(base) or "", str(full) or "" }) do
    local chan, z = string.match(string.gsub(s, "^%d+%.%s*", ""), "^(.-) %- (.+)$")
    if z then
      chan = string.lower(chan)
      if z == "City" and string.find(chan, "^trade") then return str(GetRealZoneText and GetRealZoneText()) end
      if ZONE_CHANNELS[chan] and not string.find(z, "%d") then return z end
      return nil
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
  local DB = ns.DB
  DB.asks = DB.asks or {}
  if (DB.asksV or 0) < 1 then
    -- 0.10.0-0.10.2 took "Trade - French 34" for a zone: no zone has a digit in its name
    for _, e in ipairs(DB.asks) do if type(e.o) == "string" and string.find(e.o, "%d") then e.o = nil end end
    DB.asksV = 1
  end
  return DB.asks
end

-- b's entry: the one it links to, else (within FRESH) the newest of that name
local function entryOf(b, anyRecent)
  local A = asks()
  for i = #A, 1, -1 do
    local e = A[i]
    if e.n == b.name then
      if b.askT and e.t == b.askT then return e end
      if anyRecent and not e.f and time() - (e.t or 0) < FRESH then return e end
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

-- an ask from someone in another city ("LF portal OG to UC" while you're in TB): never listed, counted once
-- (they say it again every minute); finished, so it gets no /who
local function noteFarAsk(name, key, zone)
  if not ns.DB or not name then return end
  local A, t = asks(), time()
  for i = #A, 1, -1 do
    local e = A[i]
    if t - (e.t or 0) >= FRESH then break end
    if e.n == name and e.d == key then return end
  end
  A[#A + 1] = { t = t, n = name, d = key, o = zone, f = true }
  while #A > ASKS_MAX do table.remove(A, 1) end
  if PP.statsRefresh then PP.statsRefresh() end
end

-- what's learned later: the city (they named it, or took a portal), the zone (they joined the group)
local function askUpdate(b)
  if not ns.DB or not b or not b.askT then return end
  local e = entryOf(b)
  if not e then return end
  if b.city then e.d = b.city end
  if b.state == "done" then e.f = true end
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
    if not e.o and not e.f and not (PP.whoTries and (PP.whoTries[e] or 0) >= 2) then n = n + 1 end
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

-- ---------------------------------------------------------------------------------------
-- /who for the rest (whispers, world channels). The game sends /who only on a click or key press, so one goes
-- out per click on PortalPro's windows, 5 s apart, results kept from the Who window and the chat. Your own
-- /who is never touched: nothing goes out within 10 s of one, and one of yours drops ours.

local WHO_GAP, WHO_TRIES, USER_WHO = 5, 2, 10
PP.whoTries = setmetatable({}, { __mode = "k" })   -- [entry] = /who sent for it
local whoOut         -- { e = entry, at = now() }: ours, waiting for its result
local userWhoAt      -- now() of your own last /who
local sendingOurs

local FL = C_FriendList
local function setToUi(v)
  local f = (FL and FL.SetWhoToUi) or SetWhoToUi
  if f then pcall(f, v) end
end
-- every frame that shows /who results - the Who window, the LFG tool's search (1.15), other addons - but ours
local function whoListeners()
  local list, seen = {}, {}
  local function add(fr)
    if type(fr) == "table" and fr ~= ns.eventFrame and not seen[fr] then seen[fr] = true; list[#list + 1] = fr end
  end
  if GetFramesRegisteredForEvent then
    local ok, r = pcall(function() return { GetFramesRegisteredForEvent("WHO_LIST_UPDATE") } end)
    if ok then for _, fr in ipairs(r) do add(fr) end end
  end
  local ff = _G.FriendsFrame
  if ff and (not ff.IsEventRegistered or ff:IsEventRegistered("WHO_LIST_UPDATE")) then add(ff) end
  return list
end
-- one of them open on screen: you're looking at a /who list (a window takes the mouse, an event frame doesn't)
local function whoShown()
  local ff = _G.FriendsFrame
  if ff and ff.IsShown and ff:IsShown() then return true end
  for _, fr in ipairs(whoListeners()) do
    local ok, v = pcall(function() return fr:IsVisible() and fr:IsMouseEnabled() end)
    if ok and v then return true end
  end
  return false
end
local muted = {}
local function whoWindow(on)
  if on then
    for fr in pairs(muted) do pcall(fr.RegisterEvent, fr, "WHO_LIST_UPDATE") end
    muted = {}
  else
    for _, fr in ipairs(whoListeners()) do
      if pcall(fr.UnregisterEvent, fr, "WHO_LIST_UPDATE") then muted[fr] = true end
    end
  end
end
local function release()
  if not whoOut then return end
  whoOut = nil
  whoWindow(true)
  -- a /who window open: its results go to it (it asked for that when it opened)
  setToUi(whoShown())
end

-- a /who sent by anyone else (you, another addon): theirs
local function onAnyWho()
  if sendingOurs then return end
  userWhoAt = ns.now()
  release()
end
if FL and FL.SendWho and hooksecurefunc then hooksecurefunc(FL, "SendWho", onAnyWho) end
if _G.SendWho and hooksecurefunc then hooksecurefunc("SendWho", onAnyWho) end

-- the oldest ask still worth a /who
local function nextAsk()
  local A, t, best = asks(), time(), nil
  for i = #A, 1, -1 do
    local e = A[i]
    if t - (e.t or 0) >= FRESH then break end
    if not e.o and not e.f and (PP.whoTries[e] or 0) < WHO_TRIES then best = e end
  end
  return best
end

function ns.whoOnClick()
  if not ns.DB then return end
  local t = ns.now()
  if whoOut then
    if t - whoOut.at < WHO_GAP then return end
    release()
  end
  if PP.lastWho and t - PP.lastWho < WHO_GAP then return end
  if userWhoAt and t - userWhoAt < USER_WHO then return end
  if whoShown() then return end
  local send = (FL and FL.SendWho) or _G.SendWho
  local e = send and nextAsk()
  if not e then return end
  PP.whoTries[e] = (PP.whoTries[e] or 0) + 1
  setToUi(true)
  whoWindow(false)
  local mine = { e = e, at = t }
  whoOut, PP.lastWho = mine, t
  sendingOurs = true
  local ok = pcall(send, 'n-"' .. e.n .. '"')
  sendingOurs = nil
  if not ok then release(); return end
  C_Timer.After(WHO_GAP, function() if whoOut == mine then release() end end)
end

-- WHO_LIST_UPDATE: ours? their zone, if the name is in it
local function whoRow(i)
  if FL and FL.GetWhoInfo then
    local ok, info = pcall(FL.GetWhoInfo, i)
    if ok and type(info) == "table" then return info.fullName, info.area end
  end
  if GetWhoInfo then
    local ok, name, _, _, _, _, zone = pcall(GetWhoInfo, i)
    if ok then return name, zone end
  end
end
function ns.onWhoList()
  if not whoOut then return end
  local e = whoOut.e
  local n = (FL and FL.GetNumWhoResults and FL.GetNumWhoResults()) or (GetNumWhoResults and GetNumWhoResults()) or 0
  local want = string.lower(e.n)
  local first = string.match(want, "^(%S+)")
  for i = 1, tonumber(n) or 0 do
    local name, zone = whoRow(i)
    name, zone = str(name), str(zone)
    local lname = name and string.lower(ns.shortName(name) or name)
    if lname and zone and (lname == want or lname == first) then
      -- found in the city they asked a portal to: already there (another mage ported them), not where they asked from
      local c = e.d and ns.CITY[e.d]
      if not (c and string.find(string.lower(zone), string.lower(c.name), 1, true)) then e.o = zone end
      break
    end
  end
  release()
  if PP.statsRefresh then PP.statsRefresh() end
end

ns.zoneFromChannel = zoneFromChannel
ns.myZone = myZone
ns.unitZone = unitZone
ns.noteAsk = noteAsk
ns.noteFarAsk = noteFarAsk
ns.askUpdate = askUpdate
ns.askStats = askStats
ns.askFresh = FRESH
