# Changelog

Earlier versions, from 0.1.6 (public on 5 December 2026), are in the git history. Entries below 0.4.0 are upstream `mova-local-ha`'s history, kept as it was (their links point to the upstream repository).

## 0.6.0

- **Room actions mapped to Home Assistant areas:** setup page step 7 adds a Home Assistant area select per robot room. `GET /api/rooms/areas` lists Home Assistant's areas (`GET /api/areas` through the Supervisor, or `ha_url` and `ha_token` without the Supervisor) and the saved mapping; `POST /api/rooms/areas` `{"room": id, "area_id": "..." | null}` saves or clears one mapping in `/data/room_areas.json` (0600). A mapped room's three dashboard buttons use the area's name (`Kitchen: Vacuum`, ...) instead of the robot's room name; unmapped rooms keep the robot name. `GET /api/rooms` includes each room's `area`. Home Assistant's own entity setting "Map vacuum segments to areas" (`vacuum.clean_area`) is separate and unchanged: that maps areas for cleaning, while the step 7 mapping names the room action buttons.
- **Fix: room action "Vacuum" no longer mops when customised cleaning is on.** The robot ignores the global cleaning mode (4.23) while customised cleaning (4.26) is on. With cleanset rows the room button now sets 4.26 on, writes the room's `customeClean` mode and also sets 4.23 to the same action, so a stale 4.26 reading cannot leave the robot on another mode. Without cleanset rows it turns 4.26 off before setting 4.23 and sending the room clean (the fallback used to change 4.23 only, which the robot ignored while 4.26 was on). Logged as "customised cleaning (4.26) turned off: the room has no settings" when that happens.

## 0.5.1

- App logo: `addon/icon.png` (128 × 128, square version) and `addon/logo.png` (600 × 300 banner from the wide version) for the Home Assistant add-on store, the installed-apps list and the add-on page; the banner is also at the top of the README.
- The add-on's own pages use the logo too: the setup page shows the banner (`/logo.png`) above its title and the icon as favicon (`/icon.png`); the map page shows the icon as favicon and next to its heading (`/map-icon.png`, own path because provider routes are unique). Both page providers serve the PNGs with `Content-Type: image/png`.

## 0.5.0

- **Room action buttons for dashboards:** three Home Assistant `button` entities per visible room of the robot's map (live frame, else the saved map from upload `/9`): `button.<prefix>_room_<id>_vacuum`, `…_mop` and `…_both` ("Kitchen: Vacuum", "Kitchen: Mop", "Kitchen: Vacuum and mop"), published over MQTT discovery (`all` set). A press stores the room's action in `customeClean` (turns customised cleaning 4.26 on first when it is off; undo line in `room_edits.jsonl`) and sends the room clean (4/1 mode 18, `selects` with the room, 1 pass, cached suction and mop pad humidity); without cleanset rows in the map model it sets the global cleaning mode (4.23 bits 0-1) instead and then sends the room clean.
- Provider seam: optional `commands_for(ctx)` for command topics that follow the robot's runtime state; discovery adds `command_topic` from it and subscribes the topics of entities that appear after it connected (SUBSCRIBE packet ids from 4 on; handlers of topics that went away are dropped).
- `docs/ENTITIES.md` §5.11, `provider.py` docstring and the add-on README describe the room buttons.

## 0.4.7

- Step 7 of the setup page shows a "Turn customized cleaning on" button while customised cleaning (4.26) is off on the robot. It posts `{"set": {"siid": 4, "piid": 26, "value": 1}}` to the guarded `POST /api/command` route, waits for `/api/rooms` to report `customized_cleaning: true` (the add-on re-reads a written property 2 s later) and shows the result; the note names the button, the "Customized Cleaning" switch in Home Assistant and the vendor app.

## 0.4.6

- Room actions (setup page step 7) and `GET /api/rooms` no longer need a live map frame: when `ctx.map` has none yet, the selected saved map of upload `/9` is used. The answer carries `"source": "live" | "saved" | null`; rooms, order, floor material and hidden flags come from the saved map, and the per-room settings (action/mode, suction, water, passes) too when its tail carries `cleanset`. A write with only the saved map works when it has `cleanset` rows and is refused 409 otherwise, as before.
- Step 7 has a new button "Ask the robot for its map": it posts `{}` to the add-on's existing `POST /api/map/request` (6/1, docked too), whose reply I-frame becomes the live map with the per-room settings, then re-reads the rooms. The notes say when rooms come from the saved map and what to do when the robot sends no frame.
- The map editor's Rooms section uses the same `/api/rooms` route, so it gets the saved-map fallback too.

## 0.4.5

- Setup page step 7, "Room actions (vacuum / mop per room)": lists the rooms of the live map with the action already stored on the robot for each room (Vacuum, Mop, Vacuum and mop) and the other values set for it (suction, water, passes). Per room there are three buttons (Vacuum, Mop, Vacuum and mop); the current action is marked (`aria-pressed`). A click posts `{room, mode}` to the existing `POST /api/rooms/settings` route (map edit 6/2, `customeClean`), then re-reads `GET /api/rooms` and shows the stored value; refusals (customised cleaning off, no live map, robot refused) are shown in the page. "Read the rooms again" reloads the list.
- No new server route: the setup page calls the rooms provider routes (peer class "ha", which includes the ingress proxy).

## 0.4.4

- New add-on option `dns_check_informational` (bool, default `false`; add-on options only, no setup-page switch) for Home Assistant on another subnet with a different DNS setup than the robot's network. When on, the pre-flight DNS checks stay in step 1 for information only: each DNS result carries `detail.informational: true`, the page shows them with an INFO badge, leaves them out of the pass summary, and the 5d licence switch gate ignores failing DNS checks. The restart proof then uses the `dns_names` of the preflight answer (the running add-on's names) instead of the DNS check details, so it also works when there is no resolver at all (`dns` / `no_resolver`).
- `preflight.Context.dns_informational` (from `run_preflight`), `GET /api/setup/preflight` unchanged in shape.

## 0.4.3

- The built-in real-time video hub can now be turned on from the setup page itself: step 2 has a "Built-in real-time video hub" switch (`hub`), stored in `setup.json` like `dns`, `advertise_host` and the camera PIN. Save, restart (banner or 5c), and the hub starts with the generated licence: step 1 then lists `python_psk` and `video`, and 5d opens once the PSK self-test passes. A `hub: true` in the add-on options still wins and locks the field on the page.
- `POST /api/setup/settings` accepts `hub: true | false`; `GET /api/setup/status` reports `settings.hub` and its source. The 5d gate message for a hub that is off names the switch in step 2.

## 0.4.2

- The 5d gate no longer says "The PSK self-test has not passed (see step 1)" when there is no `python_psk` check at all. That happens when the built-in hub is off (option `hub: false`, the default): the hub runs the PSK self-test, so without it step 1 lists neither `python_psk` nor `video`. The gate now says so and names the fix (turn on `hub`, restart). When the PSK check failed, its own message (for example "the right key was refused") is shown with the gate text.
- 5d text and the add-on README say that steps 5a to 5e need `hub` on.

## 0.4.1

The setup page's licence switch (step 5d) now opens after a recheck instead of depending on the automatic post-restart check run:

- After the restart at 5c the robot may not be reconnected yet, so the automatic check run can fail the robot (connect) check. The page now rechecks by itself until the robot is connected again (up to 3 min, like "Watch for the robot"), and "Run the checks again" always runs fresh checks (`GET /api/setup/preflight?fresh=1`, bypassing the 10 s cache).
- The 5d gate opens as soon as a recheck shows the PSK self-test and the DNS checks for the generated licence passed. A failing robot connect check (or the video check) no longer keeps it closed. A restart the page did not see (restarted from Home Assistant, or faster than the 3 s probe) is recognised by the new per-start `boot` id in `/api/setup/status` and by the licence's DNS check in the preflight results, so the "Restart needed" banner clears and the switch becomes active.
- 5c and 5d explain the recheck and when the switch opens.

## 0.4.0 (Pipe Dreame)

Pipe Dreame is a fork of [JustAnotherPU/mova-local-ha](https://github.com/JustAnotherPU/mova-local-ha) at 0.3.20, rebuilt with Dreame robot vacuums as the default target. The protocol code is upstream's; MOVA robots remain supported through the `mova` vendor option.

- **Dreame defaults:** `vendor: dreame`, `broker_port: 19973`, `device_model: dreame.vacuum.r2449a`, `device_name: Dreame X40 Ultra`. The add-on `config.yaml`, `pipe_dreame/config.py` and the pre-flight check defaults agree.
- **New name everywhere:** the add-on is "Pipe Dreame" (slug `pipe_dreame`), the Python package is `pipe_dreame`, the MQTT base topic and unique id prefix are `pipe_dreame` (unique ids `pipe_dreame_<DID>_<suffix>`), the standalone-Docker flag is `PIPE_DREAME_STANDALONE`, and the hub client token and gateway fallback are `pipe-dreame`. An existing `mova_local` install's retained discovery topics are not touched.
- **Paths:** default `photo_export_dir` is `/media/dreame/photos`; voice packs are read from `/share/dreame-voices`; the add-on's TLS files are expected under `/ssl/pipe_dreame/` in the docs.
- **Docker:** `docker/options.example.json` is now the Dreame example; the MOVA example moved to `docker/options.mova.example.json`. `docker/compose.yaml` uses the service, image and container name `pipe-dreame`.
- **Dashboard card:** `card/mova-glass-card.js` is now `card/pipe-dreame-card.js` (element `pipe-dreame-card`, class `PipeDreameCard`), with `dreame_x40_ultra` / `camera.dreame_x40_ultra_realtime` as stub defaults. The Home Assistant package is `docs/ha/pipe_dreame_drive_audio.yaml` with `rest_command.pipe_dreame_listen` and `rest_command.pipe_dreame_talk`. The station picture is still MOVA's product picture (not MIT) and can be replaced by your own `station.png`.
- **Documentation:** README, add-on README, `docs/DOCKER.md`, `docs/RULES.md`, `docs/PROTOCOL.md`, `docs/PHOTOS.md`, `docs/MULTI-ROBOT.md` and `docs/TESTED.md` now describe Dreame as the default and MOVA as the option. Upstream issue and pull-request links are kept for the Dreame model reports. The upstream screenshots under `docs/media/` (MOVA V50 Ultra dashboard clips) were removed from the README and the repository; they remain in the upstream repository.
- **Version:** 0.4.0 (first Pipe Dreame release; upstream's last version was 0.3.20).

## 0.3.20

After a licence switch or rollback, the setup page now reads back the licence the robot runs and says when the robot kept its old one. Some models accept the switch without an error and stay on `ali`, so their real-time video cannot start: the P10 Pro Ultra ([#23](https://github.com/JustAnotherPU/mova-local-ha/issues/23)) and the US X50 ([#2](https://github.com/JustAnotherPU/mova-local-ha/issues/2)). The page used to show the new licence as active anyway.

## 0.3.19

All viewers of the real-time video now share one connection to the robot. Home Assistant often opens the stream twice, and each request used to start its own. A viewer who arrives late usually gets a picture within a second, and a slow viewer is dropped without holding up the others. On a MOVA V50, 5 of 5 pairs of viewers and a group of three shared one stream. Thanks to @TheEvilCoder42, with the fan-out by @dominikprucha ([PR #27](https://github.com/JustAnotherPU/mova-local-ha/pull/27)).

## 0.3.18

In the first minutes after an add-on restart, live video now says why it does not start: the robot's video service has not registered with the add-on yet. 0.3.17 already named the case where the robot's video service drops while the add-on runs.

`dns_check_resolver` refuses loopback, broadcast, multicast and link-local addresses, which the robot cannot ask.

## 0.3.17

Real-time video now works on Dreame robots that never report a video address, such as the X50 Ultra: the add-on takes the address from the robot's own STUN traffic. Thanks to @AlgMi ([PR #13](https://github.com/JustAnotherPU/mova-local-ha/pull/13)). The setup check uses the same address, so its video step no longer fails on these robots ([#20](https://github.com/JustAnotherPU/mova-local-ha/issues/20)).

Live video starts as soon as the robot answers. The robot never answers a request sent before its video service is up, so about 3 starts in 10 used to show no picture on a MOVA V50. The add-on now asks again until the robot streams, and frees the robot's video connection when the viewer leaves. On the V50, 30 of 30 starts streamed once its video service was up, the first frame after 1.3 to 6.6 s. Thanks to @singed421 ([PR #19](https://github.com/JustAnotherPU/mova-local-ha/pull/19)). Two follow-ups from its review: a robot that answers in time but sends its first frame up to 3 s later is no longer cut off, and a start never runs past Home Assistant's 30 s.

After an add-on restart the robot reconnects its Wi-Fi, and its video service answers nowhere until it reports a new address, a minute or two later. Live video started in that window used to fail as if Do Not Disturb were on. The add-on now says the video service is reconnecting, retries within the start time, and logs when the robot's video service leaves and comes back. VIDEO.md and the README explain the delay.

The hub can run behind a port forward: STUN and the gateway bind `bind_host`, and the new option `hub_gateway_port` sets where the gateway listens. Thanks to @TheEvilCoder42 ([PR #18](https://github.com/JustAnotherPU/mova-local-ha/pull/18)).

Robots without a cleaning route get a Mopping Type select ([PR #25](https://github.com/JustAnotherPU/mova-local-ha/pull/25)), and `vacuum.clean_area` now lists the saved map's rooms ([PR #26](https://github.com/JustAnotherPU/mova-local-ha/pull/26)). Thanks to @michalg- for both.

On the V50 Ultra the Route select offers `intensive` and `deep` as well as `quick` and `standard`, in every cleaning mode, as the vendor app does. Other models keep the two routes until someone confirms the same there ([#29](https://github.com/JustAnotherPU/mova-local-ha/issues/29)).

New option `dns_check_resolver`: the DNS server the setup check asks. Set it when AdGuard Home or Pi-hole runs on another host than the router. Empty keeps the default gateway ([#17](https://github.com/JustAnotherPU/mova-local-ha/issues/17)).

With `hub_gateway: on`, the log now says whether the hub sent the robot its gateway setting and, if not, why. At `log_level: debug` it also lists the topics the robot's video SDK subscribes and publishes to, with the robot's ids masked ([#30](https://github.com/JustAnotherPU/mova-local-ha/issues/30)).

The photo export says which robot value it is waiting for, in `/api/state` (`photo_export.waiting_for`) and once in the log ([#21](https://github.com/JustAnotherPU/mova-local-ha/issues/21)).

## 0.3.16

A camera that was never activated in the vendor app can get a first PIN on the setup page without editing `setup.json`. Reading the PIN state now records that the robot has no PIN when it answers `no_pin` and the add-on has no PIN of its own. As two users found, the robot takes a first PIN only after the button step: switch the button reset on, press Dock 3 times, wait for the voice prompt, then set the PIN. Once the robot takes the PIN, the add-on switches the button reset off again. Reported in [#15](https://github.com/JustAnotherPU/mova-local-ha/issues/15) and [#2](https://github.com/JustAnotherPU/mova-local-ha/issues/2).

When the licence backup refuses the robot's reply, the error now names the check that failed (for example `R4: deviceSecret is not strict base64 of at least 16 bytes`), never a value from the licence. Reported in #15.

## 0.3.15

The near-live playlist no longer serves old clips. When the robot stops recording (for example after a reboot, before its camera is ready again), the add-on used to keep answering the playlist with the last clips it had, so the camera showed an old picture as live. It now drops them, and the camera shows an error until new clips come in. Reported in [#14](https://github.com/JustAnotherPU/mova-local-ha/issues/14).

## 0.3.14

New option `hub_gateway`: the hub answers the robot's Tencent gateway calls itself, so a robot that won't start video without `ap-singapore.gateway.iotvideo.tencentcs.com` (the Dreame X50 Ultra EU, [PR #13](https://github.com/JustAnotherPU/mova-local-ha/pull/13)) no longer needs internet access for it. The hub switches the robot's video SDK to its plain-HTTP gateway mode over MQTT and answers on port 80. `reset` switches it back before you return the robot to the vendor cloud. Off by default; the V50 doesn't need it. The robot saves the setting, so set `reset` (or `off`) and let it connect once before you uninstall, change the hub's IP or go back to the cloud. Run on a MOVA V50: with `on` the robot took the setting and real-time video played, and `off` then put it back on the Tencent gateway. Also run against the V50's video SDK in an emulator. Not yet run on an X50 ([docs/VIDEO.md §5.8](docs/VIDEO.md)).

## 0.3.13

Plain Docker without the Supervisor ([docs/DOCKER.md](docs/DOCKER.md)): a `Dockerfile` at the repository root, `docker/compose.yaml` and example options for MOVA and Dreame. Without the Supervisor's token, the page no longer trusts `172.30.32.x`: on a plain Docker host those addresses can belong to any container. The Docker image sets `PIPE_DREAME_STANDALONE=1`, which opens the setup page to loopback, and then only for requests that name a loopback host and come from the page itself (no DNS rebinding, no cross-site requests). A missing token alone never opens it. New option `entity_id_check` (default on) to publish entities where Home Assistant can't be asked first. When a Dreame robot does not connect, the robot check now names port 19973 if `broker_port` is set to something else. Thanks to the users who ran Dreame robots on pipe-dreame and wrote down what they needed.

Without the Supervisor, two new options give the add-on Home Assistant's API: `ha_url` (a loopback address such as `http://127.0.0.1:8123`) and `ha_token` (a long-lived access token). With them the entity id check, the time zone sync, say and the assistant work in plain Docker too ([#11](https://github.com/JustAnotherPU/mova-local-ha/issues/11)). The add-on ignores both under the Supervisor.

Robots with more maintenance counters get their own percent and hours sensors for them: the fluffing roller, the roller mop filter, the onboard dirty water tank, track cleaning and the other parts the station table knows. Each appears once the robot has counted it above zero, so a counter the model doesn't keep stays hidden ([#12](https://github.com/JustAnotherPU/mova-local-ha/issues/12)).

Each entity's attributes now go out before its state. A state trigger in Home Assistant used to see the previous attributes, for example `current_room` changing to Kitchen while `room_name` still said Corridor ([#12](https://github.com/JustAnotherPU/mova-local-ha/issues/12)).

The add-on now logs the key names (never the values) of each new kind of live map frame, to find out why `completed_segments` stays empty on some robots ([#12](https://github.com/JustAnotherPU/mova-local-ha/issues/12)).

With several saved maps, the map camera, the room list and the current room now follow the map the robot is on (`curr_id`), not the first map in its upload. A robot whose first saved map was another floor showed that floor and its rooms during every clean ([#10](https://github.com/JustAnotherPU/mova-local-ha/issues/10), found and traced by PTDXL). Live frames passed to the Tasshack integration now carry the current map's id too.

Mop Temperature is now unavailable on robots that never send its value, instead of showing unknown ([#3](https://github.com/JustAnotherPU/mova-local-ha/issues/3)).

Several robots on one add-on: option `extra_robots` ([#4](https://github.com/JustAnotherPU/mova-local-ha/pull/4), [docs/MULTI-ROBOT.md](docs/MULTI-ROBOT.md)). Every robot of a region dials the same cloud name and port, so a second add-on or a second DNS answer can't serve a second robot; the add-on now keeps one robot per DID behind its one MQTT and upload port. Each extra robot gets its own entities (from its `device_name`), its own data folder (`/data/robots/<name>/`) and its own photo folder. The hub, the album export, speech and the add-on's pages stay with the first robot. With `extra_robots` empty nothing changes.

Run on two V50 Ultra Complete robots (`mova.vacuum.r2582c`, firmware 4.3.9) on one add-on: both connected, each robot's entities, map and commands stayed its own, and the first robot behaved as on 0.3.12.

With `extra_robots` set, the first robot needs `device_ip` too, and two robots on one address in different notations (`::ffff:192.168.1.5`, `192.168.1.5`) are refused. Extra robots' uploads are routed to them from the moment the upload port opens.

Two options for setups where the robot reaches the add-on through a port forward ([#5](https://github.com/JustAnotherPU/mova-local-ha/pull/5)): `bind_host` (the address the uploads, API and DNS listeners bind, usually `0.0.0.0`) and `integration_host` (the broker host Home Assistant gets, also the built-in DNS answer for the API name). Both are empty by default.

## 0.3.12

The Maintenance sensor no longer reports a part that the robot shows as 0 % and 0 h but never counts. A MOVA P10 Pro Ultra does this for the wheel ([#3](https://github.com/JustAnotherPU/mova-local-ha/issues/3)). The add-on now remembers, across restarts, which parts it has seen above 0, and leaves the others out of the alert. The part's own sensors still show what the robot sends. A part that already read 0 % and 0 h before the add-on first saw it, also when upgrading from an earlier version, stays out of the alert until it is reset.

Talk and listen in live video (0.3.10, 0.3.11) were run on the robot. Recordings from Chrome and from Safari on an iPhone played on its speaker while the video kept playing. A talk recording is now refused when its converted sound is bigger than 15 s of speech, even if its timestamps claim it is shorter ([docs/TESTED.md](docs/TESTED.md)).

## 0.3.11

Talk during live video now goes over the video's own connection to the robot. On the robot, 0.3.10's talk was not played while the video ran: the hub opened a second connection for it, and the robot seems to answer only one at a time. The hub's video client now carries the talk as well (`python -m pipe_dreame.hub.xnet live`), as the vendor's client does. Say and the assistant are unchanged. Not run on a robot yet.

## 0.3.10

Talk and listen while live video is open ([docs/EXTRAS.md §6.8](docs/EXTRAS.md)): `POST /api/listen` sends the robot's microphone into the live stream, and `POST /api/talk` plays one browser recording (15 s at most) on the robot's speaker. Both work only inside the session the open video already holds, and never start the camera. A Home Assistant package with the two `rest_command`s is in [docs/ha/pipe_dreame_drive_audio.yaml](docs/ha/pipe_dreame_drive_audio.yaml). Not run on a robot yet.

## 0.3.9

Robots whose DID is negative can connect. They log in as `device_-<digits>`, and the add-on refused them with "CONNECT refused (device client id does not match the DID)" ([#1](https://github.com/JustAnotherPU/mova-local-ha/issues/1)). The `device_id` option accepts a negative DID too.

## 0.3.8

Album export ([docs/PHOTOS.md](docs/PHOTOS.md#album-export-option-album_export)): the robot's own album (cruise photos, "Take photo" shots, pet GIFs) copied to the same folder, and a "Take photo" button.

The device album (photos the robot takes on cruises and with "take photo", and pet GIFs) can be exported: option `album_export`, see [docs/PHOTOS.md](docs/PHOTOS.md). It was run on the test robot on 08/12: two "Take photo" shots were fetched, decrypted and saved as JPEGs. The vendor app's own album route can't work locally on stock firmware (the robot sends the list and each file by HTTPS to a vendor hostname and checks that server's certificate against the public certificate authorities), so the add-on uses the local photo upload instead. The automation page is not built either: the vendor app opens it only from a debug page, or for accounts on a vendor list, so it is not a feature of this robot. The vendor app's pet monitoring cruise is the cruise schedule feature above; the robot has no separate setting for it.

## 0.3.7

Photo export ([docs/PHOTOS.md](docs/PHOTOS.md)). New obstacle and pet photos from each clean are saved to a folder under `/media`, with a "Last photo" image entity and a "Photo" event entity.

## 0.3.6

The assistant asks the speech engine for a language only when the request names one, and two read-only album calls on the debug route (the storage figure and the list request).

## 0.3.5

Mop again falls back to the map the robot sent last.

## 0.3.4

A control on the map page to select one of the saved maps. A map can only be edited or deleted while it is the selected one.

## 0.3.3

The wall editor's reset (every moved wall back where the robot drew it), and carpet settings now work while the robot is docked.

## 0.3.2

Moving walls on the map page, as the vendor app's wall editor does (the app has no separate door edit: a door moves with its wall), and camera PIN removal with a first PIN set on the setup page, behind `camera_pin_remove`.

## 0.3.0

Map page: no-go zones, no-mop zones and virtual walls, thresholds and ramps, curtains, low-lying areas, carpets, furniture, room type and floor material, per-room settings and cleaning order, merge of up to 20 rooms, and the multi-floor setting (6.7). Remapping needs multi-floor on while a saved map exists, so a new map cannot replace the saved one.

Cleaning: shortcuts (create, edit, rename, pin, run, delete; delete answers only through Home Assistant ingress, asks for the shortcut's name and saves its tasks first), schedules that run a shortcut or a CleanGenius clean, and cruise schedules (timed camera patrols through up to 20 points).

Settings and camera: extra Do Not Disturb periods, high-frequency auto-empty with its area, detergent settings, obstacle crossing mode, video prompt level, voice language from the robot's list, the robot's time zone set to Home Assistant's, video fill light (only while a viewer is open), five sounds to tease a pet, and the camera PIN change on the setup page behind the `camera_pin_change` option (off by default).
