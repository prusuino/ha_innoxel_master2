# Innoxel Master 2 — Home Assistant Integration

![Innoxel Master 2](readme_header.png)

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://github.com/prusuino/ha_innoxel_master2/blob/main/LICENSE)
[![Release](https://img.shields.io/github/v/release/prusuino/ha_innoxel_master2)](https://github.com/prusuino/ha_innoxel_master2/releases)
[![Validate](https://github.com/prusuino/ha_innoxel_master2/actions/workflows/validate.yml/badge.svg)](https://github.com/prusuino/ha_innoxel_master2/actions/workflows/validate.yml)
[![Tests](https://github.com/prusuino/ha_innoxel_master2/actions/workflows/tests.yml/badge.svg)](https://github.com/prusuino/ha_innoxel_master2/actions/workflows/tests.yml)
[![Home Assistant](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fprusuino%2Fha_innoxel_master2%2Fmain%2Fhacs.json&query=%24.homeassistant&label=Home%20Assistant&suffix=%2B&color=41BDF5)](https://www.home-assistant.io/)
[![Quality scale](https://img.shields.io/badge/Quality%20Scale-Platinum-e5e4e2.svg)](https://developers.home-assistant.io/docs/core/integration-quality-scale/)
<a href="https://www.buymeacoffee.com/prusuino"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="20"></a>

A native Home Assistant custom integration for the **Innoxel Master 2** (NOXmaster) home automation controller. The Master 2 has no network port; the integration talks to it through a serial device server such as a Moxa NPort — no cloud, no extra gateway software.

> This is an independent, community-built integration. It is **not affiliated with or endorsed by Innoxel**, and does not use any Innoxel trademarks or branding.

> **Tested on a bench.** Developed and tested with a Master 2 and one Switch 8 module. Dimmers, blinds and the weather station follow the protocol but have not been verified on real hardware yet — reports are welcome.

For the **Innoxel Master 3** use [ha_innoxel_master3](https://github.com/prusuino/ha_innoxel_master3) instead.

## Highlights

- **Works like a wall button**: Home Assistant presses the keys you programmed in INNOXEL Setup
- **Switches and lights with true state**: the real state of the outputs is read back from the master
- **Blinds**: one key impulse is a full run to the end position, an impulse while it moves stops it
- **Outputs found for you**: leave the output address empty and the output a key switches is detected
- **Weather station**: temperature, wind, sun brightness, twilight and rain appear on their own
- **Long key presses**: the `send_key` action sends press and release separately
- **INNOXEL Setup stays usable**: one switch releases the connection while you reprogram the master
- **Local and direct**: the master's serial protocol through a serial device server, no cloud

[![Open in Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=prusuino&repository=ha_innoxel_master2&category=integration)

A command to a switch or a light only presses the key when the output is in the other state, so two automations never cancel each other out.

## Why this exists

The Master 2 predates the network-enabled Master 3: its only interface is an RS-232 port, which the manufacturer's own PC and phone remote controls reach through a serial device server. This integration speaks the same protocol, so a Master 2 installation gets real entities in Home Assistant without replacing the controller.

## What it provides

| Channel type | What you enter | What you get |
|---|---|---|
| Switch | key, output (detected when left empty) | `switch` with the real state |
| Light | key, output (detected when left empty) | `light` with the real state |
| Dimmer | key, dimmer channel | on/off `light`, the dim value as attribute `dim_value` |
| Blind | key up, key down, optionally the two motor outputs | `cover` with open, close and stop |
| Key | key | `button`, e.g. for a scene programmed in the master |
| Sensor | output | `binary_sensor` with the state of an output that is only read: a 230 V input module (NOXin-0800h, addressed like an output) or an output the master uses as a flag |

In addition:

- **Weather station**: temperature, wind speed, sun east/south/west, twilight and a rain sensor. They are created the first time the master reports valid weather data, so an installation without a weather station gets no empty entities.
- **Connection to the master**: a switch that releases the device server, see [Working with INNOXEL Setup](https://github.com/prusuino/ha_innoxel_master2#working-with-innoxel-setup).
- **Action `innoxel_master2.send_key`**: sends a key impulse, or `press` and `release` separately for a long key press (dimming, jogging a blind).

## Use cases

- **Keep the Master 2 and get Home Assistant on top.** The installation stays as it is — wall buttons, scenes and timers keep running in the master — and its lights, sockets and blinds appear in Home Assistant next to everything else in the house.
- **Blinds by sun, wind and rain.** Close the blinds on the west side when the weather station reports strong sun there, and open them when the wind picks up or rain starts; the weather values of the master are ordinary sensors.
- **Scenes of the master from anywhere.** A key channel turns a scene programmed in INNOXEL Setup ("all off", "evening") into a button for dashboards, automations and voice assistants.
- **Presence and time.** Switch lights with motion sensors, door contacts or the sun position that the master itself does not know.
- **See what the master sees.** A sensor channel shows a 230 V input module or a flag of the master (night setback, a weather function) and can trigger automations or notifications.
- **A light that was left on.** Because the state is the real state of the output, a notification "cellar light on for an hour" is reliable, whoever switched it.

### Addresses

Addresses use the notation of the Innoxel software:

| Kind | Example | Meaning |
|---|---|---|
| Output | `O0-3` | switch/motor module 0, output 3 (outputs 0–7) |
| Input | `I10-1` | input module 10, key 1 (keys 1–4) |
| Dimmer | `D0-2` | dimmer module 0, channel 2 (channels 0–3) |

For inputs the event number shown in INNOXEL Setup works as well: `GR28` is the same key as `I10-1` (the hexadecimal number divided by four is the module, the remainder plus one the key).

## Cover behavior

A blind is driven by its two keys, exactly like the wall button:

- **Open / close** sends a short impulse on the up or down key, which is a full run to the end position. With the motor outputs configured, a blind that already runs in that direction is left alone, and one that runs in the other direction is stopped first and then started; without them the impulse is sent as it is, and on a moving blind it only stops the blind.
- **Stop** sends an impulse on the key of the running direction. With the motor outputs configured the direction is read from the master; without them the integration uses the direction of its own last command, for about a minute after it (later the blind has arrived, and an impulse would start it).
- The master does not know the position of a blind, so the cover reports only *opening* and *closing* (with the motor outputs configured) and no position.

To jog a blind, send a long key press with the action:

```yaml
- action: innoxel_master2.send_key
  data:
    address: I12-1
    action: press
- delay:
    milliseconds: 400
- action: innoxel_master2.send_key
  data:
    address: I12-1
    action: release
```

## Polling

The master has no push channel. The integration reads the state of all outputs and dimmers every second and the weather station every thirty seconds; after a key that Home Assistant sent, the state is read back at once (about a tenth of a second on the test bench). A change made at a wall button shows up after one second at the latest.

## Installation

Requires Home Assistant **2025.4** or newer.

### Home Assistant Marketplace or HACS (custom repository)

1. Use the button, which opens the repository directly in your Marketplace (Home Assistant 2026.11 or newer) or in HACS, and download the integration:

   [![Open in Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=prusuino&repository=ha_innoxel_master2&category=integration)

   Without the button: add `https://github.com/prusuino/ha_innoxel_master2` as a custom repository of the type *Integration*.

2. Restart Home Assistant.

### Manual

1. Copy the `custom_components/innoxel_master2` folder into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

## Setup

1. Go to **Settings → Devices & Services → Add Integration** and search for **"Innoxel Master 2"**.
2. Enter the **host** (IP address of the serial device server) and the **TCP port** (default `4001`). The integration asks the master for its firmware revision; setup only succeeds when a Master 2 answers.
3. Open the new entry and add your channels with **Add switch**, **Add light**, **Add dimmer**, **Add blind**, **Add key** or **Add sensor**. Each channel gets a name and the key that operates it; a sensor only gets the output it shows.

For a switch or a light the output address can stay empty. The integration then presses the key twice and watches which output changes — the output ends in the state it had. Use this only where a brief switching does no harm, and enter the address by hand otherwise.

Every channel can be changed later through its **Reconfigure** menu, or deleted.

When the serial device server gets a new address, choose **Reconfigure** in the menu (⋮) of the entry and enter the new host and port. The integration checks that a master answers there and reloads; your channels, entities and their history stay.

## FAQ: access to the Master 2

The Master 2 has no network port and no user accounts. Home Assistant reaches it through the RS-232 port, a serial device server and the keys you program in INNOXEL Setup.

### What you need

- An Innoxel Master 2 with **firmware 9.00 or newer** (the version Innoxel names for its own remote control, which uses the same interface; the revision is shown on the device page after setup), connected by RS-232 to a **serial device server** (serial-to-Ethernet converter). A Moxa NPort 5110 is tested; other device servers with a raw TCP server mode should work the same way.
- The device server configured as described in [Serial device server](https://github.com/prusuino/ha_innoxel_master2#serial-device-server).
- **Keys programmed in INNOXEL Setup** for everything Home Assistant should control. The integration operates the installation the way a wall button does; it cannot switch an output directly. Virtual keys (touch panel events) are ideal: they need no hardware and do not collide with real buttons.

### Serial device server

The Master 2 expects the serial settings below; they are the ones from Innoxel's own guide for the Moxa NPort 5110. On a Moxa NPort they are set in the web console (`http://<address of the NPort>`) — do not forget **Save/Restart**, a plain *Submit* is not enough.

**Network Settings**

| Setting | Value |
|---|---|
| IP configuration | Static, or DHCP with a fixed lease in your router — the address must not change |

**Serial Settings → Port 1**

| Setting | Value |
|---|---|
| Baud rate | 115200 |
| Data bits | 8 |
| Stop bits | 1 |
| Parity | None |
| Flow control | None |
| FIFO | Enable |
| Interface | RS-232 |

**Operating Settings → Port 1**

| Setting | Value |
|---|---|
| Operation mode | TCP Server Mode |
| Local TCP port | 4001 (the port you enter in Home Assistant) |
| Max connection | 1 |
| TCP alive check time | 7 min |
| Inactivity time | 30000 ms |
| Ignore jammed IP | No |
| Allow driver control | No |
| Packing length | 0 |
| Delimiter 1 | `0D`, enabled |
| Delimiter 2 | disabled |
| Delimiter process | Do Nothing |
| Force transmit | 0 ms |

Notes:

- *Real COM Mode*, which older versions of INNOXEL Setup needed, does **not** work — the integration needs *TCP Server Mode*.
- The delimiter setting is optional: the bench setup ran without it as well. With it the device server forwards each answer of the master as one piece.
- A new Moxa NPort answers at `192.168.127.254`. To reach it, give your PC a temporary address in the `192.168.127.x` network or use Moxa's *Device Search Utility*, then change the network settings.
- Set a password on the device server and keep it on a trusted network: whoever reaches the TCP port can operate the installation.

### Working with INNOXEL Setup

Most serial device servers accept a single TCP connection, and Home Assistant holds it permanently. INNOXEL Setup therefore cannot reach the master while the integration is running.

Before you change the programming of the master with INNOXEL Setup:

1. Turn off the switch **Connection to the master** on the device page of the integration. Home Assistant releases the connection; all channels become unavailable.
2. Do your work in INNOXEL Setup and close its connection.
3. Turn the switch on again.

The switch is on after every restart of Home Assistant. Automations that send keys fail with an error while the connection is switched off.

## Removal

1. **Settings → Devices & services → Innoxel Master 2**, open the entry's menu (⋮) and choose **Delete**. The entities and their history go with the entry; the master itself is not changed.
2. Remove the integration itself in the **Marketplace** (or HACS), then restart Home Assistant. With a manual installation, delete `custom_components/innoxel_master2` instead.

## Troubleshooting

**"No Master 2 answers at this address" during setup or Reconfigure**

- Check the host and the TCP port, and that the device server answers a ping.
- The device server accepts one connection. Close INNOXEL Setup, the manufacturer's remote control and anything else that uses it.
- Check the [serial settings](https://github.com/prusuino/ha_innoxel_master2#serial-device-server): 115200 baud, 8 data bits, no parity, *TCP Server Mode*. On a Moxa NPort the settings only apply after **Save/Restart**.
- Check the serial cable between the device server and the master, and that the master has firmware 9.00 or newer.
- Reconfigure to the *same* device server under another name (host name instead of IP address) fails while the integration is running, because the integration holds the single connection. Turn off the switch **Connection to the master** first.

**All channels are unavailable**

- Is the switch **Connection to the master** off? It is meant to be switched off while you work with INNOXEL Setup, and all channels are unavailable for that time.
- Otherwise the master does not answer. After thirty failed polls in a row (half a minute, or up to a few minutes when every attempt runs into its timeout) a notice appears under **Settings → System → Repairs**; it names the points to check and disappears on its own with the next answer. The integration keeps trying every second, nothing has to be restarted.
- If the device server got a new address from your router, enter it with **Reconfigure** and give the device server a fixed address.

**A switch or light does nothing, or shows the wrong state**

- The integration presses a key and reads an output. Press the same key in INNOXEL Setup or at the wall: if the output does not follow, the key is not programmed to toggle this output.
- Check the output address of the channel. A wrong address shows the state of another output, and the integration then presses the key when it should not.
- A key that switches several outputs, or one that does not toggle (only on, or only off), does not fit a switch channel. Program a separate (virtual) key that toggles exactly this output.

**"The output could not be detected"**

Pressing the key did not change exactly one output: the key switches nothing, several outputs, or something else switched at the same moment. Enter the output address by hand.

**A blind does not stop, or starts instead of stopping**

Without the two motor outputs the integration only knows the direction of its own last command. Enter the motor outputs in the channel, then the direction is read from the master, also after a start at the wall button.

**No weather entities**

They are created the first time the master reports valid weather data. Without a weather station, or while the master flags its data as invalid, there are none.

**An action fails with "The master did not accept the command"**

The text ends with the reason. `Master returned F..` is a return code of the master: it refused the key. `The connection is switched off` means the switch **Connection to the master** is off.

For anything else, attach the [diagnostics](https://github.com/prusuino/ha_innoxel_master2#diagnostics) file to a bug report.

## Diagnostics

**Download diagnostics** in the entry's menu (⋮) under **Settings → Devices & services → Innoxel Master 2** gives one file with the firmware revision, the raw state and weather answers of the master exactly as they came over the serial line, your channels with their addresses, and the entities with their current state. The address of the serial device server is redacted; the names of your channels stay readable. Attach the file to a bug report — with the raw answers a dimmer value or a weather value can be checked without access to your installation.

## Quality scale

The integration declares **Platinum** on the [Home Assistant integration quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/). Bronze: a config flow with tests, unique ids for every entity, brand images, installation and removal instructions, a connection check before an entry is created, no duplicate entries, runtime data on the config entry, a documented action. Silver on top of it: entities turn unavailable when the master does not answer and that is logged once, entries unload cleanly, every setup parameter is documented, the action and the commands fail with a clear error, parallel updates are declared, and the tests cover more than 95 % of the code (the test workflow fails below that). Gold on top of that: a device for the master and one per channel, a device that nothing provides any more can be deleted, a diagnostics download, a repair notice when the master stays silent, a Reconfigure flow for the address of the device server, entity names, the action icon and error messages from the translation files in German, English, French and Italian, and documentation of the data updates, use cases, examples, known limitations and troubleshooting. No entity is disabled by default, because every entity is a channel you added or a primary value; discovery and automatically added devices do not apply, because a serial device server does not announce the master and the master does not report its channels. Platinum on top of that: there is no dependency, the client is asynchronous, and the whole code is typed and checked by mypy in strict mode on every push. The tier is self-assessed, as it is for every custom integration; the per-rule status is in `custom_components/innoxel_master2/quality_scale.yaml`.

## Known limitations

- The master does not report channel names or its programming, so channels are added by hand.
- Outputs can only be operated through keys programmed in INNOXEL Setup, not directly.
- A dimmer cannot be set to a value, only operated with its key; the value range of `dim_value` is unverified.
- The position of a blind is unknown to the master.
- Key presses at wall buttons are not reported, only their effect on the outputs.
- One TCP connection per device server, see [Working with INNOXEL Setup](https://github.com/prusuino/ha_innoxel_master2#working-with-innoxel-setup).

## Disclaimer

This integration is provided **as-is, without any warranty**. It controls real hardware — covers/blinds, lights, other loads. Use it at your own risk. The author(s) accept **no responsibility or liability** for any damage, malfunction, incorrect behavior, data loss, or other issues arising from using this integration, whether it stops working, behaves unexpectedly, or never worked correctly for your setup in the first place. Test thoroughly in your own environment before relying on it for anything safety- or property-relevant.

## License

Copyright (C) 2026 prusuino

Source code: GNU General Public License v3.0 (GPL-3.0) — see [LICENSE](https://github.com/prusuino/ha_innoxel_master2/blob/main/LICENSE). You may use, change and share it; if you pass it on, changed or built into something else, that has to be under the same licence and with its source code. It comes without any warranty. Not affiliated with Innoxel.

## Related integrations

More Home Assistant integrations from the same author:

- [Innoxel Master 3](https://github.com/prusuino/ha_innoxel_master3) — native local control of the Innoxel Master 3 over its SOAP interface
- [RD30 Digital Interface](https://github.com/prusuino/ha_rd30) — 30 contact inputs of an AK MODUL-BUS RD30 over a serial device server
- [Swiss Waters](https://github.com/prusuino/ha_swiss_waters) — live water temperature, water level, discharge and flood danger levels of Swiss rivers and lakes
- [Swiss Charging Stations](https://github.com/prusuino/ha_swiss_charging_stations) — real-time availability and prices of public EV charging stations in Switzerland
- [Austrian Charging Stations](https://github.com/prusuino/ha_austrian_charging_stations) — real-time availability of public EV charging stations in Austria
- [Swiss Transport](https://github.com/prusuino/ha_swiss_transport) — live public-transport departure boards and saved connections
- [Swiss Parking](https://github.com/prusuino/ha_swiss_parking) — live free parking spaces in Swiss cities
- [Swiss Electricity Price](https://github.com/prusuino/ha_swiss_electricity_price) — electricity tariffs of any Swiss grid operator (ElCom)
- [Swiss Solar Reference Price](https://github.com/prusuino/ha_swiss_solar_reference_price) — the Swiss solar reference market price (SFOE)
- [Swiss Earthquakes](https://github.com/prusuino/ha_swiss_earthquakes) — recent Swiss earthquakes on the built-in map
- [Swiss Public Alerts](https://github.com/prusuino/ha_swiss_public_alerts) — official Swiss public alerts (Alertswiss) with home-location matching
- [Swiss Avalanche Bulletin](https://github.com/prusuino/ha_swiss_avalanche_bulletin) — the official SLF avalanche bulletin for your location
- [Swiss Hail Protection](https://github.com/prusuino/ha_swiss_hail_protection) — Swiss hail warnings for your blinds: the official VKF hail-protection signal or the MeteoSwiss hail radar around you
- [Swiss Lottery](https://github.com/prusuino/ha_swiss_lottery) — the latest Swiss Lotto, EuroMillions and EuroDreams draws from Swisslos, your tickets checked against every draw, with a dashboard card
- [Swiss Meteo](https://github.com/prusuino/ha_swiss_meteo) — MeteoSwiss open data: local forecast, live station values, official warnings, pollen, station history and dashboard cards
- [Swiss Solar Forecast](https://github.com/prusuino/ha_swiss_solar_forecast) — PV production forecast from the MeteoSwiss local forecast and the Sonnendach solar cadastre
- [Marstek Venus Surplus Control](https://github.com/prusuino/ha_venus_surplus_control) — runs a Marstek Venus battery from PV surplus, also next to an inverter battery
- [Swiss Shared Mobility](https://github.com/prusuino/ha_swiss_shared_mobility) — shared bikes, e-scooters and cars available near you in Switzerland
- [Swiss Webcams](https://github.com/prusuino/ha_swiss_webcams) — the weather cameras of MeteoSwiss and any webcam of your own, with a card for panoramas

## Support

If this integration is useful to you, you can support its development:

<a href="https://www.buymeacoffee.com/prusuino"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="41"></a>
