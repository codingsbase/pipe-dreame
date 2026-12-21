#!/usr/bin/env python3
"""Print the `plan` snapshot the pipe-dreame-card config takes, from the add-on's /api/map and /api/rooms.

    python3 card/export_plan.py api_map.json api_rooms.json > plan.json
    python3 card/export_plan.py --self-check

Output (JSON, one line): map_id, rooms [{id, name, type, material, direction, poly [[x, y, wall_type]...],
label [x, y]}], doors [[x0, y0, x1, y1]], furniture [{id, type, name, room, x, y, w, h, angle}], charger {x, y, a}.
All coordinates are robot millimetres. wall_type is the type of the wall from that vertex to the next one
(1 = outer wall, 0 = inner wall), as the robot reports it in floor_plan.
"""
import json
import sys


def outline(walls):
    """floor_plan walls -> polygon [[x, y, type]]; zero-length walls (the robot's corner markers) are dropped."""
    return [[w["x0"], w["y0"], (w.get("raw") or {}).get("type", 0)]
            for w in walls if (w["x0"], w["y0"]) != (w["x1"], w["y1"])]


def export(api_map, api_rooms):
    settings = {r["id"]: r for r in api_rooms.get("rooms", [])}
    walls = {r["id"]: r["walls"] for r in api_map["floor_plan"]["rooms"]}
    rooms = []
    for r in api_map["rooms"]:
        if r.get("hidden") or r["id"] not in walls:
            continue
        s = settings.get(r["id"], {})
        rooms.append({"id": r["id"], "name": r["name"], "type": r["type"], "material": s.get("material"),
                      "direction": s.get("direction"), "poly": outline(walls[r["id"]]), "label": [r["x"], r["y"]]})
    doors = [[d["x0"], d["y0"], d["x1"], d["y1"]] for d in api_map["floor_plan"].get("doors", [])]
    furniture = [{k: f[k] for k in ("id", "type", "name", "room", "x", "y", "w", "h", "angle")}
                 for f in api_map.get("furniture", []) if not f.get("hidden")]
    ch = api_map.get("charger") or {}
    return {"map_id": api_map["map_id"], "rooms": rooms, "doors": doors, "furniture": furniture,
            "charger": {k: ch.get(k) for k in ("x", "y", "a")} if ch else None}


def self_check():
    m = {"map_id": 3, "rooms": [{"id": 1, "name": "A", "type": 1, "x": 5, "y": 5}],
         "floor_plan": {"rooms": [{"id": 1, "walls": [
             {"x0": 0, "y0": 0, "x1": 10, "y1": 0, "raw": {"type": 1}}, {"x0": 10, "y0": 0, "x1": 10, "y1": 0},
             {"x0": 10, "y0": 0, "x1": 10, "y1": 10, "raw": {"type": 0}},
             {"x0": 10, "y0": 10, "x1": 0, "y1": 0, "raw": {"type": 0}}]}], "doors": []},
         "furniture": [{"id": 4, "type": 2, "name": "Bed", "room": 1, "x": 1, "y": 2, "w": 3, "h": 4, "angle": 90,
                        "hidden": False}], "charger": {"x": 1, "y": 2, "a": 3}}
    p = export(m, {"rooms": [{"id": 1, "material": 2, "direction": 0}]})
    assert p["rooms"][0]["poly"] == [[0, 0, 1], [10, 0, 0], [10, 10, 0]], p
    assert p["rooms"][0]["material"] == 2 and p["rooms"][0]["label"] == [5, 5]
    assert p["furniture"][0]["id"] == 4 and p["charger"] == {"x": 1, "y": 2, "a": 3}
    print("self-check ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-check"]:
        self_check()
    elif len(sys.argv) == 3:
        with open(sys.argv[1]) as a, open(sys.argv[2]) as b:
            print(json.dumps(export(json.load(a), json.load(b)), separators=(",", ":")))
    else:
        sys.exit(__doc__)
