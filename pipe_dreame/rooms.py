"""Per-room cleaning settings, cleaning order and floor material (PHASE2 §A5, §E F6). Class R: "ha" routes only,
no send_command; plus the room action buttons (HA `button` entities per room: Vacuum, Mop, Vacuum and mop) that
start a room clean in that action.

Room action buttons (provider seam entities, `all` set): for every visible room of the map model (live, else the
saved map) three buttons `room_<id>_vacuum`, `room_<id>_mop`, `room_<id>_both` ("<Room>: Vacuum" ...). A press runs
`clean_room(ctx, room, mode)`: mode 0 vacuum | 1 mop | 2 vacuum and mop. With cleanset rows in the model the room's
mode is stored in customeClean first (6/2, same as the app and POST /api/rooms/settings; customised cleaning 4.26 is
turned on when it is off), then the room clean goes out (4/1 piid 1 = 18, piid 10 = {"selects": [[room, 1, suction,
water, 1]]}, the same command as vacuum.send_command clean_segment). Without cleanset rows (a saved map may have
none) the global cleaning mode (4.23 bits 0-1: 2 vacuum, 1 mop, 0 vacuum and mop) is set and the room clean is sent.
The command topics are dynamic (`commands_for(ctx)`): discovery subscribes the topics of rooms that appear later.
Presses set both the per-room action in customeClean (with customised cleaning 4.26 on) and the global cleaning mode
4.23 to the same action, so a stale 4.26 read cannot leave the global mode different. Without cleanset rows the
fallback turns customised cleaning 4.26 off and sets the global cleaning mode 4.23, because the robot ignores 4.23
while 4.26 is on.

Room names from Home Assistant areas: `GET /api/rooms/areas` lists Home Assistant's areas (`ha_areas()`, read
through the Supervisor or ha_url) and the mapping stored in `/data/room_areas.json`; `POST /api/rooms/areas`
{room: id, area_id: string | null} maps a robot room to a Home Assistant area or clears the mapping. The mapping
only names the room action buttons (and is shown on the setup page): the buttons of a mapped room use the area's
name instead of the robot room name.

Source of truth: the map model in `ctx.map` (mapdata.Model of the live frame, set by slice W; None until then), else
the selected saved map of upload /9 (`saved_model`, for the rooms, the order and whatever `cleanset` its tail carries;
a /9 tail may lack `cleanset`). `GET /api/rooms` answers "source": "live" | "saved" | None; a write with only the
saved map works when it has cleanset rows and is refused 409 otherwise ("a room has no settings in the map yet").
Every write is action 6/2, piid 4 = compact JSON (guard R13 free keys `customeClean`, `cleanareaorder`,
`cleanOrder`, `nsm`), through `ctx.call`.

Routes (peer class "ha"; bodies are JSON objects, unknown keys refused with 400):
    GET  /api/rooms                {"map": bool, "source": "live" | "saved" | None, "pending": [kinds not yet confirmed by the map, see below],
                                    "customized_cleaning": bool | None, "order_form": str | None,
                                    "order": [ids], "rooms": [{"id", "name", "hidden", "order", "suction", "water",
                                    "water_level", "times", "extra", "material", "direction"}], "unpinned": [...]}
                                    `water` is raw (wetness 5/16/27 = level 1/2/3; other raw values: level None).
                                    `extra` = payload values after the first four (mode, mopping...), raw [unpinned].
    POST /api/rooms/settings       {"room": id, at least one of: "suction" 0..3, "water" 1..3 (level) or "wetness"
                                    1..32 (raw, not both), "times" 1..3, "mode" 0 vacuum | 1 mop | 2 both,
                                    "route" 0..15, "mop_water" 0..15, "mop_effect" 0..3, "mop_temp" 0..1}.
                                    Sends {"customeClean": [[id, suction, water, times, mode, packed, mop_temp], ...]}
                                    with EVERY room that has settings, as the app (map.md CustomCleanPage); the other
                                    rooms keep their values. packed = route | mop_water << 4 | mop_effect << 8; a part
                                    not given keeps its bits [field names inferred from map.md]. A row the robot
                                    keeps shorter than the field asked for: 409 (no value is invented).
                                    409 when 4.26 customised cleaning is not on, or a visible room has no settings.
    POST /api/rooms/order          {"order": [ids]}: distinct visible rooms, first in that order, then every other
                                    visible room in its current order [inferred: the app sends a full list]. Hidden
                                    rooms: 400 in the request, left out of the payload. Form by the model:
                                    cleanareaorder [{"<id>": n}, ...] (n from 1), else {"cleanOrder": [ids]}
                                    [T dreame/device.py:7194-7198]. No order data in the model: 409.
    POST /api/rooms/order/clear    {}: cleanOrder form -> {"cleanOrder": []}; cleanareaorder form -> every visible
                                    room in id order [unpinned: Tasshack never clears a v2 order, device.py:7174]
    POST /api/rooms/floor          {"room": id, "material": 0 none | 1 wood | 2 tile, "direction"?: 0 | 90 (wood
                                    only; default the room's own, else 0)}, or {"rooms": [such objects]} for several
                                    rooms in one call (the app, map.md EditMapView) -> {"nsm": {"<id>": {...}, ...},
                                    "mapid": selected map id}. Without a known selected map, no "mapid" (Tasshack's
                                    form without a selected map, device.py:7881-7883). Carpet materials 5-7 (whole-room
                                    carpet) belong to the carpet edits: not here.
    Answers: 200 {"ok": true, "sent": payload}; 400/404/409 {"ok": false, "error"}; robot code != 0: 502, nothing
    recorded. Robot-call exceptions are mapped by the seam (403, 429, 503, 504, 502).

Undo journal: every write with code 0 appends one line to /data/room_edits.jsonl (store root; F5 keeps its own
map_edits.jsonl, whose undo reads every "kind" line as one of its own edits):
    {"time": unix seconds int, "kind": "customeClean" | "order" | "nsm", "payload": object sent,
     "inverse": object that puts the previous value back}
    kinds are mapdata.TAIL_KINDS names; payload and inverse are piid-4 objects, ready to send as they are.
    Not F5's journal: F5's lines carry an "id" and its undo takes the newest "kind" line as its own (slice W).

Stale model: after an edit the robot uploads the map again, seconds later. Until the model shows the change, a
second edit would be built from the old values (and undo the first). So per kind (per room for nsm) the model's
value at the last send and the payload sent are kept: while the model still shows that value, the payload is the
current value, for OVERLAY_TTL at most. GET lists in "pending" the kinds served that way ("customeClean",
"order", "nsm:<id>"): a change is confirmed by the robot only once it shows with "pending" empty.

Visibility (`delsr`) is read only here (`hidden`); no write route [left out: no A5 row was assigned to F6].
Not checked [inferred]: running task and temporary map (Tasshack refuses both).

Wiring (slice W): `rooms.Rooms(store, functools.partial(rooms.selected_map_id, forward.saved_map_file))` in the
providers list (store = the add-on's store.Store). The second argument returns the selected map id or None.
"""
import asyncio
import json
import logging
import time

from . import entities as ent
from . import mapdata, replies
from .commands import FAN, ROOM_CLEAN, WATER_LEVEL, RateLimited
from .store import _append_line

log = logging.getLogger(__name__)

JOURNAL = "room_edits.jsonl"
ROOM_AREAS = "room_areas.json"  # {"<room id>": {"area_id": str, "name": str}}; names the room action buttons
_now = time.monotonic
CUSTOMISED_CLEANING = (4, 26)
CLEANING_MODE = (4, 23)
MAP_EDIT = (6, 2)
WATER = {1: 5, 2: 16, 3: 27}  # level -> raw wetness [T dreame/device.py:7756-7767, low/mid/high 5/16/27]
LEVEL = {v: k for k, v in WATER.items()}
# room action buttons: suffix tail -> customeClean mode (0 vacuum, 1 mop, 2 vacuum and mop)
ACTIONS = {"vacuum": 0, "mop": 1, "both": 2}
ACTION_LABELS = {0: "Vacuum", 1: "Mop", 2: "Vacuum and mop"}
ACTION_ICONS = {0: "mdi:robot-vacuum", 1: "mdi:water", 2: "mdi:robot-vacuum-variant"}
# customeClean mode -> 4.23 bits 0-1 when the model has no cleanset rows: 2 sweeping, 1 mopping, 0 sweeping and mopping
GLOBAL_MODE = {0: 2, 1: 1, 2: 0}  # [T dreame/types.py MODE_BITS, as entities.MODE_BITS]
# body key -> (allowed, row index, bit shift, bit width or None for the whole value). [T dreame/device.py:7238-7251]
# for the first three; mode, packed value 5 and mop temperature from map.md CustomCleanPage (the app's own form)
SETTINGS = {"suction": (range(0, 4), 1, 0, None), "water": (WATER, 2, 0, None), "wetness": (range(1, 33), 2, 0, None),
            "times": (range(1, 4), 3, 0, None), "mode": (range(0, 3), 4, 0, None),
            "route": (range(0, 16), 5, 0, 4), "mop_water": (range(0, 16), 5, 4, 4),
            "mop_effect": (range(0, 4), 5, 8, 2), "mop_temp": (range(0, 2), 6, 0, None)}
MATERIALS = (0, 1, 2)  # none, wood, tile [T dreame/types.py:824-833]
DIRECTIONS = (0, 90)  # horizontal, vertical [T dreame/types.py:836-841]
OVERLAY_TTL = 60.0  # s; the robot re-uploads the map seconds after an edit [inferred]
UNPINNED = ("names of the customeClean packed value parts", "order clear in cleanareaorder form")


def selected_map_id(saved_file):
    """The selected map's id from upload /9 (saved_file() -> its path or None), or None. Never raises."""
    try:
        data = saved_file().read_bytes()
    except (AttributeError, OSError):
        return None
    return next((m["map_id"] for m in mapdata.saved_maps(data)["maps"] if m["selected"]), None)


def selected_model(saved_file):
    """mapdata model of the selected map in upload /9, or None. Never raises."""
    try:
        data = saved_file().read_bytes()
    except (AttributeError, OSError):
        return None
    entry = next((m for m in mapdata.saved_maps(data)["maps"] if m["selected"] and m["frame"] is not None), None)
    return mapdata.from_frame(entry["frame"]) if entry else None


class Refused(Exception):
    def __init__(self, status, error):
        super().__init__(error)
        self.status, self.error = status, error


def _int(v, allowed):
    return type(v) is int and v in allowed


def _keys(body, required, optional=()):
    if not set(required) <= set(body) or not set(body) <= set(required) | set(optional):
        raise Refused(400, f"body keys: {sorted(required)} required, {sorted(optional)} optional")


def _room(m, body):
    room = body["room"]
    if type(room) is not int:
        raise Refused(400, "room must be an int")
    if str(room) not in m["rooms"]:
        raise Refused(404, "unknown room")
    return m["rooms"][str(room)]


def _one(key, kind, payload, before):
    """A builder's answer for one overlay key covering the whole kind: (overlays, kind, payload, inverse)."""
    return [(key, None, payload)], kind, payload, before


def _areas_list(areas):
    """Validated [{"area_id", "name"}] of the areas answer: only non-empty strings, names at most 128 chars."""
    out = []
    for a in areas if isinstance(areas, list) else ():
        if not isinstance(a, dict):
            continue
        aid, name = a.get("area_id"), a.get("name")
        if isinstance(aid, str) and 0 < len(aid) <= 128 and isinstance(name, str) and name.strip():
            out.append({"area_id": aid, "name": name[:128]})
    out.sort(key=lambda a: (a["name"].lower(), a["area_id"]))
    return out


class Rooms:
    name = "rooms"
    poll = (CUSTOMISED_CLEANING,)
    commands = {}
    send_commands = {}

    def __init__(self, store, map_id=lambda: None, saved_model=lambda: None, ha_areas=None):
        self.store, self.map_id, self.saved_model, self.ha_areas = store, map_id, saved_model, ha_areas
        self._last = {}  # kind key -> (model value when sent, payload sent, _now() when sent), code-0 writes only
        self._room_areas = self._load_room_areas()
        self._lock = asyncio.Lock()
        self.routes = {
            ("GET", "/api/rooms"): (self.on_get, "ha"),
            ("GET", "/api/rooms/areas"): (self._areas_get, "ha"),
            ("POST", "/api/rooms/areas"): (self._areas_post, "ha"),
            ("POST", "/api/rooms/settings"): (self._route(self._settings), "ha"),
            ("POST", "/api/rooms/order"): (self._route(self._order), "ha"),
            ("POST", "/api/rooms/order/clear"): (self._route(self._clear), "ha"),
            ("POST", "/api/rooms/floor"): (self._route(self._floor), "ha"),
        }

    def _load_room_areas(self):
        data = self.store.read_json(ROOM_AREAS)
        out = {}
        if isinstance(data, dict):
            for k, v in data.items():
                if isinstance(k, str) and k.isdigit() and isinstance(v, dict):
                    aid, name = v.get("area_id"), v.get("name")
                    if isinstance(aid, str) and 0 < len(aid) <= 128 and isinstance(name, str) and name.strip():
                        out[k] = {"area_id": aid, "name": name[:128]}
        return out

    def _save_room_areas(self):
        self.store.write_atomic(ROOM_AREAS, json.dumps(self._room_areas, separators=(",", ":"),
                                                       sort_keys=True).encode())

    def _room_name(self, r):
        """The display name of a room's action buttons: its mapped Home Assistant area name, else the robot name."""
        mapped = self._room_areas.get(str(r["id"]))
        return mapped["name"] if mapped else r["name"]


    # ---- room action buttons (provider seam: one per visible room and action) ----

    def _room_buttons(self, m):
        """[(suffix, room, mode)] for the buttons of every visible room of the model (none without a model)."""
        if not isinstance(m, dict):
            return []
        return [(f"room_{r['id']}_{key}", r, mode) for r in m["rooms"].values() if not r["hidden"]
                for key, mode in ACTIONS.items()]

    def configs(self, ctx):
        m, _ = self._models(ctx) if ctx is not None else (None, None)
        return [("button", suffix, {"name": f"{self._room_name(r)}: {ACTION_LABELS[mode]}", "icon": ACTION_ICONS[mode]})
                for suffix, r, mode in self._room_buttons(m)]

    def states(self, ctx):
        m, _ = self._models(ctx) if ctx is not None else (None, None)
        return {suffix: (None, None, True) for suffix, _, _ in self._room_buttons(m)}

    def commands_for(self, ctx):
        """Button handlers of the current rooms (`button/<suffix>` -> press handler). Dynamic: discovery subscribes
        the topics of rooms that appear after it connected (provider.py: commands_for(ctx))."""
        m, _ = self._models(ctx) if ctx is not None else (None, None)
        return {f"button/{suffix}": self._button(r["id"], mode) for suffix, r, mode in self._room_buttons(m)}

    def _button(self, room, mode):
        async def press(ctx, payload):
            if payload == b"press":
                try:
                    await self.clean_room(ctx, room, mode)
                except RateLimited:
                    log.info("room action %s/%s not sent: rate limited", room, mode)
        return press

    async def clean_room(self, ctx, room, mode):
        """Start a room clean with one action: mode 0 vacuum, 1 mop, 2 vacuum and mop. With cleanset rows in the map
        model the room's mode is stored in customeClean first (6/2, as the app; customised cleaning 4.26 is turned
        on when it is off), the global mode 4.23 is set too (so a stale 4.26 reading cannot leave the robot on
        another global mode), then the room clean goes out (4/1 mode 18). Without cleanset rows the robot's global
        mode is used: customised cleaning 4.26 is turned off (the robot ignores 4.23 while it is on) and the global
        cleaning mode 4.23 bits 0-1 is set. Returns True once the clean command was sent."""
        m, _ = self._models(ctx)
        r = m["rooms"].get(str(room)) if isinstance(m, dict) else None
        if r is None or r["hidden"] or mode not in GLOBAL_MODE:
            log.info("room action %s/%s refused: no map or unknown or hidden room", room, mode)
            return False
        async with self._lock:
            try:
                edit = self._settings_edit(m, {"room": room, "mode": mode})
                why = None
            except Refused as e:
                edit, why = None, e.error
            group = ctx.value(*CLEANING_MODE)
            global_value = ((group & ~3) | GLOBAL_MODE[mode]) \
                if type(group) is int and 0 <= group <= 0xFFFFFFFF else None
            if edit is not None:  # per-room settings: set the action, make sure 4.26 is on, then clean
                if ctx.value(*CUSTOMISED_CLEANING) not in (1, True):
                    await ctx.call("set_properties", [{"siid": CUSTOMISED_CLEANING[0], "piid": CUSTOMISED_CLEANING[1],
                                                       "value": 1}], key=("room_action", "custom"))
                    log.info("room action: customised cleaning (4.26) turned on")
                if global_value is not None:
                    await ctx.call("set_properties", [{"siid": CLEANING_MODE[0], "piid": CLEANING_MODE[1],
                                                       "value": global_value}], key=("room_action", "mode"))
                overlays, kind, payload, before = edit
                status, body = await self._send(ctx, m, overlays, kind, payload, before)
                if status != 200:
                    log.info("room action %s/%s: the settings edit was refused (%s)", room, mode, body.get("error"))
                    return False
            else:  # no per-room settings: the global cleaning mode decides vacuum, mop or both
                if global_value is None:
                    log.info("room action %s/%s refused: %s, and cleaning mode 4.23 unknown", room, mode, why)
                    return False
                # The robot ignores 4.23 while customised cleaning (4.26) is on, so turn it off before using the
                # global mode (a no-op when it is already off).
                was_on = ctx.value(*CUSTOMISED_CLEANING) in (1, True)
                await ctx.call("set_properties", [{"siid": CUSTOMISED_CLEANING[0], "piid": CUSTOMISED_CLEANING[1],
                                                   "value": 0}], key=("room_action", "custom_off"))
                if was_on:
                    log.info("room action %s/%s: customised cleaning (4.26) turned off: the room has no settings",
                             room, mode)
                await ctx.call("set_properties", [{"siid": CLEANING_MODE[0], "piid": CLEANING_MODE[1],
                                                   "value": global_value}], key=("room_action", "mode"))
            c = ctx.cache
            suction = ent.num(c, FAN)
            suction = suction if suction in range(4) else 1
            water = WATER_LEVEL.get(ent.select(c, "mop_pad_humidity")[0], 2)
            selects = json.dumps({"selects": [[room, 1, suction, water, 1]]}, separators=(",", ":"))
            result = await ctx.call("action", {"siid": 4, "aiid": 1, "in": [
                {"piid": 1, "value": ROOM_CLEAN}, {"piid": 10, "value": selects}]}, key=("room_action", "clean"))
        code = result.get("code") if isinstance(result, dict) else None
        if code != 0:
            log.info("room action %s/%s: the robot refused the clean (code %s)", room, mode, code)
            return False
        log.info("room action sent: room %s, mode %s", room, mode)
        return True

    def _models(self, ctx):
        """(model, source): the live map model when there is one, else the selected saved map of upload /9, else
        (None, None). The saved map may lack `cleanset`; rooms, order, floor material and hidden flags are in it."""
        m = ctx.map
        if isinstance(m, dict) and m.get("raw") is not None:
            return m, "live"
        s = self.saved_model()
        if isinstance(s, dict) and s.get("raw") is not None:
            return s, "saved"
        return None, None

    # ---- current values (model, or the last write while the model has not caught up) ----

    def _floor_model(self, m):
        """Floor material lives in the saved map's seg_inf; live frames carry none (observed 06/12 on 4.3.9).
        The selected saved map when it has a material for any room, else m."""
        s = self.saved_model()
        ok = isinstance(s, dict) and s.get("raw") is not None and any(
            r.get("material") is not None for r in (s.get("rooms") or {}).values())
        return s if ok else m

    def _current(self, m, key, kind, ids=None):
        cur = mapdata.inverse(m, kind, ids)
        last = self._last.get(key)
        if last and cur == last[0] and _now() - last[2] < OVERLAY_TTL:
            return last[1]
        self._last.pop(key, None)  # the model moved on (or the window passed): the model wins from now on
        return cur

    def _rows(self, m):
        cur = self._current(m, "customeClean", "customeClean")
        return {row[0]: row for row in (cur or {}).get("customeClean", [])}

    def _order_ids(self, m):
        cur = self._current(m, "order", "order")
        if cur is None:
            return []
        hidden = set(m["hidden"] or [])
        if "cleanOrder" in cur:
            ids = cur["cleanOrder"]
        else:  # [{"<id>": n}, ...]
            pairs = [(n, int(k)) for item in cur["cleanareaorder"] if isinstance(item, dict)
                     for k, n in item.items() if type(n) is int and k.isdigit()]
            ids = [i for _, i in sorted(pairs)]
        return [i for i in ids if type(i) is int and i not in hidden and str(i) in m["rooms"]]

    # ---- builders: (key, kind, payload, inverse) or Refused ----

    def _settings(self, ctx, m, body):
        _keys(body, {"room"}, SETTINGS)
        if len(body) < 2 or not all(_int(body[k], SETTINGS[k][0]) for k in SETTINGS if k in body) or \
                {"water", "wetness"} <= set(body):
            raise Refused(400, "at least one of suction 0..3, water 1..3 or wetness 1..32, times 1..3, mode 0..2, "
                               "route 0..15, mop_water 0..15, mop_effect 0..3, mop_temp 0..1")
        room = _room(m, body)
        if ctx.value(*CUSTOMISED_CLEANING) not in (1, True):
            raise Refused(409, "customised cleaning (4.26) is off")
        return self._settings_edit(m, body)

    def _settings_edit(self, m, body):
        """The customeClean edit of one room (body keys and values already checked; 4.26 not checked here: the room
        buttons turn it on first). Raises Refused when the map model lacks the room settings."""
        room = _room(m, body)
        before = self._current(m, "customeClean", "customeClean")
        rows = {row[0]: row for row in (before or {}).get("customeClean", [])}
        if any(not r["hidden"] and r["id"] not in rows for r in m["rooms"].values()) or room["id"] not in rows:
            raise Refused(409, "a room has no settings in the map yet")
        if any(len(row) < 4 or not all(type(v) is int for v in row[:4]) for row in rows.values()):
            raise Refused(409, "room settings not readable")
        new = list(rows[room["id"]])
        for k in SETTINGS.keys() & body.keys():
            _, i, shift, width = SETTINGS[k]
            if len(new) <= i or type(new[i]) is not int:
                raise Refused(409, f"the robot keeps no settings value {i} for this room")
            v = WATER[body[k]] if k == "water" else body[k]
            new[i] = v if width is None else new[i] & ~(((1 << width) - 1) << shift) | v << shift
        payload = {"customeClean": [new if row[0] == room["id"] else row for row in before["customeClean"]]}
        return _one("customeClean", "customeClean", payload, before)

    def _send_order(self, m, ids):
        before = self._current(m, "order", "order")
        if before is None:
            raise Refused(409, "the map has no cleaning order data")
        if "cleanareaorder" in before:
            return _one("order", "order", {"cleanareaorder": [{str(i): n} for n, i in enumerate(ids, 1)]}, before)
        return _one("order", "order", {"cleanOrder": ids}, before)

    def _order(self, ctx, m, body):
        _keys(body, {"order"})
        ids = body["order"]
        if not isinstance(ids, list) or not ids or any(type(i) is not int for i in ids) or len(set(ids)) != len(ids):
            raise Refused(400, "order must be a non-empty list of distinct room ids")
        if any(str(i) not in m["rooms"] for i in ids):
            raise Refused(404, "unknown room")
        if any(m["rooms"][str(i)]["hidden"] for i in ids):
            raise Refused(400, "a hidden room cannot be ordered")
        visible = [r["id"] for r in m["rooms"].values() if not r["hidden"]]
        current = self._order_ids(m)
        rest = [i for i in current if i not in ids] + [i for i in visible if i not in ids and i not in current]
        return self._send_order(m, ids + rest)

    def _clear(self, ctx, m, body):
        _keys(body, set())
        visible = sorted(r["id"] for r in m["rooms"].values() if not r["hidden"])
        _, kind, payload, before = self._send_order(m, visible)
        return _one("order", kind, {"cleanOrder": []} if "cleanOrder" in payload else payload, before)

    def _floor(self, ctx, m, body):
        many = body.get("rooms")
        if "rooms" in body:
            _keys(body, {"rooms"})
            if not isinstance(many, list) or not many or not all(
                    isinstance(r, dict) and type(r.get("room")) is int for r in many) or \
                    len({r["room"] for r in many}) != len(many):
                raise Refused(400, "rooms must be a non-empty list of objects with distinct rooms")
        overlays, payload, before = [], {}, {}
        m = self._floor_model(m)
        for item in many or [body]:
            _keys(item, {"room", "material"}, {"direction"})
            material, direction = item["material"], item.get("direction")
            bad_direction = direction is not None and (material != 1 or not _int(direction, DIRECTIONS))
            if not _int(material, MATERIALS) or bad_direction:
                raise Refused(400, "material 0 none, 1 wood, 2 tile; direction 0 or 90, wood only")
            room = _room(m, item)
            old = self._current(m, ("nsm", room["id"]), "nsm", [room["id"]])
            if old is None:
                if not any(r.get("material") is not None for r in m["rooms"].values()):
                    raise Refused(409, "floor material unknown: no saved map with materials yet")
                # the robot drops a room's material when its type changes (observed 06/12): undo to none
                old = {"nsm": {str(room["id"]): {"material": 0}}}
            value = {"material": material}
            if material == 1:
                value["direction"] = direction if direction is not None else (
                    room["direction"] if room["direction"] in DIRECTIONS else 0)
            key = str(room["id"])
            payload[key], before[key] = value, old["nsm"][key]
            overlays.append((("nsm", room["id"]), [room["id"]], {"nsm": {key: value}}))
        map_id = self.map_id()
        tail = {"mapid": map_id} if type(map_id) is int else {}
        return overlays, "nsm", {"nsm": payload, **tail}, {"nsm": before, **tail}

    # ---- routes ----

    async def _send(self, ctx, m, overlays, kind, payload, before):
        """Send one built edit (6/2), keep the overlay and append the undo line. Returns (status, body)."""
        seen_in = self._floor_model(m) if kind == "nsm" else m
        seen = [(key, mapdata.inverse(seen_in, kind, ids), shown) for key, ids, shown in overlays]
        value = json.dumps(payload, separators=(",", ":"))
        result = await ctx.call("action", {"siid": MAP_EDIT[0], "aiid": MAP_EDIT[1],
                                           "in": [{"piid": 4, "value": value}]})
        code = result.get("code") if isinstance(result, dict) else None
        if code != 0:
            return 502, {"ok": False, "error": "robot refused the edit", "code": code}
        status, refused = replies.map_edit_reply(result)  # PLAN3 B2: out piid 6 > 0 with code 0
        if status == replies.REFUSED:
            return 502, {"ok": False, "error": "robot refused the edit", "code": code, "value": refused}
        for key, value_seen, shown in seen:
            self._last[key] = (value_seen, shown, _now())
        line = {"time": int(time.time()), "kind": kind, "payload": payload, "inverse": before}
        _append_line(self.store.root / JOURNAL, json.dumps(line, separators=(",", ":")).encode())
        return 200, {"ok": True, "sent": payload}

    def _route(self, build):
        async def handler(ctx, req, body):
            async with self._lock:
                try:
                    m, _ = self._models(ctx)
                    if m is None:
                        raise Refused(409, "no map yet")
                    overlays, kind, payload, before = build(ctx, m, body)
                except Refused as e:
                    return e.status, {"ok": False, "error": e.error}, {}
                status, answer = await self._send(ctx, m, overlays, kind, payload, before)
                return status, answer, {}
        return handler

    async def _areas_get(self, ctx, req, body):
        """Home Assistant's areas and the room mapping. 200 with "error" when the HA API cannot be read, so the page
        still shows the stored mapping and the robot room actions keep working."""
        out = {"ok": True, "areas": [], "mapping": self._room_areas}
        if self.ha_areas is None:
            out["error"] = "Home Assistant areas are not available (no Home Assistant API token)"
            return 200, out, {}
        try:
            out["areas"] = _areas_list(await self.ha_areas())
        except Exception as e:  # the HA API is optional: a failure never breaks the page
            out["error"] = f"Home Assistant areas could not be read ({type(e).__name__})"
        return 200, out, {}

    async def _areas_post(self, ctx, req, body):
        """Map one robot room to a Home Assistant area (or clear it with area_id: null) in /data/room_areas.json."""
        try:
            _keys(body, {"room", "area_id"})
            room, area_id = body["room"], body["area_id"]
            if type(room) is not int:
                raise Refused(400, "room must be an int")
            if area_id is not None and not (isinstance(area_id, str) and 0 < len(area_id) <= 128):
                raise Refused(400, "area_id must be a string or null")
            m, _ = self._models(ctx)
            if m is None:
                raise Refused(409, "no map yet")
            if str(room) not in m["rooms"]:
                raise Refused(404, "unknown room")
            if area_id is None:
                value = None
            elif self.ha_areas is None:
                raise Refused(503, "Home Assistant areas are not available (no Home Assistant API token)")
            else:
                try:
                    areas = _areas_list(await self.ha_areas())
                except Exception as e:
                    raise Refused(502, f"Home Assistant areas could not be read ({type(e).__name__})") from None
                value = next((a for a in areas if a["area_id"] == area_id), None)
                if value is None:
                    raise Refused(404, "unknown Home Assistant area")
            if value is None:
                self._room_areas.pop(str(room), None)
            else:
                self._room_areas[str(room)] = value
            self._save_room_areas()
            log.info("room area mapping saved: room %s, %s", room, "assigned" if value else "cleared")
            return 200, {"ok": True, "room": room, "area": value, "mapping": self._room_areas}, {}
        except Refused as e:
            return e.status, {"ok": False, "error": e.error}, {}

    async def on_get(self, ctx, req, body):
        custom = ctx.value(*CUSTOMISED_CLEANING)
        m, source = self._models(ctx)
        out = {"map": m is not None, "source": source, "pending": [],
               "customized_cleaning": None if custom is None else bool(custom),
               "order_form": None,
               "order": [], "rooms": [], "unpinned": list(UNPINNED)}
        if m is None:
            return 200, out, {}
        self._last = {k: v for k, v in self._last.items() if _now() - v[2] < OVERLAY_TTL}
        rows, order = self._rows(m), self._order_ids(m)
        fm = self._floor_model(m)
        nsm = {r["id"]: self._current(fm, ("nsm", r["id"]), "nsm", [r["id"]]) if str(r["id"]) in fm["rooms"] else None
               for r in m["rooms"].values()}
        pending = sorted(f"nsm:{k[1]}" if isinstance(k, tuple) else k for k in self._last)
        out.update(map=True, order_form=m["sequence"]["form"], order=order, pending=pending)
        for r in m["rooms"].values():
            row = rows.get(r["id"]) or [None] * 4
            row = row + [None] * (7 - len(row))
            packed = row[5] if type(row[5]) is int else None
            floor = ((nsm[r["id"]] or {}).get("nsm") or {}).get(str(r["id"])) or {}
            out["rooms"].append({
                "id": r["id"], "name": r["name"], "hidden": r["hidden"],
                "order": order.index(r["id"]) + 1 if r["id"] in order else None,
                "suction": row[1], "water": row[2], "water_level": LEVEL.get(row[2]), "times": row[3],
                "extra": rows[r["id"]][4:] if rows.get(r["id"]) else None, "mode": row[4],
                "route": None if packed is None else packed & 15,
                "mop_water": None if packed is None else packed >> 4 & 15,
                "mop_effect": None if packed is None else packed >> 8 & 3, "mop_temp": row[6],
                "material": floor.get("material"), "direction": floor.get("direction"),
                "area": self._room_areas.get(str(r["id"]))})
        return 200, out, {}
