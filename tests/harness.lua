-- Fake WoW API, enough to drive PortalPro through a sale.
T = { time = 1795000000, calls = {}, timers = {}, prints = {} }
local function call(name, ...) T.calls[#T.calls + 1] = { name, ... } end
function T.called(name)
  local out = {}
  for _, c in ipairs(T.calls) do if c[1] == name then out[#out + 1] = c end end
  return out
end

-- frames
local Frame = {}
Frame.__index = function(t, k)
  local v = rawget(Frame, k)
  if v ~= nil then return v end
  return function() return T.stub() end
end
function T.stub() return setmetatable({ scripts = {}, attrs = {}, shown = true, events = {} }, Frame) end
function Frame:SetScript(k, f) self.scripts[k] = f end
function Frame:GetScript(k) return self.scripts[k] end
function Frame:SetAttribute(k, v) self.attrs[k] = v end
function Frame:GetAttribute(k) return self.attrs[k] end
function Frame:Show() local was = self.shown; self.shown = true; if not was and self.scripts.OnShow then self.scripts.OnShow(self) end end
function Frame:Hide() self.shown = false end
function Frame:IsShown() return self.shown end
function Frame:SetText(t) self.text = t end
function Frame:GetText() return self.text end
function Frame:RegisterEvent(e) self.events[e] = true end
function Frame:RegisterUnitEvent(e) self.events[e] = true end
function Frame:GetName() return self.name end
function Frame:SetPoint(...)
  self.point = { ... }
  local ps = rawget(self, "points") or {}
  ps[#ps + 1] = self.point
  rawset(self, "points", ps)
end
function Frame:ClearAllPoints() self.point = nil; rawset(self, "points", nil) end
function Frame:GetPoint() return "CENTER", nil, "CENTER", 0, 0 end
function CreateFrame(kind, name, parent, template)
  -- T.badTemplates[name] = true: that template is missing on this client, as CreateFrame errors then
  if template and T.badTemplates then
    for t in string.gmatch(template, "[^,%s]+") do
      if T.badTemplates[t] then error("CreateFrame: Couldn't find inherited node \"" .. t .. "\"") end
    end
  end
  local f = T.stub()
  f.kind, f.template, f.parent, f.name = kind, template, parent, name
  if template and (string.find(template, "ButtonFrameTemplate") or string.find(template, "PortraitFrameTemplate")) then
    f.portrait, f.TitleText, f.Inset = T.stub(), T.stub(), T.stub()
    if not T.noCloseButton then f.CloseButton = T.stub() end
  end
  if name then _G[name] = f end
  T.frames = T.frames or {}; T.frames[#T.frames + 1] = f
  return f
end
UIParent = T.stub()
DEFAULT_CHAT_FRAME = T.stub()
TradeFrame = T.stub(); TradeFrame.shown = false
GameTooltip = T.stub()
BackdropTemplateMixin = {}

-- game state
T.party = {}         -- party1.. names
T.visible = {}       -- [unit] = bool
T.near = {}          -- [unit] = bool
T.tradeMoney = 0
T.npc = nil
T.restricted = true
T.channels = { { 1, "General - Ironforge", 1 }, { 2, "Trade - City", 2 } }

function GetBuildInfo() return "1.16.1", "1", "Nov 2026", 11601 end
function GetTime() return T.time end
function time(tt) if tt then return os.time(tt) end return math.floor(T.time + (T.wallOffset or 0)) end
function date(f, ts) return os.date(f, ts or math.floor(T.time)) end
function print(...) local t = {} for i = 1, select("#", ...) do t[#t + 1] = tostring(select(i, ...)) end T.prints[#T.prints + 1] = table.concat(t, " ") end
function strtrim(s) return (string.gsub(s, "^%s*(.-)%s*$", "%1")) end
C_Timer = {
  After = function(d, f) T.timers[#T.timers + 1] = f end,
  NewTicker = function(d, f) T.tick = f; return {} end,
}
function T.runTimers() local t = T.timers; T.timers = {}; for _, f in ipairs(t) do f() end end
function IsPlayerSpell(id) return id == 11417 or id == 11418 or id == 11420 end
function GetSpellInfo(id)
  local n = { [11417] = "Portal: Orgrimmar", [11418] = "Portal: Undercity", [11420] = "Portal: Thunder Bluff" }
  return n[id]
end
function GetItemCount(id) return id == 17032 and 12 or 0 end
function UnitName(u)
  if u == "player" then return "Mage" end
  if u == "NPC" then return T.npc end
  local i = string.match(u, "^party(%d)$")
  return i and T.party[tonumber(i)] or nil
end
function GetNumGroupMembers() return #T.party > 0 and #T.party + 1 or 0 end
function IsInGroup() return #T.party > 0 end
function IsInRaid() return false end
function UnitIsGroupLeader() return true end
function UnitIsVisible(u) return T.visible[u] ~= false end
function CheckInteractDistance(u, i) return T.near[u] == true end
function InCombatLockdown() return false end
function GetCVarBool() return false end
function GetTargetTradeMoney() return T.tradeMoney end
function InviteUnit(n) call("InviteUnit", n) end
function UninviteUnit(n) call("UninviteUnit", n) end
function InitiateTrade(u) call("InitiateTrade", u) end
function AcceptTrade() call("AcceptTrade") end
function PlaySound(id) call("PlaySound", id) end
function IsShiftKeyDown() return T.shift and true or false end
function SendChatMessage(text, kind, lang, target) call("SendChatMessage", text, kind, target) end
function ChatFrame_OpenChat(text) call("OpenChat", text) end
function GetChannelName(i)
  local c = T.channels[i]
  if c then return c[1], c[2] end
  return 0, nil
end
C_ChatInfo = {
  AreOutgoingAddonChatMessagesRestricted = function() return T.restricted end,
  GetChannelInfoFromIdentifier = function(name)
    for _, c in ipairs(T.channels) do if c[2] == name then return { zoneChannelID = c[3] } end end
  end,
}
C_Map = { GetBestMapForUnit = function(u) return u == "player" and 1454 or (T.maps and T.maps[u]) or 1454 end }
SlashCmdList = {}
SOUNDKIT = { READY_CHECK = 8960 }
ERR_TRADE_COMPLETE = "Trade complete."
ERR_ALREADY_IN_GROUP_S = "%s is already in a group."
ERR_DECLINE_GROUP_S = "%s declines your group invitation."
ERR_BAD_PLAYER_NAME_S = "Cannot find player '%s'."
ERR_PLAYER_WRONG_FACTION = "Target is unfriendly."

function T.fire(ev, ...)
  for _, f in ipairs(T.frames) do
    local h = f.scripts.OnEvent
    if h and (f.events[ev] or ev == "ADDON_LOADED" or ev == "PLAYER_LOGIN") then h(f, ev, ...) end
  end
end

UISpecialFrames = {}
tinsert = table.insert
T.merchant = {}
function GetMerchantNumItems() return #T.merchant end
function GetMerchantItemLink(i) return T.merchant[i] and T.merchant[i].link end
function GetMerchantItemInfo(i) local m = T.merchant[i]; return "Rune of Portals", 1, m.price, m.qty end

StaticPopupDialogs = {}
function StaticPopup_Show(which) T.popup = which end

T.class = T.class or "MAGE"
function UnitClass(u) return (T.class == "MAGE" and "Mage" or "Warrior"), T.class, 1 end
function Frame:UnregisterAllEvents() self.events = {} end

function Frame:SetChecked(v) self.checked = v end
function Frame:GetChecked() return self.checked end

-- Forever: other units give first name and surname apart
local function split(n) if not n then return nil end local a, b = string.match(n, "^(%S+) (.+)$"); if a then return a, b end; return n end
function UnitName(u)
  if u == "player" then return "Mage" end
  if u == "NPC" then return split(T.npc) end
  local i = string.match(u, "^party(%d)$")
  return split(i and T.party[tonumber(i)] or nil)
end

function Frame:SetSize(w, h)
  self.w, self.h = w, h
  if self.scripts.OnSizeChanged then self.scripts.OnSizeChanged(self, w, h) end
end
function Frame:GetSize() return rawget(self, "w") or 100, rawget(self, "h") or 100 end
function Frame:SetWidth(w) self.w = w end
function Frame:SetHeight(h) self.h = h end
function Frame:GetWidth() return rawget(self, "w") or 100 end
function Frame:GetHeight() return rawget(self, "h") or 100 end
function Frame:GetFrameLevel() return 1 end
function Frame:StartSizing() T.sizing = self end
T.combat = false
function InCombatLockdown() return T.combat end

-- art, classes, the minimap
RAID_CLASS_COLORS = {
  MAGE = { r = 0.25, g = 0.78, b = 0.92, colorStr = "ff3fc7eb" },
  WARRIOR = { r = 0.78, g = 0.61, b = 0.43, colorStr = "ffc69b6d" },
  PRIEST = { r = 1, g = 1, b = 1, colorStr = "ffffffff" },
  ROGUE = { r = 1, g = 0.96, b = 0.41 },
}
function SetPortraitToTexture(tex, path) tex.portraitPath = path end
C_Spell = { GetSpellTexture = function(id) return "tex:" .. tostring(id) end }
T.guids = {}   -- [guid] = class file
function GetPlayerInfoByGUID(guid) local c = T.guids[guid]; if c then return c, c, "Human", "Human", 2, "x", "" end end
Minimap = T.stub()

-- where you stand, and map names
T.zone = "Orgrimmar"
function GetRealZoneText() return T.zone end
T.mapNames = { [1454] = "Orgrimmar", [1440] = "Ashenvale", [1458] = "Undercity" }
C_Map.GetMapInfo = function(id) local n = T.mapNames[id]; if n then return { mapID = id, name = n } end end

-- /who: what was sent, the results, and the Who window's frame
T.whoSent, T.who = {}, {}
C_FriendList = {
  SendWho = function(filter) T.whoSent[#T.whoSent + 1] = filter end,
  SetWhoToUi = function(v) T.whoToUi = v end,
  GetNumWhoResults = function() return #T.who, #T.who end,
  GetWhoInfo = function(i) return T.who[i] end,
}
FriendsFrame = T.stub(); FriendsFrame.shown = false; FriendsFrame.events.WHO_LIST_UPDATE = true
function Frame:UnregisterEvent(e) self.events[e] = nil end
function hooksecurefunc(t, k, f)
  if type(t) == "string" then t, k, f = _G, t, k end
  local orig = t[k]
  t[k] = function(...) local r = { orig(...) }; f(...); return unpack(r) end
end
function T.setWho(...)
  T.who = {}
  for i = 1, select("#", ...), 2 do T.who[#T.who + 1] = { fullName = select(i, ...), area = select(i + 1, ...) } end
end

-- frame trees and hooked scripts (the Stats /who rides on clicks)
function Frame:GetChildren()
  local out = {}
  for _, f in ipairs(T.frames or {}) do if rawget(f, "parent") == self then out[#out + 1] = f end end
  return unpack(out)
end
function Frame:HookScript(k, fn)
  -- the client turns the mouse on for a frame given a mouse script (it then catches clicks and drags)
  if string.find(k, "^OnMouse") or k == "OnEnter" or k == "OnLeave" then rawset(self, "mouse", true) end
  local h = rawget(self, "hooks") or {}
  rawset(self, "hooks", h)
  h[k] = h[k] or {}
  table.insert(h[k], fn)
end
function Frame:IsProtected()
  local t = rawget(self, "template")
  local p = type(t) == "string" and string.find(t, "Secure") ~= nil
  return p, p
end
function T.mouseDown(f)
  local s = f.scripts.OnMouseDown
  if s then s(f, "LeftButton") end
  local h = rawget(f, "hooks")
  for _, fn in ipairs(h and h.OnMouseDown or {}) do fn(f, "LeftButton") end
end

function Frame:EnableMouse(v) rawset(self, "mouse", v and true or false) end
function Frame:IsMouseEnabled()
  local m = rawget(self, "mouse")
  if m == nil then local k = rawget(self, "kind"); return k == "Button" or k == "CheckButton" end
  return m
end

-- every frame that listens to an event (the Who window, the LFG tool, ...)
function GetFramesRegisteredForEvent(ev)
  local out = {}
  for _, f in ipairs(T.frames or {}) do if f.events[ev] then out[#out + 1] = f end end
  if FriendsFrame and FriendsFrame.events[ev] then out[#out + 1] = FriendsFrame end
  return unpack(out)
end
function Frame:IsEventRegistered(e) return self.events[e] == true end
function Frame:IsVisible() return self.shown end
