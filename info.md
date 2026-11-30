Local control of pellet stoves fitted with a **WiNET Control** Wi-Fi module (tested on an Invicta Fontica 8):
thermostat, on/off, power, room fan, status, alarms and firmware update notice, polled every 5 seconds without any
cloud.

{% if not installed %}
## Installation

1. Click install, then restart Home Assistant.
1. Go to **Settings** > **Devices & services** > **Add integration** and search for **Invicta**.
1. Enter the IP address of the WiNET module (give it a fixed address on your router first).

{% endif %}

See the [README](https://github.com/docteurzoidberg/ha-invicta#readme) for the entities, the known limitations
and how on/off is handled.
