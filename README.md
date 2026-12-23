<p align="center"><img src="addon/logo.png" alt="Pipe Dreame logo" width="420"></p>

# Pipe Dreame

**Your Dreame robot vacuum in Home Assistant, fully local.**<br>
No Dreame cloud, no internet connection needed, zero vendor servers at runtime. Stock firmware, no root.

[![Add-on version](https://img.shields.io/badge/dynamic/yaml?url=https%3A%2F%2Fraw.githubusercontent.com%2Fcodingsbase%2Fpipe-dreame%2Fmain%2Faddon%2Fconfig.yaml&query=%24.version&label=add-on&color=41BDF5)](CHANGELOG.md)
[![Home Assistant add-on](https://img.shields.io/badge/Home%20Assistant-add--on-41BDF5?logo=homeassistant&logoColor=white)](#install)
[![Python 3.12, standard library only](https://img.shields.io/badge/python-3.12%2B%20%C2%B7%20stdlib%20only-3776AB?logo=python&logoColor=white)](#development)
[![MIT licence](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[Install](#install) · [How it works](#how-it-works) · [Features](#features) · [FAQ](#faq) · [Docs](#documentation)

---

Dreame robots need the vendor's cloud for almost everything, and Home Assistant normally reaches them through that same account. This add-on stands in for the Dreame cloud on your own network. The robot connects to it as if it were Dreame's server, and Home Assistant gets about 150 entities over MQTT discovery, map image included. You don't install a custom integration.

The robot stays on its stock firmware. To go back to the vendor cloud, you turn the DNS overrides off and power-cycle the robot.

> [!IMPORTANT]
> You need a TLS certificate chain the robot accepts. The robot only trusts chains under the vendor's root, and a certificate authority of your own is refused. This repository does not include one and does not say how to get one.

## About this fork

Pipe Dreame is a fork of [JustAnotherPU/mova-local-ha](https://github.com/JustAnotherPU/mova-local-ha), rebuilt with Dreame robot vacuums as the default target:

- **Dreame defaults:** `vendor: dreame`, `broker_port: 19973`, `device_model: dreame.vacuum.r2449a`, `device_name: Dreame X40 Ultra`. Set the model and name to your own robot before the first start.
- **Own name everywhere:** the add-on, the Python package, the MQTT base topic and the unique ids are `pipe_dreame` (base topic `pipe_dreame/<DID>`). They do not collide with an upstream `mova_local` install on the same broker.
- **Dreame documentation:** this README, the add-on README and the Docker examples are written for Dreame first.
- **MOVA still works:** set `vendor: mova`, `broker_port: 19974`, your robot's `device_model` and `device_name` (see the FAQ).

The protocol code is the upstream code. Upstream was developed and tested on a MOVA V50 Ultra (`mova.vacuum.r2582a`, firmware 4.3.9_4676); Dreame robots are reported working by upstream users on the models listed in the FAQ. [docs/TESTED.md](docs/TESTED.md) records what was tested, and on which robot.

## Highlights

- **Cleaning:** rooms (also by Home Assistant area with `vacuum.clean_area`, from Home Assistant 2026.5), zones, go to point, spot clean, suction and mop modes, CleanGenius, shortcuts and schedules. Per-room Vacuum / Mop / Both buttons for dashboards, optionally named after the rooms configured in Home Assistant (map them in setup step 7).
- **Map editing with a safety net:** no-go zones, walls, thresholds, carpets, furniture, room types, merge and split. The add-on backs up the map before every edit, and the restore was proven byte for byte on the robot.
- **Station:** mop washing and drying, auto-empty, dust bag drying, detergent settings.
- **Camera:** real-time video (864x480, 15 fps) through a peer-to-peer client written in plain Python, near-live clips, remote driving, camera patrols.
- **Photos to your own storage:** obstacle and pet photos, plus the robot's own album, saved to Home Assistant media or a NAS share after each clean, with an event entity for automations.
- **Voice:** Home Assistant text-to-speech through the robot's speaker, and the official voice packs served locally.
- **Guard rails:** every command passes one guard that refuses the factory reset, the factory test service and any second upload of the same robot file.

## How it works

```mermaid
flowchart LR
    R["Dreame robot<br>stock firmware"] -- "MQTT over TLS<br>map and photo uploads<br>video" --> A["Pipe Dreame add-on"]
    A -- "MQTT discovery" --> HA["Home Assistant"]
    HA -- "commands" --> A
    R -. "never contacted" .-> C["Dreame cloud"]
```

1. Local DNS (yours, or the add-on's built-in server) points the robot's cloud hostnames at your Home Assistant host.
2. The robot opens its usual MQTT connection to the add-on, which answers the way the vendor servers would.
3. The add-on publishes the robot to Home Assistant over MQTT discovery and turns entity changes into robot commands.
4. The robot runs with no internet at all. A router rule keeps it that way.

The protocol notes are in [docs/PROTOCOL.md](docs/PROTOCOL.md).

## Features

| Area | What you get | On the robot (upstream tests) |
| --- | --- | --- |
| Cleaning | Rooms, zones, go to point, spot clean, skip current area, find pet | Tested (spot clean only started, stopped on the dock) |
| Map | No-go zones, walls (doors move with them), thresholds, ramps, carpets, furniture, room types, floors | Tested, each edit read back and undone |
| Map, destructive | Merge, split, delete, restore, mapping again, behind `map_destructive` | Tested with backups |
| Schedules | Rooms, shortcuts, CleanGenius and camera patrols | Created, read back and deleted |
| Station | Mop wash, drying, auto-empty, dust bag drying, detergents | Tested |
| Consumables | Five resets, wear levels | Tested |
| Video | Real-time video, near-live clips, fill light, remote control | Tested |
| Photos | Obstacle and pet photos to `/media` or a NAS | Tested on 08/12 |
| Album | Camera patrol photos, "Take photo" shots, pet GIFs | Two photos tested; patrols and GIFs not yet |
| Voice | Text-to-speech, voice packs, push-to-talk assistant | Tested; one spoken reply was not heard |
| Setup page | 19 checks: certificate, ports, DNS, MQTT broker, robot, video | All pass on the test install |

The full log of what was tried, how it was read back and what failed is in [docs/TESTED.md](docs/TESTED.md). The tests were run by upstream on a MOVA V50 Ultra.

## Install

[![Add the repository to your Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fcodingsbase%2Fpipe-dreame)

Or by hand:

1. In Home Assistant, open Settings > Add-ons > Add-on store.
2. Open the menu (three dots), choose Repositories, and add `https://github.com/codingsbase/pipe-dreame`.
3. Install Pipe Dreame. Home Assistant builds it on your machine, which takes a few minutes.
4. Set `device_model` and `device_name` to your robot (the defaults are a Dreame X40 Ultra) and save the options.
5. Open the add-on's Web UI. The setup page checks each step and says what is missing.

You need:

1. A certificate chain and key the robot accepts (see above).
2. Local DNS overrides for the robot's Dreame cloud names, or the add-on's own DNS server (option `dns`). For Dreame: `<SHARD>.mt.<REGION>.iot.dreame.tech` (shard `10000`, port 19973) and, with `integration_api` on, `<REGION>.iot.dreame.tech`.
3. A router rule that keeps the robot off the internet (real-time video needs it). Block its traffic but keep its DNS working: the robot checks it is online by looking up well-known sites ([addon/README.md](addon/README.md#block-the-robots-internet-access)).
4. Home Assistant OS or Supervised, and an MQTT broker. With `mqtt_host` empty the add-on asks the Supervisor for the Mosquitto broker add-on.

No Supervisor (Home Assistant Container or Core)? Run it as a plain Docker container: [docs/DOCKER.md](docs/DOCKER.md).

After the robot first connects, the map camera stays unavailable and room cleaning is refused ("no map yet") until the robot sends its saved map. Some robots send it only when a run ends at the dock: start a short clean and send the robot back once.

Step-by-step setup, DNS names and options: [addon/README.md](addon/README.md).

## Safety

Some robot commands can't be undone, so everything sent to the robot goes through one guard ([`pipe_dreame/guard.py`](pipe_dreame/guard.py), rules in [docs/RULES.md](docs/RULES.md)):

- No factory reset or unbind (`miIO.restore`).
- No writes to the factory and test service (siid 99). One of them once put the robot into factory test mode, and only a power cycle got it out.
- When the robot uploads a file it deletes its own copy, so each robot path is requested once, ever. A ledger on disk records the request before it goes out.
- Map edits that replace a map stay off until you turn on `map_destructive`. Each asks you to type the map or room name and takes a backup first.
- Deleting a shortcut, the multi-floor setting and camera PIN changes answer only through Home Assistant ingress, each with a one-time ticket. A PIN change stops after two failed checks (the robot locks the camera after five). Removing the camera PIN sits behind its own option, `camera_pin_remove`.
- No vendor licence push with missing fields.

The debug endpoint has no password. It answers only through Home Assistant ingress and is not published on the network.

## Known limits

- One firmware tested (MOVA V50 Ultra, 4.3.9, by upstream). Dreame robots are supported through the same protocol; see the model table in the FAQ. Several robots on one add-on: option `extra_robots`.
- No firmware updates while the robot is local.
- No real-time video during Do Not Disturb. After an add-on restart, video takes two to six minutes to come back: the robot reconnects its Wi-Fi when the add-on goes away, and its video service registers again a minute or more later. Now and then a stream opens with no picture.
- Some Dreame robots need the hub's local gateway (`hub_gateway: on` with `hub` on) before real-time video starts. The add-on's setup page and logs say what is missing.
- Undoing a room type does not last: the robot puts the old type back after the next clean. Restoring a map backup is the real undo.

More in [docs/TESTED.md](docs/TESTED.md#known-limits).

## FAQ

<details>
<summary><b>Where do I get the certificate chain?</b></summary>

This project doesn't provide one or explain how to get one. The setup page tells you whether the chain you have works.
</details>

<details>
<summary><b>Why not Valetudo?</b></summary>

Valetudo supports many Dreame models and is a good project. It means opening the robot and flashing it, which can't be undone. Pipe Dreame keeps the stock firmware, and you can go back to the vendor cloud by turning the DNS overrides off.
</details>

<details>
<summary><b>Does it work with my Dreame model?</b></summary>

The protocol code comes from upstream, where it was developed and tested on a MOVA V50 Ultra. Upstream users report these Dreame models working on stock firmware; the details, and what doesn't work yet, are in the linked upstream issues:

| Model | Model id | Reported in (upstream) |
|---|---|---|
| Dreame X50 Ultra (US) | `dreame.vacuum.r2489k` | [#2](https://github.com/JustAnotherPU/mova-local-ha/issues/2) |
| Dreame X50 Ultra (EU) | `dreame.vacuum.r9538a` | [#2](https://github.com/JustAnotherPU/mova-local-ha/issues/2) |
| Dreame X50 Master (EU) | `dreame.vacuum.r9434j` | [PR #44](https://github.com/JustAnotherPU/mova-local-ha/pull/44) (firmware 4.3.9_3872, real-time video with `hub_gateway: on`) |
| Dreame X60 Ultra (EU) | | [#2](https://github.com/JustAnotherPU/mova-local-ha/issues/2) |
| Dreame L-series Pro Ultra | `dreame.vacuum.r9419h` | [#2](https://github.com/JustAnotherPU/mova-local-ha/issues/2), [PR #6](https://github.com/JustAnotherPU/mova-local-ha/pull/6) |
| Dreame | `dreame.vacuum.r2338a` | [#10](https://github.com/JustAnotherPU/mova-local-ha/issues/10) |
| Dreame X40 Ultra | `dreame.vacuum.r2449a` | a user's write-up |

Video works differently from model to model: near-live video works on the EU X50, not yet on the US X50 (#2). Real-time video needs the robot to take a new video licence, and some models keep their old one: the setup page says so after the switch. Some Dreame robots need `hub_gateway: on` (X50 Ultra EU, X50 Master EU). If you try another model, please open an issue with the result, good or bad.
</details>

<details>
<summary><b>Does it still work with MOVA robots?</b></summary>

Yes. Set `vendor: mova`, `broker_port: 19974`, your robot's `device_model` and `device_name` (for the tested robot: `mova.vacuum.r2582a`, `MOVA V50 Ultra`). Upstream users also report these MOVA models working: P10 Pro Ultra V1 (`mova.vacuum.r2491a`), Z60 Ultra Roller Complete (`mova.vacuum.r9540a`), V50 Ultra Complete (`mova.vacuum.r2582c`, two on one add-on) and E40 Ultra. For MOVA the DNS names are `<SHARD>.mt.<REGION>.iot.mova-tech.com` (shard `20000`, port 19974) and `<REGION>.iot.mova-tech.com`.
</details>

<details>
<summary><b>Where is the dashboard card from the upstream screenshots?</b></summary>

In [card/](card/README.md), with install steps and a script that exports your own floor plan from the add-on. It works with any robot the add-on runs, Dreame or MOVA. The station picture is the MOVA V50's (MOVA's product picture, not covered by the MIT licence); set `entity_prefix` to your robot's prefix, for example `dreame_x40_ultra`. The add-on also works with any other Home Assistant card. Upstream's screenshots are in the [upstream README](https://github.com/JustAnotherPU/mova-local-ha#readme).
</details>

<details>
<summary><b>Do I need the Tasshack dreame-vacuum integration?</b></summary>

No. The add-on publishes its own entities. Version 0.1 used [Tasshack dreame-vacuum](https://github.com/Tasshack/dreame-vacuum), and that still works: turn on `integration_api` and set `discovery_set` to `extras`. See [docs/HA-INTEGRATION.md](docs/HA-INTEGRATION.md).
</details>

<details>
<summary><b>Can I run it next to an existing mova-local-ha install?</b></summary>

Not on the same broker for the same robot: the entity ids would collide. Pipe Dreame uses its own base topic, unique ids and add-on slug (`pipe_dreame`), so a fresh install does not touch an existing `mova_local` install's retained MQTT discovery topics. Run only one of them for a given robot at a time.
</details>

## Documentation

| File | What's in it |
| --- | --- |
| [addon/README.md](addon/README.md) | Install, certificate files, DNS names, options |
| [docs/TESTED.md](docs/TESTED.md) | What was tested on the robot, what wasn't, known limits |
| [docs/PHOTOS.md](docs/PHOTOS.md) | Photo and album export, NAS setup |
| [docs/MULTI-ROBOT.md](docs/MULTI-ROBOT.md) | Several robots on one add-on |
| [docs/VIDEO.md](docs/VIDEO.md) | Clips, real-time video and the hub |
| [docs/ENTITIES.md](docs/ENTITIES.md) | The Home Assistant entities |
| [docs/EXTRAS.md](docs/EXTRAS.md) | Schedules, voice packs, speech and other extras |
| [docs/RULES.md](docs/RULES.md) | Safety rules and config options |
| [docs/PROTOCOL.md](docs/PROTOCOL.md) | What the robot sends and expects |
| [docs/CONNECTIVITY.md](docs/CONNECTIVITY.md) | Hosts a Dreame robot was seen contacting, and what to block |
| [CHANGELOG.md](CHANGELOG.md) | What changed in each version |

## Development

Python 3.12+, standard library only. Tests run on Linux or macOS (the store uses `fcntl`).

```
python -m venv .venv
.venv/bin/python -m pip install pytest
.venv/bin/python -m pytest -q
```

After changing code under `pipe_dreame/`, run `tools/release.sh` from the repository root to refresh the committed copy under `addon/pipe_dreame/` (the Home Assistant add-on builds only the `addon/` folder). `tests/test_addon_packaging.py` fails while the two differ.

Issues and pull requests are welcome, especially results from other Dreame models.

## Credits

- [JustAnotherPU/mova-local-ha](https://github.com/JustAnotherPU/mova-local-ha): the upstream project this fork is based on. All protocol code and documentation originate there; the upstream author tested it on a MOVA V50 Ultra, and upstream contributors reported it working on the Dreame models listed above.
- [dwyschka/Dreame-local](https://github.com/dwyschka/Dreame-local) showed that a Dreame robot on stock firmware can run against a local server.
- [Tasshack/dreame-vacuum](https://github.com/Tasshack/dreame-vacuum) for the property and action tables (MIT, see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
- Upstream story: [My MOVA robot vacuum runs without the MOVA cloud](https://everythingpatched.com/posts/mova-local/).

## Licence

MIT. Not affiliated with Dreame or MOVA. Use it at your own risk. The station picture in `card/` is MOVA's product picture and is not covered by the MIT licence.
