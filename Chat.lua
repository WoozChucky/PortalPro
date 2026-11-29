-- PortalPro - reading chat: who wants a portal, and to where.
local ADDON, ns = ...
local CITIES = ns.CITIES
local CITY = ns.CITY

-- ---------------------------------------------------------------------------------------
-- reading chat

local function clean(text)
  text = string.gsub(text, "|c%x%x%x%x%x%x%x%x", "")
  text = string.gsub(text, "|r", "")
  text = string.gsub(text, "|H.-|h(.-)|h", "%1")
  text = string.lower(text)
  text = string.gsub(text, "[%c]", " ")
  return text
end

local function wordPattern(w)
  return "%f[%w]" .. string.gsub(w, " ", "%%s*") .. "%f[%W]"
end

-- the word right before position `at` is one of `words`
local function after(lower, at, words)
  local pre = string.sub(lower, 1, at - 1)
  for _, w in ipairs(words) do
    if string.find(pre, "%f[%w]" .. w .. "%s*$") then return true end
  end
  return false
end
local DEST_WORDS = { "to", "into", "for" }
local FROM_WORDS = { "from", "leaving" }   -- where they are, never where they go
local HERE_WORDS = { "in", "at" }          -- where they are, when another city is named

-- the city they want in a (cleaned) line: the city table, or nil.
-- "port from TB - UC" -> UC, "tb > uc" -> UC, "in tb need port to uc" -> UC, "port from org?" -> nil.
local function findCity(lower)
  local hits = {}
  local function add(c, s, e)
    local m = string.sub(lower, s, e)
    hits[#hits + 1] = { c = c, s = s, e = e,
      dest = after(lower, s, DEST_WORDS) or string.find(m, "^to ") ~= nil or string.find(m, "^for ") ~= nil,
      from = after(lower, s, FROM_WORDS), here = after(lower, s, HERE_WORDS) }
  end
  for _, c in ipairs(CITIES) do
    for _, w in ipairs(c.words) do
      local p, init = wordPattern(w), 1
      while true do
        local s, e = string.find(lower, p, init)
        if not s then break end
        add(c, s, e); init = e + 1
      end
    end
    for _, p in ipairs(c.patterns or {}) do
      local s, e = string.find(lower, p)
      if s then add(c, s, e) end
    end
  end
  table.sort(hits, function(a, b) return a.s < b.s end)
  local dest, origin
  local destAt
  for _, h in ipairs(hits) do if h.dest then dest, destAt = h.c, h.s; break end end
  if dest then
    -- "og to uc": a city named before the one they go to is where they are ("to uc or tb" names no such city)
    for _, h in ipairs(hits) do if h.s < destAt and h.c ~= dest then origin = h.c; break end end
  else
    local rest = {}
    for _, h in ipairs(hits) do if not h.from then rest[#rest + 1] = h end end
    if #rest > 1 then
      local there = {}
      for _, h in ipairs(rest) do if not h.here then there[#there + 1] = h end end
      if #there > 0 then rest = there end
    end
    local a, b = rest[1], rest[2]
    if a then
      dest = a.c
      -- "tb - uc", "tb > uc", "tb -> uc": from the first to the second
      if b and b.c ~= a.c and string.find(string.sub(lower, a.e + 1, b.s - 1), "^%s*[-=>]+%s*$") then dest, origin = b.c, a.c end
    end
  end
  -- said outright: "from tb", "in og"
  for _, h in ipairs(hits) do if (h.from or h.here) and h.c ~= dest then origin = h.c; break end end
  return dest, origin
end

local function has(lower, w) return string.find(lower, wordPattern(w)) ~= nil end
local function hasPort(lower)
  -- port, ports, portal, portals, porting - not report, support, important
  return string.find(lower, "%f[%w]port") ~= nil or has(lower, "teleport") or has(lower, "tele")
end

local BUY_CUES = { "wtb", "lf", "lfm", "need", "needed", "anyone", "any", "anybody", "someone", "looking", "buy", "buying",
  "pls", "plz", "please", "who", "can", "could" }
local SELL_CUES = { "wts", "selling", "sell", "tips", "tip", "whisper me", "w me", "/w", "pst", "msg me", "inv for", "cheap" }
-- whole words that only another mage's ad has ("UC PORTAL AVAILABLE 50s", "portals up", "free ports to org")
local SELL_WORDS = { "available", "avail", "open", "free", "offering", "up", "all cities", "any city", "every city" }
-- a price with no buy word: "Portal to UC 1g", "30s each"
local function hasPrice(lower)
  return string.find(lower, "%f[%w]%d+[%.,]?%d*%s*[gs]%f[%W]") ~= nil
    or has(lower, "gold") or has(lower, "silver")
end

-- A line in public chat: a buyer? Returns true, city (or nil), the city they say they are in (or nil) when it is.
local function channelIntent(lower)
  local port = hasPort(lower)
  local mage = has(lower, "mage") or has(lower, "mages")
  local city, origin = findCity(lower)
  if not port and not (mage and city) then return false end
  if has(lower, "wts") then return false end
  local buy = string.find(lower, "?", 1, true) ~= nil
  for _, w in ipairs(BUY_CUES) do if buy then break end; buy = has(lower, w) end
  if buy then return true, city, origin end
  for _, w in ipairs(SELL_CUES) do
    if string.find(lower, w, 1, true) then return false end
  end
  for _, w in ipairs(SELL_WORDS) do if has(lower, w) then return false end end
  if hasPrice(lower) then return false end
  return true, city, origin   -- "port to darn", "darn port" - nobody sells like that
end

-- A whisper: "buy" (true, city), "price" (a question about the price), or false.
local function whisperIntent(lower)
  local city = findCity(lower)
  -- a short whisper ("inv if", "if pls") with a bare "if" means Ironforge
  if not city and has(lower, "if") then
    local words = 0
    for _ in string.gmatch(lower, "%S+") do words = words + 1 end
    if words <= 3 then city = CITY["if"] end
  end
  if string.find(lower, "%f[%w]inv") or hasPort(lower) or has(lower, "wtb") or city then return true, city end
  if has(lower, "how much") or has(lower, "price") or has(lower, "cost") or has(lower, "costs") then return "price" end
  return false
end

ns.clean = clean
ns.findCity = findCity
ns.channelIntent = channelIntent
ns.whisperIntent = whisperIntent
