# Changelog

## 1.4.2 — 2027-01-01

- **Fixed: a weather station that does not answer took everything with it.** While the weather command failed, it was repeated every second and all channels were unavailable; at the start the entry did not load. The weather is now read on its own, its last values stay, and the channels go on working.
- **Fixed: *Connection to the master* came back on by itself.** With the switch off, adding or changing a channel reloaded the entry and took the serial connection back. The switch now stays off until you turn it on or Home Assistant restarts.

## 1.4.1 — 2026-12-27

- **Quality scale: Platinum.** The whole code is typed and checked by mypy in strict mode on every push (the last open rule, `strict-typing`). Nothing changes in what the integration does: control logic, entities, ids and settings are as before.

## 1.4.0 — 2026-12-22

- **Fixed: a light went on and straight off again, and a blind started and stopped, when the master's answer to a key was lost.** The key is no longer sent twice.
- **Fixed: states lagged one step behind** after a script was stopped during a command.
- **Blinds with motor outputs configured:** "open" on a blind that is already opening no longer stops it, and a blind running the other way is stopped first and then runs in the wanted direction.
- **Blinds without motor outputs:** Stop more than about a minute after the last command no longer starts the blind.
- When the state cannot be read right before a command, an error is shown and nothing is switched.

## 1.3.1 — 2026-12-15

- **README rewritten.** Short highlights at the top, the features as chapters of their own before the installation, then automations and troubleshooting. All links are full links, so they also work where the README is shown outside GitHub.
- Nothing changes in how the integration works.

## 1.3.0 — 2026-12-01

- **Quality scale: Gold** (from Bronze), self-assessed; the per-rule status is in `quality_scale.yaml`. New for it: a **Reconfigure** dialog for the address of the serial device server (the channels stay), a **repair notice** when the master has not answered thirty polls in a row (it disappears on its own with the next answer), error messages of a failed poll and a failed setup in German, English, French and Italian, an icon for the `send_key` action, a device that nothing provides any more can be deleted by hand, parallel updates declared, and README sections *Use cases* and *Troubleshooting*. The tests now cover 97 % of the code and the test workflow fails below 95 %.
- **Nothing changes for an existing installation**: entity ids, unique ids, names, values and history are the same as in 1.2.1 (a test compares them in all four languages), and the serial protocol, the polling and the way keys are sent are untouched. No entity is disabled by default. What you may notice: the repair notice while the master is unreachable, the **Reconfigure** entry in the menu of the integration, and the icon of the action.

## 1.2.1 — 2026-11-22

- **Quick taps no longer switch the wrong way.** Several commands for the same master arriving at once (tapping a switch quickly in the UI, two automations) could all read the old state and all press the key, so an output ended on when it should be off or the other way round. Commands now run one at a time; each one reads the state the previous one left.
- **Ready for Home Assistant 2027.8.** The channel devices name the master device by its registry id (`via_device_id`) instead of the identifier Home Assistant reports as deprecated. Older Home Assistant versions keep the previous way.

## 1.2.0 — 2026-11-22

- **New channel type: sensor.** *Add sensor* takes an output address and gives a `binary_sensor` with the state of that output, without a key. It is meant for what the master reports among the outputs but Home Assistant should not operate: a 230 V input module (NOXin-0800h, which is addressed like an output) or an output the master uses as a flag, such as the night setback or the release of a weather function.
- **Faster.** The state of the outputs and dimmers is read every second instead of every two, so a change at a wall button shows up within a second. After a command from Home Assistant the new state is read at once instead of after a fixed pause of 0.3 seconds; the master confirms a key only when it has carried it out. Measured on a Master 2 (REV 09.23) through a Moxa NPort: one state poll takes about 45 ms, and the new state is in Home Assistant about 0.1 seconds after the key.
- The README names the firmware the interface needs (9.00 or newer, according to Innoxel's documentation of its remote control).

## 1.1.0 — 2026-11-22

- **Diagnostics download.** The entry's menu under *Settings → Devices & services* offers *Download diagnostics*: the firmware revision, the raw state and weather answers of the master, the channels with their addresses and the entities with their current state. The address of the serial device server is redacted. The bug report form asks for the file.

## 1.0.0 — 2026-11-22

- **French and Italian.** The dialogs, entity names, the action and its error messages are translated into French and Italian, next to German and English.
- **Documentation.** The README follows the structure of the Innoxel Master 3 integration and describes how the serial device server has to be set up (serial settings and operating mode of a Moxa NPort 5110), how blinds behave, how often the master is read and how INNOXEL Setup stays usable.
- **Tests.** The serial protocol, the setup dialog, the channel dialogs, the entities, the connection switch and the action are tested against a stand-in master; a workflow runs the tests on every change.
- **Quality scale: Bronze**, self-assessed; the per-rule status is in `quality_scale.yaml`.
- **Release file.** A release now carries `innoxel_master2.zip`, which HACS and the Home Assistant Marketplace download.
- The Home Assistant Marketplace lists the integration under *Hubs & protocols → Building automation*, *Blinds & curtains* and *Lighting*.
- Nothing changes in how the integration works compared with 0.1.0.

## 0.1.0 — 2026-11-22

First public version.

- Setup by the address and TCP port of the serial device server; the master is asked for its firmware revision.
- Channels are added one by one: switch, light, dimmer, blind and key. A switch or light finds its output by itself when the address is left empty.
- Switches and lights show the state the master reports and press their key only when the output is in the other state.
- Blinds run with a key impulse and stop with an impulse in the running direction.
- Weather station: temperature, wind speed, sun east/south/west, twilight and rain, when a weather station is connected.
- Action `innoxel_master2.send_key` for an impulse or a separate press and release.
- Switch **Connection to the master** releases the device server for INNOXEL Setup.
- German and English.
