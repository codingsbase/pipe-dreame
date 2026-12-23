"""PHASE2 slice O4: the setup page (pipe_dreame/ui/setup.*). Static checks as F8 (no external URL, no inline secret,
no inline script or style), every call maps to an O3 route of onboard.Onboard or to a named W route, typed
confirmations, GET-only page load, and recipes built only from the names and address they are given.

The recipe test runs the page's own pure functions in node when node is installed (skipped otherwise, by name).
"""
import asyncio
import json
import re
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import http_request

from pipe_dreame import httpd, onboard, rooms, web
from pipe_dreame.config import Config
from pipe_dreame.store import Store
from pipe_dreame.ui import setup as page

UI = Path(page.__file__).parent
HTML = (UI / "setup.html").read_text()
CSS = (UI / "setup.css").read_text()
JS = (UI / "setup.js").read_text()
FILES = {"setup.html": HTML, "setup.css": CSS, "setup.js": JS}

# Routes the page calls that are not onboard's: the O1 checks and the add-on restart (SetupRoutes), the map request
# (SetupRoutes), and the guarded debug command route (built-in, ingress class: used to turn 4.26 on).
W_ROUTES = {("GET", "/api/setup/preflight"), ("POST", "/api/setup/restart"), ("POST", "/api/map/request"),
            ("POST", "/api/command")}


def onboard_routes(tmp_path):
    return set(onboard.Onboard(Store(tmp_path), Config()).routes)


def rooms_routes(tmp_path):
    """The rooms provider routes (peer class "ha", so the ingress page may call them): step 7 reads the robot's
    per-room actions, sets them and maps rooms to Home Assistant areas through the rooms routes."""
    return set(rooms.Rooms(Store(tmp_path)).routes)


def calls():
    """(method, path) of every get()/post() call in the page script, path made absolute as the add-on routes it."""
    return [(m.upper(), "/" + p) for m, p in re.findall(r'(?<![\w.])(get|post)\(\s*"([^"]*)"', JS)]


def functions():
    """{name: body} of the script's top-level functions (a line `function x(` or `async function x(` up to `}`)."""
    out = {}
    for chunk in re.split(r"\n(?=[^\s}])", JS):  # a top-level statement starts at column 0
        m = re.match(r"(?:async )?function (\w+)\(", chunk)
        if m:
            out[m.group(1)] = chunk
    return out


def reachable(start, funcs):
    seen, todo = set(), list(start)
    while todo:
        name = todo.pop()
        if name in seen or name not in funcs:
            continue
        seen.add(name)
        body = funcs[name].split("{", 1)[1]
        todo += [f for f in funcs if re.search(rf"(?<![\w.]){f}\b", body)]
    return seen


# ---------------------------------------------------------------- static checks (as F8)

@pytest.mark.parametrize("name", FILES)
def test_no_external_url(name):
    text = FILES[name]
    assert not re.search(r"https?:|wss?:|ftp:", text, re.I)
    assert not re.search(r"""["'(=]\s*//""", text)  # protocol-relative
    assert "xmlns" not in text and "@import" not in text and "url(" not in text


def test_html_references_only_its_own_assets():
    refs = re.findall(r'\b(?:src|href|action|formaction)\s*=\s*"([^"]*)"', HTML)
    # relative: ingress prefixes the path; "map" = MapPage; logo.png (page header) and icon.png (favicon) are served too
    assert sorted(refs) == ["icon.png", "logo.png", "map", "setup.css", "setup.js"]
    assert '<img class="logo" src="logo.png"' in HTML and '<link rel="icon" type="image/png" href="icon.png">' in HTML


def test_no_inline_script_style_or_handlers():
    assert not re.search(r"<script(?![^>]*\bsrc=)", HTML)
    assert not re.search(r"<style\b|\sstyle\s*=", HTML, re.I)
    assert not re.search(r"\son[a-z]+\s*=", HTML, re.I)
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function"):
        assert bad not in JS


@pytest.mark.parametrize("name", FILES)
def test_no_inline_secret(name):
    text = FILES[name]
    assert "-----BEGIN" not in text
    runs = re.findall(r"[A-Za-z0-9+/=_-]{20,}", text)  # a key, token or secret has digits among its letters
    assert [r for r in runs if sum(c.isdigit() for c in r) >= 2 and re.search(r"[A-Za-z]", r)] == []
    assert not re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", text)  # no address
    assert not re.search(r"tx_device_secret|deviceSecret|device_secret|productKey", text)


def test_no_hard_coded_host_name_in_script():
    literals = re.findall(r'"([^"\n]*)"', JS) + re.findall(r"'([^'\n]*)'", JS)
    hosts = [s for s in literals if re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", s, re.I)
             and not s.endswith(".json")]
    assert hosts == []


def test_buttons_are_buttons_and_inputs_are_labelled():
    assert "<form" not in HTML  # no implicit submit: every request is a button press
    buttons = re.findall(r"<button\b[^>]*>", HTML)
    assert buttons and all('type="button"' in b for b in buttons)
    labels = set(re.findall(r'<label\b[^>]*\bfor="([^"]+)"', HTML))
    for tag in re.findall(r"<(?:input|select|textarea)\b[^>]*>", HTML):
        ident = re.search(r'\bid="([^"]+)"', tag)
        assert ident and ident.group(1) in labels, tag
    assert 'aria-live="polite"' in HTML


# ---------------------------------------------------------------- every call maps to a route

def test_every_call_is_an_onboard_or_named_w_route(tmp_path):
    known = onboard_routes(tmp_path) | W_ROUTES | rooms_routes(tmp_path)
    made = calls()
    assert made and set(made) <= known, set(made) - known


def test_every_onboard_route_has_a_step(tmp_path):
    assert onboard_routes(tmp_path) <= set(calls())


def test_paths_are_relative_and_literal():
    assert all(not p.startswith("//") for _, p in calls())
    # every get()/post() call names its path as a literal, so the check above sees all of them
    assert not re.search(r'(?<![\w.])(?<!function )(get|post)\(\s*[^"\s)]', JS)
    assert len(re.findall(r"\bfetch\(", JS)) == 1  # one place talks to the add-on
    assert "fetch(" in functions()["request"]


def test_posts_send_json():
    assert '"Content-Type": "application/json"' in JS  # _run_route answers 415 otherwise


# ---------------------------------------------------------------- typed confirmations, read-only load

@pytest.mark.parametrize("word, path", [("SWITCH", "api/setup/licence/switch"),
                                        ("ROLLBACK", "api/setup/licence/rollback")])
def test_typed_confirmation(word, path):
    assert f'"{word}"' in JS and word in HTML
    assert re.search(rf'post\("{path}",\s*{{\s*confirm:', JS)


def test_load_only_reads():
    funcs = functions()
    entry = re.findall(r'addEventListener\("DOMContentLoaded",\s*(\w+)\)', JS)
    assert entry and entry[0] in funcs
    assert "post" in funcs and "get" in funcs
    on_load = reachable(entry, funcs)
    assert "get" in on_load and "post" not in on_load, sorted(on_load)
    # button handlers come from one table, wired to "click" only; input handlers never post
    assert re.search(r'addEventListener\("click"', JS)
    inputs = re.search(r"^const INPUTS = {(.*?)^};", JS, re.M | re.S)
    assert inputs
    handlers = re.findall(r":\s*(\w+)", inputs.group(1))
    assert handlers and "post" not in reachable(handlers, funcs)


def test_switch_waits_for_restart_and_checks():
    # D4 steps 4-5 and the O3 note: the add-on restarts between generate and switch, and the page lets the
    # switch through only after the PSK self-test and the DNS checks for the new product key passed
    assert "restart" in HTML.lower() and "api/setup/restart" in JS
    assert '"python_psk"' in JS and '"dns:"' in JS


def test_switch_gate_opens_after_a_recheck_with_psk_passed():
    # After the restart (5c) the robot may need a moment to reconnect, so the automatic check run can fail the robot
    # check. A recheck that shows the PSK self-test and the DNS check for the generated product key passed proves the
    # restart and opens the switch (5d), even while the robot check still fails or the restart flag is still set.
    lic = {"backup": True, "generated": True, "tx_product_key": "ABCDEFGHIJ"}
    psk_ok, psk_bad = {"id": "python_psk", "ok": True}, {"id": "python_psk", "ok": False}
    psk_failed = {"id": "python_psk", "ok": False,
                  "message": "real-time video unavailable in this image: the PSK self-test failed (the right key was refused)"}
    robot_bad = {"id": "robot", "ok": False}
    old = [{"id": "dns:10000.mt.eu.iot.dreame.tech", "ok": True, "detail": {"name": "10000.mt.eu.iot.dreame.tech"}}]
    own = old + [{"id": "dns:abcdefghij.ap-bangkok.iothub.tencentdevices.com", "ok": True,
                  "detail": {"name": "abcdefghij.ap-bangkok.iothub.tencentdevices.com"}}]
    dns_bad = own + [{"id": "dns:stun.example", "ok": False, "detail": {"name": "stun.example"}}]
    cases = [
        [{"licence": lic}, old + [psk_ok], True, "Restart the add-on first (5c)"],  # before the restart
        [{"licence": lic}, own + [psk_ok, robot_bad], True, ""],  # recheck after the restart, robot still offline
        [{"licence": lic}, own + [psk_ok, robot_bad], False, ""],
        [{"licence": lic}, own + [psk_bad], True, "PSK self-test has not passed"],
        [{"licence": lic}, own + [psk_bad], False, "PSK self-test has not passed"],
        [{"licence": lic}, own + [psk_failed], False, "the right key was refused"],  # the check's own reason is shown
        [{"licence": lic}, own + [robot_bad], False, "built-in hub is off"],  # no python_psk check: hub option off
        [{"licence": lic}, own + [robot_bad], True, "built-in hub is off"],
        [{"licence": lic}, old + [psk_ok], False, "No DNS check for the new licence's name yet"],
        [{"licence": lic}, dns_bad + [psk_ok], False, "A DNS check failed"],
        [{"licence": lic}, None, True, "Restart the add-on first (5c)"],
        [{"licence": {**lic, "backup": False}}, own + [psk_ok], False, "Back up the original licence first"],
        [{"licence": {**lic, "generated": False}}, own + [psk_ok], False, "Generate a licence first"],
    ]
    blocks, proven_own, proven_old = _node(f"const C = {json.dumps(cases)};"
                                           f"this.out = [C.map(c => switchBlock(...c)),"
                                           f"restartProven({{licence: {json.dumps(lic)}}}, {json.dumps(own)}),"
                                           f"restartProven({{licence: {json.dumps(lic)}}}, {json.dumps(old)})];")
    assert all((want in got) if want else got == "" for got, (_, _, _, want) in zip(blocks, cases)), blocks
    assert [proven_own, proven_old] == [True, False]


def test_dns_checks_marked_informational_do_not_block_the_switch():
    # option dns_check_informational (add-on options, not the page): HA on another subnet with another DNS setup
    # than the robot's network. The DNS checks stay in step 1 as INFO and the 5d gate ignores them; the restart is
    # still proven by the licence's product key among the DNS names the running add-on reports (dns_names).
    lic = {"backup": True, "generated": True, "tx_product_key": "ABCDEFGHIJ"}
    psk_ok = {"id": "python_psk", "ok": True}
    names = ["10000.mt.eu.iot.dreame.tech", "abcdefghij.ap-bangkok.iothub.tencentdevices.com"]
    old_names = ["10000.mt.eu.iot.dreame.tech"]
    dns_info = [
        {"id": "dns:10000.mt.eu.iot.dreame.tech", "ok": False, "outcome": "timeout",
         "detail": {"name": "10000.mt.eu.iot.dreame.tech", "informational": True}},
        {"id": "dns:abcdefghij.ap-bangkok.iothub.tencentdevices.com", "ok": False, "outcome": "wrong_answer",
         "detail": {"name": "abcdefghij.ap-bangkok.iothub.tencentdevices.com", "informational": True}},
    ]
    plain = [{**c, "detail": {k: v for k, v in c["detail"].items() if k != "informational"}} for c in dns_info]
    no_resolver = {"id": "dns", "ok": False, "outcome": "no_resolver", "detail": {"resolver": None}}
    no_resolver_info = {**no_resolver, "detail": {"resolver": None, "informational": True}}
    cases = [
        [{"licence": lic}, dns_info + [psk_ok], False, names, ""],  # failing DNS, informational: gate open
        [{"licence": lic}, dns_info + [psk_ok], True, names, ""],
        [{"licence": lic}, plain + [psk_ok], False, names, "A DNS check failed"],  # option off: still blocks
        [{"licence": lic}, dns_info + [psk_ok], False, old_names, "not running with the generated licence yet"],
        [{"licence": lic}, dns_info + [psk_ok], True, old_names, "Restart the add-on first (5c)"],
        [{"licence": lic}, [no_resolver_info, psk_ok], False, names, ""],  # no resolver at all: informational too
        [{"licence": lic}, [no_resolver, psk_ok], False, names, "A DNS check failed"],
    ]
    blocks, info_dns, info_psk, proven_own, proven_old, dns_count = _node(
        f"const C = {json.dumps(cases)};"
        f"this.out = [C.map(c => switchBlock(...c)),"
        f"checkInfo({json.dumps(dns_info[0])}), checkInfo({json.dumps(psk_ok)}),"
        f"restartProven({{licence: {json.dumps(lic)}}}, {json.dumps(dns_info + [psk_ok])}, {json.dumps(names)}),"
        f"restartProven({{licence: {json.dumps(lic)}}}, {json.dumps(dns_info + [psk_ok])}, {json.dumps(old_names)}),"
        f"dnsResults({json.dumps(dns_info + [psk_ok, no_resolver_info])}).length];")
    assert all((want in got) if want else got == "" for got, (_, _, _, _, want) in zip(blocks, cases)), blocks
    assert [info_dns, info_psk, proven_own, proven_old, dns_count] == [True, False, True, False, 3]


def test_recheck_is_fresh_and_restart_is_detected_by_boot_id():
    assert 'get("api/setup/preflight", fresh)' in JS and "fresh=1" in JS  # the recheck bypasses the 10 s cache
    assert "await refresh(true)" in JS and "loadChecks(true)" in JS
    assert "S.boot" in JS and "boot !== S.boot" in JS and "boot !== before" in JS  # a restart changes the boot id
    assert "restartProven(S.status, S.checks, S.names)" in JS
    assert "waitForRobot(180000)" in JS


def test_room_actions_are_on_the_page():
    # step 7: per-room vacuum / mop buttons on the setup page, the actions already set on the robot shown next to
    # each room; a click posts the mode (0 vacuum, 1 mop, 2 vacuum and mop) to the existing rooms route
    assert 'id="rooms-actions"' in HTML and 'id="btn-rooms-reload"' in HTML and 'id="rooms-msg"' in HTML
    assert 'id="rooms-note"' in HTML and "7. Room actions" in HTML and 'id="btn-rooms-request"' in HTML
    assert 'id="btn-rooms-custom" hidden' in HTML  # shown only while customized cleaning (4.26) is off
    assert 'get("api/rooms")' in JS and 'post("api/rooms/settings", {room, mode})' in JS
    assert 'get("api/rooms/areas")' in JS and 'post("api/rooms/areas", {room, area_id: areaId || null})' in JS
    assert "Home Assistant area for " in JS and "areas configured in Home Assistant" in HTML
    assert 'post("api/map/request", {})' in JS  # "Ask the robot for its map" (6/1)
    assert 'post("api/command", {set: {siid: 4, piid: 26, value: 1}})' in JS  # "Turn customized cleaning on"
    assert '"rooms-actions": onRoomAction' in JS and '"btn-rooms-reload": reloadRooms' in JS
    assert '"btn-rooms-request": requestRooms' in JS and '"btn-rooms-custom": turnCustomOn' in JS
    out = _node('this.out = [actionName(0), actionName(1), actionName(2), actionName(null), actionName(5), '
                'roomSettingsText({suction: 2, water_level: 3, times: 2}), '
                'roomSettingsText({suction: 0, water: 5, times: 1}), roomSettingsText({}), ROOM_ACTIONS];')
    assert out == ["Vacuum", "Mop", "Vacuum and mop", None, None, "suction Turbo, water High, 2 passes",
                   "suction Quiet, water level 5, 1 pass", "", [[0, "Vacuum"], [1, "Mop"], [2, "Vacuum and mop"]]]


def test_hub_setting_is_on_the_page():
    # the built-in hub (needed for the PSK self-test and the licence switch) can be turned on in step 2
    assert 'id="in-hub"' in HTML and '["hub", "in-hub"]' in JS and "SELECTS = new Set([\"dns\", \"hub\"])" in JS
    out = _node('this.out = [settingValue("hub", {hub: true}), settingValue("hub", {hub: false}), '
                'settingValue("hub", null), settingValue("dns", {dns: "on"}), settingValue("dns", {}), '
                'SELECTS.has("hub"), SELECTS.has("dns"), SELECTS.has("camera_pin")];')
    assert out == ["on", "off", "off", "on", "off", True, True, False]


def test_page_rechecks_after_restart_and_opens_the_switch_while_the_robot_is_still_offline():
    """5c/5d: the robot may not be connected yet right after the restart. The page rechecks by itself (fresh) and
    the switch gate opens once the PSK self-test and the licence DNS check passed, even while the robot check still
    fails; a later recheck (after the robot reconnected, or after a restart done outside the page) keeps it open."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed: this test drives the page's own script")
    script = Path(__file__).parent / "setup_page_flow.js"
    done = subprocess.run([node, str(script), str(UI / "setup.js")], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    out = json.loads(done.stdout)
    ready = "Ready: the robot must be connected, docked with no task open."
    assert out["loaded"] == {"text": "No DNS check for the new licence's name yet: add it (step 4), restart, run the "
                                     "checks.", "disabled": True}
    # step 7: the robot's stored actions are shown per room; clicking Vacuum for Kitchen posts mode 0 and updates
    assert out["roomsLoaded"] == {
        "note": "", "current": ["Action on the robot: Vacuum and mop", "Action on the robot: Vacuum"],
        "buttons": [["Vacuum", "Mop", "Vacuum and mop"], ["Vacuum", "Mop", "Vacuum and mop"]],
        "pressed": [["false", "false", "true"], ["true", "false", "false"]]}
    assert out["roomAction"] == {
        "posted": {"room": 3, "mode": 0}, "msg": "Kitchen: Vacuum sent.",
        "current": ["Action on the robot: Vacuum", "Action on the robot: Vacuum"],
        "pressed": [["true", "false", "false"], ["true", "false", "false"]]}
    # step 7: mapping a robot room to a Home Assistant area (the areas come from GET /api/rooms/areas)
    assert out["roomAreas"] == {"options": [["", "None (use the robot room name)"], ["kitchen", "Kitchen"],
                                            ["hall", "Hallway"]], "before": ""}
    assert out["roomArea"] == {"posted": {"room": 3, "area_id": "kitchen"},
                               "msg": "Room 3: Home Assistant area set to Kitchen.",
                               "value": "kitchen", "mapping": {"3": {"area_id": "kitchen", "name": "Kitchen"}}}
    # no live frame yet: the saved map is used and the note says so; with no map at all the note names the button
    assert out["roomsSaved"] == {
        "note": "Rooms from the saved map (no live frame yet). The robot sends its live map, with the per-room "
                "settings, while cleaning, after a map edit or when asked for its map.",
        "current": ["Action on the robot: Vacuum", "Action on the robot: Vacuum"], "msg": "Rooms read."}
    assert out["roomsNone"] == {
        "note": "No map from the robot yet: press \"Ask the robot for its map\", or start a short clean and let the "
                "robot dock, then read the rooms again.",
        "rows": 0, "msg": "No map from the robot yet."}
    assert out["roomsRequested"] == {
        "note": "", "current": ["Action on the robot: Vacuum", "Action on the robot: Vacuum"],
        "msg": "The robot sent its map. Rooms read.", "asked": True}
    # customized cleaning (4.26) off: note + button; the button posts set 4.26 = 1 through api/command
    assert out["roomsCustomOff"] == {
        "note": "Customised cleaning (4.26) is off on the robot: a change is refused. Turn it on with the button "
                "below (or the Customized Cleaning switch in Home Assistant, or in the vendor app), then read the "
                "rooms again.", "buttonHidden": False, "rows": 2}
    assert out["roomsCustomOn"] == {
        "command": {"set": {"siid": 4, "piid": 26, "value": 1}}, "note": "", "buttonHidden": True,
        "msg": "Customized cleaning is on."}
    # step 2 has the built-in hub switch: selecting on posts hub: true (a bool, not "on"), and the page shows it
    assert out["hubSaved"] == {"posted": {"hub": True}, "hint": "Set on this page.", "bannerHidden": False,
                               "select": "on"}
    assert out["generated"] == {"text": "Restart the add-on first (5c), then run the checks.", "disabled": True,
                                "restartPending": True, "bannerHidden": False}
    assert out["afterRestart"]["robotOk"] is False and out["afterRestart"]["disabled"] is False
    assert out["afterRestart"]["text"] == ready and out["afterRestart"]["boot"] == "boot-2"
    assert out["afterRestart"]["restartPending"] is False and out["afterRestart"]["freshCalls"] >= 1
    assert out["recheck"] == {"text": ready, "disabled": False, "freshRequested": True}
    assert out["externalRestart"] == {"text": ready, "disabled": False, "restartPending": False, "bannerHidden": True}
    # dns_check_informational: the failing DNS checks show INFO, are not counted, and the gate stays open
    assert out["infoDns"] == {"text": ready, "disabled": False, "badges": ["INFO", "INFO", "PASS", "PASS"],
                              "summary": "2 of 2 checks pass. 2 DNS checks are for information only "
                                         "(dns_check_informational) and not counted."}
    assert out["switchPosted"] is True


# ---------------------------------------------------------------- recipes

def test_recipes_use_only_the_names_given(tmp_path):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed: recipe test needs it to run the page's own functions")
    names = ["robot-mqtt.example.test", "sdk.video.example.test"]  # RFC 2606 placeholders
    ip = "192.0.2.10"  # RFC 5737
    script = tmp_path / "run.js"
    script.write_text(
        "const vm = require('vm'); const fs = require('fs');\n"
        "const ctx = {}; vm.createContext(ctx);\n"
        f"vm.runInContext(fs.readFileSync({json.dumps(str(UI / 'setup.js'))}, 'utf8') + "
        f"';this.out = [recipes({json.dumps(names)}, {json.dumps(ip)}), recipes([], {json.dumps(ip)}), "
        f"recipes({json.dumps(names)}, \"not-an-ip\"), recipes({json.dumps(names + ['bad name;rm'])}, "
        f"{json.dumps(ip)})];', ctx);\n"
        "process.stdout.write(JSON.stringify(ctx.out));\n")
    done = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    full, empty, bad_ip, bad_name = json.loads(done.stdout)
    assert len(full) >= 7  # D3: AdGuard Home, Pi-hole, dnsmasq/OpenWrt, UniFi, OPNsense/pfSense, MikroTik, Technitium
    for r in full:
        assert r["title"] and all(n in r["text"] for n in names) and ip in r["text"]
        hosts = set(re.findall(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", r["text"]))
        # nothing but the names given (a host override splits one into host and domain)
        assert all(any(n == h or n.endswith("." + h) for n in names) for h in hosts), r["title"]
        assert re.findall(r"\d+\.\d+\.\d+\.\d+", r["text"]) and set(re.findall(r"\d+\.\d+\.\d+\.\d+", r["text"])) == {ip}
    assert empty == [] and bad_ip == []  # no names, or an address that is not IPv4: no recipe at all
    assert bad_name == full  # a name that is not a DNS name is left out


def test_recipes_give_an_overridden_name_its_own_address():
    names = ["robot-mqtt.example.test", "api.example.test"]
    ip, other = "192.0.2.10", "198.51.100.5"
    ov = json.dumps({names[1]: other})
    full, api_only, bad = _node(
        f";this.out = [recipes({json.dumps(names)}, {json.dumps(ip)}, {ov}), recipes({json.dumps(names[1:])}, "
        f"{json.dumps(ip)}, {ov}), recipes({json.dumps(names)}, {json.dumps(ip)}, {{{json.dumps(names[1])}: 'not-an-ip'}})];")
    assert len(full) == len(api_only) >= 7
    for r in full:
        assert r["text"].count(ip) == 1 and r["text"].count(other) == 1, r["title"]
    for r in api_only:
        assert other in r["text"] and ip not in r["text"], r["title"]
    assert all(names[1] not in r["text"] for r in bad)  # an override that is not IPv4: the name is left out


# ---------------------------------------------------------------- the page provider

def test_provider_shape():
    p = page.SetupPage()
    assert p.poll == () and p.commands == {} and p.send_commands == {}
    assert p.configs(None) == () and p.states(None) == {}
    assert set(p.routes) == {("GET", "/"), ("GET", "/setup"), ("GET", "/setup.css"), ("GET", "/setup.js"),
                             ("GET", "/logo.png"), ("GET", "/icon.png")}
    assert {cls for _, cls in p.routes.values()} == {"ingress"}


def test_served_under_the_ingress_prefix_to_ingress_only(monkeypatch):
    async def go():
        server = await web.serve("127.0.0.1", 0, lambda: {}, ctx=SimpleNamespace(providers=[page.SetupPage()]))
        port = server.sockets[0].getsockname()[1]
        try:
            denied = await http_request(port, "GET", "/api/hassio_ingress/tok/setup.js", tls=False)
            monkeypatch.setattr(web, "INGRESS_PEERS", {"127.0.0.1"})  # the test client stands in for the proxy
            got = {p: await http_request(port, "GET", "/api/hassio_ingress/tok" + p, tls=False)
                   for p in ("/", "/setup", "/setup.css", "/setup.js", "/logo.png", "/icon.png")}
            post = await http_request(port, "POST", "/api/hassio_ingress/tok/setup.js", b"{}",
                                      {"Content-Type": "application/json"}, tls=False)
        finally:
            await httpd.stop(server)
        return denied, got, post
    denied, got, post = asyncio.run(go())
    assert denied[0] == 403
    assert got["/"][2] == got["/setup"][2] == HTML.encode()
    assert got["/setup.css"][2] == CSS.encode() and got["/setup.js"][2] == JS.encode()
    assert got["/logo.png"][2] == (UI / "logo.png").read_bytes() and got["/logo.png"][2][:8] == b"\x89PNG\r\n\x1a\n"
    assert got["/icon.png"][2] == (UI / "icon.png").read_bytes() and got["/icon.png"][2][:8] == b"\x89PNG\r\n\x1a\n"
    types = {p: r[1]["content-type"] for p, r in got.items()}
    assert types == {"/": "text/html; charset=utf-8", "/setup": "text/html; charset=utf-8",
                     "/setup.css": "text/css; charset=utf-8", "/setup.js": "text/javascript; charset=utf-8",
                     "/logo.png": "image/png", "/icon.png": "image/png"}
    for _, headers, _ in got.values():
        assert headers["cache-control"] == "no-store" and headers["x-content-type-options"] == "nosniff"
        assert "default-src 'self'" in headers["content-security-policy"]
    assert post[0] == 405


# ---------------------------------------------------------------- camera PIN (PLAN3 slice D)

def test_pin_text_and_gate():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed: the PIN test needs it to run the page's own functions")
    cases = {
        "none": None, "running": {"wired": True, "pin_state": None, "pin_pending": False},
        "wrong": {"wired": True, "pin_state": {"code": 1, "fail": 2}, "pin_pending": True},
        "locked": {"wired": True, "pin_state": {"code": 3, "fail": 5}},
    }
    ok = {"wired": True, "pin_change": True, "pin_change_blocked": None, "pin_state": None}
    gates = [[ok, "1357", "1357", True], [ok, "1357", "1358", True], [ok, "135", "135", True],
             [ok, "1357", "1357", False], [{**ok, "pin_change": False}, "1357", "1357", True],
             [{**ok, "pin_change_blocked": "why"}, "1357", "1357", True],
             [{**ok, "pin_state": {"code": 1, "fail": 1}}, "1357", "1357", True]]
    code = (f"const C = {json.dumps(cases)}; const G = {json.dumps(gates)};"
            "this.out = [Object.fromEntries(Object.entries(C).map(([k, v]) => [k, pinText(v)])),"
            "G.map(g => pinBlock(...g))];")
    script = f"const vm = require('vm'); const fs = require('fs'); const ctx = {{}}; vm.createContext(ctx);\n" \
             f"vm.runInContext(fs.readFileSync({json.dumps(str(UI / 'setup.js'))}, 'utf8') + {json.dumps(code)}, ctx);\n" \
             "process.stdout.write(JSON.stringify(ctx.out));\n"
    done = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    texts, blocks = json.loads(done.stdout)
    assert "not available" in texts["none"] and texts["running"] == "PIN checks are running."
    assert "rejected" in texts["wrong"] and "Tries left before the lock: 3." in texts["wrong"]
    assert "not settled" in texts["wrong"]
    assert "locked" in texts["locked"] and "Tries left before the lock: 0." in texts["locked"]
    assert blocks[0] == "" and all(blocks[1:])
    assert blocks[5] == "why"


def test_pin_change_sends_the_flag_and_both_pins():
    assert re.search(r'post\("api/setup/camera/pin",\s*{new_pin: a, new_pin_again: b, stored_in_password_manager:',
                     JS)
    assert 'type="password"' in HTML.split('id="h-camera"')[1]  # the new PIN is never shown


# ---------------------------------------------------------------- camera PIN removal and first set

def _node(code):
    """The value `code` leaves in this.out, run after the page's own script."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node not installed: this test needs it to run the page's own functions")
    script = f"const vm = require('vm'); const fs = require('fs'); const ctx = {{}}; vm.createContext(ctx);\n" \
             f"vm.runInContext(fs.readFileSync({json.dumps(str(UI / 'setup.js'))}, 'utf8') + {json.dumps(code)}, ctx);\n" \
             "process.stdout.write(JSON.stringify(ctx.out));\n"
    done = subprocess.run([node, "-e", script], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_remove_section_is_shown_only_with_the_option():
    assert '<div id="pin-remove" hidden>' in HTML
    assert '$("pin-remove").hidden = !(cam && cam.wired && cam.pin_remove);' in JS
    assert '$("btn-pin-arm").disabled = !(cam && cam.wired && cam.pin_remove && cam.no_pin);' in JS  # on: no PIN only
    section = HTML.split('id="pin-remove"')[1]
    assert section.count('type="password"') == 2 and "not been run on a robot" in section  # the PIN is never shown
    for button in ("btn-pin-read", "btn-pin-remove", "btn-pin-arm", "btn-pin-disarm", "btn-pin-set"):
        assert f'id="{button}"' in section
    assert all(f'id="{b}" disabled' in section for b in ("btn-pin-remove", "btn-pin-arm", "btn-pin-disarm",
                                                         "btn-pin-set"))


def test_remove_needs_the_typed_word_and_the_box():
    assert "Type REMOVE to confirm" in HTML and "deletes its" in HTML.split('id="in-pin-remove-ack"')[1][:200]
    assert re.search(r'post\("api/setup/camera/pin_remove",\s*{confirm: typed, video_off_and_pictures_deleted: ack}', JS)
    assert re.search(r'post\("api/setup/camera/pin_set",\s*{new_pin: a, new_pin_again: b, stored_in_password_manager:',
                     JS)
    assert 'post("api/setup/camera/pin_arm", {armed})' in JS and 'post("api/setup/camera/pin_state", {})' in JS


def test_remove_texts_and_gates():
    ok = {"wired": True, "pin_remove": True, "pin_remove_blocked": None, "pin_set_blocked": None, "pin_state": None}
    removes = [[ok, "REMOVE", True], [ok, "REMOVE", False], [ok, "remove", True], [ok, "", True],
               [{**ok, "pin_remove": False}, "REMOVE", True], [{**ok, "pin_remove_blocked": "why"}, "REMOVE", True],
               [{**ok, "pin_state": {"code": 1, "fail": 1}}, "REMOVE", True],
               [{**ok, "pin_pending": True}, "REMOVE", True], [None, "REMOVE", True]]
    firsts = [[ok, "1357", "1357", True], [ok, "1357", "1358", True], [ok, "135", "135", True],
              [ok, "1357", "1357", False], [{**ok, "pin_remove": False}, "1357", "1357", True],
              [{**ok, "pin_set_blocked": "why"}, "1357", "1357", True],
              [{**ok, "pin_state": {"code": 3, "fail": 5}}, "1357", "1357", True]]
    cams = {"yes": {"wired": True, "no_pin": "yes", "pin_state": None},
            "pending": {"wired": True, "no_pin": "pending", "pin_state": None, "armed": True,
                        "reset_mode": {"value": 1, "age_s": 12}},
            "normal": {"wired": True, "no_pin": None, "pin_state": None}}
    reads = [{"value": "no_pin", "settled": "removed"}, {"value": "set", "settled": "not_removed"},
             {"value": "locked", "settled": None}, {"value": "set", "settled": "pin_set"},
             {"value": "no_pin", "settled": None, "no_pin": None}, {"value": "remembered"}]
    code = (f"const R = {json.dumps(removes)}; const F = {json.dumps(firsts)}; const C = {json.dumps(cams)};"
            f"const A = {json.dumps(reads)};"
            "const each = f => Object.fromEntries(Object.entries(C).map(([k, v]) => [k, f(v)]));"
            "this.out = [R.map(r => removeBlock(...r)), F.map(f => firstPinBlock(...f)), each(pinText),"
            "each(noPinText), A.map(accessText), ['dock', 'buttons', 'none', undefined].map(stepText)];")
    remove, first, pin, recorded, access, steps = _node(code)
    assert remove[0] == "" and all(remove[1:]) and remove[5] == "why"
    assert first[0] == "" and all(first[1:]) and first[5] == "why"
    assert "no PIN" in pin["yes"] and "unknown" in pin["pending"] and pin["normal"] == "PIN checks are running."
    assert "stopped" in pin["yes"] and "stopped" in pin["pending"]  # never "PIN checks are running"
    assert "no PIN" in recorded["yes"] and "No button state seen" in recorded["yes"]
    assert "unknown" in recorded["pending"] and "is on" in recorded["pending"] and "12 s ago" in recorded["pending"]
    assert recorded["normal"] == "Recorded here: the robot has a PIN."
    assert "no PIN" in access[0] and "took" in access[0] and "did not take" in access[1] and "locked" in access[2]
    assert "step 2" in access[3] and "nothing changed" in access[4] and "remembered" in access[5]
    assert "Dock button 3 times" in steps[0] and "3 seconds" in steps[1] and "voice prompt" in steps[1]
    assert "no step" in steps[2] and "3 seconds" in steps[2] and "Ask" in steps[3]
