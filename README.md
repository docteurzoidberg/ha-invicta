**🇫🇷 [Lire ce document en français](README.fr.md)** · 🇬🇧 English

# Invicta (WiNET Control) for Home Assistant

[![GitHub Release][releases-shield]][releases]
[![License][license-shield]](LICENSE)
[![hacs][hacsbadge]][hacs]

Custom integration that monitors and controls a pellet stove fitted with a **WiNET Control** Wi-Fi module
(Net Software), locally and without any cloud: Home Assistant talks to the module's own web server, the one behind
its built-in web page.

![logo][logoimg]

> **Status: work in progress.** Tested on a single stove, an Invicta Fontica 8. Other stoves with a WiNET module
> may work, but their register maps can differ. Reports from other models are welcome (see
> [Contributing](#contributing)).

## Tested hardware

| Stove | Module product model | Module firmware |
|---|---|---|
| Invicta Fontica 8 | `L023_1` (model 1) | 0.42 |

## What you get

One device per stove, with these entities:

| Entity | Type | Details |
|---|---|---|
| Thermostat | `climate` | heat / off, set point from 5 to 40 °C in 0.5 °C steps, room temperature |
| Turn on | `switch` | turns the stove on and off |
| Power control | `number` | power 2 to 5 |
| Room ventilation fan | `fan` | 50 to 100 % in 5 % steps (the fan of this stove cannot be switched off) |
| Status | `sensor` | Off, Waiting flame, Power on, Working, Brazzier cleaning, Final cleaning, Standby, Alarm, Alarm memory |
| Alarms | `sensor` | active alarms, or "No alarm" |
| Read temperature, Set temperature, Power | `sensor` | current values |
| Power on, Heating | `binary_sensor` | stove on (any state but Off), burning at full regime |
| One binary sensor per alarm | `binary_sensor` | extractor malfunction, failed ignition, no pellets, open pellet compartment, thermal safety, smoke over-temperature, smoke probe failure |
| Firmware update | `binary_sensor` | on when the module offers a firmware update (diagnostic) |
| Offline error | `binary_sensor` | on when the stove status cannot be read (diagnostic) |
| Name, Host, Wi-Fi signal strength, Product model | `sensor` | diagnostic; the last three are disabled by default |

The module firmware version is shown on the device page.

## How it works

- **Local polling.** The integration reads the module every 5 seconds (stove status, temperatures, power, alarms,
  then the fan), one request at a time, as the module's own web page does. After a failed read it waits longer
  each time (up to 60 s); entities become unavailable after 3 failures in a row and come back on their own. The
  module status (firmware version and update flag) is read once an hour.
- **On and off are a toggle.** The module has a single "change status" command that flips the stove on or off.
  To avoid flipping it the wrong way, the integration only sends it when the current state calls for it: "turn
  on" only when the stove is Off, "turn off" only when it is not Off, never while the state is unknown, never
  during the final cleaning, and never twice within 30 s while the state has not changed yet.
- **Alarms.** As on the module web page, the alarm states (Alarm, Alarm memory) count as on. Turning the stove off
  in an alarm state clears the alarm and starts the final cleaning.

## Installation

The integration is not in the Home Assistant Marketplace yet.

**Manual:**

1. Copy `custom_components/invicta` from this repository into the `custom_components` folder of your Home
   Assistant configuration (create the folder if needed).
2. Restart Home Assistant.

**HACS:** add `https://github.com/docteurzoidberg/ha-invicta` as a custom repository (type: integration), install
"Invicta (Winet Based) Wifi Pellet Stove", then restart Home Assistant.

## Configuration

1. Give the WiNET module a fixed IP address (DHCP reservation on your router).
2. In Home Assistant: **Settings** > **Devices & services** > **Add integration**, search for **Invicta**.
3. Enter the IP address of the module. The integration reads the stove once before creating the entry.

To remove it: **Settings** > **Devices & services** > **Invicta** > **Delete**, then delete the
`custom_components/invicta` folder and restart.

## Known limitations

- **One stove per product model.** The entry and its entities are identified by the module product model (the
  module exposes no serial number), so two stoves of the same model cannot be added side by side.
- **Stale values under investigation.** On 2026-11-30 the module kept returning an old stove status to the
  integration for several minutes, and refreshed as soon as its own web page was opened. The cause is being
  investigated.
- **Home Assistant 2026.12** adds a built-in, virtual "Invicta" entry that points to the Palazzetti integration
  (Palazzetti Connection Box, a different module). Existing installations of this custom integration should keep
  working; adding a new stove from the UI may need checking with that release.
- No discovery: the IP address must be entered by hand.

## Lovelace card

A matching card that draws the stove with an animated flame and its controls:
[docteurzoidberg/ha-lovelace-invicta](https://github.com/docteurzoidberg/ha-lovelace-invicta).

## Development

```bash
pip install -r requirements_test.txt
pytest
```

The tests run against `tests/fake_winet.py`, a fake WiNET module modelled on a real one (registers per category,
command acknowledgements, fault injection, detection of overlapping requests). It can also run on its own, for
example to point a test Home Assistant at it:

```bash
python -m tests.fake_winet --port 18080
```

Never test commands against a real stove you are not watching.

## Contributing

Issues and pull requests are welcome, especially reports from other WiNET stoves: the stove brand and model, the
module product model and firmware version (shown on the module web page), and what works or not. See
[CONTRIBUTING.md](CONTRIBUTING.md).

This project is not affiliated with Invicta or Net Software.

***

[hacs]: https://hacs.xyz
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[logoimg]: logo_invicta.png
[license-shield]: https://img.shields.io/github/license/docteurzoidberg/ha-invicta.svg?style=for-the-badge
[releases-shield]: https://img.shields.io/github/release/docteurzoidberg/ha-invicta.svg?style=for-the-badge
[releases]: https://github.com/docteurzoidberg/ha-invicta/releases
