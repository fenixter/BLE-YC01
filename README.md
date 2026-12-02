# BLE-YC01 / BLE-C600
Home Assistant BLE Integration for the Yieryi BLE-YC01 pool monitor and the
Yieryi BLE-C600 handheld pH/EC/TDS/ORP/temperature tester.

This is a fork of [jdeath/BLE-YC01](https://github.com/jdeath/BLE-YC01) that adds
the BLE-C600. Both devices use the same protocol and frame format.

[![Stargazers repo roster for @jdeath/BLE-YC01](https://git-lister.onrender.com/api/stars/jdeath/BLE-YC01?limit=30)](https://github.com/jdeath/BLE-YC01/stargazers)

Please ask support questions in homeassistant forums: https://community.home-assistant.io/t/pool-monitor-device-yieryi-ble-yc01

I no longer have this device (it died!). I will accept PRs but will not actively develop anymore.

I just made a native integration. This supports built-in bluetooth adapters and ESPHome configured as Bluetooth Proxies. Much more effecient than running/decoding directly in ESPHome.

I did not figure out any of the decoding myself. This leverages all the great work by: @anasm2010, 
@RubenKona, and many others in the above homeassistant thread. 

Please post a PR if can add any capability.

## Supported devices
| Advertised name | Device | Sensors |
| --- | --- | --- |
| `BLE-YC01*` | Yieryi BLE-YC01 pool monitor | pH, EC, salt, TDS, ORP, free chlorine, temperature, battery |
| `BLE-C600*` | Yieryi BLE-C600 tester | pH, EC, salt, TDS, ORP, temperature, battery |

The BLE-C600 has no free chlorine sensor in Home Assistant: it is meant for
nutrient solutions, where the value means nothing. The device model shown in
Home Assistant comes from the advertised name.

Every device also gets a **Last measurement** sensor: the time of the last
successful read.

## Installation
Install this repo in HACS (as a custom repository), then restart Home Assistant.
Switch the tester on near a Bluetooth adapter or ESPHome Bluetooth proxy; it is
discovered automatically. Setting it up does not need the tester to stay on.

## How it works
The integration does not poll on a timer. The tester is switched off most of the
time and only wakes up for a minute or two to take a measurement, so:

1. Home Assistant listens for the device's Bluetooth advertisements (active scanning).
2. When the tester appears, the integration connects, reads one frame and
   disconnects straight away.
3. It repeats the read about every 10 seconds for as long as the tester keeps
   advertising. Only one connection is ever open at a time.
4. When the tester switches off, the reads stop and nothing is retried until it
   advertises again.

Sensors keep their last valid value while the tester is off: they never become
`unavailable` for that reason, and they survive a Home Assistant restart. Use
**Last measurement** to see how fresh the values are, or to trigger automations
on a new measurement.

Setup never fails because the device is off; the integration simply waits for
it. A failed read (for example the tester switching off mid-read) is logged at
debug level and the previous values stay.

The timings are in `custom_components/ble_yc01/const.py`
(`POLL_INTERVAL`, `ADVERTISEMENT_MAX_AGE`, `READ_TIMEOUT`).

Debug logging:
```yaml
logger:
  logs:
    custom_components.ble_yc01: debug
```


[![Star History Chart](https://api.star-history.com/svg?repos=jdeath/BLE-YC01&type=Date)](https://star-history.com/#jdeath/BLE-YC01&Date)
