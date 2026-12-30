# Local and Hybrid Telemetry

The integration can monitor inverter readings and change supported settings
through DessMonitor or ShineMonitor. Local telemetry adds a direct path from an
Eybond-compatible Wi-Fi collector to Home Assistant. It does not require
inverter firmware changes.

Local mode reads by default. It can also **write** inverter settings, on
PI30, PI18 and some SMG inverters, and only when you turn it on; see
[Writing settings over the local link](#writing-settings-over-the-local-link).
Everything else continues to use the cloud API.

## Choose a mode

| Setup mode | Monitoring | Inverter configuration |
|---|---|---|
| Cloud API | Cloud readings | Supported settings through the cloud |
| Cloud API + preferred local telemetry | Local readings with cloud fallback | Through the cloud, or over the local link where the two can be paired |
| Local network only | Local readings without a cloud account | Settings the inverter reports, once local control is turned on |

Cloud modes use your selected DessMonitor or ShineMonitor account. Hybrid mode
keeps the same config entry, entity IDs, and recorder history while fresh local
readings replace matching cloud readings. If one local route fails, only that
device falls back to cloud. If both transports fail briefly, the last cloud
snapshot remains available with Data Source `Cached Cloud`; cached readings do
not provide an offline way to change inverter settings.

A cloud control exists because the platform says it does, and it says so
through one endpoint. When that endpoint is unavailable - a maintenance window,
an authentication error - the controls are published from the last field list
the platform gave for that device, so a hybrid entry with local control on can
still write a setting over the local link while the cloud is down. Only the
template is restored: the ids, the kinds and the option lists. No value comes
with it, so a control the cloud has not answered for and that neither the
telemetry nor the local link carries reads unknown until one of them does. A
diagnostics download says which list a device's controls came from, under
`control_reads.field_list_restored`.

One API entry can configure up to 16 local collectors. Standalone local mode
uses one collector per entry. All routes share one TCP listener safely and are
routed by their exact configured source address.

## Before setup

1. Give Home Assistant a fixed RFC1918 LAN address (`10.x`, `172.16-31.x`, or
   `192.168.x`). Do not use `0.0.0.0`.
2. Find the collector/logger IPv4 address in the router's DHCP client list and
   reserve it. This is not the inverter serial number.
3. Make sure the collector can initiate TCP connections to Home Assistant on
   port `8899`, and Home Assistant can send UDP to collector port `58899`.
4. If Wi-Fi client isolation or a VLAN is enabled, add only the required route
   and firewall rules. Do not expose either port to the internet.

The two connections travel in opposite directions:

| Purpose | Source | Destination | Protocol |
| --- | --- | --- | --- |
| Callback request | Home Assistant | Collector | UDP `58899` |
| Local telemetry session | Collector | Home Assistant | TCP `8899` |

TCP `8899` must be allowed through the Home Assistant host firewall as well as
any firewall between VLANs. No internet port forwarding is needed. Restrict
the rule to each reserved collector address. For example, a UFW host can use
one commented rule per collector:

```bash
sudo ufw allow in on <LAN_INTERFACE> proto tcp \
  from <COLLECTOR_IP> to <HOME_ASSISTANT_IP> port 8899 \
  comment 'DessMonitor local collector'
```

Replace all three placeholders before running the command. Repeat it for each
collector, then confirm the restricted rules with `sudo ufw status numbered`.

The setup sends a targeted `set>server=<HA IP>:8899;` callback request to the
configured private address. Firmware behavior differs, so this may briefly
interrupt a vendor-cloud session. The hybrid mode continues polling the API
and falls back automatically when local telemetry is unavailable.

## Recommended setup

For a new installation, select **Cloud API + preferred local telemetry**.
Choose the account platform and enter the normal API credentials first, then
paste the local collector addresses in the short second step. **DessMonitor
(default)** remains selected for existing accounts. Choose **ShineMonitor** for
that service. Cloud profile selection does not add a local driver: devcode 518
cloud telemetry is supported, but its local
protocol has not been verified. To use only the API, select
**Cloud API**. To skip the API and credentials entirely, select
**Local network only**.

For an existing cloud entry, do not create a new entry:

1. Open **Settings > Devices & services > DessMonitor > Configure**.
2. Select **Prefer local, fall back to cloud**.
3. Enter the fixed Home Assistant LAN IP. Paste all reserved collector IPs
   into the collector field, separated by commas, spaces, or new lines.
4. Leave the defaults unless a collector uses non-standard ports.
5. Confirm the callback request and submit.

The **Cloud API interval** and **Local polling interval** are independent.
Cloud keeps its existing 5-minute default for metadata, controls, cloud-only
fields, and fallback data. Local telemetry defaults to the recommended
5 seconds. A local update never triggers an extra API refresh.

In hybrid mode, settings still use the cloud. Their options and current values
can finish loading after local telemetry starts. The integration uses settings
already present in the normal cloud payload and retries missing control values
at most once per successful cloud refresh, without retrying on every local push.
Explicit value reads stop after three consecutive rounds recover nothing; a
round with partial recovery resets that budget. Ordinary cloud telemetry can
still fill values afterward. Reloading the integration starts a new budget.
`unknown` means no usable current value has been read; it is not an inverter setting and is never written as a default. Previously known values are retained through read failures. Select and number entities have two attributes. `control_transport` is the transport that carried the last write, or before the first write the one a write would use now. `value_status` is `not_loaded` or `last_known`. A known value or an enabled control does not guarantee that the next cloud write will succeed.
Numeric controls reporting a non-numeric format (for example a time or date)
show `value_status: unsupported_format`; retrying the connection cannot turn
such a value into a numeric setting.

### Schedule times and inverter clock

The advertised Secondary Charging and Output Priority Start/End Time controls
are `time` entities, on devcode 6544 and on devcode 6515. They use the
inverter's local wall-clock time in `HH:MM` format; seconds must be zero. They
do not activate a priority mode or impose ordering on start and end times. That
permissive input validation does not establish whether the device supports
overnight or equal-boundary schedules.

On devcode 6544, `Inverter Date` is a **text** control accepting a valid
calendar timestamp in `YYYY-MM-DD HH:MM:SS` format. The API value has no
timezone. A timezone-aware `datetime` entity would require knowing the
inverter's timezone; the integration does not assume that it equals Home
Assistant's timezone or convert the entered clock value. There is no automatic
clock synchronization. Devcode 6515 advertises a clock field too, and it is
deliberately not exposed: nobody has reported a read of it, and a calendar
string written in the wrong format would set the inverter clock rather than be
rejected.

Each devcode profile declares its own fields, in `TEMPORAL_CONTROLS` in
`device_support/devcode_<n>.py`, and only fields the cloud API advertises become
entities. A setting of this shape that no profile declares is not published at
all: a number entity cannot carry `16:32`, and with no range hint from the API
it would appear with Home Assistant's default 0-100 range, where a write would
send `50` into a schedule field. If such a value arrives after the entity
exists, the control reports `value_status: unsupported_format` and refuses the
write rather than sending a number.

Both platforms share the existing control cache and recovery path; they do not
add local writes or an independent polling loop. Empty or malformed readings
never become midnight or a fabricated date. A successful cloud API response
updates the displayed value; hardware readback is still required to confirm the
inverter applied it.

These five controls were `number` entities in 2.6.0 and earlier. On upgrade
the old `number` entries are disabled once and kept, so their history survives;
the decision is recorded on each old registry entry, so re-enabling one
yourself survives rediscovery and a restart. A re-enabled old entry keeps its
history but gains no numeric implementation. Update dashboard references and
automations to the new `time` and `text` entity IDs and to `time.set_value` or
`text.set_value`. Other numbers and entries you had disabled are untouched.

The serializers follow the official web client's string round-trip behavior and
the observed device read formats. One write of each shape is confirmed on
hardware: a secondary charging start time, agreed by the owner's inverter display
and by an independent cloud read almost four minutes later, and an inverter
clock offset, held by independent reads 1 and 14 minutes after the write and
by a later ordinary cloud sample. The other three schedule fields go through
the same serialization and the same cloud call and are not individually
qualified. A successful API response is still not proof that the inverter
applied a setting, and native Modbus writes are a different interface. Both
sessions recorded a restoration API error against a setting that separate reads
showed restored; the timelines, including that, are in the
[hardware](evidence/temporal_controls/HARDWARE_20261031.md) and
[calendar](evidence/temporal_controls/CALENDAR_20261101.md) evidence, with the
[research and migration notes](research/TEMPORAL_CONTROLS.md).

The `Data Source` sensor shows `Local`, `Cloud`, or `Cached Cloud`. Hybrid only
overlays a local device after matching it to canonical API or cached metadata;
it never invents a second entity identity. Disabling preferred-local mode
returns the same entities to API telemetry.

Each device carries its own `Data Source`. When the cloud answers for some
devices and times out for others, the ones that failed keep the readings of the
last cycle that reached them and report `Cached Cloud`, while their neighbours
report `Cloud`. In hybrid mode a healthy local route still makes such a device
`Local`. A device the API stops listing is removed instead of retained, so this
retention never keeps hardware alive that was taken off the account. Readings
labelled `Cached Cloud` can be arbitrarily old; the device's `Timestamp` sensor
shows when the cloud last answered for it.

A collector that has gone quiet is a different condition and has its own
signal. Nothing fails there: the cloud answers with the reading it stored
before the collector went silent, so `Data Source` still says `Cloud` and the
numbers are historical. The `Last Reading Received` diagnostic sensor carries
when this integration last saw that device report something new, measured on
this host's clock from the payload's own timestamp *changing* rather than from
its value, because the inverter's wall clock is in a timezone this integration
does not assume. An automation can gate on an age of its own choosing:

```yaml
condition:
  - condition: template
    value_template: >
      {{ now() - states('sensor.my_inverter_last_reading_received') | as_datetime
         < timedelta(minutes=15) }}
```

Its `observed_change` attribute is `false` until the timestamp has been seen to
move, which is the case just after a restart: the state is then when the
integration started watching, so the age it implies is a lower bound.

If one inverter's status poll fails while another on the same collector succeeds,
only the responding inverter contributes to the new local snapshot. Hybrid uses
cloud data for the failed inverter until it responds again. Its device and sensor
identities are retained; a healthy neighbour cannot refresh its stale readings.

For a cloud-free installation, add another DessMonitor integration and choose
**Local network**. Use the advanced path only for a documented non-standard
port, product-number identity pin, or tunnel-code override.

The **Inverter address** setting is available during setup and in options. Its
value `0` preserves automatic discovery: identify address `1`, then check
contiguous addresses up to `16`, stopping at a missing or duplicate inverter.
Set `1` through `247` to target just that address, including addresses above
`16`. This selects where to read; it does not change the inverter's configured
address. Hybrid mode applies the setting to each listed collector. Existing
entries without the setting retain automatic discovery.

Hybrid mode has to decide which cloud device a locally seen inverter is, and it
pairs on the serial number, or on the collector product number plus an equal
RS485 address. Where the collector answers on an address the cloud does not
record for it, those two disagree. If the collector carries one inverter
locally and the cloud lists one for it, the pairing is unambiguous and the
addresses need not agree. Where several inverters share the collector, pairing
on anything weaker than the address could publish one inverter's readings on
another's entities, so the overlay declines and the log says which addresses
answered and which the cloud records, so **Inverter address** can be set to the
first.

## Supported read-only drivers

- Felicity Solar IVEM5048 via Wi-Fi Plug Pro-03. The read-only probe verified
  function 03 on firmware 1.401 through tunnel 258, outer address 1 and
  Modbus unit 1. Discovery requires an exact device type/subtype match.
  Hybrid pairs only with cloud devcode 2490 on a verified collector and
  inverter address that matches uniquely on both sides. Valid local readings
  take precedence; missing readings fall back to cloud, including cached
  cloud when the vendor is unavailable. Cached measurements keep their
  original timestamps and may be stale. Energy remains cloud-sourced. The existing
  status word also supplies seven power-flow and connection fields. On firmware
  1.401, BMS SOC and Load Percentage use monotonic scheduling in the same
  serialized polling loop. Each is attempted about every 30 seconds at core
  intervals from 2 to 30 seconds, and about every 60 seconds at the 60-second
  core interval. Short intervals stagger the reads by roughly half a period.
  At 30 and 60 seconds both due registers are read sequentially in the same
  core interval. The two additional read-only requests per period are
  independent of the number of core polls.

  Successful optional samples remain locally eligible for four periods
  (120 or 240 seconds), measured from receipt. This leaves room for two
  missed opportunities plus time for recovery. Brief failures preserve
  the original timestamp and deadline. Confirmed invalid readings clear
  the affected measurement. A reconnect can carry measurements only across
  the same verified route.

  After local eligibility ends, hybrid mode can label the last valid optional
  sample `Held Local` instead of substituting a cloud reading that is older
  or cannot be shown to be newer. The held value keeps the original timestamp
  and does not advance device freshness or report a healthy transport.
  During a prolonged cloud outage, templates can use the entity's
  `reading_source` attribute (`Held Local`) and its `last_updated` measurement
  timestamp to apply an age limit appropriate for the automation.
  Live `Local` readings have no `last_updated` attribute, because a value that
  is new at every poll makes the recorder store every sensor every time.
  A valid cloud reading can take over only when its own offset-aware
  measurement timestamp is demonstrably newer. An aggregate snapshot time
  does not establish that order. Missing, invalid or older aliases leave the
  held value in place. If several aliases qualify, the newest reading supplies
  both the value and its timestamp. At startup, before a local measurement
  exists, ordinary cloud fallback applies. A fresh local reading replaces the
  hold. Confirmed invalidation and a mismatched route prevent holding.

  Sustained polling and SmartESS coexistence were observed on a later
  production build that includes this driver. Natural grid restoration
  remains unverified. Only one local callback owner should use the
  collector. If cloud uploads pause, stop local polling and check for a new
  SmartESS timestamp before re-enabling local mode. Firmware determines
  whether cloud uploads resume after the callback closes.

- PI17/PI18 ASCII telemetry, with strict length and CRC validation. The inverter's
  `PI` response selects P17's escaped CRC encoding or PI18's raw CRC encoding.
  Some PI18 firmware escapes the CRC of its replies, so those are accepted in
  either form;
  tunnel and cloud device codes do not select the field layout.
- PI30 ASCII telemetry with verified `QPI` identification and a valid standard
  17- or 21-field `QPIGS` status response. Reports grid/output voltage and
  frequency, output power/load, battery voltage/current/charge estimate,
  temperature, PV voltage and charging current. The 21-field layout also
  supplies PV charging power. Other layouts and protocol IDs fail closed.
  Compatible extended layouts can also report the PV day counter via `QED`.
  The PI30 lifetime energy counter is not implemented. Settings use `QPIRI`.
- Standard SMG-family Modbus RTU telemetry, including cloud family devcode
  `2376`, with strict function-03, route, byte-count, and CRC validation.

- Modbus protocol-numbers `3` and `4` (register `184`). Protocol 4 is verified
  with read-only samples from an ANENJI ANJ-11KW-48V-W-P (cloud devcode
  `6544`); protocol 3 with the registers a Maxsky EM11000 (cloud devcode
  `6515`) answered beside the vendor app's own figures at the same minute
  (#76). The two share one layout and differ in which registers exist:
  protocol 3 has neither the totalled output block (`252..256`) nor a second
  output (`384..388`), so its output current, power and load percentage come
  from `347..350`, which both carry. Both use separate output, battery, grid,
  dual-PV and energy blocks; neither may use the standard SMG `201..234` field
  positions. Detection selects the layout
  per inverter address and retains it for subsequent polling. Local controls
  are not provided. Sustained polling and reconnects still require hardware
  verification after installing this change.
- A layout code register `184` reports that is none of `0`, `1` or `4` has no
  register map of its own. Both maps are tried on it and the inverter is kept
  only if one of them decodes: a complete block, a known operating mode, every
  field inside its range and at least one plausible voltage. That is the same
  bar firmware with no layout register has to clear, and it is what the layout
  code alone cannot tell you - an ANENJI 5KW that polled correctly for
  releases reports a code outside the three above. A layout whose registers
  mean something else fails both and is refused, and the failure names the
  code the collector reported.

  Which map is tried first follows the vendor's own November 2024 document,
  which covers protocol numbers `3`, `4`, `5` and `6`: a collector reporting
  `5` or `6` reads the documented map first, anything else the standard
  `201..234` map. The order is a preference and never a decision - the
  hardware still has to decode - and the diagnostics download records the map
  that read each inverter beside the layout code it reported.

Compatible extended PI30 inverters can report **Energy Today** via
`QEDyyyymmdd`, using the date in Home Assistant's time zone. The device returns
Wh and the sensor publishes kWh. In hybrid mode the existing sensor keeps its
identity. Once a local reading has confirmed the day, the hybrid coordinator
retains that day's last confirmed value across interruptions. A detailed cloud
reading may advance it if it has an explicit timestamp for the same day. After
midnight, a successful cloud update can supply the existing counter before the
first new local reading. An old cached cloud counter is withheld. The inquiry
runs once per minute when supported. A timeout or invalid reply backs off to
five minutes, and an explicit NAK ends attempts for the current device session.
Verified on an Axpert MAX 7200 (cloud devcode 2449, Eybond tunnel code 258).
If the inverter and Home Assistant use different time zones, the query can
select the wrong calendar day around midnight.

PI30 reads its 17 or 21-field `QPIGS` status, and on a dual-MPPT inverter it
also reads `QPIGS2` for the second string's current, voltage and charging
power. That inquiry is optional: a collector that refuses it is never asked
again, and one that stays silent is retried three times and then once every
twelfth cycle, so an inverter that gains the command after a firmware update
still recovers. While it fails, the per-string powers are withdrawn rather
than left stale, and hybrid mode falls back to the cloud values for them. The
first string keeps the generic `PV Charging Current` and `PV Voltage` names it
has always published, so a dual-PV inverter reports `PV2 Charger Current` and
`PV2 Voltage` beside them rather than a matching `PV1` pair; its power is
published under both `PV Charge Power` and `PV1 Charger Power` so that
existing single-PV entities keep working.

PI18 uses its 28-field `GS` response for battery charging current and both PV
inputs, including PV2 voltage. It does not poll P17-only `GMN` or `GS2` commands.
Firmware metadata preserves all three CPU versions. Existing sensor identifiers
are retained; installing a decoder correction does not require deleting entities
or recorder history. Earlier incorrect readings are not rewritten.

Device detection is bounded and uses read queries only, whether or not local
control is turned on. Unsupported firmware fails closed instead of guessing
register layouts. Modbus writes are limited to the two registers listed under
"Writing settings over the local link".

An explicitly configured tunnel code `2452` tries the P17/PI18 driver first,
including when the collector reports `258` or `1`. Code `258` is shared by
different inverter families; it does not establish the inverter's protocol.
Automatic discovery and ambiguous hints retain the P17/SMG driver order.
PI30 is tried only after both existing drivers fail. Cloud devcodes are not
local protocol identifiers; leave the tunnel-code override at `0` unless a
working local route is known. Legacy SMG hints `1` and `2376` remain supported.

ASCII discovery tries the direct inverter route first, then a bounded collector
address `255` fallback in automatic mode. That fallback identifies at most one
inverter; `255` is never treated as its inverter address. Its inferred logical
address cannot be used to match a cloud device: hybrid mode requires the actual
inverter serial to match. Explicit inverter addresses disable the unaddressed
ASCII fallback. SMG's collector address `255` is different: its Modbus payload
still carries and validates the selected slave address.

PI30 and the additional ASCII routes have simulated-collector regression
coverage. The [SP-2200 report in issue #39](https://github.com/andreas-glaser/ha-dessmonitor/issues/39#issuecomment-5757878764)
confirms hardware discovery and polling through tunnel code `258` at address
`1`, with 16 local readings and a matching cloud inverter serial. Long-running
Home Assistant operation and recovery on that hardware still need testing.

## Writing settings over the local link

Local mode was read-only for its whole life, and the reason was never that the
tunnel cannot carry a write. The reason was that there was no way to prove one
had worked. Over the local link there is, and that is what this does.

Two rules hold everywhere in it.

1. **A setting is offered only if the inverter reports its own value.** The
   rating reply the driver already reads during discovery - `QPIRI` on PI30,
   `PIRI` on PI18 - is the evidence. A command no read-back confirms is not
   offered at all, however well documented it is.
2. **A write is not finished until the read-back agrees.** The command is sent,
   the acknowledgement is required, the rating reply is read again, and the two
   are compared. An acknowledged command that moved nothing is reported to you
   as a failure instead of being shown as a success. A cloud write cannot do
   this: the platform accepts it whether or not the inverter ever applies it.

### Turning it on

It is off by default, and an upgrade never turns it on. With it off nothing
changes at all: no extra frame is sent to your collector and no entity is
added.

**Settings → Devices & services → DessMonitor → Configure**, then set
**Settings control over the local link** to *Write settings over the local
link*. Local-only entries have the choice on their options form; a cloud entry
using preferred-local telemetry has it on the preferred-local form.

Turn it on after local telemetry is working, not before. The settings read
costs frames on a link that carries one transaction at a time, and a collector
that is not yet polling cleanly is not a collector to start writing through.

### What you get

The settings the inverter reports appear as `number` and `select` entities in
the device's configuration section, beside the sensors. A setpoint's slider
range is the range the protocol documents for the battery class the inverter
reported, not a guess: the published tables give every range for a 48 V unit,
and the two they also give for 24 V and 12 V units are exactly that range
halved and quartered, so the ratio is applied to the rest on that evidence. A
rating that matches no class gets no voltage controls at all.

A charging-current limit is offered as the list of values the inverter itself
enumerates, because that list is per model. Until the inverter answers it,
nothing is offered.

| Setting | PI30 | PI18 |
|---|---|---|
| Output source priority | `POP` | `POP` |
| Charger source priority | `PCP` | `PCP` |
| Solar power priority | - | `PSP` |
| Battery type | `PBT` | `PBT` |
| Battery re-charge voltage | `PBCV` | `BUCD` |
| Battery re-discharge voltage | `PBDV` | `BUCD` |
| Battery cut-off voltage | `PSDV` | `PSDV` |
| Battery bulk voltage | `PCVV` | `MCHGV` |
| Battery float voltage | `PBFT` | `MCHGV` |
| AC input range | `PGR` | - |
| AC output rating frequency | `F` | - |
| Max charging current | `MCHGC`, or `MNCHGC` from 100 A and where `MCHGC` is refused | `MCHGC` |
| Max AC charging current | `MUCHGC` | `MUCHGC` |

SMG inverters have two settings, output priority (register `301`) and battery charging priority (register `331`). They are written on hybrid entries with devcodes 2376 and 6514, through the cloud's existing controls, because the cloud's option list says which modes the inverter has. A local-only entry has no such list, so it offers the two controls only on a model an owner has tested, with the modes that model accepted. So far that is the Aninerel 4.2 kW (model code 31234, rated power 4200). On other models it reads the registers into the diagnostics download and offers no control. Layouts 3 and 4 are not covered. To add a devcode or a model, change each mode once and attach a diagnostics download per mode. `model_facts` in the download holds the model code and rated power that identify the model (#127).

Two PI18 commands carry two settings at once: `MCHGV` writes the bulk and
float voltages together, and `BUCD` the re-charge and re-discharge voltages.
Changing one therefore sends the other unchanged, and its value is taken from
a rating reply read immediately before the write rather than from the cached
one - so a value you changed on the inverter's own panel since the last poll
is not written back to what it used to be.

A setting changed on the panel or in the vendor app reaches Home Assistant on
the settings refresh, which is deliberately much slower than the telemetry
poll for the same reason.

### Hybrid mode

The existing cloud controls of a cloud entry with preferred-local telemetry keep their identity, history and names, and local becomes the transport for a write where the two sides can be paired. Anything that is not paired takes the cloud path it always took, and any local failure falls back to the cloud: you asked for a setting to change, not for a particular transport.

Some settings are reported and accepted by the inverter but missing from the cloud's controls. Where the devcode profile lists them, a hybrid entry with local control on adds a control for each. So far this is devcode 2428, with Charger Source Priority and Battery Re-Charge Voltage (#105). These controls are only written over the local link, with no cloud fallback, and are unavailable while the link is down. If the cloud starts offering the same control, the cloud's control is used after the next restart.

A cloud control and a local setting are the same register under two names, and
nothing in either payload says they are the same one. The pairing is made only
on evidence: a declaration in the devcode profile, or names that normalise to
the same string. A diagnostics download reports the candidates it saw, which
is how a declaration gets added; see
[ADDING_DEVCODES.md](ADDING_DEVCODES.md).

A hybrid download is also full devcode evidence. The overlay keeps the local
driver's own title for every reading it replaces, so the published readings
carry the local spellings and the vendor's names for those same readings used
to be gone - which made a working hybrid setup the weakest kind of file to
answer a devcode question from. The report now carries a
`cloud_under_overlay` section: the cloud's own title, value and unit for each
reading behind the overlay, classified against the devcode profile rather than
against the local driver, so the file says what the devcode covers as well as
what the local link delivers.

A dropdown needs one more thing than a setpoint does. The platform's option
codes are its own: devcode 2449 offers Output Source Priority as 12336, 12337
and 12338 where the PI30 command takes 0, 1 and 2, and sending the platform's
code was refused outright (#87). So a selection takes the local link only
where its two vocabularies are tied together - by a declaration, or by a
label that is the same word on both sides - while a quantity offered as a
list, such as a charging current, pairs on its figure. An undeclared
selection takes the cloud path, and `control_transport` on the entity says
which transport carried the write.

#### Settings the inverter reports back

A setting the collector returns among the telemetry is as stale as the cloud
refresh that carried it. On an account polling the cloud every ten minutes,
an Output Priority sensor showed a mode the inverter had left eight minutes
earlier, while the local link had the new value in two and a half seconds
(#93). With local control on, that sensor is published from the inverter's
own read-back instead.

The word published is the platform's, not the inverter's: the PI30 command
calls its option 1 "Solar first" while the platform calls it "Solar Utility
Bat", and the devcode profile maps that on to "Solar → Utility → Battery".
An automation comparing the sensor against the string it has always read
still matches, and no entity, unit or option is added.

The read-back replaces a reading only where all of these hold, and the
cloud's own figure stands otherwise:

- Local control is on for the entry, and the collector is answering now. A
  collector that has gone quiet never overrides a live cloud reading.
- The cloud control and the local setting are the same register on this
  devcode's evidence.
- Exactly one of the platform's option codes translates to the value the
  inverter reported, through the same table a write uses. Devcode 2477's
  charger list is renumbered against the PI30 codes, so that devcode's
  selections pair with nothing until a download declares them.
- The reading already carries one of that control's own option labels, and no
  other control on the device offers that label.

Paired select and number controls follow the same rule and show the inverter's value ahead of the cloud's. If the local link drops, they keep it until the next cloud refresh. After a write through the cloud, they show the written value until the inverter is read again.

A setting changed in the vendor app or on the inverter's panel is picked up on
the local settings cycle, which is every 24 polls, so about two minutes at the
default five-second interval. A write made from Home Assistant is published as
soon as the inverter confirms it.

### Diagnosing a write

**Settings → Devices & services → DessMonitor → your inverter → Download
diagnostics**, or the download on the integration card, carries a
`local_control` section with the settings the inverter
reported, the limits it says it accepts, the ones it did not report, the cloud
controls each setting looks like, and the outcome of every local write this
session attempted - including the command name, whether it was acknowledged,
whether the read-back confirmed it, and the inverter's full rating reply
before and after.

A write that fails tells you which of the three things happened:

- *the inverter refused the command* - it answered NAK. The value is one the firmware will not take in its current state; a float voltage above the bulk voltage is the usual one, and that pairing is refused by name before it is sent. An inverter can also refuse a value from its own list of accepted ones. The control keeps the value it had.
- *the inverter acknowledged the command but still reports ...* - it accepted
  the command and did not apply it. Nothing is cached, and the entity stays
  where it was.
- *the inverter did not acknowledge the command in time* - the reply did not
  arrive inside the request timeout. The command is **not** sent again: the
  collector may well have delivered it, so the setting is read instead to find
  out, and a write that did land is reported as verified.

### Deliberately not implemented

Each of these is a command that exists and is left out, with what would settle
it:

- **The inverter clock (`DAT`).** Sources disagree on whether PI30 takes 12 or
  14 digits, and the PI18 read-back is a `T` query this integration does not
  issue. A vendor protocol document for one model settles it.
- **The `PE`/`PD` enable-and-disable flags** (buzzer, overload bypass,
  restarts, backlight). These would be switch entities, which this integration
  does not have, and their read-back is a `QFLAG`/`FLAG` query it does not
  issue.

### Safety

- Writes are refused unless you turned them on for that entry.
- Only the commands a setting declares can be framed at all, and only with a
  numeric argument, so no other command can reach an inverter through this
  transport.
- A value outside the documented range is refused before a frame is built. The
  inverter is not the first line of defence.
- A field whose reported value the documented range cannot contain is treated
  as evidence that the protocol's field order is not what this integration
  expects, and the setting is not published - so a firmware that moves a field
  leaves the control absent rather than writing to the wrong one.
- Writes and polls share the collector's send lock, so frames never interleave,
  and two writes cannot each build a command from state the other replaced.

## Contributor probe

The CLI can find callback-capable collectors on one `/24` or smaller private
network and create a sanitized read-only compatibility report:

```bash
python3 tools/cli/dessmonitor_cli.py local-scan \
  --listen-ip 192.168.1.10 --confirm-callback

python3 tools/cli/dessmonitor_cli.py local-probe \
  --listen-ip 192.168.1.10 \
  --collector-ip 192.168.1.50 \
  --confirm-callback \
  --output local-probe.json

python3 tools/cli/dessmonitor_cli.py analyze --redacted \
  --local-report local-probe.json \
  --output combined-analysis.json
```

For an inverter configured at address `5`, add `--device-address 5` to
`local-probe`. This targets only address `5`; `--max-address` continues to bound
automatic discovery and is ignored for an explicit address. Leave `--device-code`
at `0` unless a verified tunnel code is known.

Reports redact collector product numbers, IP addresses, and inverter serials
by default and are written with mode `0600`. Do not use
`--include-identifiers` for a report that will be shared publicly.
With `--output`, the probe also writes a report if the listener cannot start,
the collector callback times out, discovery fails, or polling fails. The command
still exits with an error. Share that file even when no inverter was found;
failed reports are for troubleshooting and cannot be merged with `analyze`.

Reports include `status`, the last `stage`, and bounded `diagnostics`: protocol,
command, device code, collector/inverter address, response byte count, elapsed
milliseconds, and outcome. A missing byte count means no payload was returned
to the query; zero means an empty payload was received. Header mismatches also
include the expected and received numeric routing fields. The `address_verified`
flag distinguishes a known address from an unaddressed ASCII route. Raw payloads
and exception text are not included in these diagnostic records. At most 128 query
records are retained, with additional attempts counted in `dropped_attempts`.
A random `probe_id` correlates a report and its log lines without identifying
the collector, including when several collectors are discovered concurrently.
An overall discovery deadline appears as a report-level `timeout`; the in-flight
query appears as `cancelled` because the deadline interrupts it.
An `unsupported_protocol` outcome means the inverter returned a protocol ID for
which this driver has no verified field layout, and for SMG/Modbus that the
standard register map did not decode on it either. The message names the code
the collector reported.

The combined analysis matches a unique hashed collector product number and
inverter address, refuses ambiguous matches, and also writes mode `0600`.
For an unverified ASCII address, supply `--device-sn` explicitly; the combined
report only confirms identity when the actual serial matches.
Most collectors keep one callback connection. If Home Assistant already owns
it, briefly disable or stop that test instance while running `local-probe`,
then start it again; the configured integration reconnects automatically.

## Troubleshooting

- **No scan result:** use the router's DHCP list. Broadcast replies are often
  blocked by Wi-Fi client isolation, VLANs, or collector firmware.
- **Listener cannot start:** reserve TCP port `8899`, check that the configured
  Home Assistant address exists on the host, then use **Reconfigure** if the
  address changed.
- **Collector never connects:** verify the exact collector IP and both traffic
  directions above. Check the Home Assistant host firewall too. A warning is
  logged after two minutes without a callback.
- **Connected but no inverter is found:** create a sanitized local probe report
  and include the inverter model and collector firmware in a GitHub issue.
  The final error includes query outcome counts. Enable debug logging for
  `Local discovery` and `Local probe query` records showing each attempted route
  and failure classification. Also include `Local forward request` and
  `Local forward response` records: they show transaction IDs, routing fields,
  byte counts, and whether the reply matched an active request. Each TCP session
  has a random connection ID, so timestamps and transaction IDs can distinguish
  delayed replies from unrelated traffic across reconnects. `pending_transaction_id=0`
  means no request is active. These records contain no payload or device identifiers.
  `outcome=matched` confirms the transport header only; the driver still validates
  the payload's CRC and field layout.
  An unmatched reply remains rejected. A rejected reply is different from a timeout;
  changing the device code without this evidence may not help.
  A collector that reconnects is probed with the driver that last worked for
  it, and probing stops when that driver receives nothing at all, because
  silence says nothing about which protocol a collector speaks. A collector
  that answers is still probed in full, so new hardware is still identified.
  After a Home Assistant restart the driver that last worked is also asked
  first, and the others follow if it gets no answer.
- **The collector drops the session a fraction of a second after its first
  reply:** look for something else on the network steering it before blaming
  its firmware. A collector takes a `set>server=` command from any host that
  sends one, so a second tool that points it somewhere else - another bridge,
  a monitoring script, a watchdog that reconnects it to the vendor cloud -
  takes the session away as soon as this integration starts using it. On the
  Eybond firmware 3.6.6.6 collector in #76 that looked exactly like a 300 ms
  firmware timeout, and the collector held a continuous session once the other
  tool was stopped. Only one local client can own a collector at a time.
  Versions before 3.3.0 could also cause a run of these themselves, for up to
  40 seconds after a restart or a lost connection, by sending several callback
  requests at once (#127).
- **Cloud data is selected:** inspect the Data Source sensor and Home Assistant
  logs. Local failures do not delete cloud-only fields or recorder history.
- **Telemetry keeps switching between local and cloud:** read the log lines
  around each switch. `Local inverter stopped answering status requests, while
  the collector itself still answers` means the collector is connected and the
  inverter behind it went quiet; polling is retried over the same connection
  for up to three minutes, and `Local inverter resumed answering` closes the
  window. `The local collector closed its connection` means the collector
  itself dropped the session and the integration is waiting for its next
  callback. The two have different causes: the first points at the link between
  collector and inverter, the second at the collector or the network. If the
  first one dominates, raising the local polling interval is worth trying.
  A collector answers a query the inverter ignores several seconds after the
  integration has stopped waiting for it, and its link to the inverter carries
  one transaction at a time: on a PI18 collector measured in #53, replies to
  unanswered queries arrived 8 to 11 seconds after the request against a 3
  second request timeout. The next query is now held back until that reply
  lands, so a single unanswered poll no longer takes the rounds behind it with
  it, but a longer interval still leaves the collector more room for its own
  cloud uploads.

Debug logging:

```yaml
logger:
  logs:
    custom_components.dessmonitor: debug
```

Debug messages avoid authentication tokens and the inverter payloads
themselves. Serials and collector product numbers appear as the same `sha256:`
value the diagnostics download shows, so the two can be matched. Private IP
addresses, entity names and live readings are still included. Versions before
3.3.0 also log serials and product numbers in full. Review logs and reports
before sharing them.

To see the frames as well - only when a maintainer asks, because these carry
whatever the inverter answered - name their own logger beside the one above:

```yaml
logger:
  logs:
    custom_components.dessmonitor: debug
    custom_components.dessmonitor.local.server.frames: debug
```

That adds a `request=` and a `response=` line per exchange, each rendering the
payload twice: as hex, and as text for the printable bytes. The tunnel carries
two kinds of traffic and the two renderings read one each - a PI30 or P17
command is ASCII with a binary checksum on the end, while SMG is Modbus, where
every byte is a number. A payload longer than 192 bytes is cut, which a
trailing `...` says; no normal reply reaches that.

## Testing discovery diagnostics from dev

If a maintainer asks you to test the development branch:

1. Download the [dev branch ZIP](https://github.com/andreas-glaser/ha-dessmonitor/archive/refs/heads/dev.zip).
2. Copy its `custom_components/dessmonitor/` directory over the same directory
   in your Home Assistant configuration, then restart Home Assistant.
3. Temporarily disable other local integrations or probes using this collector.
   Enable debug logging for DessMonitor and reload the integration once.
4. Capture the log sequence from collector connection through the first discovery
   failure, including `Local discovery`, `Local probe query`, `Local forward request`,
   and `Local forward response` lines. Include
   the configured device code, Data Source state, and the commit/version tested.
5. If using the contributor CLI, run the `local-probe` command above from the
   same downloaded checkout and attach `local-probe.json`, including on failure.
   Stop the HA local connection first so only the probe uses the collector.

Enabling debug logging does not alter timeouts or response validation. Report
the commit tested, since the development branch can also contain behavior fixes.
