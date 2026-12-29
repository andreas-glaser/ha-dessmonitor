# DessMonitor / ShineMonitor for Home Assistant

**Local or cloud monitoring for Eybond-collector solar inverters.**

[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)
[![hacs][hacsbadge]][hacs]
[![HACS Action][hacs-action-shield]][hacs-action]
[![Hassfest][hassfest-shield]][hassfest]

Monitor your solar inverter and configure supported settings in Home Assistant through **DessMonitor** or **ShineMonitor**. Use the same account as SmartESS, SmartClient for Solar, or a compatible rebranded app.

- Track solar production, battery status, grid use, and inverter health across multiple devices.
- Adjust supported charging priorities, battery settings, and current limits from dashboards and automations.
- Discover devices on your cloud account and set up the integration through the UI.
- Read telemetry **locally** off the collector on your own network, every few seconds, with no cloud round trip. Available on compatible hardware; hybrid mode keeps the cloud as a fallback.
- Change inverter settings **over the local link**, where the inverter reports the setting and confirms the change. Off by default, on PI30, PI18 and some SMG inverters; see [writing settings over the local link](docs/LOCAL_MODE.md#writing-settings-over-the-local-link).

## Contents

- [Platforms and mobile apps](#platforms-and-mobile-apps)
- [Supported inverters](#supported-inverters)
- [Installation](#installation)
- [Configuration](#configuration)
- [Sensors and inverter settings](#sensors-and-inverter-settings)
- [Screenshots](#screenshots)
- [Energy Dashboard](#energy-dashboard)
- [Automation example](#automation-example)
- [Troubleshooting](#troubleshooting)
- [Security and privacy](#security-and-privacy)
- [Support and contributing](#support-and-contributing)

## Platforms and Mobile Apps

Choose **DessMonitor (default)** or **ShineMonitor** as the account platform during setup. Find the mobile app you use to see which platform it belongs to:

| Mobile app | Account platform | Android | iOS |
|---|---|---|---|
| SmartESS | [DessMonitor](https://www.dessmonitor.com/) | [Google Play](https://play.google.com/store/apps/details?id=com.eybond.smartclient.ess) | [App Store](https://apps.apple.com/us/app/smartess/id1334656760) |
| SmartClient for Solar | [ShineMonitor](https://www.shinemonitor.com/) | [Google Play](https://play.google.com/store/apps/details?id=com.eybond.smartclient) | [App Store](https://apps.apple.com/us/app/smartclient-for-solar/id1070155085) |
| WatchPower (Wi-Fi) | [DessMonitor](https://www.dessmonitor.com/) (see note) | [Google Play](https://play.google.com/store/apps/details?id=wifiapp.volfw.watchpower) | [App Store](https://apps.apple.com/us/app/watchpower/id1487569321) |
| Energy-Mate | [DessMonitor](https://www.dessmonitor.com/) (see note) | [Google Play](https://play.google.com/store/apps/details?id=com.eybond.smartclient.energymate) | [App Store](https://apps.apple.com/us/app/energy-mate/id1672569936) |
| Fronus Solar | [DessMonitor](https://www.dessmonitor.com/) (see note) | [Google Play](https://play.google.com/store/apps/details?id=com.eybond.fronussolar) | No current listing verified |

SmartClient for Solar is listed as **SmartClient** on Google Play.

**One vendor, two portals:** both platforms are run by Shenzhen Eybond, which also makes the Wi-Fi and GPRS collectors. [dessmonitor.com](https://www.dessmonitor.com/) is their SmartESS platform and [shinemonitor.com](https://www.shinemonitor.com/) their SmartClient platform, and the integration speaks one API against two hostnames. Your choice here selects which platform holds your account, not a different protocol or feature set.

**Other Eybond platforms:** Eybond runs portals for other product lines too, such as SmartLamp (`lampmonitor.com`) for lighting and SmartValue (`valueclouds.com`) for brand-operated deployments. Only DessMonitor and ShineMonitor carry solar and storage accounts, and setup can reach only those two hostnames, so an account held anywhere else cannot be configured. If your app signs you in at some other website, please open an issue naming that site rather than assuming one of these two platforms.

**Rebranded app compatibility:** For WatchPower (Wi-Fi), Energy-Mate, and Fronus Solar, first check that your account signs in at [dessmonitor.com](https://www.dessmonitor.com/) and shows your collector. If it does, choose DessMonitor in setup. The app name alone does not confirm compatibility. The WatchPower links above are for Wi-Fi monitoring, not the separate WatchPower BLE app.

<a id="current-device-support"></a>

## Supported Inverters

The device profiles include known models from ANENJI, Axpert, BYD, EASUN, Felicity Solar, MUST, Novopal, PowMr, PV1800, SILA, SRNE, and WKS.

**Known models:** ANENJI 5KW 48V Hybrid Solar Inverter, ANENJI ANJ-6200W-48PL-WIFI, ANENJI ANJ-HHS-11KW-48V, ANENJI ANJ-HHS-11KW-48V-WIFI, ANENJI ANJ-11KW-48V-W-P, Axpert MKS IV 5600VA, BYD BYD-S-1P5K-2M, EASUN 6.2KW Hybrid Solar Inverter, EASUN 8KWA, EASUN 11KWA, EASUN hybrid (devcode 2341), Enertik IVM-3K-24, iSolar SMH-III 6.2 kW, JSD Solar 5.5 kW 48 V hybrid, Kstar KSG 5K DM, Maxsky EM11000 11kW 48V, Aninerel 6.2KW 48V, Aninerel 4.2KW 24V, MPPT24V-60A-5000W, MUST PH18 5.5KW, MUST PH19-6048 EXP, Novopal NP35PEU24, Panther Solar PES-3000TL-SS, PowMr MPS-V plus 3.5 kW, PowMr POW-HVM6.2K-48V-LIP, PowMr POW-HVM6.2M-48V-N, PV1800 MD PV18-5048 VHM 5 kW 48 V, SILA MAX 7200MH, SPI-12K-H3 (ASF48120S260-H) 12 kW three-phase, SRNE SR-EOV24-3.5K-5KWh, WKS Evo MAX II 10kVA 48V, Windon LT21HD, ZAMDON all-in-one off-grid.

Devcodes 518, 567, 632, 659, 684, 752 and 4743 cover grid-connected PV inverters, which report strings, AC export and energy counters but no battery, charger or priority settings; devcode 567 is three-phase with up to four trackers and twenty strings, and devcode 659 is three-phase measured per phase. Other profiles cover rebranded Axpert PI18 inverters and units whose exact model is not yet recorded. See the [device support reference](custom_components/dessmonitor/device_support/README.md#currently-supported-collectors) for the full devcode list and known pairings.

**Felicity Solar IVEM5048 (devcode 2490)** supports read-only cloud telemetry for utility input, operating mode, BMS SOC, power flow, and PV and load energy. See the [Felicity device notes](custom_components/dessmonitor/device_support/README.md#felicity-solar-ivem5048-devcode-2490). Firmware 1.401 also supports local BMS SOC and load percentage. See [local driver notes](docs/LOCAL_MODE.md#supported-read-only-drivers).

Sensors, cloud controls, and local monitoring depend on the inverter and collector model. A listed model does not imply support for every feature or local protocol. Unrecognized devices may expose basic readings without model-specific names or value mappings. If a reading or a setting is missing, Home Assistant raises a **Repairs** card naming the devcode and how many readings are unmapped, and **Download diagnostics**, on the integration entry or on the inverter's own device page, produces the file needed to add them, with credentials and identifiers removed. See the [support request guide](docs/ADDING_DEVCODES.md#request-support).

## Installation

Requires **Home Assistant 2024.1.0 or newer**. Cloud and hybrid modes need an internet connection and a DessMonitor or ShineMonitor account that shows your inverter. Local-only mode needs compatible hardware and fixed private LAN addresses; see the [local setup requirements](docs/LOCAL_MODE.md#before-setup).

### Marketplace or HACS (recommended)

Home Assistant 2026.11 folded HACS into the core software as **Marketplace**, at Settings > Marketplace. An existing HACS installation migrates by itself on the first start after that update, and this integration is downloaded the same way from either.

Use this button to open the repository:

[![Open this repository in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=andreas-glaser&repository=ha-dessmonitor&category=Integration)

Alternatively add `https://github.com/andreas-glaser/ha-dessmonitor` by hand, with category **Integration**: in Marketplace through **Add from link** in the upper right, or in HACS as a custom repository.

1. Find **DessMonitor / ShineMonitor (Local & Cloud)** and download the latest stable release.
2. Restart Home Assistant. Marketplace does not need a restart to install, but it does need one to load a new version of an integration.
3. Continue with [Configuration](#configuration).

Pressing **Update** installs the latest *stable* release. If you are testing a release candidate, see [the installation steps for one](docs/RELEASE_CANDIDATES.md#install-the-rc-manually) instead - an update overwrites it.

### Manual installation

1. Download `ha-dessmonitor.zip` from the [latest stable release](https://github.com/andreas-glaser/ha-dessmonitor/releases/latest).
2. Extract its contents into `config/custom_components/dessmonitor/`. The folder should contain `manifest.json` directly.
3. Restart Home Assistant, then continue with [Configuration](#configuration).

## Configuration

Go to **Settings > Devices & Services > Add Integration**, search for **DessMonitor**, and choose a connection mode:

| Mode | Monitoring | Inverter settings |
|---|---|---|
| Cloud API | Reads from the selected platform | Supported controls through the cloud |
| Cloud API + preferred local telemetry | Prefers local readings, with cloud fallback | Through the cloud, or over the local link where the two can be paired |
| Local network only | Reads directly from compatible collectors; no account required | The settings the inverter reports, once local control is turned on |

### Cloud account

For cloud or hybrid mode, enter:

- **Account platform:** DessMonitor or ShineMonitor, matching the website where your account shows the collector. See the [app table](#platforms-and-mobile-apps) if unsure.
- **Username and password:** Your account credentials.
- **Company key:** Leave the default unless your installer provides a different key.
- **Update interval:** Start with the default of 5 minutes.

For hybrid or local-only mode, follow the [local and hybrid setup guide](docs/LOCAL_MODE.md). It covers supported protocols, collector discovery, fixed addresses, and required firewall rules. Existing cloud users can enable preferred local telemetry while keeping their entity IDs and history.

### Update intervals

Cloud polling is configurable from **1 to 60 minutes**, with a **5-minute default**. Polling more often does not make the platform collect new readings faster. DessMonitor offers a collection-acceleration option on eligible accounts; check your account for availability and current pricing before choosing a 1-minute interval.

Local polling is configurable from **2 to 60 seconds** on compatible hardware. To change polling or connection options after setup, open the integration under **Settings > Devices & Services** and choose **Configure**.

## Sensors and Inverter Settings

### Available sensors

The exact entities and units vary by device. Common readings include:

| Category | Examples |
|---|---|
| Power | Inverter output, solar/PV, battery, grid, PV charging, and AC charging (W or kW); apparent output power (VA) |
| Electrical | Battery, solar, and output voltages (V); charging and output currents (A); grid and output frequency (Hz) |
| Energy | Energy Today and Energy Total (kWh), where reported by the device |
| Status | Load percentage, operating mode, connectivity, and inverter temperatures |
| Per output leg | On split-phase and dual-output collectors, Output L1/L2 power, apparent power, voltage, current, and load percentage, alongside the summed totals |
| Provenance | `Data Source` shows `Cloud`, `Local`, or `Cached Cloud` per device, and `Timestamp` shows when that device last answered |
| Freshness | `Last Reading Received` is a diagnostic sensor carrying when this integration last saw that device report something new, on your own clock |

Diagnostic sensors can also show configured values such as output priority, charger source priority, and output voltage. These are disabled by default. To enable one, open the inverter's device page under **Settings > Devices & Services > DessMonitor**, select the disabled entity, and enable it in its settings.

### Device Configuration Entities

In cloud and hybrid modes, supported settings appear as **select**, **number**, **button**, **time**, and **text** entities on the inverter's device page. You can also use them in dashboards and automations.

| Entity type | Examples, when supported |
|---|---|
| Select | Output priority, charger source priority, battery type, buzzer, output voltage/frequency, backlight, and power saving |
| Number | Charging voltage targets, maximum charging currents, low-voltage and SOC protection thresholds, and equalization timing |
| Button | Clear records, reset user settings, start equalization charging, and exit fault mode |
| Time | Daily schedule boundaries such as secondary charging and output priority start and end times, in the inverter's own local time |
| Text | The inverter's wall clock, as a `YYYY-MM-DD HH:MM:SS` calendar string, with no timezone conversion |

Available controls, options, and numeric ranges come from the device. Control discovery runs in the background, so settings may appear after the first sensor readings.

Changes go through the cloud API by default. A cloud write is accepted by the platform whether or not the inverter applies it, which the platform never reports. Local control is the opposite: the inverter acknowledges the command and then reports the new value, so a change is only shown as done once it is confirmed. It is off by default, covers the settings the inverter reports on the PI30 and PI18 protocols and the two priorities on some SMG inverters, and adds no entities to a hybrid installation - there it only carries the write for a control that can be paired with a local setting, falling back to the cloud. See [writing settings over the local link](docs/LOCAL_MODE.md#writing-settings-over-the-local-link).

## Screenshots

![DessMonitor integration overview](docs/assets/screenshot1.png)

![Device details and sensors](docs/assets/screenshot2.png)

## Energy Dashboard

Open **Settings > Dashboards > Energy** and choose sensors that measure the appropriate energy flow:

- Use an **energy sensor in kWh** for solar production, grid import/export, or battery charge/discharge totals. Check what the sensor represents on your device; not every model exposes all these totals.
- Use **power sensors in W or kW** only in fields that explicitly accept power. They measure the current rate, not accumulated energy.
- If the device only reports power, Home Assistant's [Integral helper](https://www.home-assistant.io/integrations/integration/) can estimate energy over time. Grid import/export and battery charge/discharge need separate directional totals; a single signed net-power reading does not provide both.

See Home Assistant's [Energy Dashboard requirements](https://www.home-assistant.io/docs/energy/faq/) if a sensor does not appear in the selector.

## Automation Example

This automation creates a Home Assistant notification when inverter load rises above 90%. Paste it into an automation's YAML editor and replace the example entity ID with your load sensor:

```yaml
alias: "Inverter high load alert"
trigger:
  - platform: numeric_state
    entity_id: sensor.inverter_1_load_percentage
    above: 90
action:
  - service: persistent_notification.create
    data:
      title: "High inverter load"
      message: "Inverter load is {{ states('sensor.inverter_1_load_percentage') }}%."
mode: single
```

The trigger fires when the reading crosses the threshold. Adjust the threshold to suit your system. You can also build automations with supported inverter setting entities in Home Assistant's automation editor.

## Troubleshooting

| Problem | What to check |
|---|---|
| Integration not found | Confirm `config/custom_components/dessmonitor/manifest.json` exists, restart Home Assistant, and check **Settings > System > Logs**. |
| Authentication fails | Confirm the account works on the selected platform's website, then check the username, password, and company key. |
| No cloud devices or sensors | Confirm the website shows your collector and live readings. Review the logs for device discovery or unsupported-devcode messages. |
| Cloud readings are stale | Compare with the website's latest readings. Check connectivity to `api.dessmonitor.com` for DessMonitor or `ios.shinemonitor.com` for ShineMonitor. A shorter polling interval cannot refresh stale upstream data. The `Last Reading Received` sensor says when that device last reported something new; an automation can refuse to act on readings older than it is willing to trust. |
| Local connection fails or falls back to cloud | Follow the [local troubleshooting guide](docs/LOCAL_MODE.md#troubleshooting) for network and protocol checks. Cloud support alone does not establish local compatibility. |
| Settings are missing | Confirm you use cloud or hybrid mode, allow background discovery to finish, and check the logs. Controls depend on what the device exposes. |
| Diagnostic sensors are missing | Check disabled entities on the device page; see [Available sensors](#available-sensors). |
| One inverter's readings look stale while others update | A device the cloud API failed to answer for keeps its last readings and reports `Data Source` `Cached Cloud`; its `Timestamp` shows when the cloud last answered. A device the API stops listing is removed instead. |
| Reporting a problem | Open the inverter's device page under **Settings > Devices & Services > DessMonitor** and select **Download diagnostics**. For anything about local mode, the local link, or a control that will not hold, take the download on the **integration entry** instead - it carries the local transports, their session timings and the write history, which the device download does not. Review either file for serial numbers and other personal details before attaching it to an issue. |

### Debug Logging

Add the following to `configuration.yaml`, merging it into an existing `logger:` section if present:

```yaml
logger:
  logs:
    custom_components.dessmonitor: debug
```

Restart Home Assistant and reproduce the problem, then review **Settings > System > Logs**. Remove the debug setting when finished. Before sharing logs, check for credentials, tokens, serial numbers, and other personal details and redact them.

## Security and Privacy

Cloud authentication and setting changes use the selected platform's HTTPS API. The integration stores account credentials in Home Assistant and renews authentication tokens according to the expiry returned by the platform. Protect your Home Assistant configuration and backups as they contain sensitive account data.

There is no project-operated data collection. Local monitoring connects to configured private collector addresses; follow the [networking and security guidance](docs/LOCAL_MODE.md#before-setup) and do not expose collector ports to the internet.

## Support and Contributing

For help, [open a GitHub issue](https://github.com/andreas-glaser/ha-dessmonitor/issues) with your integration version, inverter and collector models, connection mode, and relevant redacted logs. For an unsupported device, use the [device support request guide](docs/ADDING_DEVCODES.md#request-support), which explains how to collect a redacted analysis. Please keep passwords and tokens out of issues and attachments.

Bug fixes, device reports, documentation improvements, and translations are welcome. Thanks to everyone who tests hardware and shares findings.

- [Contributing guide](CONTRIBUTING.md): development setup, scoped checks, and pull requests.
- [CLI guide](tools/cli/README.md): account discovery, device analysis, and API exploration.
- [Adding device support](docs/ADDING_DEVCODES.md): create and validate a device profile.
- [Device support reference](custom_components/dessmonitor/device_support/README.md): supported devcodes and their mappings.
- [Home Assistant Community](https://community.home-assistant.io/): broader Home Assistant discussion.

## Contributors

Most releases here rest on somebody running a probe against their own inverter, or taking a diagnostics download during a vendor outage at six in the morning. Both kinds of contribution are listed, and the lists are regenerated from the GitHub API and the changelog's own credits rather than kept by hand.

<!-- contributors:start -->

### Code

<table>
  <tr>
    <td align="center"><a href="https://github.com/mmchokor"><img src="https://github.com/mmchokor.png?size=64" width="64" height="64" alt="mmchokor" /><br /><sub>mmchokor</sub></a></td>
    <td align="center"><a href="https://github.com/jay0x"><img src="https://github.com/jay0x.png?size=64" width="64" height="64" alt="jay0x" /><br /><sub>jay0x</sub></a></td>
    <td align="center"><a href="https://github.com/gander88"><img src="https://github.com/gander88.png?size=64" width="64" height="64" alt="gander88" /><br /><sub>gander88</sub></a></td>
    <td align="center"><a href="https://github.com/statvms"><img src="https://github.com/statvms.png?size=64" width="64" height="64" alt="statvms" /><br /><sub>statvms</sub></a></td>
    <td align="center"><a href="https://github.com/frenck"><img src="https://github.com/frenck.png?size=64" width="64" height="64" alt="frenck" /><br /><sub>frenck</sub></a></td>
    <td align="center"><a href="https://github.com/xxvetalxx"><img src="https://github.com/xxvetalxx.png?size=64" width="64" height="64" alt="xxvetalxx" /><br /><sub>xxvetalxx</sub></a></td>
  </tr>
</table>

### Reports, measurements and evidence

Everyone the changelog credits for a report, a diagnostics
download, a probe run against their own inverter, or a
measurement that settled a question.

<table>
  <tr>
    <td align="center"><a href="https://github.com/alejandroarbo-cloud"><img src="https://github.com/alejandroarbo-cloud.png?size=64" width="64" height="64" alt="alejandroarbo-cloud" /><br /><sub>alejandroarbo-cloud</sub></a></td>
    <td align="center"><a href="https://github.com/DennisAppelman"><img src="https://github.com/DennisAppelman.png?size=64" width="64" height="64" alt="DennisAppelman" /><br /><sub>DennisAppelman</sub></a></td>
    <td align="center"><a href="https://github.com/DastardlyBaker"><img src="https://github.com/DastardlyBaker.png?size=64" width="64" height="64" alt="DastardlyBaker" /><br /><sub>DastardlyBaker</sub></a></td>
    <td align="center"><a href="https://github.com/albertdb"><img src="https://github.com/albertdb.png?size=64" width="64" height="64" alt="albertdb" /><br /><sub>albertdb</sub></a></td>
    <td align="center"><a href="https://github.com/TBRoach"><img src="https://github.com/TBRoach.png?size=64" width="64" height="64" alt="TBRoach" /><br /><sub>TBRoach</sub></a></td>
    <td align="center"><a href="https://github.com/vyore1980"><img src="https://github.com/vyore1980.png?size=64" width="64" height="64" alt="vyore1980" /><br /><sub>vyore1980</sub></a></td>
    <td align="center"><a href="https://github.com/andreausu"><img src="https://github.com/andreausu.png?size=64" width="64" height="64" alt="andreausu" /><br /><sub>andreausu</sub></a></td>
    <td align="center"><a href="https://github.com/devneok"><img src="https://github.com/devneok.png?size=64" width="64" height="64" alt="devneok" /><br /><sub>devneok</sub></a></td>
    <td align="center"><a href="https://github.com/Neohova"><img src="https://github.com/Neohova.png?size=64" width="64" height="64" alt="Neohova" /><br /><sub>Neohova</sub></a></td>
    <td align="center"><a href="https://github.com/nasko77"><img src="https://github.com/nasko77.png?size=64" width="64" height="64" alt="nasko77" /><br /><sub>nasko77</sub></a></td>
  </tr>
  <tr>
    <td align="center"><a href="https://github.com/banyaigabor-web"><img src="https://github.com/banyaigabor-web.png?size=64" width="64" height="64" alt="banyaigabor-web" /><br /><sub>banyaigabor-web</sub></a></td>
    <td align="center"><a href="https://github.com/Unkie-NL"><img src="https://github.com/Unkie-NL.png?size=64" width="64" height="64" alt="Unkie-NL" /><br /><sub>Unkie-NL</sub></a></td>
    <td align="center"><a href="https://github.com/Alixgrim"><img src="https://github.com/Alixgrim.png?size=64" width="64" height="64" alt="Alixgrim" /><br /><sub>Alixgrim</sub></a></td>
    <td align="center"><a href="https://github.com/ebolysoft-sl"><img src="https://github.com/ebolysoft-sl.png?size=64" width="64" height="64" alt="ebolysoft-sl" /><br /><sub>ebolysoft-sl</sub></a></td>
    <td align="center"><a href="https://github.com/Vovchykd"><img src="https://github.com/Vovchykd.png?size=64" width="64" height="64" alt="Vovchykd" /><br /><sub>Vovchykd</sub></a></td>
    <td align="center"><a href="https://github.com/yurkila"><img src="https://github.com/yurkila.png?size=64" width="64" height="64" alt="yurkila" /><br /><sub>yurkila</sub></a></td>
    <td align="center"><a href="https://github.com/DmitryKudashev"><img src="https://github.com/DmitryKudashev.png?size=64" width="64" height="64" alt="DmitryKudashev" /><br /><sub>DmitryKudashev</sub></a></td>
    <td align="center"><a href="https://github.com/Position59"><img src="https://github.com/Position59.png?size=64" width="64" height="64" alt="Position59" /><br /><sub>Position59</sub></a></td>
    <td align="center"><a href="https://github.com/spintexroad"><img src="https://github.com/spintexroad.png?size=64" width="64" height="64" alt="spintexroad" /><br /><sub>spintexroad</sub></a></td>
    <td align="center"><a href="https://github.com/eimantasq"><img src="https://github.com/eimantasq.png?size=64" width="64" height="64" alt="eimantasq" /><br /><sub>eimantasq</sub></a></td>
  </tr>
  <tr>
    <td align="center"><a href="https://github.com/ballhtml"><img src="https://github.com/ballhtml.png?size=64" width="64" height="64" alt="ballhtml" /><br /><sub>ballhtml</sub></a></td>
    <td align="center"><a href="https://github.com/onslaugh2"><img src="https://github.com/onslaugh2.png?size=64" width="64" height="64" alt="onslaugh2" /><br /><sub>onslaugh2</sub></a></td>
    <td align="center"><a href="https://github.com/clubdeportivotenisitas"><img src="https://github.com/clubdeportivotenisitas.png?size=64" width="64" height="64" alt="clubdeportivotenisitas" /><br /><sub>clubdeportivotenisitas</sub></a></td>
    <td align="center"><a href="https://github.com/hendrikt1479"><img src="https://github.com/hendrikt1479.png?size=64" width="64" height="64" alt="hendrikt1479" /><br /><sub>hendrikt1479</sub></a></td>
    <td align="center"><a href="https://github.com/zaSeplos"><img src="https://github.com/zaSeplos.png?size=64" width="64" height="64" alt="zaSeplos" /><br /><sub>zaSeplos</sub></a></td>
    <td align="center"><a href="https://github.com/HVSik"><img src="https://github.com/HVSik.png?size=64" width="64" height="64" alt="HVSik" /><br /><sub>HVSik</sub></a></td>
    <td align="center"><a href="https://github.com/trentas"><img src="https://github.com/trentas.png?size=64" width="64" height="64" alt="trentas" /><br /><sub>trentas</sub></a></td>
    <td align="center"><a href="https://github.com/mathispp"><img src="https://github.com/mathispp.png?size=64" width="64" height="64" alt="mathispp" /><br /><sub>mathispp</sub></a></td>
    <td align="center"><a href="https://github.com/vrabi-cv"><img src="https://github.com/vrabi-cv.png?size=64" width="64" height="64" alt="vrabi-cv" /><br /><sub>vrabi-cv</sub></a></td>
    <td align="center"><a href="https://github.com/pletik11-sketch"><img src="https://github.com/pletik11-sketch.png?size=64" width="64" height="64" alt="pletik11-sketch" /><br /><sub>pletik11-sketch</sub></a></td>
  </tr>
  <tr>
    <td align="center"><a href="https://github.com/pivanet"><img src="https://github.com/pivanet.png?size=64" width="64" height="64" alt="pivanet" /><br /><sub>pivanet</sub></a></td>
    <td align="center"><a href="https://github.com/realjohndo"><img src="https://github.com/realjohndo.png?size=64" width="64" height="64" alt="realjohndo" /><br /><sub>realjohndo</sub></a></td>
    <td align="center"><a href="https://github.com/shanidks"><img src="https://github.com/shanidks.png?size=64" width="64" height="64" alt="shanidks" /><br /><sub>shanidks</sub></a></td>
    <td align="center"><a href="https://github.com/FifoTheHein"><img src="https://github.com/FifoTheHein.png?size=64" width="64" height="64" alt="FifoTheHein" /><br /><sub>FifoTheHein</sub></a></td>
    <td align="center"><a href="https://github.com/infordbf"><img src="https://github.com/infordbf.png?size=64" width="64" height="64" alt="infordbf" /><br /><sub>infordbf</sub></a></td>
    <td align="center"><a href="https://github.com/sabiwa"><img src="https://github.com/sabiwa.png?size=64" width="64" height="64" alt="sabiwa" /><br /><sub>sabiwa</sub></a></td>
    <td align="center"><a href="https://github.com/olegvsh"><img src="https://github.com/olegvsh.png?size=64" width="64" height="64" alt="olegvsh" /><br /><sub>olegvsh</sub></a></td>
    <td align="center"><a href="https://github.com/starpoltava15-netizen"><img src="https://github.com/starpoltava15-netizen.png?size=64" width="64" height="64" alt="starpoltava15-netizen" /><br /><sub>starpoltava15-netizen</sub></a></td>
    <td align="center"><a href="https://github.com/respira-crece-lidera"><img src="https://github.com/respira-crece-lidera.png?size=64" width="64" height="64" alt="respira-crece-lidera" /><br /><sub>respira-crece-lidera</sub></a></td>
    <td align="center"><a href="https://github.com/ufika"><img src="https://github.com/ufika.png?size=64" width="64" height="64" alt="ufika" /><br /><sub>ufika</sub></a></td>
  </tr>
  <tr>
    <td align="center"><a href="https://github.com/v7"><img src="https://github.com/v7.png?size=64" width="64" height="64" alt="v7" /><br /><sub>v7</sub></a></td>
    <td align="center"><a href="https://github.com/blihtar"><img src="https://github.com/blihtar.png?size=64" width="64" height="64" alt="blihtar" /><br /><sub>blihtar</sub></a></td>
    <td align="center"><a href="https://github.com/arasuludag"><img src="https://github.com/arasuludag.png?size=64" width="64" height="64" alt="arasuludag" /><br /><sub>arasuludag</sub></a></td>
    <td align="center"><a href="https://github.com/Dymyk"><img src="https://github.com/Dymyk.png?size=64" width="64" height="64" alt="Dymyk" /><br /><sub>Dymyk</sub></a></td>
    <td align="center"><a href="https://github.com/Obibokhomie"><img src="https://github.com/Obibokhomie.png?size=64" width="64" height="64" alt="Obibokhomie" /><br /><sub>Obibokhomie</sub></a></td>
    <td align="center"><a href="https://github.com/mullerpetr76"><img src="https://github.com/mullerpetr76.png?size=64" width="64" height="64" alt="mullerpetr76" /><br /><sub>mullerpetr76</sub></a></td>
    <td align="center"><a href="https://github.com/Rybriz"><img src="https://github.com/Rybriz.png?size=64" width="64" height="64" alt="Rybriz" /><br /><sub>Rybriz</sub></a></td>
    <td align="center"><a href="https://github.com/algrishina"><img src="https://github.com/algrishina.png?size=64" width="64" height="64" alt="algrishina" /><br /><sub>algrishina</sub></a></td>
    <td align="center"><a href="https://github.com/KIBkz"><img src="https://github.com/KIBkz.png?size=64" width="64" height="64" alt="KIBkz" /><br /><sub>KIBkz</sub></a></td>
    <td align="center"><a href="https://github.com/dekov3"><img src="https://github.com/dekov3.png?size=64" width="64" height="64" alt="dekov3" /><br /><sub>dekov3</sub></a></td>
  </tr>
  <tr>
    <td align="center"><a href="https://github.com/baziliolg"><img src="https://github.com/baziliolg.png?size=64" width="64" height="64" alt="baziliolg" /><br /><sub>baziliolg</sub></a></td>
    <td align="center"><a href="https://github.com/AndyTempleman"><img src="https://github.com/AndyTempleman.png?size=64" width="64" height="64" alt="AndyTempleman" /><br /><sub>AndyTempleman</sub></a></td>
    <td align="center"><a href="https://github.com/TheJudge01"><img src="https://github.com/TheJudge01.png?size=64" width="64" height="64" alt="TheJudge01" /><br /><sub>TheJudge01</sub></a></td>
    <td align="center"><a href="https://github.com/mielune"><img src="https://github.com/mielune.png?size=64" width="64" height="64" alt="mielune" /><br /><sub>mielune</sub></a></td>
    <td align="center"><a href="https://github.com/pjJedi"><img src="https://github.com/pjJedi.png?size=64" width="64" height="64" alt="pjJedi" /><br /><sub>pjJedi</sub></a></td>
    <td align="center"><a href="https://github.com/tosstosstoss"><img src="https://github.com/tosstosstoss.png?size=64" width="64" height="64" alt="tosstosstoss" /><br /><sub>tosstosstoss</sub></a></td>
  </tr>
</table>

<!-- contributors:end -->

## License

Released under the [MIT License](LICENSE). This is an independent community integration, not an official DessMonitor or ShineMonitor product. It uses Eybond cloud APIs for the selected platform; follow that platform's terms of service.

<!-- Badge Links -->
[releases-shield]: https://img.shields.io/github/release/andreas-glaser/ha-dessmonitor.svg?style=for-the-badge
[releases]: https://github.com/andreas-glaser/ha-dessmonitor/releases
[commits-shield]: https://img.shields.io/github/commit-activity/y/andreas-glaser/ha-dessmonitor.svg?style=for-the-badge
[commits]: https://github.com/andreas-glaser/ha-dessmonitor/commits/main
[license-shield]: https://img.shields.io/github/license/andreas-glaser/ha-dessmonitor.svg?style=for-the-badge
[hacs]: https://github.com/hacs/integration
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[hacs-action-shield]: https://img.shields.io/github/actions/workflow/status/andreas-glaser/ha-dessmonitor/hacs.yaml?label=HACS%20Action&style=for-the-badge
[hacs-action]: https://github.com/andreas-glaser/ha-dessmonitor/actions/workflows/hacs.yaml
[hassfest-shield]: https://img.shields.io/github/actions/workflow/status/andreas-glaser/ha-dessmonitor/hassfest.yaml?label=Hassfest&style=for-the-badge
[hassfest]: https://github.com/andreas-glaser/ha-dessmonitor/actions/workflows/hassfest.yaml
