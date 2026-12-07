# DessMonitor CLI Tool

A Python CLI tool for DessMonitor and ShineMonitor API development and device analysis. This tool helps contributors query either platform's API endpoints to create device support configurations for the Home Assistant integration.

## Purpose

This tool is designed for:
- **Integration Contributors**: Developing device support for new DessMonitor hardware
- **Device Analysis**: Understanding sensor capabilities and data structures
- **API Exploration**: Testing DessMonitor and ShineMonitor API endpoints and responses
- **DevCode Discovery**: Finding device codes needed for Home Assistant integration mapping

## Installation

### Prerequisites
- Python 3.11+
- `aiohttp` library

### Setup
```bash
# Navigate to CLI directory
cd tools/cli

# Install dependencies
pip install -r requirements.txt

# Authenticate with DessMonitor API
python3 dessmonitor_cli.py auth --username YOUR_USERNAME --company-key YOUR_COMPANY_KEY
```

## Commands

### `report` - One-command contributor report

Analyse every device on the account and write one redacted report each. This is
the command to give a reporter: it needs no PN, no serial number and no second
step, and it tells them what their own hardware covers.

```bash
python3 dessmonitor_cli.py report --username USER
```

It prompts for the password, then for each collector and device writes
`analysis_<devcode>.json` (`_2`, `_3` and so on when an account holds several
devices of one devcode), prints that device's sensor coverage, and ends with a
summary block to paste into a GitHub issue. The block and the files carry no
serial number, collector alias or identifying sample value.

Options: `--api-profile shinemonitor_solar` for a ShineMonitor account,
`--company-key` if an installer supplied one, `--output-dir` to write elsewhere,
and `--password` which exists for scripting and is better omitted.

Coverage needs the integration beside the CLI, which it is in a checkout or an
extracted ZIP. Run from a copy without it and the reports are still written,
without the coverage lines.


### `auth` - Authentication
Choose the platform and store credentials for subsequent commands. DessMonitor remains the default; existing credential files continue to use it.

```bash
python3 dessmonitor_cli.py auth --username USER --company-key KEY
```

**Example:**
```bash
python3 dessmonitor_cli.py auth --username your_email@example.com --company-key your_company_key
```

For ShineMonitor:

```bash
python3 dessmonitor_cli.py auth --username USER --api-profile shinemonitor_solar
```

`--api-profile dessmonitor_ess` explicitly selects the existing DessMonitor
service. `--company-key` is optional and uses the same default as Home Assistant.
The CLI remembers the profile for `collectors`, `devices`, `data`, `analyze`, and
control commands. Run `auth` again to change accounts or platforms; this replaces
the single saved CLI account and obtains a new token. Tokens are never reused
across profiles.

Omitting `--password` prompts without placing the password in shell history.

### `collectors` - List Data Collectors
Discover all available collectors (inverters/data loggers) in your account.

```bash
python3 dessmonitor_cli.py collectors
```

**Example Output:**
```
=== Data Collectors ===
PN: Q0045xxxxxxxxx | Alias: Inverter 1 | Project: MyProject | Status: Online
PN: Q0045yyyyyyyyy | Alias: Inverter 2 | Project: MyProject | Status: Offline
PN: Q0045zzzzzzzzz | Alias: Inverter 3 | Project: MyProject | Status: Online
```

**Use Case:** Find collector PNs needed for device queries.

### `devices` - List Devices
Show all devices under a specific collector.

```bash
python3 dessmonitor_cli.py devices --pn COLLECTOR_PN
```

**Example:**
```bash
python3 dessmonitor_cli.py devices --pn Q0045xxxxxxxxx
```

**Example Output:**
```
=== Devices for Collector Q0045xxxxxxxxx ===
SN: Q0045xxxxxxxxxYYYYYYY | DevCode: 2376 | DevAddr: 1 | Alias: Inverter 1
```

**Use Case:** 
- Find device serial numbers for data queries
- **Critical:** Extract DevCode (e.g., 2376) needed for Home Assistant device support

### `data` - Get Device Data
Retrieve real-time sensor readings from a device.

```bash
python3 dessmonitor_cli.py data --device-sn DEVICE_SN [--days DAYS]
```

**Example:**
```bash
python3 dessmonitor_cli.py data --device-sn Q0045xxxxxxxxxYYYYYYY --days 1
```

**Use Case:**
- See real-time sensor values
- Understand sensor naming conventions
- Test sensor data availability

### `sp-keys` - Query SP Key Parameters
Fetch the list of SP key parameter identifiers available for a device.

```bash
python3 dessmonitor_cli.py sp-keys --device-sn DEVICE_SN [--raw]
```

**Example:**
```bash
python3 dessmonitor_cli.py sp-keys --device-sn Q0045xxxxxxxxxYYYYYYY
```

**Example Output:**
```
=== SP Key Parameters for Q0045xxxxxxxxxYYYYYYY ===
- PV_OUTPUT_POWER
- LOAD_ACTIVE_POWER
- GRID_ACTIVE_POWER
- BT_BATTERY_CAPACITY
- BATTERY_ACTIVE_POWER
```

**Notes:**
- Use `--raw` to print the full JSON response from the API (usually under `dat.keys`).
- The command auto-discovers `pn`, `devcode`, and `devaddr` when possible to maximize compatibility.

### `analyze` - Device Analysis
Generate structured analysis of device capabilities for devcode development.

```bash
python3 dessmonitor_cli.py analyze --redacted --device-sn DEVICE_SN [--output OUTPUT_FILE]
```

**Example:**
```bash
python3 dessmonitor_cli.py analyze --redacted --device-sn Q0045xxxxxxxxxYYYYYYY --output analysis.json
```

Use `--redacted` for reports shared on GitHub or with an AI assistant. It blanks
`device_sn` and `collector_alias`, plus known identifying values in telemetry
samples, parameters, and unit-pattern samples. This includes the API's misspelled
`devise serial number`, record IDs, serial/collector identifiers, aliases,
network addresses, and credential labels. Sensor titles, parameter/control IDs,
control options and ranges, ordinary readings, and hashed correlation identifiers
remain available. The CLI computes the checksum after redaction for JSON and
template input; combined cloud/local reports use the same sanitization.

Regenerate reports made with older CLI versions before sharing: their samples
may still contain serial numbers even when the two top-level fields are blank.
Review unexpected vendor fields and free text before sharing; redaction recognizes
known labels rather than arbitrary personal information. The flag cannot be
combined with `--raw`.

When a sanitized local probe is available, the CLI can resolve the matching
API device and combine both evidence sources without manually exposing a
device serial:

```bash
python3 dessmonitor_cli.py analyze --redacted \
  --local-report local-probe.json \
  --output combined-analysis.json
```

This requires a unique collector product-number hash and inverter address
match. It refuses ambiguous matches instead of guessing. The combined output
retains hashed correlation identifiers and is written with mode `0600`.

**Use Case:**
- **Primary Tool** for creating device support configurations
- Generate comprehensive sensor inventories
- Extract operating modes and priority values
- Save structured analysis for documentation

### `verify` - Check Analysis Integrity

Check an analysis report before sharing it or using it for device support:

```bash
python3 dessmonitor_cli.py verify analysis.json
```

New exports allow `device_sn` and `collector_alias` to be redacted or removed
without invalidating the checksum. Other report data remains covered. The verifier
also accepts unchanged older reports. See the [support guide](../../docs/ADDING_DEVCODES.md#2-verify-the-analysis-file)
for legacy-report limitations and checksum output.

### `local-scan` - Bounded Collector Discovery

Find callback-capable Eybond collectors on one private `/24` or smaller. This
command does not use cloud credentials.

```bash
python3 dessmonitor_cli.py local-scan \
  --listen-ip 192.168.1.10 \
  --confirm-callback
```

The scan sends only a small callback request on UDP port `58899`. It refuses
public networks and networks larger than `/24`. A callback request may briefly
interrupt a collector's cloud session.

### `local-probe` - Read-Only Compatibility Report

With `--output`, runtime failures also write a private JSON report before the
command exits with an error. Attach this file even if no inverter was found.
It includes the failed stage and bounded per-query outcomes, routes, response
sizes, and timing, without raw response payloads or exception strings. Failed
reports are troubleshooting evidence and are rejected by `analyze --redacted --local-report`.
See [local diagnostics and testing dev](../../docs/LOCAL_MODE.md) for the
Home Assistant logging procedure and report details.

Probe one known collector and validate its local inverter protocol:

```bash
python3 dessmonitor_cli.py local-probe \
  --listen-ip 192.168.1.10 \
  --collector-ip 192.168.1.50 \
  --confirm-callback \
  --output local-probe.json
```

Use `--device-address 5` to read only inverter address `5`. The default `0`
preserves discovery starting at `1`, with `--max-address` (default `16`) bounding
the contiguous scan. Explicit addresses range from `1` through `247` and do not
change the inverter's configuration. Keep `--device-code 0` for automatic
protocol detection; this override is a local tunnel code, not a cloud devcode.

Discovery supports PI17/PI18, standard SMG Modbus, and standard PI30 status
layouts. Automatic ASCII discovery can also try collector route `255`; that
route does not prove an inverter address. Its report sets `address_verified`
to false, so cloud analysis requires an explicit `--device-sn` and verifies
identity by serial rather than by the inferred address.

The probe accepts only the exact configured collector peer, validates every
transport and inverter response, and sends read queries only. Reports are
written with mode `0600`; product numbers, IPs, and serial numbers are hashed
unless `--include-identifiers` is deliberately supplied.

Most collectors allow one callback connection at a time. If a running Home
Assistant instance already owns it, briefly disable or stop that test instance
for the probe and start it again afterward. The integration reconnects
automatically.

#### Asking whether the inverter answers one more command

A reading the vendor app shows and a local entry does not usually comes from
an inquiry this integration does not send. Whether a particular inverter
answers it can only be found out on that inverter, so `--try-command` sends
one extra read-only inquiry after the normal probe and reports what came back:

```bash
python3 dessmonitor_cli.py local-probe \
  --listen-ip 192.168.1.10 \
  --collector-ip 192.168.1.50 \
  --confirm-callback \
  --try-command QPIGS2 \
  --try-command QED20261207 \
  --output local-probe.json
```

Each one is reported under `tried_commands` with its outcome, the reply's
bytes as hex and as printable ASCII, and whatever the existing parser could
make of it. The bytes come first on purpose: the layout of a command nobody
has confirmed is not something to guess at, and a hex reply beside the figure
the vendor app shows for the same moment is what a decoder gets written from.

Repeatable up to twelve times. **Inquiries only.** A command that does not read
as one, or whose name begins with a setter the protocol tables declare, is
refused before anything is sent - you are running this against your own live
inverter, over a link that carries one transaction at a time, and an
accidental setter there is a setting changed rather than a typo.

Add `--try-protocol pi30` (or `p17`, `pi18`) to frame the commands yourself.
That is needed when discovery found nothing, which is also when trying a
command by hand is worth the most: the collector answered, no driver
recognised the inverter, and the open question is what it does speak. The
commands are then sent while that session is still up, before the failure is
reported.

## Workflow for Contributors

### 1. Device Discovery
```bash
# Find your collectors
python3 dessmonitor_cli.py collectors

# Find devices under each collector
python3 dessmonitor_cli.py devices --pn YOUR_COLLECTOR_PN
```

### 2. Device Analysis
```bash
# Analyze device capabilities
python3 dessmonitor_cli.py analyze --redacted --device-sn YOUR_DEVICE_SN --output device_analysis.json

# Get real-time data to understand sensor behavior
python3 dessmonitor_cli.py data --device-sn YOUR_DEVICE_SN

# Or correlate sanitized local and API evidence automatically
python3 dessmonitor_cli.py analyze --redacted --local-report local-probe.json --output combined-analysis.json
```

### 3. Create Device Support
Use the analysis output to create device support configurations in:
- `custom_components/dessmonitor/device_support/` (device-specific configurations per devcode)

Notes:
- Add a new `devcode_XXXX.py` based on the template and register it in `device_support/device_registry.py`.
## Configuration

### Authentication Storage
Credentials are stored in `.dessmonitor_cli_config.json` (ignored by git):
```json
{
  "username": "your_email@example.com",
  "password": "your_password",
  "company_key": "your_company_key",
  "token": "...",
  "secret": "...",
  "token_expires": 1234567890,
  "api_profile": "dessmonitor_ess"
}
```

### Token Management
- Tokens automatically refresh when expired
- Token lifetime follows the expiry returned by the selected backend
- Re-authentication happens transparently

## Error Handling

### Common Errors
- **"No saved credentials"**: Run `auth` command first
- **"Device not found"**: Check device serial number and collector association
- **"API Error: ERR_FORMAT_ERROR"**: Invalid collector PN or API parameters
- **Authentication failures**: Check the selected platform, username, password, and company key

### Debug Mode
Use `--debug` with a command, for example `python3 dessmonitor_cli.py --debug collectors`. Transport errors omit signed URLs and tokens.
