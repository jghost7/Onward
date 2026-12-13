"""Draft a Onward guide for one zone from Questie's Forever database.

    python draft_guide.py --zone Riverglades --map 2548 --faction Alliance

What it does:
  1. Collects the zone's quests (zoneOrSort in any area that maps to --map) for the faction.
  2. Locates every quest's giver, turn-in and objective area (creature / object / item-drop /
     trigger spawns -> medoid of the points on the zone map).
  3. Simulates a player: from the first hub, repeatedly takes the cheapest next action
     (accept / do objectives / turn in) respecting prerequisites, exclusive quests, a level gate
     and a 20-quest log, and bundles everything at the same spot into one stop.
The result is a computed route, not a played one: play it with /ow rec running and fix the order.
Data: Questie/QuestieDB (GPL-3.0), so generated guides are GPL-3.0 too.
"""
import argparse
import datetime
import math
import pathlib
import re

from questiedb import FOREVER, NPC, QuestieDB, area_to_uimap, lua_list

NPC_FLAGS = NPC["npcFlags"]

CLASSIC_ALLIANCE, CLASSIC_HORDE = 77, 178    # race bits Human|Dwarf|NightElf|Gnome, Orc|Undead|Tauren|Troll
SKYBORNE_ALLIANCE, SKYBORNE_HORDE = 2 ** 32, 2 ** 33   # Forever's High Order / Windshaper Skyborne
ALLIANCE, HORDE = CLASSIC_ALLIANCE | SKYBORNE_ALLIANCE, CLASSIC_HORDE | SKYBORNE_HORDE
LOG_SIZE = 20
NEAR = 4.0                         # map units (0-100) that count as "same spot"


def s(v):
    return v.decode("utf-8", "replace") if isinstance(v, bytes) else v


CLASS_BITS = {1: "WARRIOR", 2: "PALADIN", 4: "HUNTER", 8: "ROGUE", 16: "PRIEST",
              64: "SHAMAN", 128: "MAGE", 256: "WARLOCK", 1024: "DRUID"}
RACE_BITS = {1: "Human", 2: "Orc", 4: "Dwarf", 8: "NightElf", 16: "Scourge", 32: "Tauren",
             64: "Gnome", 128: "Troll", SKYBORNE_ALLIANCE: "SkyborneAlliance", SKYBORNE_HORDE: "SkyborneHorde"}
ALL_CLASSES = sum(CLASS_BITS)


def as_area_map(spawns):
    """Spawns are {areaId: [[x,y],...]}. When the only keys are 1..n, CBOR (like Lua) stores the
    table as an array, so area 1 (Dun Morogh) arrives as a list. Restore the area keys."""
    if isinstance(spawns, list):
        return {i + 1: v for i, v in enumerate(spawns) if v}
    return spawns if isinstance(spawns, dict) else None


def bits_to_tokens(mask, table):
    return [tok for bit, tok in table.items() if mask & bit]


_QZONE = {}


def quest_zone(db, q):
    """The quest's zone (Questie's zoneOrSort). About 300 quests in the Forever data have none,
    most of them in the new zones (Mount Hyjal, Riverglades, Shen'dralas): those take the area
    their giver stands in (most spawns), else their finisher's. Without this they were in no
    guide, and every quest that follows one of them had a prerequisite nobody was sent to."""
    if q not in _QZONE:
        z = db.quest(q, "zoneOrSort")
        if not z:
            for field in ("startedBy", "finishedBy"):
                who = db.quest(q, field) or {}
                who = who if isinstance(who, dict) else dict(enumerate(lua_list(who), 1))
                count = {}
                for kind, slot in (("npc", 1), ("obj", 2)):
                    for i in lua_list(who.get(slot)):
                        if not i:
                            continue
                        spawns = db.npc(i, "spawns") if kind == "npc" else db.obj(i, "spawns")
                        for area, pts in (as_area_map(spawns) or {}).items():
                            if pts:
                                count[area] = count.get(area, 0) + len(lua_list(pts))
                if count:
                    z = max(sorted(count), key=lambda a: count[a])
                    break
        _QZONE[q] = z
    return _QZONE[q]


class Zone:
    def __init__(self, db, uimap, faction, a2m=None, qids=None):
        self.db, self.map, self.faction = db, uimap, faction
        a2m = a2m or area_to_uimap()
        self.areas = {a for a, m in a2m.items() if m == uimap}
        self.a2m = a2m
        self.bit = ALLIANCE if faction == "Alliance" else HORDE
        self.classic = CLASSIC_ALLIANCE if faction == "Alliance" else CLASSIC_HORDE
        self.skyborne = SKYBORNE_ALLIANCE if faction == "Alliance" else SKYBORNE_HORDE
        self._who = {}
        self._group = {}
        self.dungeon_maps = dungeon_maps()
        self.quests = {}
        fixes = quest_fixes()
        black = questie_blacklist()
        for q in (qids if qids is not None else db.ids("Quest-")):
            if quest_zone(db, q) not in self.areas:
                continue
            if fixes.get(q, {}).get("drop") or q in black:
                continue
            if (db.quest(q, "questLevel") or 0) <= 0:        # promo / war-effort / unlevelled quests
                continue
            raw_text = " ".join(s(t) or "" for t in lua_list(db.quest(q, "objectivesText")))
            if "no longer available within the game" in raw_text.lower():
                continue
            qname = s(db.quest(q, "name")) or ""
            if any(tok in qname for tok in ("<NYI>", "<TXT>", "[DEPRECATED", "UNUSED")) or qname.strip() == "REUSEME":
                continue
            races = db.quest(q, "requiredRaces")
            if races and not (races & self.bit):
                continue
            flags = db.quest(q, "specialFlags") or 0
            if flags & 1:                                   # repeatable (bit 2 is exploration/escort: keep!)
                continue
            if db.quest(q, "requiredSkill"):                # profession quests
                continue
            if not all(self.who(q)):                        # no race/class of this faction can get it
                continue
            self.quests[q] = self.describe(q)
        self.drop_away_breadcrumbs()
        self.drop_exclusive()
        self.prune_prereqs()

    # ------------------------------------------------------------ prerequisites (with fixes)
    def pre_all(self, q):
        raw = [p for p in lua_list(self.db.quest(q, "preQuestGroup")) if p]
        extra = quest_fixes().get(q, {}).get("preAll", [])
        return list(dict.fromkeys(raw + extra))

    def pre_any(self, q):
        raw = [p for p in lua_list(self.db.quest(q, "preQuestSingle")) if p]
        extra = quest_fixes().get(q, {}).get("preAny", [])
        return list(dict.fromkeys(raw + extra))

    # ------------------------------------------------------------ who can do it
    def own_who(self, q):
        """(race mask, class mask) the quest itself allows, within this faction. A Skyborne
        character passes any mask that holds every classic race of its faction: faction-wide
        masks in the data often leave the Skyborne bit out."""
        races = (self.db.quest(q, "requiredRaces") or 0) or self.bit
        races &= self.bit
        if races & self.classic == self.classic:
            races |= self.skyborne
        classes = ((self.db.quest(q, "requiredClasses") or 0) or ALL_CLASSES) & ALL_CLASSES
        return races, classes

    def who(self, q, _stack=()):
        """(race mask, class mask) that can actually get the quest: its own limits, narrowed by
        its prerequisites (all of preQuestGroup, any of preQuestSingle). A follow-up to a
        dwarf-and-gnome quest is dwarf-and-gnome too, even when the data doesn't say so."""
        if q in self._who:
            return self._who[q]
        if q in _stack or self.db.row("Quest-", q) is None:
            return self.bit, ALL_CLASSES                        # loop, or a prerequisite we can't see
        races, classes = self.own_who(q)
        stack = _stack + (q,)
        for p in self.pre_all(q):
            if p:
                r, c = self.who(p, stack)
                races, classes = races & r, classes & c
        any_r = any_c = 0
        # a breadcrumb is a shortcut to the quest, not a requirement: it never narrows
        singles = [p for p in self.pre_any(q)
                   if p and self.db.quest(p, "breadcrumbForQuestId") != q]
        for p in singles:
            r, c = self.who(p, stack)
            if r and c:
                any_r, any_c = any_r | r, any_c | c
        if singles:
            races, classes = races & any_r, classes & any_c
        if not _stack:
            self._who[q] = (races, classes)
        return races, classes

    # ------------------------------------------------------------ elite / group quests
    def spawn_maps(self, spawns):
        return {self.a2m.get(a) for a, lst in (as_area_map(spawns) or {}).items() if lst}

    def own_group(self, q):
        """"elite" when the quest is tagged Elite in Classic Era (Questie's tag corrections) or its
        targets are elite (every mob that drops a quest item, or any kill target); "dungeon" when
        tagged Dungeon/Raid/Heroic or targets only live inside an instance; else None."""
        kinds = set()
        tag = questie_era_tags().get(q)
        if tag:
            kinds.add(tag)
        obj = self.db.quest(q, "objectives")
        groups = obj if isinstance(obj, dict) else dict(enumerate(lua_list(obj), 1))
        kills = [lua_list(e)[0] for e in lua_list(groups.get(1))]
        for e in lua_list(groups.get(5)):
            kills += lua_list(lua_list(e)[0])
        me = self.faction[0].encode()
        # elite, rare elite or boss, and an enemy: talk-to and escort credit often names friendly elites
        elite = lambda n: (self.db.npc(n, "rank") or 0) in (1, 2, 3) and me not in (self.db.npc(n, "friendlyToFaction") or b"")             and (self.db.npc(n, "minLevel") or 0) < 100        # 9999 = scripted story NPC
        inside = lambda maps: bool(maps) and maps <= self.dungeon_maps
        for n in kills:
            if inside(self.spawn_maps(self.db.npc(n, "spawns"))):
                kinds.add("dungeon")
            elif elite(n):
                kinds.add("elite")
        for e in lua_list(groups.get(3)):
            item = lua_list(e)[0]
            drops = [n for n in lua_list(self.db.field("Item-", item, 2)) if self.db.npc(n, "spawns")]
            objs = [o for o in lua_list(self.db.field("Item-", item, 3)) if self.db.obj(o, "spawns")]
            if drops and not objs:
                if all(inside(self.spawn_maps(self.db.npc(n, "spawns"))) for n in drops):
                    kinds.add("dungeon")
                elif all(elite(n) for n in drops):
                    kinds.add("elite")
            elif objs and not drops and all(inside(self.spawn_maps(self.db.obj(o, "spawns"))) for o in objs):
                kinds.add("dungeon")
        for e in lua_list(groups.get(2)):
            if inside(self.spawn_maps(self.db.obj(lua_list(e)[0], "spawns"))):
                kinds.add("dungeon")
        return "dungeon" if "dungeon" in kinds else "elite" if "elite" in kinds else None

    def group(self, q, _stack=()):
        """Group kind of the quest, or "chain" when a solo player can't reach it: one of its
        preQuestGroup prerequisites, or every preQuestSingle one, needs a group."""
        if q in self._group:
            return self._group[q]
        if q in _stack or self.db.row("Quest-", q) is None:
            return None
        kind = self.own_group(q)
        if not kind:
            stack = _stack + (q,)
            pre = [self.group(p, stack) for p in self.pre_all(q) if p]
            singles = [p for p in self.pre_any(q)
                       if p and self.db.quest(p, "breadcrumbForQuestId") != q and all(self.who(p))]
            one = [self.group(p, stack) for p in singles]
            if any(pre) or (one and all(one)):
                kind = "chain"
        if not _stack:
            self._group[q] = kind
        return kind

    # ------------------------------------------------------------ locations
    def zone_points(self, spawns):
        """spawns {area: [[x,y],...]} -> [(x,y)] on this zone's map (skips -1 'instanced' coords)."""
        pts = []
        spawns = as_area_map(spawns)
        if spawns:
            for area, lst in spawns.items():
                if self.a2m.get(area) == self.map or area in self.areas:
                    for c in lua_list(lst):
                        c = lua_list(c)
                        if len(c) >= 2 and c[0] is not None and c[0] >= 0:
                            pts.append((float(c[0]), float(c[1])))
        return pts

    def other_map_point(self, spawns):
        spawns = as_area_map(spawns)
        if spawns:
            for area, lst in spawns.items():
                m = self.a2m.get(area)
                for c in lua_list(lst):
                    c = lua_list(c)
                    if m and len(c) >= 2 and c[0] is not None and c[0] >= 0:
                        return m, (float(c[0]), float(c[1]))
        return None, None

    def npc_friendly(self, npc_id):
        ft = self.db.npc(npc_id, "friendlyToFaction")
        if not ft:
            return True
        if isinstance(ft, bytes):
            return self.faction[0].encode() in ft.upper()
        return self.faction[0] in str(ft).upper()

    def place(self, kind, ids):
        """first NPC/object in ids with a spawn -> (map, (x,y), name). For NPCs, prefers NPCs
        friendly to this faction so shared quests never pick an opposite-faction capital giver."""
        seq = lua_list(ids)
        if kind == "npc":
            friendly = [i for i in seq if self.npc_friendly(i)]
            if friendly:
                seq = friendly
        for i in seq:
            spawns = self.db.npc(i, "spawns") if kind == "npc" else self.db.obj(i, "spawns")
            name = s(self.db.npc(i, "name") if kind == "npc" else self.db.obj(i, "name"))
            pts = self.zone_points(spawns)
            if pts:
                return self.map, medoid(pts), name
            m, p = self.other_map_point(spawns)
            if p:
                return m, p, name
        return None

    def starter(self, q):
        sb = self.db.quest(q, "startedBy") or {}
        sb = sb if isinstance(sb, dict) else dict(enumerate(lua_list(sb), 1))
        loc = self.place("npc", sb.get(1)) or self.place("obj", sb.get(2))
        if loc:
            return loc, None
        items = lua_list(sb.get(3))
        if items:
            item = items[0]
            iname = s(self.db.field("Item-", item, 1))
            pts = self.item_points(item)
            return ((self.map, medoid(pts), None) if pts else None), iname
        return None, None

    def start_item(self, q):
        sb = self.db.quest(q, "startedBy") or {}
        sb = sb if isinstance(sb, dict) else dict(enumerate(lua_list(sb), 1))
        items = [i for i in lua_list(sb.get(3)) if i]
        return items[0] if items else None

    def finisher(self, q):
        fb = self.db.quest(q, "finishedBy") or {}
        fb = fb if isinstance(fb, dict) else dict(enumerate(lua_list(fb), 1))
        return self.place("npc", fb.get(1)) or self.place("obj", fb.get(2))

    def any_points(self, spawns):
        """spawns -> [(uiMap, (x, y))] on every open-world map (dungeon interiors left out)."""
        pts = []
        spawns = as_area_map(spawns)
        if spawns:
            for area, lst in spawns.items():
                m = self.a2m.get(area)
                if not m or m in self.dungeon_maps:
                    continue
                for c in lua_list(lst):
                    c = lua_list(c)
                    if len(c) >= 2 and c[0] is not None and c[0] >= 0:
                        pts.append((m, (float(c[0]), float(c[1]))))
        return pts

    def far_objective(self, q):
        """(uiMap, (x, y)) for objectives that lie outside this zone: the medoid on the map that
        holds most of their spawns (the mobs over the border in Alterac, say), or None."""
        by_map = {}
        for m, xy in self.objective_points(q, self.any_points):
            by_map.setdefault(m, []).append(xy)
        by_map.pop(self.map, None)
        if not by_map:
            return None
        m = max(by_map, key=lambda k: len(by_map[k]))
        # a drop shared by mobs all over the world (boar meat) says nothing about where to go
        if len(by_map[m]) < 0.6 * sum(len(v) for v in by_map.values()):
            return None
        return m, medoid(by_map[m])

    # ------------------------------------------------------------ objectives Questie can't place
    # Forever's own quests often have objectives with no spawn data (a woodpile, a herb only this
    # zone has). Their text still says where: "...from Peasant Woodpiles in Turner's Logging Camp",
    # "Gather Chunks of Boar Meat ... (Paletusk Harvesting)". Read it.
    def zone_mobs(self):
        """{name: [(x, y)]} for NPCs on this zone's map that aren't townsfolk (cached per map)."""
        if self.map not in _ZONE_MOBS:
            out = {}
            for n in self.db.ids("Npc-"):
                # townsfolk and quest NPCs aren't targets (friendlyToFaction is no help: neutral
                # beasts are "AH" too)
                if (self.db.field("Npc-", n, NPC_FLAGS) or self.db.npc(n, "questStarts")
                        or self.db.npc(n, "questEnds")):
                    continue
                spawns = self.db.npc(n, "spawns")
                if not spawns:
                    continue
                pts = self.zone_points(spawns)
                if pts:
                    name = s(self.db.npc(n, "name"))
                    if name:
                        out.setdefault(name, []).extend(pts)
            _ZONE_MOBS[self.map] = out
        return _ZONE_MOBS[self.map]

    def text_mobs(self, q, text):
        """Hostile mobs of this zone named in the quest's title or objective text: the full name,
        or a distinctive word of it ("Paletusk" -> Young Paletusk)."""
        hay = (s(self.db.quest(q, "name")) or "") + " " + text
        # place words name an area, not a mob ("Bolder'ok Brute" for "near Bolder'ok"): text_place
        # handles those
        placey = {w.lower() for *_, name in places().get(self.map, []) for w in re.findall(r"[\w'-]+", name)}
        words = {w for w in re.findall(r"[A-Z][\w'-]{4,}", hay)
                 if w.lower() not in TEXT_STOP and w.lower() not in placey}
        found = {}
        for name, pts in self.zone_mobs().items():
            parts = set(re.findall(r"[\w'-]+", name))
            if name in hay or (parts & words):
                found[name] = pts
        if not found or len(found) > 6:          # nothing, or a word too common to mean anything
            return None, []
        pts = [p for v in found.values() for p in v]
        return medoid(pts), sorted(found, key=lambda k: -len(found[k]))

    def text_place(self, q, text):
        """Centre of a named area of this zone that the objective text mentions, unless it's
        where you hand the quest in ("Bring 10 stew to Jasper in Powderfuse Port")."""
        low = text.lower()
        fin = self.finisher(q)
        fin = fin[1] if fin and fin[0] == self.map else None
        best = None
        for l, t, r, b, name in places().get(self.map, []):
            n = name.lower()
            short = n[4:] if n.startswith("the ") else n
            if not re.search(r"\b" + re.escape(short) + r"\b", low):
                continue
            if fin and l - 2 <= fin[0] <= r + 2 and t - 2 <= fin[1] <= b + 2:
                continue
            if best is None or len(short) > best[0]:
                best = (len(short), ((l + r) / 2, (t + b) / 2))
        return best and best[1]

    def item_points(self, item, collect=None):
        collect = collect or self.zone_points
        pts = []
        for n in lua_list(self.db.field("Item-", item, 2)):          # npcDrops
            pts += collect(self.db.npc(n, "spawns"))
        for o in lua_list(self.db.field("Item-", item, 3)):          # objectDrops
            pts += collect(self.db.obj(o, "spawns"))
        return pts

    def extra_objective_points(self, q, collect=None):
        """Spawn points + first note from Questie's extraObjectives: [spawns, icon, text, objIdx, [['object'|'monster', id], ...]]."""
        collect = collect or self.zone_points
        pts, note = [], None
        for e in lua_list(self.db.quest(q, "extraObjectives")):
            e = lua_list(e)
            if not e:
                continue
            before = len(pts)
            if isinstance(e[0], dict):
                pts += collect(e[0])
            if len(e) >= 5:
                for ref in lua_list(e[4]):
                    ref = lua_list(ref)
                    if len(ref) >= 2 and ref[1]:
                        kind = (s(ref[0]) or "").lower()
                        if kind == "object":
                            pts += collect(self.db.obj(ref[1], "spawns"))
                        elif kind in ("monster", "npc"):
                            pts += collect(self.db.npc(ref[1], "spawns"))
            if len(pts) > before and not note and len(e) >= 3 and e[2]:
                note = s(e[2])
        return pts, note

    def objective_points(self, q, collect=None, fin=None, start=None):
        """objective spawn points on this zone's map (or, with collect=self.any_points, on every
        open-world map as (map, (x, y)))"""
        collect = collect or self.zone_points
        pts = []
        obj = self.db.quest(q, "objectives")
        groups = obj if isinstance(obj, dict) else dict(enumerate(lua_list(obj), 1))
        for e in lua_list(groups.get(1)):                            # creatures
            pts += collect(self.db.npc(lua_list(e)[0], "spawns"))
        for e in lua_list(groups.get(2)):                            # objects
            pts += collect(self.db.obj(lua_list(e)[0], "spawns"))
        for e in lua_list(groups.get(3)):                            # items
            pts += self.item_points(lua_list(e)[0], collect)
        for e in lua_list(groups.get(5)):                            # kill credit: [[npcIds], creditId, text]
            for n in lua_list(lua_list(e)[0]):
                pts += collect(self.db.npc(n, "spawns"))
        trig_pts = []
        trig = self.db.quest(q, "triggerEnd")
        if trig:
            t = lua_list(trig)
            if len(t) > 1:
                trig_pts = collect(t[1])
        extra_pts, _ = self.extra_objective_points(q, collect)
        # When a quest has no kill/collect objectives and its triggerEnd sits right on top of the
        # quest giver / turn-in NPC (e.g. Corrupted Sabers: "Return the corrupted cat to Winna
        # Hazzard"), point to the extraObjectives action site (the Corrupted Moonwell) instead.
        trig_at_npc = False
        if not pts and trig_pts and extra_pts and collect == self.zone_points:
            npc_xys = [loc[1] for loc in (fin, start) if loc and loc[0] == self.map and loc[1]]
            if npc_xys and all(min(dist(p, nxy) for nxy in npc_xys) <= NEAR for p in trig_pts):
                trig_at_npc = True
        if trig_at_npc:
            pts += extra_pts
        else:
            pts += trig_pts + extra_pts
        return pts

    # ------------------------------------------------------------ items you have to bring
    def picks(self, q):
        """Items a quest needs in hand before its objective can be done, that the world drops:
        [(itemId, name, (x, y) or None, [sources])]. Questie lists them apart from the objectives
        (requiredSourceItems), so the route went straight to the grave without the remains."""
        out = []
        try:
            items = [i for i in lua_list(self.db.field("Quest-", q, 21)) if i]
        except Exception:
            return out
        for item in items:
            if item == self.db.quest(q, "sourceItemId"):
                continue
            try:
                name = s(self.db.field("Item-", item, 1))
                mobs = [n for n in lua_list(self.db.field("Item-", item, 2)) if n and self.db.npc(n, "spawns")]
                objs = [o for o in lua_list(self.db.field("Item-", item, 3)) if o and self.db.obj(o, "spawns")]
            except Exception:
                continue
            if not name or not (mobs or objs):
                continue
            pts = self.item_points(item)
            names = [s(self.db.npc(n, "name")) for n in mobs] + [s(self.db.obj(o, "name")) for o in objs]
            names = list(dict.fromkeys(n for n in names if n))[:3]
            out.append((item, name, medoid(pts) if pts else None, names, bool(mobs)))
        return out

    def needs(self, q):
        """Objective items nothing in the world drops: ones a vendor sells or a profession makes.
        [(itemId, count, name, where)]: the guide tells you to bring them (a quest that wants
        Frost Oil never says it comes from an alchemist). Items with neither source are left
        alone: they come out of the quest chain itself."""
        obj = self.db.quest(q, "objectives")
        items = obj.get(3) if isinstance(obj, dict) else (obj[2] if obj and len(obj) > 2 else None)
        text = " ".join(s(t) or "" for t in lua_list(self.db.quest(q, "objectivesText")))
        out = []
        for e in lua_list(items):
            item = e if isinstance(e, int) else lua_list(e)[0]
            if not item or item == self.db.quest(q, "sourceItemId"):
                continue
            try:
                f = lambda k: [x for x in lua_list(self.db.field("Item-", item, k)) if x]
                name, drops, objs, vendors = s(self.db.field("Item-", item, 1)), f(2), f(3), f(14)
            except Exception:
                continue
            if not name or drops or objs:
                continue
            # not really for sale: Darkmoon Faire stalls (there one week a month), and "vendors"
            # that are the quest's own NPCs handing the item over (Warsong Scout Update)
            vendors = [v for v in vendors if (s(self.db.npc(v, "name")) or "") not in FAIRE_VENDORS
                       and (s(self.db.npc(v, "name")) or "?") not in name]
            where = self.vendor_text(vendors) or self.craft_text(item)
            if not where:
                continue
            m = re.search(r"(\d+) " + re.escape(name[:-1] if name.endswith("s") else name), text)
            out.append((item, int(m.group(1)) if m else 1, name, where))
        return out

    def vendor_text(self, vendors):
        """'sold by Name in Zone' for a vendor friendly to this faction, one in this zone first."""
        from questiedb import map_names
        best = None
        for n in vendors:
            friendly = s(self.db.npc(n, "friendlyToFaction")) or "AH"
            if self.faction[0] not in friendly:
                continue
            spawns = self.db.npc(n, "spawns")
            here = bool(self.zone_points(spawns))
            m, pt = (self.map, None) if here else self.other_map_point(spawns)
            if not m:
                continue
            # in this zone first, then this continent, then the nearest
            far = 0 if here else (wdist(self.map, (50.0, 50.0), m, pt) if continent(m) == continent(self.map) else None)
            cand = (0 if here else 1 if far is not None else 2, far or 0, s(self.db.npc(n, "name")), m)
            if best is None or cand < best:
                best = cand
        if not best:
            return None
        zone = map_names().get(best[3], "")
        more = " and other vendors" if len(vendors) > 1 else ""
        return f"sold by {best[2]}" + (f" in {zone}" if zone else "") + more

    def craft_text(self, item):
        skill = crafted_by().get(item)
        return f"made with {skill}, so buy it at the auction house or ask a crafter" if skill else None

    def mob_names(self, q, limit=4):
        """Names to /target for a quest: kill targets and kill credit first, then the mobs that
        drop its items, most common in this zone first (a drop list can run to dozens). A dropper
        is written "Mob@Item", so the addon drops it from the target button once that item's
        objective is done."""
        obj = self.db.quest(q, "objectives")
        groups = obj if isinstance(obj, dict) else dict(enumerate(lua_list(obj), 1))
        kill, drop = [], []
        for e in lua_list(groups.get(1)):
            kill.append(lua_list(e)[0])
        for e in lua_list(groups.get(5)):
            kill += lua_list(lua_list(e)[0])
        item_of = {}
        for e in lua_list(groups.get(3)):
            item = lua_list(e)[0]
            for n in lua_list(self.db.field("Item-", item, 2)):
                k = len(self.zone_points(self.db.npc(n, "spawns")))
                if k:
                    drop.append((-k, n))
                    item_of.setdefault(n, s(self.db.field("Item-", item, 1)))
        ids = kill + [n for _, n in sorted(drop)]
        names, out = [], []
        for n in ids:
            name = s(self.db.npc(n, "name"))
            if name and name not in names and not any(c in name for c in ";|@"):
                names.append(name)
                item = item_of.get(n) if n not in kill else None
                out.append(f"{name}@{item}" if item and not any(c in item for c in ";|@") else name)
        return out[:limit]

    def start_item_mobs(self, q):
        """For quests started ONLY by an item dropped by mobs (not a clickable world object or NPC),
        return (True, [mobNames]). Those are RNG drops, so the guide marks them |loose instead of
        halting the linear route waiting for a drop."""
        sb = self.db.quest(q, "startedBy") or {}
        sb = sb if isinstance(sb, dict) else dict(enumerate(lua_list(sb), 1))
        if lua_list(sb.get(1)) or lua_list(sb.get(2)):
            return False, []
        items = [i for i in lua_list(sb.get(3)) if i]
        if not items:
            return False, []
        item = items[0]
        npcs = [n for n in lua_list(self.db.field("Item-", item, 2)) if n]
        objs = [o for o in lua_list(self.db.field("Item-", item, 3)) if o]
        if not npcs or objs:
            return False, []
        ranked = []
        for n in npcs:
            k = len(self.zone_points(self.db.npc(n, "spawns")))
            name = s(self.db.npc(n, "name"))
            if name and not any(c in name for c in ";|@"):
                ranked.append((-k, name))
        names = list(dict.fromkeys(nm for _, nm in sorted(ranked)))[:4]
        return True, names

    def split_objectives(self, q):
        """When a quest has 2+ distinct objectives whose spawn medoids on this map sit far apart
        (>= 20 map units), return [{name, obj, mobs, areas}, ...] so the route can visit each
        objective when passing near it instead of collapsing them to one combined medoid."""
        obj = self.db.quest(q, "objectives")
        if not obj:
            return []
        groups = obj if isinstance(obj, dict) else dict(enumerate(lua_list(obj), 1))
        source_item = self.db.quest(q, "sourceItemId")
        parts = []
        for e in lua_list(groups.get(1)):
            n = lua_list(e)[0]
            name = s(self.db.npc(n, "name"))
            pts = self.zone_points(self.db.npc(n, "spawns"))
            if name and pts and not any(c in name for c in ";|@"):
                parts.append({"name": name, "pts": pts, "mobs": [name]})
        for e in lua_list(groups.get(2)):
            o = lua_list(e)[0]
            name = s(self.db.obj(o, "name"))
            pts = self.zone_points(self.db.obj(o, "spawns"))
            if name and pts and not any(c in name for c in ";|@"):
                parts.append({"name": name, "pts": pts, "mobs": []})
        for e in lua_list(groups.get(3)):
            item = lua_list(e)[0]
            if not item or item == source_item:
                continue
            name = s(self.db.field("Item-", item, 1))
            pts = self.item_points(item)
            if name and pts and not any(c in name for c in ";|@"):
                drops = []
                for n in lua_list(self.db.field("Item-", item, 2)):
                    k = len(self.zone_points(self.db.npc(n, "spawns")))
                    nm = s(self.db.npc(n, "name"))
                    if k and nm and not any(c in nm for c in ";|@"):
                        drops.append((-k, f"{nm}@{name}"))
                mobs = list(dict.fromkeys(m for _, m in sorted(drops)))[:4]
                parts.append({"name": name, "pts": pts, "mobs": mobs})
        # also split hand-looked-up multi-item spots (e.g., Sweetberry + Riverweed)
        if not parts and q in quest_spots():
            for e in quest_spots()[q]:
                if e.get("map") == self.map and e.get("what"):
                    pts = [tuple(map(float, xy.split(","))) for xy in e["points"].split()]
                    if pts and not any(c in e["what"] for c in ";|@"):
                        parts.append({"name": e["what"], "pts": pts, "mobs": []})
        if len(parts) < 2 or len(parts) > 4:
            return []
        # require unique names and at least two objectives far apart (>= 20 map units)
        names = [p["name"] for p in parts]
        if len(set(names)) != len(names):
            return []
        meds = [medoid(p["pts"]) for p in parts]
        if max(dist(a, b) for i, a in enumerate(meds) for b in meds[i + 1:]) < 20.0:
            return []
        return [{"name": p["name"], "obj": med, "mobs": p["mobs"], "areas": areas_of(p["pts"])}
                for p, med in zip(parts, meds)]

    def describe(self, q):
        db = self.db
        start, item = self.starter(q)
        fin = self.finisher(q)
        pts = self.objective_points(q, fin=fin, start=start)
        extra_pts, extra_note = self.extra_objective_points(q)
        texts = [s(t) for t in lua_list(db.quest(q, "objectivesText"))]
        races, classes = self.who(q)
        obj, guess, mobs = (medoid(pts) if pts else None), None, self.mob_names(q)
        has_obj = bool(db.quest(q, "objectives") or db.quest(q, "triggerEnd") or extra_pts)
        if not has_obj and texts:
            # QuestieDB leaves objectives empty on many Forever custom quests and scripted quests.
            # If the quest starts and finishes at the same NPC/spot, or its objective text describes
            # real work rather than a pure talk/delivery errand, keep a complete step (a genuinely
            # instant-complete quest ticks in 0ms in-game via QS:IsReady, whereas omitting complete
            # causes Guide.lua to skip past the quest and forget it).
            text_all = " ".join(t for t in texts if t).strip()
            same_npc = bool(start and fin and start[2] and start[2] == fin[2])
            if same_npc:
                has_obj = True
            elif text_all and WORK_RE.search(text_all):
                has_obj = True
            elif text_all and not DELIVERY_RE.search(text_all):
                has_obj = True
        far_spot = spot_note = None
        if not db.quest(q, "objectives") and extra_pts and extra_note:
            spot_note = extra_note
        if obj is None and has_obj and q in quest_spots():
            # looked up by hand (tools/quest_spots.json): spots on this map, else the map with most
            by_map = {}
            for e in quest_spots()[q]:
                for xy in e["points"].split():
                    x, y = xy.split(",")
                    by_map.setdefault(e["map"], []).append((float(x), float(y)))
            spot_note = next((e["note"] for e in quest_spots()[q] if e.get("note")), None)
            if self.map in by_map:
                obj, guess = medoid(by_map[self.map]), "spots"
            elif by_map:
                m = max(by_map, key=lambda k: len(by_map[k]))
                far_spot = (m, medoid(by_map[m]))
        if obj is None and has_obj and not far_spot:
            text = " ".join(t for t in texts if t)
            spot, named = self.text_mobs(q, text)
            if spot:
                obj, guess, mobs = spot, "mobs", (mobs or named[:4])
            else:
                spot = self.text_place(q, text)
                if spot:
                    obj, guess = spot, "place"
        is_drop_start, drop_mobs = self.start_item_mobs(q)
        excl = list(dict.fromkeys([p for p in lua_list(db.quest(q, "exclusiveTo")) if p]
                                  + quest_fixes().get(q, {}).get("exclusive", [])))
        min_rep = quest_fixes().get(q, {}).get("minRep") or db.quest(q, "requiredMinRep")
        if isinstance(min_rep, (list, tuple)) and len(min_rep) >= 2 and min_rep[0]:
            min_rep = (int(min_rep[0]), int(min_rep[1]))
        else:
            min_rep = None
        return {
            "classes": bits_to_tokens(classes, CLASS_BITS) if classes != ALL_CLASSES else [],
            # only worth a filter when narrower than the whole faction (e.g. dwarf+gnome start zone)
            "races": bits_to_tokens(races, RACE_BITS) if races != self.bit else [],
            "id": q, "name": s(db.quest(q, "name")) or f"quest {q}",
            "level": db.quest(q, "questLevel") or 0,
            "minLevel": quest_fixes().get(q, {}).get("minLevel") or db.quest(q, "requiredLevel") or 0,
            "minRep": min_rep,
            "start": start, "startItem": item, "startItemId": self.start_item(q),
            "startIsDrop": is_drop_start, "startMobs": drop_mobs, "finish": fin,
            "obj": obj, "objGuess": guess, "objFar": None if obj else (far_spot or self.far_objective(q)),
            "hasObjectives": has_obj, "subObjs": self.split_objectives(q) if has_obj else [],
            "areas": areas_of(pts) if pts else [],
            "preAny": self.pre_any(q),
            "preAll": self.pre_all(q),
            "exclusive": excl,
            "breadcrumbFor": db.quest(q, "breadcrumbForQuestId"),
            "text": texts[0] if texts else "",
            "mobs": mobs, "objNote": spot_note,
            "needs": self.needs(q), "picks": self.picks(q),
            "useItem": db.quest(q, "sourceItemId") or None,   # the item the quest hands you, often the one you use
            "group": self.group(q),
        }

    def drop_away_breadcrumbs(self):
        """Drop entry breadcrumbs that start in another zone (e.g. a Thunder Bluff breadcrumb back
        to Crossroads): a player already in this zone should never leave the zone just to fetch a
        breadcrumb back into it."""
        for q in list(self.quests):
            info = self.quests[q]
            if info["breadcrumbFor"] and info["start"] and info["start"][0] != self.map:
                del self.quests[q]

    def drop_exclusive(self):
        """Resolve mutually exclusive quests cleanly (preferring real quests over breadcrumbs,
        in-zone starters over out-of-zone starters, then lower ID) and cascade-drop any quest whose
        required prerequisites were dropped (including via quest_fixes.json)."""
        dropped = {q for q, f in quest_fixes().items() if f.get("drop")} | questie_blacklist()

        def rank(qid):
            info = self.quests[qid]
            return (1 if info["breadcrumbFor"] else 0,
                    0 if (info["start"] and info["start"][0] == self.map) else 1,
                    qid)

        for q in sorted(self.quests):
            if q not in self.quests:
                continue
            for x in list(self.quests[q]["exclusive"]):
                if x in self.quests and x != q:
                    loser = x if rank(q) <= rank(x) else q
                    del self.quests[loser]
                    dropped.add(loser)
                    if loser == q:
                        break
        # cascade-drop quests whose prerequisites are now unreachable because of dropped choices
        changed = True
        while changed:
            changed = False
            for q in list(self.quests):
                info = self.quests[q]
                if any(p in dropped for p in info["preAll"]):
                    del self.quests[q]
                    dropped.add(q)
                    changed = True
                    continue
                singles = [p for p in info["preAny"]
                           if self.db.quest(p, "breadcrumbForQuestId") != q and all(self.who(p))]
                if singles and all(p in dropped for p in singles):
                    del self.quests[q]
                    dropped.add(q)
                    changed = True

    def prune_prereqs(self):
        """Keep only faction-eligible prerequisites on each quest so opposite-faction IDs never
        leak into |preany tags or confuse route ordering."""
        for info in self.quests.values():
            q = info["id"]
            info["preAny"] = [p for p in info["preAny"]
                              if self.db.quest(p, "breadcrumbForQuestId") != q and all(self.who(p))]
            info["preAll"] = [p for p in info["preAll"] if all(self.who(p))]


DELIVERY_RE = re.compile(
    r"(^(speak|talk|report|return|deliver|take|bring|give|find|meet|visit|travel|go\s+to|head\s+to|"
    r"fly\s+to|ride\s+to|check\s+in|seek\s+out|inform|tell|show|hand)\b"
    r"|wants\s+you\s+to\s+(speak|talk|report|return|deliver|take|bring|give|find|meet|visit|travel|go|head|inform|tell|show)\b)", re.I)
WORK_RE = re.compile(
    r"\b(kill|slay|collect|gather|loot|rescue|escort|protect|defeat|destroy|absorb|burn|free|"
    r"defend|survive|test|obtain|recover|steal|retrieve|clear|hunt|capture|disarm|plant|place|"
    r"activate|slain|help\s+\w+\s+test|bring\s+the\s+lost)\b", re.I)


_ZONE_MOBS = {}
_PLACES = {}
TEXT_STOP = {"bring", "gather", "collect", "return", "deliver", "speak", "travel", "slay", "recover",
             "kill", "steal", "retrieve", "obtain", "find", "locate", "report", "there", "their", "these",
             "alliance", "horde", "young", "elder", "greater", "lesser"}


_SPOTS = {}


_FIXES = None
_BLACKLIST = None
_ERA_TAGS = None


def questie_blacklist():
    """Quest IDs blacklisted by Questie for WoW Forever (Classic Era, IsForever=True, IsSoD=False):
    removed/duplicate quests, Collector's Edition promos, world events, and SoD Nightmare Incursions.
    Keeps HIDE_ON_MAP quests (real Forever quests merely hidden from map pins)."""
    global _BLACKLIST
    if _BLACKLIST is not None:
        return _BLACKLIST
    out = set()
    path = FOREVER / "Questie" / "Database" / "Corrections" / "QuestieQuestBlacklist.lua"
    if path.exists():
        txt = path.read_text(encoding="utf-8", errors="ignore")
        if "function QuestieQuestBlacklist:Load()" in txt:
            body = txt.split("function QuestieQuestBlacklist:Load()", 1)[1].split("\nend\n", 1)[0]
            active_for_forever = {
                "true",
                "Expansions.Current < Expansions.Cata",
                "Expansions.Current < Expansions.Wotlk",
                "Expansions.Current == Expansions.Era or Expansions.Current >= Expansions.Cata",
                "Expansions.Current == Expansions.Era or Expansions.Current >= Expansions.Wotlk",
                "Expansions.Current >= Expansions.Cata or Questie.IsForever",
                "Expansions.Current ~= Expansions.Wotlk",
                "not Questie.IsChinaRegion",
                "not Questie.IsSoD",
            }
            for line in body.splitlines():
                m = re.match(r"^\s*\[(\d+)\]\s*=\s*(.+?)(?:,|\s*--|$)", line)
                if m:
                    val = m.group(2).split("--")[0].strip().rstrip(",")
                    if val in active_for_forever:
                        out.add(int(m.group(1)))
    _BLACKLIST = out
    return _BLACKLIST


def questie_era_tags():
    """{questId: 'elite' | 'dungeon'} from Questie's Classic Era questTagInfoCorrections.lua
    (GPL-3.0). Catches object-loot, talk-to, and summoned-boss Elite/Dungeon/Raid quests whose
    objectives don't directly list hostile elite NPCs."""
    global _ERA_TAGS
    if _ERA_TAGS is not None:
        return _ERA_TAGS
    out = {}
    path = FOREVER / "Questie" / "Database" / "Corrections" / "questTagInfoCorrections.lua"
    if path.exists():
        era_conds = (
            "Expansions.Current == Expansions.Era",
            "Expansions.Current <= Expansions.Era",
            "Expansions.Current < Expansions.Tbc",
            "Expansions.Current < Expansions.Wotlk",
            "Expansions.Current <= Expansions.Wotlk",
            "Expansions.Current < Expansions.Cata",
            "Expansions.Current < Expansions.MoP",
        )
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(r"^\s*\[(\d+)\]\s*=\s*(.+?),?\s*(?:--.*)?$", line)
            if not m:
                continue
            expr = m.group(2).strip()
            tm = re.search(r"\{(\d+)\s*,", expr)
            if not tm:
                continue
            cond = expr.split("and")[0].strip() if " and " in expr else "ALWAYS"
            if cond != "ALWAYS" and not any(k in cond for k in era_conds):
                continue
            tag_id = int(tm.group(1))
            if tag_id in (81, 62, 85):
                out[int(m.group(1))] = "dungeon"
            elif tag_id == 1:
                out[int(m.group(1))] = "elite"
    _ERA_TAGS = out
    return _ERA_TAGS


FAIRE_VENDORS = {"Lhara", "Professor Thaddeus Paleo", "Chronos", "Kruban Darkblade", "Sylannia", "Stamp Thunderhorn"}
_CRAFTED = {}


def crafted_by():
    """{itemId: profession name} for everything a crafting recipe makes (Forever's own DB2 tables,
    the same ones the profession guides are built from)."""
    if not _CRAFTED:
        from draft_professions import Client, CRAFT, I
        c = Client()
        for r in c.sla:
            made = c.creates.get(I(r["Spell"]))
            if made and I(r["SkillLine"]) in CRAFT:
                _CRAFTED.setdefault(made[0], CRAFT[I(r["SkillLine"])])
        _CRAFTED[0] = ""
    return _CRAFTED


def quest_fixes():
    """{questId: {"preAny": [...], "preAll": [...]}} from tools/quest_fixes.json: prerequisites the
    game enforces that Questie's data doesn't list, looked up by hand."""
    global _FIXES
    import json
    if _FIXES is None:
        path = pathlib.Path(__file__).parent / "quest_fixes.json"
        raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        _FIXES = {int(k): v for k, v in raw.items() if k.isdigit()}
    return _FIXES


def quest_spots():
    """{questId: [{what, map, points, ...}]} from tools/quest_spots.json (looked up by hand)."""
    if not _SPOTS:
        import json
        path = pathlib.Path(__file__).resolve().parent / "quest_spots.json"
        _SPOTS.update({int(k): v for k, v in json.loads(path.read_text(encoding="utf-8")).items() if not k.startswith("_")})
    return _SPOTS


def places():
    """{uiMap: [(left, top, right, bottom, name)]} from Onward/Places.lua (tools/make_places.py)."""
    if not _PLACES:
        cur = None
        path = pathlib.Path(__file__).resolve().parent.parent / "Onward" / "Places.lua"
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*\[(\d+)\] = \{", line)
            if m:
                cur = int(m.group(1))
                continue
            m = re.match(r'\s*\{ ([\d.]+), ([\d.]+), ([\d.]+), ([\d.]+), "(.*)" \}', line)
            if m and cur:
                _PLACES.setdefault(cur, []).append((*map(float, m.groups()[:4]), m.group(5)))
    return _PLACES


def dungeon_maps():
    from questiedb import map_names
    return {m for m, n in map_names().items() if "dungeon" in n.lower() or "raid" in n.lower()}


AREA_R = 6.0          # map units: spawns this close to a camp's densest point belong to it
AREA_APART = 14.0     # camps closer than this are one stretch of the same place, not two areas


def areas_of(pts):
    """The separate places an objective can be done: [((x, y), spawns), ...], biggest first, or
    [] when it is all one place. Densest point first, everything within AREA_R joins it; camps
    with under a tenth of the spawns (a stray mob or two) and camps next to a bigger one are
    left out."""
    left = list(dict.fromkeys(pts))
    if len(left) < 6:
        return []
    total, found = len(left), []
    while left:
        c = max(left, key=lambda p: (sum(1 for o in left if dist(p, o) < AREA_R), -p[0], -p[1]))
        members = [o for o in left if dist(c, o) < AREA_R]
        left = [o for o in left if dist(c, o) >= AREA_R]
        found.append((medoid(members), len(members)))
    found.sort(key=lambda a: (-a[1], a[0]))
    floor = max(3, round(total * 0.1))
    out = []
    for xy, n in found:
        if n >= floor and all(dist(xy, o) >= AREA_APART for o, _ in out):
            out.append((xy, n))
    return out[:5] if len(out) > 1 else []


def medoid(pts):
    if len(pts) > 300:
        pts = pts[:: len(pts) // 300 + 1]
    best = min(pts, key=lambda p: sum(math.dist(p, o) for o in pts))
    return round(best[0], 1), round(best[1], 1)


def dist(a, b):
    if a is None or b is None:
        return 60.0
    return math.dist(a, b)


def split_outliers(quests):
    """Far-above-range quests (a level 58 follow-up in a 38-45 zone) stay out of the route and are
    listed at the end of the file. Range = 10th..90th percentile of quest levels."""
    levels = sorted(q["level"] for q in quests.values())
    if not levels:
        return quests, []
    p90 = levels[min(len(levels) - 1, len(levels) * 9 // 10)]
    keep = {i: q for i, q in quests.items() if q["level"] <= p90 + 6}
    out = [q for q in quests.values() if q["level"] > p90 + 6]
    return keep, out


def route(zone, quests=None, presplit=False):
    Q = dict(quests if quests is not None else zone.quests)
    outliers = []
    if not presplit:
        Q, outliers = split_outliers(Q)
    done, ready, log = set(), set(), set()
    # per-quest remaining sub-objectives (for multi-location split quests)
    sub_rem = {}
    for i, q in Q.items():
        if q.get("subObjs"):
            sub_rem[i] = [{**q, "obj": sub["obj"], "objName": sub["name"], "mobs": sub["mobs"], "areas": sub["areas"]}
                          for sub in q["subObjs"]]
    # in-zone breadcrumbs leading to quest T must be accepted before T (accepting T locks them out)
    bc_for = {}
    for i, q in Q.items():
        t = q.get("breadcrumbFor")
        if t and t in Q and t != i:
            bc_for.setdefault(t, []).append(i)
    steps = []
    levels = sorted(q["level"] for q in Q.values())
    lo = levels[len(levels) // 10] if levels else 1
    hi = levels[-1] if levels else 60

    def available(q):
        i = q["id"]
        if i in done or i in log:
            return False
        if q["preAll"] and not all(p in done or p not in Q for p in q["preAll"]):
            return False
        local_pre = [p for p in q["preAny"] if p in Q]
        if local_pre and not any(p in done for p in local_pre):
            return False
        if i in bc_for and not all(b in done or b in log for b in bc_for[i]):
            return False
        return True

    def xy(loc):
        return loc[1] if loc and loc[0] == zone.map else None

    # start at the main faction hub of low-level open quests (prefer a real hub with >= 4 open
    # quests near the zone's entry level over a lone roadside quest at the zone edge)
    opens = [q for q in Q.values() if available(q) and xy(q["start"])]
    if opens:
        hub_count = lambda q: sum(1 for o in opens if dist(xy(o["start"]), xy(q["start"])) < NEAR)
        real_hubs = [q for q in opens if hub_count(q) >= 4 and q["level"] <= lo + 5]
        pool = real_hubs or opens
        first = min(pool, key=lambda q: (-hub_count(q) if real_hubs else q["level"], q["level"], q["id"]))
        pos = xy(first["start"])
    else:
        pos = (50.0, 50.0)
    gate = lo + 1

    def sim_level():
        return lo - 1 + (hi - lo + 2) * len(done) / max(1, len(Q))

    def cand_xy(verb, q):
        return {"turnin": xy(q["finish"]), "complete": q["obj"], "accept": xy(q["start"])}[verb]

    while len(done) < len(Q):
        # a quest with several camps is worked at the one nearest to where the route is now
        for q in Q.values():
            if q.get("areas") and q["id"] in log and q["id"] not in ready and not q.get("subObjs"):
                q["obj"] = min((a for a, _ in q["areas"]), key=lambda a: dist(pos, a))
        for subs in sub_rem.values():
            for sq in subs:
                if sq.get("areas"):
                    sq["obj"] = min((a for a, _ in sq["areas"]), key=lambda a: dist(pos, a))
        slvl = sim_level()
        flat_endgame = lo >= 54 and (hi - lo) <= 5
        lvl_scale = 2.0 if flat_endgame else 12.0
        acc_scale = 1.5 if flat_endgame else 10.0
        cands = []
        for q in Q.values():
            i = q["id"]
            if i in ready:
                cands.append((dist(pos, xy(q["finish"])) * 0.7, "turnin", q))
            elif i in log:
                lvl_pen = max(0.0, q["level"] - (slvl + 1.5)) * lvl_scale
                if i in sub_rem:
                    for sq in sub_rem[i]:
                        cands.append((dist(pos, sq["obj"]) + lvl_pen, "complete", sq))
                else:
                    cands.append((dist(pos, q["obj"]) + lvl_pen, "complete", q))
            elif available(q) and len(log) < LOG_SIZE and (q["minLevel"] or 0) <= max(gate, slvl + 1) and (flat_endgame or q["level"] <= max(gate + 3, slvl + 4)):
                lvl_pen = max(0.0, q["level"] - (slvl + 1.5)) * acc_scale
                cands.append((dist(pos, xy(q["start"])) * 0.8 + lvl_pen, "accept", q))
        if not cands:
            if gate < hi + 10:
                gate += 1
                continue
            break
        cost, verb, q = min(cands, key=lambda c: c[0])
        here = cand_xy(verb, q) or pos
        # bundle: everything doable at this spot, turn-ins first, then accepts, then objectives
        bundle = [c for c in cands if c[2] is q or (dist(here, cand_xy(c[1], c[2])) < NEAR)]
        order = {"turnin": 0, "accept": 1, "complete": 2}
        for _, v, b in sorted(bundle, key=lambda c: (order[c[1]], c[2]["level"], c[2]["id"], c[2].get("objName") or "")):
            i = b["id"]
            if v == "turnin" and i in ready:
                ready.discard(i); log.discard(i); done.add(i)
                steps.append(("turnin", b))
            elif v == "accept" and available(b) and len(log) < LOG_SIZE:
                log.add(i)
                steps.append(("accept", b))
                if not b["hasObjectives"]:      # talk-to / delivery quests are ready on accept
                    ready.add(i)
            elif v == "complete" and i in log and i not in ready:
                if i in sub_rem:
                    if b in sub_rem[i]:
                        sub_rem[i].remove(b)
                        steps.append(("complete", b))
                        if not sub_rem[i]:
                            ready.add(i)
                else:
                    ready.add(i)
                    steps.append(("complete", b))
        pos = here
    leftovers = [q for q in Q.values() if q["id"] not in done] + outliers
    if optimize_route:
        steps = optimize(zone, Q, steps, lo, hi)
        steps = flush_hubs(zone, Q, steps, lo, hi)
        steps = group_away(zone, Q, steps, lo, hi)
        steps = defer_away(zone, Q, steps, lo, hi)
        steps = flush_hubs(zone, Q, steps, lo, hi)
    refine_areas(zone, steps)
    return steps, leftovers, (lo, hi)


optimize_route = True


def refine_areas(zone, steps):
    """Once the order is settled, each several-camp objective takes the camp that adds the least
    travel between the step before it and the step after it."""
    for k, (v, q) in enumerate(steps):
        if v != "complete" or not q.get("areas"):
            continue
        prev = next((p for p in (step_xy(zone, *s) for s in reversed(steps[:k])) if p), None)
        nxt = next((p for p in (step_xy(zone, *s) for s in steps[k + 1:]) if p), None)
        q["obj"] = min((a for a, _ in q["areas"]),
                       key=lambda a: (dist(prev, a) if prev else 0) + (dist(a, nxt) if nxt else 0))


# ---------------------------------------------------------------- route quality + optimizer
def step_key(verb, q):
    return (verb, q["id"], q.get("objName"))


def step_xy(zone, verb, q):
    loc = {"accept": q["start"], "turnin": q["finish"]}.get(verb)
    if verb == "complete":
        return q["obj"]
    return loc[1] if loc and loc[0] == zone.map else None


def stats(zone, steps):
    """Total travel (map units, 0-100 per zone width) and revisits: arriving at a spot you
    already left earlier with somewhere else in between."""
    pts = [p for p in (step_xy(zone, v, q) for v, q in steps) if p]
    stops = []
    for p in pts:
        if not stops or dist(stops[-1], p) >= NEAR:
            stops.append(p)
    travel = sum(dist(a, b) for a, b in zip(stops, stops[1:]))
    # a trip back = a long leg (>= 15 map units, ~15% of the zone) ending somewhere already visited;
    # short hops between NPCs of one camp don't count
    trips_back = sum(1 for k, p in enumerate(stops)
                     if k > 1 and dist(stops[k - 1], p) >= 15 and any(dist(p, o) < NEAR for o in stops[:k - 1]))
    return travel, trips_back


HARD = 10000
LOG_HARD = 1000


def rule_meta(Q):
    """Precompute prerequisite/breadcrumb/split-objective tables once per route optimization."""
    pre_all = {}
    pre_any = {}
    bc_for = {}
    sub_need = {}
    for i, q in Q.items():
        pa = tuple(p for p in q["preAll"] if p in Q)
        if pa:
            pre_all[i] = pa
        py = tuple(p for p in q["preAny"] if p in Q)
        if py:
            pre_any[i] = py
        t = q.get("breadcrumbFor")
        if t and t in Q and t != i:
            bc_for.setdefault(t, []).append(i)
        if q.get("subObjs"):
            sub_need[i] = len(q["subObjs"])
    return pre_all, pre_any, bc_for, sub_need, max(1, len(Q))


def violations(Q, seq, lo, hi, loose=(), meta=None, max_bad=None):
    """Rules a route must keep.
    - HARD (10000): accept -> all objectives -> turn-in per quest, prerequisites turned in first
      (both preAll and local preAny), in-zone breadcrumbs accepted before their target quest.
    - LOG_HARD (1000): at most LOG_SIZE (20) quests held in the log at once.
    - Soft (1+): minLevel and questLevel progression against simulated player level."""
    pre_all, pre_any, bc_for, sub_need, n_q = meta or rule_meta(Q)
    accepted, ready, done = set(), set(), set()
    sub_done = {}
    span = (hi - lo + 2) / n_q
    base_lvl = lo - 1
    lvl_slack = 6.0 if (lo >= 54 and (hi - lo) <= 5) else 3.5
    bad = 0
    for v, q in seq:
        i = q["id"]
        if v == "accept":
            pa = pre_all.get(i)
            if pa and not all(p in done for p in pa):
                bad += HARD
            py = pre_any.get(i)
            if py and not any(p in done for p in py):
                bad += HARD
            bc = bc_for.get(i)
            if bc and not all(b in accepted for b in bc):
                bad += HARD
            if len(accepted) - len(done) >= LOG_SIZE:
                bad += LOG_HARD
            slvl = base_lvl + span * len(done)
            if (q["minLevel"] or 0) > slvl + 1:
                bad += 1
            if q["level"] > slvl + lvl_slack:
                bad += max(1, int(q["level"] - slvl - (lvl_slack - 1.0)))
            accepted.add(i)
            if not q["hasObjectives"] or i in loose:     # loose: its complete step is put back later
                ready.add(i)
        elif v == "complete":
            if i not in accepted:
                bad += HARD
            slvl = base_lvl + span * len(done)
            if q["level"] > slvl + lvl_slack:
                bad += max(1, int(q["level"] - slvl - (lvl_slack - 1.0)))
            need_n = sub_need.get(i)
            if need_n:
                c = sub_done.get(i, 0) + 1
                sub_done[i] = c
                if c >= need_n:
                    ready.add(i)
            else:
                ready.add(i)
        else:
            if i not in ready:
                bad += HARD
            done.add(i)
        if max_bad is not None and bad > max_bad:
            return bad
    return bad


REGION_R = 9.0        # map units (~350-400 yd): steps this close to a region's centre are "the same area"
SWITCH = 18.0         # cost of leaving an area, in map units: strongly favours finishing one area per sweep


AWAY = (-150.0, 50.0)  # stand-in spot for steps in another zone: one far-off area, so trips out are
                       # bundled and put where they cost least instead of wherever greedy left them


OVERSEA = 800.0       # map units added for a spot on another continent: a boat or zeppelin and the
                      # flights to and from its docks, about eight zone widths


def away_xy(zone, loc):
    """Where a spot on another map lies, in this zone's map units (so (130, 50) is just past the
    east edge). Another zone used to be one stand-in point for the whole world, which made a
    hand-in across the sea free to add to a trip next door; now each has its real place, and
    another continent is OVERSEA further off (spots there keep their distances to each other)."""
    m, xy = loc[0], loc[1]
    w, home = world_xy(m, xy), _REGION.get(zone.map)
    if not w or not home:
        return AWAY
    sx, sy = yard_scale(zone.map)
    x, y = (home[3] - w[1]) / sx, (home[2] - w[0]) / sy
    if continent(m) != continent(zone.map):
        x -= OVERSEA
    return (x, y)


def fixed_positions(zone, seq):
    """{(verb, id, objName): (x, y)} per step; steps in another zone sit where that zone really is
    (away_xy); steps without coordinates borrow the step before them."""
    pos, last = {}, None
    for v, q in seq:
        loc = step_loc(zone, v, q)
        p = step_xy(zone, v, q) or (away_xy(zone, loc) if loc and loc[0] != zone.map else None) or last
        pos[step_key(v, q)] = p
        last = p
    first = next((p for p in pos.values() if p), (50.0, 50.0))
    return {k: p or first for k, p in pos.items()}


def regions(pos):
    """Group step positions into areas: densest point first, everything within REGION_R joins it."""
    pts = list(dict.fromkeys(pos.values()))
    dense = sorted(pts, key=lambda p: (-sum(1 for o in pts if dist(p, o) < REGION_R), p))
    centres, label = [], {}
    for p in dense:
        k = next((i for i, c in enumerate(centres) if dist(c, p) < REGION_R), None)
        if k is None:
            centres.append(p)
            k = len(centres) - 1
        label[p] = k
    return {key: label[p] for key, p in pos.items()}


def area_changes(zone, steps):
    """How often the route leaves an area it comes back to later (the back-and-forth a player sees)."""
    pos = fixed_positions(zone, steps)
    reg = regions(pos)
    seen, prev, back = set(), None, 0
    for v, q in steps:
        r = reg[step_key(v, q)]
        if r != prev:
            back += r in seen
            seen.add(r)
            prev = r
    return back


def hub_points(zone, pos):
    """Flight-master positions on this zone's map (falling back to inns), used to anchor legs to
    far-away zones and other continents so trips out always depart from and return to a town hub
    instead of being wedged between outdoor field camps on the zone's far edge."""
    fms = [p for p, _ in flight_masters_for(zone).get(zone.map, [])]
    if fms:
        return fms
    inns = [p for p, _ in inns_for(zone)]
    if inns:
        return inns
    return []


def far_steps(zone, seq, hubs):
    """Keys of steps on another continent or in a distant zone that require flying out of a hub."""
    out = set()
    zcont = continent(zone.map)
    for v, q in seq:
        loc = step_loc(zone, v, q)
        if not loc or loc[0] == zone.map:
            continue
        m, xy = loc
        if continent(m) != zcont:
            out.add(step_key(v, q))
            continue
        if hubs:
            dmin = min((wdist(zone.map, h, m, xy) or 1e9) for h in hubs)
            if dmin > 2400:
                out.add(step_key(v, q))
    return out


def make_leg_fn(pos, reg, hubs, far):
    def leg(a, b):
        sw = SWITCH if reg[a] != reg[b] else 0
        if hubs and ((a in far) != (b in far)):
            pin = pos[b] if a in far else pos[a]
            pout = pos[a] if a in far else pos[b]
            fm = min(hubs, key=lambda h: dist(pin, h))
            return dist(pin, fm) + dist(fm, pout) + sw
        return dist(pos[a], pos[b]) + sw
    return leg


def overlap_double_kills(Q, seq):
    """Count non-chained overlapping-mob / same-camp (<6.5 map units) quest pairs where one finishes
    before the other is accepted, causing players to kill the same mobs twice."""
    acc_pos, comp_last, mobs_of, xy_of = {}, {}, {}, {}
    for idx, (v, q) in enumerate(seq):
        qid = q["id"]
        if v == "accept":
            acc_pos[qid] = idx
        elif v == "complete":
            comp_last[qid] = idx
            if q.get("mobs"):
                mobs_of.setdefault(qid, set()).update(m.split("@")[0] for m in q["mobs"])
            if q.get("obj"):
                xy_of.setdefault(qid, []).append(q["obj"])
    pre = {qid: set(q.get("preAll") or ()) | set(q.get("preAny") or ()) for qid, q in Q.items()}
    qids = sorted(comp_last)
    pen = 0.0
    for i, qa in enumerate(qids):
        for qb in qids[i + 1:]:
            if qa in pre.get(qb, ()) or qb in pre.get(qa, ()):
                continue
            ca, cb = comp_last[qa], comp_last[qb]
            aa, ab = acc_pos.get(qa), acc_pos.get(qb)
            if aa is None or ab is None or not (ca < ab or cb < aa):
                continue
            if mobs_of.get(qa, set()) & mobs_of.get(qb, set()):
                pen += 45.0
            elif any(dist(pa, pb) <= 6.5 for pa in xy_of.get(qa, ()) for pb in xy_of.get(qb, ())):
                pen += 25.0
    return pen


def optimize(zone, Q, steps, lo, hi):
    """Simulated annealing on travel plus a fixed cost per area change, from several seeds; keeps
    the cheapest route that breaks no more rules than the greedy one."""
    seq = list(steps)
    if len(seq) < 6:
        return seq
    # objectives nobody can place ride along with their turn-in: "finish it, then hand it in"
    # (pinned to whatever came before them, they used to drag whole areas around)
    loose = {q["id"] for v, q in seq if v == "complete" and not q.get("objName") and not step_loc(zone, v, q)}
    turned = {q["id"] for v, q in seq if v == "turnin"}
    loose &= turned
    seq = [(v, q) for v, q in seq if not (v == "complete" and q["id"] in loose)]
    if len(seq) < 6:
        return reattach(steps, seq, loose)
    meta = rule_meta(Q)
    base_bad = violations(Q, seq, lo, hi, loose, meta=meta)
    pos = fixed_positions(zone, seq)
    reg = regions(pos)
    hubs = hub_points(zone, pos)
    far = far_steps(zone, seq, hubs)
    leg_fn = make_leg_fn(pos, reg, hubs, far)
    runs = [anneal(Q, seq, lo, hi, base_bad, pos, reg, seed=k, loose=loose, meta=meta, leg_fn=leg_fn) for k in range(4)]
    return reattach(steps, min(runs, key=lambda s: route_cost(s, pos, reg, leg_fn) + 25.0 * area_changes(zone, s) + overlap_double_kills(Q, s)), loose)


def flush_hubs(zone, Q, steps, lo, hi):
    """Zygor/RestedXP-style hub flushing: whenever the route is already standing at an in-zone town
    or quest hub, pull forward any ready turn-ins and available accepts at that exact same hub
    instead of leaving them in your bags until a later visit. Frees quest log space early and
    unlocks follow-up chains before you head back out into the field."""
    seq = list(steps)
    meta = rule_meta(Q)
    hard = lambda s: violations(Q, s, lo, hi, meta=meta) // LOG_HARD
    base_hard = hard(seq)
    base_soft = violations(Q, seq, lo, hi, meta=meta)

    def in_zone_hub_xy(s):
        v, q = s
        if v not in ("accept", "turnin"):
            return None
        loc = q["start"] if v == "accept" else q["finish"]
        return loc[1] if loc and loc[0] == zone.map else None

    for _ in range(3):
        changed = False
        i = 0
        while i < len(seq):
            p = in_zone_hub_xy(seq[i])
            if not p:
                i += 1
                continue
            # find end of this contiguous hub visit (all consecutive in-zone steps within NEAR)
            end = i + 1
            while end < len(seq):
                pe = step_xy(zone, *seq[end])
                if pe and dist(p, pe) < NEAR:
                    end += 1
                else:
                    break
            # 1. Pull forward any later turn-ins at this exact same hub that are ALREADY ready here
            k = end
            while k < len(seq):
                pk = in_zone_hub_xy(seq[k])
                if seq[k][0] == "turnin" and pk and dist(p, pk) < NEAR:
                    cand = seq[:end] + [seq[k]] + seq[end:k] + seq[k + 1:]
                    if hard(cand) <= base_hard:
                        seq = cand
                        end += 1
                        changed = True
                        k += 1
                        continue
                k += 1
            # 2. Pull forward any later accepts at this exact same hub whose prereqs are now done
            #    and that don't violate level progression or log cap
            k = end
            while k < len(seq):
                pk = in_zone_hub_xy(seq[k])
                if seq[k][0] == "accept" and pk and dist(p, pk) < NEAR:
                    cand = seq[:end] + [seq[k]] + seq[end:k] + seq[k + 1:]
                    if violations(Q, cand, lo, hi, meta=meta, max_bad=base_soft) <= base_soft:
                        seq = cand
                        end += 1
                        changed = True
                        k += 1
                        continue
                k += 1
            i = end
        if not changed:
            break
    return seq


def reattach(steps, seq, loose):
    """Put each loose `complete` step back right before its quest's turn-in."""
    if not loose:
        return seq
    by_id = {q["id"]: (v, q) for v, q in steps if v == "complete" and q["id"] in loose}
    out = []
    for v, q in seq:
        if v == "turnin" and q["id"] in by_id:
            out.append(by_id[q["id"]])
        out.append((v, q))
    return out


def route_cost(s, pos, reg, leg_fn=None):
    keys = [step_key(v, q) for v, q in s]
    if leg_fn:
        return sum(leg_fn(a, b) for a, b in zip(keys, keys[1:]))
    return sum(dist(pos[a], pos[b]) + (SWITCH if reg[a] != reg[b] else 0) for a, b in zip(keys, keys[1:]))


def anneal(Q, seq, lo, hi, base_bad, pos, reg, iters=None, seed=1, loose=(), meta=None, leg_fn=None):
    """Lift a run of 1-30 steps and drop it anywhere else. Early on it accepts a slightly worse
    route so whole area visits can be regrouped later. Rule checks run only on moves it would
    accept. Keeps the best route."""
    import random
    rng = random.Random(seed)
    meta = meta or rule_meta(Q)
    n = len(seq)
    iters = iters or min(1_500_000, 7500 * n)
    cur = list(seq)
    K = lambda s, k: step_key(s[k][0], s[k][1])

    def leg(a, b):
        return leg_fn(a, b) if leg_fn else (dist(pos[a], pos[b]) + (SWITCH if reg[a] != reg[b] else 0))

    cur_cost = route_cost(cur, pos, reg, leg_fn)
    best, best_cost = list(cur), cur_cost
    t0, t1 = 12.0, 0.05
    maxL = max(2, min(30, n // 3))
    for it in range(iters):
        T = t0 * (t1 / t0) ** (it / iters)
        L = min(maxL, int(rng.expovariate(1 / 5)) + 1)
        i = rng.randint(1, n - L)
        j = rng.randint(1, n - L)          # insert index in the list without the segment
        if j == i:
            continue
        a, s0, s1 = K(cur, i - 1), K(cur, i), K(cur, i + L - 1)
        b = K(cur, i + L) if i + L < n else None
        gain = leg(a, s0) + (leg(s1, b) - leg(a, b) if b else 0)
        rest = cur[:i] + cur[i + L:]
        left = K(rest, j - 1)
        right = K(rest, j) if j < len(rest) else None
        add = leg(left, s0) + (leg(s1, right) - leg(left, right) if right else 0)
        delta = add - gain
        if delta < 0 or rng.random() < math.exp(-delta / T):
            cand = rest[:j] + cur[i:i + L] + rest[j:]
            if violations(Q, cand, lo, hi, loose, meta=meta, max_bad=base_bad) <= base_bad:
                cur, cur_cost = cand, cur_cost + delta
                if cur_cost < best_cost - 1e-9:
                    best, best_cost = list(cur), cur_cost
    return best


# ---------------------------------------------------------------- flights
_FM = {}
_NAMES = {}
FLY_MIN_LEG = 45          # map units: a dock this close is walked to, not flown to
# Flights inside a zone: the same travel-time rule as Onward's flight advice (Travel.lua). Taxis
# make ~25 yd/s along the straight line, plus ~15 s to talk, take off and land; a flight goes in
# when it saves 30 s and 15% of the run. You run 7 yd/s, or ride 11.2 from MOUNT_LEVEL.
TAXI_SPEED, FLIGHT_OVERHEAD, MIN_SAVE, NEW_SHARE = 25.0, 15.0, 30.0, 0.15
RUN_SPEED, MOUNT_SPEED, MOUNT_LEVEL = 7.0, 11.2, 40
_YD = {}


def yard_scale(m):
    """Yards per map unit (0-100) along x and y for a uiMap, from the game's UiMapAssignment
    (a zone map is rarely square: Stranglethorn is 6381 yd wide and 4254 tall)."""
    if not _YD:
        import csv
        path = pathlib.Path(__file__).resolve().parent / "data" / "db2" / "1.60.1.70938" / "UiMapAssignment.csv"
        for r in csv.DictReader(open(path, encoding="utf-8")):
            if r["OrderIndex"] == "0":
                _YD[int(r["UiMapID"])] = ((float(r["Region_4"]) - float(r["Region_1"])) / 100,
                                          (float(r["Region_3"]) - float(r["Region_0"])) / 100)
                _REGION[int(r["UiMapID"])] = tuple(float(r[f"Region_{k}"]) for k in (0, 1, 3, 4))
    return _YD.get(m, (40.0, 40.0))


_REGION = {}


def world_xy(m, xy):
    """World yards (x = north, y = west) of a map point, or None for a map with no world region."""
    yard_scale(m)
    r = _REGION.get(m)
    if not r or not xy:
        return None
    return (r[2] - xy[1] / 100 * (r[2] - r[0]), r[3] - xy[0] / 100 * (r[3] - r[1]))


def wdist(m0, p0, m1, p1):
    """Yards between points on two maps of one continent (None when either can't be placed)."""
    a, b = world_xy(m0, p0), world_xy(m1, p1)
    return math.hypot(a[0] - b[0], a[1] - b[1]) if a and b else None


def flight_saves_far(m0, p0, m1, p1, a, b, level):
    """Like flight_saves, for a step in another zone of the same continent: fly a -> b (flight
    masters on m0 and m1) only when it beats going on foot. A hand-in just over the border
    used to get a flight because the map changed."""
    v = MOUNT_SPEED if level >= MOUNT_LEVEL else RUN_SPEED
    walk, d0, air, d1 = wdist(m0, p0, m1, p1), wdist(m0, p0, m0, a), wdist(m0, a, m1, b), wdist(m1, b, m1, p1)
    if None in (walk, d0, air, d1):
        return True
    fly = d0 / v + air / TAXI_SPEED + FLIGHT_OVERHEAD + d1 / v
    return walk - fly >= max(MIN_SAVE, NEW_SHARE * walk)


def ydist(m, a, b):
    """Yards between two points on map m."""
    sx, sy = yard_scale(m)
    return math.hypot((a[0] - b[0]) * sx, (a[1] - b[1]) * sy)


def flight_saves(m, p0, p1, a, b, level):
    """Does flying a -> b (flight master spots) beat running p0 -> p1 on map m?"""
    v = MOUNT_SPEED if level >= MOUNT_LEVEL else RUN_SPEED
    walk = ydist(m, p0, p1) / v
    fly = ydist(m, p0, a) / v + ydist(m, a, b) / TAXI_SPEED + FLIGHT_OVERHEAD + ydist(m, b, p1) / v
    return walk - fly >= max(MIN_SAVE, NEW_SHARE * walk)


def step_loc(zone, verb, q):
    """(map, (x, y)) of a step, any zone."""
    if verb == "complete":
        return (zone.map, q["obj"]) if q["obj"] else q.get("objFar")
    loc = q["start"] if verb == "accept" else q["finish"]
    return (loc[0], loc[1]) if loc else None


def flight_masters_for(zone):
    from questiedb import flight_masters, map_names
    key = zone.faction[0]
    if key not in _FM:
        _FM[key] = flight_masters(zone.db, zone.a2m, key)
    if not _NAMES:
        _NAMES.update(map_names())
    return _FM[key]


_INNS = {}
HUB = 12             # map units: steps this close to an inn count as that town's hub
MIN_HUB_STEPS = 6    # a guide gets a "set your hearthstone" step only at a real quest hub


def inns_for(zone):
    """[((x, y), name)] innkeepers on this zone's map friendly to its faction."""
    from questiedb import flight_masters, INNKEEPER
    key = zone.faction[0]
    if key not in _INNS:
        _INNS[key] = flight_masters(zone.db, zone.a2m, key, INNKEEPER)
    return _INNS[key].get(zone.map, [])


def add_home(zone, entries):
    """Insert ("home", inn) before the first step at the guide's busiest inn town: the place you
    come back to most is where your hearthstone should take you."""
    inns = inns_for(zone)
    if not inns:
        return entries
    pts = [(k, step_xy(zone, v, q)) for k, (v, q) in enumerate(entries) if v not in ("fly", "home", "boat")]
    best, best_n = None, 0
    for xy, name in inns:
        n = sum(1 for _, p in pts if p and dist(p, xy) < HUB)
        if n > best_n:
            best, best_n = (xy, name), n
    if not best or best_n < MIN_HUB_STEPS:
        return entries
    first = next(k for k, p in pts if p and dist(p, best[0]) < HUB)
    inn = {"map": zone.map, "xy": best[0], "name": best[1]}
    return entries[:first] + [("home", inn)] + entries[first:]


def nearest_fm(fms, m, xy):
    best = None
    for p, name in fms.get(m, []):
        d = dist(p, xy)
        if best is None or d < best[0]:
            best = (d, p, name)
    return best


# Between continents there are no flights: boats and zeppelins (the same docks as Travel.lua's
# CROSSINGS). faction None = anyone.
CROSSINGS = [
    ("boat", None, (2548, (79.5, 52.7), "Powderfuse Port"), (1446, (67.6, 23.1), "Steamwheedle Port")),
    ("boat", None, (1434, (25.8, 73.1), "Booty Bay"), (1413, (63.7, 38.6), "Ratchet")),
    ("zeppelin", "H", (1434, (31.3, 29.2), "Grom'gol"), (1411, (50.8, 13.6), "Orgrimmar")),
    ("zeppelin", "H", (1420, (60.8, 58.8), "Undercity"), (1411, (50.6, 12.6), "Orgrimmar")),
    ("boat", "A", (1453, (22.8, 56.1), "Stormwind Harbor"), (1439, (32.4, 43.8), "Auberdine")),
    ("boat", "A", (1437, (4.6, 57.1), "Menethil Harbor"), (1445, (71.6, 56.4), "Theramore")),
    ("boat", "A", (1437, (4.8, 63.6), "Menethil Harbor"), (1439, (32.4, 43.8), "Auberdine")),
    ("boat", "A", (1424, (50.7, 68.6), "Southshore"), (1439, (32.4, 43.8), "Auberdine")),
]
_CONT = {}


def continent(m):
    """The continent a uiMap is on, from the game's AreaTable (via Questie's area -> map table)."""
    if not _CONT:
        import csv
        from questiedb import area_to_uimap
        path = pathlib.Path(__file__).resolve().parent / "data" / "db2" / "1.60.1.70938" / "AreaTable.csv"
        conts = {int(r["ID"]): r["ContinentID"] for r in csv.DictReader(open(path, encoding="utf-8"))}
        for area, um in area_to_uimap().items():
            if area in conts:
                _CONT.setdefault(um, conts[area])
    return _CONT.get(m)


def crossing(zone, m0, p0, m1, p1):
    """The boat or zeppelin from continent(m0) to continent(m1) that makes the trip shortest:
    (kind, (map, xy, name) here, (map, xy, name) there), or None. Docks on another map than the
    start / end count as a flight away (60 map units)."""
    c0, c1 = continent(m0), continent(m1)
    best = None
    for kind, fac, A, B in CROSSINGS:
        if fac and fac != zone.faction[0]:
            continue
        for here, there in ((A, B), (B, A)):
            if continent(here[0]) == c0 and continent(there[0]) == c1:
                cost = (dist(p0, here[1]) if here[0] == m0 else 60) + (dist(there[1], p1) if there[0] == m1 else 60)
                if best is None or cost < best[0]:
                    best = (cost, (kind, here, there))
    return best and best[1]


# Flights and boats are no longer written into guides: a step says where it is and the addon
# works out the way there from where the player stands (Waypoint.lua's travel plan). Written
# travel was right only for a player standing where the route expected, and wrong whenever a
# quest was already done, skipped or not on offer. add_flights still runs: add_home and the
# route statistics read its legs. True brings the old fly / "take the boat" steps back.
BAKE_TRAVEL = False


def add_flights(zone, steps, level=1):
    """Insert ("fly", leg) entries where a route changes zone (fly out and back), or makes a long
    run inside the zone that two of its flight masters cut short. A change of continent becomes
    fly to the dock's flight master, ("boat", crossing), fly on from the far dock's flight master."""
    fms = flight_masters_for(zone)
    out, pos = [], None

    def fly(a, b, ma, mb):
        (_, pa, na), (_, pb, nb) = a, b
        out.append(("fly", {"from": (ma, pa, na), "to": (mb, pb, nb), "zone": _NAMES.get(mb, "")}))

    for verb, q in steps:
        loc = step_loc(zone, verb, q)
        if loc and pos and continent(pos[0]) != continent(loc[0]):
            (m0, p0), (m1, p1) = pos, loc
            cx = crossing(zone, m0, p0, m1, p1)
            if cx:
                kind, here, there = cx
                a, dock_a = nearest_fm(fms, m0, p0), nearest_fm(fms, here[0], here[1])
                if a and dock_a and a[1] != dock_a[1] and not (here[0] == m0 and dist(p0, here[1]) < FLY_MIN_LEG):
                    fly(a, dock_a, m0, here[0])
                out.append(("boat", {"kind": kind, "from": here, "to": there}))
                dock_b, b = nearest_fm(fms, there[0], there[1]), nearest_fm(fms, m1, p1)
                if dock_b and b and dock_b[1] != b[1] and not (there[0] == m1 and dist(there[1], p1) < FLY_MIN_LEG):
                    fly(dock_b, b, there[0], m1)
            out.append((verb, q))
            pos = loc
            continue
        if loc and pos:
            (m0, p0), (m1, p1) = pos, loc
            a, b = nearest_fm(fms, m0, p0), nearest_fm(fms, m1, p1)
            leg = None
            if a and b and m0 != m1 and flight_saves_far(m0, p0, m1, p1, a[1], b[1], level):
                leg = (a, b, m0, m1)
            elif a and b and m0 == m1 and a[1] != b[1] and flight_saves(m0, p0, p1, a[1], b[1], level):
                leg = (a, b, m0, m1)
            if leg:
                (_, pa, na), (_, pb, nb), ma, mb = leg
                out.append(("fly", {"from": (ma, pa, na), "to": (mb, pb, nb), "zone": _NAMES.get(mb, "")}))
        out.append((verb, q))
        if loc:
            pos = loc
    return out


def group_away(zone, Q, steps, lo, hi):
    """Pull steps in another zone next to the previous step in that same zone when the rules allow,
    so one trip (and one flight) covers them."""
    seq = list(steps)
    base = violations(Q, seq, lo, hi)
    k = 0
    while k < len(seq):
        loc = step_loc(zone, *seq[k])
        if loc and loc[0] != zone.map:
            j = k - 1
            while j >= 0:
                lj = step_loc(zone, *seq[j])
                if lj and lj[0] == loc[0]:
                    break
                j -= 1
            if 0 <= j < k - 1:
                cand = seq[:j + 1] + [seq[k]] + seq[j + 1:k] + seq[k + 1:]
                if violations(Q, cand, lo, hi) <= base:
                    seq = cand
        k += 1
    return seq


DEFER_BLOCK = 6       # steps that may follow an other-zone step to the end of the guide with it


def defer_away(zone, Q, steps, lo, hi):
    """Steps in another zone that nothing later depends on go to the end of the guide: you leave
    the zone for them once, when you're done here, instead of in the middle. A step stays where
    it is when moving it would break a rule (its quest continues in this zone, or a quest here
    needs it handed in first). The tail is then ordered as one tour: nearest next, rules kept."""
    def away(s):
        loc = step_loc(zone, *s)
        return bool(loc and loc[0] != zone.map)

    seq = list(steps)
    # enforce both hard quest/prereq ordering AND the 20-quest log limit (soft level gates may shift)
    hard = lambda s: violations(Q, s, lo, hi) // LOG_HARD
    base = hard(seq)
    # the tail that is already there: everything after the last step in this zone
    last_home = max((k for k, s in enumerate(seq) if not away(s) and step_loc(zone, *s)), default=len(seq) - 1)
    body, tail = seq[:last_home + 1], seq[last_home + 1:]
    for k in range(len(body) - 1, -1, -1):
        if k >= len(body) or not away(body[k]):
            continue
        # a placeless step right after it (an objective nobody can place) belongs to the trip
        cand_body, moved = body[:k] + body[k + 1:], [body[k]]
        if hard(cand_body + moved + tail) <= base:
            body, tail = cand_body, moved + tail
            continue
        # It can't go alone: the rest of its quest, or a follow-up, comes later in this zone
        # ("Screecher Spirits": taken and handed in at Steamwheedle Port, done in Feralas, and it
        # sat in the middle of Tanaris). Then the trip goes to the end with what hangs on it,
        # when that is only a few steps; a long chain through this zone stays where it is.
        gone = {body[k][1]["id"]} if body[k][0] != "accept" else set()
        whole = {body[k][1]["id"]} if body[k][0] == "accept" else set()
        grew = True
        while grew:
            grew = False
            for v, q in body[k + 1:]:
                pre = set(q["preAll"] or ()) | set(q["preAny"] or ())
                if q["id"] not in whole and pre & (gone | whole):
                    whole.add(q["id"])
                    grew = True
        block = [j for j in range(k, len(body))
                 if j == k or body[j][1]["id"] in whole or (body[j][1]["id"] in gone and j > k)]
        # If moving just this out-of-zone turnin failed (often due to LOG_SIZE while held across
        # the zone), try deferring its entire quest + short follow-ups together to the tail.
        if body[k][0] == "turnin":
            qid = body[k][1]["id"]
            qblock = [j for j in range(len(body)) if body[j][1]["id"] == qid]
            if len(qblock) <= DEFER_BLOCK:
                qpick = set(qblock)
                cand_body2 = [s for j, s in enumerate(body) if j not in qpick]
                moved2 = [body[j] for j in qblock]
                if hard(cand_body2 + moved2 + tail) <= base:
                    body, tail = cand_body2, moved2 + tail
                    continue
        if len(block) - 1 > DEFER_BLOCK:
            continue
        pick = set(block)
        cand_body = [s for j, s in enumerate(body) if j not in pick]
        moved = [body[j] for j in block]
        if hard(cand_body + moved + tail) <= base:
            body, tail = cand_body, moved + tail
    # one tour through the tail: strongly prefer staying in the same zone and continent
    pos_of = lambda s: (away_xy(zone, step_loc(zone, *s)) if away(s) else step_xy(zone, *s)) if step_loc(zone, *s) else None
    map_of = lambda s: (step_loc(zone, *s)[0] if step_loc(zone, *s) else None)
    here = next((p for p in (step_xy(zone, *s) for s in reversed(body)) if p), None)
    cur_map = zone.map
    out, rest = [], list(tail)
    while rest:
        def tail_cost(i):
            s = rest[i]
            p, m = pos_of(s), map_of(s)
            c = dist(here, p) if here and p else 0.0
            if m and cur_map and m != cur_map:
                c += 60.0
                if continent(m) != continent(cur_map):
                    c += 500.0
            return c
        order = sorted(range(len(rest)), key=tail_cost)
        pick = next((i for i in order if hard(body + out + [rest[i]] + rest[:i] + rest[i + 1:]) <= base), 0)
        s = rest.pop(pick)
        out.append(s)
        here = pos_of(s) or here
        cur_map = map_of(s) or cur_map
    return body + out


def fmt_at(loc):
    if not loc:
        return ""
    m, (x, y) = loc[0], loc[1]
    return f" |at {m} {x:.1f},{y:.1f}"


def guide_id(name, faction, band=None):
    base = "".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-")
    while "--" in base:
        base = base.replace("--", "-")
    return f"{base}-{faction[0].lower()}" + (f"-{band}" if band else "")


TIER_TAG = {1: " |value mid", 2: " |value low"}


def loose_note(zone, q):
    """What is known about a quest the guide can't lead you to, for its accept step: the item it
    starts from and what drops it, or the giver's name, and who takes it in the end."""
    db = zone.db
    fin = q["finish"][2] if q.get("finish") and q["finish"][2] else None
    end = f". Hand it in to {fin}" if fin else ""
    item = q.get("startItemId")
    if item:
        name = s(db.field("Item-", item, 1)) or q.get("startItem") or "an item"
        mobs = [s(db.npc(n, "name")) for n in lua_list(db.field("Item-", item, 2)) if n]
        objs = [s(db.obj(o, "name")) for o in lua_list(db.field("Item-", item, 3)) if o]
        src = list(dict.fromkeys(x for x in mobs + objs if x))[:3]
        if src:
            return f"Starts from the item {name}, found on {', '.join(src)}{end}"
        return f"Starts from the item {name}; where it comes from isn't on record{end}"
    sb = db.quest(q["id"], "startedBy") or {}
    sb = sb if isinstance(sb, dict) else dict(enumerate(lua_list(sb), 1))
    givers = [s(db.npc(i, "name")) for i in lua_list(sb.get(1)) if i] + [s(db.obj(i, "name")) for i in lua_list(sb.get(2)) if i]
    givers = [g for g in givers if g]
    if givers:
        return f"Starts from {givers[0]}, whose place isn't on record{end}"
    return f"No quest giver on record: it most likely starts from an item you loot or find in this zone{end}"


def gate_tags(zone, q):
    """What the game asks before it offers the quest, for the accept step: |lvl <minimum level>,
    |pre a,b (all turned in), |preany a,b (one of them), and |exclusive a,b (taking or finishing
    any of these locks this quest out, e.g. a breadcrumb's target quest)."""
    out = ""
    if (q.get("minLevel") or 0) > 1:
        out += f" |lvl {q['minLevel']}"
    if q.get("preAll"):
        out += " |pre " + ",".join(str(p) for p in q["preAll"])
    any_ = [p for p in q.get("preAny") or [] if zone.db.quest(p, "breadcrumbForQuestId") != q["id"]]
    if any_:
        out += " |preany " + ",".join(str(p) for p in any_)
    excl = []
    if q.get("breadcrumbFor"):
        excl.append(q["breadcrumbFor"])
    for x in q.get("exclusive") or []:
        if x not in excl and all(zone.who(x)):
            excl.append(x)
    if excl:
        out += " |exclusive " + ",".join(str(x) for x in excl)
    if q.get("minRep"):
        fid, val = q["minRep"]
        if val > 0 or fid in (87, 576, 910, 2747):
            out += f" |rep {fid}:{val}"
    return out


def flight_tiers(zone, entries, tiers):
    """A flight is only worth taking when a quest it serves is kept: out-legs take the lowest
    tier of the steps after them (until the next flight), return legs the steps before them."""
    out = {}
    fly_idx = [i for i, (v, _) in enumerate(entries) if v in ("fly", "boat")]
    for n, i in enumerate(fly_idx):
        leg = entries[i][1]
        prev_i = fly_idx[n - 1] if n > 0 else -1
        next_i = fly_idx[n + 1] if n + 1 < len(fly_idx) else len(entries)
        if leg["to"][0] != zone.map:   # boats: from/to are (map, xy, name) like flights
            seg = entries[i + 1:next_i]
        elif leg["from"][0] != zone.map:
            seg = entries[prev_i + 1:i]
        else:
            seg = []
        ts = [tiers.get(q["id"], 0) for v, q in seg if v not in ("fly", "home", "boat")]
        out[i] = min(ts) if ts else 0
    return out


ZONE_INTRO_NOTE = {
    2482: "Entering Mount Hyjal: head south from Everlook through Darkwhisper Gorge (level 60 elites). Grab Shroud of the Winter Wilds from Evie Whirlbrew in Everlook (60.8, 37.8) for a shrouding potion to ride past safely, then grab the Mount Hyjal flight path once inside.",
}


def render(zone, steps, leftovers, levels, name, faction, gid=None, next_id=None, tiers=None):
    tiers = tiers or {}
    gid = gid or guide_id(name, faction)
    clean = lambda t: str(t).replace("|", "/").replace("]]", "] ]")
    out = [
        f"-- DRAFT {name} ({faction}) generated {datetime.date.today()} by tools/draft_guide.py",
        "-- from Questie's Forever database (GPL-3.0). The order is computed, not played:",
        "-- play it with /ow rec running and fix what feels wrong. Coordinates are spawn medoids.",
        "Onward:RegisterGuide{",
        f'  id = "{gid}", title = "{name} ({levels[0]}-{levels[1]})", faction = "{faction}", zone = "{name}",',
        f"  levels = {{ {levels[0]}, {levels[1]} }},",
    ]
    if next_id:
        out.append(f'  next = "{next_id}",')
    out.append("  steps = [[")
    intro_note = ZONE_INTRO_NOTE.get(zone.map)
    entries = add_home(zone, add_flights(zone, steps, levels[0]))
    ftiers = flight_tiers(zone, entries, tiers)
    emitted_picks = set()
    for idx, (verb, q) in enumerate(entries):
        if verb == "home":
            x, y = q["xy"]
            out.append(f"home |npc {clean(q['name'])} |at {q['map']} {x:.1f},{y:.1f}  -- set your hearthstone at the inn")
            continue
        if verb in ("fly", "boat") and not BAKE_TRAVEL:
            continue
        if verb == "boat":
            (fm, fp, fn), (tm, tp, tn) = q["from"], q["to"]
            out.append(f"goto {fm} {fp[0]:.1f},{fp[1]:.1f} 15 |note Take the {q['kind']} to {clean(tn)}"
                       f"{TIER_TAG.get(ftiers.get(idx, 0), '')}  -- {q['kind']} {clean(fn)} to {clean(tn)}")
            continue
        if verb == "fly":
            (fm, fp, fn), (tm, tp, tn) = q["from"], q["to"]
            where = f"{q['zone']} ({clean(tn)})" if q["zone"] and tm != zone.map else clean(tn)
            out.append(f"fly {tm} {tp[0]:.1f},{tp[1]:.1f} |from {fm} {fp[0]:.1f},{fp[1]:.1f} |npc {where}"
                       f"{TIER_TAG.get(ftiers.get(idx, 0), '')}  -- flight master {clean(fn)}")
            continue
        title = f"  -- {clean(q['name'])} ({q['level']})"
        who = TIER_TAG.get(tiers.get(q["id"], 0), "")
        if q["classes"]:
            who += " |class " + ",".join(q["classes"])
        if q["races"]:
            who += " |race " + ",".join(q["races"])
        if q.get("group"):
            who += " |group " + q["group"]
        if verb == "accept":
            loc = q["start"]
            npc = f" |npc {clean(loc[2])}" if loc and loc[2] else ""
            fix_note = quest_fixes().get(q["id"], {}).get("acceptNote")
            note = (f" |note {clean(fix_note)}" if fix_note else
                    f" |note Starts from {clean(q['startItem'])}" if q["startItem"] else "")
            # Quests with no known spot OR started by a random mob drop (not a clickable world
            # object) are |loose: the addon doesn't halt the linear route waiting for RNG, lists
            # them in "to find here", and brings the step up immediately when the item drops.
            item = f" |startitem {q['startItemId']}" if q.get("startItemId") else ""
            is_loose = (not loc) or bool(q.get("startIsDrop"))
            loose = " |loose" if is_loose else ""
            mobs = f" |mobs {';'.join(q['startMobs'])}" if q.get("startMobs") else ""
            if is_loose:
                note = f" |note {clean(loose_note(zone, q))}"
            elif intro_note and not note:
                note = f" |note {clean(intro_note)}"
                intro_note = None
            out.append(f"accept {q['id']}{npc}{fmt_at(loc)}{mobs}{note}{item}{loose}{who}{gate_tags(zone, q)}{title}")
        elif verb == "complete":
            at = f" |at {zone.map} {q['obj'][0]:.1f},{q['obj'][1]:.1f}" if q["obj"] else fmt_at(q.get("objFar"))
            obj_tag = f" |obj {clean(q['objName'])}" if q.get("objName") else ""
            mobs = f" |mobs {';'.join(q['mobs'])}" if q.get("mobs") else ""
            use = f" |item {q['useItem']}" if q.get("useItem") else ""
            # the separate camps it can be done at, with their spawn counts: the addon leads to the
            # nearest and offers the others
            areas = (" |areas " + ";".join(f"{x:.1f},{y:.1f}:{n}" for (x, y), n in q["areas"])) if q.get("areas") and q["obj"] else ""
            note = f" |note {clean(q['objNote'])}" if q.get("objNote") else ""
            # what you need in hand first: its own step, done when the item is in your bags
            if q["id"] not in emitted_picks:
                emitted_picks.add(q["id"])
                for item, iname, xy, srcs, from_mobs in q.get("picks") or []:
                    p_at = f" |at {zone.map} {xy[0]:.1f},{xy[1]:.1f}" if xy else ""
                    p_mobs = (" |mobs " + ";".join(f"{clean(n)}@{clean(iname)}" for n in srcs)) if from_mobs and srcs else ""
                    how = ("from " if from_mobs else "at ") + " or ".join(clean(n) for n in srcs) if srcs else ""
                    out.append(f"complete {q['id']}{p_at}{p_mobs} |pick {item} |note First get {clean(iname)} {how}{who}{title}")
            # items to bring: id:count:name:where, ';' between items
            strip = lambda v: clean(v).replace(":", " ").replace(";", ",")
            need = (" |need " + ";".join(f"{i}:{n}:{strip(nm)}:{strip(w)}" for i, n, nm, w in q["needs"])) if q.get("needs") else ""
            out.append(f"complete {q['id']}{obj_tag}{at}{areas}{use}{mobs}{note}{need}{who}{title}")
        else:
            loc = q["finish"]
            npc = f" |npc {clean(loc[2])}" if loc and loc[2] else ""
            out.append(f"turnin {q['id']}{npc}{fmt_at(loc)}{who}{title}")
    out.append("]]}")
    if leftovers:
        out.append("")
        out.append("-- Not routed (far above the zone's level range, or no reachable path):")
        for q in sorted(leftovers, key=lambda q: q["level"]):
            out.append(f"--   {q['id']}  {clean(q['name'])} ({q['level']})")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zone", required=True)
    ap.add_argument("--map", type=int, required=True)
    ap.add_argument("--faction", choices=("Alliance", "Horde"), required=True)
    ap.add_argument("--out")
    a = ap.parse_args()
    db = QuestieDB()
    zone = Zone(db, a.map, a.faction)
    steps, left, levels = route(zone)
    text = render(zone, steps, left, levels, a.zone, a.faction)
    out = pathlib.Path(a.out or (pathlib.Path(__file__).parent.parent / "Onward" / "Guides" / f"{a.zone.replace(' ', '')}_{a.faction}.lua"))
    out.write_text(text, encoding="utf-8")
    nocoord = sum(1 for v, q in steps if (v == "complete" and not q["obj"]) or (v != "complete" and not (q["start"] if v == "accept" else q["finish"])))
    print(f"{a.zone} {a.faction}: {len(zone.quests)} quests, {len(steps)} steps, {len(left)} not routed, {nocoord} steps without coordinates -> {out}")


if __name__ == "__main__":
    main()
