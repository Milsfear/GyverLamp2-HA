# GyverLamp2 for Home Assistant — v0.3.1

![GyverLamp2](custom_components/gyverlamp2/brand/icon.png)

Unofficial local UDP integration for AlexGyver GyverLamp2 v0.23b. Not compatible with GyverLamp v1 or FieryLedLamp. No cloud or MQTT. Versions 0.1.0, 0.2.2 and 0.2.3 were verified on a real lamp by the project owner. Version 0.3.0 adds local visual alerts; its firmware and HA interface require hardware validation.

## Features and protocol modes

| Feature | Stock | Slave brightness | Extended firmware |
|---|---|---|---|
| On/off, next/previous | Yes | Yes | Yes |
| Preset and connectivity telemetry | Yes | Yes | Yes |
| Named preset selection | Manual count | Manual count | Automatic count |
| Brightness | No | Optimistic | Reported global setting |
| Actual logical power and app/button synchronization | No | No | Yes |
| Effect speed, scale, hue | No | No | Yes |
| Automatic rotation switch | No | No | Yes |
| Brightness, speed, scale, hue sliders | No | No | Yes |
| Firmware version, Wi-Fi RSSI, uptime, off timer, restart | No | No | 0.2.3 firmware |
| Native HS color picker (Color effect only) | No | No | 0.2.3+ firmware |
| Visual alert profiles | No | No | 0.3.0+ firmware |

Stock mode remains the default. In Slave mode the lamp must already have the Slave role in the original app; the integration does not change it. The original firmware only applies the standalone brightness command to slaves. Brightness is the global setting, not a measured LED output; per-preset brightness, power limiting and sensor modes may affect output. Stock power/brightness are optimistic and are not synchronized after physical button/app changes. Do not select Extended until the optional firmware patch is installed and tested.

## Installation through Marketplace / HACS

1. Back up Home Assistant. For manual upgrades, also save the old `custom_components/gyverlamp2` directory.
2. **HA 2026.11 and newer:** Settings → Marketplace → Add from link. Connect GitHub if prompted and enter `https://github.com/Milsfear/GyverLamp2-HA`. Open the repository and install it. **Older HA:** in HACS, open the three-dot menu → Custom repositories, add the same URL with category **Integration**, and download the default branch `main` if no release exists.
3. Do not add this repository under Settings → Apps (Add-on Store). This is an integration, not an app; that screen rejects it as `not a valid app repository`. Restart HA Core if prompted. Both Marketplace and HACS install under `custom_components/gyverlamp2`. Existing v0.1.0 entries can be retained; the domain and existing entity unique IDs are unchanged.

   Local brand icons are included in `custom_components/gyverlamp2/brand/` and are supported by HA 2026.3 and newer. Earlier HA versions can use the integration but may not show its brand icon; a custom repository may also lack its icon in the store catalog before installation.
4. For a new installation: Settings → Devices & services → Add integration → GyverLamp2. Specify the actual lamp IPv4, port (61197 for the original key GL, group 1) and enable heartbeat monitoring. Lamp and HA must share a LAN with UDP broadcasts.
5. For existing entries: Settings → Devices & services → GyverLamp2 → Configure. Set the actual preset count, optional labels (one line per preset, in app order), and protocol mode. Options reload the integration. A count of 0 hides the preset selector in stock/slave modes; extended mode discovers the count.

Alternatively copy **only** `custom_components/gyverlamp2/` from this repository into `/config/custom_components/` and restart HA. Do not copy the firmware, tests or repository metadata into the HA configuration directory. No YAML setup is needed.

## Optional extended firmware (experimental)

Keep the original sketch, settings and a working firmware backup. The extension modifies a **copy** of the original v0.23b Arduino project, not the Home Assistant directory. It preserves the original application protocol and adds a separate LAN-only UDP namespace. The original firmware has no standalone safe speed/scale/hue command or state telemetry; its full configuration packets are not used by this integration, to avoid overwriting the lamp configuration. Weather and text experiments have been retired; the original mobile app remains supported.

1. Copy your working Arduino sketch directory (including all tabs and libraries) into a separate parent directory, keeping the sketch folder name `GyverLamp2`.
2. From the repository root, run `python firmware/apply_patch.py "D:\path\GyverLamp2"` (Windows may use `py` instead of `python`). The script checks the version and anchors before modifying anything and saves a sibling backup. It inserts the extension and authenticated Web OTA tabs, a private per-device credential header, and the required hooks. It does not change your pins, LED count, sensor definitions or firmware EEPROM layout.
3. Compile the patched sketch in Arduino IDE before uploading. For a sealed lamp, see the one-time Wi-Fi migration below. Keep your known-working board/core/library settings and current limit. The extension has not been compiled with ESP8266 Arduino core in this environment. If compiling fails, do not flash; restore the original sketch. To preserve settings, do not select All Flash Contents for this upgrade (same firmware data layout).
4. After flashing, test the original app and touch button first. The app's upstream OTA button is deliberately disabled in the extended build; use local Web OTA for updates. Then set the HA integration's protocol mode to Extended with heartbeat monitoring enabled. Extended entities become available only after valid extension telemetry is received. If it is not received, revert to Stock and restore the original firmware if necessary.

Extended mode reports logical power, including active dawn, and global brightness plus active preset values. Speed, scale and hue are 0–255 settings of the active preset; they only affect modes that use those parameters. Hue is not a universal RGB override. The 0.2.3 integration has a separate brightness slider (1–100%), speed, scale and hue sliders (0–255). Slider changes are coalesced per control and sent after one second without new input, subject to the 650 ms UDP rate limit. Preset-specific commands are discarded if the active preset changes before sending. Values come from firmware telemetry; the global brightness setting can still be limited by per-preset brightness, sensor modes or current limiting.

Firmware 0.2.3 adds a second diagnostic packet, firmware version, RSSI and uptime, a restart button and a local off timer (0 cancels, 1–1440 minutes, lamp must be on; timer is volatile). A separate HS light entity is available only in the original Color effect (effect 2). Hue and saturation map to that preset's color and scale; this does not change all effects into solid color. The two display experiments (weather temperature and text) are removed from the integration; the old protocol's temperature field is reserved and set to 999 in the new firmware.

Configuration and preset changes from the HA extension are saved by the original EEPROM mechanism after 15 seconds of inactivity. The data layout, GL_VERSION, EE_KEY, current limiting and pin configuration are unchanged. Wait at least 20 seconds after the last edit before unplugging or installing firmware. Restart from HA saves current settings before resetting the ESP.

### Upgrade an existing 0.2.2 or 0.2.3 patched sketch

From the repository root, run:

```powershell
py firmware/upgrade_extension.py "D:\path\GyverLamp2"
```

This checks the required hooks, backs up the two extension tabs plus effects.ino and button.ino, and adds alert rendering and touch cancellation hooks. The backup folder is a set of original files, not a complete sketch. It retains the private `ha_ota_config.h`, local hardware settings and original firmware files. Do not run `apply_patch.py` again on a patched sketch. Keep your working 0.2.3 (or 0.2.2) binary as a rollback option. Compile with the same Arduino board, flash layout and libraries; export the sketch binary and upload it using the existing authenticated Web OTA page. Verify the page version and diagnostics after reboot. Sliders work with older extended firmware; diagnostics, color and timer need at least 0.2.3. Alert controls remain unavailable until 0.3.0 alert telemetry arrives. 

## Visual alert mode (0.3.0)

Configure five independent profiles in Settings → Devices & services → GyverLamp2 → Configure → the relevant alert profile. Each has a native RGB picker, brightness, frequency and duration sliders, effect selection and an existing preset selector. Profiles are stored in the HA config entry and changes apply at the next activation.

| Profile | Default color | Effect | Brightness | Frequency | Duration |
|---|---|---|---:|---:|---:|
| Critical | Red | Blink | 80% | 1 Hz | Until stopped |
| Warning | Orange | Pulse | 70% | 0.5 Hz | 30 s |
| Information | Blue | Pulse | 60% | 0.5 Hz | 10 s |
| Success | Green | Double flash | 70% | 0.5 Hz | 5 s |
| Custom | Preset 1 | Preset | 70% | Preset speed | 10 s |

Every profile can use blink, pulse, solid color, double flash or an existing preset. The color and frequency settings are ignored in preset mode; the preset's own speed, scale and color are used. Brightness respects the original FastLED current limit. Blink/pulse frequency is 0.2–2 Hz; double flash is limited to 0.2–1 Hz, with two short flashes at least 500 ms apart. Avoid flashing lights around people sensitive to them.

Each profile has its own switch and five-second test button. The Alert active binary sensor reflects firmware telemetry. A new activation replaces the current profile (latest wins; no queue). Turning off one profile does not stop another. Tests refuse to interrupt an active alert. Duration zero means the alert keeps running locally until explicitly stopped, even if HA or Wi-Fi goes down. A touch click cancels the alert without toggling normal power. A power loss or controller restart clears the alert. Normal power, brightness, preset configuration and EEPROM are not overwritten by an alert; normal scheduling and user commands continue to update the underlying state, which is shown again on exit. The animation restarts/continues according to its original effect, not a pixel-perfect snapshot. No text or icons are used.

Example: use a door sensor's three-minute open trigger to turn on the Critical switch, and its closed trigger to turn that switch off. Replace this illustrative entity ID with the actual switch ID shown in HA.

```yaml
action: switch.turn_on
target:
  entity_id: switch.gyverlamp2_alert_critical
```

```yaml
action: switch.turn_off
target:
  entity_id: switch.gyverlamp2_alert_critical
```

The HA client sends one configuration packet per activation, retries the same token only if acknowledgement is missing, and waits for telemetry; individual flashes do not use UDP. The ESP8266 renders all frames locally. Profiles reside in HA (not ESP flash); active settings are in ESP RAM. The GL_HA and GL_DIAG protocols are retained.

Wire format: start `GL_ALERTC,1,1,profile,effect,rgb,brightness,rate,duration,preset,token`; stop `GL_ALERTC,1,0,profile,token`; state `GL_ALERT,1,profile,token` (0 means inactive). RGB is a packed 24-bit integer, brightness 1–255, rate in tenths of Hz, duration in seconds, preset one-based, token 1–2147483647. Repeating the most recent request token does not restart its timer. Local trusted-LAN UDP is not authenticated or encrypted; do not expose the port to the internet.

## Organized dashboard (integration 0.3.1)

Home Assistant's built-in device page uses fixed categories and automatically sorts its entities. The integration cannot insert arbitrary sections there or place two buttons on the same row. Instead, use the native dashboard card generator; no custom frontend cards or additional HACS repositories are needed. Firmware 0.3.0 remains compatible.

1. In Developer tools → Actions, run `gyverlamp2.dashboard_config` (select the integration entry if multiple lamps are installed). Optionally set `language: ru` or `en`.
2. Copy the returned `yaml` value (the card configuration itself, not the surrounding response).
3. Edit a dashboard → Add card → Manual and paste that YAML. Save.

The card groups the existing controls, previous/next buttons side by side, all five profile switches and test buttons under Alerts, a shortcut to the integration's configuration page, and diagnostics/settings. It uses actual entity IDs from the entity registry; the action does not write to your dashboard. Existing entity IDs and automations are unchanged.

To rename a profile, use the Home Assistant entity settings for its switch; the generator honors a custom entity name. Rename the corresponding test button if desired. To hide unused profiles, disable both their switch and test button in the entity registry (stop any running alert before disabling the switch). Alternatively remove their rows from your dashboard without disabling automation access. Generate a fresh card after changes if you want to update the layout. The configuration shortcut opens the integration page, from which you select Configure and the desired profile.

Alert switches expose saved profile settings as configured_* state attributes (effect, color, brightness, frequency, duration and preset); these describe the next activation, not necessarily the parameters of an already running alert.

## Web OTA (0.2.2 and newer)

The stock firmware downloads a fixed HTTP URL, not a browser-uploaded binary. The patch replaces the unused port-80 WiFiServer with the ESP8266 core's authenticated HTTP update server. After installing the patched sketch, browse to the lamp's LAN IP and /update, sign in as admin with the randomly generated password in the sketch's local ha_ota_config.h, and choose the **firmware** form (never filesystem). Keep this header for subsequent builds; never commit it or the private compiled binary. The server handles requests only in connected station mode. HTTP is not encrypted: use only a trusted LAN and never expose the port to the internet. Original app control, touch input, GL_VERSION, EE_KEY and the config structs remain unchanged; the app's original upstream update command is disabled.

### One-time Wi-Fi migration from stock firmware (advanced)

Only proceed with a known-working sketch, successful ESP8266 compilation, same flash size/layout, board/core, pins, LED count, current limit, GL_VERSION and EE_KEY. Save your app settings/presets, and wait at least 40 seconds after changes so EEPROM writes finish. A full flash backup needs serial access; there is no remote dump here. A failed OTA may require USB recovery. If that risk is unacceptable, install via USB once instead.

1. Patch a clean copy of your current sketch with firmware/apply_patch.py. Export the compiled **sketch** binary with Arduino IDE (Sketch > Export Compiled Binary). Do not use a full flash dump or filesystem binary.
2. On the laptop, start the dedicated temporary HTTP server on the laptop's actual LAN IP. Example (replace the addresses and path):
   
   py firmware/bootstrap_ota.py --bind 192.168.1.10 --lamp-ip 192.168.1.20 --file "D:\path\GyverLamp2.ino.bin"

   Allow inbound TCP 80 only from your lamp on a trusted LAN. If port 80 is busy, stop and resolve the conflict first. The server accepts only the stock firmware path /GL2_latest.bin, the selected lamp IP, and ESP8266 update headers. It checks flash size and free OTA space, and returns a Content-Length and MD5. It does not send the update command.
3. In your own LAN DNS resolver create a temporary DNS rewrite ota.alexgyver.ru -> laptop IP. Confirm the lamp uses that resolver and the rewrite resolves to your laptop. Do not use this method if DNS routing is uncertain. This rewrite can affect other devices on the LAN, so do not update any other lamp during the migration.
4. With the lamp ON, connected in Local mode and NTP working, send the original unicast UDP command GL,0,12,0 to its normal UDP port. This selects the stock GL2_latest.bin path. The lamp downloads the local binary and should reboot. Watch the server log. A completed transfer is not proof of installation. Do not cut power.
5. Check the lamp's LAN IP in a browser, authenticate, test /update, the original mobile app, button, matrix, and HA Extended mode. Immediately remove the temporary DNS rewrite and firewall exception, and stop the temporary server whether the attempt succeeds or fails. If the server receives no request, do not repeatedly trigger updates; check the DNS/NTP/port configuration first.
For troubleshooting a failed migration, restart the helper with the same arguments plus `--probe-only`. It returns HTTP 304 without sending firmware and logs the current sketch size, MD5, SDK version, and local binary MD5. The stock command still sets its EEPROM update flag and briefly clears the LEDs. Verify the temporary DNS rewrite before invoking the stock update command, then remove it and stop the server. An MD5 mismatch alone is not proof of failure if the updater changes flash header bytes or the file contains extra padding.

6. Subsequent builds: reuse your patched sketch and private header, export the compiled sketch binary with the original flash layout, and upload via /update directly. No temporary DNS server is needed again. Recheck the app and HA after every update.

EEPROM preservation is expected when the exact flash layout and data structures remain unchanged, not guaranteed. USB installation and browser OTA were verified with 0.2.2. The stock DNS migration transferred the binary but did not install it in that test; use USB for the initial installation if necessary. The 0.3.0 build must be tested separately.

## Protocol notes and limitations

- Heartbeat `GL_ONL0` means preset 1. It is not proof of illumination. Offline timeout: 15 seconds. Stock command rate is limited to one every 650 ms. UDP delivery is not guaranteed. Stock next/previous requires the lamp to be on; preset selection uses verified sequential moves and needs the actual preset count and disabled auto-rotation. Direct original preset command is intentionally avoided because of its interaction with clock fallback. Stock power commands may cancel active timers instead of changing power.
- Optional extension reports `GL_HA,1,power,preset,count,brightness,speed,scale,hue,rotation,temp` (one-based preset; 999 means missing temperature). Firmware 0.2.3 additionally sends `GL_DIAG,1,version,rssi,uptime_seconds,preset,effect,timer_minutes`. Commands use `GL_HAC,<field>,<value>`. The original firmware ignores this namespace. Source IP filtering is not authentication. Do not expose UDP externally; keep the lamp on a trusted LAN.
- Do not use the stock slave brightness mode if the lamp is a Master. An actual Master in the same group may override settings. The stock brightness command has no feedback.
- No MQTT, no full weather forecast, no RGB picker, no automatic acquisition of app preset labels. Names are user-maintained. No automatic firmware flashing or OTA from this integration.

## Development and testing

`python -m unittest discover -s tests -v` — protocol, UDP loopback and patch-anchor tests using synthetic sketch fragments. The suite includes slider debounce, preset-change cancellation, diagnostic parsing, alert profiles and acknowledgement/retry tests, and upgrade preservation tests. Compile and validate each firmware build on ESP8266; validate entity behavior in a live HA instance.

Upstream: https://github.com/AlexGyver/GyverLamp2 (firmware/GyverLamp2: parsing.ino, 0_func.ino, effects.ino, presetManager.ino, data.h). This repository only includes the independently written Home Assistant integration and optional extension/patch tool, not the upstream firmware. Not affiliated with AlexGyver or HACS.
