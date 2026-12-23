<p align="center"><img src="logo.png" alt="Pipe Dreame logo" width="420"></p>

# Pipe Dreame (Home Assistant add-on)

Pipe Dreame stands in for the Dreame cloud on your own network. It runs the MQTT broker your robot connects to, the plain HTTP server that takes the robot's map and photo uploads, and (optional) the hub for real-time video. Home Assistant entities come over MQTT discovery. The HTTPS API for the Tasshack integration is off unless you turn `integration_api` on.

Pipe Dreame is a fork of [mova-local-ha](https://github.com/JustAnotherPU/mova-local-ha), rebuilt with Dreame robots as the default target. The protocol code is upstream's; MOVA robots still work (see `vendor` below).

## Install

1. In Home Assistant, open Settings > Add-ons > Add-on store.
2. Open the menu (three dots), choose Repositories, and add `https://github.com/codingsbase/pipe-dreame`.
3. Find Pipe Dreame in the store and install it. Home Assistant builds it on your machine, which takes a few minutes.
4. Set `device_model` and `device_name` to your robot and save the options. The defaults are for a Dreame X40 Ultra (`dreame.vacuum.r2449a`).

## What you must bring

A TLS certificate chain and private key that your robot accepts. The robot only trusts a chain that leads to the vendor's root, so a certificate authority of your own will not work. This project does not include a chain or a key and cannot supply one. Without one the add-on cannot work.

1. Put the PEM chain and the private key under `/ssl/pipe_dreame/` (for example `/ssl/pipe_dreame/chain.pem` and `/ssl/pipe_dreame/key.pem`).
2. Set `tls_cert_file` and `tls_key_file` to those paths, or give the two files on the add-on's setup page.

The add-on mounts `/ssl` read-only. Without the two files it starts in setup mode: only its page, the checks and (if on) the built-in DNS run, and nothing the robot talks to listens.

## DNS

Point these names at your Home Assistant host's IP address (`<HA_IP>`) in your local DNS, exact names only:

- `<SHARD>.mt.<REGION>.iot.dreame.tech` (robot MQTT, port 19973; Dreame robots were seen using shard `10000`)
- `<REGION>.iot.dreame.tech` (integration API, port 13267; only with `integration_api` on)
- for real-time video: the names in VIDEO.md §5.3 (the SDK's MQTT name holds your `tx_product_key` in lower case, three STUN names, one gateway name)

With `vendor: mova` the names are `<SHARD>.mt.<REGION>.iot.mova-tech.com` (robot MQTT, port 19974; shard `20000`) and `<REGION>.iot.mova-tech.com` (integration API).

Then make the robot use that DNS server (a router or DHCP setting). With `dns: on` the add-on answers these names itself on `<HA_IP>` port 53 (UDP) and refuses every other name; send only the robot, or only these names, to it. It is not a resolver for the house.

Only rewrite the names of the vendor you chose. Other Dreame devices in the house may still need the real `*.dreame.tech` cloud, and MOVA devices the real `*.mova-tech.com` cloud. To go back to the vendor cloud (firmware update, re-pairing), turn the overrides off and power-cycle the robot.

**Home Assistant on another subnet than the robot:** the pre-flight DNS checks in step 1 ask this host's resolver (or `dns_check_resolver`) and expect `advertise_host`. If Home Assistant uses a different DNS setup than the robot's network, those checks can fail even though the robot's DNS is right. Set the add-on option `dns_check_informational: true` (not on the setup page): the DNS checks then stay in step 1 marked INFO, are not counted in the pass summary, and never block the licence switch (5d). Everything else, including the recipes in step 4 and the robot check, stays as it is.

## Block the robot's internet access

Block the robot from the internet in your router. Real-time video needs this: when DNS fails, the robot falls back to built-in addresses on the internet. The block also keeps the robot away from the vendor cloud.

Block the traffic, not DNS. The robot checks that it is online by looking up and contacting well-known sites (seen here: `www.wikipedia.org`, `www.bing.com`, `www.x.com`, `time.windows.com`; other robots are reported to use `facebook.com`). Some robots that fail these checks for long enough turn their Wi-Fi off and may forget their pairing. Keep the robot's DNS server answering every name normally, apart from the vendor names pointed at Home Assistant, and only block its connections to the internet. A V50 set up this way has stayed online for almost a week with the block on. If DNS stops answering, the firmware's DNS check also falls back to public resolvers (`8.8.8.8`, `223.5.5.5`).

A Dreame r9419h was also seen asking `114.114.114.114` directly when the router was slow to answer, and using `www.google.com` as its connectivity check; a resolver that refuses or NXDOMAINs `www.google.com` can look like "no internet" to the robot. Redirect (DNAT) the robot's UDP 53 traffic to your resolver rather than blocking it, so the robot still gets answers when it falls back; see `docs/CONNECTIVITY.md` for the hosts observed.

## Options

- `advertise_host`: the IP address of your Home Assistant host (`<HA_IP>`), as the robot sees it. Empty = the host's primary address, shown on the setup page.
- `bind_host`: leave empty on Home Assistant OS. Set `0.0.0.0` when the robot reaches Home Assistant through a port forward, so `advertise_host` is not an address of this host. With the built-in hub, set this host's own address instead of `0.0.0.0` (see `hub_gateway_port` for the gateway). `0.0.0.0` opens the uploads and API ports on every interface of the host, and neither asks for a password: set `device_ip` so uploads come only from the robot, and block those ports on networks the robot is not on.
- `integration_host`: leave empty unless Home Assistant cannot reach `advertise_host`, as with a port forward that only the robot passes through. It is the broker address the Tasshack integration is given, and the address its API name resolves to; empty = `advertise_host`.
- `tls_cert_file`, `tls_key_file`: see above.
- `device_id`: the robot's DID. If you leave it empty, the add-on learns it the first time the robot connects and keeps it.
- `vendor`: the cloud the robot was paired with, `dreame` (default) or `mova`. A MOVA robot needs `broker_port` 19974, its own `device_model` and `device_name`, and the MOVA DNS names above.
- `ha_url`, `ha_token`: leave empty in the add-on. They are for plain Docker without the Supervisor ([docs/DOCKER.md](../docs/DOCKER.md)).
- `entity_id_check`: on by default. Before it publishes entity ids, the add-on asks Home Assistant whether `sensor.<device name>_state` is free. Turn it off only without the Supervisor ([docs/DOCKER.md](../docs/DOCKER.md)), and only after you checked that id yourself.

- `device_model`: default `dreame.vacuum.r2449a` (Dreame X40 Ultra). The model is in the vendor app under the robot's settings. It also picks per-model entities: on `mova.vacuum.r2582a` the Route select offers `intensive` and `deep` as well as `quick` and `standard`.
- `device_name`: default `Dreame X40 Ultra`. Home Assistant builds the entity IDs from it when the entities are first published, so set it to your model before the first start.
- `mqtt_host`, `mqtt_port`, `mqtt_username`, `mqtt_password`: Home Assistant's MQTT broker, where the entities are published. Leave `mqtt_host` empty to use the Mosquitto broker add-on: the add-on asks the Supervisor for it at start. With no broker the add-on publishes no entities.
- `hub_gateway`: `on` makes the hub answer the robot's Tencent gateway calls (port 80), for robots that won't start video without them, such as the Dreame X50 Ultra EU and X50 Master EU. The robot saves this setting. Before you uninstall the add-on, change the hub's IP or take the robot back to the vendor cloud, set `reset` (or `off`) and let the robot connect once. `off` (the default) is all the MOVA V50 needs; try `on` when real-time video on a Dreame robot does not start with `hub` on.
- `hub_gateway_port`: leave at 80, unless the robot reaches the hub through a port forward and port 80 is taken on this host: forward port 80 to this port. The add-on cannot check the forward, so it logs a reminder at every start.
- `dns_check_resolver`: leave empty if your router answers DNS. If AdGuard Home or Pi-hole on another host holds the rewrites for the robot, set its IPv4 address so the setup check asks it instead of the router.
- `dns_check_informational`: off by default. Turn it on when Home Assistant is on another subnet with a different DNS setup than the robot's network: the pre-flight DNS checks then stay in step 1 for information only (INFO badge, not counted in the pass summary) and no longer block the licence switch (5d). Only the add-on option sets it; the setup page has no switch for it.
- `hub`: run the real-time video hub inside the add-on (needs `tx_product_key`, `tx_device_name`, `tx_device_secret` and `camera_pin`). `rt_url` can then stay empty. Turn it on before the licence steps 5a to 5e: the PSK self-test (`python_psk` check in step 1) and the 5d switch need the built-in hub; with `hub` off step 1 lists no PSK or video check and the switch stays closed. You can turn it on in the add-on options here or on the setup page (step 2, "Built-in real-time video hub"); the add-on option wins when it is on. The robot sends no real-time video while Do Not Disturb is on, and after a restart of this add-on video comes back in two to six minutes.
- `map_destructive`: off by default. It turns on map merge, split, delete, restore and remapping on the map page. Each one takes a backup of the map first. Restore, merge, split, remapping (with multi-floor on) and map delete were tested on a real robot. Write down the per-room settings and the cleaning order first: they were cleared once during these tests and had to be set again.
- `camera_pin_remove`: off by default. It adds PIN removal and setting a first PIN to the setup page. Run once on a real robot. Removing the PIN stops real-time video until a PIN is set again, and the robot deletes its pictures. To set a PIN again: read the PIN state, switch the button reset on, do the step the page names on the robot itself (on the test robot: tap its Dock button three times), set the PIN, switch the button reset off, then restart the add-on. If setting a PIN fails, the way back is the vendor app through the cloud.
- `camera_pin_change`: off by default. It turns on the camera PIN change on the setup page. Leave `camera_pin` empty and save the current PIN on the setup page first: the change is refused while `camera_pin` is set. Store the new PIN in your password manager before you change it. Tested on a real robot (a change and the change back), with real-time video working after each.
- `photo_export`: off by default. Saves each new obstacle and pet photo to `photo_export_dir` with a `.json` beside it, after each task once the robot is back on the dock, and publishes the "Last photo" image and the "Photo" event (`pet` or `obstacle`). With `obstacle_photos` off it exports only photos the add-on already has. See the repository README.
- `photo_export_dir`: default `/media/dreame/photos`. To use a NAS, add it in Home Assistant under Settings > System > Storage > Add network storage with usage "Media", then point this at `/media/<share name>/...`. The first folder under `/media` must already exist (a share's mount point is never created); with the default, create `/media/dreame` once.
- `album_export`: off by default; needs `photo_export` and `album_iv`. Copies the robot's own album (cruise and "take photo" pictures, pet GIFs) to `photo_export_dir/album/<date>/` with a `.json` beside each file, and fires the "Photo" event with type `album`. Checks every 15 minutes while the robot is finished on the dock; asks the robot for nothing more while the album is empty or unchanged. Never deletes anything on the robot. Waits until one obstacle photo fetched with a password (once per firmware) has come back encrypted; stops for good (`/data/album_halted`, removed by hand) if an upload ever comes back without that encryption. Built from firmware reading only, not tested on the robot yet. See the repository README.
- `extra_robots`: empty by default. More robots on this one add-on, as a JSON list, for example `[{"device_name": "Dreame X40 Ultra upstairs", "device_ip": "192.168.1.51"}]`. Each needs its own `device_name` and `device_ip`, and the first robot needs `device_ip` set too. See [docs/MULTI-ROBOT.md](../docs/MULTI-ROBOT.md).
- `album_iv`: empty by default. The album IV, a constant of the robot's firmware, as 32 hex characters. This repository does not include it and does not say how to get it. While it is empty, the album export does nothing.

Leave the port options at their defaults.

## The add-on's pages

Open Web UI on the add-on shows the setup page. It checks the certificate, ports, DNS names, the MQTT broker, the robot and real-time video, and says what to fix. "Run the checks again" always runs fresh checks. From there, the map page shows the live map and the saved maps, and handles room names, no-go zones, cleaning order, undo, map backups and (with `map_destructive` on) the edits that replace a map. With `camera_pin_change` on, the setup page also changes the camera PIN.

Step 5 of the setup page (real-time video licence) restarts the add-on between generating and switching the licence. After the restart the page rechecks by itself and waits for the robot to reconnect (up to 3 minutes; the robot may need a moment). The Switch button (5d) opens once a recheck shows that the PSK self-test and the DNS checks for the new licence passed; it does not wait for the robot check, which can still fail while the robot is reconnecting. Pressing Switch still needs the robot connected, docked and idle.

Step 7 of the setup page (room actions) lists the rooms of the robot's map with the action already stored on the robot for each room (Vacuum, Mop, Vacuum and mop) and the other values set for it (suction, water, passes). The buttons Vacuum, Mop and Vacuum and mop set that room's action on the robot (map edit 6/2, `customeClean`); the current action is marked. It uses the same route as the map editor's Rooms section (`POST /api/rooms/settings`), needs customised cleaning on and a map from the robot: the live map when there is one (the robot sends it while cleaning, after a map edit or as the answer to "Ask the robot for its map"), else the saved map from upload `/9` (the note says so; the saved map may lack the per-room settings, then "Ask the robot for its map" or a short clean brings them). When customised cleaning (4.26) is off, step 7 shows a "Turn customized cleaning on" button (`set` 4.26 = 1 through the guarded command route); the same switch is the "Customized Cleaning" switch in Home Assistant and in the vendor app. Each room also has a Home Assistant area select: the areas are read from Home Assistant (`GET /api/areas` through the Supervisor, or `ha_url` and `ha_token` when running the container yourself), and the mapping is saved in `/data/room_areas.json` (`GET`/`POST /api/rooms/areas`). A mapped room's dashboard buttons use the area's name ("Kitchen: Vacuum") instead of the robot's room name; unmapped rooms keep the robot name. The map editor has the remaining per-room settings and the undo.

**Room buttons for a dashboard:** with `discovery_set: all` (the default) the add-on publishes three buttons per visible room of the robot's map: `button.<prefix>_room_<id>_vacuum`, `button.<prefix>_room_<id>_mop` and `button.<prefix>_room_<id>_both`, named "<Room>: Vacuum", "<Room>: Mop" and "<Room>: Vacuum and mop" (or "<HA area>: ..." when the room is mapped to a Home Assistant area in step 7). Put them on any dashboard card (Entities, Button, ...). A press stores the room's action on the robot (the room's `customeClean` mode; customised cleaning 4.26 is turned on first if it was off) and the same global cleaning mode (4.23), then sends the room clean in that action (4/1 mode 18). Without per-room settings in the map model it turns customised cleaning (4.26) off and sets the global cleaning mode (vacuum, mop or vacuum and mop), then sends the room clean: the robot ignores the global mode while customised cleaning is on. The rooms come from the live map or, until one arrives, from the saved map from upload `/9`; rooms that appear later get their buttons and command topics without a restart.

Version 0.3.0 added the other map edits (thresholds, curtains, low-lying areas, carpets, furniture, room type, floor material, the multi-floor setting), per-room settings, shortcuts, cruise schedules and extra Do Not Disturb periods; see `docs/EXTRAS.md` and `docs/PHASE2.md` §A. What was tested on a real robot, and what was not, is listed in the repository README.

## Stopped by default

The add-on does not start on boot. Once it runs, the robot talks to it instead of the vendor cloud, so start it yourself when you are ready.

The add-on uses the host's network. These ports must be free on the host: 19973 (or 19974 with `vendor: mova`) and 19980 (TCP), 8099 (TCP, the page, loopback and the Supervisor network only), 13267 (TCP) with `integration_api` on, 8883 (TCP), 20002 (UDP) and 18080 (TCP, loopback) with `hub` on, 80 (TCP, or `hub_gateway_port`) with `hub_gateway` on or reset, and 53 (UDP) with `dns` on. If another add-on uses 8883, move its host port and set `hub_passthrough` to `host:port` so its clients still reach it.

## Voice packs (optional)

Put the pack files (`<ID>.pack`) and the vendor's sound-package list as `catalog.json` in `/share/dreame-voices/`. The add-on mounts `/share` read-only. The "Voice pack" select appears when the catalogue lists at least one pack whose file is there, and installs only while the robot is docked. The robot downloads the pack from the upload port, so `device_ip` must be set.

## Speaking through the robot (optional)

`POST /api/say` with `{"message": "..."}` (optional `engine`, a `tts.*` entity, default `tts.piper`, and `language`) has Home Assistant speak the text through the robot's speaker. The add-on gets the audio from Home Assistant through its API access. Playing it needs real-time video (`hub` on, or `rt_url` to an external hub that serves `POST /talk` next to `/live.flv`) and `camera_pin`. A say is refused while a live viewer or the near-live clips are running.

`POST /api/assistant` with `{"stt": "stt.x", "agent": "conversation.x", "tts": "tts.x"}` (optional `seconds`, `language` and `voice`) records a few seconds from the robot's microphone, sends them to the speech-to-text engine and the conversation agent, and speaks the reply the same way. It needs the same hub.

## For maintainers

Home Assistant builds the add-on from the `addon/` folder only, so `addon/pipe_dreame/` is a committed copy of `pipe_dreame/`. After changing the code, run `tools/release.sh` from the repository root and commit the copy with the change. `tests/test_addon_packaging.py` fails while the two differ.
