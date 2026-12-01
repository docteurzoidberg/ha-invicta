<p align="right"><b>🇫🇷 <a href="README.fr.md">Lire en français</a></b> · 🇬🇧 English</p>

<p align="center">
  <img src="logo_invicta.png" alt="Invicta" width="280">
</p>

<h1 align="center">Invicta WiNET Control for Home Assistant</h1>

<p align="center">
  Local control of your pellet stove from Home Assistant: no cloud, no app, just your Wi-Fi module.
</p>

<p align="center">
  <a href="#-installation"><img src="https://img.shields.io/badge/Marketplace-custom_repository-41BDF5.svg?style=for-the-badge" alt="Marketplace custom repository"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.11%2B-18BCF2.svg?style=for-the-badge&logo=homeassistant&logoColor=white" alt="Home Assistant 2026.11+">
  <img src="https://img.shields.io/badge/IoT%20class-local%20polling-4CAF50.svg?style=for-the-badge" alt="Local polling">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/docteurzoidberg/ha-invicta.svg?style=for-the-badge" alt="License"></a>
  <a href="https://github.com/docteurzoidberg/ha-invicta/commits/master"><img src="https://img.shields.io/github/last-commit/docteurzoidberg/ha-invicta.svg?style=for-the-badge" alt="Last commit"></a>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=docteurzoidberg&repository=ha-invicta&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open in HACS"></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=invicta_winet"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Add the integration"></a>
</p>

<p align="center">
  <img src="docs/images/card.png" alt="The Invicta Lovelace card showing a stove at work" width="460">
</p>

> [!NOTE]
> **Work in progress.** Tested on one stove, an Invicta Fontica 8. This integration is for **Invicta pellet stoves**
> fitted with a WiNET Control module; for other brands, see [other WiNET stoves](#other-winet-stoves).

## ✨ Features

- 🌡️ **Thermostat**: heat / off, set point from 5 to 40 °C in 0.5 °C steps, room temperature.
- 🔥 **On / off** with safeguards: fresh status read first, so the stove is never toggled the wrong way.
- ⚡ **Power** from 2 to 5, and **room fan** from 50 to 100 %.
- 📊 **Status** of the stove (ignition, working, cleaning, stand-by, alarm…) and **alarms**, one sensor each.
- 🔔 **Firmware update** notice when the module offers one.
- 🏠 **100 % local**: Home Assistant talks to the module's own web server, like its built-in web page does.
- 🛟 **Resilient polling**: one request at a time, backs off on errors, recovers on its own.

## 📸 Screenshots

| Device page | Lovelace card, three colours |
|:---:|:---:|
| <img src="docs/images/device.png" alt="Device page in Home Assistant" width="480"> | <img src="docs/images/card-colors.png" alt="Card in red, black and grey" width="320"> |

The card is a separate project: [ha-lovelace-invicta](https://github.com/docteurzoidberg/ha-lovelace-invicta). Version 2.1 of
the integration needs version 2.1 of the card or later (the status and alarms sensors give keys instead of English
texts).

## 🔥 Supported stoves

| Stove | Module product model | Module firmware | Status |
|---|---|---|:---:|
| Invicta Fontica 8 | `L023_1` (model 1) | 0.42 | ✅ tested |
| Other stoves with a WiNET Control module | ? | ? | ❔ untested, reports welcome |

The product model and firmware version are shown on the module's web page (`http://<module IP>/`).

### Other WiNET stoves

The WiNET Control module is fitted to stoves of several brands, whose registers differ. For a brand other than
Invicta, look at an integration made for it, for example
[thermorossi-ha](https://github.com/notarobot63/thermorossi-ha) (Thermorossi) or
[ha-ravelli-smart-wifi](https://github.com/Greite/ha-ravelli-smart-wifi) (Ravelli). Both are in the Marketplace
catalogue.

## 📦 Installation

The integration is not in the Marketplace catalogue yet: add it as a custom repository. The Marketplace is built
into Home Assistant since 2026.11 (it replaces HACS) and is reached from **Settings**.

### Marketplace (recommended)

1. Click the **Open your Home Assistant instance** button above: it opens the Marketplace and offers to add the
   repository. Or, in the Marketplace, add `https://github.com/docteurzoidberg/ha-invicta` with the link button at
   the top (type: integration).
2. Install **Invicta WiNET pellet stove**.
3. Restart Home Assistant.

<details>
<summary>Manual installation</summary>

1. Copy `custom_components/invicta_winet` from this repository into the `custom_components` folder of your Home Assistant
   configuration (create the folder if needed).
2. Restart Home Assistant.

</details>

## ⚙️ Configuration

1. Give the WiNET module a **fixed IP address** (DHCP reservation on your router).
2. Click the **Add integration** button above, or go to **Settings** > **Devices & services** > **Add integration**
   and search for **Invicta WiNET**.
3. Pick the stove's module among the modules found on the network, or enter its IP address. The integration asks the
   module for its identifier (`WINET-` and 8 hexadecimal digits, UDP port 1025) and reads the stove once before
   creating the entry.

Home Assistant also finds WiNET modules by itself when they ask for an address on the network (DHCP host name
`WINET-…`): the stove then shows up under **Discovered** in **Settings** > **Devices & services**.

Several stoves, even of the same model, can be added: each module has its own identifier. When a stove gets a new IP
address, the integration follows it as soon as the module asks for an address again; adding the stove again also
updates the address of its entry.

<details>
<summary>Update from the <code>invicta</code> domain (versions before 2.0)</summary>

The integration moved from the `invicta` domain, taken by a built-in Home Assistant entry from 2026.12, to
`invicta_winet`. Entities are not carried over, so their history is not kept:

1. **Settings** > **Devices & services** > **Invicta** > **Delete**.
2. Delete the `custom_components/invicta` folder (or uninstall the old version from the Marketplace), install this version, and
   restart Home Assistant.
3. Add the stove again, then update dashboards and automations: entity IDs now come from the device name, for
   example `sensor.living_room_stove_status`.

</details>

<details>
<summary>Removal</summary>

**Settings** > **Devices & services** > **Invicta WiNET** > **Delete**, then delete the `custom_components/invicta_winet`
folder (or uninstall from the Marketplace) and restart Home Assistant.

</details>

## 🧩 Entities

<details>
<summary>One device per stove, 25 entities (click to expand)</summary>

| Entity | Type | Details |
|---|---|---|
| Thermostat | `climate` | heat / off, set point 5 to 40 °C in 0.5 °C steps, room temperature |
| On/off | `switch` | turns the stove on and off; shown off in an alarm state |
| Clear alarm | `button` | clears an alarm (the stove then runs its final cleaning and goes off); available only in an alarm state |
| Power control | `number` | power 2 to 5 |
| Room fan | `fan` | 50 to 100 % in 5 % steps (the fan of this stove cannot be switched off) |
| Status | `sensor` (enum) | `off`, `wait_for_flame`, `power_on`, `work`, `brazier_cleaning`, `final_cleaning`, `standby`, `alarm`, `alarm_memory`, shown in the language of Home Assistant (Off, Waiting for flame, Ignition, Heating…) |
| Alarms | `sensor` (enum) | `none`, or the first active alarm as the module web UI shows it (`no_pellets`, `failed_ignition`…), translated; the `active_alarms` attribute lists every active alarm |
| Room temperature, Set point, Power | `sensor` | current values |
| Power on, Heating | `binary_sensor` | stove on (any state but Off, Alarm and Alarm memory), burning at full regime |
| One binary sensor per alarm | `binary_sensor` | extractor malfunction, failed ignition, no pellets, open pellet compartment, thermal safety, smoke over-temperature, smoke probe failure |
| Firmware update | `binary_sensor` | on when the module offers a firmware update (diagnostic) |
| Unknown status | `binary_sensor` | on when the module reports a stove status the integration does not know; when the module cannot be reached, the entities become unavailable instead (diagnostic) |
| Module name, Host, Wi-Fi signal, Module model | `sensor` | diagnostic; the last three are disabled by default |

Entity names are translated (English and French) and shown after the device name, which is the name given to
the WiNET module in its web page (16 characters at most, no accents: the module refuses them). Existing installations keep
their entity IDs. The module firmware version is shown on the device page.

</details>

## 🛠️ How it works

<details>
<summary>Polling, on / off safeguards and alarms</summary>

- **Local polling.** The integration reads the module every 5 seconds (stove status, temperatures, power, alarms,
  then the fan), one request at a time, as the module's own web page does. After a failed read it waits longer
  each time (up to 60 s); entities become unavailable after 3 failures in a row and come back on their own. The
  module status (firmware version and update flag) is read once an hour.
- **On and off are a toggle.** The module has a single "change status" command that flips the stove on or off.
  To avoid flipping it the wrong way, the integration first reads the stove status again (twice, as the module web
  page does), then only sends the command when that fresh state calls for it: "turn on" only when the stove is Off,
  "turn off" only while it lights or heats, never while the state is unknown, in stand-by or during the final
  cleaning, and not a second time until the stove confirms the first one (the switch shows the requested state
  meanwhile). A command that cannot be sent is reported in Home Assistant with the reason. The protocol is handled
  by the [aiowinet](https://github.com/docteurzoidberg/aiowinet/tree/multi-dialect) library.
- **Alarms.** In an alarm state (Alarm, Alarm memory) the stove has stopped burning and waits for the user: it is
  shown off, "turn on" is refused, and the **Clear alarm** button clears the alarm, which starts the final cleaning;
  the stove then goes off and can be lit again.

</details>

## ⚠️ Known limitations

- **Stale values under investigation.** On 2026-11-30 the module kept returning an old stove status to the
  integration for several minutes, and refreshed as soon as its own web page was opened. The cause is being
  investigated.
- **Home Assistant 2026.12** adds a built-in, virtual "Invicta" entry that points to the Palazzetti integration
  (Palazzetti Connection Box, a different module). Search for **Invicta WiNET** when adding the stove.
- Discovery uses a UDP broadcast and DHCP: a module on another network (VLAN) is not found, enter its address
  instead.

## 🧪 Development

The WiNET protocol is handled by the
[aiowinet](https://github.com/docteurzoidberg/aiowinet/tree/multi-dialect) library (a fork of aiopelletstove,
package `aiopelletstove`): requests one at a time, recognition of the module's answer format, guard against a
second on/off toggle. Until it is published on PyPI, `manifest.json` installs it from a GitHub archive at a fixed
commit, pinned to a version of its own (`<archive URL>#aiopelletstove==2.0.0.dev2`): Home Assistant installs it once
and then checks the installed version at each start. Every new library commit used here needs a new version.

<details>
<summary>Tests and fake module</summary>

```bash
pip install -r requirements_test.txt
pytest tests
```

`tests_ha/` runs the integration inside Home Assistant (setup, retry, unload, config flow) with
pytest-homeassistant-custom-component, in a separate environment since that harness pins its own Home Assistant
release:

```bash
pip install -r requirements_test_ha.txt
pytest -p no:cacheprovider tests_ha
```

The CI runs both, `ruff check` and `ruff format --check`, hassfest and the HACS validation.

The tests run against `tests/fake_winet.py`, a fake WiNET module modelled on a real one (registers per category,
command acknowledgements, fault injection, detection of overlapping requests). It can also run on its own, for
example to point a test Home Assistant at it:

```bash
python -m tests.fake_winet --port 18080
```

Never test commands against a real stove you are not watching.

</details>

## 🤝 Contributing

Issues and pull requests are welcome, especially reports from other WiNET stoves: the stove brand and model, the
module product model and firmware version, and what works or not. See [CONTRIBUTING.md](CONTRIBUTING.md).

## 📄 License

[MIT](LICENSE). This project is not affiliated with Invicta or Net Software.
