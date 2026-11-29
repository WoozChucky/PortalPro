import sys, pathlib
import lupa.lua51 as L
import lupa.lua51 as _lupa   # L is reused for the ledger below

here = pathlib.Path(__file__).parent
addon = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else here.parent
HARNESS = (here / "harness.lua").read_text(encoding="utf-8")

def toc_files():
    """The .lua files the game loads, in the .toc's order."""
    out = []
    for line in (addon / "PortalPro.toc").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and line.lower().endswith(".lua"):
            out.append(line.replace("\\", "/"))
    return out
FILES = toc_files()

def runtime(harness=None, pre=""):
    """A fresh game: the fake API, then every file of the .toc sharing one private table, as the game does."""
    lua = _lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(pre + "\n" + (harness if harness is not None else HARNESS))
    lua.execute("T.baseGlobals = {}; for k in pairs(_G) do T.baseGlobals[k] = true end")
    load = lua.eval("function(src, path, ns) local f, e = loadstring(src, path); if not f then error(e) end; f('PortalPro', ns) end")
    ns = lua.table()
    for f in FILES:
        load((addon / f).read_text(encoding="utf-8"), f, ns)
    lua.globals().T.ns = ns
    return lua

lua = runtime()

fails = 0
def check(name, ok, extra=""):
    global fails
    print(("PASS " if ok else "FAIL ") + name + (("  -- " + str(extra)) if extra and not ok else ""))
    if not ok: fails += 1

T = lua.globals().T
PP = lua.globals().PortalPro
fire = T.fire

def called(name):
    return [list(c.values()) for c in T.called(name).values()]

def advance(sec):
    T.time = T.time + sec

fire("ADDON_LOADED", "PortalPro")
fire("PLAYER_LOGIN")
check("login prints ready", any("Ready: 3 portals" in p for p in T.prints.values()), list(T.prints.values()))
check("cast button defaults to a known portal", lua.globals().PortalProCastButton.attrs["spell"] == "Portal: Undercity", lua.globals().PortalProCastButton.attrs["spell"])

# --- detection table
ci = PP._test.channelIntent
clean = PP._test.clean
cases = [
    ("WTB port to darn", True, "darn"),
    ("LF mage port to IF pls", True, "if"),
    ("any mage around for a portal to stormwind?", True, "sw"),
    ("port sw", True, "sw"),
    ("need portal", True, None),
    ("WTS Portals to SW/IF/Darn - 1g, whisper me", False, None),
    ("selling ports to darn, tips welcome", False, None),
    ("anyone selling port to darn?", True, "darn"),
    ("LFM SM cath need mage", False, None),
    ("if anyone wants to group for SM whisper me", False, None),
    ("report this guy for spam", False, None),
    ("LF tank for deadmines", False, None),
    ("can someone port me to Darnassus", True, "darn"),
    ("port to org", True, "org"),
    ("anyone with port to thunder bluff?", True, "tb"),
    # another mage's ad with no "WTS" in it
    ("UC PORTAL AVAILABLE 50s :)", False, None),
    ("portals up! org uc tb 30s", False, None),
    ("Portal to UC 1g", False, None),
    ("free portals to org", False, None),
    ("ports open to all cities", False, None),
    ("offering portals to UC", False, None),
    # a buyer who names a price stays a buyer
    ("WTB port to uc 50s", True, "uc"),
    ("LF port to org paying 1g", True, "org"),
    ("port to uc? 50s", True, "uc"),
    # where they are isn't where they want to go
    ("WTB port from TB - UC", True, "uc"),
    ("WTB port from tb to uc", True, "uc"),
    ("LF port uc from tb", True, "uc"),
    ("wtb port tb > uc", True, "uc"),
    ("wtb port tb -> org", True, "org"),
    ("in tb, need port to uc", True, "uc"),
    ("in tb need uc port", True, "uc"),
    ("anyone port from org?", True, None),
    ("LF port to org from uc", True, "org"),
]
for line, want, city in cases:
    r = ci(clean(line)); ok, c = (r[0], r[1]) if isinstance(r, tuple) else (r, None)
    got_city = c.key if c else None
    check(f"chat '{line}' -> {want},{city}", bool(ok) == want and (not want or got_city == city), (ok, got_city))

wi = PP._test.whisperIntent
for line, want, city in [("inv", True, None), ("inv darn", True, "darn"), ("darn", True, "darn"), ("how much?", "price", None),
                         ("hey whats up", False, None), ("port to if please", True, "if"), ("IF", True, "if")]:
    r = wi(clean(line))
    ok, c = (r[0], r[1]) if isinstance(r, tuple) else (r, None)
    got_city = c.key if c else None
    check(f"whisper '{line}' -> {want},{city}", ok == want and got_city == city, (ok, got_city))

pm = PP._test.parseMoney
for s, v in [("1g50s", 15000), ("1.5g", 15000), ("150s", 15000), ("75c", 75), ("2", 20000), ("1g 50s", 15000), ("abc", None), ("0", 0)]:
    check(f"parseMoney {s}", pm(s) == v, pm(s))
check("money 15075", PP._test.money(15075) == "1g 50s 75c", PP._test.money(15075))

# --- a sale, start to end
fire("CHAT_MSG_CHANNEL", "WTB port to uc pls", "Bob-Forever", "", "2. Trade - City", "", "", 2, 2, "Trade - City")
check("buyer invited from trade chat", ["InviteUnit", "Bob"] in called("InviteUnit"), called("InviteUnit"))
check("sound on new buyer", len(called("PlaySound")) == 1)
check("no whisper on restricted realm", len(called("SendChatMessage")) == 0)

fire("CHAT_MSG_CHANNEL", "WTB port to uc pls", "Bob-Forever", "", "2. Trade - City", "", "", 2, 2, "Trade - City")
check("no second invite within 30 s", len(called("InviteUnit")) == 1)

T.party[1] = "Bob"
fire("GROUP_ROSTER_UPDATE")
check("cast button set to Undercity", lua.globals().PortalProCastButton.attrs["spell"] == "Portal: Undercity", lua.globals().PortalProCastButton.attrs["spell"])

advance(2); T.tick()
check("no trade when out of range", len(called("InitiateTrade")) == 0)
T.near["party1"] = True
T.tick()
check("no trade by itself in range", len(called("InitiateTrade")) == 0, called("InitiateTrade"))
lua.globals().PortalPro.togglePanel(True); T.ns.refresh()
_r = [T.ns.rows[i] for i in range(1, 21) if lua.eval("rawget")(T.ns.rows[i], "buyer") is not None and lua.eval("rawget")(T.ns.rows[i], "buyer").key == "bob"][0]
_r.scripts.OnClick(_r, "LeftButton")
check("trade opened when in range", ["InitiateTrade", "party1"] in called("InitiateTrade"), called("InitiateTrade"))

T.npc = "Bob"; TradeFrame = lua.globals().TradeFrame; TradeFrame.shown = True
fire("TRADE_SHOW")
T.tradeMoney = 2500
fire("TRADE_MONEY_CHANGED")
dock = lua.globals().PortalProDock
st = T.ns.dockState()
check("dock shows with the trade", dock is not None and dock.shown)
check("dock: city and payment", st.city.key == "uc" and st.owed == 5000 and st.got == 2500 and not st.paid, (st.owed, st.got))
check("dock cast matches panel cast", lua.globals().PortalProDockCast.attrs["spell"] == "Portal: Undercity"
      and lua.globals().PortalProDockCast.attrs["spell"] == lua.globals().PortalProCastButton.attrs["spell"])
PP.accept()
check("underpaid: first accept press only warns", len(called("AcceptTrade")) == 0)
T.tradeMoney = 5000
fire("TRADE_MONEY_CHANGED")
check("dock: paid", T.ns.dockState().paid == True)
PP.accept()
check("paid: accept goes through", len(called("AcceptTrade")) == 1)
TradeFrame.shown = False
fire("TRADE_CLOSED")
fire("UI_INFO_MESSAGE", 0, "Trade complete.")
fire("CHAT_MSG_SYSTEM", "Trade complete.")
db = lua.globals().PortalProDB
check("gold counted once", db.totals.income == 5000 and db.totals.trades == 1, (db.totals.income, db.totals.trades))
party = [c for c in called("SendChatMessage") if c[2] == "PARTY"]
check("thank-you sent to party", len(party) == 1 and party[0][1] == "Thank you Bob! Received 50s for the portal to Undercity.", party)
fire("CHAT_MSG_PARTY", party[0][1], "Mage")
check("own party line came back: direct mode", db.partyMode == "direct", db.partyMode)

advance(1)
fire("UNIT_SPELLCAST_SUCCEEDED", "player", "guid", 11418)
check("portal counted with rune cost", db.totals.casts == 1 and db.totals.runeCost == 2000, (db.totals.casts, db.totals.runeCost))
advance(1); T.tick()
check("no kick while buyer still here", len(called("UninviteUnit")) == 0)
T.visible["party1"] = False
T.tick(); advance(1.1); T.tick()
check("buyer kicked after going through", ["UninviteUnit", "Bob"] in called("UninviteUnit"), called("UninviteUnit"))
check("served counted, not short", db.totals.served == 1 and db.totals.short == 0, (db.totals.served, db.totals.short))

# --- ad on restricted realm -> chat box
SlashCmdList = lua.globals().SlashCmdList
db.adAt = 0
PP.postAd(); T.runTimers()
oc = called("OpenChat")
oc = [c for c in oc if c[1].startswith("/2")]
check("ad goes into chat box as /2", len(oc) == 1 and oc[0][1].startswith("/2 WTS Portals Org -> UC / TB - 50s each."), oc)
PP.postAd(); T.runTimers()
check("ad cooldown holds", len([c for c in called("OpenChat") if c[1].startswith("/2")]) == 1)

# --- unrestricted realm: ad and whisper go direct
T.restricted = False
advance(61)
PP.postAd()
sc = called("SendChatMessage")
sc = [c for c in sc if c[2] == "CHANNEL"]
check("ad sent direct when allowed", len(sc) == 1 and sc[0][2] == "CHANNEL" and sc[0][3] == 2, sc)
fire("CHAT_MSG_WHISPER", "inv tb", "Ann-Forever")
sc = called("SendChatMessage")
check("whisper buyer invited + replied", ["InviteUnit", "Ann"] in called("InviteUnit") and sc[-1][2] == "WHISPER" and "Thunder Bluff" in sc[-1][1], sc[-1])
fire("CHAT_MSG_WHISPER", "port to darn", "Cid-Forever")
check("city we can't do: no invite", ["InviteUnit", "Cid"] not in called("InviteUnit"))
fire("CHAT_MSG_SYSTEM", "Ann declines your group invitation.")
ann = T.ns.buyers["ann"]
check("decline noted", ann is not None and ann.state == "declined", ann and ann.state)
fire("CHAT_MSG_SYSTEM", "Cannot find player 'Cid'.")
check("unknown player dropped", T.ns.buyers["cid"] is None)

# --- slash commands
SlashCmdList.PORTALPRO("price 2g")
check("/pp price", db.price == 20000)
SlashCmdList.PORTALPRO("price darn 3g")
check("/pp price darn", db.cityPrice["darn"] == 30000)
SlashCmdList.PORTALPRO("test WTB port to darn")
check("/pp test prints", "buyer" in T.prints[len(T.prints)], T.prints[len(T.prints)])
SlashCmdList.PORTALPRO("stats")
SlashCmdList.PORTALPRO("help")
SlashCmdList.PORTALPRO("kick")
check("/pp kick toggles", db.autoKick == False)

# --- ledger: tip, unpaid, late payment, net, vendor price, reset
SlashCmdList.PORTALPRO("price 50s")
T.restricted = True
advance(200)
def sale_trade(name, amount):
    T.npc = name; TradeFrame.shown = True
    fire("TRADE_SHOW"); T.tradeMoney = amount; fire("TRADE_MONEY_CHANGED")
    TradeFrame.shown = False; fire("TRADE_CLOSED"); fire("UI_INFO_MESSAGE", 0, "Trade complete.")
fire("CHAT_MSG_CHANNEL", "WTB port to tb", "Dan-Forever", "", "2. Trade - City", "", "", 2, 2, "Trade - City")
T.party[1] = "Dan"; T.visible["party1"] = True
fire("GROUP_ROSTER_UPDATE")
db.partyMode = None
sale_trade("Dan", 7000)
party = [c for c in called("SendChatMessage") if c[2] == "PARTY"]
check("tip in thank-you", party[-1][1] == "Thank you Dan! Received 70s for the portal to Thunder Bluff (incl. 20s tip - much appreciated!).", party[-1])
advance(3.5); T.tick(); T.runTimers()
boxp = [c for c in called("OpenChat") if c[1].startswith("/p ")]
check("no echo: falls back to chat box", db.partyMode == "box" and len(boxp) == 1 and "Dan" in boxp[0][1], (db.partyMode, boxp))
L = db.ledger; last = L[len(L)]
check("tip recorded (7000 paid on 50s price)", last.k == "trade" and last.g == 7000 and last.tip == 2000, (last.k, last.g, last.tip))
fire("CHAT_MSG_CHANNEL", "port to tb pls", "Eve-Forever", "", "2. Trade - City", "", "", 2, 2, "Trade - City")
T.party[2] = "Eve"; T.visible["party2"] = True
fire("GROUP_ROSTER_UPDATE")
advance(1); fire("UNIT_SPELLCAST_SUCCEEDED", "player", "g", 11420)
last = db.ledger[len(db.ledger)]
check("cast entry: 2 buyers at the portal", last.k == "cast" and last.b == 2 and last.r == 2000, (last.k, last.b, last.r))
T.visible["party1"] = False; T.visible["party2"] = False
T.tick(); advance(1.1); T.tick()
check("Eve through unpaid", db.totals.unpaid == 1 and db.totals.short == 5000, (db.totals.unpaid, db.totals.short))
nparty = len([c for c in called("SendChatMessage") if c[2] == "PARTY"]) + len([c for c in called("OpenChat") if c[1].startswith("/p ")])
sale_trade("Eve", 5000)
check("no party line for a buyer no longer in group", nparty == len([c for c in called("SendChatMessage") if c[2] == "PARTY"]) + len([c for c in called("OpenChat") if c[1].startswith("/p ")]))
check("Eve paid late: short cleared", db.totals.unpaid == 0 and db.totals.short == 0, (db.totals.unpaid, db.totals.short))
check("income 17000, runes 4000", db.totals.income == 17000 and db.totals.runeCost == 4000 and db.totals.tips == 2000, (db.totals.income, db.totals.runeCost, db.totals.tips))
sale_trade("Stranger", 9000)
check("trade with a non-buyer ignored", db.totals.income == 17000)
T.merchant[1] = lua.table(link="|cffffffff|Hitem:17032::::::::60:::::|h[Rune of Portals]|h|r", price=1800, qty=1)
fire("MERCHANT_SHOW")
check("rune cost read from vendor", db.runeCost == 1800, db.runeCost)
PP.toggleLedger()
lf = lua.globals().PortalProLedger
check("ledger window shows", lf.shown == True)
texts = [lf.rows[i].text or "" for i in range(1, 13)]
check("ledger lists Eve's late payment first", "Eve paid" in texts[0], texts[:3])
check("ledger net all-time tile", "1g 30s" in (lf.tiles[3].value.text or ""), lf.tiles[3].value.text)
SlashCmdList.PORTALPRO("stats")
check("/pp stats prints net", any("net 1g 30s" in p for p in T.prints.values()), list(T.prints.values())[-3:])
SlashCmdList.PORTALPRO("ledger reset")
check("reset asks first", len(db.ledger) > 0)
SlashCmdList.PORTALPRO("ledger reset")
check("reset second time clears", len(db.ledger) == 0 and db.totals.income == 0)
fire("TRADE_SHOW"); T.npc = "Dan"
SlashCmdList.PORTALPRO("price 50s")
fire("CHAT_MSG_CHANNEL", "WTB port to uc", "Fay-Forever", "", "2. Trade - City", "", "", 2, 2, "Trade - City")
T.party[1] = "Fay"; fire("GROUP_ROSTER_UPDATE"); sale_trade("Fay", 3000); T.runTimers(); advance(1.5); T.tick(); T.runTimers()
boxp = [c for c in called("OpenChat") if c[1].startswith("/p ")]
check("box mode: short trade says so", boxp[-1][1] == "/p Fay: received 30s - still 20s short of the 50s price.", boxp[-1])
SlashCmdList.PORTALPRO("thanks Cheers {name}, got {got}!")
check("/pp thanks custom text", db.thanksText == "Cheers {name}, got {got}!" and "Cheers Bob, got 1g" not in T.prints[len(T.prints)] and "Cheers Bob, got 60s!" in T.prints[len(T.prints)], T.prints[len(T.prints)])
SlashCmdList.PORTALPRO("thanks off")
check("/pp thanks off", db.thanks == False)
check("new entry after reset", len(db.ledger) == 1)
lua.globals().StaticPopupDialogs.PORTALPRO_RESET_LEDGER.OnAccept()
check("reset button popup clears ledger", len(db.ledger) == 0 and db.totals.income == 0)
SlashCmdList.PORTALPRO("runecost 18s")
check("/pp runecost", db.runeCost == 1800)

# --- messages window
SlashCmdList.PORTALPRO("thanks reset")
SlashCmdList.PORTALPRO("thanks on")
SlashCmdList.PORTALPRO("messages")
mf = lua.globals().PortalProMessages

_anch = lua.eval("function(o, r) local ps = o and rawget(o, 'points') or {} for _, p in ipairs(ps) do if rawequal(p[2], r) then return true end end return false end")
def anchored_to(obj, rel): return bool(_anch(obj, rel))
check("messages tab: tokens line sits under its preview", anchored_to(mf.ad.tk, mf.ad.pv) and anchored_to(mf.thanks.tk, mf.thanks.pv))
check("messages tab: thank-you editor starts under the ad editor", anchored_to(mf.thanks.label, mf.ad.tk))
check("messages window opens", mf.shown == True)
eb = mf.ad.eb
check("ad box shows the standard template", eb.text == 'WTS Portals {route} - {price} each. Whisper me "inv" + the city!', eb.text)
check("ad preview filled", "WTS Portals Org -> UC / TB - 50s each." in mf.ad.pv.text, mf.ad.pv.text)
eb.text = "Portals {route} only {price}!"; eb.scripts.OnTextChanged(eb)
check("ad preview live", "Portals Org -> UC / TB only 50s!" in mf.ad.pv.text, mf.ad.pv.text)
eb.scripts.OnEditFocusLost(eb)
check("ad saved", db.ad == "Portals {route} only {price}!", db.ad)
db.adAt = 0; T.restricted = True; PP.postAd(); T.runTimers()
check("saved ad is what gets posted", called("OpenChat")[-1][1] == "/2 Portals Org -> UC / TB only 50s!", called("OpenChat")[-1])
eb.text = "junk"; eb.scripts.OnEscapePressed(eb)
check("Escape undoes the edit", eb.text == "Portals {route} only {price}!" and db.ad == "Portals {route} only {price}!", (eb.text, db.ad))
eb.text = "x" * 250 + " {route}"; eb.scripts.OnTextChanged(eb)
check("too long warned", "too long for chat" in mf.ad.pv.text)
eb.text = 'WTS Portals {route} - {price} each. Whisper me "inv" + the city!'; eb.scripts.OnEditFocusLost(eb)
check("back to the standard text clears the custom ad", db.ad is None, db.ad)
eb.text = "   "; eb.scripts.OnEditFocusLost(eb)
check("empty ad = standard", db.ad is None and eb.text.startswith("WTS Portals {route}"))
tb = mf.thanks.eb
check("thanks box shows the standard template", tb.text == "Thank you {name}! Received {got} for the portal to {city}{tip}.", tb.text)
tb.text = "Ty {name}, got {got}{tip}"; tb.scripts.OnTextChanged(tb); tb.scripts.OnEditFocusLost(tb)
check("thanks saved + preview", db.thanksText == "Ty {name}, got {got}{tip}" and "Ty Bob, got 60s (incl. 10s tip" in mf.thanks.pv.text, (db.thanksText, mf.thanks.pv.text))
cb = mf.thanksCheck
check("checkbox shows thanks on", cb.checked == True)
cb.checked = False; cb.scripts.OnClick(cb)
check("checkbox turns thanks off", db.thanks == False)
cb.checked = True; cb.scripts.OnClick(cb)
check("checkbox turns thanks on", db.thanks == True)

# --- resizing: one window, its pages follow its size
pnl = lua.globals().PortalProPanel
pnl.SetSize(pnl, 460, 420); low = pnl.visibleRows
pnl.SetSize(pnl, 460, 640); high = pnl.visibleRows
check("taller window shows more buyer rows", 1 <= low < high, (low, high))
check("top buttons share the width", pnl.ad.w == pnl.accept.w and pnl.ad.w > 100, (pnl.ad.w, pnl.accept.w))
pnl.grip.scripts.OnMouseDown(pnl.grip, "LeftButton"); pnl.grip.scripts.OnMouseUp(pnl.grip)
check("window size saved", db.frames.main.w == 460 and db.frames.main.h == 640, db.frames.main and (db.frames.main.w, db.frames.main.h))
T.combat = True; T.sizing = None
pnl.grip.scripts.OnMouseDown(pnl.grip, "LeftButton")
check("no window resize in combat", T.sizing is None)
T.combat = False
lf = lua.globals().PortalProLedger
pnl.SetSize(pnl, 460, 420); few = lf.visible
pnl.SetSize(pnl, 460, 700); more = lf.visible
check("taller window shows more ledger history", few < more, (few, more))

import lupa.lua51 as LUPA
# --- Forever surnames: "Nx Thearabian" yells, joins, trades, goes through
T.party[1] = None; T.party[2] = None; fire("GROUP_ROSTER_UPDATE")
nInv = len(called("InviteUnit"))
advance(400); T.tick()
fire("CHAT_MSG_YELL", "WTB UC PORTAL", "Nx Thearabian")
check("surname buyer invited by full name", called("InviteUnit")[-1] == ["InviteUnit", "Nx Thearabian"], called("InviteUnit")[-1])
T.party[1] = "Nx Thearabian"; T.visible["party1"] = True; T.near["party1"] = True
fire("GROUP_ROSTER_UPDATE")
check("surname buyer seen in group", lua.eval("PortalPro").castCity.key == "uc")
advance(2); T.tick(); T.ns.refresh()
_r = [T.ns.rows[i] for i in range(1, 21) if lua.eval("rawget")(T.ns.rows[i], "buyer") is not None and lua.eval("rawget")(T.ns.rows[i], "buyer").key == "nx thearabian"][0]
_r.scripts.OnClick(_r, "LeftButton")
check("trade opened with surname buyer", called("InitiateTrade")[-1] == ["InitiateTrade", "party1"])
before = db.totals.income
sale_trade("Nx Thearabian", 5000)
check("surname buyer's payment counted", db.totals.income == before + 5000, (before, db.totals.income))

# --- one window with tabs: Buyers / Messages / Ledger
SL = lua.globals().SlashCmdList.PORTALPRO
pages = {"buyers": lua.globals().PortalProBuyers, "messages": lua.globals().PortalProMessages, "ledger": lua.globals().PortalProLedger}
def shown_pages(): return sorted(k for k, f in pages.items() if f is not None and f.shown)
pnl = lua.globals().PortalProPanel
SL("ledger")
check("/pp ledger shows ledger tab", pnl.shown and shown_pages() == ["ledger"], (pnl.shown, shown_pages()))
SL("messages")
check("tabs: one page at a time", shown_pages() == ["messages"], shown_pages())
SL("messages")
check("/pp messages again hides the window", not pnl.shown)
SL("")
check("/pp shows it on the Buyers tab", pnl.shown and shown_pages() == ["buyers"], shown_pages())

# --- buyer rows: class colour, the city's portal icon
def row_for(key):
    for i in range(1, 21):
        r = T.ns.rows[i]
        if r and r.shown and r.buyer and r.buyer.key == key: return r
T.guids["Player-1-0CD"] = "PRIEST"
T.guids["Player-1-0AB"] = "MAGE"
fire("CHAT_MSG_WHISPER", "inv uc", "Holy Bread", "", "", "", "", 0, 0, "", 0, 7, "Player-1-0AB")
hb = row_for("holy bread")
check("buyer row class colour", hb is not None and "3fc7eb" in (hb.name.text or ""), hb and hb.name.text)
check("buyer row portal icon", hb is not None and hb.icon.icon == "tex:11418", hb and hb.icon.icon)
check("buyer row says city and where", hb is not None and "Undercity" in (hb.sub.text or "") and "whisper" in (hb.sub.text or ""), hb and hb.sub.text)
fire("CHAT_MSG_WHISPER", "inv tb", "Plain Jane")
pj = row_for("plain jane")
check("buyer row without GUID is white", pj is not None and "|cffffffff" in (pj.name.text or ""), pj and pj.name.text)

# --- the ledger dashboard
real = db.ledger
day0 = T.ns.dayStart()
def e(d): return lua.table_from(d)
db.ledger = lua.table(
    e({"t": day0 + 3600, "k": "trade", "n": "A", "c": "uc", "p": 5000, "g": 6000, "tip": 1000}),
    e({"t": day0 + 3700, "k": "cast", "c": "uc", "r": 2000, "b": 1}),
    e({"t": day0 - 2 * 86400, "k": "trade", "n": "B", "c": "tb", "p": 5000, "g": 5000, "tip": 0}),
    e({"t": day0 - 2 * 86400 + 60, "k": "trade", "n": "C", "c": "tb", "p": 5000, "g": 5000, "tip": 0}),
    e({"t": day0 - 9 * 86400, "k": "trade", "n": "D", "c": "org", "p": 5000, "g": 99999, "tip": 0}),
    e({"t": day0 - 3600, "k": "served", "n": "E", "c": "uc", "p": 5000, "g": 0}),
    e({"t": day0 - 1800, "k": "served", "n": "F", "c": "uc", "p": 5000, "g": 2000}),
)
days = T.ns.ledgerDays(7)
got = [(days[i].income, days[i].tips) for i in range(1, 8)]
check("ledgerDays groups by day", got[6] == (6000, 1000) and got[4] == (10000, 0) and sum(x[0] for x in got) == 16000, got)
best = T.ns.bestSellers(3)
names = [(best[i].label, best[i].count, best[i].income) for i in range(1, len(best) + 1)]
check("bestSellers by city", names[0] == ("Orgrimmar", 1, 99999) and names[1] == ("Thunder Bluff", 2, 10000), names)
n, c = T.ns.owing()
check("owing counts short and unpaid", (n, c) == (2, 8000), (n, c))
SL("ledger")
lf = lua.globals().PortalProLedger
check("ledger tab best sellers", "Orgrimmar" in (lf.best[1].text or ""), lf.best[1].text)
check("ledger tab owing line", T.ns.money(8000) in (lf.owing.text or ""), lf.owing.text)
db.ledger = real
SL("")

# --- the dock: only for portal buyers and group members; below EnchantPro's dock; combat
T.npc = "Some Stranger"; TradeFrame.shown = True; T.tradeMoney = 0
fire("TRADE_SHOW")
dock = lua.globals().PortalProDock
check("dock: not for a stranger", not dock.shown and T.ns.dockState() is None)
fire("TRADE_CLOSED")
epdock = lua.eval("CreateFrame('Frame', 'EnchantProDock')")
T.npc = "Holy Bread"
fire("TRADE_SHOW")
same = lua.eval("function(a, b) return a == b end")
check("dock sits below EnchantPro's", dock.shown and dock.point is not None and same(dock.point[2], epdock) and dock.point[1] == "TOPLEFT" and dock.point[3] == "BOTTOMLEFT",
      dock.point and (dock.point[1], dock.point[3]))
lua.globals().EnchantProDock = None
T.combat = True
fire("TRADE_CLOSED")
check("dock in combat waits", dock.shown)
T.combat = False
fire("PLAYER_REGEN_ENABLED")
check("dock hides after combat", not dock.shown)

# --- minimap button, compact bar, new-buyer pop-up
for k in list(T.ns.buyers.keys()): T.ns.buyers[k] = None
T.ns.refresh()
mm = lua.globals().PortalProMinimapButton
toast = lua.globals().PortalProToast
check("badge hidden at 0", mm is not None and not mm.badge.shown)
fire("CHAT_MSG_WHISPER", "inv uc", "Ann Toast")
check("toast on new buyer", toast.shown and "Undercity" in (toast.what.text or "") and "Ann Toast" in (toast.who.text or ""), (toast.shown, toast.what.text))
fire("CHAT_MSG_WHISPER", "inv tb", "Ben Badge")
check("badge counts buyers", mm.badge.shown and mm.badge.text.text == "2", mm.badge.text.text)
fire("CHAT_MSG_WHISPER", "inv uc", "Ann Toast")
check("toast once per buyer", toast.key == "ben badge", toast.key)
advance(7); T.runTimers()
check("toast hides after 6 s", not toast.shown)
SL("compact")
bar = lua.globals().PortalProCompact
check("compact folds", bar.shown and not pnl.shown and "2 in queue" in (bar.text.text or ""), (bar.shown, pnl.shown, bar.text.text))
SL("compact")
check("compact unfolds", not bar.shown and pnl.shown)
SL("minimap")
check("/pp minimap hides the button", not mm.shown)
SL("minimap")
check("/pp minimap shows it again", mm.shown)
T.combat = True
SL("")
check("toggle in combat waits", pnl.shown)
T.combat = False
fire("PLAYER_REGEN_ENABLED")
check("hidden after combat", not pnl.shown)
SL("")
T.combat = True
tb3 = pnl.tabs.buttons[3]
tb3.scripts.OnClick(tb3)
check("tab click in combat waits", shown_pages() == ["buyers"], shown_pages())
T.combat = False
fire("PLAYER_REGEN_ENABLED")
check("tab switches after combat", pnl.shown and shown_pages() == ["ledger"], (pnl.shown, shown_pages()))
PP.showTab("buyers")

# --- saved settings from 0.6.0 (separate windows) load cleanly
lua4 = runtime(pre="PortalProDB = { point = { 'CENTER', 'CENTER', 300, 0 }, shown = true, frames = { ledger = { point = { 'CENTER', 'CENTER', 10, 10 }, w = 430, h = 430 }, messages = { w = 480, h = 250 }, panel = { w = 300, h = 290 } } }")
lua4.globals().T.fire("ADDON_LOADED", "PortalPro"); lua4.globals().T.fire("PLAYER_LOGIN")
check("old window saves load", lua4.globals().PortalProPanel is not None and lua4.globals().PortalProPanel.tabs is not None)

# --- the code: every file in the .toc, small files, no globals beyond its own names, the shared kit in step
import re
on_disk = sorted(q.relative_to(addon).as_posix() for q in addon.rglob("*.lua")
                 if "tests" not in q.relative_to(addon).parts and not q.relative_to(addon).parts[0].startswith("."))
check("toc lists every .lua file", sorted(FILES) == on_disk, (FILES, on_disk))
new_globals = [k for k in lua.eval("function() local t = {} for k in pairs(_G) do if not T.baseGlobals[k] then t[#t + 1] = tostring(k) end end return t end")().values()
               if not re.match(r"^(PortalPro|SLASH_|BINDING_)", k)]
check("no stray globals", not new_globals, new_globals)
sizes = {f: len((addon / f).read_text(encoding="utf-8").splitlines()) for f in FILES}
check("files stay small", all(n < 700 for n in sizes.values()), sizes)
bad_art = [f for f in FILES if re.search(r'Interface\\(?!\\)', (addon / f).read_text(encoding="utf-8"))]
check("art paths keep their backslashes", not bad_art, bad_art)
check("minimap button default angle", db.ui.minimapAngle == 225, db.ui.minimapAngle)
check("compact bar default place", lua.globals().PortalProCompact.point[5] == -118, lua.globals().PortalProCompact.point[5])
sibling = addon.parent / "EnchantPro" / "UI" / "Kit.lua"
if sibling.exists():
    check("kit copies identical", (addon / "UI" / "Kit.lua").exists() and (addon / "UI" / "Kit.lua").read_bytes() == sibling.read_bytes())
else:
    print("SKIP kit copies identical (no EnchantPro next to this addon)")

# --- character without portals (under level 40): buyers listed, nobody invited
lua3 = runtime(HARNESS + "\nfunction IsPlayerSpell() return false end")
T3 = lua3.globals().T
T3.fire("ADDON_LOADED", "PortalPro"); T3.fire("PLAYER_LOGIN")
T3.fire("CHAT_MSG_YELL", "WTB UC PORTAL", "Nx Thearabian")
rows3 = lua3.globals().PortalPro
names3 = [c for c in T3.calls.values() if c[1] == "InviteUnit"]
check("no portals: nobody invited", len(names3) == 0)
check("no portals: buyer still announced", any("Nx Thearabian" in p and "no portal there" in p for p in T3.prints.values()), list(T3.prints.values()))
check("no portals: cast button says level 40", lua3.globals().PortalProCastButton.text == "No portals yet (level 40+)", lua3.globals().PortalProCastButton.text)

# --- not a mage: nothing at all
import lupa.lua51 as LUPA
lua2 = runtime(HARNESS.replace('T.class = T.class or "MAGE"', 'T.class = "WARRIOR"'), pre="T = nil")
T2 = lua2.globals().T
T2.fire("ADDON_LOADED", "PortalPro")
T2.fire("PLAYER_LOGIN")
check("warrior: no panel", lua2.globals().PortalProPanel is None)
check("warrior: no cast button", lua2.globals().PortalProCastButton is None)
check("warrior: no ticker", T2.tick is None)
T2.fire("CHAT_MSG_CHANNEL", "WTB port to uc", "Bob-Forever", "", "2. Trade - City", "", "", 2, 2, "Trade - City")
check("warrior: buyer line ignored", len([c for c in T2.calls.values() if c[1] == "InviteUnit"]) == 0)
check("warrior: silent at login", len(T2.prints) == 0, list(T2.prints.values()))
lua2.globals().SlashCmdList.PORTALPRO("price 2g")
check("warrior: /pp says mage only", "only works on a mage" in T2.prints[len(T2.prints)] and lua2.globals().PortalProDB.price == 5000)
lua2.globals().PortalPro_PostAd(); lua2.globals().PortalPro_TogglePanel(); lua2.globals().PortalPro_AcceptTrade()
check("warrior: keybinds do nothing", len(T2.calls) == 0)


# --- the queue: numbers, order, lifetime, saved, click to trade
import re as _re

def lua_src(v):
    t = LUPA.lua_type(v)
    if t == "table":
        parts = []
        for k, x in v.items():
            key = ("[%d]" % k) if isinstance(k, int) else ("[%r]" % k).replace("'", '"')
            parts.append(key + " = " + lua_src(x))
        return "{ " + ", ".join(parts) + " }"
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, (int, float)): return repr(v)
    if isinstance(v, str): return '"' + v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    return "nil"
def row_of(ns_, key, rawget_):
    for i in range(1, 21):
        r = ns_.rows[i]
        b = rawget_(r, "buyer")
        if b is not None and b.key == key: return r
    return None
lq = runtime()
GQ, TQ = lq.globals(), lq.globals().T
rg = lq.eval("rawget")
TQ.restricted = False
TQ.fire("ADDON_LOADED", "PortalPro"); TQ.fire("PLAYER_LOGIN")
NQ, qbq = TQ.ns, TQ.ns.buyers
def calledq(name): return [list(c.values()) for c in TQ.called(name).values()]
TQ.fire("CHAT_MSG_WHISPER", "inv uc pls", "Ann Zed")
TQ.time = TQ.time + 5
TQ.fire("CHAT_MSG_WHISPER", "inv tb pls", "Ben Yo")
check("queue: numbered in the order they asked", (qbq["ann zed"].n, qbq["ben yo"].n) == (1, 2), (qbq["ann zed"].n, qbq["ben yo"].n))
wl = [c[1] for c in calledq("SendChatMessage") if c[2] == "WHISPER"]
check("reply: the second hears their place", wl and "You're #2 in the queue." in wl[-1] and "in the queue" not in wl[0], wl)
TQ.time = TQ.time + 40
TQ.fire("CHAT_MSG_WHISPER", "inv uc pls", "Ann Zed")
check("queue: asking again keeps the number", qbq["ann zed"].n == 1 and NQ.place(qbq["ann zed"]) == 1)
TQ.time = TQ.time + 6 * 60
TQ.tick()
check("queue: still there after 6 minutes", qbq["ann zed"] is not None and qbq["ben yo"] is not None)
# a group member in range: no trade by itself, a click trades
TQ.party[1] = "Ben Yo"; TQ.fire("GROUP_ROSTER_UPDATE")
TQ.near["party1"] = True
TQ.time = TQ.time + 3
TQ.tick()
check("no trade opens by itself", calledq("InitiateTrade") == [], calledq("InitiateTrade"))
GQ.PortalPro.togglePanel(True)
NQ.refresh()
brow = row_of(NQ, "ben yo", rg)
check("rows: the first in range is marked", brow.marked == True and row_of(NQ, "ann zed", rg).marked == False)
brow.scripts.OnClick(brow, "LeftButton")
check("a click trades with the buyer in range", calledq("InitiateTrade") == [["InitiateTrade", "party1"]], calledq("InitiateTrade"))
TQ.fire("CHAT_MSG_SYSTEM", "Ann Zed declines your group invitation.")
n_inv = len(calledq("InviteUnit"))
arow = row_of(NQ, "ann zed", rg)
arow.scripts.OnClick(arow, "LeftButton")
check("a click on someone not in the group invites", len(calledq("InviteUnit")) == n_inv + 1, calledq("InviteUnit")[-1:])
def rname(i): return _re.sub(r"\|c[0-9a-f]{8}|\|r", "", NQ.rows[i].name.text or "")
check("rows: numbered", rname(1).startswith("#1 Ann Zed") and rname(2).startswith("#2 Ben Yo"), (rname(1), rname(2)))
for i in range(1, 26):
    TQ.fire("CHAT_MSG_CHANNEL", "WTB port to uc", "C%02d Qx" % i, "", "2. Trade - City", "", "", 2, 2, "Trade - City")
NQ.refresh()
pg = GQ.PortalProBuyers
for _ in range(3): pg.scripts.OnMouseWheel(pg, -1)
check("rows: the wheel scrolls the queue", rname(1).startswith("#4 "), rname(1))
check("bar: counts the queue", (GQ.PortalProCompact.text.text or "").startswith("27 in queue · 1 in group"), GQ.PortalProCompact.text.text)
keysq = [NQ.toggles[i].key for i in range(1, len(NQ.toggles) + 1)]
check("no Trade switch any more", "autoTrade" not in keysq, keysq)
# a client restart: GetTime starts over, the wall clock moved on 60 s
wait_before = TQ.time - qbq["ann zed"].since
TQ.fire("PLAYER_LOGOUT")
saved_wall = GQ.time()
lr = runtime(pre="PortalProDB = " + lua_src(GQ.PortalProDB))
GR, TR = lr.globals(), lr.globals().T
TR.time = 100; TR.wallOffset = saved_wall + 60 - 100
TR.fire("ADDON_LOADED", "PortalPro"); TR.fire("PLAYER_LOGIN")
qbr = TR.ns.buyers
okr = qbr["ann zed"] is not None and qbr["ben yo"] is not None
check("restore: the queue is back after a restart", okr and (qbr["ann zed"].n, qbr["ben yo"].n) == (1, 2), okr and (qbr["ann zed"].n, qbr["ben yo"].n))
check("restore: waiting time carries on", okr and abs((TR.time - qbr["ann zed"].since) - (wait_before + 60)) <= 1)
check("restore: not in the group any more", okr and qbr["ben yo"].unit is None)
sdr = okr and TR.ns.buyers["ann zed"] and lr.eval("rawget")(qbr["ann zed"], "said")
check("restore: what they wrote is kept too", bool(sdr) and sdr[1].text == "inv uc pls", sdr and len(sdr))
TR.fire("CHAT_MSG_WHISPER", "inv uc pls", "Dee Dx")
check("restore: numbers carry on", qbr["dee dx"].n == 28, qbr["dee dx"].n)
TR.time = TR.time + 7201
TR.tick()
check("queue: dropped after 2 hours without a word", qbr["ann zed"] is None and qbr["dee dx"] is None)


# --- review fixes: a paid buyer isn't dropped as quiet; a buyer you can't port for leaves
lf = runtime()
GF, TF = lf.globals(), lf.globals().T
TF.fire("ADDON_LOADED", "PortalPro"); TF.fire("PLAYER_LOGIN")
qbf = TF.ns.buyers
TF.fire("CHAT_MSG_WHISPER", "need portal", "Can Not")
TF.fire("CHAT_MSG_WHISPER", "port to darn", "Can Not")
TF.time = TF.time + 6 * 60
TF.tick()
check("a numbered buyer you then can't port for leaves after 5 minutes", qbf["can not"] is None, qbf["can not"] and (qbf["can not"].cantPort, qbf["can not"].n))
TF.fire("CHAT_MSG_WHISPER", "inv uc pls", "Pay Er")
TF.party[1] = "Pay Er"; TF.fire("GROUP_ROSTER_UPDATE")
TF.time = TF.time + 110 * 60
TF.npc = "Pay Er"; GF.TradeFrame.shown = True; TF.tradeMoney = 5000
TF.fire("TRADE_SHOW"); TF.fire("TRADE_MONEY_CHANGED")
TF.fire("UI_INFO_MESSAGE", 0, "Trade complete.")
TF.fire("TRADE_CLOSED"); GF.TradeFrame.shown = False
TF.party[1] = None; TF.fire("GROUP_ROSTER_UPDATE")
TF.time = TF.time + 11 * 60
TF.tick()
check("a buyer who paid isn't dropped as quiet", qbf["pay er"] is not None and (qbf["pay er"].paid or 0) > 0, qbf["pay er"] and qbf["pay er"].paid)


# --- hover a buyer: what they wrote and what it was read as; shift-right-click blocks them for good
lh = runtime()
GH, TH = lh.globals(), lh.globals().T
TH.fire("ADDON_LOADED", "PortalPro"); TH.fire("PLAYER_LOGIN")
qbh, rgh = TH.ns.buyers, lh.eval("rawget")
GH.PortalPro.togglePanel(True)
TH.fire("CHAT_MSG_WHISPER", "inv uc pls", "Ann Zed")
TH.fire("CHAT_MSG_CHANNEL", "need port to darn", "Can Not", "", "2. Trade", "", "", 2, 2, "Trade")
TH.ns.refresh()
def tip_of(key):
    r = row_of(TH.ns, key, rgh)
    GH.GameTooltip.text = None
    if r is not None and r.scripts.OnEnter: r.scripts.OnEnter(r)
    return rgh(GH.GameTooltip, "text") or ""
ta = tip_of("ann zed")
check("hover: the tooltip shows what they wrote and the city it was read as", "inv uc pls" in ta and "Undercity" in ta and "whisper" in ta, ta)
check("hover: lines on separate rows", "\n" in ta, ta)
tc = tip_of("can not")
check("hover: a city you can't port to shows, with where it was said", "need port to darn" in tc and "Trade" in tc and "can't" in tc, tc)
for i in range(1, 8):
    TH.fire("CHAT_MSG_WHISPER", "inv uc pls " + str(i), "Ann Zed")
sdh = rgh(qbh["ann zed"], "said") or []
check("hover: keeps the last 5 lines", len(sdh) == 5 and sdh[5].text == "inv uc pls 7", len(sdh))
ra = row_of(TH.ns, "ann zed", rgh)
TH.shift = True
if ra is not None: ra.scripts.OnClick(ra, "RightButton")
TH.shift = False
blh = rgh(GH.PortalProDB, "blocked")
check("block: shift-right-click takes them off and remembers them", qbh["ann zed"] is None and blh is not None and blh["ann zed"] is not None)
nt = len(TH.calls)
TH.fire("CHAT_MSG_WHISPER", "inv uc pls", "Ann Zed")
check("block: they're never listed again", qbh["ann zed"] is None)
check("block: no invite, no answer", not any(TH.calls[i][1] in ("SendChatMessage", "InviteUnit", "C_PartyInfo.InviteUnit") for i in range(nt + 1, len(TH.calls) + 1)),
      [TH.calls[i][1] for i in range(nt + 1, len(TH.calls) + 1)])
GH.SlashCmdList.PORTALPRO("unblock ann zed")
TH.fire("CHAT_MSG_WHISPER", "inv uc pls", "Ann Zed")
check("block: /pp unblock lets them back", qbh["ann zed"] is not None)
GH.SlashCmdList.PORTALPRO("block Some Body")
TH.fire("CHAT_MSG_WHISPER", "inv uc pls", "Some Body")
check("block: /pp block Name blocks by name", qbh["some body"] is None and GH.PortalProDB.blocked["some body"] is not None)
GH.SlashCmdList.PORTALPRO("block")
TH.ns.refresh()
rc = row_of(TH.ns, "can not", rgh)
if rc is not None: rc.scripts.OnClick(rc, "RightButton")
check("block: a plain right-click only removes", qbh["can not"] is None and GH.PortalProDB.blocked["can not"] is None)


# --- an enchant trade (EnchantPro's) with someone in the group isn't a portal sale
def group_trade(Gx, Tx, who, amount):
    Tx.party[1] = who; Tx.fire("GROUP_ROSTER_UPDATE")
    Tx.npc = who; Gx.TradeFrame.shown = True; Tx.tradeMoney = amount
    Tx.fire("TRADE_SHOW"); Tx.fire("TRADE_MONEY_CHANGED")
    dock = Tx.ns.dockState()
    Tx.fire("UI_INFO_MESSAGE", 0, "Trade complete.")
    Tx.fire("TRADE_CLOSED"); Gx.TradeFrame.shown = False
    return dock
le = runtime()
GE, TE = le.globals(), le.globals().T
TE.fire("ADDON_LOADED", "PortalPro"); TE.fire("PLAYER_LOGIN")
GE.PortalProDB.thanks = True
claimed = le.eval("{}")
GE.EnchantPro = le.eval("function(c) return { claims = function(name) return c[name] == true end } end")(claimed)
claimed["Awar Lock"] = True
n0, c0 = len(GE.PortalProDB.ledger), len(TE.calls)
dock_e = group_trade(GE, TE, "Awar Lock", 500)
party = [TE.calls[i] for i in range(c0 + 1, len(TE.calls) + 1) if TE.calls[i][1] == "SendChatMessage"]
check("enchant trade: not in PortalPro's ledger", len(GE.PortalProDB.ledger) == n0, len(GE.PortalProDB.ledger) - n0)
check("enchant trade: nothing said in party", len(party) == 0, [p[2] for p in party])
check("enchant trade: not listed as a portal buyer", TE.ns.buyers["awar lock"] is None)
check("enchant trade: no portal dock", dock_e is None)
TE.party[1] = None; TE.fire("GROUP_ROSTER_UPDATE")
n1 = len(GE.PortalProDB.ledger)
dock_p = group_trade(GE, TE, "Port Guy", 5000)
check("a group member EnchantPro doesn't know still pays for a portal", len(GE.PortalProDB.ledger) == n1 + 1 and dock_p is not None)
TE.party[1] = "Awar Lock"; TE.fire("GROUP_ROSTER_UPDATE")
TE.npc = "Awar Lock"; GE.TradeFrame.shown = True; TE.tradeMoney = 500
TE.fire("TRADE_SHOW"); TE.fire("TRADE_MONEY_CHANGED")
na = len([1 for i in range(1, len(TE.calls) + 1) if TE.calls[i][1] == "AcceptTrade"])
GE.PortalPro.accept()
nb = len([1 for i in range(1, len(TE.calls) + 1) if TE.calls[i][1] == "AcceptTrade"])
check("enchant trade: PortalPro's accept key accepts without a portal-price warning", nb == na + 1)
TE.fire("TRADE_CLOSED"); GE.TradeFrame.shown = False


# --- PortalPro.claims(name): EnchantPro asks whose a gold-only trade is
lc = runtime()
GC, TC = lc.globals(), lc.globals().T
TC.fire("ADDON_LOADED", "PortalPro"); TC.fire("PLAYER_LOGIN")
TC.fire("CHAT_MSG_WHISPER", "inv uc pls", "Ann Zed")
check("PortalPro.claims: a portal buyer", GC.PortalPro.claims("Ann Zed") is True)
TC.party[2] = "Grp Mate"; TC.fire("GROUP_ROSTER_UPDATE")
check("PortalPro.claims: someone in the group", GC.PortalPro.claims("Grp Mate") is True)
check("PortalPro.claims: a stranger isn't", GC.PortalPro.claims("Some Walkin") is False and GC.PortalPro.claims(None) is False)

# --- one-time cleanup: portal "trade" entries that were really enchant trades (both ledgers had them)
pre_d = """
EnchantProDB = { ledger = {
  { t = 1003, k = "sale", n = "Awar Lock", en = "x", mode = "mats", p = 0, g = 500, tip = 500 },
  { t = 1000, k = "pay", n = "Port Guy", g = 5000 },
  { t = 2000, k = "pay", n = "Ench Pre", g = 3000 },
  { t = 2300, k = "sale", n = "Ench Pre", en = "x", mode = "mats", p = 0, g = 0, pre = 3000, tip = 3000 },
} }
PortalProDB = { ledger = {
  { t = 1002, k = "trade", n = "Port Guy", g = 5000, tip = 0, p = 5000 },
  { t = 1004, k = "trade", n = "Awar Lock", g = 500, tip = 0, p = 5000 },
  { t = 9000, k = "trade", n = "Awar Lock", g = 5000, tip = 0, p = 5000 },
  { t = 2001, k = "trade", n = "Ench Pre", g = 3000, tip = 0, p = 5000 },
}, totals = { income = 13500, tips = 0, trades = 4, casts = 0, runeCost = 0, served = 0, short = 0, unpaid = 0 } }
"""
ld = runtime(pre=pre_d)
GD, TD = ld.globals(), ld.globals().T
TD.fire("ADDON_LOADED", "PortalPro"); TD.fire("PLAYER_LOGIN")
LD = GD.PortalProDB.ledger
kd = [(LD[i].n, LD[i].t) for i in range(1, len(LD) + 1)]
check("cleanup: an enchant trade (or an enchant prepayment) that also landed here is taken out", kd == [("Port Guy", 1002), ("Awar Lock", 9000)], kd)
check("cleanup: totals follow", GD.PortalProDB.totals.income == 10000 and GD.PortalProDB.totals.trades == 2,
      (GD.PortalProDB.totals.income, GD.PortalProDB.totals.trades))
check("cleanup: runs once", GD.PortalProDB.ledgerSplit is True)


# --- portal stats: every ask, where to and where from
ls = runtime()
GS, TS = ls.globals(), ls.globals().T
TS.fire("ADDON_LOADED", "PortalPro"); TS.fire("PLAYER_LOGIN")
def asks():
    L = GS.PortalProDB.asks
    return [(L[i].n, L[i].d, L[i].o) for i in range(1, len(L) + 1)]
def ask_of(name):
    return [a for a in asks() if a[0] == name]
TS.fire("CHAT_MSG_CHANNEL", "WTB port to org", "Ash Guy", "", "1. General - Ashenvale", "", "", 1, 1, "General - Ashenvale")
check("stats: a zone channel gives the zone", ask_of("Ash Guy") == [("Ash Guy", "org", "Ashenvale")], asks())
TS.zone = "Undercity"
TS.fire("CHAT_MSG_CHANNEL", "WTB port to tb", "Trd Guy", "", "2. Trade - City", "", "", 2, 2, "Trade - City")
check("stats: Trade -> the city you stand in", ask_of("Trd Guy") == [("Trd Guy", "tb", "Undercity")], asks())
TS.fire("CHAT_MSG_SAY", "port to org pls", "Say Guy")
check("stats: /say -> your zone", ask_of("Say Guy") == [("Say Guy", "org", "Undercity")], asks())
TS.fire("CHAT_MSG_WHISPER", "inv pls", "Wsp Guy")
check("stats: a whisper has no zone yet", ask_of("Wsp Guy") == [("Wsp Guy", None, None)], asks())
TS.fire("CHAT_MSG_WHISPER", "inv pls", "Wsp Guy")
TS.fire("CHAT_MSG_WHISPER", "uc", "Wsp Guy")
check("stats: one entry per order, the city filled in later", ask_of("Wsp Guy") == [("Wsp Guy", "uc", None)], asks())
TS.maps = ls.table_from({"party1": 1440}); TS.party[1] = "Wsp Guy"; TS.fire("GROUP_ROSTER_UPDATE")
check("stats: joining the group gives the zone", ask_of("Wsp Guy") == [("Wsp Guy", "uc", "Ashenvale")], asks())
TS.fire("CHAT_MSG_CHANNEL", "LF mage port", "Wld Guy", "", "4. World", "", "", 4, 4, "World")
check("stats: a world channel has no zone", ask_of("Wld Guy") == [("Wld Guy", None, None)], asks())
TS.maps.party2 = 1458; TS.party[2] = "Wld Guy"; TS.fire("GROUP_ROSTER_UPDATE")
TS.fire("UNIT_SPELLCAST_SUCCEEDED", "player", "guid", 11420)
TS.party[2] = None; TS.fire("GROUP_ROSTER_UPDATE")
check("stats: the portal they took is the city", ask_of("Wld Guy") == [("Wld Guy", "tb", "Undercity")], asks())
TS.fire("CHAT_MSG_WHISPER", "how much do you charge?", "Prc Guy")
check("stats: a price question isn't an ask", ask_of("Prc Guy") == [], asks())
TS.fire("CHAT_MSG_CHANNEL", "WTB port to darn", "Drn Guy", "", "1. General - Ashenvale", "", "", 1, 1, "General - Ashenvale")
check("stats: a city you can't port to counts too", ask_of("Drn Guy") == [("Drn Guy", "darn", "Ashenvale")], asks())

st = TS.ns.askStats(None)
dest = [(st.dest[i].key, st.dest[i].n) for i in range(1, len(st.dest) + 1)]
frm = [(st["from"][i].zone, st["from"][i].n) for i in range(1, len(st["from"]) + 1)]
routes = [(st.routes[i].zone, st.routes[i].key, st.routes[i].n) for i in range(1, len(st.routes) + 1)]
check("stats: totals", st.total == 6 and st.nodest == 0 and st.unknown == 0, (st.total, st.nodest, st.unknown))
check("stats: destinations ranked", dest[:2] == [("org", 2), ("tb", 2)] and sorted(dest) == sorted([("org", 2), ("tb", 2), ("uc", 1), ("darn", 1)]), dest)
check("stats: origins ranked", frm == [("Ashenvale", 3), ("Undercity", 3)], frm)
check("stats: routes", ("Ashenvale", "org", 1) in routes and ("Undercity", "tb", 2) == routes[0], routes)
check("stats: a period with nothing", TS.ns.askStats(GS.time() + 10).total == 0)

lcap = runtime(pre="PortalProDB = { asks = {} } for i = 1, 5000 do PortalProDB.asks[i] = { t = 1, n = 'x' .. i } end")
GK, TK = lcap.globals(), lcap.globals().T
TK.fire("ADDON_LOADED", "PortalPro"); TK.fire("PLAYER_LOGIN")
TK.fire("CHAT_MSG_WHISPER", "inv org", "New Guy")
AK = GK.PortalProDB.asks
check("stats: the log keeps the newest 5000", len(AK) == 5000 and AK[1].n == "x2" and AK[5000].n == "New Guy", (len(AK), AK[1].n))


# --- /who on your clicks: the zone of whoever asked by whisper or in a world channel
lw = runtime()
GW, TW = lw.globals(), lw.globals().T
TW.fire("ADDON_LOADED", "PortalPro"); TW.fire("PLAYER_LOGIN")
FF = GW.FriendsFrame
def sent(): return [TW.whoSent[i] for i in range(1, len(TW.whoSent) + 1)]
def zone_of(name):
    L = GW.PortalProDB.asks
    for i in range(len(L), 0, -1):
        if L[i].n == name: return L[i].o
TW.fire("CHAT_MSG_WHISPER", "inv org", "Who Guy")
TW.ns.whoOnClick()
check("who: a click sends one /who for the ask without a zone", sent() == ['n-"Who Guy"'], sent())
check("who: quiet - results to the addon, not the Who window", TW.whoToUi is True and FF.events.WHO_LIST_UPDATE is None)
TW.ns.whoOnClick()
check("who: one at a time", len(sent()) == 1, sent())
TW.setWho("Who Guy", "Ashenvale"); TW.fire("WHO_LIST_UPDATE")
check("who: the result is their zone", zone_of("Who Guy") == "Ashenvale", zone_of("Who Guy"))
check("who: the Who window gets its event back", FF.events.WHO_LIST_UPDATE is True and TW.whoToUi is False)
TW.time = TW.time + 6
TW.ns.whoOnClick()
check("who: nothing left to look up, nothing sent", len(sent()) == 1, sent())

# the user's own /who is theirs
TW.fire("CHAT_MSG_WHISPER", "inv uc", "Two Guy")
GW.C_FriendList.SendWho("n-bob")
n0 = len(sent())
TW.ns.whoOnClick()
check("who: not while your own /who is out", len(sent()) == n0, sent())
TW.setWho("Two Guy", "Durotar"); TW.fire("WHO_LIST_UPDATE")
check("who: your own /who's results aren't taken", zone_of("Two Guy") is None)
TW.time = TW.time + 11
TW.ns.whoOnClick()
check("who: after 10 s it looks up", sent()[-1] == 'n-"Two Guy"', sent())
GW.C_FriendList.SendWho("n-alice")
check("who: your /who while ours is out - ours is dropped, the Who window restored",
      FF.events.WHO_LIST_UPDATE is True and TW.whoToUi is False)
TW.fire("WHO_LIST_UPDATE")
check("who: ...and your results stay yours", zone_of("Two Guy") is None)

# no answer: the timer restores the Who window; two tries at most
TW.time = TW.time + 11
TW.ns.whoOnClick()
check("who: tried again", sent()[-1] == 'n-"Two Guy"' and FF.events.WHO_LIST_UPDATE is None, sent())
TW.runTimers()
check("who: no answer - the Who window gets its event back", FF.events.WHO_LIST_UPDATE is True and TW.whoToUi is False)
n1 = len(sent())
TW.time = TW.time + 6
TW.ns.whoOnClick()
check("who: two tries at most", len(sent()) == n1, sent())

# the Who window open: hands off; an ask over 10 minutes old: too late
TW.fire("CHAT_MSG_WHISPER", "inv tb", "Late Guy")
FF.shown = True
TW.ns.whoOnClick()
check("who: not while the Who window is open", len(sent()) == n1, sent())
FF.shown = False
TW.time = TW.time + 601
TW.ns.whoOnClick()
check("who: an ask over 10 minutes old isn't looked up", len(sent()) == n1, sent())
check("who: pending count", TW.ns.askStats(None).pending == 0, TW.ns.askStats(None).pending)


# --- the Stats tab: where they ask to, where from, the top routes
lt = runtime()
GT, TT = lt.globals(), lt.globals().T
TT.fire("ADDON_LOADED", "PortalPro"); TT.fire("PLAYER_LOGIN")
pnlT = GT.PortalProPanel
check("stats tab: a 4th tab", len(pnlT.tabs.pages) == 4 and GT.PortalProStats is not None)
TT.fire("CHAT_MSG_CHANNEL", "WTB port to org", "Ash One", "", "1. General - Ashenvale", "", "", 1, 1, "General - Ashenvale")
TT.fire("CHAT_MSG_CHANNEL", "LF port org pls", "Ash Two", "", "1. General - Ashenvale", "", "", 1, 1, "General - Ashenvale")
TT.fire("CHAT_MSG_CHANNEL", "WTB port to uc", "Trd One", "", "2. Trade - City", "", "", 2, 2, "Trade - City")
TT.fire("CHAT_MSG_WHISPER", "inv tb", "Wsp One")
GT.PortalPro.showTab("stats")
sf = GT.PortalProStats
check("stats tab: /pp-style showTab opens it", sf.shown and pnlT.shown)
tv = [sf.tiles[i].value.text for i in (1, 2, 3)]
check("stats tab: asks per period", tv == ["4", "4", "4"], tv)
def line(r): return (r.name.text or "") + " | " + (r.right.text or "")
d1 = line(sf.dest[1])
check("stats tab: top destination", "Orgrimmar" in d1 and "2" in d1 and "50%" in d1, d1)
f1, f2, f3 = line(sf["from"][1]), line(sf["from"][2]), line(sf["from"][3])
check("stats tab: top origin", "Ashenvale" in f1 and "2" in f1, f1)
check("stats tab: unknown last", "Orgrimmar" in f2 and "unknown" in f3, (f2, f3))
r1 = line(sf.routes[1])
check("stats tab: top route", "Ashenvale" in r1 and "Orgrimmar" in r1 and "2" in r1, r1)
check("stats tab: the footer", "4 asks" in sf.footer.text and "1 waiting for /who" in sf.footer.text, sf.footer.text)
TT.time = TT.time + 10
TT.whoSent = lt.table()
TT.mouseDown(pnlT.tabs.buttons[1])
check("stats tab: a click on the window sends the /who", TT.whoSent[1] == 'n-"Wsp One"', TT.whoSent[1])
check("stats tab: the secure cast buttons aren't hooked", lt.eval("rawget")(GT.PortalProCastButton, "hooks") is None
      and lt.eval("rawget")(GT.PortalProDockCast, "hooks") is None)
check("stats tab: the dock's mouse stays off", lt.eval("rawget")(GT.PortalProDock, "mouse") is not True)
TT.time = TT.time + 2 * 86400
TT.mouseDown(sf.tiles[1])
tv = [sf.tiles[i].value.text for i in (1, 2, 3)]
check("stats tab: two days later - none today, 4 this week", tv == ["0", "4", "4"], tv)
check("stats tab: the Today tile picked shows nothing", "nothing" in line(sf.dest[1]).lower() or line(sf.dest[1]).strip(" |") == "", line(sf.dest[1]))


# --- review fixes: a finished order is closed; a /who never takes their destination for where they asked from
lr = runtime()
GR, TR = lr.globals(), lr.globals().T
TR.fire("ADDON_LOADED", "PortalPro"); TR.fire("PLAYER_LOGIN")
def asksR(name):
    L = GR.PortalProDB.asks
    return [(L[i].d, L[i].o) for i in range(1, len(L) + 1) if L[i].n == name]
def sentR(): return [TR.whoSent[i] for i in range(1, len(TR.whoSent) + 1)]
TR.fire("CHAT_MSG_CHANNEL", "LF mage port", "Bak Guy", "", "4. World", "", "", 4, 4, "World")
TR.maps = lr.table_from({"party1": 0}); TR.party[1] = "Bak Guy"; TR.fire("GROUP_ROSTER_UPDATE")
TR.fire("UNIT_SPELLCAST_SUCCEEDED", "player", "guid", 11417)
TR.party[1] = None; TR.fire("GROUP_ROSTER_UPDATE")
check("fix: served without a zone - done, org", asksR("Bak Guy") == [("org", None)], asksR("Bak Guy"))
TR.time = TR.time + 10
TR.ns.whoOnClick()
check("fix: no /who for someone already through the portal", sentR() == [], sentR())
TR.fire("CHAT_MSG_WHISPER", "inv uc", "Dst Guy")
TR.time = TR.time + 10
TR.ns.whoOnClick()
TR.setWho("Dst Guy", "Undercity"); TR.fire("WHO_LIST_UPDATE")
check("fix: a /who that finds them in the city they asked for isn't where they asked from", asksR("Dst Guy") == [("uc", None)], asksR("Dst Guy"))
TR.time = TR.time + 10
TR.ns.whoOnClick()
GR.FriendsFrame.shown = True
TR.runTimers()
check("fix: the Who window open when ours ends - its results stay in the window", TR.whoToUi is True)
GR.FriendsFrame.shown = False
TR.ns.buyers["bak guy"] = None
TR.time = TR.time + 200
TR.fire("CHAT_MSG_WHISPER", "inv tb", "Bak Guy")
check("fix: back for another portal within minutes - a second ask", asksR("Bak Guy") == [("org", None), ("tb", None)], asksR("Bak Guy"))


# --- the window still drags: only frames that already take clicks get the /who hook, none is turned on
ld = runtime()
GD, TD = ld.globals(), ld.globals().T
TD.fire("ADDON_LOADED", "PortalPro"); TD.fire("PLAYER_LOGIN")
pD = GD.PortalProPanel
rg = ld.eval("rawget")
check("drag: the window's content doesn't catch the mouse", rg(pD.content, "mouse") is not True)
pages = pD.tabs.pages
caught = [i for i in range(1, len(pages) + 1) if rg(pages[i], "mouse") is True]
check("drag: no tab page catches the mouse", caught == [], caught)
check("drag: the window itself still gets the hook", rg(pD, "hooks") is not None)


# --- channels named after something that isn't a zone ("Trade - French 34"): no zone from them
lz = runtime(pre="PortalProDB = { asks = { { t = 1, n = 'Old Fr', d = 'tb', o = 'French 34' }, { t = 1, n = 'Old Org', d = 'uc', o = 'Orgrimmar' } } }")
GZ, TZ = lz.globals(), lz.globals().T
TZ.fire("ADDON_LOADED", "PortalPro"); TZ.fire("PLAYER_LOGIN")
TZ.zone = "Orgrimmar"
zc = TZ.ns.zoneFromChannel
check("zone: Trade - French 34 isn't a zone", zc("Trade - French 34", "2. Trade - French 34") is None)
check("zone: Trade (Services) - French 34 isn't a zone", zc("Trade (Services) - French 34", "4. Trade (Services) - French 34") is None)
check("zone: Trade (Local) - Orgrimmar is", zc("Trade (Local) - Orgrimmar", "5. Trade (Local) - Orgrimmar") == "Orgrimmar")
check("zone: General - The Barrens is", zc("General - The Barrens", "1. General - The Barrens") == "The Barrens")
check("zone: LocalDefense - The Barrens is", zc("LocalDefense - The Barrens", "3. LocalDefense - The Barrens") == "The Barrens")
check("zone: Trade - City is where you stand", zc("Trade - City", "2. Trade - City") == "Orgrimmar")
TZ.fire("CHAT_MSG_CHANNEL", "WTB port to tb", "Fr Guy", "", "2. Trade - French 34", "", "", 2, 2, "Trade - French 34")
LZ = GZ.PortalProDB.asks
oz = dict((LZ[i].n, LZ[i].o) for i in range(1, len(LZ) + 1))
check("zone: an ask in Trade - French 34 has no zone yet", "Fr Guy" in oz and oz["Fr Guy"] is None, oz)
check("zone: the saved French 34 origin is cleared", oz.get("Old Fr", "gone") is None, oz)
check("zone: a real saved origin stays", oz.get("Old Org") == "Orgrimmar", oz)


# --- the Stats tab: kept across sessions like the ledger; a Reset that asks first
lk = runtime(pre="PortalProDB = { asksV = 1, asks = { { t = 1, n = 'Kept One', d = 'tb', o = 'Orgrimmar' }, { t = 2, n = 'Kept Two', d = 'uc', o = 'Durotar' } } }")
GK, TK = lk.globals(), lk.globals().T
TK.fire("ADDON_LOADED", "PortalPro"); TK.fire("PLAYER_LOGIN")
GK.PortalPro.showTab("stats")
sk = GK.PortalProStats
sk.period = 3; GK.PortalPro.statsRefresh()
check("keep: saved asks show after a login", sk.tiles[3].value.text == "2", sk.tiles[3].value.text)
skr = lk.eval("rawget")(sk, "reset")
check("keep: a Reset button on the Stats tab", skr is not None and skr.scripts.OnClick is not None)
GK.SlashCmdList.PORTALPRO("asks reset")
check("keep: /pp asks reset asks first", len(GK.PortalProDB.asks) == 2)
GK.SlashCmdList.PORTALPRO("asks reset")
check("keep: /pp asks reset twice clears", len(GK.PortalProDB.asks) == 0 and sk.tiles[3].value.text == "0", sk.tiles[3].value.text)
check("keep: the ledger isn't touched", GK.PortalProDB.ledger is not None)
TK.fire("CHAT_MSG_CHANNEL", "WTB port to org", "New One", "", "1. General - Durotar", "", "", 1, 1, "General - Durotar")
check("keep: asks count again after a reset", len(GK.PortalProDB.asks) == 1)
GK.StaticPopupDialogs.PORTALPRO_RESET_ASKS.OnAccept()
check("keep: the Reset button's popup clears", len(GK.PortalProDB.asks) == 0)


# --- a buyer who says they're in another city: not yours to serve - counted for the Stats tab, not listed
lf2 = runtime()
GF, TF = lf2.globals(), lf2.globals().T
TF.fire("ADDON_LOADED", "PortalPro"); TF.fire("PLAYER_LOGIN")
r = ci(clean("LF portal OG to UC")); r = tuple(r) + (None,) * 3
check("far: OG to UC -> UC, from Orgrimmar", r[1].key == "uc" and r[2] is not None and r[2].key == "org", (r[1], r[2]))
r = ci(clean("WTB port from TB - UC")); r = tuple(r) + (None,) * 3
check("far: from TB - UC -> from Thunder Bluff", r[1].key == "uc" and r[2] is not None and r[2].key == "tb")
r = ci(clean("WTB port to uc")); r = tuple(r) + (None,) * 3
check("far: no city they're in", r[1].key == "uc" and r[2] is None)
TF.zone = "Thunder Bluff"
def asksF(name):
    L = GF.PortalProDB.asks
    return [(L[i].d, L[i].o) for i in range(1, len(L) + 1) if L[i].n == name]
TF.fire("CHAT_MSG_CHANNEL", "LF portal OG to UC", "Far Guy", "", "2. Trade - French 34", "", "", 2, 2, "Trade - French 34")
check("far: someone in Orgrimmar while you're in TB isn't listed", TF.ns.buyers["far guy"] is None)
check("far: their ask still counts, from Orgrimmar", asksF("Far Guy") == [("uc", "Orgrimmar")], asksF("Far Guy"))
TF.time = TF.time + 30
TF.fire("CHAT_MSG_CHANNEL", "LF portal OG to UC", "Far Guy", "", "2. Trade - French 34", "", "", 2, 2, "Trade - French 34")
check("far: said again - still one ask", len(asksF("Far Guy")) == 1, asksF("Far Guy"))
TF.fire("CHAT_MSG_CHANNEL", "WTB port from TB - UC", "Here Guy", "", "2. Trade - French 34", "", "", 2, 2, "Trade - French 34")
check("far: someone in your city is listed", TF.ns.buyers["here guy"] is not None)
check("far: ... from your city", asksF("Here Guy") == [("uc", "Thunder Bluff")], asksF("Here Guy"))
TF.fire("CHAT_MSG_WHISPER", "inv uc from og", "Wsp Far")
check("far: a whisper is listed wherever they are", TF.ns.buyers["wsp far"] is not None)
TF.zone = "Orgrimmar"
TF.fire("CHAT_MSG_CHANNEL", "LF portal OG to UC", "Near Guy", "", "2. Trade - French 34", "", "", 2, 2, "Trade - French 34")
check("far: in Orgrimmar yourself - listed", TF.ns.buyers["near guy"] is not None)

# --- our /who must not open the Who window or the LFG tool: every frame that shows /who results is muted
lw2 = runtime()
GW2, TW2 = lw2.globals(), lw2.globals().T
TW2.fire("ADDON_LOADED", "PortalPro"); TW2.fire("PLAYER_LOGIN")
lfg = GW2.CreateFrame("Frame", "LFGBrowseFrame", GW2.UIParent)
lfg.RegisterEvent(lfg, "WHO_LIST_UPDATE"); lfg.EnableMouse(lfg, True); lfg.Hide(lfg)
TW2.fire("CHAT_MSG_WHISPER", "inv tb", "Lfg Guy")
TW2.time = TW2.time + 10
TW2.ns.whoOnClick()
check("mute: the /who went out", len(TW2.whoSent) == 1)
check("mute: the LFG tool doesn't hear it", lfg.events.WHO_LIST_UPDATE is None)
check("mute: nor the Who window", GW2.FriendsFrame.events.WHO_LIST_UPDATE is None)
TW2.setWho("Lfg Guy", "Mulgore"); TW2.fire("WHO_LIST_UPDATE")
L2 = GW2.PortalProDB.asks
check("mute: ours still does", L2[len(L2)].o == "Mulgore", L2[len(L2)].o)
check("mute: the LFG tool listens again after", lfg.events.WHO_LIST_UPDATE is True)
check("mute: the Who window too", GW2.FriendsFrame.events.WHO_LIST_UPDATE is True)
lfg.Show(lfg)
TW2.fire("CHAT_MSG_WHISPER", "inv tb", "Lfg Two")
TW2.time = TW2.time + 10
TW2.ns.whoOnClick()
check("mute: no /who while the LFG tool is open", len(TW2.whoSent) == 1, len(TW2.whoSent))

print("\n%d failure(s)" % fails)
sys.exit(1 if fails else 0)
