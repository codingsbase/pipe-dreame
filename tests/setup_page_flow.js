// Drives the setup page's own script (setup.js) in a minimal fake DOM: hub switch -> generate (5b) -> restart (5c)
// -> rechecks -> switch gate (5d) -> informational DNS checks. Run by tests/test_ui_setup.py with node; prints one
// JSON object on stdout.
const fs = require("fs");
const vm = require("vm");

const JS = fs.readFileSync(process.argv[2], "utf8");

function makeElement(id) {
  return {
    id, textContent: "", hidden: false, disabled: false, value: "", checked: false, className: "", files: [],
    children: [], listeners: {}, dataset: {}, attrs: {},
    addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
    replaceChildren() { this.children = []; },
    append(...nodes) { this.children.push(...nodes); }, click() {}, remove() {},
    setAttribute(key, value) { this.attrs[key] = String(value); },
    getAttribute(key) { return this.attrs[key] ?? null; },
    closest(sel) { return sel === "button[data-room]" && this.dataset.room !== undefined ? this : null; },
  };
}

const els = new Map();
const document = {
  listeners: {},
  getElementById(id) { if (!els.has(id)) els.set(id, makeElement(id)); return els.get(id); },
  createElement() { return makeElement(""); },
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
  body: { append() {} },
};

const state = { boot: "boot-1", phase: "loaded", robotOk: true, downProbes: 0, lastSettings: null, infoDns: false,
                lastRoomSettings: null, roomsMode: "live", customizedOff: false, lastCommand: null,
                lastRoomArea: null,
                areas: [{ area_id: "kitchen", name: "Kitchen" }, { area_id: "hall", name: "Hallway" }],
                areaMapping: {},
                settings: { advertise_host: "192.0.2.10", device_ip: "", dns: "off", hub: false, camera_pin_set: true,
                            source: {} },
                rooms: [
                  { id: 3, name: "Kitchen", hidden: false, order: 1, suction: 2, water: 27, water_level: 3, times: 2,
                    mode: 2, route: 1, mop_water: 2, mop_effect: 0, mop_temp: 0, material: 2, direction: 0 },
                  { id: 4, name: "Hallway", hidden: false, order: 2, suction: 1, water: 16, water_level: 2, times: 1,
                    mode: 0, route: 1, mop_water: 2, mop_effect: 0, mop_temp: 0, material: 1, direction: 90 },
                ] };
const calls = [];
const ROBOT_DNS = { id: "dns:10000.mt.eu.iot.dreame.tech", ok: true, detail: { name: "10000.mt.eu.iot.dreame.tech" } };
const LICENCE_DNS = { id: "dns:abcdefghij.ap-bangkok.iothub.tencentdevices.com", ok: true,
                      detail: { name: "abcdefghij.ap-bangkok.iothub.tencentdevices.com" } };
const PSK = { id: "python_psk", ok: true };
const ROBOT_OK = { id: "robot", ok: true, message: "the robot is connected" };
const ROBOT_BAD = { id: "robot", ok: false, outcome: "no_connection", message: "no connection from the robot" };

// dns_names the preflight answer reports: the running add-on's names (the licence name only after the restart)
function names() {
  if (state.phase === "loaded" || state.phase === "generated") return ["10000.mt.eu.iot.dreame.tech"];
  return ["10000.mt.eu.iot.dreame.tech", "abcdefghij.ap-bangkok.iothub.tencentdevices.com"];
}

function checks() {
  if (state.phase === "loaded" || state.phase === "generated") return [ROBOT_DNS, PSK, ROBOT_OK];  // no licence DNS yet
  if (state.infoDns) {  // option dns_check_informational: failing DNS checks marked informational (INFO)
    return [{ ...ROBOT_DNS, detail: { ...ROBOT_DNS.detail, informational: true } },
            { ...LICENCE_DNS, ok: false, outcome: "wrong_answer",
              detail: { ...LICENCE_DNS.detail, informational: true } }, PSK, ROBOT_OK];
  }
  return [ROBOT_DNS, LICENCE_DNS, PSK, state.robotOk ? ROBOT_OK : ROBOT_BAD];
}

const statusBody = () => ({ ok: true, boot: state.boot,
  licence: { backup: true, backup_fields: ["vendor"], backup_vendor: "ali", generated: true,
             tx_product_key: "ABCDEFGHIJ", from_options: false, active: null, robot_vendor: null, taken: null,
             download_pending: false },
  settings: state.settings,
  certificate: { set: true, source: "setup" },
  camera: { wired: true, pin_state: null, pin_pending: false, pin_change: false, pin_remove: false } });

let virtual = 1000000;  // fake clock: timers advance it at once, so the page's waits finish instantly
async function fetchMock(path, opts) {
  calls.push((opts.method || "GET") + " " + path);
  const ok = (data) => ({ status: 200, ok: true, json: async () => data });
  if (path === "api/setup/status") {
    if (state.downProbes > 0) { state.downProbes -= 1; throw new Error("connection refused"); }
    return ok(statusBody());
  }
  if (path.startsWith("api/setup/preflight")) return ok({ ok: true, checks: checks(), dns_names: names(), dns_overrides: {} });
  if (path === "api/setup/settings") {
    state.lastSettings = JSON.parse(opts.body);
    Object.assign(state.settings, state.lastSettings);
    for (const key of Object.keys(state.lastSettings)) state.settings.source[key] = "setup";
    return ok({ ok: true, stored: Object.keys(state.lastSettings), restart: true });
  }
  if (path === "api/setup/restart") {
    state.phase = "restarted"; state.robotOk = false; state.boot = "boot-2"; state.downProbes = 1;
    return ok({ ok: true, restarting: true });
  }
  if (path === "api/setup/licence/generate") { state.phase = "generated"; return ok({ ok: true, tx_product_key: "ABCDEFGHIJ", restart: true }); }
  if (path === "api/setup/licence/switch") return ok({ ok: true, sent: true, taken: true, robot_vendor: "tx" });
  if (path === "api/rooms") {
    const custom = !state.customizedOff;
    if (state.roomsMode === "none") {
      return ok({ map: false, source: null, pending: [], customized_cleaning: custom, order_form: null, order: [],
                  rooms: [], unpinned: [] });
    }
    return ok({ map: true, source: state.roomsMode, pending: [], customized_cleaning: custom,
                order_form: "cleanOrder", order: [3, 4], rooms: state.rooms, unpinned: [] });
  }
  if (path === "api/rooms/areas") {
    if (opts.method === "POST") {
      state.lastRoomArea = JSON.parse(opts.body);
      if (state.lastRoomArea.area_id) {
        const area = state.areas.find(a => a.area_id === state.lastRoomArea.area_id);
        state.areaMapping[String(state.lastRoomArea.room)] = area;
        return ok({ ok: true, room: state.lastRoomArea.room, area, mapping: state.areaMapping });
      }
      delete state.areaMapping[String(state.lastRoomArea.room)];
      return ok({ ok: true, room: state.lastRoomArea.room, area: null, mapping: state.areaMapping });
    }
    return ok({ ok: true, areas: state.areas, mapping: state.areaMapping });
  }
  if (path === "api/command") {
    state.lastCommand = JSON.parse(opts.body);
    const set = state.lastCommand && state.lastCommand.set;
    if (set && set.siid === 4 && set.piid === 26 && set.value === 1) state.customizedOff = false;
    return ok({ ok: true, result: [{ siid: 4, piid: 26, code: 0 }] });
  }
  if (path === "api/map/request") {
    state.roomsMode = "live";  // the robot's reply frame becomes the live map
    return ok({ ok: true, map_id: 3, frame_id: 7 });
  }
  if (path === "api/rooms/settings") {
    state.lastRoomSettings = JSON.parse(opts.body);
    const r = state.rooms.find(x => x.id === state.lastRoomSettings.room);
    if (r && Number.isInteger(state.lastRoomSettings.mode)) r.mode = state.lastRoomSettings.mode;
    return ok({ ok: true, sent: { customeClean: [] } });
  }
  return { status: 404, ok: false, json: async () => ({ ok: false, error: "not found" }) };
}

const ctx = {
  document, console, fetch: fetchMock, Date: { now: () => virtual },
  URL: { createObjectURL: () => "blob:x", revokeObjectURL() {} },
  setTimeout(fn, ms) { virtual += ms || 0; fn(); return 0; },
  Promise, JSON, Math, String, Number, Array, Object, Boolean, Error,
};
vm.createContext(ctx);
vm.runInContext(JS, ctx);

(async () => {
  await document.listeners["DOMContentLoaded"][0]();
  const el = (id) => document.getElementById(id);
  const S = (expr) => vm.runInContext(expr, ctx);
  const gate = () => { S("gate()"); return { text: el("switch-gate").textContent, disabled: el("btn-switch").disabled }; };
  el("in-switch").value = "SWITCH";
  const out = { loaded: gate() };
  // step 7: the robot's rooms with the actions already set, and the vacuum / mop buttons per room
  const roomRows = () => el("rooms-actions").children;
  const currentTexts = () => roomRows().map(li => li.children[1].textContent);
  const rowButtons = (i) => roomRows()[i].children[roomRows()[i].children.length - 1].children;
  const pressed = (i) => rowButtons(i).map(b => b.attrs["aria-pressed"]);
  out.roomsLoaded = { note: el("rooms-note").textContent, current: currentTexts(),
                      buttons: roomRows().map((li, i) => rowButtons(i).map(b => b.textContent)),
                      pressed: roomRows().map((li, i) => pressed(i)) };
  await el("rooms-actions").listeners.click[0]({ target: rowButtons(0)[0] });  // Vacuum for Kitchen (was Vacuum and mop)
  out.roomAction = { posted: state.lastRoomSettings, msg: el("rooms-msg").textContent, current: currentTexts(),
                     pressed: roomRows().map((li, i) => pressed(i)) };
  // map a robot room to a Home Assistant area (the area select in the room row)
  const areaSelect = (i) => roomRows()[i].children[roomRows()[i].children.length - 2].children[1];
  out.roomAreas = { options: areaSelect(0).children.map(o => [o.value, o.textContent]),
                    before: areaSelect(0).value };
  areaSelect(0).value = "kitchen";
  await el("rooms-actions").listeners.change[0]({ target: areaSelect(0) });
  out.roomArea = { posted: state.lastRoomArea, msg: el("rooms-msg").textContent, value: areaSelect(0).value,
                   mapping: state.areaMapping };
  // saved map only (no live frame yet), no map at all, and "Ask the robot for its map" (6/1 through api/map/request)
  state.roomsMode = "saved";
  await el("btn-rooms-reload").listeners.click[0]();
  out.roomsSaved = { note: el("rooms-note").textContent, current: currentTexts(), msg: el("rooms-msg").textContent };
  state.roomsMode = "none";
  await el("btn-rooms-reload").listeners.click[0]();
  out.roomsNone = { note: el("rooms-note").textContent, rows: roomRows().length, msg: el("rooms-msg").textContent };
  await el("btn-rooms-request").listeners.click[0]();
  out.roomsRequested = { note: el("rooms-note").textContent, current: currentTexts(),
                         msg: el("rooms-msg").textContent, asked: calls.includes("POST api/map/request") };
  // customized cleaning (4.26) off: the note and the button; the button posts set 4.26 = 1 through api/command
  state.customizedOff = true;
  await el("btn-rooms-reload").listeners.click[0]();
  out.roomsCustomOff = { note: el("rooms-note").textContent, buttonHidden: el("btn-rooms-custom").hidden,
                         rows: roomRows().length };
  await el("btn-rooms-custom").listeners.click[0]();
  out.roomsCustomOn = { command: state.lastCommand, note: el("rooms-note").textContent,
                        buttonHidden: el("btn-rooms-custom").hidden, msg: el("rooms-msg").textContent };
  // step 2: turn the built-in hub on (the licence steps need it) and save
  el("in-hub").value = "on";
  await el("btn-settings").listeners.click[0]();
  out.hubSaved = { posted: state.lastSettings, hint: el("src-hub").textContent,
                   bannerHidden: el("restart-banner").hidden, select: el("in-hub").value };
  await el("btn-generate").listeners.click[0]();
  out.generated = { ...gate(), restartPending: S("S.restartPending"), bannerHidden: el("restart-banner").hidden };
  await el("btn-restart").listeners.click[0]();
  out.afterRestart = { ...gate(), robotOk: state.robotOk, boot: S("S.boot"), restartPending: S("S.restartPending"),
                       freshCalls: calls.filter(c => c.includes("preflight?fresh=1")).length };
  state.robotOk = true;
  const before = calls.length;
  await el("btn-preflight").listeners.click[0]();
  out.recheck = { ...gate(), freshRequested: calls.slice(before).some(c => c.includes("preflight?fresh=1")) };
  // a restart done outside the page (Home Assistant's add-on page): restartPending set, boot changes, recheck
  S('S.restartPending = true; S.boot = "boot-2";');
  state.boot = "boot-3";
  await el("btn-preflight").listeners.click[0]();
  out.externalRestart = { ...gate(), restartPending: S("S.restartPending"), bannerHidden: el("restart-banner").hidden };
  // option dns_check_informational: failing DNS checks come marked informational; they show as INFO and the
  // switch gate ignores them
  state.infoDns = true;
  await el("btn-preflight").listeners.click[0]();
  out.infoDns = { ...gate(), summary: el("pf-summary").textContent,
                  badges: el("pf-list").children.map(li => li.children[0].textContent) };
  state.infoDns = false;
  const beforeSwitch = calls.length;
  await el("btn-switch").listeners.click[0]();
  out.switchPosted = calls.slice(beforeSwitch).some(c => c.startsWith("POST api/setup/licence/switch"));
  process.stdout.write(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
