"""PHASE2 §E F6: per-room settings, cleaning order, floor material (pipe_dreame/rooms.py). Code-built tails only."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from conftest import DID
from test_cloud_api import ctrl, reply, run
from test_seams import post, seam_ctx

from pipe_dreame import mapdata, rooms
from pipe_dreame.store import Store

TAIL = {
    "seg_inf": {
        "1": {"type": 1, "index": 0, "material": 1, "direction": 90},
        "2": {"type": 2, "index": 0, "material": 2, "direction": 0},
        "3": {"type": 3, "index": 0, "material": 0, "direction": 0},
    },
    "cleanset": {"1": [1, 16, 1, 1, 2, 33], "2": [2, 5, 2, 2, 0, 7], "3": [0, 27, 1, 3, 1, 0]},
    "cleanareaorder": [{"1": 1}, {"2": 2}, {"3": 3}],
}
ROWS = [[1, 1, 16, 1, 2, 33], [2, 2, 5, 2, 0, 7], [3, 0, 27, 1, 1, 0]]  # payload rows: order (value 3) dropped


def model(tail=None, **extra):
    return mapdata.decode({**(TAIL if tail is None else tail), **extra})


class FakeCtx:
    def __init__(self, m=None, custom=1, code=0):
        self.map = model() if m is None else m
        self.values = {(4, 26): custom}
        self.cache = {}
        self.calls = []
        self.code = code

    def value(self, s, p):
        return self.values.get((s, p))

    async def call(self, method, params, key=None, period=1.0):
        self.calls.append((method, params))
        return {"code": self.code}

    def sent(self, n=-1):
        method, params = self.calls[n]
        assert method == "action" and (params["siid"], params["aiid"]) == (6, 2)
        (item,) = params["in"]
        assert item["piid"] == 4 and item["value"] == json.dumps(json.loads(item["value"]), separators=(",", ":"))
        return json.loads(item["value"])


@pytest.fixture
def prov(tmp_path):
    return rooms.Rooms(Store(tmp_path))


def handler(p, method, path):
    h, peer = p.routes[(method, path)]
    assert peer == "ha"
    return h


def do(p, ctx, path, body):
    return run(handler(p, "POST", path)(ctx, SimpleNamespace(query={}), body))


def journal(tmp_path):
    f = tmp_path / rooms.JOURNAL
    return [json.loads(line) for line in f.read_text().splitlines()] if f.exists() else []


# ---------- per-room settings ----------

def test_one_room_change_keeps_every_other_room(prov, tmp_path):
    ctx = FakeCtx()
    status, body, _ = do(prov, ctx, "/api/rooms/settings", {"room": 2, "suction": 3})
    assert status == 200 and body["ok"]
    sent = ctx.sent()
    assert sent == {"customeClean": [ROWS[0], [2, 3, 5, 2, 0, 7], ROWS[2]]}
    (line,) = journal(tmp_path)
    assert set(line) == {"time", "kind", "payload", "inverse"} and type(line["time"]) is int
    assert (line["kind"], line["payload"], line["inverse"]) == ("customeClean", sent, {"customeClean": ROWS})


def test_water_levels_and_times(prov):
    ctx = FakeCtx()
    for level, raw in ((1, 5), (2, 16), (3, 27)):
        do(prov, ctx, "/api/rooms/settings", {"room": 3, "water": level, "times": 2})
        assert ctx.sent()["customeClean"][2][:4] == [3, 0, raw, 2]
        assert ctx.sent()["customeClean"][2][4:] == [1, 0]  # values after the first four as read


def test_second_edit_on_a_stale_model_keeps_the_first(prov, tmp_path):
    ctx = FakeCtx()  # ctx.map is not refreshed between the two edits
    do(prov, ctx, "/api/rooms/settings", {"room": 1, "suction": 0})
    do(prov, ctx, "/api/rooms/settings", {"room": 2, "times": 3})
    assert ctx.sent() == {"customeClean": [[1, 0, 16, 1, 2, 33], [2, 2, 5, 3, 0, 7], ROWS[2]]}
    assert journal(tmp_path)[1]["inverse"] == {"customeClean": [[1, 0, 16, 1, 2, 33], ROWS[1], ROWS[2]]}
    status, body, _ = run(handler(prov, "GET", "/api/rooms")(ctx, SimpleNamespace(query={}), None))
    assert [r["suction"] for r in body["rooms"]] == [0, 2, 0] and body["rooms"][1]["times"] == 3
    # once the model shows the change, the model is used again
    ctx.map = model(cleanset={"1": [0, 16, 1, 1, 2, 33], "2": [2, 5, 3, 2, 0, 7], "3": [1, 27, 1, 3, 1, 0]})
    do(prov, ctx, "/api/rooms/settings", {"room": 1, "suction": 2})
    assert ctx.sent()["customeClean"][2] == [3, 1, 27, 1, 1, 0]


@pytest.mark.parametrize("custom", [0, None, False])
def test_refused_when_customised_cleaning_is_off(prov, tmp_path, custom):
    ctx = FakeCtx(custom=custom)
    status, body, _ = do(prov, ctx, "/api/rooms/settings", {"room": 1, "suction": 2})
    assert status == 409 and not body["ok"] and not ctx.calls and journal(tmp_path) == []


@pytest.mark.parametrize("body", [
    {"room": 1}, {"room": 1, "suction": 4}, {"room": 1, "suction": True}, {"room": 1, "water": 0},
    {"room": 1, "water": 16}, {"room": 1, "times": 0}, {"room": 1, "times": 4}, {"room": "1", "suction": 1},
    {"room": 1, "mode": 3}, {"suction": 1}, {"room": 1, "wetness": 0}, {"room": 1, "wetness": 33},
    {"room": 1, "water": 1, "wetness": 5}, {"room": 1, "mode": True}, {"room": 1, "route": 16},
    {"room": 1, "mop_water": -1}, {"room": 1, "mop_effect": 4}, {"room": 1, "mop_temp": 2}, {"room": 1, "x": 1},
])
def test_settings_bad_bodies(prov, body):
    ctx = FakeCtx()
    status, _, _ = do(prov, ctx, "/api/rooms/settings", body)
    assert status == 400 and not ctx.calls


def test_settings_unknown_room_and_missing_data(prov):
    ctx = FakeCtx()
    assert do(prov, ctx, "/api/rooms/settings", {"room": 9, "suction": 1})[0] == 404
    ctx.map = None
    assert do(prov, ctx, "/api/rooms/settings", {"room": 1, "suction": 1})[0] == 409
    no_set = {**TAIL, "cleanset": {"1": TAIL["cleanset"]["1"], "2": TAIL["cleanset"]["2"]}}
    ctx.map = model(no_set)  # room 3 has no settings: the full list cannot be built
    assert do(prov, ctx, "/api/rooms/settings", {"room": 1, "suction": 1})[0] == 409
    assert not ctx.calls


def test_hidden_room_without_settings_is_not_required(prov):
    tail = {**TAIL, "cleanset": {"1": TAIL["cleanset"]["1"], "2": TAIL["cleanset"]["2"]}, "delsr": [3]}
    ctx = FakeCtx(model(tail))
    assert do(prov, ctx, "/api/rooms/settings", {"room": 1, "suction": 0})[0] == 200
    assert ctx.sent() == {"customeClean": [[1, 0, 16, 1, 2, 33], ROWS[1]]}


def test_robot_error_code_is_not_recorded(prov, tmp_path):
    ctx = FakeCtx(code=-1)
    status, body, _ = do(prov, ctx, "/api/rooms/settings", {"room": 1, "suction": 0})
    assert status == 502 and journal(tmp_path) == []
    ctx.code = 0
    do(prov, ctx, "/api/rooms/settings", {"room": 2, "suction": 0})
    assert ctx.sent()["customeClean"][0] == ROWS[0]  # the failed edit is not carried over


CLEANSET7 = {"1": [1, 16, 1, 1, 2, 546, 1], "2": [2, 5, 2, 2, 0, 33, 0], "3": [0, 27, 1, 3, 1, 0, 0]}


def test_full_fields_pack_into_values_four_to_six(prov, tmp_path):
    ctx = FakeCtx(model(cleanset=CLEANSET7))
    body = {"room": 2, "wetness": 20, "mode": 1, "route": 3, "mop_water": 1, "mop_effect": 2, "mop_temp": 1}
    status, _, _ = do(prov, ctx, "/api/rooms/settings", body)
    assert status == 200
    rows = ctx.sent()["customeClean"]
    assert rows[1] == [2, 2, 20, 2, 1, 3 | 1 << 4 | 2 << 8, 1]
    assert rows[0] == [1, 1, 16, 1, 2, 546, 1] and rows[2] == [3, 0, 27, 1, 1, 0, 0]  # every room, as the app
    assert journal(tmp_path)[0]["inverse"]["customeClean"][1] == [2, 2, 5, 2, 0, 33, 0]


def test_one_packed_part_keeps_the_other_bits(prov):
    ctx = FakeCtx(model(cleanset=CLEANSET7))
    do(prov, ctx, "/api/rooms/settings", {"room": 1, "route": 1})
    assert ctx.sent()["customeClean"][0][5] == (546 & ~15) | 1
    do(prov, ctx, "/api/rooms/settings", {"room": 3, "mop_effect": 1})
    assert ctx.sent()["customeClean"][2][5] == 1 << 8


def test_mop_temperature_needs_a_seventh_value(prov):
    ctx = FakeCtx()  # six-value rows
    status, body, _ = do(prov, ctx, "/api/rooms/settings", {"room": 1, "mop_temp": 1})
    assert status == 409 and not ctx.calls
    assert do(prov, ctx, "/api/rooms/settings", {"room": 1, "mode": 0, "route": 2})[0] == 200
    assert ctx.sent()["customeClean"][0] == [1, 1, 16, 1, 0, (33 & ~15) | 2]


# ---------- order ----------

def test_order_sets_given_rooms_then_the_rest(prov, tmp_path):
    ctx = FakeCtx()
    status, _, _ = do(prov, ctx, "/api/rooms/order", {"order": [3, 1]})
    assert status == 200
    assert ctx.sent() == {"cleanareaorder": [{"3": 1}, {"1": 2}, {"2": 3}]}
    (line,) = journal(tmp_path)
    assert line["kind"] == "order" and line["inverse"] == {"cleanareaorder": TAIL["cleanareaorder"]}


def test_order_with_a_hidden_room(prov):
    ctx = FakeCtx(model(delsr=[2]))
    assert do(prov, ctx, "/api/rooms/order", {"order": [2, 1]})[0] == 400  # a hidden room cannot be ordered
    assert do(prov, ctx, "/api/rooms/order", {"order": [3]})[0] == 200
    assert ctx.sent() == {"cleanareaorder": [{"3": 1}, {"1": 2}]}  # hidden room 2 left out


def test_order_restores_the_previous_order_exactly(prov, tmp_path):
    ctx = FakeCtx()
    do(prov, ctx, "/api/rooms/order", {"order": [2, 3, 1]})
    previous = journal(tmp_path)[0]["inverse"]
    do(prov, ctx, "/api/rooms/order", {"order": [1, 2, 3]})  # stale model: the effective order is the new one
    assert journal(tmp_path)[1]["inverse"] == {"cleanareaorder": [{"2": 1}, {"3": 2}, {"1": 3}]}
    assert ctx.sent() == previous


@pytest.mark.parametrize("body", [{"order": []}, {"order": [1, 1]}, {"order": [1, True]}, {"order": [9]},
                                  {"order": "1,2"}, {"order": [1], "x": 1}])
def test_order_bad_bodies(prov, body):
    ctx = FakeCtx()
    assert do(prov, ctx, "/api/rooms/order", body)[0] in (400, 404) and not ctx.calls


def test_order_clean_order_form_and_clear(prov):
    tail = {k: v for k, v in TAIL.items() if k != "cleanareaorder"}
    ctx = FakeCtx(model(tail, cleanOrder=[2, 1]))
    do(prov, ctx, "/api/rooms/order", {"order": [3]})
    assert ctx.sent() == {"cleanOrder": [3, 2, 1]}
    assert do(prov, ctx, "/api/rooms/order/clear", {})[0] == 200
    assert ctx.sent() == {"cleanOrder": []}


def test_clear_cleanareaorder_is_id_order(prov):
    ctx = FakeCtx(model(cleanareaorder=[{"3": 1}, {"1": 2}, {"2": 3}], delsr=[2]))
    assert do(prov, ctx, "/api/rooms/order/clear", {})[0] == 200
    assert ctx.sent() == {"cleanareaorder": [{"1": 1}, {"3": 2}]}
    assert do(prov, ctx, "/api/rooms/order/clear", {"x": 1})[0] == 400


def test_order_refused_without_a_known_form(prov):
    tail = {k: v for k, v in TAIL.items() if k not in ("cleanareaorder", "cleanset")}
    ctx = FakeCtx(model(tail))
    assert do(prov, ctx, "/api/rooms/order", {"order": [1]})[0] == 409 and not ctx.calls
    ctx = FakeCtx(custom=0)  # Tasshack gates the order on the capability, not on the 4.26 switch (device.py:7151)
    assert do(prov, ctx, "/api/rooms/order", {"order": [1]})[0] == 200


# ---------- floor material ----------

def test_floor_one_room_with_inverse(prov, tmp_path):
    ctx = FakeCtx()
    assert do(prov, ctx, "/api/rooms/floor", {"room": 2, "material": 1, "direction": 90})[0] == 200
    assert ctx.sent() == {"nsm": {"2": {"material": 1, "direction": 90}}}
    (line,) = journal(tmp_path)
    assert (line["kind"], line["inverse"]) == ("nsm", {"nsm": {"2": {"material": 2, "direction": 0}}})
    do(prov, ctx, "/api/rooms/floor", {"room": 1, "material": 2})
    assert ctx.sent() == {"nsm": {"1": {"material": 2}}}
    do(prov, ctx, "/api/rooms/floor", {"room": 3, "material": 1})  # wood without a direction: the room's own, else 0
    assert ctx.sent() == {"nsm": {"3": {"material": 1, "direction": 0}}}


def test_floor_comes_from_the_saved_map_when_live_frames_have_none(tmp_path):
    saved = model()
    live = model(seg_inf={})  # live frames: rooms from cleanset, no seg_inf, so no material
    p = rooms.Rooms(Store(tmp_path), saved_model=lambda: saved)
    ctx = FakeCtx(m=live)
    got = {r["id"]: (r["material"], r["direction"]) for r in run(p.on_get(ctx, None, None))[1]["rooms"]}
    assert got[2] == (2, 0) and got[1] == (1, 90)
    assert do(p, ctx, "/api/rooms/floor", {"room": 2, "material": 1, "direction": 90})[0] == 200
    assert ctx.sent() == {"nsm": {"2": {"material": 1, "direction": 90}}}
    (line,) = journal(tmp_path)
    assert line["inverse"] == {"nsm": {"2": {"material": 2, "direction": 0}}}
    assert run(p.on_get(ctx, None, None))[1]["pending"] == ["nsm:2"]  # the overlay holds until /9 shows it
    assert do(rooms.Rooms(Store(tmp_path / "x")), FakeCtx(m=live), "/api/rooms/floor", {"room": 2, "material": 1})[0] \
        == 409  # no saved map: the live frame has no material


def test_floor_room_without_material_undoes_to_none(tmp_path):
    tail = {**TAIL, "seg_inf": {**TAIL["seg_inf"], "3": {"type": 3, "index": 0}}}
    p = rooms.Rooms(Store(tmp_path))
    ctx = FakeCtx(m=model(tail))
    assert do(p, ctx, "/api/rooms/floor", {"room": 3, "material": 1, "direction": 90})[0] == 200
    assert ctx.sent() == {"nsm": {"3": {"material": 1, "direction": 90}}}
    (line,) = journal(tmp_path)
    assert line["inverse"] == {"nsm": {"3": {"material": 0}}}


def test_floor_several_rooms_with_the_selected_map_id(tmp_path):
    p = rooms.Rooms(Store(tmp_path), map_id=lambda: 7)
    ctx = FakeCtx()
    body = {"rooms": [{"room": 1, "material": 2}, {"room": 2, "material": 1, "direction": 90}]}
    assert do(p, ctx, "/api/rooms/floor", body)[0] == 200
    assert ctx.sent() == {"nsm": {"1": {"material": 2}, "2": {"material": 1, "direction": 90}}, "mapid": 7}
    (line,) = journal(tmp_path)
    assert line["inverse"] == {"nsm": {"1": {"material": 1, "direction": 90}, "2": {"material": 2, "direction": 0}},
                               "mapid": 7}
    get = run(handler(p, "GET", "/api/rooms")(ctx, SimpleNamespace(query={}), None))[1]
    assert get["pending"] == ["nsm:1", "nsm:2"] and get["rooms"][1]["material"] == 1
    do(p, ctx, "/api/rooms/floor", {"room": 3, "material": 2})  # the single-room form takes the map id too
    assert ctx.sent() == {"nsm": {"3": {"material": 2}}, "mapid": 7}


@pytest.mark.parametrize("body", [
    {"rooms": []}, {"rooms": [{"room": 1, "material": 2}] * 2}, {"rooms": {"room": 1, "material": 2}},
    {"rooms": [{"room": 1, "material": 2}], "room": 1, "material": 2}, {"rooms": [{"room": 1, "material": 9}]},
    {"rooms": [{"room": 1, "material": 2, "x": 1}]}, {"rooms": [1]}, {"rooms": [{"room": [1], "material": 2}]},
    {"rooms": [{"room": "1", "material": 2}]},
])
def test_floor_several_rooms_bad_bodies(prov, body):
    ctx = FakeCtx()
    assert do(prov, ctx, "/api/rooms/floor", body)[0] == 400 and not ctx.calls
    assert do(prov, ctx, "/api/rooms/floor", {"rooms": [{"room": 9, "material": 2}]})[0] == 404


def test_selected_map_id(tmp_path):
    from test_mapdata import saved_doc
    f = tmp_path / "9"
    assert rooms.selected_map_id(lambda: f) is None and rooms.selected_map_id(lambda: None) is None
    f.write_text(json.dumps(saved_doc()))
    assert rooms.selected_map_id(lambda: f) == 22
    f.write_text(json.dumps({**saved_doc(), "curr_id": 99}))
    assert rooms.selected_map_id(lambda: f) is None


def test_selected_model(tmp_path):
    from test_mapdata import saved_doc
    f = tmp_path / "9"
    assert rooms.selected_model(lambda: f) is None and rooms.selected_model(lambda: None) is None
    f.write_text(json.dumps(saved_doc()))
    m = rooms.selected_model(lambda: f)
    assert m["map_id"] == 22 and m["raw"] is not None
    f.write_text(json.dumps({**saved_doc(), "curr_id": 99}))
    assert rooms.selected_model(lambda: f) is None


def test_floor_does_not_need_customised_cleaning(prov):
    ctx = FakeCtx(custom=0)
    assert do(prov, ctx, "/api/rooms/floor", {"room": 1, "material": 0})[0] == 200


def test_floor_stale_model_inverse(prov, tmp_path):
    ctx = FakeCtx()
    do(prov, ctx, "/api/rooms/floor", {"room": 1, "material": 2})
    do(prov, ctx, "/api/rooms/floor", {"room": 1, "material": 0})
    assert journal(tmp_path)[1]["inverse"] == {"nsm": {"1": {"material": 2}}}


@pytest.mark.parametrize("body", [
    {"room": 1, "material": 5}, {"room": 1, "material": 7}, {"room": 1, "material": 3}, {"room": 1, "material": -1},
    {"room": 1, "material": 2, "direction": 0}, {"room": 1, "material": 1, "direction": 45},
    {"room": 1, "material": True}, {"room": 1}, {"room": 1, "material": 1, "x": 0},
])
def test_floor_bad_bodies(prov, body):
    ctx = FakeCtx()
    assert do(prov, ctx, "/api/rooms/floor", body)[0] == 400 and not ctx.calls


# ---------- read ----------

def test_get_rooms(prov):
    ctx = FakeCtx(model(delsr=[3]))
    status, body, _ = run(handler(prov, "GET", "/api/rooms")(ctx, SimpleNamespace(query={}), None))
    assert status == 200
    assert body["customized_cleaning"] is True and body["order_form"] == "cleanareaorder"
    assert body["order"] == [1, 2]
    r1, r2, r3 = body["rooms"]
    assert (r1["id"], r1["suction"], r1["water"], r1["water_level"], r1["times"]) == (1, 1, 16, 2, 1)
    assert r1["extra"] == [2, 33]
    assert (r2["water"], r2["water_level"], r2["material"], r2["direction"]) == (5, 1, 2, 0)
    assert r3["hidden"] is True and r3["order"] is None and r1["order"] == 1
    json.dumps(body)


def test_get_without_map(prov):
    ctx = FakeCtx()
    ctx.map = None
    status, body, _ = run(handler(prov, "GET", "/api/rooms")(ctx, SimpleNamespace(query={}), None))
    assert status == 200 and body["rooms"] == [] and body["map"] is False and body["pending"] == []
    assert body["source"] is None


def test_get_without_live_map_falls_back_to_the_saved_map(tmp_path):
    """No live frame yet (docked robot, add-on just started): the selected saved map of upload /9 gives the rooms,
    their order and floor material, and the per-room settings when its tail carries cleanset."""
    p = rooms.Rooms(Store(tmp_path), saved_model=lambda: model())
    ctx = FakeCtx()
    ctx.map = None
    status, body, _ = run(handler(p, "GET", "/api/rooms")(ctx, SimpleNamespace(query={}), None))
    assert status == 200 and body["map"] is True and body["source"] == "saved"
    assert body["order"] == [1, 2, 3] and [r["id"] for r in body["rooms"]] == [1, 2, 3]
    assert [(r["mode"], r["suction"], r["water_level"], r["times"]) for r in body["rooms"]] == [
        (2, 1, 2, 1), (0, 2, 1, 2), (1, 0, 3, 1)]
    assert (body["rooms"][0]["material"], body["rooms"][0]["direction"]) == (1, 90)


def test_live_map_wins_over_the_saved_map(tmp_path):
    saved = model(cleanset={"1": [1, 16, 1, 1, 0, 33], "2": [2, 5, 2, 2, 0, 7], "3": [0, 27, 1, 3, 1, 0]})
    p = rooms.Rooms(Store(tmp_path), saved_model=lambda: saved)
    ctx = FakeCtx()  # live model: room 1 mode 2
    body = run(handler(p, "GET", "/api/rooms")(ctx, SimpleNamespace(query={}), None))[1]
    assert body["source"] == "live" and body["rooms"][0]["mode"] == 2


def test_write_from_the_saved_map_when_it_has_cleanset(tmp_path):
    p = rooms.Rooms(Store(tmp_path), saved_model=lambda: model())
    ctx = FakeCtx()
    ctx.map = None
    status, body, _ = do(p, ctx, "/api/rooms/settings", {"room": 2, "mode": 1})
    assert status == 200 and body["ok"]
    assert ctx.sent() == {"customeClean": [ROWS[0], [2, 2, 5, 2, 1, 7], ROWS[2]]}
    got = run(handler(p, "GET", "/api/rooms")(ctx, SimpleNamespace(query={}), None))[1]
    assert got["source"] == "saved" and got["pending"] == ["customeClean"] and got["rooms"][1]["mode"] == 1


def test_saved_map_without_cleanset_lists_rooms_but_refuses_writes(tmp_path):
    tail = {k: v for k, v in TAIL.items() if k != "cleanset"}
    p = rooms.Rooms(Store(tmp_path), saved_model=lambda: model(tail))
    ctx = FakeCtx()
    ctx.map = None
    body = run(handler(p, "GET", "/api/rooms")(ctx, SimpleNamespace(query={}), None))[1]
    assert body["map"] is True and body["source"] == "saved" and [r["id"] for r in body["rooms"]] == [1, 2, 3]
    assert all(r["mode"] is None and r["suction"] is None for r in body["rooms"])
    status, out, _ = do(p, ctx, "/api/rooms/settings", {"room": 1, "mode": 0})
    assert status == 409 and "no settings" in out["error"] and not ctx.calls


def test_no_live_and_no_saved_map_is_no_map(tmp_path):
    p = rooms.Rooms(Store(tmp_path), saved_model=lambda: None)
    ctx = FakeCtx()
    ctx.map = None
    body = run(handler(p, "GET", "/api/rooms")(ctx, SimpleNamespace(query={}), None))[1]
    assert body["map"] is False and body["source"] is None and body["rooms"] == []
    status, out, _ = do(p, ctx, "/api/rooms/settings", {"room": 1, "mode": 0})
    assert status == 409 and out["error"] == "no map yet" and not ctx.calls


def test_get_rooms_full_fields(prov):
    ctx = FakeCtx(model(cleanset=CLEANSET7))
    r1 = run(handler(prov, "GET", "/api/rooms")(ctx, SimpleNamespace(query={}), None))[1]["rooms"][0]
    assert (r1["mode"], r1["route"], r1["mop_water"], r1["mop_effect"], r1["mop_temp"]) == (2, 2, 2, 2, 1)
    r1 = run(handler(prov, "GET", "/api/rooms")(FakeCtx(), SimpleNamespace(query={}), None))[1]["rooms"][0]
    assert (r1["mode"], r1["route"], r1["mop_temp"]) == (2, 1, None)  # a six-value row has no mop temperature


def test_provider_shape(prov):
    assert prov.poll == ((4, 26),) and prov.commands == {} and prov.send_commands == {}
    assert list(prov.configs(None)) == [] and prov.states(None) == {} and prov.commands_for(None) == {}


# ---------- room action buttons (HA buttons: vacuum / mop / vacuum and mop per room) ----------

def press(p, ctx, room, key):
    return run(p.commands_for(ctx)[f"button/room_{room}_{key}"](ctx, b"press"))


def test_room_buttons_follow_the_visible_rooms(prov):
    ctx = FakeCtx(model(delsr=[3]))
    cfgs = list(prov.configs(ctx))
    assert [c[:2] for c in cfgs] == [
        ("button", "room_1_vacuum"), ("button", "room_1_mop"), ("button", "room_1_both"),
        ("button", "room_2_vacuum"), ("button", "room_2_mop"), ("button", "room_2_both")]
    by = {s: cfg for _, s, cfg in cfgs}
    assert by["room_1_vacuum"] == {"name": "Living Room: Vacuum", "icon": "mdi:robot-vacuum"}
    assert by["room_1_mop"]["name"] == "Living Room: Mop" and by["room_1_both"]["name"] == "Living Room: Vacuum and mop"
    assert set(prov.states(ctx)) == {s for _, s, _ in cfgs}
    assert all(v == (None, None, True) for v in prov.states(ctx).values())
    assert set(prov.commands_for(ctx)) == {f"button/{s}" for _, s, _ in cfgs}
    empty = FakeCtx()
    empty.map = None
    assert list(prov.configs(empty)) == [] and prov.commands_for(empty) == {}


def test_room_button_press_sets_the_action_then_cleans(prov, tmp_path):
    ctx = FakeCtx()
    press(prov, ctx, 1, "mop")  # Living Room -> mop (mode 1), then the room clean
    assert ctx.calls[0][0] == "action" and ctx.sent(0) == {"customeClean": [[1, 1, 16, 1, 1, 33], ROWS[1], ROWS[2]]}
    method, params = ctx.calls[1]
    assert (method, params["siid"], params["aiid"]) == ("action", 4, 1)
    assert params["in"] == [{"piid": 1, "value": 18},
                            {"piid": 10, "value": '{"selects":[[1,1,1,2,1]]}'}]  # defaults: suction 1, water 2
    (line,) = journal(tmp_path)
    assert line["kind"] == "customeClean"
    assert line["payload"] == {"customeClean": [[1, 1, 16, 1, 1, 33], ROWS[1], ROWS[2]]}


def test_room_button_press_uses_cache_suction_and_water(prov):
    ctx = FakeCtx()
    ctx.cache = {(4, 4): (3, 0), (28, 1): (27, 0)}
    press(prov, ctx, 2, "both")
    assert ctx.sent(0) == {"customeClean": [ROWS[0], [2, 2, 5, 2, 2, 7], ROWS[2]]}
    assert ctx.calls[1][1]["in"][1] == {"piid": 10, "value": '{"selects":[[2,1,3,3,1]]}'}


def test_room_button_turns_customised_cleaning_on_when_off(prov):
    ctx = FakeCtx(custom=0)
    press(prov, ctx, 3, "vacuum")
    assert ctx.calls[0] == ("set_properties", [{"siid": 4, "piid": 26, "value": 1}])
    assert ctx.sent(1) == {"customeClean": [ROWS[0], ROWS[1], [3, 0, 27, 1, 0, 0]]}
    assert ctx.calls[2][1]["in"] == [{"piid": 1, "value": 18}, {"piid": 10, "value": '{"selects":[[3,1,1,2,1]]}'}]


def test_room_button_without_room_settings_sets_the_global_mode(tmp_path):
    tail = {k: v for k, v in TAIL.items() if k != "cleanset"}
    p = rooms.Rooms(Store(tmp_path), saved_model=lambda: model(tail))
    ctx = FakeCtx()
    ctx.map = None
    ctx.values[(4, 23)] = 0x030000  # mode bits 0 (sweeping and mopping), the other bytes kept
    assert run(p.clean_room(ctx, 1, 0)) is True  # vacuum -> 4.26 off, 4.23 bits 2
    assert ctx.calls[0] == ("set_properties", [{"siid": 4, "piid": 26, "value": 0}])
    assert ctx.calls[1] == ("set_properties", [{"siid": 4, "piid": 23, "value": 0x030002}])
    assert ctx.calls[2][1]["in"][0] == {"piid": 1, "value": 18}
    assert journal(tmp_path) == []  # no map edit: nothing to undo
    assert run(p.clean_room(ctx, 1, 1)) is True  # mop -> bits 1
    assert ctx.calls[3] == ("set_properties", [{"siid": 4, "piid": 26, "value": 0}])
    assert ctx.calls[4] == ("set_properties", [{"siid": 4, "piid": 23, "value": 0x030001}])
    assert run(p.clean_room(ctx, 1, 2)) is True  # both -> bits 0
    assert ctx.calls[7] == ("set_properties", [{"siid": 4, "piid": 23, "value": 0x030000}])
    ctx2 = FakeCtx(custom=0)
    ctx2.map = None
    ctx2.values[(4, 23)] = 0x030000
    assert run(p.clean_room(ctx2, 1, 0)) is True  # 4.26 already off: still cleared before the global mode
    assert ctx2.calls[0] == ("set_properties", [{"siid": 4, "piid": 26, "value": 0}])
    assert ctx2.calls[1] == ("set_properties", [{"siid": 4, "piid": 23, "value": 0x030002}])


def test_room_button_per_room_sets_the_global_mode_too(prov):
    """With cleanset rows the room's mode goes into customeClean; the global mode is set to the same action so a
    stale 4.26 reading (robot off, cache on, or the reverse) cannot leave the robot on another mode."""
    ctx = FakeCtx()
    ctx.values[(4, 23)] = 0x030001  # previously mopping
    press(prov, ctx, 1, "vacuum")
    assert ctx.calls[0] == ("set_properties", [{"siid": 4, "piid": 23, "value": 0x030002}])
    assert ctx.sent(1) == {"customeClean": [[1, 1, 16, 1, 0, 33], ROWS[1], ROWS[2]]}
    assert ctx.calls[2][1]["in"] == [{"piid": 1, "value": 18},
                                     {"piid": 10, "value": '{"selects":[[1,1,1,2,1]]}'}]
    prov._last.clear()  # the robot uploaded the map: no overlay left
    ctx = FakeCtx(custom=0)
    ctx.values[(4, 23)] = 0x030000
    press(prov, ctx, 2, "vacuum")
    assert ctx.calls[0] == ("set_properties", [{"siid": 4, "piid": 26, "value": 1}])
    assert ctx.calls[1] == ("set_properties", [{"siid": 4, "piid": 23, "value": 0x030002}])
    assert ctx.sent(2) == {"customeClean": [ROWS[0], [2, 2, 5, 2, 0, 7], ROWS[2]]}
    assert ctx.calls[3][1]["in"][0] == {"piid": 1, "value": 18}


def test_room_button_without_cleanset_and_bad_input_refuses(tmp_path):
    tail = {k: v for k, v in TAIL.items() if k != "cleanset"}
    p = rooms.Rooms(Store(tmp_path), saved_model=lambda: model(tail))
    ctx = FakeCtx()
    ctx.map = None
    assert run(p.clean_room(ctx, 1, 0)) is False and ctx.calls == []  # 4.23 unknown: nothing sent
    ctx.values[(4, 23)] = 0x030000
    assert run(p.clean_room(ctx, 9, 0)) is False and ctx.calls == []  # unknown room
    ctx.map = model(delsr=[3])
    assert run(p.clean_room(ctx, 3, 0)) is False and ctx.calls == []  # hidden room
    assert run(p.clean_room(ctx, 1, 7)) is False and ctx.calls == []  # not an action


def test_room_button_robot_refusing_the_edit_sends_no_clean(prov, tmp_path):
    ctx = FakeCtx(code=5)
    press(prov, ctx, 1, "mop")
    assert len(ctx.calls) == 1 and journal(tmp_path) == []  # 6/2 answered code 5: no clean, nothing recorded


def test_room_button_payload_must_be_press(prov):
    ctx = FakeCtx()
    run(prov.commands_for(ctx)["button/room_1_vacuum"](ctx, b"ON"))
    assert ctx.calls == []


# ---------- through the real guard ----------

def test_route_reaches_the_robot_through_the_guard(tls_files, tmp_path):
    async def go():
        p = rooms.Rooms(Store(tmp_path / "f6"))
        async with seam_ctx(tls_files, tmp_path, [p]) as s:
            s.ctx.map = model()
            s.app.robot.cache[(4, 26)] = (1, 0)
            port = s.web.sockets[0].getsockname()[1]
            task = asyncio.create_task(post(port, "/api/rooms/settings", {"room": 1, "times": 2}))
            cmd = await ctrl(s.c)
            assert cmd["method"] == "action" and (cmd["params"]["siid"], cmd["params"]["aiid"]) == (6, 2)
            assert json.loads(cmd["params"]["in"][0]["value"]) == {
                "customeClean": [[1, 1, 16, 2, 2, 33], ROWS[1], ROWS[2]]}
            await reply(s.c, cmd["id"], {"code": 0})
            status, body = await task
            assert status == 200 and body["ok"]
            assert len(journal(tmp_path / "f6")) == 1
    run(go())


def test_overlay_ends_when_the_model_moves_on_or_the_window_passes(prov, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(rooms, "_now", lambda: clock[0])
    get = handler(prov, "GET", "/api/rooms")
    ctx = FakeCtx()
    do(prov, ctx, "/api/rooms/settings", {"room": 1, "suction": 0})
    do(prov, ctx, "/api/rooms/floor", {"room": 2, "material": 0})
    body = run(get(ctx, SimpleNamespace(query={}), None))[1]
    assert body["pending"] == ["customeClean", "nsm:2"] and body["rooms"][0]["suction"] == 0
    # the map catches up, then the change is undone elsewhere: the model wins, the old payload is not replayed
    ctx.map = model(cleanset={**TAIL["cleanset"], "1": [0, 16, 1, 1, 2, 33]})
    body = run(get(ctx, SimpleNamespace(query={}), None))[1]
    assert body["pending"] == ["nsm:2"] and body["rooms"][0]["suction"] == 0
    ctx.map = model()
    body = run(get(ctx, SimpleNamespace(query={}), None))[1]
    assert body["rooms"][0]["suction"] == 1
    clock[0] = rooms.OVERLAY_TTL  # the robot ignored the floor edit: after the window the model wins
    body = run(get(ctx, SimpleNamespace(query={}), None))[1]
    assert body["pending"] == [] and body["rooms"][1]["material"] == 2
    do(prov, ctx, "/api/rooms/settings", {"room": 2, "times": 1})
    assert ctx.sent()["customeClean"][0] == ROWS[0]


def test_refused_edit_is_502_and_not_recorded(prov, tmp_path):
    """PLAN3 B2: code 0 with out piid 6 > 0 is a refusal."""
    ctx = FakeCtx()

    async def refuse(method, params, key=None, period=1.0):
        ctx.calls.append((method, params))
        return {"code": 0, "out": [{"piid": 6, "value": 4}]}
    ctx.call = refuse
    status, body, _ = do(prov, ctx, "/api/rooms/settings", {"room": 1, "suction": 0})
    assert status == 502 and body["ok"] is False and journal(tmp_path) == []


# ---------- Home Assistant area mapping for room action buttons ----------

AREAS = [{"area_id": "kitchen", "name": "Kitchen"}, {"area_id": "living", "name": "Living Room"},
         {"area_id": "", "name": "bad"}, {"area_id": "x" * 129, "name": "too long"}, {"name": "no id"}]


def area_get(p, ctx):
    return run(handler(p, "GET", "/api/rooms/areas")(ctx, SimpleNamespace(query={}), None))


def area_post(p, ctx, body):
    return do(p, ctx, "/api/rooms/areas", body)


def test_ha_areas_list_and_mapping_name_the_room_buttons(tmp_path):
    async def fetch():
        return list(AREAS)
    p = rooms.Rooms(Store(tmp_path), ha_areas=fetch)
    ctx = FakeCtx()
    status, body, _ = area_get(p, ctx)
    assert status == 200 and body["ok"] and body["mapping"] == {} and "error" not in body
    assert body["areas"] == [{"area_id": "kitchen", "name": "Kitchen"},
                             {"area_id": "living", "name": "Living Room"}]
    status, body, _ = area_post(p, ctx, {"room": 1, "area_id": "kitchen"})
    assert status == 200 and body["area"] == {"area_id": "kitchen", "name": "Kitchen"}
    assert body["mapping"] == {"1": {"area_id": "kitchen", "name": "Kitchen"}}
    stored = json.loads((tmp_path / rooms.ROOM_AREAS).read_text())
    assert stored == {"1": {"area_id": "kitchen", "name": "Kitchen"}}
    # the room action buttons use the mapped area's name; unmapped rooms keep the robot's room name
    names = {s: cfg["name"] for _, s, cfg in p.configs(ctx)}
    assert names["room_1_vacuum"] == "Kitchen: Vacuum" and names["room_1_mop"] == "Kitchen: Mop"
    assert names["room_1_both"] == "Kitchen: Vacuum and mop"
    assert names["room_2_vacuum"] == "Primary Bedroom: Vacuum"
    # GET /api/rooms includes the mapping and persists across restarts
    room = run(handler(p, "GET", "/api/rooms")(ctx, SimpleNamespace(query={}), None))[1]["rooms"][0]
    assert room["area"] == {"area_id": "kitchen", "name": "Kitchen"}
    p2 = rooms.Rooms(Store(tmp_path), ha_areas=fetch)
    names = {s: cfg["name"] for _, s, cfg in p2.configs(ctx)}
    assert names["room_1_vacuum"] == "Kitchen: Vacuum"
    # clear the mapping with area_id null
    status, body, _ = area_post(p2, ctx, {"room": 1, "area_id": None})
    assert status == 200 and body["area"] is None and "error" not in body and body["mapping"] == {}
    assert json.loads((tmp_path / rooms.ROOM_AREAS).read_text()) == {}
    names = {s: cfg["name"] for _, s, cfg in p2.configs(ctx)}
    assert names["room_1_vacuum"] == "Living Room: Vacuum"


def test_ha_areas_unreadable_or_missing_token(tmp_path):
    async def fail():
        raise ConnectionRefusedError("no HA")
    p = rooms.Rooms(Store(tmp_path), ha_areas=fail)
    ctx = FakeCtx()
    status, body, _ = area_get(p, ctx)
    assert status == 200 and body["ok"] and body["areas"] == [] and body["mapping"] == {}
    assert "could not be read" in body["error"] and "ConnectionRefusedError" in body["error"]
    assert area_post(p, ctx, {"room": 1, "area_id": "kitchen"})[0] == 502
    assert not (tmp_path / rooms.ROOM_AREAS).exists()
    p2 = rooms.Rooms(Store(tmp_path))
    status, body, _ = area_get(p2, ctx)
    assert status == 200 and "not available" in body["error"]
    assert area_post(p2, ctx, {"room": 1, "area_id": "kitchen"})[0] == 503
    assert area_post(p2, ctx, {"room": 1, "area_id": None})[0] == 200  # clearing needs no HA lookup


@pytest.mark.parametrize("body, status", [
    ({"room": 1}, 400), ({"area_id": None}, 400), ({"room": 1, "area_id": None, "x": 1}, 400),
    ({"room": "1", "area_id": "kitchen"}, 400), ({"room": True, "area_id": "kitchen"}, 400),
    ({"room": 1, "area_id": 2}, 400), ({"room": 1, "area_id": ""}, 400),
    ({"room": 1, "area_id": "x" * 129}, 400), ({"room": 9, "area_id": "kitchen"}, 404),
    ({"room": 1, "area_id": "garage"}, 404),
])
def test_ha_area_mapping_refuses_bad_bodies(tmp_path, body, status):
    async def fetch():
        return [{"area_id": "kitchen", "name": "Kitchen"}]
    p = rooms.Rooms(Store(tmp_path), ha_areas=fetch)
    ctx = FakeCtx()
    assert area_post(p, ctx, body)[0] == status
    assert not (tmp_path / rooms.ROOM_AREAS).exists()


def test_ha_area_mapping_needs_a_map_and_ignores_a_bad_file(tmp_path):
    async def fetch():
        return [{"area_id": "kitchen", "name": "Kitchen"}]
    (tmp_path / rooms.ROOM_AREAS).write_text("{not json")
    p = rooms.Rooms(Store(tmp_path), ha_areas=fetch)
    ctx = FakeCtx()
    ctx.map = None
    assert area_post(p, ctx, {"room": 1, "area_id": "kitchen"})[0] == 409
    status, body, _ = area_get(p, ctx)
    assert status == 200 and body["mapping"] == {}
    # an unreadable existing file is replaced atomically by a valid save
    ctx.map = model()
    status, body, _ = area_post(p, ctx, {"room": 1, "area_id": "kitchen"})
    assert status == 200 and json.loads((tmp_path / rooms.ROOM_AREAS).read_text()) == {
        "1": {"area_id": "kitchen", "name": "Kitchen"}}
