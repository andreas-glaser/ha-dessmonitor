# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [3.3.0-rc.6] - 2026-12-30

Changes since 3.3.0-rc.5. Both fixes have only been tested without a real inverter.

Live local readings lose their `last_updated` attribute. If you use it in a template, read the second entry before you update.

### Fixed

- Hybrid: a sensor whose local and cloud names differ no longer turns unknown while the local link is down. It shows the cloud value, as it did before. On devcode 2449 this affected State of Charge, Output Voltage and Output Power. Reported and traced by @DennisAppelman. (#99)
- Local mode no longer fills the recorder database with unchanged readings. Every sensor carried the time of its reading in the `last_updated` attribute, so Home Assistant stored all of them at every poll, about 360 MB a day in one report. Readings that come live over the local link no longer have this attribute, and the status sensor no longer has `last_seen` while the local link is live. Cloud and `Held Local` readings keep theirs. If a template uses it on a local reading, use the device's Last Reading Received sensor instead. Reported and measured by @andreausu. (#131)

## [3.3.0-rc.5] - 2026-12-29

Changes since 3.3.0-rc.4. The connection fix has only been tested without a real collector.

### Added

- Support for devcode 2375 (Enertik IVM-3K-24, 24 V, used with WatchPower): output power in W and VA, output voltage and frequency, load, battery percentage, PV readings, operating mode, ratings and settings. The old `outpower` sensor, which always read 0 kW on this inverter, becomes unavailable and can be deleted. Thanks @alejandroarbo-cloud. (#128)
- While the cloud refuses the usual readings request, a diagnostics download also asks the cloud's second endpoint (`querySPDeviceLastData`) once and records the time of its record and which reading names match. Sensors are unchanged. This shows whether that endpoint can serve as a fallback. Thanks @mmchokor and @DennisAppelman. (#110)

On an account with devcode 2375, the old power sensor that always read 0 kW is replaced. Other existing entity names and ids stay the same.

### Fixed

- Local mode: after a restart, a reload or a lost connection, some collectors dropped the connection up to eight times in a row before the first reading, which took 20 to 40 seconds. The integration sent three callback requests at once and the collector reconnected for each of them. It now sends one at a time. Reported by @TBRoach. (#98, #127)

### Security

- The integration's log lines no longer contain inverter serials, collector numbers or the account name. They show the same `sha256:` value as the diagnostics download. If you attached a log to a public issue, search it for your serial and edit the file if needed. (#127)

## [3.3.0-rc.4] - 2026-12-27

Changes since 3.3.0-rc.3. The new local-only controls have only been tested against a simulated inverter.

### Added

- Aninerel 4.2 kW (SMG): Output Priority and Charger Source Priority are available on local-only entries with local control, with the modes this inverter accepts. Other SMG models stay read-only on local-only entries until an owner has tested them. Thanks @TBRoach. (#127)
- Diagnostics show the layout code, register map, model code and rated power an SMG inverter reports, so that tested models can be recognised. (#127)

Existing entity names and ids stay the same.

### Fixed

- Devcode 2376: the Charger Source Priority sensor showed Unknown while the inverter was set to charge from solar first. (#127)

## [3.3.0-rc.3] - 2026-12-26

Changes since 3.3.0-rc.2. The new handling of refused writes has only been tested against simulated inverters.

### Added

- Local mode remembers which protocol the inverter answered and asks that one first after a restart. On some collectors this saves about two minutes. The first restart after this update is still slow. Suggested by @DennisAppelman. (#125)
- Diagnostics hold the inverter's full rating reply before and after a local write. (#123)

Existing entity names and ids stay the same.

### Fixed

- PI30 inverters: if the inverter refuses the usual command for Max Charging Current, the second documented one is tried, for values below 100 A. After changing it, check on the inverter that Max AC Charging Current stayed the same. Reported by @albertdb. (#123)
- When an inverter refuses a local write, the control keeps its value. It could go blank until the next settings refresh. Reported by @DennisAppelman. (#123)
- Hybrid: while neither the local link nor the cloud answers, a reading whose local and cloud names differ keeps its last value. On devcode 2449, State of Charge could step back to an old cloud value. Reported and traced by @DennisAppelman. (#99)

### Security

- Removing the integration entry now also deletes its stored login token, cloud data and daily energy from Home Assistant's `.storage` folder. Files left by entries you removed before this version are not cleaned up.
- Diagnostics downloads no longer contain the inverter's settings password where the cloud offers it as a control, as on devcode 2537. The account password was never included. A device download also printed the serial number on inverters that offer it as a control. If you attached a download to a public issue, check it for "password", "serial" and "SN" and edit the file if needed. Reported by @devneok. (#126)

## [3.3.0-rc.2] - 2026-12-24

Changes since 3.3.0-rc.1. The new local writes have only been tested against simulated inverters.

### Added

- Devcodes 2376 and 6514 (SMG inverters): Output Priority and Charger Source Priority can be written over the local link, and show the inverter's own value. This replaces the read-only `setting_registers` section in the diagnostics. Requested by @TBRoach. Thanks @TBRoach and @vyore1980 for matching every mode to its register value. (#120)
- PI30 inverters: Max Charging Current can be written over the local link, using the limits the inverter lists. Local-only entries with local control get it as a new control. On devcode 2428 hybrid entries the existing control uses it. Thanks @albertdb. (#123)
- PI30 inverters: Max AC Charging Current offers limits above 99 A over the local link where the inverter lists them. (#123)
- Devcode 2428: Charger Source Priority and Battery Re-Charge Voltage are available on hybrid entries. The cloud does not offer them, so they are read and written over the local link only. Requested by @albertdb. (#105)
- Diagnostics show the value before each local write, and the raw value of a setting that was not recognised. (#123)

All control changes need local control enabled. Existing entity names and ids stay the same.

### Fixed

- Hybrid with local control: paired selects and numbers now show the inverter's value first. After a restart they could show an older cloud value for several minutes. Reported by @DennisAppelman. (#123)
- `control_transport` shows the transport the next write would use. Until the first write after a restart it always said `cloud`. (#123)
- Selects list each option once when the platform has several codes for it. (#123)

## [3.3.0-rc.1] - 2026-12-22

### Added

- Diagnostics now show which cloud endpoint a reading came from and the timestamp of the original record, where known. Sensor attributes are unchanged. (#110)
- Devcode 2452: Solar Supply Priority can be written over the local link. Requested by @DastardlyBaker. (#121)
- Devcode 2449: Max AC Charging Current can be written over the local link, and shows the inverter's value when the cloud has none. Thanks @DennisAppelman. (#123)
- Devcode 2428: Max Charging Current shows the inverter's value when the cloud has none. Writes still go through the cloud. Thanks @albertdb. (#123)
- SMG inverters with local control enabled: diagnostics include the output priority and charging priority registers (301 and 331) and any changes seen since startup. They are only read. (#120)

The three control changes need a hybrid entry with local control enabled. Entity names and ids stay the same.

### Fixed

- Local mode could drop the connection before the first poll with some collector firmware, because the collector sends extra bytes after an empty reply. These bytes are now skipped, and diagnostics count them as `undeclared_bytes_skipped`. Reported by @andreausu. (#124)
- A local write is checked a second time if the first check returns a damaged reply or times out. Before, it was sent again through the cloud. (#121)
- Devcodes 2428 and 2334, hybrid with local control: a reading of exactly 2.0, 15.0 or 25.0, such as a heat sink temperature, could be replaced by the AC charging current limit.

## [3.2.0] - 2026-12-20

This stable release includes all changes since 3.1.0, including everything
shipped in 3.2.0-rc.1 to 3.2.0-rc.12.

**One entity is replaced, on devcode 752 only.** `Inverter Output Power` gives
way to a sensor that carries the inverter's own reading. On devcode 697 two
charger sensors change their displayed name and keep their entity ids and
history. Both have an upgrade note under Changed.

Measured against v3.1.0 by building every sensor the integration publishes for
every device under `docs/evidence/`: 91 sensors are added, all on the four
devcodes that gain support - 752, 2394, 2490 and 6400. On 752 and 6400, energy
sensors that came from the plant summary move to their new key with their
entity id and statistics. No other devcode gains, loses or renames a cloud
sensor.

Local mode on a PI30 inverter gains one sensor, the DC link voltage, and a
local-only entry also gains Energy Today where the inverter answers for it.
Settings control over the local link is still off unless you turn it on.

Twelve candidates went out first, and several were run on reporters' own
hardware. One fix is still waiting for that confirmation: accepting PI18 replies with an escaped CRC
(#121) is inferred from a reporter's log, and changes only which replies are
accepted.

### Added
- **Expanded local telemetry for Felicity Solar IVEM5048** (by @mmchokor).
  Power-flow status uses the existing status word. Verified firmware 1.401
  also supplies local BMS SOC and Load Percentage on staggered read-only
  polls. Hybrid mode retains eligible optional readings across a verified
  reconnect with their original timestamps. Optional readings use elapsed-time
  polling and can remain visible as Held Local after expiry during a cloud
  outage. Energy counters remain cloud-sourced.

- **A hybrid entry can set the tunnel code override** (#98, found with
  @TBRoach). The field existed only for local entries. It is now on the local
  options form of a hybrid entry too, showing the saved value, so nothing
  changes unless it is edited.

- **Local mode publishes the DC link voltage on PI30 inverters** (#100, asked
  for by @Neohova). The inverter has been sending it in every status reply
  all along - it is field 8 of `QPIGS`, documented as plain volts with no
  caveat - and the integration parsed it and threw it away, because no
  canonical reading existed for it to resolve to when that parser was
  written. Devcode 752 brought one in this release, so the figure now reaches
  a sensor. The charge controller's own battery measurement is still dropped:
  it has a key too, but a second battery voltage beside the inverter's own is
  not interpretable without being told which is which, and nobody has asked
  for it.

  **This adds one sensor to every installation using local mode on a PI30
  inverter.** Nothing else moves.

- **A control reads the inverter's own value where the cloud has none** (#111,
  reported by @albertdb, with a second account confirming it in #99). On a
  hybrid entry with local control on, the control entities existed and writes
  worked and they showed no value at all - and the value appeared when the
  *cloud* next answered rather than when the inverter next reported. Three
  things fill the cloud's value cache and none of them is the inverter, so an
  entry whose cloud had not answered since it loaded could have the inverter
  reporting all eleven of its settings with every control reading blank.

  A control now falls back to the inverter's own read-back, in the platform's
  own word for the setting, behind the same gates a sensor is published
  behind since #93: local control on for the entry, the collector answering
  now, a pairing this devcode's evidence supports, and exactly one platform
  option code translating to the reported value. A quantity the platform
  offers no options for is answered with the inverter's own figure.

  Two things it deliberately does not do. It is consulted **only** where the
  cloud has no value, so a control showing a value today goes on showing the
  same one and the cloud's figure wins the moment it arrives. And the
  read-back is **not** written into the cloud's value cache: that cache is
  what the cloud's own retry budget and a download's `control_reads` section
  are counted from, and filling it from the local link would end the retries
  early and leave a download unable to tell "the cloud never answered" from
  "the cloud answered". Entries without local control, which is the default,
  are untouched.

- **The local log can show the inverter frames** (#98, asked for by
  @TBRoach). `custom_components.dessmonitor.local.server.frames: debug`,
  named beside the integration's own logger, adds the payload of every
  forward request and reply, rendered both as hex and as text for the
  printable bytes - a PI30 or P17 command is ASCII with a binary checksum on
  the end, while SMG is Modbus, where every byte is a number, and a collector
  whose framing is in question needs whichever of the two its traffic is.

  It is a separate logger on purpose. Every other debug line in the local
  package is payload-free and the local-mode guide says so, which is a
  promise to every installation rather than a detail, so turning the
  integration up to debug does not start putting an inverter's answers in the
  log; one more line of YAML does. Four rounds of diagnosis on the collector
  in #98 were answered by counting bytes rather than reading them, and what
  is still unknown about that firmware - what a non-empty reply from it looks
  like - is a question no log has been able to answer.

- **Devcode 6400 support, for the PIP 12KW MAX off-grid machine** (#115, by
  @nasko77, from a diagnostics download on a 12 kW 220-240 V unit with both
  AC outputs live). Sixty-four of the collector's seventy-eight readings
  reached no entity before this, because no profile for the devcode existed.

  What it now publishes: both arrays as voltage, current and charging power;
  the battery as voltage, state of charge, charge and discharge current and
  charge and discharge power; the first AC output as voltage, frequency and
  apparent power beside the machine's active power and load percent, and the
  second output as its own voltage and frequency; grid voltage, frequency,
  import power and feed-in power; the running state, the output priority and
  the charger priority; seven nameplate ratings as diagnostic sensors; and
  twenty-four counters - a day, a month, a year and a lifetime figure for
  each of PV generation, load consumption, battery charge, battery
  discharge, grid import and grid export.

  Every counter arrives in watt-hours and every sensor publishes
  kilowatt-hours, the lifetime figures included: this collector reports
  610900 Wh against the summary endpoint's 610.9 kWh in the same download,
  where devcode 2452 reports its own lifetime figure in kilowatt-hours
  already. The scaling is therefore declared per devcode from the unit the
  collector itself labels each counter with.

  The nine setpoints the collector returns among the telemetry are declared
  as settings rather than mapped onto sensors, each checked against the
  control it is the value of, so the support card no longer reports them as
  readings that are missing. Reading titles are resolved the way devcode
  2451 resolves the same spellings, since the two collectors share a
  vocabulary and one vendor title must not mean two things.

  Ten canonical readings are new and reach no existing installation: battery
  discharge power, grid feed-in power, the monthly and yearly battery charge
  and discharge counters, and the daily, monthly and yearly grid import and
  export counters.

- **Devcode 2334 writes five more settings over the local link** (#114, by
  @banyaigabor-web, from a diagnostics download on an EASUN 3.5 kW / 24 V
  hybrid behind an Eybond collector speaking PI30). Output source priority,
  output frequency, maximum AC charging current, and the bulk and float
  charging voltages now pair with the inverter's own `POP`, `F`, `MUCHGC`,
  `PCVV` and `PBFT` commands, so a write on any of the five reaches the
  inverter directly and is reported only once the inverter has read the new
  value back. Before this, three of the devcode's nine controls paired and
  the rest went through the cloud - which is the path a local link exists to
  survive, and the reporter spent about 25 hours of the 12 December platform
  incident unable to write a charging voltage with the inverter answering
  every question put to it locally.

  Each pairing rests on the cloud control and the inverter's rating reply
  carrying the same figure in the same download, and the figures are asserted
  against the committed evidence rather than described in a comment. The
  battery type is deliberately left to pair on its labels, since declaring
  that vocabulary would withdraw the two options that already translate to
  gain the one that does not; the total charging current and the charger
  priority are left alone because each has only one of the two sides a
  pairing needs.

- **Read-only local and hybrid monitoring for the Felicity Solar IVEM5048**
  (#113, by @mmchokor, verified on CPU1 firmware 1.401 behind an Eybond Wi-Fi
  Plug Pro-03). Thirteen readings - operating mode, charge stage, grid
  status, voltage and frequency, battery voltage, current and power, output
  voltage, active and apparent power, and PV voltage and power - are read
  straight off the inverter over Modbus function 03 every five seconds,
  against the cloud's five minutes. They overlay the cloud entities this
  devcode already publishes, so no entity is added and none changes its
  identity; state of charge and the energy counters stay cloud-sourced,
  because those registers were not verified on hardware.

  This is the fourth protocol this integration speaks locally, after
  Voltronic PI30, PI18/P17 and MUST-family SMG, and the first contributed
  one. It is also the honest answer to #110: the same devcode's owner
  measured the vendor's surviving endpoint serving a snapshot six hours stale
  during the 12 December incident, and an inverter on the owner's own network
  answers in five seconds while the platform refuses every request.

  The driver is tried last, after the three that shipped before it, so
  hardware an existing driver identifies never reaches it and no existing
  installation pays an extra probe round. Its gate is three conditions: the
  collector's tunnel code must be 258, the device address 0 or 1, and
  registers `0xF800`-`0xF801` must read the IVEM5048's own identity. Tunnel
  code 258 is shared with PI30 machines, which is why both the ordering and
  the identity read matter.

- **A local driver declares how its readings are handled** (#113). Whether
  one poll carries a device's whole reading set, whether a reading survives
  the link dropping, whether samples are dated, whether an undetermined
  register is omitted, and whether the cloud pairing is made by verified
  route: five policies that used to be decided by comparing a driver's name
  in the local coordinator and the hybrid merge. Each driver now states its
  own, and the defaults are what the three existing drivers already did, so
  nothing about them changes. Two of the five decide what an entry publishes
  when readings stop arriving, which is the question #99 was about, and they
  were the two being answered two different ways in one module.

- **Read-only cloud support for the Felicity Solar IVEM5048 (devcode 2490)**
  (#108, by @mmchokor, verified on CPU1 firmware 1.401 behind a Wi-Fi Plug
  Pro-03 on 3.1.1.1). Grid and output measurements, battery power and
  current, BMS state of charge, PV voltage and power, the five power-flow
  and connection states, and daily, monthly and yearly figures for both PV
  generation and load consumption. The inverter's own AC input frequency
  read zero even in bypass on the sampled firmware, so a reported zero is
  published as unknown rather than as 0 Hz, and `Energy stored function`
  becomes a diagnostic counter in kWh because its lifetime meaning is not
  yet established. Controls are withheld until a download shows what this
  platform offers for them.

  The daily PV counter publishes through the existing `energyToday`
  entity, and a profile can now declare `sensor_source_aliases` so that
  counter answers to the devcode's own title as well as the plant
  summary's: whichever of the two arrives first, the entity is the same
  one, with the same unique id and history.

- **The day's PV energy is read locally on the extended PI30 inverters that
  answer `QED`** (#101, by @gander88, verified on an Axpert MAX 7200 through
  an Eybond collector). `QEDyyyymmdd` returns eight digits of watt-hours and
  the sensor publishes kWh, so a daily counter that used to be as fresh as
  the last cloud refresh now follows the inverter within the minute. The
  inquiry is asked only of an inverter whose status reply carries PV charge
  power, at most once a minute, backing off to five on a timeout and stopping
  for the session on a refusal: the link to the inverter carries one
  transaction at a time.

  In hybrid mode this replaces the value of the daily counter the entry
  already publishes and never adds an entity, so the sensor keeps its
  identity, its unit and its history. Between midnight and the first local
  reading of the new day, the counter reads unknown unless the cloud sends a
  total dated to that day; an undated or previous-day total is withheld rather
  than published as today's figure (#117, found and fixed by @gander88), which on a counter Home Assistant reads as only ever
  increasing would be yesterday's total arriving as this morning's
  generation. Once a day has been confirmed locally, that day's highest
  confirmed figure is held through a collector outage instead of going
  unknown. A local-only entry gains the sensor, as it has no cloud counter to
  overlay. Nothing changes on an inverter that does not answer the inquiry,
  which is every PI30 unit on the 17-field status layout.

  The query carries Home Assistant's own date: an inverter in another time
  zone is asked for the wrong day around midnight. Said where the next person
  reads it, in [docs/LOCAL_MODE.md](docs/LOCAL_MODE.md); unmeasured, because
  the hardware this was confirmed on is in Home Assistant's zone.

- **The local probe can ask whether an inverter answers one more command.**
  `tools/cli/dessmonitor_cli.py local-probe --try-command QPIGS2` sends one
  extra read-only inquiry after the normal probe and reports the reply's bytes
  as hex and printable ASCII, with whatever the existing parser makes of it.
  Repeatable up to twelve times, and `--try-protocol` frames them when
  discovery found nothing - which is when it is worth the most.

  This is a maintainer tool, not part of the integration, and it closes the
  gap both #100 and #102 stalled on: a reading a local entry is missing comes
  from a command nobody here can confirm, on hardware no maintainer has, and
  there was no way to ask a reporter to find out. The bytes come first on
  purpose - the layout of an unconfirmed command is not something to guess at,
  and a hex reply beside the figure the vendor app shows for the same moment
  is what a decoder gets written from.

  Inquiries only. A command that does not read as one, or whose name begins
  with a setter from the protocol tables, is refused before anything is sent:
  a reporter runs this against their own live inverter, over a link that
  carries one transaction at a time. The builder the integration itself polls
  through keeps its closed list, and a test now holds it there.

- **Devcode 752 is supported**: a Kstar KSG 5K DM single-phase on-grid string
  inverter with three trackers, reported through ShineMonitor (#95, thanks to
  @Unkie-NL for the download). Five of its thirty-two readings reached a
  sensor; every one of the twenty-two that carry a unit now either does or is
  declared as a field this hardware does not fill. That is all three
  trackers, the array total, the R-phase grid voltage and current, the
  heatsink, the DC bus, the lifetime energy counter and the day's peak
  output.

  **The energy sensors read zero because the plant summary did.** `Total
  energy` stood at 33057 kWh in the same payload where the summary's
  `energyTotal` read `0.0000`, and the summary is what fed the sensor. The
  inverter's own counter now feeds Energy Total, and the summary's
  `energyTotal` and `outpower` are mapped onto the readings they duplicate so
  the zero stops publishing an entity beside the real one. `energyToday` has
  no counterpart on this collector - it reports no daily energy figure at all
  - so that one keeps reading the vendor's unset zero.

  One new canonical sensor, Today Peak Power, for the day's highest output:
  2232 W against 486 W live, which is a high-water mark nothing already here
  holds. It is published without a state class, because it steps down to the
  day's first reading at midnight.

  The S and T phases, `NBUS voltage` and `Module temperature` are declared
  absent rather than mapped, so they no longer count as missing readings and
  no sensor is published that would read zero for ever: the unit is
  single-phase, `PBUS voltage` reads 375.2 V and so is a whole DC link rather
  than half of a split one, and a module at 0.0 degrees beside a heatsink at
  34.8 is an unfitted sensor. `Grid connected number` stays unmapped because
  it carries no unit and no report says what it counts.

- **Devcode 2394 is supported**: a 24 V off-grid inverter/charger sold as an
  MPPT24V-60A-5000W, reported through DessMonitor (#94, thanks to @Alixgrim
  for the download). It reports the smallest vocabulary any committed
  download carries - ten readings in all - and seven of them already reached
  a sensor. The three that did not all carry a unit, which is what held the
  Repairs card open: the mains voltage and frequency now reach Grid Voltage
  and Grid Frequency, and the collector's single unqualified `temperature`
  reaches the inverter module temperature, the same key devcode 6513's one
  temperature reaches. No new canonical sensor and no entity move.

  The plant summary's `outpower`, `energyToday` and `energyTotal` read
  `0.0000` on this account. `energyToday` stays that way, because this
  collector reports no daily energy figure of its own for it to be mapped
  onto. The other two are mapped onto the readings they duplicate, so the
  zero stops publishing an entity beside the real one - and that is an entity
  move for anyone already running this devcode, described under Changed
  below. The three control fields it advertises are the inverter's AC power
  switch, so all three remain registered disabled.

### Changed
- **Upgrade note, devcode 752 only: `Inverter Output Power` is replaced by
  `Output Power`.** This devcode gains support in this release, and until now
  its owners had the plant summary's `outpower` - which reads `0.0000` on
  that account while the inverter reports the real figure. The profile maps
  that title onto the inverter's own `Output Active Power`, so the zero stops
  publishing an entity beside the real one.

  The two are not the same entity and the history is deliberately not carried
  across: the summary field is in kilowatts and the reading is in watts, so
  handing the old record over would leave a thousandth of every figure ever
  recorded in the statistics and call it the same sensor. **What to expect:**
  the old `Inverter Output Power` entity stops updating and can be deleted,
  and a new `Output Power` entity appears carrying the figure the inverter
  actually reports. Any dashboard or automation referencing the old entity
  needs pointing at the new one. Nothing else on this devcode moves - its
  `Energy Total` keeps its entity and its history, as described under Fixed.

  No other devcode is affected. This is the single entity move in this
  release, and it was found by the measurement step the release guide now
  describes rather than by a reporter.

- **Devcode 697 publishes its two charger readings as `PV Charger Current` and
  `PV Charger Power`** (#103, #106, on @ebolysoft-sl's measurements). Two
  windows on that reporter's MD PV18-5048 VHM settled what the fields measure:
  on 2026-11-14 the generator charged the battery at 17-18 A on the AC input at
  night and both fields stayed at zero, and on 2026-12-07 the generator carried
  the load with the inverter in bypass while the array charged the battery and
  both fields tracked the battery's own current across the Grid-Tie boundary in
  both directions. The second window is what makes the first conclusive: this
  firmware does fill the fields while in Grid-Tie, so the zeros were about the
  source and not the work state.

  *Upgrade note:* on devcode 697 these two sensors change their **displayed
  name only**. The unique id, the entity id, the unit, the device class, the
  state class and the recorder history are all unchanged, so nothing has to be
  updated and no automation or dashboard breaks. A name you have customised in
  Home Assistant stays customised. Devcode 2500, which sends the same two
  titles with no such measurement behind them, is untouched.

- **Devcode 2334, 2428 and 2449's `Model` reading stays unmapped, and now says
  why** (#116). Those three devcodes report the inverter's running state under
  that title and it reaches no entity, which read as three devcodes publishing
  nothing for a reading the vendor sends - the shape of an ordinary devcode
  gap. Their own committed downloads say otherwise: each sends `Operating
  mode` in the same payload, as "Battery" where `Model` says "Battery Mode",
  and that title resolves to the canonical reading on its own. Those owners
  have the sensor already.

  Mapping `Model` beside it would give one key two readings in one payload,
  so one of the two is dropped in silence and whichever won would decide the
  wording every installation of three devcodes publishes. Devcode 6400 maps
  the title because that collector sends no `Operating mode` at all. Each
  profile now records this, and a test holds both halves so the next reading
  of the same evidence does not reach the same wrong conclusion.

- **The installation steps name the Marketplace as well as HACS.** Home
  Assistant 2026.11 folded HACS into the core software as Marketplace, at
  Settings > Marketplace; an existing HACS installation migrates by itself on
  the first start after that update, and 2026.11 and newer no longer accept a
  standalone HACS. Nothing about how this integration is distributed changed -
  the catalog, this repository's `hacs.json` and the validation workflow are
  all still what the Marketplace reads - but every instruction naming a panel
  was written for the old one, including the release-candidate steps, which
  send a tester to a three-dot menu that is no longer there. Both paths are
  documented until 2026.10 is out of the field.

- Skip empty sensor readings so a later matching point can supply a value.
  A numeric zero is still published; only an empty string is passed over.

- **A devcode profile can name a shared reading without moving its entity**
  (#106). A reading's canonical key carries its display name, and the key is
  shared by every devcode whose raw title resolves to it, so a reading whose
  correct name is hardware-specific had no way to be named: the only lever was
  to map the title onto a different key, and the unique id is built from the
  key. `sensor_display_names` changes the name and nothing else, and it reaches
  the two seams that decide whether two readings would publish one name, so an
  override cannot reintroduce the duplicate-name defect from #58. A devcode
  that declares none is unchanged everywhere, and a test says so for every
  profile in the tree. Declaring one is documented in
  [docs/ADDING_DEVCODES.md](docs/ADDING_DEVCODES.md), including the rule that
  it may only rest on that devcode's own committed evidence.

- **A bug report about local mode now asks for the download that carries it.**
  The local transports, their session timings and the local control write
  history are in the download on the *integration entry*; the one on the
  inverter's device page carries that device's readings, controls and devcode
  support and nothing about the link. Every reply in #98 asked for the
  session block and every file attached was the device one, which is the
  form's fault and not the reporter's. The bug report form and the README say
  which is which, and the release-candidate guide names HACS's current
  "Install another version" label alongside the older "Redownload" (#98).

- The hybrid daily PV energy arbitration reads the day's cloud high-water
  mark once per device instead of in each of its four branches (#104, by
  @gander88). The same-day floor still keeps a lower first `QED` reading from
  looking like a counter reset, and a retained previous-day value is still
  withheld; no published figure changes, and the midnight test now covers a
  valid cloud reading of 0 kWh being held once the source falls back to the
  cached snapshot.

- **A setting the inverter reports locally is published from its own
  read-back** rather than from the cloud snapshot, where local control is on
  (#93, thanks to @DennisAppelman for the measurement and for #87 and #88
  before it). A setting the collector returns among the telemetry is only as
  fresh as the cloud refresh that carried it: on an account polling every ten
  minutes because anything shorter times out, Output Priority showed a mode
  the inverter had left eight minutes earlier while the local link had the
  new value in two and a half seconds. An automation reading that sensor to
  decide whether to switch sends the same command again.

  The word published is the platform's own, not the inverter's, so an
  automation comparing the sensor against the string it has always read still
  matches: the PI30 command calls its option 1 "Solar first" where the
  platform calls it "Solar Utility Bat", which devcode 2449's profile maps on
  to "Solar → Utility → Battery". No entity, unit, state class or option is
  added, and the select entities still show what the platform reports.

  Nothing is inferred, because the two sides' option lists are two different
  vocabularies and pairing one positionally sets the wrong register (#87). A
  reading is replaced only where local control is on for the entry, the
  collector is answering now, the cloud control and the local setting are the
  same register on this devcode's evidence, exactly one of the platform's
  option codes translates to the reported value through the same table a
  write uses, and the reading already carries one of that control's own
  option labels that no other control offers. Anything else keeps the cloud's
  figure. Local control is off by default, so no installation starts doing
  this on an upgrade.

  A setting changed in the vendor app or on the inverter's panel is picked up
  on the local settings cycle, about two minutes at the default poll
  interval; a write made from Home Assistant is published as soon as the
  inverter confirms it.

### Fixed
- **PI18 inverters no longer drop out of local mode on valid replies** (#121,
  from @DastardlyBaker's log). About one status reply in fifty was rejected
  with `inverter response CRC does not match`. Three in a row were logged as
  `Local inverter stopped answering status requests` and moved the readings to
  the cloud, and one during a reconnect discarded an inverter that had already
  identified itself. The log matches firmware that escapes reserved bytes in
  the CRC of its replies, which the PI18 document does not describe. PI18
  replies are now accepted with either encoding. Anything else is still
  rejected, P17 and PI30 are unchanged, and so is everything sent to the
  inverter.

- **A control written from Home Assistant is no longer re-read every five
  minutes** (#121). The written option's key was compared as text with the
  label the API answers, so every read looked like a change made elsewhere. It
  was logged that way and kept the control on the shortest read interval. The
  value shown was correct and does not change.

- **The diagnostics download no longer reports a past run of dropped
  connections on a healthy local session** (#120, seen in @TBRoach's
  download). The count was cleared only when the collector itself ended a
  session that had held, so a link up for hours still read as 49 immediate
  disconnects in a row. Only the diagnostics and the log wording change.

- **`local-probe` runs again without Home Assistant** (#111, found by
  @albertdb and @DennisAppelman). The PI30 daily energy reading imported
  Home Assistant's clock into a module the command-line tool loads on its own,
  so the probe stopped with `ModuleNotFoundError` on any machine that was not
  running Home Assistant. The import now falls back to the system clock only
  where Home Assistant is absent, and a test loads every module the tool needs
  with Home Assistant blocked. The integration itself is unaffected.

- **A local disconnect during a cloud outage no longer republishes old
  readings** (#99). The hold added for this covered the cloud refresh but not
  the update a dropped local link sends on its own, so State of Charge and the
  other readings could still step back to the last cloud snapshot.

- **A verified local write is no longer undone by an older cloud reading**
  (#111, reported by @DennisAppelman). On a hybrid entry with local control, a
  select could show the written option for about a minute and then fall back to
  the previous one, because a cloud snapshot measured before the write arrived
  after it. The written value now stays until the inverter itself reports
  something else. Selects and numbers are both covered.

- Hybrid PI30 daily PV energy ignores undated cloud totals for known QED
  devices. A prior-day cloud total can no longer be saved as today's local
  reading. The existing entity is updated by the next valid QED reply.

- **A collector frame this integration has no handler for no longer ends the
  session** (#98). A collector speaks more of its own protocol than the
  integration reads - there is a parameter channel it never asks for - and any
  function code outside the two it does handle was refused, which closes the
  connection. In @TBRoach's log that close is ours, not the collector's: every
  session ends with "unsupported collector function code 0" a couple of
  seconds after the address sweep, having answered every register at the
  address where the inverter actually is.

  Such a frame is now dropped and the session kept. Past eight in one session
  it still ends, because the likelier reading by then is that the frame
  boundaries are wrong and reading on from a desynchronised stream finds
  nothing - which is a better message than the old one either way.

- **A vendor field that is a number no longer takes an entry's devices with
  it.** The device registry refuses a model or software version that is not a
  string, and it raises rather than ignoring it, so one numeric value in a
  device record would leave an entry with no devices and no entities at all.
  This was reachable: some devcodes report their software version as a bare
  number, which is why `Software version` is the declared exception among the
  sensor value types, and the same payload feeds the registry. Every vendor
  value reaching it is now coerced, and one that could not be a name - a
  structure rather than a scalar - is dropped rather than rendered into one.

- **A second PV string's power is no longer read out of the wrong field on
  the PI30 firmware that answers `QPIGS2` with more than three.** That
  inquiry has three documented and mutually incompatible layouts and the
  field count is what tells them apart; only the first three fields were
  read, whatever arrived after them. On the thirteen-field layout the third
  field is the battery voltage measured by the *second* charge controller
  rather than power, so a 48 V bank published about 54 W of PV2 charging
  power - a plausible figure in a plausible range, which is why nothing ever
  reported it. That layout's power is the fourth field, and its last field is
  the array's total charging power, which is now published as well.

  The eleven-field layout is a split-phase machine's second AC output and
  contains no PV measurement at all; read as PV2 it gave 230 A, 50 V and
  230 W, each inside its range cap. It is now refused with a message naming
  the layout, because a wrong PV reading is worse than none. The
  three-field Axpert MAX reply, which is the one most installations send,
  is read exactly as before.

- **A collector no longer loses its session to the address sweep that follows
  a successful discovery** (#98, measured from @TBRoach's frame log on
  rc.6). With the frames visible, that collector answered every question put
  to inverter address 1 - the layout register, the whole 201..234 live block,
  the serial block and both identity registers, each with a valid checksum -
  and the integration correctly reported one inverter found on SMG/Modbus.
  Then the sweep moved to address 2, where nothing is installed. The empty
  reply that reports is retried once, and about two seconds after that second
  query the collector closed the connection, in five sessions out of five. So
  discovery succeeded and the session it needed to publish a reading was
  already gone: the entry rediscovered the same inverter every minute and
  published nothing, which is the "ended without a reading" loop in that log.

  An address past a verified inverter is now asked once rather than twice,
  and where the collector has answered the layout register for the inverter
  it did find, an address that does not answer that register is taken as
  silent instead of being tried against both live register maps. One query
  where there were six. Firmware that has no layout register at all is
  unaffected and its further slaves are still swept, which a test holds, so
  nothing changes for a genuine multi-inverter installation.

- **A devcode gaining support no longer costs its owners the history of the
  sensors they already had** (found while measuring this release; it affects
  devcodes 6400 and 752 here and has affected every devcode added before
  them). An account whose devcode has no profile still publishes the plant
  summary's own `energyToday`, `energyTotal` and `outpower` - correctly named,
  on the energy dashboard, with months of statistics behind them. The moment a
  profile exists those titles are mapped onto the canonical readings, which
  changes each sensor's key and so its unique id: `<serial>_energytotal`
  becomes `<serial>_energy_total`. Home Assistant has no record of that id, so
  it registered a second entity and left the first behind as an orphan holding
  every figure ever recorded against it. On an energy dashboard that reads as
  a lifetime counter starting again from zero.

  The registry record is now handed to the new key before the sensor platform
  asks for one, so the entity keeps its id, its settings and its history and
  nothing about the upgrade is visible. **The handover is refused unless
  nothing the owner can see would change**: name, unit, device class and state
  class must match on both keys. Devcode 752's `outpower` is why that rule
  exists rather than a list of keys - its profile maps it to `Output Active
  Power`, which is watts where the summary field is kilowatts, and carrying a
  record across that would leave a thousandth of each recorded figure in the
  statistics and call it the same sensor. That one is a real entity move and
  is declared as such below.

  It was invisible to the release check that exists to catch exactly this.
  `tools/entity_inventory.py` builds each side from its own
  `docs/evidence/`, so a devcode whose first download lands in the same
  release was compared against nothing at all - the tool's own notes called
  that a new devcode rather than a moved entity. It now takes `--evidence`,
  which points both sides at one set of downloads and makes the
  unsupported-to-supported transition measurable. That is how this was found.

- **A reading no longer jumps back to what the cloud last answered with when
  neither transport is live** (#99, thanks to @DennisAppelman, who tracked it
  across a day of history and then automated the download that proved it). A
  hybrid entry whose cloud is refusing and whose local link briefly reconnects
  had nothing live to publish for those seconds, and republished the retained
  cloud payload - which is the oldest reading in the entry rather than the
  newest, because whatever was published last came either from that same
  payload or from a local reading taken after it. On this reporter's install
  the cloud had been answering `ERR_SYSTEM_EXCEPTION` since 06:59 the previous
  morning, so every reconnect put that morning's State of Charge back on the
  dashboard - 42% against a battery really at 26%, with battery voltage moving
  with it - for ten to twenty seconds at a time, and once for one minute and
  fifty-eight seconds. Their emergency-charge automation stops grid charging
  above 40% for two minutes and came within two seconds of acting on a
  ten-hour-old figure.

  With nothing live the measurements already published are kept. `Data Source`
  still reads `Cached Cloud`, so an automation gated on live telemetry still
  sees the outage, and the cloud payload's own timestamp is not held, so the
  freshness sensor does not advance on a reading that did not move. A
  cloud-only entry is unaffected, and an entry that has published nothing yet
  still shows the retained snapshot, which is all it has.

- **The pairing report no longer offers a cloud control that measures
  something else** (#99, spotted by @DennisAppelman in his own download). A
  setpoint has only its figure to pair on, and figures agree by coincidence:
  his Battery Re-Charge Voltage sits at 50.0 V and his Output Frequency
  control at 50.0 Hz, so the voltage setpoint listed the frequency control as
  a candidate. Nothing was paired and no write could have gone astray, but
  that report is where a maintainer reads a pairing off before declaring it,
  and a renumbered or mismatched vocabulary written to the wrong register is
  the failure this project takes most seriously (#87).

  A figure match is now dropped when the two sides measure different
  quantities. The platform declares a unit for almost none of its controls -
  35 of devcode 2449's 39 carry none - so where it does not, the control's
  name is resolved through the same table the readings use: "Output Frequency"
  is a reading measured in Hz, while "Back to Grid Voltage" and "Battery
  Cut-off Voltage" are setpoint names it does not know, and those still pair
  on their figure as before. Only a contradiction excludes, because a
  candidate list that drops a real pairing costs more than one carrying a
  spurious entry. A name that matches is unaffected.

- **A diagnostics download taken during a cloud outage now reports the controls
  the entry is actually publishing** (#107, #109, with @Vovchykd's and
  @yurkila's files). The download asks the platform for the control field list
  again rather than reading the list the entry is serving from, so an outage
  that the stored-list restore had already survived was reported as an account
  with no controls at all: the file in #107 says `field_list_restored: true`
  beside `control_fields: []`. Every pairing a reporter gets asked for -
  `local_control.cloud_pairing`, the write history, which cloud control goes
  with which inverter command - is built from that list, so the one download
  taken in the hour when it matters answered none of those questions. The
  fetch is still attempted first, because a live list is better evidence when
  there is one, and `control_error` still names the refusal.

  The two endpoints are also asked separately now. They shared a try block, so
  `queryDeviceCtrlField` refusing discarded the parameter read as well -
  which on both of these accounts was still answering with live readings.

- **An inverter already identified on the local link is no longer thrown away
  when the session drops while the next address is probed** (#98, thanks to
  @TBRoach, whose fourth log is what made this visible). Discovery walks the
  inverter addresses behind a collector, and a lost connection part-way
  through that walk carried the finished inverters out with it: in this
  reporter's log the SMG/Modbus driver read the layout register, the whole
  201..234 live block, the serial block and both identity registers at
  address 1, and the session then died while address 2 was being probed, so
  an entry whose hardware had just decoded a complete protocol was told that
  no read-only local protocol could be identified. The inverters verified
  before the drop are kept, and the driver that read them is the one tried
  first on the next reconnect - which on a collector that holds a session for
  four seconds is the difference between local telemetry and none. With
  nothing yet verified the connection failure is reported as itself, because
  "no supported local protocol" is the message that sends a reporter to the
  devcode-support path for hardware that answers perfectly well. The same
  shape is fixed in the PI30 and PI18/P17 sweeps, where no log has shown it
  but the code was identical.

- **Devcode 2428's controls now take the local link when local control is on**
  (#99, thanks to @albertdb for the diagnostics download that settled it and
  for working out that the cloud was the thing failing). A cloud control and
  the inverter's own command are the same register under two names, and on
  this devcode all five of the pairs are spelled differently - "Output source
  priority rating" against the command's "Output Source Priority", "Max. AC
  Charging Current" against "Max AC Charging Current", a full stop apart. So
  nothing paired, and every write took the cloud path: the path a local link
  exists to survive. This owner had eleven settings reading back off the
  inverter and could not write one while the platform was refusing requests.

  Output source priority, output frequency, maximum AC charging current and
  the bulk and float charging voltages are now declared against the commands
  that write them, each from the figure the two sides carried at the same
  moment in the committed download. The charger priority is deliberately not
  declared: this platform's control template does not publish one, so there
  is nothing to pair `PCP` with, and a declaration would name a field id that
  does not exist. Where the platform offers a charging current the inverter's
  own list does not - 15 A, 25 A and everything above 80 A here - no local
  value is produced and that write takes the cloud path it always took.
  Nothing changes for an entry without local control, which is the default,
  and no entity moves.

- **A collector something else keeps claiming is no longer asked again once a
  second** (#98, thanks to @TBRoach, whose second log is what showed the
  cost). A collector being taken away reconnects within a second, discovery
  spends its first frame on a link that is already gone, and the session ends
  again: that log carried 154 of those cycles in four minutes, each one a
  redirect, a connection, a probe and a teardown. Its reporter read it as the
  integration flooding his collector, and he was right about the traffic even
  though the cause was on his network.

  While sessions keep ending without a single reading, the next one is now
  opened on a delay that doubles with the run and stops at a minute. The
  first three stay immediate, because one dropped session is ordinary and
  recovering inside a second is worth more than politeness, and one local
  reading clears the run outright. What is counted is sessions that read
  nothing rather than sessions that ended quickly: a session held open while
  we wait outlives the old window without ever having been used, which would
  have cleared the count and started the flap again at full speed. This
  changes nothing about the cause - only one local client can own a collector
  at a time - and nothing for a collector that holds its session.

  Two things about that delay were wrong in `3.2.0-rc.3`, and the same
  reporter's log on it is what said so. It never grew past its first second:
  the collector drops the session while it is still waiting out its own
  delay, which cancels it from the disconnect callback, and only the
  `ConnectionError` that no longer arrived did the counting - 173 restarts,
  every one of them announcing a one-second wait after "3 in a row". A
  session that reads nothing now counts however it ends. And the delay was on
  the wrong side of the loop: a collector reconnects because it was asked to,
  and the redirect went back out the moment a session died, so the collector
  was invited back half a second later whatever the session did. The redirect
  now waits as long as the session would. The run that sets the delay is also
  bounded now: a collector nothing else gives up on flaps for days, and the
  doubling raised `OverflowError` past its thousandth empty session rather
  than returning a figure the one-minute cap could clamp, so the session
  would have begun failing on arithmetic instead of opening.

- **A collector that frames an empty inverter reply with a length of zero no
  longer loses its session** (#98, thanks to @TBRoach, whose fourth log is
  the one that could show this). The transport header's length field is meant
  to count the address and function-code pair along with the payload, so an
  empty reply reports 2. This collector's firmware - WFBLE.DTU.Bar 8.50.18.3 -
  counts the payload alone and reports 0, and read our way that declares a
  six-byte frame: shorter than the eight-byte header already in hand. It was
  refused, and refusing it closed the connection, which ended discovery on
  its very first query.

  Both conventions put the same eight bytes on the wire and nothing after
  them, so the only self-consistent reading of a length below the pair is the
  header by itself, and that is how it is now read: an empty inverter reply,
  which every driver already treats as an ordinary outcome and moves past.
  Discovery therefore gets to try its remaining queries and the other two
  protocols instead of dying on the first one. A session says so under
  `local.transports[].session.length_field_counts_payload_only` in the
  download on the integration entry.

  This could only ever have been seen on a collector that holds a session:
  while that one was flapping, the same rejection was two lines in 83 and
  read as a frame truncated by a teardown. With the restart delay above
  giving it room, it became five sessions out of five, each one ending 2.1
  seconds after the only query it was asked. An oversized length is still
  refused, which is the bound that matters - nothing can be made to allocate
  on our side. No installation that reads telemetry today sent a frame this
  changes the handling of: these were fatal.

- **A control reads unknown beside a platform answering with its own option
  in another case** (#99, thanks to @albertdb for the suggestion as well as
  the download). Devcode 2428's Battery Type offers `12338: USER` and the
  platform answers "User", which matched no key and no label, so the value
  was recorded as unmatched and the entity showed nothing while the
  inverter's `PBT` said 2 - which is USER. A reported value is now compared
  with case and surrounding space ignored, after the comparisons as given and
  as numbers, and only where exactly one option answers to it: a list that
  spells two options the same but for their case still resolves to nothing
  rather than to whichever came first. The key is returned in the vendor's
  own spelling, because that is what a write has to send. This can only turn
  a control that read unknown into one that reads, since a value any option
  already matched never reaches the comparison.

- **A local-control pairing a diagnostics download could see is now reported**
  rather than left to be read out of the file by hand. The pairing report
  named a candidate for a setpoint whose figure agreed, but treated every
  option-kind setting as a selection whose codes prove nothing - so a
  quantity offered as a list, which the translation has always paired on its
  figure, came back with an empty candidate list beside a cloud control
  holding its exact value. Devcode 2428's charging current was one of three
  that had to be found by reading the download (#99).
  `tools/evidence_from_diagnostics.py` also keeps a device download's own
  `local_control` section now, so the inverter's side of a pairing survives
  into committed evidence instead of being dropped; it says plainly that no
  checksum covers that section.

- **A local-only entry's support report no longer calls a fully working
  inverter "unsupported"** (#100, thanks to @Neohova, whose report is what
  made this visible). The number a local entry carries is the collector's
  tunnel code, not a cloud devcode: 258 on the PI30 collectors, 2452 on the
  PI18 ones. A devcode profile for a tunnel code will never exist and would
  do nothing if it did, because the protocol driver names every reading
  itself and publishes only the ones it named. So the verdict was always
  "unsupported", and whether a local owner ever saw that word depended on
  whether their tunnel code happened to collide with a cloud devcode that has
  a profile - 2452 does, 258 does not - which is to say on nothing about
  their hardware at all.

  A local report now says `local_transport` and carries one sentence saying
  what the number is and where a missing reading actually belongs. Cloud and
  hybrid reports are judged exactly as before: hybrid's devcode is a real
  devcode, and its profile decides what the cloud half publishes. The device
  support form says the same thing where someone is about to fill it in.

- **A collector that is being taken away by something else on the network now
  says so**, instead of repeating one line that names nothing to look for
  (#98, thanks to @TBRoach for the log, which is what made the pattern
  visible). A collector accepts a redirect from any host and only one local
  client can own it at a time, so a session dropped a fraction of a second
  after it opens has one usual cause: another integration or add-on reading
  the same collector, a second instance of this one, or a LAN watchdog. In #76
  that read exactly like a firmware timeout and was the reporter's own
  watchdog. The log in #98 carried this condition 578 times in six minutes,
  twice over, and said none of it.

  A run of immediate disconnects is now counted, the cause is named once, and
  the repeats go to debug until the collector holds a session again. A
  diagnostics download carries the count under
  `local.transports[].session.immediate_disconnects_in_a_row`, so a file taken
  after the log has scrolled away still shows it. One disconnect after a
  working session reads as it always did.

- **A dropped sample on a lifetime energy counter no longer reads as a meter
  reset** (#103, thanks to @ebolysoft-sl for spotting it in their own
  history). A reading that only counts upwards and never starts over has no
  legitimate route back to zero, and this account's Accumulated PV Power read
  0 for one 04:49 sample before returning to 3932 kWh. Home Assistant reads
  that pair as a reset followed by 3932 kWh of generation at five in the
  morning, and the energy dashboard keeps the spike.

  The last positive figure the vendor sent is now held over a zero on the
  counters that never start over, for at most three samples in a row - a
  quarter of an hour at the default interval - so a counter that really is at
  zero, because the hardware was replaced or the inverter's totals were
  cleared, still publishes that. A daily, monthly or annual counter is not
  touched at all: midnight is a genuine reset there, and holding it would be
  the defect. Which counters are which is written out rather than inferred
  from their names, and a new one that says neither fails the test suite.
  Nothing is synthesised: the figure published is one the vendor sent.

- **A cloud outage no longer takes every control entity with it** (#99, thanks
  to @DennisAppelman for the diagnostics download and the timeline, and to
  @albertdb and @DmitryKudashev for confirming it). A cloud control exists
  because the platform says it does, and it says so through one endpoint. When
  `queryDeviceCtrlField` answered `ERR_SIGN` through the DessMonitor
  maintenance window of 4-5 December, a hybrid entry came up on its cached
  snapshot with five-second local telemetry and local control enabled, and
  published no selects at all - which is the one hour in which being able to
  start charging from the grid mattered. Its owner changed the setting on the
  inverter's own panel while the battery went from 41% to 19%.

  The controls are now published from the last field list the platform gave
  for that device, which is kept beside the cached snapshot it belongs to. A
  hybrid entry with local control on can therefore still write the setting
  over the local link, and the locally reported read-back from #93 reaches the
  priority sensors, both of which needed that list to exist. Only the template
  is restored - the ids, the kinds, the option vocabularies - and no value
  comes with it, so a control nothing has answered for reads unknown as it
  always has. A live list replaces the restored one the moment the platform
  gives one, and a device the platform has never answered for is still asked a
  bounded number of times and no more (#62). A diagnostics download says which
  list a device's controls came from, under `control_reads.field_list_restored`.

- **A control written over the local link no longer snaps back to its previous
  option a few seconds later** in hybrid mode with local control enabled
  (#96, thanks to @DastardlyBaker for the log and the diagnostics download,
  and to @albertdb for confirming it on 3.1.0). The write itself was never
  lost - the inverter had the new setting and acknowledged it, and the
  download recorded it as verified - but the local and cloud transports keep
  their own value caches, keyed differently on purpose, and only the local
  one was written. The control entities read the cloud's, so the next local
  telemetry push put the pre-write value back on screen: five seconds at the
  default poll interval, not the next cloud refresh. An owner watching the
  entity could only conclude the write had failed, and an automation reading
  it sent the command again every minute.

  A verified local write is now recorded against the cloud control as well,
  in the cloud's own vocabulary. A write the local link refuses still falls
  back to the cloud exactly as before, and is recorded there by the cloud
  seam. Nothing changes for an entry without local control, which is the
  default.

- **A token the platform has stopped accepting is now replaced instead of
  being used until its expiry** (#103, thanks to @ebolysoft-sl for staying
  with it through four days of it, and to @albertdb, whose workaround is the
  diagnosis). A token was only ever renewed when the expiry the platform
  issued it with had passed. The platform can invalidate one long before
  then, and through the DessMonitor maintenance window of 4-7 December 2026 it
  did: every signed request answered `ERR_NO_AUTH` or `ERR_SIGN` while the
  same account worked in the vendor app and on the portal. Nothing asked for a
  new token, the stored one survived reloads and restarts because its recorded
  expiry was still in the future, and three accounts served a cached snapshot
  for days. One of them got the cloud back by editing the expiry out of Home
  Assistant's storage by hand.

  A rejection that names the token now discards it and logs in again, once,
  and the refused request is re-sent with the new one. A signature is checked
  before the action behind it is dispatched, so the rejected request was never
  carried out and nothing is repeated by re-sending it. Bounded on both sides:
  one retry per request, never for the login itself, and at most one login a
  minute across the entry, so a platform that is refusing logins as well is
  not asked once per request in flight. Any other error is reported exactly as
  before. A request is also no longer signed with no token at all, which is
  the state a refused login used to leave an entry in until it was reloaded.

- **Reconfiguring a hybrid entry no longer turns local control back off**
  (#99, thanks to @albertdb for noticing the form). The local section of the
  options flow showed "Read settings only" however the entry was set, and the
  field carries a default, so a submission sent what the form showed: opening
  that section to change a collector address and saving it disabled local
  writes. The same form on a local-only entry showed the stored choice
  correctly, which is why it looked like a hybrid-only fault in the controls
  themselves. The form now shows what the entry has, during setup as well, so
  a validation error no longer loses the choice either. Nothing changes for an
  entry whose options are not re-saved.

## [3.2.0-rc.12] - 2026-12-19

### Fixed
- **PI18 inverters no longer drop out of local mode on valid replies** (#121,
  from @DastardlyBaker's log). About one status reply in fifty was rejected
  with `inverter response CRC does not match`. Three in a row were logged as
  `Local inverter stopped answering status requests` and moved the readings to
  the cloud, and one during a reconnect discarded an inverter that had already
  identified itself. The log matches firmware that escapes reserved bytes in
  the CRC of its replies, which the PI18 document does not describe. PI18
  replies are now accepted with either encoding. Anything else is still
  rejected, P17 and PI30 are unchanged, and so is everything sent to the
  inverter.
- **A control written from Home Assistant is no longer re-read every five
  minutes** (#121). The written option's key was compared as text with the
  label the API answers, so every read looked like a change made elsewhere. It
  was logged that way and kept the control on the shortest read interval. The
  value shown was correct and does not change.

## [3.2.0-rc.11] - 2026-12-18

### Added
- **Expanded local telemetry for Felicity Solar IVEM5048** (by @mmchokor).
  Power-flow status uses the existing status word. Verified firmware 1.401
  also supplies local BMS SOC and Load Percentage on staggered read-only
  polls. Hybrid mode retains eligible optional readings across a verified
  reconnect with their original timestamps. Optional readings use elapsed-time
  polling and can remain visible as Held Local after expiry during a cloud
  outage. Energy counters remain cloud-sourced.

## [3.2.0-rc.10] - 2026-12-17

### Fixed
- **Hybrid PI30 Energy Today no longer keeps yesterday's total after midnight**
  (#117, found and fixed by @gander88). An undated cloud daily total could
  seed the new day on a device with confirmed QED support and override the
  first local reading. Such totals are now ignored on known QED devices. The
  existing entity keeps its ID, units and history, and may read unknown after
  midnight until the next valid QED reply. Devices that have never answered
  QED keep their cloud fallback.
- **`local-probe` runs again without Home Assistant** (#111, found by
  @albertdb and @DennisAppelman). The PI30 daily energy reading imported Home
  Assistant's clock into a module the command-line tool loads on its own, so
  the probe stopped with `ModuleNotFoundError` on any machine that was not
  running Home Assistant. The integration itself is unaffected.

## [3.2.0-rc.9] - 2026-12-16

### Added
- **A hybrid entry can set the tunnel code override** (#98, found with
  @TBRoach). The field existed only for local entries. It is now on the local
  options form of a hybrid entry too, showing the saved value, so nothing
  changes unless it is edited.

## [3.2.0-rc.8] - 2026-12-16

### Fixed
- **A local disconnect during a cloud outage no longer republishes old
  readings** (#99). The hold added for this covered the cloud refresh but not
  the update a dropped local link sends on its own, so State of Charge and the
  other readings could still step back to the last cloud snapshot.
- **A verified local write is no longer undone by an older cloud reading**
  (#111, reported by @DennisAppelman). On a hybrid entry with local control, a
  select could show the written option for about a minute and then fall back to
  the previous one, because a cloud snapshot measured before the write arrived
  after it. The written value now stays until the inverter itself reports
  something else. Selects and numbers are both covered.

## [3.2.0-rc.7] - 2026-12-15

### Added
- **A control reads the inverter's own value where the cloud has none** (#111,
  reported by @albertdb, with a second account confirming it in #99). On a
  hybrid entry with local control on, the control entities existed and writes
  worked and they showed no value at all - and the value appeared when the
  *cloud* next answered rather than when the inverter next reported. Three
  things fill the cloud's value cache and none of them is the inverter, so an
  entry whose cloud had not answered since it loaded could have the inverter
  reporting all eleven of its settings with every control reading blank.

  A control now falls back to the inverter's own read-back, in the platform's
  own word for the setting, behind the same gates a sensor is published
  behind since #93: local control on for the entry, the collector answering
  now, a pairing this devcode's evidence supports, and exactly one platform
  option code translating to the reported value. A quantity the platform
  offers no options for is answered with the inverter's own figure.

  Two things it deliberately does not do. It is consulted **only** where the
  cloud has no value, so a control showing a value today goes on showing the
  same one and the cloud's figure wins the moment it arrives. And the
  read-back is **not** written into the cloud's value cache: that cache is
  what the cloud's own retry budget and a download's `control_reads` section
  are counted from, and filling it from the local link would end the retries
  early and leave a download unable to tell "the cloud never answered" from
  "the cloud answered". Entries without local control, which is the default,
  are untouched.

- **Local mode publishes the DC link voltage on PI30 inverters** (#100, asked
  for by @Neohova). The inverter has been sending it in every status reply
  all along - it is field 8 of `QPIGS`, documented as plain volts with no
  caveat - and the integration parsed it and threw it away, because no
  canonical reading existed for it to resolve to when that parser was
  written. Devcode 752 brought one in this release, so the figure now reaches
  a sensor. The charge controller's own battery measurement is still dropped:
  it has a key too, but a second battery voltage beside the inverter's own is
  not interpretable without being told which is which, and nobody has asked
  for it.

  **This adds one sensor to every installation using local mode on a PI30
  inverter.** Nothing else moves.

### Changed
- **The installation steps name the Marketplace as well as HACS.** Home
  Assistant 2026.11 folded HACS into the core software as Marketplace, at
  Settings > Marketplace; an existing HACS installation migrates by itself on
  the first start after that update, and 2026.11 and newer no longer accept a
  standalone HACS. Nothing about how this integration is distributed changed -
  the catalog, this repository's `hacs.json` and the validation workflow are
  all still what the Marketplace reads - but every instruction naming a panel
  was written for the old one, including the release-candidate steps, which
  send a tester to a three-dot menu that is no longer there. Both paths are
  documented until 2026.10 is out of the field.
- **Upgrade note, devcode 752 only: `Inverter Output Power` is replaced by
  `Output Power`.** This devcode gains support in this release, and until now
  its owners had the plant summary's `outpower` - which reads `0.0000` on
  that account while the inverter reports the real figure. The profile maps
  that title onto the inverter's own `Output Active Power`, so the zero stops
  publishing an entity beside the real one.

  The two are not the same entity and the history is deliberately not carried
  across: the summary field is in kilowatts and the reading is in watts, so
  handing the old record over would leave a thousandth of every figure ever
  recorded in the statistics and call it the same sensor. **What to expect:**
  the old `Inverter Output Power` entity stops updating and can be deleted,
  and a new `Output Power` entity appears carrying the figure the inverter
  actually reports. Any dashboard or automation referencing the old entity
  needs pointing at the new one. Nothing else on this devcode moves - its
  `Energy Total` keeps its entity and its history, as described under Fixed.

  No other devcode is affected. This is the single entity move in this
  release, and it was found by the measurement step the release guide now
  describes rather than by a reporter.

- **Devcode 2334, 2428 and 2449's `Model` reading stays unmapped, and now says
  why** (#116). Those three devcodes report the inverter's running state under
  that title and it reaches no entity, which read as three devcodes publishing
  nothing for a reading the vendor sends - the shape of an ordinary devcode
  gap. Their own committed downloads say otherwise: each sends `Operating
  mode` in the same payload, as "Battery" where `Model` says "Battery Mode",
  and that title resolves to the canonical reading on its own. Those owners
  have the sensor already.

  Mapping `Model` beside it would give one key two readings in one payload,
  so one of the two is dropped in silence and whichever won would decide the
  wording every installation of three devcodes publishes. Devcode 6400 maps
  the title because that collector sends no `Operating mode` at all. Each
  profile now records this, and a test holds both halves so the next reading
  of the same evidence does not reach the same wrong conclusion.

### Fixed
- **A devcode gaining support no longer costs its owners the history of the
  sensors they already had** (found while measuring this release; it affects
  devcodes 6400 and 752 here and has affected every devcode added before
  them). An account whose devcode has no profile still publishes the plant
  summary's own `energyToday`, `energyTotal` and `outpower` - correctly named,
  on the energy dashboard, with months of statistics behind them. The moment a
  profile exists those titles are mapped onto the canonical readings, which
  changes each sensor's key and so its unique id: `<serial>_energytotal`
  becomes `<serial>_energy_total`. Home Assistant has no record of that id, so
  it registered a second entity and left the first behind as an orphan holding
  every figure ever recorded against it. On an energy dashboard that reads as
  a lifetime counter starting again from zero.

  The registry record is now handed to the new key before the sensor platform
  asks for one, so the entity keeps its id, its settings and its history and
  nothing about the upgrade is visible. **The handover is refused unless
  nothing the owner can see would change**: name, unit, device class and state
  class must match on both keys. Devcode 752's `outpower` is why that rule
  exists rather than a list of keys - its profile maps it to `Output Active
  Power`, which is watts where the summary field is kilowatts, and carrying a
  record across that would leave a thousandth of each recorded figure in the
  statistics and call it the same sensor. That one is a real entity move and
  is declared as such below.

  It was invisible to the release check that exists to catch exactly this.
  `tools/entity_inventory.py` builds each side from its own
  `docs/evidence/`, so a devcode whose first download lands in the same
  release was compared against nothing at all - the tool's own notes called
  that a new devcode rather than a moved entity. It now takes `--evidence`,
  which points both sides at one set of downloads and makes the
  unsupported-to-supported transition measurable. That is how this was found.

- **A collector no longer loses its session to the address sweep that follows
  a successful discovery** (#98, measured from @TBRoach's frame log on
  rc.6). With the frames visible, that collector answered every question put
  to inverter address 1 - the layout register, the whole 201..234 live block,
  the serial block and both identity registers, each with a valid checksum -
  and the integration correctly reported one inverter found on SMG/Modbus.
  Then the sweep moved to address 2, where nothing is installed. The empty
  reply that reports is retried once, and about two seconds after that second
  query the collector closed the connection, in five sessions out of five. So
  discovery succeeded and the session it needed to publish a reading was
  already gone: the entry rediscovered the same inverter every minute and
  published nothing, which is the "ended without a reading" loop in that log.

  An address past a verified inverter is now asked once rather than twice,
  and where the collector has answered the layout register for the inverter
  it did find, an address that does not answer that register is taken as
  silent instead of being tried against both live register maps. One query
  where there were six. Firmware that has no layout register at all is
  unaffected and its further slaves are still swept, which a test holds, so
  nothing changes for a genuine multi-inverter installation.

- **A collector frame this integration has no handler for no longer ends the
  session** (#98). A collector speaks more of its own protocol than the
  integration reads - there is a parameter channel it never asks for - and any
  function code outside the two it does handle was refused, which closes the
  connection. In @TBRoach's log that close is ours, not the collector's: every
  session ends with "unsupported collector function code 0" a couple of
  seconds after the address sweep, having answered every register at the
  address where the inverter actually is.

  Such a frame is now dropped and the session kept. Past eight in one session
  it still ends, because the likelier reading by then is that the frame
  boundaries are wrong and reading on from a desynchronised stream finds
  nothing - which is a better message than the old one either way.

- **A vendor field that is a number no longer takes an entry's devices with
  it.** The device registry refuses a model or software version that is not a
  string, and it raises rather than ignoring it, so one numeric value in a
  device record would leave an entry with no devices and no entities at all.
  This was reachable: some devcodes report their software version as a bare
  number, which is why `Software version` is the declared exception among the
  sensor value types, and the same payload feeds the registry. Every vendor
  value reaching it is now coerced, and one that could not be a name - a
  structure rather than a scalar - is dropped rather than rendered into one.

- **A second PV string's power is no longer read out of the wrong field on
  the PI30 firmware that answers `QPIGS2` with more than three.** That
  inquiry has three documented and mutually incompatible layouts and the
  field count is what tells them apart; only the first three fields were
  read, whatever arrived after them. On the thirteen-field layout the third
  field is the battery voltage measured by the *second* charge controller
  rather than power, so a 48 V bank published about 54 W of PV2 charging
  power - a plausible figure in a plausible range, which is why nothing ever
  reported it. That layout's power is the fourth field, and its last field is
  the array's total charging power, which is now published as well.

  The eleven-field layout is a split-phase machine's second AC output and
  contains no PV measurement at all; read as PV2 it gave 230 A, 50 V and
  230 W, each inside its range cap. It is now refused with a message naming
  the layout, because a wrong PV reading is worse than none. The
  three-field Axpert MAX reply, which is the one most installations send,
  is read exactly as before.

## [3.2.0-rc.6] - 2026-12-14

Sixth candidate for 3.2.0, carrying everything in rc.1 to rc.5 plus the
changes below.
See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v3.2.0-rc.6/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**Why this candidate exists.** The fix to read first is the one in Fixed: a
hybrid entry with both transports down republished the oldest reading it held
over the newest, which on one account put a state of charge from the previous
morning on the dashboard every time the local link reconnected. That changes
what every hybrid entry publishes during a cloud outage and has not been in a
tag before this one. The rest is new hardware - two devcodes and a fourth
local protocol - and none of it moves or renames an entity on any existing
installation.

### Added
- **The local log can show the inverter frames** (#98, asked for by
  @TBRoach). `custom_components.dessmonitor.local.server.frames: debug`,
  named beside the integration's own logger, adds the payload of every
  forward request and reply, rendered both as hex and as text for the
  printable bytes - a PI30 or P17 command is ASCII with a binary checksum on
  the end, while SMG is Modbus, where every byte is a number, and a collector
  whose framing is in question needs whichever of the two its traffic is.

  It is a separate logger on purpose. Every other debug line in the local
  package is payload-free and the local-mode guide says so, which is a
  promise to every installation rather than a detail, so turning the
  integration up to debug does not start putting an inverter's answers in the
  log; one more line of YAML does. Four rounds of diagnosis on the collector
  in #98 were answered by counting bytes rather than reading them, and what
  is still unknown about that firmware - what a non-empty reply from it looks
  like - is a question no log has been able to answer.

- **Devcode 6400 support, for the PIP 12KW MAX off-grid machine** (#115, by
  @nasko77, from a diagnostics download on a 12 kW 220-240 V unit with both
  AC outputs live). Sixty-four of the collector's seventy-eight readings
  reached no entity before this, because no profile for the devcode existed.

  What it now publishes: both arrays as voltage, current and charging power;
  the battery as voltage, state of charge, charge and discharge current and
  charge and discharge power; the first AC output as voltage, frequency and
  apparent power beside the machine's active power and load percent, and the
  second output as its own voltage and frequency; grid voltage, frequency,
  import power and feed-in power; the running state, the output priority and
  the charger priority; seven nameplate ratings as diagnostic sensors; and
  twenty-four counters - a day, a month, a year and a lifetime figure for
  each of PV generation, load consumption, battery charge, battery
  discharge, grid import and grid export.

  Every counter arrives in watt-hours and every sensor publishes
  kilowatt-hours, the lifetime figures included: this collector reports
  610900 Wh against the summary endpoint's 610.9 kWh in the same download,
  where devcode 2452 reports its own lifetime figure in kilowatt-hours
  already. The scaling is therefore declared per devcode from the unit the
  collector itself labels each counter with.

  The nine setpoints the collector returns among the telemetry are declared
  as settings rather than mapped onto sensors, each checked against the
  control it is the value of, so the support card no longer reports them as
  readings that are missing. Reading titles are resolved the way devcode
  2451 resolves the same spellings, since the two collectors share a
  vocabulary and one vendor title must not mean two things.

  Ten canonical readings are new and reach no existing installation: battery
  discharge power, grid feed-in power, the monthly and yearly battery charge
  and discharge counters, and the daily, monthly and yearly grid import and
  export counters.

- **Devcode 2334 writes five more settings over the local link** (#114, by
  @banyaigabor-web, from a diagnostics download on an EASUN 3.5 kW / 24 V
  hybrid behind an Eybond collector speaking PI30). Output source priority,
  output frequency, maximum AC charging current, and the bulk and float
  charging voltages now pair with the inverter's own `POP`, `F`, `MUCHGC`,
  `PCVV` and `PBFT` commands, so a write on any of the five reaches the
  inverter directly and is reported only once the inverter has read the new
  value back. Before this, three of the devcode's nine controls paired and
  the rest went through the cloud - which is the path a local link exists to
  survive, and the reporter spent about 25 hours of the 12 December platform
  incident unable to write a charging voltage with the inverter answering
  every question put to it locally.

  Each pairing rests on the cloud control and the inverter's rating reply
  carrying the same figure in the same download, and the figures are asserted
  against the committed evidence rather than described in a comment. The
  battery type is deliberately left to pair on its labels, since declaring
  that vocabulary would withdraw the two options that already translate to
  gain the one that does not; the total charging current and the charger
  priority are left alone because each has only one of the two sides a
  pairing needs.

- **Read-only local and hybrid monitoring for the Felicity Solar IVEM5048**
  (#113, by @mmchokor, verified on CPU1 firmware 1.401 behind an Eybond Wi-Fi
  Plug Pro-03). Thirteen readings - operating mode, charge stage, grid
  status, voltage and frequency, battery voltage, current and power, output
  voltage, active and apparent power, and PV voltage and power - are read
  straight off the inverter over Modbus function 03 every five seconds,
  against the cloud's five minutes. They overlay the cloud entities this
  devcode already publishes, so no entity is added and none changes its
  identity; state of charge and the energy counters stay cloud-sourced,
  because those registers were not verified on hardware.

  This is the fourth protocol this integration speaks locally, after
  Voltronic PI30, PI18/P17 and MUST-family SMG, and the first contributed
  one. It is also the honest answer to #110: the same devcode's owner
  measured the vendor's surviving endpoint serving a snapshot six hours stale
  during the 12 December incident, and an inverter on the owner's own network
  answers in five seconds while the platform refuses every request.

  The driver is tried last, after the three that shipped before it, so
  hardware an existing driver identifies never reaches it and no existing
  installation pays an extra probe round. Its gate is three conditions: the
  collector's tunnel code must be 258, the device address 0 or 1, and
  registers `0xF800`-`0xF801` must read the IVEM5048's own identity. Tunnel
  code 258 is shared with PI30 machines, which is why both the ordering and
  the identity read matter.

- **A local driver declares how its readings are handled** (#113). Whether
  one poll carries a device's whole reading set, whether a reading survives
  the link dropping, whether samples are dated, whether an undetermined
  register is omitted, and whether the cloud pairing is made by verified
  route: five policies that used to be decided by comparing a driver's name
  in the local coordinator and the hybrid merge. Each driver now states its
  own, and the defaults are what the three existing drivers already did, so
  nothing about them changes. Two of the five decide what an entry publishes
  when readings stop arriving, which is the question #99 was about, and they
  were the two being answered two different ways in one module.

### Changed
- Skip empty sensor readings so a later matching point can supply a value.
  A numeric zero is still published; only an empty string is passed over.

### Fixed
- **A reading no longer jumps back to what the cloud last answered with when
  neither transport is live** (#99, thanks to @DennisAppelman, who tracked it
  across a day of history and then automated the download that proved it). A
  hybrid entry whose cloud is refusing and whose local link briefly reconnects
  had nothing live to publish for those seconds, and republished the retained
  cloud payload - which is the oldest reading in the entry rather than the
  newest, because whatever was published last came either from that same
  payload or from a local reading taken after it. On this reporter's install
  the cloud had been answering `ERR_SYSTEM_EXCEPTION` since 06:59 the previous
  morning, so every reconnect put that morning's State of Charge back on the
  dashboard - 42% against a battery really at 26%, with battery voltage moving
  with it - for ten to twenty seconds at a time, and once for one minute and
  fifty-eight seconds. Their emergency-charge automation stops grid charging
  above 40% for two minutes and came within two seconds of acting on a
  ten-hour-old figure.

  With nothing live the measurements already published are kept. `Data Source`
  still reads `Cached Cloud`, so an automation gated on live telemetry still
  sees the outage, and the cloud payload's own timestamp is not held, so the
  freshness sensor does not advance on a reading that did not move. A
  cloud-only entry is unaffected, and an entry that has published nothing yet
  still shows the retained snapshot, which is all it has.

- **The pairing report no longer offers a cloud control that measures
  something else** (#99, spotted by @DennisAppelman in his own download). A
  setpoint has only its figure to pair on, and figures agree by coincidence:
  his Battery Re-Charge Voltage sits at 50.0 V and his Output Frequency
  control at 50.0 Hz, so the voltage setpoint listed the frequency control as
  a candidate. Nothing was paired and no write could have gone astray, but
  that report is where a maintainer reads a pairing off before declaring it,
  and a renumbered or mismatched vocabulary written to the wrong register is
  the failure this project takes most seriously (#87).

  A figure match is now dropped when the two sides measure different
  quantities. The platform declares a unit for almost none of its controls -
  35 of devcode 2449's 39 carry none - so where it does not, the control's
  name is resolved through the same table the readings use: "Output Frequency"
  is a reading measured in Hz, while "Back to Grid Voltage" and "Battery
  Cut-off Voltage" are setpoint names it does not know, and those still pair
  on their figure as before. Only a contradiction excludes, because a
  candidate list that drops a real pairing costs more than one carrying a
  spurious entry. A name that matches is unaffected.

## [3.2.0-rc.5] - 2026-12-13

Fifth candidate for 3.2.0, carrying everything in rc.1 to rc.4 plus the
changes below.
See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v3.2.0-rc.5/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**Why this candidate exists.** Two of the reports that arrived on rc.4 turned
out to be about this integration rather than about the hardware or the vendor.
In one, local discovery had decoded a complete inverter and threw it away; in
the other, the diagnostics download was describing an account that did not
exist. The rename below is the smaller change but the one to read first if you
run devcode 697.

### Added
- **Read-only cloud support for the Felicity Solar IVEM5048 (devcode 2490)**
  (#108, by @mmchokor, verified on CPU1 firmware 1.401 behind a Wi-Fi Plug
  Pro-03 on 3.1.1.1). Grid and output measurements, battery power and
  current, BMS state of charge, PV voltage and power, the five power-flow
  and connection states, and daily, monthly and yearly figures for both PV
  generation and load consumption. The inverter's own AC input frequency
  read zero even in bypass on the sampled firmware, so a reported zero is
  published as unknown rather than as 0 Hz, and `Energy stored function`
  becomes a diagnostic counter in kWh because its lifetime meaning is not
  yet established. Controls are withheld until a download shows what this
  platform offers for them.

  The daily PV counter publishes through the existing `energyToday`
  entity, and a profile can now declare `sensor_source_aliases` so that
  counter answers to the devcode's own title as well as the plant
  summary's: whichever of the two arrives first, the entity is the same
  one, with the same unique id and history.

### Changed
- **Devcode 697 publishes its two charger readings as `PV Charger Current` and
  `PV Charger Power`** (#103, #106, on @ebolysoft-sl's measurements). Two
  windows on that reporter's MD PV18-5048 VHM settled what the fields measure:
  on 2026-11-14 the generator charged the battery at 17-18 A on the AC input at
  night and both fields stayed at zero, and on 2026-12-07 the generator carried
  the load with the inverter in bypass while the array charged the battery and
  both fields tracked the battery's own current across the Grid-Tie boundary in
  both directions. The second window is what makes the first conclusive: this
  firmware does fill the fields while in Grid-Tie, so the zeros were about the
  source and not the work state.

  *Upgrade note:* on devcode 697 these two sensors change their **displayed
  name only**. The unique id, the entity id, the unit, the device class, the
  state class and the recorder history are all unchanged, so nothing has to be
  updated and no automation or dashboard breaks. A name you have customised in
  Home Assistant stays customised. Devcode 2500, which sends the same two
  titles with no such measurement behind them, is untouched.

- **A devcode profile can name a shared reading without moving its entity**
  (#106). A reading's canonical key carries its display name, and the key is
  shared by every devcode whose raw title resolves to it, so a reading whose
  correct name is hardware-specific had no way to be named: the only lever was
  to map the title onto a different key, and the unique id is built from the
  key. `sensor_display_names` changes the name and nothing else, and it reaches
  the two seams that decide whether two readings would publish one name, so an
  override cannot reintroduce the duplicate-name defect from #58. A devcode
  that declares none is unchanged everywhere, and a test says so for every
  profile in the tree. Declaring one is documented in
  [docs/ADDING_DEVCODES.md](docs/ADDING_DEVCODES.md), including the rule that
  it may only rest on that devcode's own committed evidence.

### Fixed
- **An inverter already identified on the local link is no longer thrown away
  when the session drops while the next address is probed** (#98, thanks to
  @TBRoach, whose fourth log is what made this visible). Discovery walks the
  inverter addresses behind a collector, and a lost connection part-way
  through that walk carried the finished inverters out with it: in this
  reporter's log the SMG/Modbus driver read the layout register, the whole
  201..234 live block, the serial block and both identity registers at
  address 1, and the session then died while address 2 was being probed, so
  an entry whose hardware had just decoded a complete protocol was told that
  no read-only local protocol could be identified. The inverters verified
  before the drop are kept, and the driver that read them is the one tried
  first on the next reconnect - which on a collector that holds a session for
  four seconds is the difference between local telemetry and none. With
  nothing yet verified the connection failure is reported as itself, because
  "no supported local protocol" is the message that sends a reporter to the
  devcode-support path for hardware that answers perfectly well. The same
  shape is fixed in the PI30 and PI18/P17 sweeps, where no log has shown it
  but the code was identical.

- **A diagnostics download taken during a cloud outage now reports the controls
  the entry is actually publishing** (#107, #109, with @Vovchykd's and
  @yurkila's files). The download asks the platform for the control field list
  again rather than reading the list the entry is serving from, so an outage
  that the stored-list restore had already survived was reported as an account
  with no controls at all: the file in #107 says `field_list_restored: true`
  beside `control_fields: []`. Every pairing a reporter gets asked for -
  `local_control.cloud_pairing`, the write history, which cloud control goes
  with which inverter command - is built from that list, so the one download
  taken in the hour when it matters answered none of those questions. The
  fetch is still attempted first, because a live list is better evidence when
  there is one, and `control_error` still names the refusal.

  The two endpoints are also asked separately now. They shared a try block, so
  `queryDeviceCtrlField` refusing discarded the parameter read as well -
  which on both of these accounts was still answering with live readings.

## [3.2.0-rc.4] - 2026-12-11

Fourth candidate for 3.2.0, carrying everything in rc.1 to rc.3 plus the
changes below.
See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v3.2.0-rc.4/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**Why this candidate exists.** The restart delay rc.3 shipped for a flapping
collector did not work, and fixing it uncovered the fault underneath: on the
hardware in #98 the collector was answering every query and this integration
was refusing the answer and hanging up. Both are below, and the second one
could not have been found without the first.

### Fixed
- **The delay a flapping collector pays now actually grows, and the redirect
  waits with it** (#98, thanks to @TBRoach, whose log on rc.3 is what said
  so). Two things were wrong. It never grew past its first second: the
  collector drops the session while it is still waiting out its own delay,
  which cancels it from the disconnect callback, and only the
  `ConnectionError` that no longer arrived did the counting - 173 restarts,
  every one of them announcing a one-second wait after "3 in a row". A
  session that reads nothing now counts however it ends. And the delay was on
  the wrong side of the loop: a collector reconnects because it was asked to,
  and the redirect went back out the moment a session died, so the collector
  was invited back half a second later whatever the session had decided. The
  redirect now waits as long as the session would.

  The run that sets the delay is also bounded: a collector nothing else gives
  up on flaps for days, and the doubling raised `OverflowError` past its
  thousandth empty session rather than returning a figure the one-minute cap
  could clamp, so the session would have begun failing on arithmetic instead
  of opening.

- **A collector that frames an empty inverter reply with a length of zero no
  longer loses its session** (#98, thanks to @TBRoach, whose fourth log is
  the one that could show this). The transport header's length field is meant
  to count the address and function-code pair along with the payload, so an
  empty reply reports 2. This collector's firmware - WFBLE.DTU.Bar 8.50.18.3 -
  counts the payload alone and reports 0, and read our way that declares a
  six-byte frame: shorter than the eight-byte header already in hand. It was
  refused, and refusing it closed the connection, which ended discovery on
  its very first query.

  Both conventions put the same eight bytes on the wire and nothing after
  them, so the only self-consistent reading of a length below the pair is the
  header by itself, and that is how it is now read: an empty inverter reply,
  which every driver already treats as an ordinary outcome and moves past.
  Discovery therefore gets to try its remaining queries and the other two
  protocols instead of dying on the first one. A session says so under
  `local.transports[].session.length_field_counts_payload_only` in the
  download on the integration entry.

  This could only ever have been seen on a collector that holds a session:
  while that one was flapping, the same rejection was two lines in 83 and
  read as a frame truncated by a teardown. With the restart delay above
  giving it room, it became five sessions out of five, each one ending 2.1
  seconds after the only query it was asked. An oversized length is still
  refused, which is the bound that matters - nothing can be made to allocate
  on our side. No installation that reads telemetry today sent a frame this
  changes the handling of: these were fatal.

- **A control reads unknown beside a platform answering with its own option
  in another case** (#99, thanks to @albertdb for the suggestion as well as
  the download). Devcode 2428's Battery Type offers `12338: USER` and the
  platform answers "User", which matched no key and no label, so the value
  was recorded as unmatched and the entity showed nothing while the
  inverter's `PBT` said 2 - which is USER. A reported value is now compared
  with case and surrounding space ignored, after the comparisons as given and
  as numbers, and only where exactly one option answers to it: a list that
  spells two options the same but for their case still resolves to nothing
  rather than to whichever came first. The key is returned in the vendor's
  own spelling, because that is what a write has to send. This can only turn
  a control that read unknown into one that reads, since a value any option
  already matched never reaches the comparison.

### Changed
- The hybrid coordinator's floor for the locally read daily PV energy is a
  smaller piece of code for the same behaviour (#104, by @gander88).

## [3.2.0-rc.3] - 2026-12-09

Third candidate for 3.2.0, carrying everything in rc.1 and rc.2 plus the
changes below.
See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v3.2.0-rc.3/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**Why this candidate exists.** rc.2 does not carry the token fix, and four
accounts lost their cloud for days to that defect in one week: an entry whose
token the platform invalidated early kept signing requests with it until
somebody edited `.storage` by hand. Reporters on #96, #98, #99 and #103 were
each being asked to install the `dev` branch to get it, which is not a thing
to ask of thirteen thousand installations' worth of goodwill.

**No entity moves.** `tools/entity_inventory.py` builds every sensor the
integration would publish for each device report in the committed evidence.
Against v3.2.0-rc.2 the only difference is 22 added lines, all of them under
`analysis_2428.json`, which is a devcode evidence file that is new in this
candidate; nothing is removed and nothing is changed. Against v3.1.0 the only
differences are the 54 lines rc.1 and this candidate added, all under new
evidence files. So no existing installation gains, loses or renames an entity,
and no unit, device class, state class, entity category or control enabled
state changes.

**Testing focus.** Three things, in order of how much I need to hear about
them:

- **The token fix** (#98, #99, #103) touches every cloud and hybrid
  installation, because it changes when the integration asks for new
  credentials. The intended behaviour is invisible: a rejection naming the
  token discards it, logs in once, and re-sends the one refused request. What
  would be worth reporting is a login loop - at most one login a minute across
  an entry is the bound, so repeated "logging in again" lines closer together
  than that are a defect, as is an entry that now fails where it used to work.
- **Devcode 2428's local control** (#99) only acts on that devcode with local
  control enabled, which is off by default. The check is that a dropdown
  written over the local link holds, and that `local_control.writes` in a
  diagnostics download shows `verified: true` against the value you chose.
  Anything other than the setting you picked moving is the serious case and
  wants the download immediately.
- **The local session backoff** (#98) acts only on a collector that keeps
  dropping sessions before they read anything. A collector that holds its
  session is untouched. What would be wrong is local telemetry taking longer
  to recover than it used to after an ordinary collector reconnect.

rc.1's own focus still applies and is repeated in its section below: the
locally read priority read-back is the change in 3.2.0 that cannot be verified
without hardware.

### Added
- **The day's PV energy is read locally on the extended PI30 inverters that
  answer `QED`** (#101, by @gander88, verified on an Axpert MAX 7200 through
  an Eybond collector). `QEDyyyymmdd` returns eight digits of watt-hours and
  the sensor publishes kWh, so a daily counter that used to be as fresh as
  the last cloud refresh now follows the inverter within the minute. The
  inquiry is asked only of an inverter whose status reply carries PV charge
  power, at most once a minute, backing off to five on a timeout and stopping
  for the session on a refusal: the link to the inverter carries one
  transaction at a time.

  In hybrid mode this replaces the value of the daily counter the entry
  already publishes and never adds an entity, so the sensor keeps its
  identity, its unit and its history. Between midnight and the first local
  reading of the new day, a *successful* cloud refresh still supplies the
  counter; a retained previous-day snapshot is withheld rather than published
  as today's figure, which on a counter Home Assistant reads as only ever
  increasing would be yesterday's total arriving as this morning's
  generation. Once a day has been confirmed locally, that day's highest
  confirmed figure is held through a collector outage instead of going
  unknown. A local-only entry gains the sensor, as it has no cloud counter to
  overlay. Nothing changes on an inverter that does not answer the inquiry,
  which is every PI30 unit on the 17-field status layout.

  The query carries Home Assistant's own date: an inverter in another time
  zone is asked for the wrong day around midnight. Said where the next person
  reads it, in [docs/LOCAL_MODE.md](docs/LOCAL_MODE.md); unmeasured, because
  the hardware this was confirmed on is in Home Assistant's zone.

### Fixed
- **A token the platform has stopped accepting is now replaced instead of
  being used until its expiry** (#103, thanks to @ebolysoft-sl for staying
  with it through four days of it, and to @albertdb, whose workaround is the
  diagnosis). A token was only ever renewed when the expiry the platform
  issued it with had passed. The platform can invalidate one long before
  then, and through the DessMonitor maintenance window of 4-7 December 2026 it
  did: every signed request answered `ERR_NO_AUTH` or `ERR_SIGN` while the
  same account worked in the vendor app and on the portal. Nothing asked for a
  new token, the stored one survived reloads and restarts because its recorded
  expiry was still in the future, and three accounts served a cached snapshot
  for days. One of them got the cloud back by editing the expiry out of Home
  Assistant's storage by hand.

  A rejection that names the token now discards it and logs in again, once,
  and the refused request is re-sent with the new one. A signature is checked
  before the action behind it is dispatched, so the rejected request was never
  carried out and nothing is repeated by re-sending it. Bounded on both sides:
  one retry per request, never for the login itself, and at most one login a
  minute across the entry, so a platform that is refusing logins as well is
  not asked once per request in flight. Any other error is reported exactly as
  before. A request is also no longer signed with no token at all, which is
  the state a refused login used to leave an entry in until it was reloaded.

- **Reconfiguring a hybrid entry no longer turns local control back off**
  (#99, thanks to @albertdb for noticing the form). The local section of the
  options flow showed "Read settings only" however the entry was set, and the
  field carries a default, so a submission sent what the form showed: opening
  that section to change a collector address and saving it disabled local
  writes. The same form on a local-only entry showed the stored choice
  correctly, which is why it looked like a hybrid-only fault in the controls
  themselves. The form now shows what the entry has, during setup as well, so
  a validation error no longer loses the choice either. Nothing changes for an
  entry whose options are not re-saved.

- **Devcode 2428's controls now take the local link when local control is on**
  (#99, thanks to @albertdb for the diagnostics download that settled it and
  for working out that the cloud was the thing failing). A cloud control and
  the inverter's own command are the same register under two names, and on
  this devcode all five of the pairs are spelled differently - "Output source
  priority rating" against the command's "Output Source Priority", "Max. AC
  Charging Current" against "Max AC Charging Current", a full stop apart. So
  nothing paired, and every write took the cloud path: the path a local link
  exists to survive. This owner had eleven settings reading back off the
  inverter and could not write one while the platform was refusing requests.

  Output source priority, output frequency, maximum AC charging current and
  the bulk and float charging voltages are now declared against the commands
  that write them, each from the figure the two sides carried at the same
  moment in the committed download. The charger priority is deliberately not
  declared: this platform's control template does not publish one, so there
  is nothing to pair `PCP` with, and a declaration would name a field id that
  does not exist. Where the platform offers a charging current the inverter's
  own list does not - 15 A, 25 A and everything above 80 A here - no local
  value is produced and that write takes the cloud path it always took.
  Nothing changes for an entry without local control, which is the default,
  and no entity moves.

- **A collector something else keeps claiming is no longer asked again once a
  second** (#98, thanks to @TBRoach, whose second log is what showed the
  cost). A collector being taken away reconnects within a second, discovery
  spends its first frame on a link that is already gone, and the session ends
  again: that log carried 154 of those cycles in four minutes, each one a
  redirect, a connection, a probe and a teardown. Its reporter read it as the
  integration flooding his collector, and he was right about the traffic even
  though the cause was on his network.

  While sessions keep ending without a single reading, the next one is now
  opened on a delay that doubles with the run and stops at a minute. The
  first three stay immediate, because one dropped session is ordinary and
  recovering inside a second is worth more than politeness, and one local
  reading clears the run outright. What is counted is sessions that read
  nothing rather than sessions that ended quickly: a session held open while
  we wait outlives the old window without ever having been used, which would
  have cleared the count and started the flap again at full speed. This
  changes nothing about the cause - only one local client can own a collector
  at a time - and nothing for a collector that holds its session.

- **A local-control pairing a diagnostics download could see is now reported**
  rather than left to be read out of the file by hand. The pairing report
  named a candidate for a setpoint whose figure agreed, but treated every
  option-kind setting as a selection whose codes prove nothing - so a
  quantity offered as a list, which the translation has always paired on its
  figure, came back with an empty candidate list beside a cloud control
  holding its exact value. Devcode 2428's charging current was one of three
  that had to be found by reading the download (#99).
  `tools/evidence_from_diagnostics.py` also keeps a device download's own
  `local_control` section now, so the inverter's side of a pairing survives
  into committed evidence instead of being dropped; it says plainly that no
  checksum covers that section.

## [3.2.0-rc.2] - 2026-12-07

Second candidate for 3.2.0, carrying everything in rc.1 plus the fixes below.
See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v3.2.0-rc.2/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**No entity moves.** `tools/entity_inventory.py` builds every sensor the
integration would publish for each device report in the committed evidence.
Against v3.2.0-rc.1 the 915 lines are byte for byte identical. Against v3.1.0
the only difference is the 32 lines rc.1 already added, all of them under the
two new devcodes' own evidence files, and nothing is removed or changed - so
no existing installation gains, loses or renames an entity, and no unit,
device class, state class, entity category or control enabled state changes.

**Testing focus.** rc.1's own focus still applies and is repeated in its
section below: the locally read priority read-back is the one change in 3.2.0
that cannot be verified without hardware.

New in this candidate, in rough order of how many installations it reaches:

- The dropped lifetime-counter sample (#103) touches any installation whose
  vendor drops a frame on a counter that never resets, and it is the only
  change here that alters a published value. It holds the last positive
  figure over an exact zero, for at most three samples, and only on the keys
  named in `LIFETIME_CUMULATIVE_KEYS`. A daily, monthly or annual counter is
  untouched. If an energy sensor stalls at a figure it should have left, that
  is this, and it wants a report.
- The restored control field list (#99) only acts when
  `queryDeviceCtrlField` refuses, so most installations will never see it.
  What to watch for is a control offering options the platform no longer
  offers; a diagnostics download says which list was used under
  `control_reads.field_list_restored`.
- The local write no longer being undone (#96) needs a hybrid entry with
  **Settings control over the local link** on, which is off by default.
- The collector-disconnect diagnosis (#98) and the local support label (#100)
  change only what is logged and what a download says.

### Added
- **The local probe can ask whether an inverter answers one more command.**
  `tools/cli/dessmonitor_cli.py local-probe --try-command QPIGS2` sends one
  extra read-only inquiry after the normal probe and reports the reply's bytes
  as hex and printable ASCII, with whatever the existing parser makes of it.
  Repeatable up to twelve times, and `--try-protocol` frames them when
  discovery found nothing - which is when it is worth the most.

  This is a maintainer tool, not part of the integration, and it closes the
  gap both #100 and #102 stalled on: a reading a local entry is missing comes
  from a command nobody here can confirm, on hardware no maintainer has, and
  there was no way to ask a reporter to find out. The bytes come first on
  purpose - the layout of an unconfirmed command is not something to guess at,
  and a hex reply beside the figure the vendor app shows for the same moment
  is what a decoder gets written from.

  Inquiries only. A command that does not read as one, or whose name begins
  with a setter from the protocol tables, is refused before anything is sent:
  a reporter runs this against their own live inverter, over a link that
  carries one transaction at a time. The builder the integration itself polls
  through keeps its closed list, and a test now holds it there.

### Fixed
- **A local-only entry's support report no longer calls a fully working
  inverter "unsupported"** (#100, thanks to @Neohova, whose report is what
  made this visible). The number a local entry carries is the collector's
  tunnel code, not a cloud devcode: 258 on the PI30 collectors, 2452 on the
  PI18 ones. A devcode profile for a tunnel code will never exist and would
  do nothing if it did, because the protocol driver names every reading
  itself and publishes only the ones it named. So the verdict was always
  "unsupported", and whether a local owner ever saw that word depended on
  whether their tunnel code happened to collide with a cloud devcode that has
  a profile - 2452 does, 258 does not - which is to say on nothing about
  their hardware at all.

  A local report now says `local_transport` and carries one sentence saying
  what the number is and where a missing reading actually belongs. Cloud and
  hybrid reports are judged exactly as before: hybrid's devcode is a real
  devcode, and its profile decides what the cloud half publishes. The device
  support form says the same thing where someone is about to fill it in.

- **A collector that is being taken away by something else on the network now
  says so**, instead of repeating one line that names nothing to look for
  (#98, thanks to @TBRoach for the log, which is what made the pattern
  visible). A collector accepts a redirect from any host and only one local
  client can own it at a time, so a session dropped a fraction of a second
  after it opens has one usual cause: another integration or add-on reading
  the same collector, a second instance of this one, or a LAN watchdog. In #76
  that read exactly like a firmware timeout and was the reporter's own
  watchdog. The log in #98 carried this condition 578 times in six minutes,
  twice over, and said none of it.

  A run of immediate disconnects is now counted, the cause is named once, and
  the repeats go to debug until the collector holds a session again. A
  diagnostics download carries the count under
  `local.transports[].session.immediate_disconnects_in_a_row`, so a file taken
  after the log has scrolled away still shows it. One disconnect after a
  working session reads as it always did.

- **A dropped sample on a lifetime energy counter no longer reads as a meter
  reset** (#103, thanks to @ebolysoft-sl for spotting it in their own
  history). A reading that only counts upwards and never starts over has no
  legitimate route back to zero, and this account's Accumulated PV Power read
  0 for one 04:49 sample before returning to 3932 kWh. Home Assistant reads
  that pair as a reset followed by 3932 kWh of generation at five in the
  morning, and the energy dashboard keeps the spike.

  The last positive figure the vendor sent is now held over a zero on the
  counters that never start over, for at most three samples in a row - a
  quarter of an hour at the default interval - so a counter that really is at
  zero, because the hardware was replaced or the inverter's totals were
  cleared, still publishes that. A daily, monthly or annual counter is not
  touched at all: midnight is a genuine reset there, and holding it would be
  the defect. Which counters are which is written out rather than inferred
  from their names, and a new one that says neither fails the test suite.
  Nothing is synthesised: the figure published is one the vendor sent.

- **A cloud outage no longer takes every control entity with it** (#99, thanks
  to @DennisAppelman for the diagnostics download and the timeline, and to
  @albertdb and @DmitryKudashev for confirming it). A cloud control exists
  because the platform says it does, and it says so through one endpoint. When
  `queryDeviceCtrlField` answered `ERR_SIGN` through the DessMonitor
  maintenance window of 4-5 December, a hybrid entry came up on its cached
  snapshot with five-second local telemetry and local control enabled, and
  published no selects at all - which is the one hour in which being able to
  start charging from the grid mattered. Its owner changed the setting on the
  inverter's own panel while the battery went from 41% to 19%.

  The controls are now published from the last field list the platform gave
  for that device, which is kept beside the cached snapshot it belongs to. A
  hybrid entry with local control on can therefore still write the setting
  over the local link, and the locally reported read-back from #93 reaches the
  priority sensors, both of which needed that list to exist. Only the template
  is restored - the ids, the kinds, the option vocabularies - and no value
  comes with it, so a control nothing has answered for reads unknown as it
  always has. A live list replaces the restored one the moment the platform
  gives one, and a device the platform has never answered for is still asked a
  bounded number of times and no more (#62). A diagnostics download says which
  list a device's controls came from, under `control_reads.field_list_restored`.

- **A control written over the local link no longer snaps back to its previous
  option a few seconds later** in hybrid mode with local control enabled
  (#96, thanks to @DastardlyBaker for the log and the diagnostics download,
  and to @albertdb for confirming it on 3.1.0). The write itself was never
  lost - the inverter had the new setting and acknowledged it, and the
  download recorded it as verified - but the local and cloud transports keep
  their own value caches, keyed differently on purpose, and only the local
  one was written. The control entities read the cloud's, so the next local
  telemetry push put the pre-write value back on screen: five seconds at the
  default poll interval, not the next cloud refresh. An owner watching the
  entity could only conclude the write had failed, and an automation reading
  it sent the command again every minute.

  A verified local write is now recorded against the cloud control as well,
  in the cloud's own vocabulary. A write the local link refuses still falls
  back to the cloud exactly as before, and is recorded there by the cloud
  seam. Nothing changes for an entry without local control, which is the
  default.

## [3.2.0-rc.1] - 2026-11-27

First candidate for 3.2.0. See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v3.2.0-rc.1/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**No entity moves.** `tools/entity_inventory.py` builds every sensor the
integration would publish for each of the twenty-eight device reports in the
committed evidence, and against v3.1.0 this branch removes and changes no
line. The thirty-two it adds are all under the two new devcodes' own evidence
files, so no existing installation gains, loses or renames an entity, and no
unit, device class, state class, entity category or control enabled state
changes.

**Testing focus:** one change here cannot be verified without hardware, and it
is the reason this is a candidate rather than a release.

A setting the inverter reports over the local link is now published from its
own read-back rather than from the cloud snapshot. It applies only to a hybrid
entry with **Settings control over the local link** turned on, which is off by
default, so an installation that has never touched that option is unaffected.
Four gates decide whether a reading is replaced, three of which are about
which reading belongs to which register rather than about the value, and
anything the chain cannot close keeps the cloud's own figure.

The failure to watch for is a priority sensor landing on a mode the inverter
is not in. That is the half of #87 that cannot be seen from outside, because
the inverter's own read-back would agree with it, so please report it with a
diagnostics download taken before changing anything back.

One reporter has a specific check:

- @DennisAppelman (#93): with local control on, switch Output Source Priority
  from Home Assistant and time how long `sensor.…_output_priority` takes to
  follow. Then attach a diagnostics download from the integration card. The
  questions are whether the sensor follows within seconds instead of waiting
  for the cloud refresh, and whether the word it lands on is the one it showed
  before for that mode. `local_control.reported` beside `cloud_under_overlay`
  carries both halves.

The two new devcodes need no hardware check beyond their owners confirming
their own readings: both profiles are built from a committed download and
neither touches another devcode.

### Changed
- **A setting the inverter reports locally is published from its own
  read-back** rather than from the cloud snapshot, where local control is on
  (#93, thanks to @DennisAppelman for the measurement and for #87 and #88
  before it). A setting the collector returns among the telemetry is only as
  fresh as the cloud refresh that carried it: on an account polling every ten
  minutes because anything shorter times out, Output Priority showed a mode
  the inverter had left eight minutes earlier while the local link had the
  new value in two and a half seconds. An automation reading that sensor to
  decide whether to switch sends the same command again.

  The word published is the platform's own, not the inverter's, so an
  automation comparing the sensor against the string it has always read still
  matches: the PI30 command calls its option 1 "Solar first" where the
  platform calls it "Solar Utility Bat", which devcode 2449's profile maps on
  to "Solar → Utility → Battery". No entity, unit, state class or option is
  added, and the select entities still show what the platform reports.

  Nothing is inferred, because the two sides' option lists are two different
  vocabularies and pairing one positionally sets the wrong register (#87). A
  reading is replaced only where local control is on for the entry, the
  collector is answering now, the cloud control and the local setting are the
  same register on this devcode's evidence, exactly one of the platform's
  option codes translates to the reported value through the same table a
  write uses, and the reading already carries one of that control's own
  option labels that no other control offers. Anything else keeps the cloud's
  figure. Local control is off by default, so no installation starts doing
  this on an upgrade.

  A setting changed in the vendor app or on the inverter's panel is picked up
  on the local settings cycle, about two minutes at the default poll
  interval; a write made from Home Assistant is published as soon as the
  inverter confirms it.

### Added
- **Devcode 752 is supported**: a Kstar KSG 5K DM single-phase on-grid string
  inverter with three trackers, reported through ShineMonitor (#95, thanks to
  @Unkie-NL for the download). Five of its thirty-two readings reached a
  sensor; every one of the twenty-two that carry a unit now either does or is
  declared as a field this hardware does not fill. That is all three
  trackers, the array total, the R-phase grid voltage and current, the
  heatsink, the DC bus, the lifetime energy counter and the day's peak
  output.

  **The energy sensors read zero because the plant summary did.** `Total
  energy` stood at 33057 kWh in the same payload where the summary's
  `energyTotal` read `0.0000`, and the summary is what fed the sensor. The
  inverter's own counter now feeds Energy Total, and the summary's
  `energyTotal` and `outpower` are mapped onto the readings they duplicate so
  the zero stops publishing an entity beside the real one. `energyToday` has
  no counterpart on this collector - it reports no daily energy figure at all
  - so that one keeps reading the vendor's unset zero.

  One new canonical sensor, Today Peak Power, for the day's highest output:
  2232 W against 486 W live, which is a high-water mark nothing already here
  holds. It is published without a state class, because it steps down to the
  day's first reading at midnight.

  The S and T phases, `NBUS voltage` and `Module temperature` are declared
  absent rather than mapped, so they no longer count as missing readings and
  no sensor is published that would read zero for ever: the unit is
  single-phase, `PBUS voltage` reads 375.2 V and so is a whole DC link rather
  than half of a split one, and a module at 0.0 degrees beside a heatsink at
  34.8 is an unfitted sensor. `Grid connected number` stays unmapped because
  it carries no unit and no report says what it counts.
- **Devcode 2394 is supported**: a 24 V off-grid inverter/charger sold as an
  MPPT24V-60A-5000W, reported through DessMonitor (#94, thanks to @Alixgrim
  for the download). It reports the smallest vocabulary any committed
  download carries - ten readings in all - and seven of them already reached
  a sensor. The three that did not all carry a unit, which is what held the
  Repairs card open: the mains voltage and frequency now reach Grid Voltage
  and Grid Frequency, and the collector's single unqualified `temperature`
  reaches the inverter module temperature, the same key devcode 6513's one
  temperature reaches. No new canonical sensor and no entity move.

  The plant summary's `outpower`, `energyToday` and `energyTotal` read
  `0.0000` on this account. `energyToday` stays that way, because this
  collector reports no daily energy figure of its own for it to be mapped
  onto. The other two are mapped onto the readings they duplicate, so the
  zero stops publishing an entity beside the real one - and that is an entity
  move for anyone already running this devcode, described under Changed
  below. The three control fields it advertises are the inverter's AC power
  switch, so all three remain registered disabled.

## [3.1.0] - 2026-11-24

This stable release includes all changes since 3.0.0, including everything
shipped in 3.1.0-rc.1 and 3.1.0-rc.2.

**No entity moves.** Nothing an existing installation publishes is renamed or
removed, no unit, device class, state class or entity category changes, and no
control you already have changes its enabled state. Three devcodes gain
support, every device gains one diagnostic sensor, and the new default for a
control template nobody has reviewed applies only to an entity being
registered for the first time.

Measured against v3.0.0 by building every sensor the integration publishes for
every device under `docs/evidence/devcodes/`: 131 sensors added, none removed,
and none changed in name, unit, device class, state class or category. 114 of
those additions are the three new devcodes - 567, 659 and 2500 - and on every
devcode already covered by committed evidence the addition is the single
`Last Reading Received` diagnostic sensor. Devcode 2449 gains one line beyond
it, `PV Total Charger Power`, because this release commits that devcode's
first local-mode downloads, not because a cloud entry publishes anything new.

Two sensors do change the state they publish, each with its own upgrade note
under Changed and Fixed: **Software Version** carries the collector's own
string rather than a number, and a power reading a collector labels in
kilowatts is scaled onto its watt sensor, which makes that one figure a
thousand times larger - and correct. Neither is known to affect any of the
downloads committed here.

What a test harness cannot reach is local mode and the vendor cloud's control
path, which is why this went out as two candidates first. Both were tested on
reporters' own hardware: local writes on a PI30 inverter through #88, and the
three new devcodes on the accounts that reported them.

### Added
- **Devcode 659 is supported**: a Windon LT21HD three-phase on-grid string
  inverter with two trackers, reported through ShineMonitor (#92, thanks to
  @Position59 for the download). Four of its forty-three readings reached a
  sensor; every one of the twenty-eight that carry a unit now does, which is
  all three phases, both trackers, the day and lifetime energy counters and
  both heatsinks. Like devcode 567 it leaves the plant summary's `outpower`,
  `energyToday` and `energyTotal` at `0.0000` while reporting 984 W and
  79241.471 kWh itself, so Output Power and both energy sensors read zero on
  a working inverter; all three summary titles are mapped onto the device's
  own readings.

  Thirteen new canonical sensors come with it, all for quantities this
  collector measures per phase or per tracker where the existing keys hold
  one figure: a grid frequency, active power and apparent power for each of
  the three phases, an insulation resistance for each of the two trackers,
  both heatsink temperatures, and whether the inverter restarts itself. The
  per-phase apparent power is published in volt-amperes although the
  collector labels it `W`, because 366 against 333 W of active power on the
  same phase is the order the two come in.
- **Devcode 2500 is supported**: a MUST PH18 5.5KW grid-tied hybrid on
  DessMonitor, behind a WI-FI PLUG14 RTU (#91, thanks to @spintexroad for the
  download). It speaks the same vocabulary as devcode 697, so twenty-three of
  its twenty-five readings already reached a sensor; the two that did not are
  the lifetime array counter, 2556.30 kWh, and the exported counter
  attributed to the array, both of which carry a unit and so held the Repairs
  card open. One new sensor comes with it, **Accumulated PV Sell Energy**.
  That counter reads the same figure as Accumulated Sell Energy in the
  download and still gets a sensor of its own, because a system exporting
  only solar reports the same figure on both whether or not they are one
  register.
- **Devcode 567 is supported**: a three-phase on-grid string inverter with up
  to four trackers and twenty strings, reported through ShineMonitor (#89,
  thanks to @eimantasq for the download, for naming the unit as the cause of
  the nameplate figure, and for finding the serial number in their own file
  before attaching it). Of the 53 readings that carry a unit, 45 reached no
  sensor at all and every one of them now does: the whole three-phase AC side
  including the line-to-line voltages, all four trackers, all twenty string
  currents, both energy counters, the efficiency, the insulation resistance
  and the running times.
  The plant summary's `outpower`, `energyToday` and `energyTotal` read
  `0.0000` on this devcode while the inverter reports the real figures, which
  is why Output Power and both energy sensors read zero on a working
  inverter; all three summary titles are mapped onto the device's own
  readings, so the zero stops publishing an entity beside the real one.

  Twelve new canonical sensors come with it, plus the twenty string currents,
  none of which existed: the three line-to-line grid voltages, the three grid
  phase currents, per-tracker DC power, inverter efficiency, insulation
  resistance, daily running time, the inverter switch status, the PID status
  and the vendor's CO2 figure. The per-tracker keys are named `MPPT1 Power`
  to `MPPT4 Power` rather than `PV1 Power`: devcodes 4743 and 6544 already
  send that title and 4743 declares its three in `ABSENT_READINGS` because
  the collector reports 0 while the string produces, so a key of that name
  would have given those installations three sensors reading zero in
  daylight. The CO2 figure is published in tonnes although the collector
  labels it kg: it is the lifetime generation counter times 0.997 divided by
  a thousand, and the owner's app shows 24024.3 kg against the collector's
  24.02 for the same moment (#89).

  Its two clock controls are declared in `TEMPORAL_CONTROLS`, which retires
  the number entity a clock value cannot be shown in. *Upgrade note:* that
  applies only to devcode 567, which no release has published controls for
  under a profile, so no existing entity moves.
- **The download records what a device actually publishes**, keyed by sensor
  rather than by name: how many entities exist for each sensor, how many are
  disabled, whether each reads a value or `unknown` or `unavailable`, whether
  the owner has renamed one, and any display name that more than one sensor
  publishes. The file said which readings reach a sensor and nothing about the
  entities, and two defects cost weeks for want of it - a reporter was asked
  twice for an entity id from Developer tools because a renamed entity and a
  recorder problem cannot be told apart from a download (#53), and a device
  published two entities under one name with the one the plant summary fed
  reading 0 kWh, which nobody saw until an owner happened to look at the pair
  (#58). That second defect now names itself in the file (#63, item 4).

  No entity id and no friendly name go in it. Both carry whatever the owner
  called the thing and these files are attached to public issues, so the
  section is keyed by the integration's own sensor key and says only *that*
  something was renamed.
- **The download records every value a reading has been seen to answer with
  a word**, per device, with how many times it was seen since the entry was
  loaded. A snapshot carries whichever value was current when it was taken,
  and the mapping tables - `OPERATING_MODE_MAPPING` and the two priority
  tables - are written from the *set* of values a collector emits, so a
  download taken at midday said nothing about the other six modes. This is
  the one thing the integration can report that no snapshot can, because it
  polls continuously (#63, item 2). `tools/triage.py` now names the values an
  enum sensor would reject outright, which is a sensor reading `Unknown` on
  the owner's system whether or not anyone has noticed.

  Bounded and narrow by design: text only, never a number and never a clock
  or a date, at most twelve distinct values per reading and 128 readings per
  device, with a flag on any reading that reached the cap. Identifying titles
  are excluded as they are everywhere else in the file, and only what a
  collector sent is kept - never a value this integration derived.
- **A hybrid download is now full devcode evidence.** The local overlay keeps
  the local driver's own title for every reading it replaces, so the readings
  in the file carried the local spellings and the vendor's names for those
  same readings were gone - which made a working hybrid setup the weakest
  kind of file to answer a devcode question from, and in the #53 download it
  left nothing of the cloud's own titles but the readings no local driver
  answers. The report now carries a `cloud_under_overlay` section with the
  cloud's title, value and unit for each reading behind the overlay,
  classified against the devcode profile rather than against the local
  driver, and inside the report's checksum. `tools/triage.py` and
  `tools/analysis_coverage.py` read those titles with the published ones, so
  a hybrid owner's download guards their devcode's mappings as a cloud
  owner's does (#63, item 3). It is the cloud snapshot already in memory and
  it discloses nothing the readings did not: the serial, the collector
  product number and the network addresses are redacted there as they are
  everywhere else in the file.
- **A `Last Reading Received` diagnostic sensor per device, carrying when this
  integration last saw that device report something new.** The vendor cloud
  answers `queryDeviceLastData` with the reading it stored before a collector
  went quiet, so the refresh succeeds, the device stays in the snapshot, Data
  Source still says `Cloud`, and every entity goes on publishing values that
  are no longer live - which is what #78 was filed for, after a collector
  dropped off Wi-Fi and automations kept acting on the numbers.

  The value is this host's clock, never the vendor's: the payload's own
  timestamp is the inverter's wall clock in a timezone this integration
  deliberately does not assume, so what is used is that the string *changes*.
  @ballhtml's measurement is what made that possible - a collector taken off
  the network held its stored timestamp for the whole outage and advanced it
  on the next frame.

  No existing entity's availability is touched, and no threshold is chosen
  here: marking measurement entities unavailable past some age would change
  what 13,000 installations publish on a figure nobody has the evidence to
  pick, and entities going unavailable is the symptom #54 and #55 were filed
  for. The threshold belongs to the automation that reads the sensor, and
  README.md and docs/LOCAL_MODE.md show one. The `observed_change` attribute
  is `false` until the timestamp has been seen to move, which says plainly
  that the age implied just after a restart is a lower bound.
- **The download carries the local-mode evidence that used to exist only in
  the debug log.** Per transport: the bounded, payload-free probe record from
  discovery - every query with its protocol, command, response size, elapsed
  milliseconds and outcome - and the last failed discovery beside the last
  one, because a collector that failed twice and then worked leaves the
  diagnosis in the failure. Also the collector session: how long it has been
  up, how long since its last heartbeat, how many requests are in flight,
  the request timeout, and whether this collector has been seen to answer a
  query we had already given up on, which is the flag that explains a
  collector failing at a short polling interval and working at a long one
  (#53). Also the configured poll interval and how long ago a poll last
  succeeded. Per inverter: the queries its driver has stopped sending and the
  optional ones it has seen fail, which is what answers "my PV2 sensors
  stopped". All of it was already in memory; none of it reached the file
  (#63).
- `tools/entity_inventory.py` builds every sensor the integration would
  publish for every device under `docs/evidence/`, one line per entity with
  its unique id, name, unit, device class, state class and category, so two
  checkouts can be diffed. That comparison is how a release states what it
  moves, and it was done by hand until now; docs/RELEASE_GUIDE.md makes it a
  pre-release step. Against v3.0.0 this release adds 131 sensors and changes
  or removes none, which is the measurement quoted at the top of this
  section.
- Every reading row in a support report names the unit its entity publishes
  beside the unit the payload declared. The row carried the raw unit and the
  resolved key, so a value sitting on a sensor of a different scale was
  invisible until someone noticed a wrong figure: the PI18 watt-hour total on
  a kWh sensor had to be inferred by comparing it against the cloud's own
  parameters (#63, item 5).
- The download on the integration card carries the `local_control` section
  per device - the settings the inverter reported, the limits it accepts, the
  cloud control each one pairs with, and the outcome of every local write in
  the session. Only the device button produced it, while the support guide
  names the entry download first, so an owner who attached that file sent
  nothing about local control at all (#87, #63).
- The pairing report names both option vocabularies: the values the local
  command takes, beside the cloud control's own. One list alone cannot be
  read as a mapping, which is what a `local_control_option_values`
  declaration has to state (#87, #63).

### Changed
- **A control entity on a devcode whose template nobody has reviewed is now
  created disabled** (#90, reported by @eimantasq in #89, who found it on
  their own account and disabled all of it before anything was written).
  Every field an account's control template advertises becomes an entity, and
  the template belongs to the vendor's platform. On devcode 567 that is 96
  fields, among them shutdown, start, reset, firmware upgrade, "format M4 SPI
  flash", four internal debugging parameters and three levels each of grid
  over- and undervoltage and over- and underfrequency protection with their
  trip times - the settings a grid operator approves a three-phase unit
  against. They were all created ready to use.

  So the default is now off, and a devcode profile turns it on for the
  template it has actually read. Eleven profiles declare theirs reviewed -
  devcodes 2376, 2449, 2452, 2477, 2500, 6416, 6489, 6513, 6514, 6544 and
  697 - and within those, 30 individual fields are still created disabled:
  restoring factory defaults, clearing a lifetime generation counter,
  switching the inverter off, a grid-compliance standard, and devcode 697's
  nine factory calibration coefficients, which do not change what the
  inverter does but change what it reports. Devcodes 518 and 567 were read
  and declare nothing on purpose: both advertise installer templates and not
  one field in either is an owner's setting.

  A rule on the field itself was tried first and the committed templates rule
  it out. Searching all of them for shutdown, restart, upgrade and reset
  matches 25 fields of which 19 are ordinary settings - six spellings of
  "Overload automatic restart" alone - while the field that restores factory
  defaults is called `eybond_ctrl_99`. The ids collide outright: `shutdown`
  is "Shutdown command" on devcode 567 and "Offgrid Switch" on devcode 697,
  so a rule keyed on it would disable the wrong control.

  *Upgrade note:* **nothing an existing installation publishes changes.** The
  default applies only to an entity being registered for the first time, so
  every control you already have stays exactly as it is, enabled or disabled
  as you left it. It takes effect on a new installation, on a new inverter
  added to an account, and on a control a devcode starts advertising. If a
  control you want is missing on a new install, enable it in **Settings >
  Devices & services > Entities**; on a devcode not in the list above, that
  is because no diagnostics download of its control template has been
  contributed yet, and attaching one is what turns it on for everybody.
- **The Software Version sensor publishes the version the collector sent,
  as text.** It was the one key in `SENSOR_TYPES` that measures nothing and
  was still read as a number, so a version written `V1.08`, `1.08.3` or
  `0080-A` could not survive `float()` and the sensor read unknown with
  nothing in the log to say why - the same defect the four per-subsystem
  status sensors had (#81) - while a version written `1.080` was published as
  1.08, losing the vendor's last digit (#84).

  *Upgrade note:* no entity is added, renamed or removed, and no unit, device
  class, state class or category changes. On an installation whose collector
  answers a numeric-looking version the published state changes from `1.08`
  to the vendor's own `1.080`, so a template or automation that compares it
  as a number needs to compare it as a string instead. On one whose collector
  answers anything else the sensor starts carrying a value for the first
  time. None of the nineteen downloads committed under
  `docs/evidence/devcodes/` carries this reading at all, so no account is
  known to publish the sensor; this was shipped separately from #81 rather
  than ridden along with it because it is a change to a published state
  either way.

### Fixed
- **Devcode 2449's Charging Source Priority now writes over the local link**
  when settings control over the local link is on, instead of going through
  the cloud (#88, thanks to @DennisAppelman for testing the candidate and for
  the download that settled it). The platform spells it "Charging Source
  Priority" and the inverter's own PI30 command is "Charger Source Priority",
  one letter apart, so the two names did not pair and nothing declared them.
  The download shows the inverter reporting the setting under `PCP` at the
  value the reporter had just set from Home Assistant, which confirms the
  option codes on hardware rather than by decoding them, and shows the
  pairing report finding no candidate of its own. A local write is reported
  only once the inverter has acknowledged it and read the new value back.
- **A diagnostics download's pairing report now names the pairings the
  devcode profile declares**, not only the ones it infers from a name or a
  figure (#88). Inference and declaration are the only two ways a cloud
  control reaches the local link, and a report carrying one of them reads as
  an absence: on the devcode 2449 download above, the charger priority that
  now writes locally still appeared with no match and no candidate - the
  exact shape of a setting nothing pairs with, which is what the section is
  read to find. Each entry gains `declared_by_profile` and, for a selection,
  the `declared_option_values` the profile maps its cloud codes to, because a
  pairing without that vocabulary still sends the write over the cloud (#87).
  Diagnostics only; no entity changes.
- A reading a collector labels in kilowatts now reaches its watt sensor as
  watts. The devcode 567 download in #89 comes from a 10 kW three-phase
  grid-tie inverter that labels its whole AC side in kW and kVar, and its
  nameplate rating was published as **10.0 W** (#89, thanks to @eimantasq for
  the report and for naming the unit as the cause). This uses the same
  mechanism as the watt-hour scale from #71: the unit the collector declares
  decides it, so a collector that already reports watts is untouched. None of
  the twenty downloads committed under `docs/evidence/devcodes/` carries a
  kilowatt-labelled reading on a watt sensor, so no supported devcode is
  known to change what it publishes.

  *Upgrade note:* no entity is added, renamed or removed. On an installation
  whose collector labels a power reading in kilowatts, that sensor's state
  becomes a thousand times larger - which is the correct figure - and its
  long-term statistics carry the old one before the upgrade. The summary
  endpoint's **Inverter Output Power** is unaffected: it is the one power
  sensor whose own unit is kilowatts.
- The inverter's electronic serial number no longer reaches the diagnostics
  download in plain text. Devcode 567 reports it as a reading titled
  `Device e-SN` and advertises it as a control field with the id `sn`, and
  neither seam blanked it: the reading matched none of the identifying names,
  and a control was matched on its display name alone rather than on its id
  as well (#89, thanks to @eimantasq for spotting it in their own file before
  attaching it). The cost was not only the disclosure. Removing it by hand is
  what the support guide asks for, and it breaks the checksum the report is
  signed with, which is the one thing that makes a committed evidence file
  checkable - so a carefully redacted download could no longer be committed
  as the evidence for the devcode it was taken for.
- A dropdown written over the local link now sends the value the inverter's
  own command takes. A cloud control and a local setting are the same
  register, and their option vocabularies are not: devcode 2449 offers Output
  Source Priority as 12336, 12337 and 12338, which are the two ASCII digits
  of the PI30 parameter read as one 16-bit number, where the POP command
  takes 0, 1 and 2. The platform's code went to the inverter unchanged, was
  refused, and the write fell back to the cloud (#87, thanks to
  @DennisAppelman for the report and for naming the mapping). Devcodes 2449,
  2452, 2477 and 6416 declare the vocabularies their downloads show, and a
  label that is the same word on both sides - `UPS`, `AGM` - pairs without a
  declaration, as does a quantity offered as a list.
- **A selection the platform and the inverter number differently is no longer
  written over the local link at all.** This is the same defect without the
  refusal, and it is the worse half: devcode 2477 offers Charger Source
  Priority as 0, 1 and 2 labelled "Solar priority", "Solar and mains" and
  "Solar only", which are the PI30 codes 1, 2 and 3, so a write of "Solar
  priority" sent PCP00 and set utility first - and the inverter reported that
  value back, so the write was reported as verified (#87). An undeclared
  selection now has no local route and takes the cloud path it took before
  local control existed. Local control is off by default, so this affected
  only entries that had turned it on.
- "Download diagnostics" works on a local-only entry. Both downloads read a
  cloud-only counter off the coordinator, so the request failed with
  `AttributeError: 'DessMonitorLocalCoordinator' object has no attribute
  'stale_cloud_serials'` and Home Assistant answered HTTP 500 - on the one
  mode whose owners are asked for a download most often (#86, thanks to
  @onslaugh2 for reporting it on an Axpert VM IV 6 kW). A local entry's file
  now also carries its transport, the inverters the local side saw and their
  protocol, which no local download used to contain at all. The entry
  download drops `devices_on_a_retained_cloud_payload` on a local entry
  rather than inventing a figure: retention is a cloud mechanism and there is
  no cloud payload to retain. The tests for both buttons now run against the
  real local coordinator, because a mock answers for any attribute, which is
  how this reached a stable release.
- A local entry no longer reports its collector's tunnel code as an
  unsupported devcode. The log asked the owner to request devcode support for
  the number 258 while the entry published all of its readings, because a
  PI30 or P17 device has no cloud devcode profile and reports the tunnel code
  in its place; a local driver resolves every title itself, so nothing is
  missing (#86). A device download on a local entry also stops reporting a
  failed API call for control fields there is no cloud client to ask for.

## [3.1.0-rc.2] - 2026-11-23

### Added
- **Devcode 659 is supported**: a Windon LT21HD three-phase on-grid string
  inverter with two trackers, reported through ShineMonitor (#92, thanks to
  @Position59 for the download). Four of its forty-three readings reached a
  sensor; every one of the twenty-eight that carry a unit now does, which is
  all three phases, both trackers, the day and lifetime energy counters and
  both heatsinks. Like devcode 567 it leaves the plant summary's `outpower`,
  `energyToday` and `energyTotal` at `0.0000` while reporting 984 W and
  79241.471 kWh itself, so Output Power and both energy sensors read zero on
  a working inverter; all three summary titles are mapped onto the device's
  own readings.

  Thirteen new canonical sensors come with it, all for quantities this
  collector measures per phase or per tracker where the existing keys hold
  one figure: a grid frequency, active power and apparent power for each of
  the three phases, an insulation resistance for each of the two trackers,
  both heatsink temperatures, and whether the inverter restarts itself. The
  per-phase apparent power is published in volt-amperes although the
  collector labels it `W`, because 366 against 333 W of active power on the
  same phase is the order the two come in.
- **Devcode 2500 is supported**: a MUST PH18 5.5KW grid-tied hybrid on
  DessMonitor, behind a WI-FI PLUG14 RTU (#91, thanks to @spintexroad for the
  download). It speaks the same vocabulary as devcode 697, so twenty-three of
  its twenty-five readings already reached a sensor; the two that did not are
  the lifetime array counter, 2556.30 kWh, and the exported counter
  attributed to the array, both of which carry a unit and so held the Repairs
  card open. One new sensor comes with it, **Accumulated PV Sell Energy**.
  That counter reads the same figure as Accumulated Sell Energy in the
  download and still gets a sensor of its own, because a system exporting
  only solar reports the same figure on both whether or not they are one
  register.
- **Devcode 567 is supported**: a three-phase on-grid string inverter with up
  to four trackers and twenty strings, reported through ShineMonitor (#89,
  thanks to @eimantasq for the download, for naming the unit as the cause of
  the nameplate figure, and for finding the serial number in their own file
  before attaching it). Of the 53 readings that carry a unit, 45 reached no
  sensor at all and every one of them now does: the whole three-phase AC side
  including the line-to-line voltages, all four trackers, all twenty string
  currents, both energy counters, the efficiency, the insulation resistance
  and the running times.
  The plant summary's `outpower`, `energyToday` and `energyTotal` read
  `0.0000` on this devcode while the inverter reports the real figures, which
  is why Output Power and both energy sensors read zero on a working
  inverter; all three summary titles are mapped onto the device's own
  readings, so the zero stops publishing an entity beside the real one.

  Twelve new canonical sensors come with it, plus the twenty string currents,
  none of which existed: the three line-to-line grid voltages, the three grid
  phase currents, per-tracker DC power, inverter efficiency, insulation
  resistance, daily running time, the inverter switch status, the PID status
  and the vendor's CO2 figure. The per-tracker keys are named `MPPT1 Power`
  to `MPPT4 Power` rather than `PV1 Power`: devcodes 4743 and 6544 already
  send that title and 4743 declares its three in `ABSENT_READINGS` because
  the collector reports 0 while the string produces, so a key of that name
  would have given those installations three sensors reading zero in
  daylight. The CO2 figure is published in tonnes although the collector
  labels it kg: it is the lifetime generation counter times 0.997 divided by
  a thousand, and the owner's app shows 24024.3 kg against the collector's
  24.02 for the same moment (#89).

  Its two clock controls are declared in `TEMPORAL_CONTROLS`, which retires
  the number entity a clock value cannot be shown in. *Upgrade note:* that
  applies only to devcode 567, which no release has published controls for
  under a profile, so no existing entity moves.

### Changed
- **A control entity on a devcode whose template nobody has reviewed is now
  created disabled** (#90, reported by @eimantasq in #89, who found it on
  their own account and disabled all of it before anything was written).
  Every field an account's control template advertises becomes an entity, and
  the template belongs to the vendor's platform. On devcode 567 that is 96
  fields, among them shutdown, start, reset, firmware upgrade, "format M4 SPI
  flash", four internal debugging parameters and three levels each of grid
  over- and undervoltage and over- and underfrequency protection with their
  trip times - the settings a grid operator approves a three-phase unit
  against. They were all created ready to use.

  So the default is now off, and a devcode profile turns it on for the
  template it has actually read. Eleven profiles declare theirs reviewed -
  devcodes 2376, 2449, 2452, 2477, 2500, 6416, 6489, 6513, 6514, 6544 and
  697 - and within those, 30 individual fields are still created disabled:
  restoring factory defaults, clearing a lifetime generation counter,
  switching the inverter off, a grid-compliance standard, and devcode 697's
  nine factory calibration coefficients, which do not change what the
  inverter does but change what it reports. Devcodes 518 and 567 were read
  and declare nothing on purpose: both advertise installer templates and not
  one field in either is an owner's setting.

  A rule on the field itself was tried first and the committed templates rule
  it out. Searching all of them for shutdown, restart, upgrade and reset
  matches 25 fields of which 19 are ordinary settings - six spellings of
  "Overload automatic restart" alone - while the field that restores factory
  defaults is called `eybond_ctrl_99`. The ids collide outright: `shutdown`
  is "Shutdown command" on devcode 567 and "Offgrid Switch" on devcode 697,
  so a rule keyed on it would disable the wrong control.

  *Upgrade note:* **nothing an existing installation publishes changes.** The
  default applies only to an entity being registered for the first time, so
  every control you already have stays exactly as it is, enabled or disabled
  as you left it. It takes effect on a new installation, on a new inverter
  added to an account, and on a control a devcode starts advertising. If a
  control you want is missing on a new install, enable it in **Settings >
  Devices & services > Entities**; on a devcode not in the list above, that
  is because no diagnostics download of its control template has been
  contributed yet, and attaching one is what turns it on for everybody.

### Fixed
- **Devcode 2449's Charging Source Priority now writes over the local link**
  when settings control over the local link is on, instead of going through
  the cloud (#88, thanks to @DennisAppelman for testing the candidate and for
  the download that settled it). The platform spells it "Charging Source
  Priority" and the inverter's own PI30 command is "Charger Source Priority",
  one letter apart, so the two names did not pair and nothing declared them.
  The download shows the inverter reporting the setting under `PCP` at the
  value the reporter had just set from Home Assistant, which confirms the
  option codes on hardware rather than by decoding them, and shows the
  pairing report finding no candidate of its own. A local write is reported
  only once the inverter has acknowledged it and read the new value back.

## [3.1.0-rc.1] - 2026-11-20

First candidate for 3.1.0. See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v3.1.0-rc.1/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

Nothing in it moves, renames or removes an entity. `tools/entity_inventory.py`
builds every sensor the integration would publish for all twenty devices in
the committed evidence, and against v3.0.0 this branch changes and removes no
line; the twenty it adds are the freshness sensor, one per device.

**Testing focus:** one change here cannot be verified without hardware, and it
is the reason this is a candidate rather than a release.

Power readings a collector labels in kilowatts are now scaled to the watts
their sensor publishes. That is the #89 fix - a 10 kW inverter whose nameplate
rating read 10.0 W - and like the watt-hour scale in 2.8.0 it is deliberately
generic, so it applies to any collector that labels a reading that way rather
than to one devcode. If your power figures were already correct they must stay
correct: a power sensor that suddenly reads a thousand times high is the thing
to report, and please report it with a diagnostics download. None of the twenty
committed downloads carries a kilowatt-labelled reading on a watt sensor, so no
supported devcode is expected to change what it publishes.

Two reporters have a specific check each:

- @DennisAppelman (#87, #88): with **Settings control over the local link** on,
  set Output Source Priority and then Charging Source Priority, and attach a
  diagnostics download from the integration card. The questions are whether
  `control_transport` reads `local` for the first, and what
  `local_control.cloud_pairing` reports for the second, which is what #88 is
  waiting on.
- @eimantasq (#89): take a diagnostics download and check that `Device e-SN` is
  blank in it before attaching anything, and that **Rated Power** now reads
  10 kW rather than 10.0 W.

Everything else in this candidate is the diagnostics download: it now carries
the values a collector has been seen to send, what each device actually
publishes, and the cloud's own titles behind a local overlay. None of that
changes an entity.

### Added
- **The download records what a device actually publishes**, keyed by sensor
  rather than by name: how many entities exist for each sensor, how many are
  disabled, whether each reads a value or `unknown` or `unavailable`, whether
  the owner has renamed one, and any display name that more than one sensor
  publishes. The file said which readings reach a sensor and nothing about the
  entities, and two defects cost weeks for want of it - a reporter was asked
  twice for an entity id from Developer tools because a renamed entity and a
  recorder problem cannot be told apart from a download (#53), and a device
  published two entities under one name with the one the plant summary fed
  reading 0 kWh, which nobody saw until an owner happened to look at the pair
  (#58). That second defect now names itself in the file (#63, item 4).

  No entity id and no friendly name go in it. Both carry whatever the owner
  called the thing and these files are attached to public issues, so the
  section is keyed by the integration's own sensor key and says only *that*
  something was renamed.
- **The download records every value a reading has been seen to answer with
  a word**, per device, with how many times it was seen since the entry was
  loaded. A snapshot carries whichever value was current when it was taken,
  and the mapping tables - `OPERATING_MODE_MAPPING` and the two priority
  tables - are written from the *set* of values a collector emits, so a
  download taken at midday said nothing about the other six modes. This is
  the one thing the integration can report that no snapshot can, because it
  polls continuously (#63, item 2). `tools/triage.py` now names the values an
  enum sensor would reject outright, which is a sensor reading `Unknown` on
  the owner's system whether or not anyone has noticed.

  Bounded and narrow by design: text only, never a number and never a clock
  or a date, at most twelve distinct values per reading and 128 readings per
  device, with a flag on any reading that reached the cap. Identifying titles
  are excluded as they are everywhere else in the file, and only what a
  collector sent is kept - never a value this integration derived.
- **A hybrid download is now full devcode evidence.** The local overlay keeps
  the local driver's own title for every reading it replaces, so the readings
  in the file carried the local spellings and the vendor's names for those
  same readings were gone - which made a working hybrid setup the weakest
  kind of file to answer a devcode question from, and in the #53 download it
  left nothing of the cloud's own titles but the readings no local driver
  answers. The report now carries a `cloud_under_overlay` section with the
  cloud's title, value and unit for each reading behind the overlay,
  classified against the devcode profile rather than against the local
  driver, and inside the report's checksum. `tools/triage.py` and
  `tools/analysis_coverage.py` read those titles with the published ones, so
  a hybrid owner's download guards their devcode's mappings as a cloud
  owner's does (#63, item 3). It is the cloud snapshot already in memory and
  it discloses nothing the readings did not: the serial, the collector
  product number and the network addresses are redacted there as they are
  everywhere else in the file.
- **A `Last Reading Received` diagnostic sensor per device, carrying when this
  integration last saw that device report something new.** The vendor cloud
  answers `queryDeviceLastData` with the reading it stored before a collector
  went quiet, so the refresh succeeds, the device stays in the snapshot, Data
  Source still says `Cloud`, and every entity goes on publishing values that
  are no longer live - which is what #78 was filed for, after a collector
  dropped off Wi-Fi and automations kept acting on the numbers.

  The value is this host's clock, never the vendor's: the payload's own
  timestamp is the inverter's wall clock in a timezone this integration
  deliberately does not assume, so what is used is that the string *changes*.
  @ballhtml's measurement is what made that possible - a collector taken off
  the network held its stored timestamp for the whole outage and advanced it
  on the next frame.

  No existing entity's availability is touched, and no threshold is chosen
  here: marking measurement entities unavailable past some age would change
  what 13,000 installations publish on a figure nobody has the evidence to
  pick, and entities going unavailable is the symptom #54 and #55 were filed
  for. The threshold belongs to the automation that reads the sensor, and
  README.md and docs/LOCAL_MODE.md show one. The `observed_change` attribute
  is `false` until the timestamp has been seen to move, which says plainly
  that the age implied just after a restart is a lower bound.
- **The download carries the local-mode evidence that used to exist only in
  the debug log.** Per transport: the bounded, payload-free probe record from
  discovery - every query with its protocol, command, response size, elapsed
  milliseconds and outcome - and the last failed discovery beside the last
  one, because a collector that failed twice and then worked leaves the
  diagnosis in the failure. Also the collector session: how long it has been
  up, how long since its last heartbeat, how many requests are in flight,
  the request timeout, and whether this collector has been seen to answer a
  query we had already given up on, which is the flag that explains a
  collector failing at a short polling interval and working at a long one
  (#53). Also the configured poll interval and how long ago a poll last
  succeeded. Per inverter: the queries its driver has stopped sending and the
  optional ones it has seen fail, which is what answers "my PV2 sensors
  stopped". All of it was already in memory; none of it reached the file
  (#63).
- `tools/entity_inventory.py` builds every sensor the integration would
  publish for every device under `docs/evidence/`, one line per entity with
  its unique id, name, unit, device class, state class and category, so two
  checkouts can be diffed. That comparison is how a release states what it
  moves, and it was done by hand until now; docs/RELEASE_GUIDE.md makes it a
  pre-release step. Against v3.0.0 this branch adds 20 lines - the new
  freshness sensor, one per device in the committed evidence - and changes or
  removes none.
- Every reading row in a support report names the unit its entity publishes
  beside the unit the payload declared. The row carried the raw unit and the
  resolved key, so a value sitting on a sensor of a different scale was
  invisible until someone noticed a wrong figure: the PI18 watt-hour total on
  a kWh sensor had to be inferred by comparing it against the cloud's own
  parameters (#63, item 5).
- The download on the integration card carries the `local_control` section
  per device - the settings the inverter reported, the limits it accepts, the
  cloud control each one pairs with, and the outcome of every local write in
  the session. Only the device button produced it, while the support guide
  names the entry download first, so an owner who attached that file sent
  nothing about local control at all (#87, #63).
- The pairing report names both option vocabularies: the values the local
  command takes, beside the cloud control's own. One list alone cannot be
  read as a mapping, which is what a `local_control_option_values`
  declaration has to state (#87, #63).

### Changed
- **The Software Version sensor publishes the version the collector sent,
  as text.** It was the one key in `SENSOR_TYPES` that measures nothing and
  was still read as a number, so a version written `V1.08`, `1.08.3` or
  `0080-A` could not survive `float()` and the sensor read unknown with
  nothing in the log to say why - the same defect the four per-subsystem
  status sensors had (#81) - while a version written `1.080` was published as
  1.08, losing the vendor's last digit (#84).

  *Upgrade note:* no entity is added, renamed or removed, and no unit, device
  class, state class or category changes. On an installation whose collector
  answers a numeric-looking version the published state changes from `1.08`
  to the vendor's own `1.080`, so a template or automation that compares it
  as a number needs to compare it as a string instead. On one whose collector
  answers anything else the sensor starts carrying a value for the first
  time. None of the nineteen downloads committed under
  `docs/evidence/devcodes/` carries this reading at all, so no account is
  known to publish the sensor; this was shipped separately from #81 rather
  than ridden along with it because it is a change to a published state
  either way.

### Fixed
- A reading a collector labels in kilowatts now reaches its watt sensor as
  watts. The devcode 567 download in #89 comes from a 10 kW three-phase
  grid-tie inverter that labels its whole AC side in kW and kVar, and its
  nameplate rating was published as **10.0 W** (#89, thanks to @eimantasq for
  the report and for naming the unit as the cause). This uses the same
  mechanism as the watt-hour scale from #71: the unit the collector declares
  decides it, so a collector that already reports watts is untouched. None of
  the twenty downloads committed under `docs/evidence/devcodes/` carries a
  kilowatt-labelled reading on a watt sensor, so no supported devcode is
  known to change what it publishes.

  *Upgrade note:* no entity is added, renamed or removed. On an installation
  whose collector labels a power reading in kilowatts, that sensor's state
  becomes a thousand times larger - which is the correct figure - and its
  long-term statistics carry the old one before the upgrade. The summary
  endpoint's **Inverter Output Power** is unaffected: it is the one power
  sensor whose own unit is kilowatts.
- The inverter's electronic serial number no longer reaches the diagnostics
  download in plain text. Devcode 567 reports it as a reading titled
  `Device e-SN` and advertises it as a control field with the id `sn`, and
  neither seam blanked it: the reading matched none of the identifying names,
  and a control was matched on its display name alone rather than on its id
  as well (#89, thanks to @eimantasq for spotting it in their own file before
  attaching it). The cost was not only the disclosure. Removing it by hand is
  what the support guide asks for, and it breaks the checksum the report is
  signed with, which is the one thing that makes a committed evidence file
  checkable - so a carefully redacted download could no longer be committed
  as the evidence for the devcode it was taken for.
- A dropdown written over the local link now sends the value the inverter's
  own command takes. A cloud control and a local setting are the same
  register, and their option vocabularies are not: devcode 2449 offers Output
  Source Priority as 12336, 12337 and 12338, which are the two ASCII digits
  of the PI30 parameter read as one 16-bit number, where the POP command
  takes 0, 1 and 2. The platform's code went to the inverter unchanged, was
  refused, and the write fell back to the cloud (#87, thanks to
  @DennisAppelman for the report and for naming the mapping). Devcodes 2449,
  2452, 2477 and 6416 declare the vocabularies their downloads show, and a
  label that is the same word on both sides - `UPS`, `AGM` - pairs without a
  declaration, as does a quantity offered as a list.
- **A selection the platform and the inverter number differently is no longer
  written over the local link at all.** This is the same defect without the
  refusal, and it is the worse half: devcode 2477 offers Charger Source
  Priority as 0, 1 and 2 labelled "Solar priority", "Solar and mains" and
  "Solar only", which are the PI30 codes 1, 2 and 3, so a write of "Solar
  priority" sent PCP00 and set utility first - and the inverter reported that
  value back, so the write was reported as verified (#87). An undeclared
  selection now has no local route and takes the cloud path it took before
  local control existed. Local control is off by default, so this affected
  only entries that had turned it on.
- "Download diagnostics" works on a local-only entry. Both downloads read a
  cloud-only counter off the coordinator, so the request failed with
  `AttributeError: 'DessMonitorLocalCoordinator' object has no attribute
  'stale_cloud_serials'` and Home Assistant answered HTTP 500 - on the one
  mode whose owners are asked for a download most often (#86, thanks to
  @onslaugh2 for reporting it on an Axpert VM IV 6 kW). A local entry's file
  now also carries its transport, the inverters the local side saw and their
  protocol, which no local download used to contain at all. The entry
  download drops `devices_on_a_retained_cloud_payload` on a local entry
  rather than inventing a figure: retention is a cloud mechanism and there is
  no cloud payload to retain. The tests for both buttons now run against the
  real local coordinator, because a mock answers for any attribute, which is
  how this reached a stable release.
- A local entry no longer reports its collector's tunnel code as an
  unsupported devcode. The log asked the owner to request devcode support for
  the number 258 while the entry published all of its readings, because a
  PI30 or P17 device has no cloud devcode profile and reports the tunnel code
  in its place; a local driver resolves every title itself, so nothing is
  missing (#86). A device download on a local entry also stops reporting a
  failed API call for control fields there is no cloud client to ask for.

## [3.0.0] - 2026-11-17

This stable release includes all changes since 2.8.0, including everything
shipped in 3.0.0-rc.1, 3.0.0-rc.2 and 3.0.0-rc.3.

**One sensor is renamed, and one sensor is replaced on local-only entries.
Take a backup before upgrading and read the first two entries under Changed.**
No entity id changes on a cloud or hybrid entry and no recorded history is
lost, but a dashboard card or an automation that names the renamed sensor
needs attention, and so does an energy dashboard that was given it as solar
production.

Measured against v2.8.0 by building every entity the integration publishes for
every device in `docs/evidence/devcodes/`: 48 sensors added, none removed, one
sensor renamed per device (the one under Changed below, which keeps its id,
unit, device class and history), seven sensors that read unknown start
carrying a value, and one option added to the operating-mode list. No unit,
device class, state class or entity category changes anywhere. What a harness
cannot reach is local mode, which is why this went out as three candidates
first.

The major version is for the renamed sensor and for local settings control,
not for a change to the cloud path: a cloud-only entry that ignores both is
upgraded by the 48 additions and the seven revived sensors alone.

### Changed
- **The sensor published as "Total PV Power" is renamed "Inverter Output
  Power", because that is what the vendor sends.** It carries the plant
  summary's `outpower`, and a Maxsky EM11000 reported that field at 1.878 kW
  at night while charging from the grid, with both strings at 0 W and the
  platform's own load figure at 1.786 kW (#75, thanks to @ballhtml for the
  capture beside the local Modbus readings at the same minute). On many
  accounts the vendor leaves the field at zero, which is how a sensor reading
  "0 kW of solar" went unquestioned for so long. The entity keeps its id, its
  unit and its recorded history; only its name and icon change. **If you added
  this sensor to the energy dashboard as solar production, remove it there**:
  it is an AC output measurement, and the array's own figure comes from your
  inverter's PV readings.
- In local mode on a dual-string PI30 inverter, the sum of the two strings is
  published as "PV Total Charger Power" in watts, the name every other driver
  uses for it, instead of being written into the cloud's `outpower` key in
  kilowatts. A hybrid entry is unaffected, because the cloud still feeds that
  entity. **A local-only entry loses its kW "Total PV Power" sensor and gains
  a W "PV Total Charger Power" one**; the per-string sensors are unchanged.
- Every control entity writes through one coordinator method, which is where a
  transport is chosen: the cloud, the local link, or local-then-cloud. A cloud
  write makes exactly the same request with the same arguments as before.
- A hybrid entry gains no entities from local control. Its cloud controls keep
  their identity and history, and local carries the write only for a control
  that pairs with a local setting - by a devcode profile declaration or by
  names that normalise alike - falling back to the cloud on any local failure.
- A control entity's `control_transport` attribute now reports the transport
  that actually carried the last write rather than always saying `cloud`.
- `tools/analysis_coverage.py` pairs an unresolved reading with any control
  field sitting at the same value, so the judgement a `SETTING_READINGS`
  declaration rests on comes from the attached file rather than from a
  reviewer's reading of the title. Both report shapes now carry the control
  template, so a CLI analysis marks its settings too, and a diagnostics
  download, which records each control's readback, is what makes the value
  pairing possible (#80).

### Added
- Inverter settings can be written over the local link, on the PI30 and PI18
  protocols, once **Settings control over the local link** is turned on for
  that entry. It is off by default, and an upgrade changes nothing for an
  installation that leaves it off: no extra frame reaches a collector and no
  entity is added, renamed or removed anywhere. A setting is offered only
  where the inverter reports its own value in its rating reply, and a write is
  reported as done only after the command is acknowledged and that value has
  moved - the proof a cloud write cannot give, because the platform accepts a
  write whether or not the inverter applies it. A setter that times out is
  never sent twice; the setting is read back to find out whether it landed.
  Output and charger source priority, solar power priority, battery type, the
  re-charge, re-discharge, cut-off, bulk and float voltages, the AC input
  range, the output rating frequency and the charging-current limits are
  covered, as each protocol documents them.
- A local-only entry publishes those settings as `number` and `select`
  entities, with the range the protocol documents for the battery class the
  inverter reported, and with a charging-current limit offered as the list of
  values the inverter itself enumerates.
- A device diagnostics download carries a `local_control` section: the settings
  the inverter reported, the limits it accepts, the ones it did not report, the
  cloud controls each setting looks like, and the outcome of every local write
  attempted in that session. The pairing report is the evidence a devcode
  profile's new `local_control_settings` is declared from.
- `docs/LOCAL_MODE.md` documents all of it, including the five commands that
  are deliberately not implemented and what evidence would settle each one.
  Modbus stays read-only: a register is addressed by number and no vendor map
  for that inverter family could be obtained.
- Support for devcode 697, a PV1800 MD PV18-5048 VHM 5 kW 48 V off-grid
  inverter on ShineMonitor (#79, thanks to @clubdeportivotenisitas for the
  diagnostics download). Eighteen of its twenty-one readings already resolved,
  and the three that reached no entity now do: the lifetime PV counter, which
  belongs on the energy dashboard, and the charger current and power, which the
  collector measures on the battery.
- Support for devcode 6513, a ZAMDON all-in-one off-grid inverter with a
  lithium BMS link (#82, thanks to @hendrikt1479 for the diagnostics
  download). Nineteen more of its readings reach sensors: the mains voltage
  and frequency, the operating state, the unit's temperature, both PV strings,
  the charge controller's own battery voltage, discharge current and current
  limit, the array's lifetime yield, and the pack's six BMS readings including
  its state of charge. Nothing an installation already publishes is renamed or
  removed - the lifetime yield reaches PV Cumulative Energy rather than taking
  over the Energy Total the summary endpoint feeds.
- Devcode 6416 joins the Voltronic PI30 vocabulary devcodes 2477 and 2341
  already share, so the thirty-seven readings an iSolar SMH-III 6.2 kW reported
  as reaching no entity are accounted for (#81, thanks to @zaSeplos for the
  diagnostics download). Eight nameplate ratings and the mains status become
  sensors, and twenty-four setpoints the collector returns among the telemetry
  are declared as the settings they are, so the Repairs card saying readings
  are missing is withdrawn. Nothing an installation already publishes is
  renamed or removed, and the collector's option lists are left as it sends
  them.
- Six nameplate ratings devcode 2449 reports beside its telemetry now reach
  diagnostic sensors: the grid's rated voltage and current, the battery's rated
  voltage, and the AC output's rated current, apparent power and active power
  (#80, thanks to @HVSik for the diagnostics download from a SILA MAX 7200MH).
- The twelve readings a devcode 518 grid-tie inverter reported as reaching no
  entity become sensors (#83, thanks to @trentas for the diagnostics
  download): the three phase voltages and phase currents, the DC bus and its
  midpoint, and the third and fourth DC inputs. The collector labels every
  channel whatever the hardware behind it has, so each one gets its own
  phase- or string-numbered sensor rather than being mapped onto the plain
  grid sensors - devcode 518 covers single- and three-phase inverters, and the
  single-phase unit in the evidence measures on phase C. On hardware that has
  fewer phases or strings the idle ones read 0.0, which is what the collector
  sends, and they can be disabled. Nothing an installation already publishes
  is renamed or removed, and the Repairs card saying readings are missing is
  withdrawn.
- Canonical names for a charger current and a charger power reported without
  naming their source (#79), for a charge controller's battery voltage,
  discharge current and charging limit and for a BMS state of health (#82),
  and for a fourth string's voltage and current and the midpoint of a split DC
  bus (#83), so a collector that sends any of them reaches a sensor.

### Fixed
- The Battery Status, PV Status, Grid Status and Load Status sensors publish
  the words the collector sends. They were added as text sensors and never
  declared as such, so each value - "Battery Discharge", "PV Undervoltage",
  "Mains OK", "Load On (Normal)" - was offered to `float()` and discarded, and
  all four read unknown from the day they appeared (#81, thanks to @zaSeplos
  for reporting it on an iSolar SMH-III 6.2 kW). No entity is added, renamed
  or removed: the four start carrying the state they were created for. A test
  now fails on any sensor key that measures nothing and is read as a number.
- The connectivity sensor reports a collector that has stopped reporting. It
  counted the readings in the payload, and the cloud answers with the readings
  it stored before a collector went quiet, so it read "connected" for the life
  of an entry (#78, thanks to @ballhtml for naming the field, and for the
  measurement that confirmed it: on a collector taken off the network the
  platform's status flipped to offline eight minutes after the last frame, and
  the sensor followed). It now reads the platform's own status for the device,
  and turns off only on the vendor's offline code: a fault, a standby, a
  warning or an error is a device the platform is still hearing from. An
  account whose payload carries no status at all behaves exactly as before,
  and the code and its meaning are published as attributes and recorded in the
  diagnostics download.
- Local mode reads an SMG/Modbus collector that reports register layout 3.
  The vendor's own November 2024 document describes layouts 3, 4, 5 and 6 as
  one family, differing in which registers exist rather than in what they
  mean, and a layout-3 collector was measured answering them beside the vendor
  app's own figures at the same minute (#76, thanks to @ballhtml for the
  register dump). Layout 3 has no totalled output block, so its output power,
  current and load percentage are read per phase at 347..350, and its second
  string at 389..391.
- A collector reporting a layout with no map of its own is now read with both
  the legacy `201..234` map and the documented one, keeping whichever decodes
  on the hardware. A layout that decodes today keeps the map it decodes with,
  and an inverter neither map reads is still refused by name rather than
  published with wrong values. The diagnostics download records the map that
  read each inverter beside the layout code it reported.
- A sensor whose collector sends its title twice now reads the copy that
  carries a value. Devcode 6513 reports "Input frequency" once as an alarm
  word and once as the measured frequency in the same payload, and the sensor
  took whichever arrived first, so it read unknown for as long as the word led
  (#82). Where both copies are numbers, as on devcode 6489, the first still
  wins and nothing changes.
- "Download diagnostics" no longer fails on a local-only entry. Both
  diagnostics hooks reached for cloud-only bookkeeping without checking for it,
  so the download raised on exactly the entries whose owners are asked for one
  most often.
- Devcode 2449 no longer reports its own setpoints as readings that reach no
  entity, so the Repairs card saying fourteen readings are missing is withdrawn
  and the devcode reports `supported`. Eight setpoints the collector returns
  among the telemetry, plus the battery type and AC input range, are the values
  of controls the account already publishes as number and select entities, and
  the committed download shows each reading agreeing with its control. Two of
  the eight are spelled as ratings - the output's rating voltage and rating
  frequency - and are declared settings rather than rating sensors because both
  move when the owner changes the setting (#80). No entity is renamed or
  removed by this half.

## [3.0.0-rc.3] - 2026-11-16

Third candidate for 3.0.0. It carries the first candidate's local settings
control and the second candidate's work unchanged, and adds the two entries
below.

**Nothing is renamed, moved or removed.** Against v3.0.0-rc.2, the entities
the integration publishes from every committed devcode download differ by
twelve added sensors on devcode 518 and nothing else: no entity id, name,
unit, device class, state class or category changes anywhere. Four sensors
that existed already start carrying a value instead of reading unknown.

Owners of a Voltronic-family inverter - devcodes 2341, 2449, 2477 and 6416 -
are the testers for the status sensors, and the devcode 518 owner for the new
grid and string sensors.

### Added
- The twelve readings a devcode 518 grid-tie inverter reported as reaching no
  entity become sensors (#83, thanks to @trentas for the diagnostics
  download): the three phase voltages and phase currents, the DC bus and its
  midpoint, and the third and fourth DC inputs. The collector labels every
  channel whatever the hardware behind it has, so each one gets its own
  phase- or string-numbered sensor rather than being mapped onto the plain
  grid sensors - devcode 518 covers single- and three-phase inverters, and the
  single-phase unit in the evidence measures on phase C. On hardware that has
  fewer phases or strings the idle ones read 0.0, which is what the collector
  sends, and they can be disabled. Nothing an installation already publishes
  is renamed or removed, and the Repairs card saying readings are missing is
  withdrawn.
- Canonical names for a fourth string's voltage and current and for the
  midpoint of a split DC bus, so a collector that sends them reaches a sensor
  (#83).

### Fixed
- The Battery Status, PV Status, Grid Status and Load Status sensors publish
  the words the collector sends. They were added as text sensors and never
  declared as such, so each value - "Battery Discharge", "PV Undervoltage",
  "Mains OK", "Load On (Normal)" - was offered to `float()` and discarded, and
  all four read unknown from the day they appeared (#81, thanks to @zaSeplos
  for reporting it on an iSolar SMH-III 6.2 kW). No entity is added, renamed
  or removed: the four start carrying the state they were created for. A test
  now fails on any sensor key that measures nothing and is read as a number.

## [3.0.0-rc.2] - 2026-11-14

Second candidate for 3.0.0. It carries the first candidate's local
settings control unchanged and adds the work below.

**One sensor is renamed and one local sensor is replaced.** Take a backup
before upgrading, and read the two entries under Changed. No entity id
changes and no recorded history is lost, but a dashboard card or an
automation that names one of these sensors needs attention, and so does an
energy dashboard that was given the renamed sensor as solar production.

### Changed
- **The sensor published as "Total PV Power" is renamed "Inverter Output
  Power", because that is what the vendor sends.** It carries the plant
  summary's `outpower`, and a Maxsky EM11000 reported that field at 1.878 kW
  at night while charging from the grid, with both strings at 0 W and the
  platform's own load figure at 1.786 kW (#75, thanks to @ballhtml for the
  capture beside the local Modbus readings at the same minute). On many
  accounts the vendor leaves the field at zero, which is how a sensor reading
  "0 kW of solar" went unquestioned for so long. The entity keeps its id, its
  unit and its recorded history; only its name and icon change. **If you added
  this sensor to the energy dashboard as solar production, remove it there**:
  it is an AC output measurement, and the array's own figure comes from your
  inverter's PV readings.
- In local mode on a dual-string PI30 inverter, the sum of the two strings is
  published as "PV Total Charger Power" in watts, the name every other driver
  uses for it, instead of being written into the cloud's `outpower` key in
  kilowatts. A hybrid entry is unaffected, because the cloud still feeds that
  entity. **A local-only entry loses its kW "Total PV Power" sensor and gains
  a W "PV Total Charger Power" one**; the per-string sensors are unchanged.

### Added
- Support for devcode 6513, a ZAMDON all-in-one off-grid inverter with a
  lithium BMS link (#82, thanks to @hendrikt1479 for the diagnostics
  download). Nineteen more of its readings reach sensors: the mains voltage
  and frequency, the operating state, the unit's temperature, both PV strings,
  the charge controller's own battery voltage, discharge current and current
  limit, the array's lifetime yield, and the pack's six BMS readings including
  its state of charge. Nothing an installation already publishes is renamed or
  removed - the lifetime yield reaches PV Cumulative Energy rather than taking
  over the Energy Total the summary endpoint feeds.
- Canonical names for a charge controller's battery voltage, discharge current
  and charging limit, and for a BMS state of health, so a collector that sends
  them reaches a sensor (#82).
- Devcode 6416 joins the Voltronic PI30 vocabulary devcodes 2477 and 2341
  already share, so the thirty-seven readings an iSolar SMH-III 6.2 kW reported
  as reaching no entity are accounted for (#81, thanks to @zaSeplos for the
  diagnostics download). Eight nameplate ratings and the mains status become
  sensors, and twenty-four setpoints the collector returns among the telemetry
  are declared as the settings they are, so the Repairs card saying readings
  are missing is withdrawn. Nothing an installation already publishes is
  renamed or removed, and the collector's option lists are left as it sends
  them.

### Fixed
- The connectivity sensor reports a collector that has stopped reporting. It
  counted the readings in the payload, and the cloud answers with the readings
  it stored before a collector went quiet, so it read "connected" for the life
  of an entry (#78, thanks to @ballhtml for naming the field). It now reads
  the platform's own status for the device, and turns off only on the vendor's
  offline code: a fault, a standby, a warning or an error is a device the
  platform is still hearing from. An account whose payload carries no status
  at all behaves exactly as before, and the code and its meaning are published
  as attributes and recorded in the diagnostics download.
- Local mode reads an SMG/Modbus collector that reports register layout 3.
  The vendor's own November 2024 document describes layouts 3, 4, 5 and 6 as
  one family, differing in which registers exist rather than in what they
  mean, and a layout-3 collector was measured answering them beside the vendor
  app's own figures at the same minute (#76, thanks to @ballhtml for the
  register dump). Layout 3 has no totalled output block, so its output power,
  current and load percentage are read per phase at 347..350, and its second
  string at 389..391.
- A collector reporting a layout with no map of its own is now read with both
  the legacy `201..234` map and the documented one, keeping whichever decodes
  on the hardware. A layout that decodes today keeps the map it decodes with,
  and an inverter neither map reads is still refused by name rather than
  published with wrong values. The diagnostics download records the map that
  read each inverter beside the layout code it reported.
- A sensor whose collector sends its title twice now reads the copy that
  carries a value. Devcode 6513 reports "Input frequency" once as an alarm
  word and once as the measured frequency in the same payload, and the sensor
  took whichever arrived first, so it read unknown for as long as the word led
  (#82). Where both copies are numbers, as on devcode 6489, the first still
  wins and nothing changes.

## [3.0.0-rc.1] - 2026-11-13

First candidate for 3.0.0. Local mode can write inverter settings, and reports
a change only once the inverter confirms it. It is off by default, and an upgrade changes nothing for
an installation that leaves it off: no extra frame reaches a collector and no
entity is added, renamed or removed anywhere.

### Added
- Inverter settings can be written over the local link, on the PI30 and PI18
  protocols, once **Settings control over the local link** is turned on for
  that entry. A setting is offered only where the inverter reports its own
  value in its rating reply, and a write is reported as done only after the
  command is acknowledged and that value has moved - the proof a cloud write
  cannot give, because the platform accepts a write whether or not the inverter
  applies it. A setter that times out is never sent twice; the setting is read
  back to find out whether it landed. Output and charger source priority, solar
  power priority, battery type, the re-charge, re-discharge, cut-off, bulk and
  float voltages, the AC input range, the output rating frequency and the
  charging-current limits are covered, as each protocol documents them.
- A local-only entry publishes those settings as `number` and `select`
  entities, with the range the protocol documents for the battery class the
  inverter reported, and with a charging-current limit offered as the list of
  values the inverter itself enumerates.
- A device diagnostics download carries a `local_control` section: the settings
  the inverter reported, the limits it accepts, the ones it did not report, the
  cloud controls each setting looks like, and the outcome of every local write
  attempted in that session. The pairing report is the evidence a devcode
  profile's new `local_control_settings` is declared from.
- `docs/LOCAL_MODE.md` documents all of it, including the five commands that
  are deliberately not implemented and what evidence would settle each one.
  Modbus stays read-only: a register is addressed by number and no vendor map
  for that inverter family could be obtained.
- Support for devcode 697, a PV1800 MD PV18-5048 VHM 5 kW 48 V off-grid
  inverter on ShineMonitor (#79, thanks to @clubdeportivotenisitas for the
  diagnostics download). Eighteen of its twenty-one readings already resolved,
  and the three that reached no entity now do: the lifetime PV counter, which
  belongs on the energy dashboard, and the charger current and power, which the
  collector measures on the battery.
- Canonical names for a charger current and a charger power reported without
  naming their source, so a collector that sends them reaches a sensor (#79).
- Six nameplate ratings devcode 2449 reports beside its telemetry now reach
  diagnostic sensors: the grid's rated voltage and current, the battery's rated
  voltage, and the AC output's rated current, apparent power and active power
  (#80, thanks to @HVSik for the diagnostics download from a SILA MAX 7200MH).

### Changed
- Every control entity writes through one coordinator method, which is where a
  transport is chosen: the cloud, the local link, or local-then-cloud. A cloud
  write makes exactly the same request with the same arguments as before.
- A hybrid entry gains no entities from local control. Its cloud controls keep
  their identity and history, and local carries the write only for a control
  that pairs with a local setting - by a devcode profile declaration or by
  names that normalise alike - falling back to the cloud on any local failure.
- A control entity's `control_transport` attribute now reports the transport
  that actually carried the last write rather than always saying `cloud`.
- `tools/analysis_coverage.py` pairs an unresolved reading with any control
  field sitting at the same value, so the judgement a `SETTING_READINGS`
  declaration rests on comes from the attached file rather than from a
  reviewer's reading of the title. Both report shapes now carry the control
  template, so a CLI analysis marks its settings too, and a diagnostics
  download, which records each control's readback, is what makes the value
  pairing possible (#80).

### Fixed
- "Download diagnostics" no longer fails on a local-only entry. Both
  diagnostics hooks reached for cloud-only bookkeeping without checking for it,
  so the download raised on exactly the entries whose owners are asked for one
  most often.
- Devcode 2449 no longer reports its own setpoints as readings that reach no
  entity, so the Repairs card saying fourteen readings are missing is withdrawn
  and the devcode reports `supported`. Eight setpoints the collector returns
  among the telemetry, plus the battery type and AC input range, are the values
  of controls the account already publishes as number and select entities, and
  the committed download shows each reading agreeing with its control. Two of
  the eight are spelled as ratings - the output's rating voltage and rating
  frequency - and are declared settings rather than rating sensors because both
  move when the owner changes the setting (#80). No entity is renamed or
  removed by this half.
- Support for devcode 697, a PV1800 MD PV18-5048 VHM 5 kW 48 V off-grid
  inverter on ShineMonitor (#79, thanks to @clubdeportivotenisitas for the
  diagnostics download). Eighteen of its twenty-one readings already resolved,
  and the three that reached no entity now do: the lifetime PV counter, which
  belongs on the energy dashboard, and the charger current and power, which the
  collector measures on the battery.
- Canonical names for a charger current and a charger power reported without
  naming their source, so a collector that sends them reaches a sensor (#79).
## [2.8.0] - 2026-11-12

This stable release includes all changes since 2.7.0, including everything
shipped in 2.8.0-rc.1 and 2.8.0-rc.2.

### Added
- Support for devcode 2341 (EASUN hybrid and PowMr MPS-V plus 3.5 kW, both
  24 V units) (#72, #73, thanks to @mathispp and @vrabi-cv for three
  diagnostics downloads between them). Of the 45 readings that reached no
  entity, 17 become sensors - state of charge, the grid voltage and frequency,
  the PV voltage and charge power, output load, operating mode, grid status,
  output priority and the eight nameplate ratings - and 24 are the inverter's
  own setpoints, which the account already publishes as number and select
  entities and which are now declared settings rather than counted as missing
  readings. The battery-voltage dropdowns are narrowed to the reported 24 V or
  48 V rating. The four that remain identify the hardware and carry no unit.
- Support for devcode 2548, an SPI-12K-H3 12 kW three-phase hybrid and the
  first three-phase unit with a profile (#67, thanks to @pletik11-sketch for
  the diagnostics download). 65 of its 74 readings reach a sensor now against
  14 before, and every reading it labels with a unit reaches one. It names
  phase A by name while prefixing the other two `L2:` and `L3:`, so all three
  are brought into one naming, and it reports the inverter's own output
  current separately from what the load draws, which differ on bypass.
- A canonical name for the battery voltage a solar charge controller measures,
  which Axpert hardware reports beside the inverter's own battery voltage and
  which can differ from it while charging (#74).
- Fifteen sensor readings that had no canonical name, all for three-phase
  hardware: the third phase's voltage, current, active and apparent power and
  load percentage, the load current on each of the three phases, the mains
  voltage on each, battery charging power, the daily and accumulated
  mains-charging ampere-hour counters, and the summed phase voltage this
  collector reports beside the individual phases. They are additions, so
  nothing an installation already publishes changes.
- Support for devcode 6489 (JSD Solar 5.5 kW 48 V hybrid behind a
  `WFBLE.RTU.Bar` collector) with the mains, battery, AC output, PV and BMS
  sections of its telemetry mapped: 45 of its 71 readings resolve now against
  21 before, every reading that carries a unit reaches a sensor, and the
  twenty setpoints it returns among the readings are declared settings rather
  than counted as readings that reach no entity (#66, thanks to @pivanet for
  the diagnostics download).
- Devcode 6489 recognises "Mains mode" as its grid state. The first download
  for it was taken with the mains out, so battery mode was the only state it
  had been seen in; a second download with the mains back supplied the other
  and is committed beside the first (#66, thanks to @pivanet).
- `tools/evidence_from_diagnostics.py` takes `--suffix`, so a second download
  for a devcode is committed beside the existing evidence instead of replacing
  it. Two reports from different accounts, or from the same hardware in a
  different state, are better evidence than one: the devcode 6514
  declarations were drawn from a 24 V unit and confirmed against a 48 V one.
- A devcode profile registered with no committed evidence now fails the test
  suite. The coverage guard can only read a devcode it has an evidence file
  for, so a profile without one is defended by nothing and a later change can
  stop it resolving a reading in silence - which is how devcode 6514 shipped
  resolving its state of charge alone and dropped 58 of its 76 titles until
  two reporters noticed eight months apart. Ten devcodes registered before
  this was a requirement are listed as exemptions, and the list only shrinks:
  a second test fails once an entry on it has evidence. A pull request
  template now asks for the download alongside the profile.
- The device "Download diagnostics" button now produces the same support
  report the integration entry's button does: every reading with its value,
  unit and resolved sensor, the support classification, and a checksum over
  the lot. Both files are now usable devcode evidence, which matters because
  reporters attach whichever button they found - four of the five files on the
  open devcode issues were device downloads, and that file named the unmapped
  readings and nothing else. `tools/triage.py` and
  `tools/evidence_from_diagnostics.py` read it too (#63, #68, #72, #73).
- Eleven sensor readings that had no canonical name: output current
  percentage, battery charging voltage, output half-wave apparent power, fan
  speed, the daily mains and load energy counters beside the accumulated ones,
  the charger's own stage, and what a battery's BMS reports about its
  remaining and rated capacity, its charge-current limit and its CV point.
  They are additions, so nothing an installation already publishes changes.

- The diagnostics download records the dashboard figure the summary merge
  decided against. The plant summary carries the cloud's own `energyToday`,
  `energyTotal` and `outpower`, and a device whose own telemetry already
  reaches those entities keeps its own reading, so the cloud's figure was
  dropped and left no trace. It is what the vendor app displays, which makes
  it the comparison every "the app shows a different daily energy" report
  needs, and the file it is now in is the one reporters already attach
  (#58, #63).

### Fixed
- Devcode 2452's four schedule controls and its clock were published as number
  entities, which cannot hold "00:00" or a nineteen-character calendar string,
  so they sat empty with nothing to set: Start Time and Ending Time For Enable
  AC Charger Working, Start time and Ending time for enable AC supply the load,
  and Set Date Time (#53, thanks to @DastardlyBaker). They become `time` and
  `text` controls, the way devcodes 6544 and 6515 already do. The field ids and
  both value shapes are the account's own control readback in the committed
  download; the write format is the string the API returned, unchanged, and is
  not confirmed on this hardware by a write.
- Local mode stopped working on collectors it had polled correctly for
  releases, reporting "no supported read-only local protocol was identified"
  while every probe query was answered. 2.6.0 began reading the SMG layout
  register and refusing any code other than 0, 1 or 4, on the code alone,
  before the register map was tried. An ANENJI 5KW reports a code outside those
  three and had polled at five-second intervals on 2.5.0; its owner rolled back
  to get local telemetry again (#64, thanks to @vyore1980 for debug logs from
  both versions, which is what identified this). A code with no map of its own
  now falls back to the standard `201..234` map and the inverter is kept only
  if that block decodes - a complete block, a known operating mode, every field
  within its range and a non-zero voltage, the same bar firmware with no layout
  register has to clear. A layout whose registers mean something else still
  fails that block and is refused, and the refusal now names the code the
  collector reported. No layout's register map is guessed at.
- Local discovery reported that no read-only protocol could be identified on a
  collector that had identified itself. The Eybond logger on a Maxsky EM11000
  answers the SMG layout register with 3, a variant no driver reads, and that
  answer was swallowed by the fall-through to the next candidate route: the
  probe counted the query as a success and the failure said only that no
  protocol was found, which reads as missing devcode support for a collector
  that replied in 250 ms. The failure now names the layout the collector
  reported and the three that are confirmed on hardware, so the next report on
  it is about the layout rather than about the devcode (#76, thanks to
  @ballhtml for the register read). No layout is added; 3 is still unsupported.
- Devcodes 6544 and 6515 told their owners that readings were missing when none
  were. Both collectors return the inverter's setpoints among the telemetry,
  each spelled exactly as a control field on the same device and carrying the
  value that control reads back, so the account already publishes every one as
  a number or select entity. Three ANENJI ANJ-11KW-48V-W-P inverters each
  reported 44 of them, 20 with a unit, which is the "missing 20 readings"
  Repairs card (#77, thanks to @realjohndo for a config-entry download covering
  all three); a Maxsky EM11000 reported 40, 17 with a unit (#76, thanks to
  @ballhtml). They are now declared settings, so they count as
  neither mapped nor dropped, both devcodes report supported and the cards are
  withdrawn. Only "Equipment type" and "Protocol Number" stay unresolved on
  each; they identify the hardware and carry no unit. No entity is added,
  renamed or removed.
- The three Eybond ESS collectors that share this setpoint vocabulary -
  devcodes 6514, 6515 and 6544 - now share one table of it in
  `device_support/eybond_ess.py`, as the two Voltronic PI30 collectors already
  share `eybond_voltronic.py`. 30 of its 46 titles appear in all three
  downloads and every title appears in at least one, so three copies would have
  been three lists to keep in step. A profile opts in by importing the table,
  which keeps adding a devcode to the family a decision backed by its own
  download, and the guard over it fails on any title that no committed download
  reports as both a reading and a control.
- Local telemetry was collected and then silently discarded when the collector
  answered on an RS485 address the cloud does not record for it. Automatic
  discovery pairs on whichever address answers first, and hybrid mode pairs a
  local inverter with its cloud record by serial or by collector plus an equal
  address, so the two disagreed, the overlay declined, and `Data Source` stayed
  on `Cloud` in `prefer_local` mode with nothing said anywhere. The reporter in
  #61 found it by setting **Inverter address** to 5 on a hunch. Where a
  collector carries one inverter locally and the cloud lists one for it, the
  pairing is unambiguous and the addresses no longer have to agree; where
  several share a collector the overlay still declines, because pairing on
  weaker evidence than an address could publish one inverter's readings on
  another's entities, and the log now names the addresses that answered and the
  ones the cloud records so the setting can be corrected (#61, #65). An
  affected hybrid installation starts publishing local values where it was
  publishing cloud values; no entity is added, renamed or removed.
- Devcode 632 told owners that seven readings were missing when none were. The
  collector reports the R, S and T phases and the RS, ST and TR line voltages
  whatever the hardware is, and on a single-phase inverter the R phase carries
  the measurement while the other seven read 0.0 and carry a unit. They are
  now declared absent on this devcode, as devcode 4743's idle phases are, so
  they count as neither mapped nor dropped and the Repairs card is withdrawn.
  Mapping them would have published five voltage and two current sensors that
  read zero forever. No entity is added, renamed or removed (#58, thanks to
  @shanidks for two diagnostics downloads from 2.7.0).
- Devcode 2451 told owners that sixteen readings were missing when none were.
  Seven are the inverter's nameplate ratings, which now become diagnostic
  sensors; seven are its own setpoints, which the account publishes as number
  and select entities and which are now declared settings; and the remaining
  two are real readings that had nowhere to go - the grid input current and the
  battery voltage the solar charge controller measures. The six titles still
  unmapped identify the hardware and carry no unit (#74, thanks to
  @FifoTheHein for the diagnostics download).
- Energy readings a collector labels in watt-hours were published on sensors
  that measure kilowatt-hours, so the value reached Home Assistant a thousand
  times too large and went into the energy dashboard and long-term statistics
  that way. Two devcode 2449 inverters reported 8466 kWh generated in a day
  and 15045200 kWh in their lifetime (#71, thanks to @infordbf for the
  measurements). A reading is now scaled from the unit the collector itself
  declares, which fixes this wherever it occurs rather than one devcode at a
  time, and leaves a collector that already reports kilowatt-hours untouched.
  Devcode 2452, which had a hand-written conversion for three of its counters,
  now goes through the same path and publishes the same values as before.
- A device diagnostics download disagreed with itself about how many readings
  reached no sensor, because its summary counted a setpoint the profile
  declares a setting and a field the hardware never fills while the support
  report in the same file did not. On devcode 6514 that was thirty-eight
  against twenty. Both now come from the support report (#68, #69).
- Devcode 6514 told owners that twenty readings were missing when none were.
  The collector returns the inverter's own setpoints - charging voltages and
  currents, battery protection voltages and SOC thresholds, equalization
  times - among its telemetry, each the value of a control the account already
  publishes as a number or select entity. They are now declared settings, so
  the support report counts them as neither mapped nor dropped and the Repairs
  card is withdrawn. No sensor, number, select or button entity is added,
  renamed or removed. The ANENJI 4.2KW 24V diagnostics download is committed
  as evidence; the earlier CLI analysis recorded a unit for its first twenty
  samples only, which is why the coverage guard never saw these.
- An enum sensor went unavailable the first time its collector reported a
  state no devcode registers. Home Assistant rejects an enum state outside
  the entity's option list, and the list was fixed when the entity was built,
  so one unfamiliar word took down the whole sensor - Operating Mode, a
  priority or the charger state - rather than showing that word. The list now
  carries a state first seen later, bounded so a reading misclassified as an
  enumeration cannot grow it without end (#66).
- A device could publish two entities with the same name. Several readings are
  defined twice on purpose, once per vendor spelling - `SOC` beside `State of
  Charge`, `Batt Current` beside `Battery Current`, `energyToday` beside
  `Energy Today` - and a collector that reports both resolved them to two
  separate sensors. Only the summary endpoint's pair was guarded, and only
  there. A device now gets one entity per name, keeping the reading that
  arrives first, which is the measured one rather than a summary field the
  vendor may never set (#58).
- Eight sensors that declare themselves diagnostic were published as ordinary
  sensors: Rated Current, Rated Frequency, Rated Voltage, Rated Apparent
  Power, Battery Rated Voltage, Grid Rated Current, Grid Rated Voltage and
  Grid Reconnect Waiting Time. `SENSOR_TYPES` declared the category and the
  sensor platform read a second, shorter list instead, which also named a
  sensor that does not exist. The declaration in `SENSOR_TYPES` is now the
  only one.
- A local setup error in the diagnostics download printed the address it
  failed to bind, so a reporter's LAN address reached a public attachment
  while the same address was described rather than printed everywhere else in
  the file. Addresses in those messages now get the same subnet description,
  and the errno and port are kept (#66).

### Upgrade notes: corrected energy values and existing statistics
- If your energy sensors were reading a thousand times too high - devcode 2449
  is the confirmed case - they now report the real figure, keeping their entity
  ids, units and history. The inflated readings already recorded stay in
  long-term statistics and will show as one enormous spike on the energy
  dashboard. Remove them under **Developer tools > Statistics**, which lists
  the affected entities and offers to adjust or delete the recorded sums; the
  readings taken after the update are correct and unaffected.

### Upgrade notes: a duplicated sensor name stops being published
- If a device of yours already shows two entities with one name, the one fed by
  the summary field stops being published and will show as unavailable until you
  delete it. It is the one that was reading a field the vendor leaves unset,
  typically 0, and the measured reading is kept.
- Which of the two holds the plain entity id depends on which existed when the
  pair was first created. Normally that is the measured reading, so it keeps its
  entity id and its history and nothing needs doing. If your device reported
  only the summary field at the time - the 0 kWh case - then the surviving
  entity is the one Home Assistant suffixed `_2`, and dashboard cards, the
  energy dashboard and automations pointing at the unsuffixed id need
  repointing at it.

### Upgrade notes: local telemetry that was being discarded starts publishing
- On a hybrid installation whose collector answers on an RS485 address the cloud
  does not record for it, local readings were collected and dropped. Those
  devices start publishing local values where they were publishing cloud values,
  and `Data Source` changes from `Cloud` to `Local`. That is what `prefer_local`
  was asked for, and no entity is added, renamed or removed.
- Local and cloud can disagree slightly about a cumulative counter, because they
  are read at different intervals. Energy Total is held at its high mark across
  a source switch rather than walking backwards, so the energy dashboard is not
  affected.
- An installation whose addresses already agree is untouched: pairing by serial
  and by equal address is unchanged and still tried first. If you set **Inverter
  address** by hand to work around this, leave it - it keeps working, and you can
  return it to `0` once you are on this release.

### Upgrade notes: eight rating sensors move into Diagnostics
- Rated Current, Rated Frequency, Rated Voltage, Rated Apparent Power, Battery
  Rated Voltage, Grid Rated Current, Grid Rated Voltage and Grid Reconnect
  Waiting Time move into the **Diagnostic** section of the device page, which
  is where they always said they belonged. Rated Power was already there.
- Nothing is renamed or removed. Entity ids, states, units and history are
  unchanged, and automations, scripts and dashboard cards that reference them
  keep working. The only visible effect is where the entities appear on the
  device page, and that Home Assistant leaves a diagnostic entity out of the
  cards it generates for you.

### Upgrade notes: devcode 2452 time and clock controls
- Four schedule controls move from `number` to `time`, and Set Date Time moves
  from `number` to `text`. Update dashboard and automation entity references
  and use `time.set_value` / `text.set_value` instead of `number.set_value`.
  The old number entities held no usable value, so nothing is lost in moving.
- Old number registry and history entries are retained and disabled rather than
  deleted, through the same migration devcodes 6544 and 6515 used, which
  records its decision per entity so a disable or re-enable survives a reload.

## [2.8.0-rc.2] - 2026-11-11

Second release candidate for 2.8.0, carrying the work that landed after
`v2.8.0-rc.1`. See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.8.0-rc.2/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).
Everything in `v2.8.0-rc.1` is included; its own testing focus still applies.

**Testing focus:** this candidate exists for one regression and one entity
move.

Local mode stopped working on collectors it had polled correctly for releases.
2.6.0 began reading the SMG layout register and refusing any value other than
0, 1 or 4 from that number alone, before the register map was tried, and at
least one inverter reports a value outside those three. Its owner rolled back
to 2.5.0 to get local telemetry back (#64). If local polling worked for you on
2.5.0 and has reported "no supported read-only local protocol was identified"
since, this candidate is the one to test: `Data Source` should read `Local`
with **Inverter address** left on automatic. If it still fails, the failure now
names the layout code the collector reported, and that number is what to put in
the report.

Devcode 2452's four schedule controls move from `number` to `time` and Set Date
Time from `number` to `text` (#53). The number entities could not hold a clock
value and showed nothing, so nothing is lost in moving, but dashboard and
automation references need updating and the upgrade note below says how. What
is not confirmed on hardware is writing a schedule to this model: the format is
the string the API itself returned, unchanged, so a write that does not take is
worth reporting.

Beyond those: devcodes 6544 and 6515 gain declarations that withdraw a
"readings are missing" card without changing any entity, and a collector whose
SMG layout this driver cannot read now says so instead of reporting that no
local protocol could be identified at all.

### Fixed
- Devcode 2452's four schedule controls and its clock were published as number
  entities, which cannot hold "00:00" or a nineteen-character calendar string,
  so they sat empty with nothing to set: Start Time and Ending Time For Enable
  AC Charger Working, Start time and Ending time for enable AC supply the load,
  and Set Date Time (#53, thanks to @DastardlyBaker). They become `time` and
  `text` controls, the way devcodes 6544 and 6515 already do. The field ids and
  both value shapes are the account's own control readback in the committed
  download; the write format is the string the API returned, unchanged, and is
  not confirmed on this hardware by a write.
- Local mode stopped working on collectors it had polled correctly for
  releases, reporting "no supported read-only local protocol was identified"
  while every probe query was answered. 2.6.0 began reading the SMG layout
  register and refusing any code other than 0, 1 or 4, on the code alone,
  before the register map was tried. An ANENJI 5KW reports a code outside those
  three and had polled at five-second intervals on 2.5.0; its owner rolled back
  to get local telemetry again (#64, thanks to @vyore1980 for debug logs from
  both versions, which is what identified this). A code with no map of its own
  now falls back to the standard `201..234` map and the inverter is kept only
  if that block decodes - a complete block, a known operating mode, every field
  within its range and a non-zero voltage, the same bar firmware with no layout
  register has to clear. A layout whose registers mean something else still
  fails that block and is refused, and the refusal now names the code the
  collector reported. No layout's register map is guessed at.
- Local discovery reported that no read-only protocol could be identified on a
  collector that had identified itself. The Eybond logger on a Maxsky EM11000
  answers the SMG layout register with 3, a variant no driver reads, and that
  answer was swallowed by the fall-through to the next candidate route: the
  probe counted the query as a success and the failure said only that no
  protocol was found, which reads as missing devcode support for a collector
  that replied in 250 ms. The failure now names the layout the collector
  reported and the three that are confirmed on hardware, so the next report on
  it is about the layout rather than about the devcode (#76, thanks to
  @ballhtml for the register read). No layout is added; 3 is still unsupported.
- Devcodes 6544 and 6515 told their owners that readings were missing when none
  were. Both collectors return the inverter's setpoints among the telemetry,
  each spelled exactly as a control field on the same device and carrying the
  value that control reads back, so the account already publishes every one as
  a number or select entity. Three ANENJI ANJ-11KW-48V-W-P inverters each
  reported 44 of them, 20 with a unit, which is the "missing 20 readings"
  Repairs card (#77, thanks to @realjohndo for a config-entry download covering
  all three); a Maxsky EM11000 reported 40, 17 with a unit (#76, thanks to
  @ballhtml). They are now declared settings, so they count as
  neither mapped nor dropped, both devcodes report supported and the cards are
  withdrawn. Only "Equipment type" and "Protocol Number" stay unresolved on
  each; they identify the hardware and carry no unit. No entity is added,
  renamed or removed.
- The three Eybond ESS collectors that share this setpoint vocabulary -
  devcodes 6514, 6515 and 6544 - now share one table of it in
  `device_support/eybond_ess.py`, as the two Voltronic PI30 collectors already
  share `eybond_voltronic.py`. 30 of its 46 titles appear in all three
  downloads and every title appears in at least one, so three copies would have
  been three lists to keep in step. A profile opts in by importing the table,
  which keeps adding a devcode to the family a decision backed by its own
  download, and the guard over it fails on any title that no committed download
  reports as both a reading and a control.

### Upgrade notes: devcode 2452 time and clock controls
- Four schedule controls move from `number` to `time`, and Set Date Time moves
  from `number` to `text`. Update dashboard and automation entity references
  and use `time.set_value` / `text.set_value` instead of `number.set_value`.
  The old number entities held no usable value, so nothing is lost in moving.
- Old number registry and history entries are retained and disabled rather than
  deleted, through the same migration devcodes 6544 and 6515 used, which
  records its decision per entity so a disable or re-enable survives a reload.

## [2.8.0-rc.1] - 2026-11-10

First release candidate for 2.8.0. See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.8.0-rc.1/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**Testing focus:** two changes in this candidate cannot be verified without
hardware, and both are the reason it is a candidate rather than a release.

Energy readings a collector labels in watt-hours are now scaled to the
kilowatt-hours its sensor measures. That is the #71 fix - two devcode 2449
inverters reporting 8466 kWh generated in a day - and it is deliberately
generic, so it applies to any collector that labels a reading that way rather
than to one devcode. If your energy figures were already correct they must stay
correct: a daily or lifetime figure that suddenly reads a thousand times too
low is the thing to report, and please report it with a diagnostics download.
The upgrade note below covers clearing the spike the old inflated readings left
in long-term statistics.

Hybrid installations whose collector answers on an RS485 address the cloud does
not record for it were collecting local telemetry and discarding it in silence.
If your `Data Source` sensor read `Cloud` while local polling looked healthy,
or if you set **Inverter address** by hand to make local mode work, this
candidate should pair it on its own and `Data Source` should read `Local`.

Beyond those: devcodes 2341, 2548 and 6489 gain support for the first time, and
2451, 2452, 632 and 6514 gain declarations that withdraw a "readings are
missing" card without changing any entity. An owner of any of those confirming
that their sensors read sensibly would settle what one diagnostics file each
currently rests on. A device that showed two entities with the same name now
publishes one, and eight rating sensors move into the Diagnostic section of the
device page; the upgrade notes below say what to expect from each.

### Added
- Support for devcode 2341 (EASUN hybrid and PowMr MPS-V plus 3.5 kW, both
  24 V units) (#72, #73, thanks to @mathispp and @vrabi-cv for three
  diagnostics downloads between them). Of the 45 readings that reached no
  entity, 17 become sensors - state of charge, the grid voltage and frequency,
  the PV voltage and charge power, output load, operating mode, grid status,
  output priority and the eight nameplate ratings - and 24 are the inverter's
  own setpoints, which the account already publishes as number and select
  entities and which are now declared settings rather than counted as missing
  readings. The battery-voltage dropdowns are narrowed to the reported 24 V or
  48 V rating. The four that remain identify the hardware and carry no unit.
- Support for devcode 2548, an SPI-12K-H3 12 kW three-phase hybrid and the
  first three-phase unit with a profile (#67, thanks to @pletik11-sketch for
  the diagnostics download). 65 of its 74 readings reach a sensor now against
  14 before, and every reading it labels with a unit reaches one. It names
  phase A by name while prefixing the other two `L2:` and `L3:`, so all three
  are brought into one naming, and it reports the inverter's own output
  current separately from what the load draws, which differ on bypass.
- A canonical name for the battery voltage a solar charge controller measures,
  which Axpert hardware reports beside the inverter's own battery voltage and
  which can differ from it while charging (#74).
- Fifteen sensor readings that had no canonical name, all for three-phase
  hardware: the third phase's voltage, current, active and apparent power and
  load percentage, the load current on each of the three phases, the mains
  voltage on each, battery charging power, the daily and accumulated
  mains-charging ampere-hour counters, and the summed phase voltage this
  collector reports beside the individual phases. They are additions, so
  nothing an installation already publishes changes.
- Support for devcode 6489 (JSD Solar 5.5 kW 48 V hybrid behind a
  `WFBLE.RTU.Bar` collector) with the mains, battery, AC output, PV and BMS
  sections of its telemetry mapped: 45 of its 71 readings resolve now against
  21 before, every reading that carries a unit reaches a sensor, and the
  twenty setpoints it returns among the readings are declared settings rather
  than counted as readings that reach no entity (#66, thanks to @pivanet for
  the diagnostics download).
- Devcode 6489 recognises "Mains mode" as its grid state. The first download
  for it was taken with the mains out, so battery mode was the only state it
  had been seen in; a second download with the mains back supplied the other
  and is committed beside the first (#66, thanks to @pivanet).
- `tools/evidence_from_diagnostics.py` takes `--suffix`, so a second download
  for a devcode is committed beside the existing evidence instead of replacing
  it. Two reports from different accounts, or from the same hardware in a
  different state, are better evidence than one: the devcode 6514
  declarations were drawn from a 24 V unit and confirmed against a 48 V one.
- A devcode profile registered with no committed evidence now fails the test
  suite. The coverage guard can only read a devcode it has an evidence file
  for, so a profile without one is defended by nothing and a later change can
  stop it resolving a reading in silence - which is how devcode 6514 shipped
  resolving its state of charge alone and dropped 58 of its 76 titles until
  two reporters noticed eight months apart. Ten devcodes registered before
  this was a requirement are listed as exemptions, and the list only shrinks:
  a second test fails once an entry on it has evidence. A pull request
  template now asks for the download alongside the profile.
- The device "Download diagnostics" button now produces the same support
  report the integration entry's button does: every reading with its value,
  unit and resolved sensor, the support classification, and a checksum over
  the lot. Both files are now usable devcode evidence, which matters because
  reporters attach whichever button they found - four of the five files on the
  open devcode issues were device downloads, and that file named the unmapped
  readings and nothing else. `tools/triage.py` and
  `tools/evidence_from_diagnostics.py` read it too (#63, #68, #72, #73).
- Eleven sensor readings that had no canonical name: output current
  percentage, battery charging voltage, output half-wave apparent power, fan
  speed, the daily mains and load energy counters beside the accumulated ones,
  the charger's own stage, and what a battery's BMS reports about its
  remaining and rated capacity, its charge-current limit and its CV point.
  They are additions, so nothing an installation already publishes changes.

- The diagnostics download records the dashboard figure the summary merge
  decided against. The plant summary carries the cloud's own `energyToday`,
  `energyTotal` and `outpower`, and a device whose own telemetry already
  reaches those entities keeps its own reading, so the cloud's figure was
  dropped and left no trace. It is what the vendor app displays, which makes
  it the comparison every "the app shows a different daily energy" report
  needs, and the file it is now in is the one reporters already attach
  (#58, #63).

### Fixed
- Local telemetry was collected and then silently discarded when the collector
  answered on an RS485 address the cloud does not record for it. Automatic
  discovery pairs on whichever address answers first, and hybrid mode pairs a
  local inverter with its cloud record by serial or by collector plus an equal
  address, so the two disagreed, the overlay declined, and `Data Source` stayed
  on `Cloud` in `prefer_local` mode with nothing said anywhere. The reporter in
  #61 found it by setting **Inverter address** to 5 on a hunch. Where a
  collector carries one inverter locally and the cloud lists one for it, the
  pairing is unambiguous and the addresses no longer have to agree; where
  several share a collector the overlay still declines, because pairing on
  weaker evidence than an address could publish one inverter's readings on
  another's entities, and the log now names the addresses that answered and the
  ones the cloud records so the setting can be corrected (#61, #65). An
  affected hybrid installation starts publishing local values where it was
  publishing cloud values; no entity is added, renamed or removed.
- Devcode 632 told owners that seven readings were missing when none were. The
  collector reports the R, S and T phases and the RS, ST and TR line voltages
  whatever the hardware is, and on a single-phase inverter the R phase carries
  the measurement while the other seven read 0.0 and carry a unit. They are
  now declared absent on this devcode, as devcode 4743's idle phases are, so
  they count as neither mapped nor dropped and the Repairs card is withdrawn.
  Mapping them would have published five voltage and two current sensors that
  read zero forever. No entity is added, renamed or removed (#58, thanks to
  @shanidks for two diagnostics downloads from 2.7.0).
- Devcode 2451 told owners that sixteen readings were missing when none were.
  Seven are the inverter's nameplate ratings, which now become diagnostic
  sensors; seven are its own setpoints, which the account publishes as number
  and select entities and which are now declared settings; and the remaining
  two are real readings that had nowhere to go - the grid input current and the
  battery voltage the solar charge controller measures. The six titles still
  unmapped identify the hardware and carry no unit (#74, thanks to
  @FifoTheHein for the diagnostics download).
- Energy readings a collector labels in watt-hours were published on sensors
  that measure kilowatt-hours, so the value reached Home Assistant a thousand
  times too large and went into the energy dashboard and long-term statistics
  that way. Two devcode 2449 inverters reported 8466 kWh generated in a day
  and 15045200 kWh in their lifetime (#71, thanks to @infordbf for the
  measurements). A reading is now scaled from the unit the collector itself
  declares, which fixes this wherever it occurs rather than one devcode at a
  time, and leaves a collector that already reports kilowatt-hours untouched.
  Devcode 2452, which had a hand-written conversion for three of its counters,
  now goes through the same path and publishes the same values as before.
- A device diagnostics download disagreed with itself about how many readings
  reached no sensor, because its summary counted a setpoint the profile
  declares a setting and a field the hardware never fills while the support
  report in the same file did not. On devcode 6514 that was thirty-eight
  against twenty. Both now come from the support report (#68, #69).
- Devcode 6514 told owners that twenty readings were missing when none were.
  The collector returns the inverter's own setpoints - charging voltages and
  currents, battery protection voltages and SOC thresholds, equalization
  times - among its telemetry, each the value of a control the account already
  publishes as a number or select entity. They are now declared settings, so
  the support report counts them as neither mapped nor dropped and the Repairs
  card is withdrawn. No sensor, number, select or button entity is added,
  renamed or removed. The ANENJI 4.2KW 24V diagnostics download is committed
  as evidence; the earlier CLI analysis recorded a unit for its first twenty
  samples only, which is why the coverage guard never saw these.
- An enum sensor went unavailable the first time its collector reported a
  state no devcode registers. Home Assistant rejects an enum state outside
  the entity's option list, and the list was fixed when the entity was built,
  so one unfamiliar word took down the whole sensor - Operating Mode, a
  priority or the charger state - rather than showing that word. The list now
  carries a state first seen later, bounded so a reading misclassified as an
  enumeration cannot grow it without end (#66).
- A device could publish two entities with the same name. Several readings are
  defined twice on purpose, once per vendor spelling - `SOC` beside `State of
  Charge`, `Batt Current` beside `Battery Current`, `energyToday` beside
  `Energy Today` - and a collector that reports both resolved them to two
  separate sensors. Only the summary endpoint's pair was guarded, and only
  there. A device now gets one entity per name, keeping the reading that
  arrives first, which is the measured one rather than a summary field the
  vendor may never set (#58).
- Eight sensors that declare themselves diagnostic were published as ordinary
  sensors: Rated Current, Rated Frequency, Rated Voltage, Rated Apparent
  Power, Battery Rated Voltage, Grid Rated Current, Grid Rated Voltage and
  Grid Reconnect Waiting Time. `SENSOR_TYPES` declared the category and the
  sensor platform read a second, shorter list instead, which also named a
  sensor that does not exist. The declaration in `SENSOR_TYPES` is now the
  only one.
- A local setup error in the diagnostics download printed the address it
  failed to bind, so a reporter's LAN address reached a public attachment
  while the same address was described rather than printed everywhere else in
  the file. Addresses in those messages now get the same subnet description,
  and the errno and port are kept (#66).

### Upgrade notes: corrected energy values and existing statistics
- If your energy sensors were reading a thousand times too high - devcode 2449
  is the confirmed case - they now report the real figure, keeping their entity
  ids, units and history. The inflated readings already recorded stay in
  long-term statistics and will show as one enormous spike on the energy
  dashboard. Remove them under **Developer tools > Statistics**, which lists
  the affected entities and offers to adjust or delete the recorded sums; the
  readings taken after the update are correct and unaffected.

### Upgrade notes: a duplicated sensor name stops being published
- If a device of yours already shows two entities with one name, the one fed by
  the summary field stops being published and will show as unavailable until you
  delete it. It is the one that was reading a field the vendor leaves unset,
  typically 0, and the measured reading is kept.
- Which of the two holds the plain entity id depends on which existed when the
  pair was first created. Normally that is the measured reading, so it keeps its
  entity id and its history and nothing needs doing. If your device reported
  only the summary field at the time - the 0 kWh case - then the surviving
  entity is the one Home Assistant suffixed `_2`, and dashboard cards, the
  energy dashboard and automations pointing at the unsuffixed id need
  repointing at it.

### Upgrade notes: local telemetry that was being discarded starts publishing
- On a hybrid installation whose collector answers on an RS485 address the cloud
  does not record for it, local readings were collected and dropped. Those
  devices start publishing local values where they were publishing cloud values,
  and `Data Source` changes from `Cloud` to `Local`. That is what `prefer_local`
  was asked for, and no entity is added, renamed or removed.
- Local and cloud can disagree slightly about a cumulative counter, because they
  are read at different intervals. Energy Total is held at its high mark across
  a source switch rather than walking backwards, so the energy dashboard is not
  affected.
- An installation whose addresses already agree is untouched: pairing by serial
  and by equal address is unchanged and still tried first. If you set **Inverter
  address** by hand to work around this, leave it - it keeps working, and you can
  return it to `0` once you are on this release.

### Upgrade notes: eight rating sensors move into Diagnostics
- Rated Current, Rated Frequency, Rated Voltage, Rated Apparent Power, Battery
  Rated Voltage, Grid Rated Current, Grid Rated Voltage and Grid Reconnect
  Waiting Time move into the **Diagnostic** section of the device page, which
  is where they always said they belonged. Rated Power was already there.
- Nothing is renamed or removed. Entity ids, states, units and history are
  unchanged, and automations, scripts and dashboard cards that reference them
  keep working. The only visible effect is where the entities appear on the
  device page, and that Home Assistant leaves a diagnostic entity out of the
  cards it generates for you.

## [2.7.0] - 2026-11-09

This stable release includes all changes since 2.6.0, including everything
shipped in 2.7.0-rc.1 and 2.7.0-rc.2.

### Added
- A devcode profile can name the reading that carries a control's value, for a
  collector that answers a control's own name with a live measurement instead.
  Devcode 2376 reports the measured output voltage for its Output Voltage
  control, whose setpoint is a reading of its own, so that control is now
  filled from telemetry rather than left unread and re-read live on every
  cloud revision (#61).
- Devcode 2477's inverter is confirmed as the Novopal NP35PEU24 from its
  nameplate, matching the ratings the collector reports (#61, thanks to
  @yurkila for the photograph).
- Devcode 2477 now maps the rest of what its collector reports. Its eight
  nameplate ratings become diagnostic sensors, the battery, PV, mains and load
  status texts become sensors, and the twenty-four setpoints it returns among
  the telemetry are declared settings rather than counted as readings that
  reach no entity: 34 of its 64 readings resolve now against 22 before, and
  none of the remaining 30 carries a unit, so the support card no longer tells
  the owner that nineteen readings are missing when none are (#61, thanks to
  @yurkila for the diagnostics download). The download is committed under
  `docs/evidence/devcodes/`.
- Device support for devcode 684, a single-phase grid-connected PV inverter
  reported through ShineMonitor and sold as the Panther Solar PES-3000TL-SS. It adds both string
  voltages and currents, grid voltage and current, the daily and lifetime
  energy counters, the radiator, inductor and enclosure temperatures, the
  nameplate power and voltage ratings and the work mode: 22 of its 39 readings
  resolve now against 8 before, and none of the remaining 17 carries a unit
  (#62, thanks to @sabiwa for the diagnostics download). The download is
  committed under `docs/evidence/devcodes/`.
- Home Assistant now says whether an inverter is fully supported. A **Repairs**
  card names a devcode that has no profile, or one whose profile leaves readings
  unmapped, with how many readings reach no entity and a link to the support
  guide. One card per devcode, raised after a successful cloud refresh and
  withdrawn when it stops applying. The partial case is the one that mattered:
  devcode 6514 shipped mapping SOC alone and dropped 58 of its 76 readings for
  eight months without a single warning (#35, #56, #60).
- The maintainer tooling and its regression guard accept a diagnostics download
  as evidence for a devcode, not only a CLI analysis. Because a download records
  a unit for every reading where a CLI analysis records one for the sampled
  readings only, committing one guards more of a devcode (#60).
- Cloud-backed time entities for the four secondary-priority schedule boundaries
  on devcode 6515, whose field ids differ from 6544's and whose values the
  committed analysis shows reading as `HH:MM`, plus a calendar-validated text
  control for its clock once a reported read showed the same 19-character
  `YYYY-MM-DD HH:MM:SS` string as 6544's (#57). Each devcode profile now
  declares its own temporal fields in `TEMPORAL_CONTROLS`, so adding the next
  one is a profile change rather than an integration change.
- Cloud-backed time entities for the four secondary-priority schedule boundaries
  on devcode 6544, plus a calendar-validated text control for its timezone-free
  inverter clock. Matching obsolete number entities are disabled, not deleted.
  Representative schedule and calendar-string cloud writes have independent
  hardware readback on the tested model; no clock timezone is assumed
  (thanks to @jay0x for investigation and testing).
- Device support for devcodes 4743 and 632, both grid-connected PV inverters
  reported through ShineMonitor. Between them this adds per-string PV voltage,
  current and power for three strings, DC bus voltages, AC grid voltage,
  current, frequency and power, output apparent and reactive power, power
  factor, an external meter reading, inverter status, grid reconnect waiting
  time and operating time (#58, thanks to @shanidks for both CLI analyses).
  Both redacted analyses are committed under `docs/evidence/devcodes/`.
- Dual-MPPT PV readings over local PI30 for Axpert MAX inverters, through the
  read-only `QPIGS2` inquiry: PV2 current, voltage and charging power, the
  per-string powers under the existing `PV1 Charger Power` and
  `PV2 Charger Power` names, and their sum as Total PV Power. The inquiry is
  optional and bounded: an explicit refusal disables it for that inverter, and
  silence backs off to one probe every twelfth cycle. A failed round withdraws
  the per-string powers instead of leaving a stale local sum, so hybrid mode
  falls back to the cloud values. Confirmed on an Axpert MAX 7200 reporting
  1088 W and 1881 W across its two strings (#59, thanks to @gander88 for the
  implementation and the hardware evidence).
- Devcode 6515 lists the Maxsky EM11000 11kW 48V, reported with an Eybond WiFi
  datalogger on firmware 3.6.6.6, beside the ANENJI ANJ-HHS-11KW-48V-WIFI it
  was added for (#57, thanks to @ballhtml for the model and collector details).
  Their redacted CLI analysis is committed under `docs/evidence/devcodes/`, so
  the devcode is guarded for the first time: 34 of its 79 titles resolve to
  sensors and none of the remaining 45 carries a unit. Its observed values,
  including the Mains Mode operating mode and the vendor's two misspelled
  temperature titles, now have tests.
- A devcode can name a control field through `control_field_mappings`, which
  the registry accepted but no profile used. Renaming a control changes its
  entity identity, so the existing registry entry is carried over rather than
  stranded beside a second entity.

### Changed
- The support report says how many readings each exclusion accounts for, and
  counts the unresolved rows, so `resolved + unresolved == total` exactly even
  where a collector repeats a title. Three classes of row are left out of the
  total - nothing, entity attributes and declared settings - and the card's
  "maps N of M readings" was no longer arithmetic a reader could check.
- Reporting hardware is one command. `dessmonitor_cli.py report --username YOU`
  signs in, enumerates the account, writes one redacted analysis per device and
  prints what each one covers, in place of five commands and picking the right
  serial number out of two listings. The coverage line answers "is my device
  fully supported" on the reporter's own machine, and names any reading that
  carries a unit and reaches nothing. GitHub issue forms now ask for the
  devcode, model, collector firmware, version and platform up front, which is
  what every device-support thread has had to establish by hand.
- One spelling and one vocabulary throughout: the collector vendor is Eybond,
  which the code spelled `EyeBond` in 55 places against the company's own 6.
  Each devcode profile now names Eybond as the manufacturer of the collector it
  describes, where 13 of 18 named the DessMonitor portal instead, and the
  README records that both platforms are Eybond products: `dessmonitor.com` is
  their SmartESS platform and `shinemonitor.com` their SmartClient platform.
  Entity names, entity ids and the integration domain are unchanged.
- The HACS listing and the integration are named `DessMonitor / ShineMonitor
  (Local & Cloud)`, and the README leads with local monitoring. Local mode has
  been here since 2.3.0 and was invisible to anyone searching HACS or GitHub
  for a local option. The integration domain, entity ids and entity names are
  unchanged; only the displayed title changes.
- The README names the other portals Eybond runs, SmartLamp and SmartValue,
  and states plainly that setup reaches only DessMonitor and ShineMonitor, so
  an account held on another portal cannot be configured.

### Fixed
- A text or enum sensor appears in the logbook and draws a state timeline.
  Home Assistant decides a sensor is a continuous measurement by testing
  whether the `unit_of_measurement` attribute is present rather than whether
  it holds anything, and these sensors published an empty one, so Data Source,
  Operating mode, the priorities and the status readings were skipped by the
  logbook, filtered out of the query behind the historical view, and drew an
  empty numeric chart where a timeline belongs. They now publish no unit at
  all. Power Factor is the one unitless reading that really is continuous and
  says so with its state class, so nothing starts logging a value per refresh
  (#53).
- A control the hardware moves on its own is followed closely, while a setting
  nobody touches is read less and less. The inverter in #53 negotiates Max
  Charging Current with the battery BMS, which changed it four times in one
  evening, against forty settings on the same device that change perhaps twice
  a year. Each field now earns its own interval: a read that finds a new value
  drops it to one cloud refresh, a read that finds the same value doubles it
  up to a day, and a round still reads at most two fields however many a
  device has (#53).
- A setting changed in the vendor app, or on the inverter's own panel, is
  picked up instead of staying as Home Assistant first read it. A control
  value only ever reached the cache once: the retry rounds read the fields
  with no value, and ordinary telemetry refreshes only those a collector
  repeats among its readings, so every other setting was frozen for the life
  of the config entry. The account in #53 showed Back To Grid Voltage at 46 V
  against the vendor app's 48, and Max Charging Current at 40 A against 100.
  A read reaches the inverter live over the same single-transaction collector
  link local mode uses, so the rotation is deliberately slow: the two
  longest-unread settings per cloud refresh, never a field read inside the
  last half hour, never one ordinary telemetry already carries, never one
  Home Assistant has just written, and never a device whose payload this
  cycle retained. A read that fails or answers outside the control's options
  leaves the value the entity is showing alone (#53).
- A Repairs card no longer counts a reading the hardware behind the collector
  never fills among the readings that are missing. Devcode 4743 reports the S
  and T phases of a unit whose own `InverterType` reads `Single-phase
  Grid-Connected Inverter`, and a per-string PV power it leaves at 0 while the
  string produces 1552 W. Every reading in a diagnostics download carries its
  unit, so all sixteen counted as readings that reached no entity, and the
  owner was told sixteen readings were missing while every sensor he looked at
  worked. A profile now declares them in `ABSENT_READINGS` with what was
  measured, the Repairs evaluation, the diagnostics download, the coverage
  guard and `tools/analysis_coverage.py` all read that one declaration, and a
  title nobody has looked at still raises the card it should (#58).
- A cumulative counter can no longer step backwards when its source changes in
  hybrid mode. The local driver reads the lifetime counter once a minute and
  the cloud reports its own every five, so whichever is publishing can be
  behind the other, and Home Assistant reads a decrease on a
  `total_increasing` sensor as a meter reset. The reporter in #53 saw Energy
  Total step from 10113.896 to 10113.801 kWh and Home Assistant log the entity
  for it. The counter now holds the higher of the two figures, and that figure
  is the one a source reported rather than a synthesised value; a drop of more
  than a tenth is a genuine reset - midnight on a daily counter, or replaced
  hardware - and is published as reported (#53).
- A control the platform answers with a value none of that control's own
  options offers is reported as what was read instead of as never read. The
  answer was discarded, so the field looked as though no read had reached it:
  the log counted the round as a success, the diagnostics download said
  "Not read", and the field was re-read on every cloud revision for the whole
  retry budget. It is now recorded, excluded from the retry set because the
  option list is fixed and the question has been answered, and named in the
  download with the value the platform gave. One account in #53 spent three
  rounds per device on exactly this (#53, #61).
- A Repairs card is withdrawn after a config-entry reload. The coordinator
  only deleted cards it had raised itself, and a reload builds a new one with
  an empty record while the cards the previous instance raised are still
  registered, so a devcode an update had since taught the integration to map
  fully kept a card saying it was not supported (#53, #60).
- A single unanswered PI18/P17 status query no longer makes local mode report
  that the inverter is unsupported. Discovery identified the inverter, parsing
  its protocol version, serial, firmware and ratings, and was then discarded
  because the status query that follows timed out once. On the hardware in #53
  that spent the remaining two drivers' timeouts - 115 seconds with no local
  telemetry - and logged "no supported read-only local protocol was identified
  (p17: success=9, timeout=1, ...)", which reads as missing device support and
  is what the issue was first reported as. A timeout says nothing about which
  protocol a collector speaks, so an identified inverter is kept and the
  coordinator reports a status-only failure as what it is; a status query the
  inverter refuses still rejects the driver (#53).
- The diagnostics download says whether a control without a value is still
  being read for or was given up on, with how many rounds recovered nothing,
  how many are allowed and whether the last round went unanswered. An unknown
  control looked identical either way, which is the first question behind one
  that never recovers (#61).
- The diagnostics download says what each local transport saw: the devices it
  reports, their RS485 address, whether that address was verified and which
  driver answered. The hybrid overlay matches a local device to a cloud one by
  serial, or by collector and address together, and a device that matches
  nothing keeps cloud telemetry in silence - the file showed only that a
  transport was connected, so the mismatch could not be found in it (#61).
- A control whose value the vendor reports in a spelling it does not offer no
  longer reads unknown. Devcode 2376 answers 60.0 for an Output Frequency
  whose options are keyed "50.00" and "60.00", and the string comparison never
  matched, so the select showed no value and the field was read again on every
  cloud revision - each one a live request over the collector's
  single-transaction link. Values are now compared as numbers as well, and the
  vendor's own key is what a write still sends (#61).
- The diagnostics download no longer reports a control value that the matching
  entity rejects. It took any reading whose title matched a control's name as
  that control's value without checking it against the control's options, so a
  file could present a live 229.8 V as an Output Voltage setting offering 220,
  230 and 240 while Home Assistant showed none (#61).
- A serial number or other identity reading is no longer counted among the
  readings that reach no entity. A fully mapped devcode 2376 collector reported
  three (#61).
- A device's own diagnostics download printed its serial number, its collector
  product number and the owner's alias, while the integration-wide download
  replaced all three with the `sha256:` correlation form and both the support
  guide and the Repairs card promised the file carried no identifiers. Home
  Assistant offers that button on every device page, so a reporter who used it
  disclosed what the other file protects (#53). Both downloads now hash the
  three, and two downloads of one device still carry the same hash.
- The diagnostics download published any configuration key nobody had
  classified, which is how a reporter's collector and listen addresses reached
  a public issue. The classification is now an allowlist: a key that is not
  listed is redacted, adding a `CONF_*` constant fails the test suite until its
  disclosure is decided, and a second test sets every known key to a sentinel
  and asserts none of them reaches the file.
- A control read that the integration expects to fail, retries on a bounded
  budget and reports itself was also logged at error level by the API layer, on
  every attempt. One account collected twenty red log entries in an hour -
  `queryDeviceCtrlValue: ERR_TIMEOUT` and `ERR_SYSTEM_EXCEPTION` - for a
  condition being handled as designed (#61). Those attempts are debug now, and
  the line that says a device's controls were given up on is a warning rather
  than info, so the outcome stays visible while the attempts do not. Failures
  on every other request are unchanged.
- The support card counted a devcode's own settings as readings that reach no
  entity. Devcode 2452 returns the inverter's setpoints in the same call as the
  telemetry - the battery recharge, bulk and float voltages, the
  back-to-discharge voltage, the second output's schedule - and five of them
  are the values of controls the account already publishes as number and select
  entities. All of them carry a unit, so a fresh install was told that fourteen
  readings were missing while none were (#53). A profile now declares such
  titles in `SETTING_READINGS`, and they count as neither mapped nor dropped.
  Its six nameplate ratings do become diagnostic sensors: rated power, apparent
  power, current and frequency, the battery rated voltage and the grid rated
  current. The download for that devcode is committed under
  `docs/evidence/devcodes/` (thanks to @DastardlyBaker for it).
- The diagnostics download carried the LAN addresses local mode is configured
  with: the collector's address and the address Home Assistant listens on, in
  the file the support guide tells people to attach to a public issue (#53).
  Both are now described rather than disclosed - address family, whether the
  address is private or public, and a per-download subnet number - which keeps
  the one fact a local-mode thread turns on, whether the two share a subnet.
- Local telemetry published the lifetime energy counter a thousand times too
  high on PI18 and P17 inverters. The `ET` query answers in watt-hours and the
  sensor is kWh, so Energy Total read 10,104,399 kWh on the inverter in #53,
  whose own cloud account reported 10,104.399 kWh at the same moment. In hybrid
  mode the overlay puts that figure on the entity that feeds the energy
  dashboard. Cloud-only setups were never affected.
- A device the cloud reports no control template for was asked for its control
  field list once per refresh for as long as the entry stayed loaded, each
  attempt logging a warning. A grid-tie collector has no template at all and
  answers `ERR_NO_RECORD` every time (#62). An empty field list is now cached
  as the answer it is, and repeated refusals are retired after twelve
  revisions with one warning at the start and one at the end; reloading the
  entry starts a new budget.
- The maintainer tooling rejected every diagnostics download a reporter
  actually attaches. Home Assistant writes the report a diagnostics hook
  returns under a `data` key, beside the host metadata it adds itself, and
  `tools/analysis_coverage.py` only understood the unwrapped shape, so it
  answered "not a devcode analysis or support report" for the file the support
  guide asks for (#62).
- The support card and the diagnostics report counted readings two different
  ways in the same sentence: readings that reach an entity were counted as
  distinct entities while the total counted raw readings, so a collector that
  reports one title twice - devcode 2376 repeats two - read as if readings
  were being dropped when none were. Both are now reading counts, a reading
  published as an entity attribute is not counted among readings that could
  reach an entity, and the number of distinct entities is reported separately
  as `sensors`. Support classification is unchanged (#60).
- A control whose value read timed out stayed unknown until the entry was
  reloaded. Reads were retired after three fruitless rounds whether the API
  had answered or not, so a field that reads intermittently was treated like
  one the hardware does not carry. A round the API never answered now keeps a
  longer, still bounded budget, and only a round it answered with nothing
  counts against the short one (#60).
- One stalled control read could leave every control on the account
  unavailable for minutes after a restart. The API answers one field per
  request, so a device with dozens of fields spent the full request timeout on
  each stalled one and outlived Home Assistant's startup window. A round of
  reads now has its own deadline, and what it abandons is retried on a later
  refresh (#60).
- Device diagnostics reported "Not Set" for controls Home Assistant was
  displaying a value for. Most control fields never appear in the telemetry
  payload, and the formatter looked nowhere else, so a download could report
  36 of 40 controls as having no value while the entities held one. It now
  reports what was read, from the same cache the entities use, and says "Not
  read" where nothing has been (#60).
- "Download diagnostics" on a device page returned a 500 error on every device
  that has a control with selectable options, which is every supported inverter.
  The API client returns a control's options as a mapping of option key to
  label, and the diagnostics formatter read them as a list of records, so
  building the file raised `TypeError: string indices must be integers`. The
  same fault emptied the control fields and parameters out of the hub report,
  where it was recorded as a control read failure rather than raised (#60).
- "Download diagnostics" on the integration card produced an error instead of a
  file. Only the per-device hook existed, so Home Assistant's request for a
  config-entry report failed before it reached the integration. The hub now
  returns one file covering every device on the account: the mode the entry
  runs in, the coordinator and local transport state, and for each device
  whether its devcode is `supported`, `partial` or `unsupported`, how many of
  its readings reach an entity, and the name and unit of every reading that
  reaches none. Serial numbers, aliases and collector product numbers appear
  only as `sha256:` correlation hashes, and the username, password, company key
  and token are redacted (#60).
- In hybrid mode a reading that the cloud and the local driver spell with
  different capitalisation went unknown for as long as local telemetry flowed.
  Devcode 2452 reports `Grid frequency` while the PI18 profile emits
  `Grid Frequency`; the overlay matched the two and kept the local point, title
  included, but the entity matched its raw source titles exactly, so it stopped
  finding its own value. The reporter's debug log carried 352 of
  `No matching data point found for sensor ..._grid_frequency`, and their
  history showed the sensor reading only while the device had fallen back to
  cloud (#53). The entity now matches titles the way everything else in the
  integration does, trimmed, whitespace-collapsed and case-insensitive. Grid
  Frequency and Output Frequency are the two readings that were affected, and
  the duplicate `SENSOR_TYPES` entries that made one reading two keys are gone,
  with a test that fails if another pair appears. Entity ids and names are
  unchanged: both spellings always produced the same ones.
- A setting whose value is a clock is no longer published as a number entity on
  any devcode. The API gives these fields no range hint, so Home Assistant
  published them with its default 0-100 range and a write sent `50` into a
  schedule field, which the API accepts without an error. Devcodes that declare
  such a field get a `time` or `text` entity; elsewhere the control is not
  published, and one whose value arrives later reports
  `value_status: unsupported_format` and refuses the write.
- The contributor CLI recorded a schedule boundary as a priority code: a title
  such as `Secondary Output Priority Start Time` put its clock value in the
  observed output priorities, and `generate_devcode_template` wrote that clock
  into the generated `OUTPUT_PRIORITY_MAPPING` for the next devcode author. It
  also recorded any setting whose text contains a unit letter, such as the
  `APL` input mode, as a reading carrying amperes. A value is now taken as a
  reading only when it is a number followed by a unit (#57).
- Devcode 6514 labels the `CSO` charger source priority as `Solar First`.
  2.6.0 left it showing the raw code, because no evidence named it and a wrong
  charge-source label is worse than an unlabelled one; the reporter's inverter
  manual settles it as solar-priority charging with utility only when solar is
  unavailable (#56, thanks to @olegvsh for the manual).
- Devcode 4743 reports its energy counters as `PV power generation today` and
  `Total photovoltaic power generation`, and devcode 632 reports its lifetime
  total as `energy_total`. None of the three resolved to a sensor, so both
  inverters showed 0.00 kWh while their app showed the real figures (#58).
- Devcode 4743's `Total PV power` is published in watts. The raw title resolves
  by friendly name onto the kilowatt `Total PV Power` sensor, so a 1552 W
  reading would have been shown as 1552 kW.
- Control field names are trimmed and their internal whitespace collapsed
  before they reach an entity. Devcode 6515 reports `" Inverter Time"` with a
  leading space, which published an entity with a doubled space in its name and
  a doubled underscore in its id (#57).
- Devcode 6515 names its equalization charge time, which the collector reports
  under the internal identifier `bat_eq_time` (#57).
- A control field the API sends without a name or an id is skipped and logged
  instead of becoming an entity named after its device alone.
- A local query that times out no longer takes the queries behind it with it.
  The timeout frees this side only: the collector goes on waiting for the
  inverter and answers 8 to 11 seconds after the request on the PI18 hardware
  measured in #53, against a 3 second request timeout, over a link that
  carries one transaction at a time. The next query is now held back until the
  abandoned reply lands, and only once that collector has been seen to answer
  late, so a collector that is simply gone still fails fast. In the reported
  log only 4 of 156 discovery queries went out on an idle link; all 4 were
  answered, while the rest reached 41 to 57 percent, and identifying a
  protocol that then polled flawlessly took six and a half minutes and five
  attempts (#53, thanks to @DastardlyBaker for the debug log and to @ballhtml
  for the latency breakdown).
- A failed discovery reports every outcome each driver's queries produced,
  with counts, instead of one reason that a single stray answer could
  misrepresent. A collector that timed out 19 times and returned one malformed
  frame was described as `smg_modbus: invalid_response; p17: timeout; pi30:
  invalid_response`, which reads as missing device support (#53).
- A reading whose value is free-form text, such as the grid-tie inverter status
  on devcode 632, reaches Home Assistant as text instead of being dropped by
  numeric coercion.
- The plant summary no longer publishes a second entity with the same name as
  a reading the device already reports. `energyToday` and `Energy Today` are
  separate sensor keys that both appear as "Energy Today", so a devcode mapping
  its own counter onto one of them left two entities with one name, and on an
  account where the vendor leaves the summary field unset the duplicate read
  0 kWh. The summary merge now compares the entity name a reading publishes,
  not the raw title (#58, thanks to @shanidks for spotting the duplicates).
- Devcode 4743 no longer publishes per-string PV power. The collector reports
  `PV1 power`, `PV2 power` and `PV3 power` as 0 while the string is producing:
  the committed analysis shows 220.5 V and 7.3 A on string 1 against a 1552 W
  total, and live hardware showed 265 V and 1.6 A against 424 W of export, both
  with a per-string power of 0. `Total PV power` carries the real figure (#58).

### Upgrade notes: local total energy on PI18 and P17
- Energy Total now reads a thousand times lower on local and hybrid setups with
  a PI18 or P17 inverter, because the old value was a thousand times too high.
  The corrected reading is the right one, and it matches what the vendor cloud
  and the inverter's own display report.
- Home Assistant keeps the inflated figure in long-term statistics, and reads
  the drop as a meter reset, so the energy dashboard will show one historical
  spike. Open **Developer tools > Statistics**, find the Energy Total sensor,
  and use the fix offered for the drop, or delete its statistics and let them
  rebuild. Nothing needs doing if the entity is not on your energy dashboard.

### Upgrade notes: devcode 6544 time and clock controls
- Four schedule controls move from `number` to `time`, and Inverter Date moves
  from `number` to `text`. Update dashboard and automation entity references and
  use `time.set_value` / `text.set_value` instead of `number.set_value`.
- Old number registry/history entries are retained. Migration records its decision
  per old entity so user disables and later re-enables survive reload/restart.
  Both historical Inverter Date IDs are handled: the original double-underscore
  suffix and the normalized single-underscore suffix introduced by #57.
  A re-enabled legacy number is retained in the registry but is not implemented
  by the new numeric platform. Rollback requires explicitly re-enabling the old
  numbers; it does not automatically restore old UI references or disabled flags.

## [2.7.0-rc.2] - 2026-11-05

Second release candidate for 2.7.0. See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.7.0-rc.2/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**Testing focus:** three things that change what you see. Local and hybrid
setups with a PI18 or P17 inverter get a corrected Energy Total, a thousand
times lower than before, and the upgrade note below says what to do about the
spike it leaves in the energy dashboard. Controls that read unknown may now
show a value, on any devcode whose platform reports a setting in a spelling it
does not itself offer. And devcodes 684 and 2477 gain most of their readings,
so an owner of either confirming that the new sensors look right would settle
what one diagnostics file each currently rests on. Everything in rc.1 still
applies: the 6544 and 6515 entity moves are in this candidate too.

### Added

- A devcode profile can name the reading that carries a control's value, for a
  collector that answers a control's own name with a live measurement instead.
  Devcode 2376 reports the measured output voltage for its Output Voltage
  control, whose setpoint is a reading of its own, so that control is now
  filled from telemetry rather than left unread and re-read live on every
  cloud revision (#61).
- Devcode 2477's inverter is confirmed as the Novopal NP35PEU24 from its
  nameplate, matching the ratings the collector reports (#61, thanks to
  @yurkila for the photograph).
- Devcode 2477 now maps the rest of what its collector reports. Its eight
  nameplate ratings become diagnostic sensors, the battery, PV, mains and load
  status texts become sensors, and the twenty-four setpoints it returns among
  the telemetry are declared settings rather than counted as readings that
  reach no entity: 34 of its 64 readings resolve now against 22 before, and
  none of the remaining 30 carries a unit, so the support card no longer tells
  the owner that nineteen readings are missing when none are (#61, thanks to
  @yurkila for the diagnostics download). The download is committed under
  `docs/evidence/devcodes/`.
- Device support for devcode 684, a single-phase grid-connected PV inverter
  reported through ShineMonitor and sold as Panther Solar. It adds both string
  voltages and currents, grid voltage and current, the daily and lifetime
  energy counters, the radiator, inductor and enclosure temperatures, the
  nameplate power and voltage ratings and the work mode: 22 of its 39 readings
  resolve now against 8 before, and none of the remaining 17 carries a unit
  (#62, thanks to @sabiwa for the diagnostics download). The download is
  committed under `docs/evidence/devcodes/`.

### Changed

- The support report says how many readings each exclusion accounts for, and
  counts the unresolved rows, so `resolved + unresolved == total` exactly even
  where a collector repeats a title. Three classes of row are left out of the
  total - nothing, entity attributes and declared settings - and the card's
  "maps N of M readings" was no longer arithmetic a reader could check.

### Fixed

- A control whose value the vendor reports in a spelling it does not offer no
  longer reads unknown. Devcode 2376 answers 60.0 for an Output Frequency
  whose options are keyed "50.00" and "60.00", and the string comparison never
  matched, so the select showed no value and the field was read again on every
  cloud revision - each one a live request over the collector's
  single-transaction link. Values are now compared as numbers as well, and the
  vendor's own key is what a write still sends (#61).
- The diagnostics download no longer reports a control value that the matching
  entity rejects. It took any reading whose title matched a control's name as
  that control's value without checking it against the control's options, so a
  file could present a live 229.8 V as an Output Voltage setting offering 220,
  230 and 240 while Home Assistant showed none (#61).
- A serial number or other identity reading is no longer counted among the
  readings that reach no entity. A fully mapped devcode 2376 collector reported
  three (#61).
- A device's own diagnostics download printed its serial number, its collector
  product number and the owner's alias, while the integration-wide download
  replaced all three with the `sha256:` correlation form and both the support
  guide and the Repairs card promised the file carried no identifiers. Home
  Assistant offers that button on every device page, so a reporter who used it
  disclosed what the other file protects (#53). Both downloads now hash the
  three, and two downloads of one device still carry the same hash.
- The diagnostics download published any configuration key nobody had
  classified, which is how a reporter's collector and listen addresses reached
  a public issue. The classification is now an allowlist: a key that is not
  listed is redacted, adding a `CONF_*` constant fails the test suite until its
  disclosure is decided, and a second test sets every known key to a sentinel
  and asserts none of them reaches the file.
- A control read that the integration expects to fail, retries on a bounded
  budget and reports itself was also logged at error level by the API layer, on
  every attempt. One account collected twenty red log entries in an hour -
  `queryDeviceCtrlValue: ERR_TIMEOUT` and `ERR_SYSTEM_EXCEPTION` - for a
  condition being handled as designed (#61). Those attempts are debug now, and
  the line that says a device's controls were given up on is a warning rather
  than info, so the outcome stays visible while the attempts do not. Failures
  on every other request are unchanged.
- The support card counted a devcode's own settings as readings that reach no
  entity. Devcode 2452 returns the inverter's setpoints in the same call as the
  telemetry - the battery recharge, bulk and float voltages, the
  back-to-discharge voltage, the second output's schedule - and five of them
  are the values of controls the account already publishes as number and select
  entities. All of them carry a unit, so a fresh install was told that fourteen
  readings were missing while none were (#53). A profile now declares such
  titles in `SETTING_READINGS`, and they count as neither mapped nor dropped.
  Its six nameplate ratings do become diagnostic sensors: rated power, apparent
  power, current and frequency, the battery rated voltage and the grid rated
  current. The download for that devcode is committed under
  `docs/evidence/devcodes/` (thanks to @DastardlyBaker for it).
- The diagnostics download carried the LAN addresses local mode is configured
  with: the collector's address and the address Home Assistant listens on, in
  the file the support guide tells people to attach to a public issue (#53).
  Both are now described rather than disclosed - address family, whether the
  address is private or public, and a per-download subnet number - which keeps
  the one fact a local-mode thread turns on, whether the two share a subnet.
- Local telemetry published the lifetime energy counter a thousand times too
  high on PI18 and P17 inverters. The `ET` query answers in watt-hours and the
  sensor is kWh, so Energy Total read 10,104,399 kWh on the inverter in #53,
  whose own cloud account reported 10,104.399 kWh at the same moment. In hybrid
  mode the overlay puts that figure on the entity that feeds the energy
  dashboard. Cloud-only setups were never affected.
- A device the cloud reports no control template for was asked for its control
  field list once per refresh for as long as the entry stayed loaded, each
  attempt logging a warning. A grid-tie collector has no template at all and
  answers `ERR_NO_RECORD` every time (#62). An empty field list is now cached
  as the answer it is, and repeated refusals are retired after twelve
  revisions with one warning at the start and one at the end; reloading the
  entry starts a new budget.
- The maintainer tooling rejected every diagnostics download a reporter
  actually attaches. Home Assistant writes the report a diagnostics hook
  returns under a `data` key, beside the host metadata it adds itself, and
  `tools/analysis_coverage.py` only understood the unwrapped shape, so it
  answered "not a devcode analysis or support report" for the file the support
  guide asks for (#62).

### Upgrade notes: local total energy on PI18 and P17

- Energy Total now reads a thousand times lower on local and hybrid setups with
  a PI18 or P17 inverter, because the old value was a thousand times too high.
  The corrected reading is the right one, and it matches what the vendor cloud
  and the inverter's own display report.
- Home Assistant keeps the inflated figure in long-term statistics, and reads
  the drop as a meter reset, so the energy dashboard will show one historical
  spike. Open **Developer tools > Statistics**, find the Energy Total sensor,
  and use the fix offered for the drop, or delete its statistics and let them
  rebuild. Nothing needs doing if the entity is not on your energy dashboard.

## [2.7.0-rc.1] - 2026-11-04

First release candidate for 2.7.0. See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.7.0-rc.1/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**Testing focus:** devcodes 6544 and 6515 each move four schedule controls
from `number` to `time`, and their inverter clock from `number` to `text`.
If you reference any of those entities by id in a dashboard or automation,
update the reference after upgrading; the old entities are disabled, not
deleted, and carry your customizations over. Devcode 6515 also gains support
for the first time (Maxsky EM11000 and ANENJI ANJ-HHS-11KW-48V-WIFI); if you
run one, a report on whether its sensors and controls look right would help
confirm the single hardware report this candidate rests on. The new
**Repairs** card for a partially- or un-supported devcode is also new; a
report if it appears when it should not would help too.

### Added
- Home Assistant now says whether an inverter is fully supported. A **Repairs**
  card names a devcode that has no profile, or one whose profile leaves readings
  unmapped, with how many readings reach no entity and a link to the support
  guide. One card per devcode, raised after a successful cloud refresh and
  withdrawn when it stops applying. The partial case is the one that mattered:
  devcode 6514 shipped mapping SOC alone and dropped 58 of its 76 readings for
  eight months without a single warning (#35, #56, #60).
- The maintainer tooling and its regression guard accept a diagnostics download
  as evidence for a devcode, not only a CLI analysis. Because a download records
  a unit for every reading where a CLI analysis records one for the sampled
  readings only, committing one guards more of a devcode (#60).
- Cloud-backed time entities for the four secondary-priority schedule boundaries
  on devcode 6515, whose field ids differ from 6544's and whose values the
  committed analysis shows reading as `HH:MM`, plus a calendar-validated text
  control for its clock once a reported read showed the same 19-character
  `YYYY-MM-DD HH:MM:SS` string as 6544's (#57). Each devcode profile now
  declares its own temporal fields in `TEMPORAL_CONTROLS`, so adding the next
  one is a profile change rather than an integration change.
- Cloud-backed time entities for the four secondary-priority schedule boundaries
  on devcode 6544, plus a calendar-validated text control for its timezone-free
  inverter clock. Matching obsolete number entities are disabled, not deleted.
  Representative schedule and calendar-string cloud writes have independent
  hardware readback on the tested model; no clock timezone is assumed
  (thanks to @jay0x for investigation and testing).
- Device support for devcodes 4743 and 632, both grid-connected PV inverters
  reported through ShineMonitor. Between them this adds per-string PV voltage,
  current and power for three strings, DC bus voltages, AC grid voltage,
  current, frequency and power, output apparent and reactive power, power
  factor, an external meter reading, inverter status, grid reconnect waiting
  time and operating time (#58, thanks to @shanidks for both CLI analyses).
  Both redacted analyses are committed under `docs/evidence/devcodes/`.
- Dual-MPPT PV readings over local PI30 for Axpert MAX inverters, through the
  read-only `QPIGS2` inquiry: PV2 current, voltage and charging power, the
  per-string powers under the existing `PV1 Charger Power` and
  `PV2 Charger Power` names, and their sum as Total PV Power. The inquiry is
  optional and bounded: an explicit refusal disables it for that inverter, and
  silence backs off to one probe every twelfth cycle. A failed round withdraws
  the per-string powers instead of leaving a stale local sum, so hybrid mode
  falls back to the cloud values. Confirmed on an Axpert MAX 7200 reporting
  1088 W and 1881 W across its two strings (#59, thanks to @gander88 for the
  implementation and the hardware evidence).
- Devcode 6515 lists the Maxsky EM11000 11kW 48V, reported with an Eybond WiFi
  datalogger on firmware 3.6.6.6, beside the ANENJI ANJ-HHS-11KW-48V-WIFI it
  was added for (#57, thanks to @ballhtml for the model and collector details).
  Their redacted CLI analysis is committed under `docs/evidence/devcodes/`, so
  the devcode is guarded for the first time: 34 of its 79 titles resolve to
  sensors and none of the remaining 45 carries a unit. Its observed values,
  including the Mains Mode operating mode and the vendor's two misspelled
  temperature titles, now have tests.
- A devcode can name a control field through `control_field_mappings`, which
  the registry accepted but no profile used. Renaming a control changes its
  entity identity, so the existing registry entry is carried over rather than
  stranded beside a second entity.

### Changed
- Reporting hardware is one command. `dessmonitor_cli.py report --username YOU`
  signs in, enumerates the account, writes one redacted analysis per device and
  prints what each one covers, in place of five commands and picking the right
  serial number out of two listings. The coverage line answers "is my device
  fully supported" on the reporter's own machine, and names any reading that
  carries a unit and reaches nothing. GitHub issue forms now ask for the
  devcode, model, collector firmware, version and platform up front, which is
  what every device-support thread has had to establish by hand.
- One spelling and one vocabulary throughout: the collector vendor is Eybond,
  which the code spelled `EyeBond` in 55 places against the company's own 6.
  Each devcode profile now names Eybond as the manufacturer of the collector it
  describes, where 13 of 18 named the DessMonitor portal instead, and the
  README records that both platforms are Eybond products: `dessmonitor.com` is
  their SmartESS platform and `shinemonitor.com` their SmartClient platform.
  Entity names, entity ids and the integration domain are unchanged.
- The HACS listing and the integration are named `DessMonitor / ShineMonitor
  (Local & Cloud)`, and the README leads with local monitoring. Local mode has
  been here since 2.3.0 and was invisible to anyone searching HACS or GitHub
  for a local option. The integration domain, entity ids and entity names are
  unchanged; only the displayed title changes.
- The README names the other portals Eybond runs, SmartLamp and SmartValue,
  and states plainly that setup reaches only DessMonitor and ShineMonitor, so
  an account held on another portal cannot be configured.

### Fixed
- The support card and the diagnostics report counted readings two different
  ways in the same sentence: readings that reach an entity were counted as
  distinct entities while the total counted raw readings, so a collector that
  reports one title twice - devcode 2376 repeats two - read as if readings
  were being dropped when none were. Both are now reading counts, a reading
  published as an entity attribute is not counted among readings that could
  reach an entity, and the number of distinct entities is reported separately
  as `sensors`. Support classification is unchanged (#60).
- A control whose value read timed out stayed unknown until the entry was
  reloaded. Reads were retired after three fruitless rounds whether the API
  had answered or not, so a field that reads intermittently was treated like
  one the hardware does not carry. A round the API never answered now keeps a
  longer, still bounded budget, and only a round it answered with nothing
  counts against the short one (#60).
- One stalled control read could leave every control on the account
  unavailable for minutes after a restart. The API answers one field per
  request, so a device with dozens of fields spent the full request timeout on
  each stalled one and outlived Home Assistant's startup window. A round of
  reads now has its own deadline, and what it abandons is retried on a later
  refresh (#60).
- Device diagnostics reported "Not Set" for controls Home Assistant was
  displaying a value for. Most control fields never appear in the telemetry
  payload, and the formatter looked nowhere else, so a download could report
  36 of 40 controls as having no value while the entities held one. It now
  reports what was read, from the same cache the entities use, and says "Not
  read" where nothing has been (#60).
- "Download diagnostics" on a device page returned a 500 error on every device
  that has a control with selectable options, which is every supported inverter.
  The API client returns a control's options as a mapping of option key to
  label, and the diagnostics formatter read them as a list of records, so
  building the file raised `TypeError: string indices must be integers`. The
  same fault emptied the control fields and parameters out of the hub report,
  where it was recorded as a control read failure rather than raised (#60).
- "Download diagnostics" on the integration card produced an error instead of a
  file. Only the per-device hook existed, so Home Assistant's request for a
  config-entry report failed before it reached the integration. The hub now
  returns one file covering every device on the account: the mode the entry
  runs in, the coordinator and local transport state, and for each device
  whether its devcode is `supported`, `partial` or `unsupported`, how many of
  its readings reach an entity, and the name and unit of every reading that
  reaches none. Serial numbers, aliases and collector product numbers appear
  only as `sha256:` correlation hashes, and the username, password, company key
  and token are redacted (#60).
- In hybrid mode a reading that the cloud and the local driver spell with
  different capitalisation went unknown for as long as local telemetry flowed.
  Devcode 2452 reports `Grid frequency` while the PI18 profile emits
  `Grid Frequency`; the overlay matched the two and kept the local point, title
  included, but the entity matched its raw source titles exactly, so it stopped
  finding its own value. The reporter's debug log carried 352 of
  `No matching data point found for sensor ..._grid_frequency`, and their
  history showed the sensor reading only while the device had fallen back to
  cloud (#53). The entity now matches titles the way everything else in the
  integration does, trimmed, whitespace-collapsed and case-insensitive. Grid
  Frequency and Output Frequency are the two readings that were affected, and
  the duplicate `SENSOR_TYPES` entries that made one reading two keys are gone,
  with a test that fails if another pair appears. Entity ids and names are
  unchanged: both spellings always produced the same ones.
- A setting whose value is a clock is no longer published as a number entity on
  any devcode. The API gives these fields no range hint, so Home Assistant
  published them with its default 0-100 range and a write sent `50` into a
  schedule field, which the API accepts without an error. Devcodes that declare
  such a field get a `time` or `text` entity; elsewhere the control is not
  published, and one whose value arrives later reports
  `value_status: unsupported_format` and refuses the write.
- The contributor CLI recorded a schedule boundary as a priority code: a title
  such as `Secondary Output Priority Start Time` put its clock value in the
  observed output priorities, and `generate_devcode_template` wrote that clock
  into the generated `OUTPUT_PRIORITY_MAPPING` for the next devcode author. It
  also recorded any setting whose text contains a unit letter, such as the
  `APL` input mode, as a reading carrying amperes. A value is now taken as a
  reading only when it is a number followed by a unit (#57).
- Devcode 6514 labels the `CSO` charger source priority as `Solar First`.
  2.6.0 left it showing the raw code, because no evidence named it and a wrong
  charge-source label is worse than an unlabelled one; the reporter's inverter
  manual settles it as solar-priority charging with utility only when solar is
  unavailable (#56, thanks to @olegvsh for the manual).
- Devcode 4743 reports its energy counters as `PV power generation today` and
  `Total photovoltaic power generation`, and devcode 632 reports its lifetime
  total as `energy_total`. None of the three resolved to a sensor, so both
  inverters showed 0.00 kWh while their app showed the real figures (#58).
- Devcode 4743's `Total PV power` is published in watts. The raw title resolves
  by friendly name onto the kilowatt `Total PV Power` sensor, so a 1552 W
  reading would have been shown as 1552 kW.
- Control field names are trimmed and their internal whitespace collapsed
  before they reach an entity. Devcode 6515 reports `" Inverter Time"` with a
  leading space, which published an entity with a doubled space in its name and
  a doubled underscore in its id (#57).
- Devcode 6515 names its equalization charge time, which the collector reports
  under the internal identifier `bat_eq_time` (#57).
- A control field the API sends without a name or an id is skipped and logged
  instead of becoming an entity named after its device alone.
- A local query that times out no longer takes the queries behind it with it.
  The timeout frees this side only: the collector goes on waiting for the
  inverter and answers 8 to 11 seconds after the request on the PI18 hardware
  measured in #53, against a 3 second request timeout, over a link that
  carries one transaction at a time. The next query is now held back until the
  abandoned reply lands, and only once that collector has been seen to answer
  late, so a collector that is simply gone still fails fast. In the reported
  log only 4 of 156 discovery queries went out on an idle link; all 4 were
  answered, while the rest reached 41 to 57 percent, and identifying a
  protocol that then polled flawlessly took six and a half minutes and five
  attempts (#53, thanks to @DastardlyBaker for the debug log and to @ballhtml
  for the latency breakdown).
- A failed discovery reports every outcome each driver's queries produced,
  with counts, instead of one reason that a single stray answer could
  misrepresent. A collector that timed out 19 times and returned one malformed
  frame was described as `smg_modbus: invalid_response; p17: timeout; pi30:
  invalid_response`, which reads as missing device support (#53).
- A reading whose value is free-form text, such as the grid-tie inverter status
  on devcode 632, reaches Home Assistant as text instead of being dropped by
  numeric coercion.
- The plant summary no longer publishes a second entity with the same name as
  a reading the device already reports. `energyToday` and `Energy Today` are
  separate sensor keys that both appear as "Energy Today", so a devcode mapping
  its own counter onto one of them left two entities with one name, and on an
  account where the vendor leaves the summary field unset the duplicate read
  0 kWh. The summary merge now compares the entity name a reading publishes,
  not the raw title (#58, thanks to @shanidks for spotting the duplicates).
- Devcode 4743 no longer publishes per-string PV power. The collector reports
  `PV1 power`, `PV2 power` and `PV3 power` as 0 while the string is producing:
  the committed analysis shows 220.5 V and 7.3 A on string 1 against a 1552 W
  total, and live hardware showed 265 V and 1.6 A against 424 W of export, both
  with a per-string power of 0. `Total PV power` carries the real figure (#58).

### Upgrade notes: devcode 6544 time and clock controls
- Four schedule controls move from `number` to `time`, and Inverter Date moves
  from `number` to `text`. Update dashboard and automation entity references and
  use `time.set_value` / `text.set_value` instead of `number.set_value`.
- Old number registry/history entries are retained. Migration records its decision
  per old entity so user disables and later re-enables survive reload/restart.
  Both historical Inverter Date IDs are handled: the original double-underscore
  suffix and the normalized single-underscore suffix introduced by #57.
  A re-enabled legacy number is retained in the registry but is not implemented
  by the new numeric platform. Rollback requires explicitly re-enabling the old
  numbers; it does not automatically restore old UI references or disabled flags.

### Upgrade notes: devcode 6515 time and clock controls
- The same four schedule controls move from `number` to `time`, and Inverter
  Time moves from `number` to `text`, under this devcode's own field ids.
  Update dashboard and automation entity references and use `time.set_value` /
  `text.set_value` instead of `number.set_value`.
- The same migration applies: old number registry/history entries are
  retained and disabled rather than deleted, both historical Inverter Time IDs
  are handled (the original double-underscore suffix and the normalized
  single-underscore suffix introduced by #57), and rollback requires
  explicitly re-enabling the old numbers.

## [2.6.0] - 2026-10-31

This stable release includes all changes since 2.5.0, including everything
shipped in 2.6.0-rc.1 through 2.6.0-rc.5.

### Added
- Read-only Modbus protocol-number 4 telemetry for ANENJI ANJ-11KW-48V-W-P
  (cloud devcode 6544), selected by register 184. Hardware snapshots cover
  battery, grid, output, dual-PV, temperatures and energy counters. Existing
  cloud sensor identities, including SOC, are retained in hybrid mode
  (thanks to @jay0x for investigation and testing).
- Per-leg output sensors for split-phase and dual-output collectors: Output L1/L2
  Power, Apparent Power, Voltage and Current, plus Load L1/L2 Percentage. Devcodes
  6514 and 6544 report these next to their summed totals, and both now publish
  them (#42, #56, thanks to @starpoltava15-netizen and @olegvsh for the reports
  and to @vyore1980 for the CLI analysis data).
- Brand assets ship with the integration in `custom_components/dessmonitor/brand/`,
  so Home Assistant 2026.3 and newer load the icon and logo locally instead of
  from the central brands repository (thanks to @frenck).
- `tools/analysis_coverage.py` reports which raw API titles in a CLI analysis
  resolve to a sensor and which are dropped, flagging unresolved titles that
  carry a unit. The redacted devcode 6514 analysis is committed under
  `docs/evidence/devcodes/`, and the test suite fails when a reading with a unit
  stops resolving.

### Fixed
- Numeric controls are written without a trailing `.0`. Home Assistant always
  hands a number entity a float, so an integral setting was sent as `30.0`
  where the official clients send `30`. Integer-typed fields such as the SOC
  percentages reject that form: the write returns without an error, the cloud
  keeps its previous value, and the next refresh restores it. Fractional values
  are unaffected. Reported and the fix confirmed on a devcode 6514 inverter by
  @olegvsh (#49).
- A cloud cycle that fails for one device no longer drops that device. Its last
  known payload is retained and labelled `Cached Cloud`, so a single slow
  `queryDeviceLastData` cannot make a whole inverter's entities unavailable, and
  in hybrid mode fresh local telemetry keeps flowing through the gap instead of
  going unknown for minutes. The same applies when one collector times out while
  another answers, which left a second inverter registered but unavailable. A
  device the API stops listing is still removed (#54, #55, thanks to
  @banyaigabor-web for the log timeline and code-level analysis and to @infordbf
  for the two-collector report).
- A refresh in which no device answered is now reported as a failure instead of
  succeeding with an empty snapshot. Such a cycle previously overwrote the stored
  cloud snapshot with nothing, disabling the cached-cloud fallback it had just
  destroyed, and still counted as a successful cloud revision. An empty collector
  list is treated the same way while devices are known, rather than as removal.
- Devcode 6514 publishes the readings it was already receiving: grid power and
  voltage, summed output power, apparent power and current, load percentage, PV
  charge power, and both output legs. The profile was added for battery SOC only
  (#35), so every other title the collector reports stayed unmapped (#56, thanks
  to @olegvsh for the report).
- Devcode 6514 labels its output priority and charger priority codes and
  normalizes the observed `OffgridMode` to `Off-grid Mode`, matching the other
  ANENJI profiles. These sensors previously showed the raw API codes, so
  automations comparing against `SBU`, `OSO` or `OffgridMode` need updating.
- Sensor title resolution collapses runs of whitespace inside a title, so a
  collector reporting `Grid  Power` resolves to the Grid Power sensor instead of
  being dropped. The cloud and local paths now share one resolver, which also
  gives the local path the friendly-name fallback the cloud path already had.
- An inverter that stops answering no longer costs the collector connection.
  The collector's own heartbeat now decides whether a reconnect is needed: if
  it still answers for itself, the session is kept and polling is retried over
  it for up to three minutes, so a tunnel silence of tens of seconds no longer
  drops hybrid mode to cloud data for a full UDP callback, reconnection and
  rediscovery. A collector that stops answering its own heartbeat, or a silence
  that outlives the retry window, still reconnects for a fresh discovery
  (#53, #55).
- Closing the local connection from this side is no longer reported as a
  transport failure. Three failed poll rounds logged `Local collector
  connection closed: 0 bytes read on a total of 8 expected bytes`, which is the
  end-of-stream error our own hang-up produces, and it sent reporters looking
  at their network for a fault that was in the inverter tunnel. A connection
  the collector closes is now named as such, with how long the session lasted
  (#53, thanks to @DastardlyBaker for the logs).
- A second connection from the configured collector is no longer rejected
  outright. The held session is asked to prove itself first: one that still
  answers is kept and the newcomer is refused as before, and one that no longer
  answers is closed so the collector's next callback gets through. A collector
  only reconnects once it has abandoned the previous session, which a half-open
  socket never reveals on this side, so a stale session could otherwise block
  reconnection until the heartbeat watchdog expired.
- Local discovery no longer reports a collector that stopped answering as an
  unsupported protocol. A probe in which nothing was received now says the
  collector did not answer, and a driver that only timed out is no longer
  described as having returned an invalid response. The per-driver reason came
  from `ProtocolError`'s default, which contradicted the query outcomes printed
  in the same message (#53, thanks to @DastardlyBaker for the report).
- A collector that reconnects is rediscovered using the driver that last worked
  for it, and when that driver receives nothing the remaining drivers are not
  probed, because silence says nothing about which protocol a collector speaks.
  A flapping collector previously paid for a full blind probe on every
  reconnect, roughly 48 seconds at the 3 second request timeout, during which
  there is no local telemetry and hybrid mode shows cloud data. The same probe
  now costs about 12 seconds. A collector that does answer is still probed in
  full, so new hardware is still identified.
- Cloud-backed controls seed their current values from ordinary cloud telemetry
  and retry missing reads at most once per successful cloud revision, stopping
  after three consecutive rounds without recovery. Partial recovery resets the
  budget; ordinary telemetry still updates values after retries stop. Reloading
  the integration starts a new budget. Late results update existing select/number
  entities and placeholders do not erase known settings. Local pushes and repeated
  cloud timestamps no longer undo accepted changes (thanks to @jay0x for
  investigation/testing and @andreas-glaser for the bounded-retry fix).
- Hybrid refresh uses the current local snapshot after an awaited cloud request,
  preserving a collector connection or disconnection that happened during that
  request (thanks to @jay0x for investigation and testing).
- Local SMG detection no longer treats protocol-4 power and flag registers as
  current and frequency, or reserved registers as battery/output telemetry.
  Protocol layouts are retained per inverter; an incomplete protocol-4 poll
  fails instead of publishing a partial fresh snapshot (thanks to @jay0x for
  investigation and testing).
- PI30 local mode accepts a `QPIGS` reply that appends vendor fields after the
  standard 21, instead of rejecting the inverter with "no supported read-only
  local protocol". The extra fields are ignored and the standard readings are
  unchanged; a truncated 18 to 20 field reply is still refused. Reported with a
  captured frame and a working patch by @respira-crece-lidera (#50).
- The device **Download diagnostics** button works. Home Assistant reads these
  hooks from an integration's `diagnostics` module, and the implementation only
  existed in `__init__`, so the download was never wired up and the report code
  was unreachable.
- Device diagnostics no longer invent a battery voltage for a control the API
  did not report. A missing value was filled in with a fixed estimate from a
  48 V system, such as `58.4 V (Est.)`, which is wrong on the 24 V hardware now
  confirmed for devcode 6514 and indistinguishable from a real reading in a
  diagnostics file. Such a field now reports `Not Set` (#56).
- The diagnostic Output Voltage Setting sensor accepts values such as `230V`
  (thanks to @jay0x for investigation and testing).
- Devcode 6544 normalizes the observed cloud mode `OffgridMode` to
  `Off-grid Mode`, matching local telemetry and the existing inverter-mode
  alias (thanks to @jay0x for investigation and testing).
- Collector pagination no longer stops after the first page when the API omits
  a `total`, which truncated accounts holding more than one page of collectors.
  The loop is also capped so it terminates even if the API keeps returning full
  pages without ever reporting a total.
- A collector listed in multiple cloud projects is polled once per refresh,
  avoiding duplicate device-discovery and telemetry API calls while retaining
  the same final collector metadata (thanks to @jay0x for investigation and testing).

### Changed
- SMG discovery rejects a successfully read register-184 layout other than 0, 1
  or 4 rather than guessing the legacy map. A failed selector read retains the
  legacy compatibility fallback. An unsupported slave can also end automatic
  discovery after an earlier slave has matched.
- Legacy SMG snapshots require at least one strictly positive Output, Battery,
  PV or Grid voltage; merely present zero-valued voltage fields no longer pass.
- Hybrid overlay retains distinct Main/Current cloud priority fields without a
  local replacement. A sensor sharing their mapped key now displays the first
  matching cloud field instead of the last; dashboards and automations observing
  that sensor can therefore see a different value. Cloud-only and devices with
  no local match retain their existing behavior. Field matching is case-insensitive
  (thanks to @jay0x for investigation and testing).

### Upgrade notes and known limitations
- Restart Home Assistant after updating. Existing entries retain their account
  platform, their mode and their entity identities. Nothing in this release
  renames or removes an entity.
- **Devcode 6514 owners:** Output Priority, Charger Source Priority and
  Operating Mode now show readable labels rather than the raw API codes, so
  `SBU` becomes `Solar -> Battery -> Utility` and `OffgridMode` becomes
  `Off-grid Mode`. Automations and templates comparing against the raw codes
  need updating. The dropdowns used to change these settings are unaffected.
  The same profile also gains 17 sensors it was already receiving data for.
- **Devcode 6544 owners:** where two cloud fields map to the same sensor key,
  such as Main and Current priority, the sensor now shows the first match rather
  than the last. An existing dashboard or automation can therefore read a
  different value without anything else changing.
- **Local and Hybrid SMG users:** discovery now refuses a register-184 layout it
  cannot decode instead of falling back to the legacy map, and an unsupported
  inverter address can end an automatic scan that had already matched an earlier
  address. A failed selector read still falls back as before. If local discovery
  stops finding your inverter after this update, that is the change to report,
  together with any `Local Modbus register layout` line in your log.
- **ANENJI ANJ-11KW-48V-W-P owners:** local protocol-4 telemetry is verified
  against captures from a single unit. A protocol-4 cycle issues eight register
  reads, more tunnel traffic than the legacy map, so please report anything
  that looks like collector instability at a five-second interval.
- A device the cloud API fails to answer for now keeps its last readings and is
  labelled `Cached Cloud` by the `Data Source` sensor, rather than going
  unavailable. A device the API stops listing is still removed.
- Local monitoring remains read-only. Controls are written through the cloud in
  cloud and hybrid mode, and an accepted API write is not proof that the
  inverter applied the setting.

## [2.6.0-rc.5] - 2026-10-30

Fifth release candidate for 2.6.0, including all changes from
[RC1](https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v2.6.0-rc.1),
[RC2](https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v2.6.0-rc.2),
[RC3](https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v2.6.0-rc.3)
and [RC4](https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v2.6.0-rc.4).
See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.6.0-rc.5/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**Testing focus:** this candidate changes what Local and Hybrid mode do when an
inverter stops answering, so everything RC4 asked you to check still applies. If
your telemetry keeps switching between local and cloud, please confirm whether
those switches are shorter or gone, and which message the log now shows.
`Local inverter stopped answering status requests, while the collector itself
still answers` means the collector is connected and the inverter behind it went
quiet; `The local collector closed its connection after N seconds` means the
collector dropped the session. The two have different causes, and RC4 and
earlier reported both as the second. `Local collector connection closed: 0 bytes
read on a total of 8 expected bytes` should no longer appear at all.

### Fixed
- An inverter that stops answering no longer costs the collector connection.
  The collector's own heartbeat now decides whether a reconnect is needed: if
  it still answers for itself, the session is kept and polling is retried over
  it for up to three minutes, so a tunnel silence of tens of seconds no longer
  drops hybrid mode to cloud data for a full UDP callback, reconnection and
  rediscovery. A collector that stops answering its own heartbeat, or a silence
  that outlives the retry window, still reconnects for a fresh discovery
  (#53, #55).
- Closing the local connection from this side is no longer reported as a
  transport failure. Three failed poll rounds logged `Local collector
  connection closed: 0 bytes read on a total of 8 expected bytes`, which is the
  end-of-stream error our own hang-up produces, and it sent reporters looking
  at their network for a fault that was in the inverter tunnel. A connection
  the collector closes is now named as such, with how long the session lasted
  (#53, thanks to @DastardlyBaker for the logs).
- A second connection from the configured collector is no longer rejected
  outright. The held session is asked to prove itself first: one that still
  answers is kept and the newcomer is refused as before, and one that no longer
  answers is closed so the collector's next callback gets through. A collector
  only reconnects once it has abandoned the previous session, which a half-open
  socket never reveals on this side, so a stale session could otherwise block
  reconnection until the heartbeat watchdog expired.
- Device diagnostics no longer invent a battery voltage for a control the API
  did not report. A missing value was filled in with a fixed estimate from a
  48 V system, such as `58.4 V (Est.)`, which is wrong on the 24 V hardware now
  confirmed for devcode 6514 and indistinguishable from a real reading in a
  diagnostics file. Such a field now reports `Not Set` (#56).

## [2.6.0-rc.4] - 2026-10-28

Fourth release candidate for 2.6.0, including all changes from
[RC1](https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v2.6.0-rc.1),
[RC2](https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v2.6.0-rc.2)
and [RC3](https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v2.6.0-rc.3).
See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.6.0-rc.4/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**Testing focus:** this candidate only changes Local and Hybrid mode discovery,
so everything RC3 asked you to check still applies. If your collector drops its
connection and your inverter keeps switching between local and cloud data,
please confirm it now returns to local telemetry faster, and that any discovery
error in the log describes whether the collector answered rather than saying no
protocol was identified.

### Fixed
- Local discovery no longer reports a collector that stopped answering as an
  unsupported protocol. A probe in which nothing was received now says the
  collector did not answer, and a driver that only timed out is no longer
  described as having returned an invalid response. The per-driver reason came
  from `ProtocolError`'s default, which contradicted the query outcomes printed
  in the same message (#53, thanks to @DastardlyBaker for the report).
- A collector that reconnects is rediscovered using the driver that last worked
  for it, and when that driver receives nothing the remaining drivers are not
  probed, because silence says nothing about which protocol a collector speaks.
  A flapping collector previously paid for a full blind probe on every
  reconnect, roughly 48 seconds at the 3 second request timeout, during which
  there is no local telemetry and hybrid mode shows cloud data. The same probe
  now costs about 12 seconds. A collector that does answer is still probed in
  full, so new hardware is still identified.

## [2.6.0-rc.3] - 2026-10-28

Third release candidate for 2.6.0, including all changes from
[RC1](https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v2.6.0-rc.1)
and [RC2](https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v2.6.0-rc.2).
See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.6.0-rc.3/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**Testing focus:** this candidate changes what happens when the cloud API answers
for some devices and not others, which affects every cloud and hybrid
installation. A device the API fails on now keeps its last readings instead of
going unavailable, so please confirm your entities survive an API timeout and
that the `Data Source` sensor tells you which devices are live. It also adds
sensors for devcode 6514 and per-leg output sensors for dual-output inverters,
and it changes devcode 6514's priority and operating-mode sensors from raw API
codes to readable labels, which affects automations comparing against `SBU`,
`OSO` or `OffgridMode`.

### Added
- Per-leg output sensors for split-phase and dual-output collectors: Output L1/L2
  Power, Apparent Power, Voltage and Current, plus Load L1/L2 Percentage. Devcodes
  6514 and 6544 report these next to their summed totals, and both now publish
  them (#42, #56, thanks to @starpoltava15-netizen and @olegvsh for the reports
  and to @vyore1980 for the CLI analysis data).
- `tools/analysis_coverage.py` reports which raw API titles in a CLI analysis
  resolve to a sensor and which are dropped, flagging unresolved titles that
  carry a unit. The redacted devcode 6514 analysis is committed under
  `docs/evidence/devcodes/`, and the test suite fails when a reading with a unit
  stops resolving.

### Fixed
- A cloud cycle that fails for one device no longer drops that device. Its last
  known payload is retained and labelled `Cached Cloud`, so a single slow
  `queryDeviceLastData` cannot make a whole inverter's entities unavailable, and
  in hybrid mode fresh local telemetry keeps flowing through the gap instead of
  going unknown for minutes. The same applies when one collector times out while
  another answers, which left a second inverter registered but unavailable. A
  device the API stops listing is still removed (#54, #55, thanks to
  @banyaigabor-web for the log timeline and code-level analysis and to @infordbf
  for the two-collector report).
- A refresh in which no device answered is now reported as a failure instead of
  succeeding with an empty snapshot. Such a cycle previously overwrote the stored
  cloud snapshot with nothing, disabling the cached-cloud fallback it had just
  destroyed, and still counted as a successful cloud revision. An empty collector
  list is treated the same way while devices are known, rather than as removal.
- Devcode 6514 publishes the readings it was already receiving: grid power and
  voltage, summed output power, apparent power and current, load percentage, PV
  charge power, and both output legs. The profile was added for battery SOC only
  (#35), so every other title the collector reports stayed unmapped (#56, thanks
  to @olegvsh for the report).
- Devcode 6514 labels its output priority and charger priority codes and
  normalizes the observed `OffgridMode` to `Off-grid Mode`, matching the other
  ANENJI profiles. These sensors previously showed the raw API codes, so
  automations comparing against `SBU`, `OSO` or `OffgridMode` need updating.
- Sensor title resolution collapses runs of whitespace inside a title, so a
  collector reporting `Grid  Power` resolves to the Grid Power sensor instead of
  being dropped. The cloud and local paths now share one resolver, which also
  gives the local path the friendly-name fallback the cloud path already had.

## [2.6.0-rc.2] - 2026-10-25

Second release candidate for 2.6.0, including all changes from [RC1](https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v2.6.0-rc.1). See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.6.0-rc.2/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**Testing focus:** this candidate adds local telemetry for one ANENJI model, and
it changes three things that also affect other devices: how SMG local discovery
treats a register layout it cannot decode, how strictly a legacy SMG snapshot is
checked, and which cloud field a hybrid sensor displays when two share a mapped
key. If you run Local or Hybrid mode, please confirm your inverter is still
discovered after updating and that your dashboard values still look right.

### Added
- Read-only Modbus protocol-number 4 telemetry for ANENJI ANJ-11KW-48V-W-P
  (cloud devcode 6544), selected by register 184. Hardware snapshots cover
  battery, grid, output, dual-PV, temperatures and energy counters. Existing
  cloud sensor identities, including SOC, are retained in hybrid mode
  (thanks to @jay0x for investigation and testing).

### Fixed
- Hybrid refresh uses the current local snapshot after an awaited cloud request,
  preserving a collector connection or disconnection that happened during that
  request (thanks to @jay0x for investigation and testing).
- Cloud-backed controls seed their current values from ordinary cloud telemetry
  and retry missing reads at most once per successful cloud revision, stopping
  after three consecutive rounds without recovery. Partial recovery resets the
  budget; ordinary telemetry still updates values after retries stop. Reloading
  the integration starts a new budget. Late results update existing select/number
  entities and placeholders do not erase known settings. Local pushes and repeated
  cloud timestamps no longer undo accepted changes (thanks to @jay0x for
  investigation/testing and @andreas-glaser for the bounded-retry fix).
- Local SMG detection no longer treats protocol-4 power and flag registers as
  current and frequency, or reserved registers as battery/output telemetry.
  Protocol layouts are retained per inverter; an incomplete protocol-4 poll
  fails instead of publishing a partial fresh snapshot (thanks to @jay0x for
  investigation and testing).
- The diagnostic Output Voltage Setting sensor accepts values such as `230V`
  (thanks to @jay0x for investigation and testing).
- Devcode 6544 normalizes the observed cloud mode `OffgridMode` to
  `Off-grid Mode`, matching local telemetry and the existing inverter-mode
  alias (thanks to @jay0x for investigation and testing).

### Changed
- SMG discovery rejects a successfully read register-184 layout other than 0, 1
  or 4 rather than guessing the legacy map. A failed selector read retains the
  legacy compatibility fallback. An unsupported slave can also end automatic
  discovery after an earlier slave has matched.
- Legacy SMG snapshots require at least one strictly positive Output, Battery,
  PV or Grid voltage; merely present zero-valued voltage fields no longer pass.
- Hybrid overlay retains distinct Main/Current cloud priority fields without a
  local replacement. A sensor sharing their mapped key now displays the first
  matching cloud field instead of the last; dashboards and automations observing
  that sensor can therefore see a different value. Cloud-only and devices with
  no local match retain their existing behavior. Field matching is case-insensitive
  (thanks to @jay0x for investigation and testing).

### Upgrade and testing notes
- The RC1 testing request is settled. The numeric control write format is
  confirmed working on a devcode 6514 inverter, where both SOC settings now hold
  after the next cloud refresh (#49). No further testing is needed for that fix.
- **Local and Hybrid SMG users:** discovery now refuses a register-184 layout it
  cannot decode instead of falling back to the legacy map, and an unsupported
  inverter address can end an automatic scan that had already matched an earlier
  address. A failed selector read still falls back as before. If local discovery
  stops finding your inverter after this update, that is the change to report,
  together with any `Local Modbus register layout` line in your log.
- **Devcode 6544 owners:** where two cloud fields map to the same sensor key,
  such as Main and Current priority, the sensor now shows the first match rather
  than the last. An existing dashboard or automation can therefore read a
  different value without anything else changing.
- **ANENJI ANJ-11KW-48V-W-P owners:** local protocol-4 telemetry is new and
  verified against captures from a single unit. A protocol-4 cycle issues eight
  register reads, more tunnel traffic than the legacy map, so please report
  anything that looks like collector instability at a five-second interval.
- Everything in RC1 is included. Nothing in this candidate is a breaking change,
  and existing entity IDs are retained.

## [2.6.0-rc.1] - 2026-10-24

First release candidate for 2.6.0. See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.6.0-rc.1/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

**Testing focus:** this candidate changes how numeric controls are written for
every device, and three fixes are not yet confirmed on hardware. If you use
number entities such as charge current or an SOC percentage, please set one and
check that the value still holds after the next cloud refresh a few minutes
later. Reports either way are useful.

### Added
- Brand assets ship with the integration in `custom_components/dessmonitor/brand/`,
  so Home Assistant 2026.3 and newer load the icon and logo locally instead of
  from the central brands repository (thanks to @frenck).

### Fixed
- Collector pagination no longer stops after the first page when the API omits
  a `total`, which truncated accounts holding more than one page of collectors.
  The loop is also capped so it terminates even if the API keeps returning full
  pages without ever reporting a total.
- The device **Download diagnostics** button works. Home Assistant reads these
  hooks from an integration's `diagnostics` module, and the implementation only
  existed in `__init__`, so the download was never wired up and the report code
  was unreachable.
- PI30 local mode accepts a `QPIGS` reply that appends vendor fields after the
  standard 21, instead of rejecting the inverter with "no supported read-only
  local protocol". The extra fields are ignored and the standard readings are
  unchanged; a truncated 18 to 20 field reply is still refused. Reported with a
  captured frame and a working patch by @respira-crece-lidera (#50).
- Numeric controls are written without a trailing `.0`. Home Assistant always
  hands a number entity a float, so an integral setting was sent as `30.0`
  where the official clients send `30`. Integer-typed fields such as the SOC
  percentages reject that form: the write returns without an error, the cloud
  keeps its previous value, and the next refresh restores it. Fractional values
  are unaffected. Reported and the fix confirmed on a devcode 6514 inverter by
  @olegvsh (#49).
- A collector listed in multiple cloud projects is polled once per refresh,
  avoiding duplicate device-discovery and telemetry API calls while retaining
  the same final collector metadata (thanks to @jay0x for investigation and testing).

## [2.5.0] - 2026-10-13

This stable release includes all changes since 2.4.0, including everything shipped in 2.5.0-rc.1.

### Added
- Read-only PI30 local telemetry with strict identification, checksum and status-layout validation. PI30 discovery follows the existing P17/SMG drivers. The SP-2200 in #39 is confirmed working with tunnel code `258`, inverter address `1`, and 16 local readings; its combined report matches the cloud inverter by serial.
- An optional inverter address in setup, options and the CLI (`--device-address`), with automatic discovery preserved for existing entries.

### Fixed
- Cloud and hybrid setup now report why sign-in failed. An unknown username, an unrecognized company key, a rejected password, a disabled account, and a connection failure each show their own message. Previously all of them, including timeouts, appeared as "Invalid username or password" (#43).
- Removed `aiohttp` from the manifest requirements. Home Assistant provides it, and Hassfest now rejects custom integrations that list it.
- Local reconfiguration now updates polling options as well as entry data, preventing a previous option from overriding the new interval.
- Automatic ASCII discovery now tries bounded collector address `255` fallback routes. Unaddressed results require serial matching before they can overlay cloud telemetry. Corrected setup guidance that confused cloud devcodes with local tunnel codes. PI30 support resolves the SP-2200 discovery failure reported in #39.
- Corrected Energy Dashboard guidance to distinguish power readings from energy totals, removed a misleading daily-production automation, and replaced unsupported security claims and fixed collection-acceleration pricing with accurate guidance.

### Changed
- Simplified account platform names to DessMonitor and ShineMonitor throughout setup, CLI help, and documentation. SmartESS and SmartClient for Solar are identified as mobile clients; existing backend identifiers and account data are unchanged.
- Renamed the HACS listing to DessMonitor / ShineMonitor and clarified support for monitoring and configuring supported inverter settings. Cloud and hybrid modes provide cloud controls; local-only monitoring remains read-only.
- Reorganized the main README to consolidate installation, polling, troubleshooting, and contributor guidance. Added web and app-store links, compatibility guidance for rebranded apps, and a model list based on the device profiles. The app table leads with the mobile app so you can look up which account platform to choose.

### Upgrade notes and known limitations
- Restart Home Assistant after updating. Existing entries retain automatic discovery, their account platform, and their entity identities. Setting an explicit inverter address selects where to read; it does not change the inverter's configured address.
- Local monitoring remains read-only. PI30 local writes and energy totals are not included.
- SP-2200 hardware evidence confirms PI30 discovery and a polling cycle. Sustained readings, reconnects, and hybrid cloud fallback on other PI30 units are not yet verified on hardware.
- The clearer sign-in messages apply to the cloud and hybrid setup forms only. If setup reports that no account was found, try your email address and the other account platform before changing the company key. The SolarPower Wi-Fi sign-in report in [#43](https://github.com/andreas-glaser/ha-dessmonitor/issues/43) remains under investigation; this release does not confirm compatibility with that app.

## [2.5.0-rc.1] - 2026-09-21

First release candidate for 2.5.0. See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.5.0-rc.1/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

### Added
- Read-only PI30 local telemetry with strict identification, checksum and status-layout validation. PI30 discovery follows the existing P17/SMG drivers. The SP-2200 in #39 is confirmed working with tunnel code `258`, inverter address `1`, and 16 local readings; its combined report matches the cloud inverter by serial.
- An optional inverter address in setup, options and the CLI (`--device-address`), with automatic discovery preserved for existing entries.

### Changed
- Simplified account platform names to DessMonitor and ShineMonitor throughout setup, CLI help, and documentation. SmartESS and SmartClient for Solar are identified as mobile clients; existing backend identifiers and account data are unchanged.
- Renamed the HACS listing to DessMonitor / ShineMonitor and clarified support for monitoring and configuring supported inverter settings. Cloud and hybrid modes provide cloud controls; local-only monitoring remains read-only.
- Reorganized the main README to consolidate installation, polling, troubleshooting, and contributor guidance. Added web and app-store links, compatibility guidance for rebranded apps, and a model list based on the device profiles.

### Fixed
- Local reconfiguration now updates polling options as well as entry data, preventing a previous option from overriding the new interval.
- Automatic ASCII discovery now tries bounded collector address `255` fallback routes. Unaddressed results require serial matching before they can overlay cloud telemetry. Corrected setup guidance that confused cloud devcodes with local tunnel codes. PI30 support resolves the SP-2200 discovery failure reported in #39.
- Corrected Energy Dashboard guidance to distinguish power readings from energy totals, removed a misleading daily-production automation, and replaced unsupported security claims and fixed collection-acceleration pricing with accurate guidance.

### Upgrade notes and testing
- Restart Home Assistant after updating. Existing entries retain automatic discovery and their entity identities. Setting an explicit inverter address selects where to read; it does not change the inverter's configured address.
- Local monitoring remains read-only. PI30 local writes and energy totals are not included in this candidate.
- SP-2200 hardware evidence confirms discovery and a polling cycle. Please test sustained readings, reconnects, and hybrid cloud fallback on your setup.

## [2.4.0] - 2026-09-15

This stable release includes all changes since 2.3.0, including everything shipped in 2.4.0-rc.1, 2.4.0-rc.2, and 2.4.0-rc.3.

### Added
- Devcode `2477` cloud telemetry and priority mappings, with bulk, float, equalization, battery/utility return, and low cut-off voltage dropdowns filtered to the reported 24 V or 48 V rating. Options refresh when rated metadata changes; invalid or unknown ratings make the affected controls unavailable and block writes until valid data arrives. Inverter brand/model and hardware write verification remain unconfirmed (#40, thanks to @albertdb for the analysis data).
- CLI `analyze --redacted` blanks `device_sn`, `collector_alias`, and known identifying values in telemetry, parameters, and unit-pattern samples before computing the checksum for JSON output and template input. Combined cloud/local reports share this sanitization. All documented analysis examples recommend the flag for sharing; combining it with `--raw` is rejected.
- Devcode `6416` (PowMr POW-HVM6.2M-48V-N) support for State of Charge, grid readings, both PV inputs and total PV power, load percentage, operating mode, and priority mappings. State of Charge uses existing telemetry without an extra API request (#36, thanks to @ufika for the CLI analysis data).
- Explicit account platform selection in cloud and hybrid setup and the CLI: DessMonitor remains the default, with ShineMonitor available for photovoltaic accounts. Existing entries retain their identities and backend (#31, thanks to @trentas for the contribution and device evidence).
- Devcode `518` (BYD BYD-S-1P5K-2M) grid-tie power, energy, PV voltage/current, temperature, and frequency mappings, with duplicate summary energy readings merged into the same entities.
- Devcode `6514` (ANENJI 5KW 48V Hybrid Solar Inverter) support for battery State of Charge, fetched from the device parameters endpoint and mapped from `Battery percentage` (#35, thanks to @vyore1980 for the CLI analysis data).

### Fixed
- Devcode `2376` now maps the observed charging-priority value `PV is at the same level as mains` to `Solar and grid equal`. Removed ineffective title mappings while preserving existing sensor identities, readings, and parameter-based State of Charge.
- Redacted CLI reports no longer retain nested `devise serial number` or record-ID values. Older reports should be regenerated before sharing; control metadata and ordinary readings remain covered by the checksum.
- Apparent-power readings reported in kVA are now converted to VA, correcting the 1000x understatement on devcode `518` while preserving existing entity IDs and readings already in VA (#37, thanks to @trentas for the hardware report).
- Unsupported devcode warnings now appear once per devcode until Home Assistant restarts, preventing repeated sensor reads from flooding the logs (#36, thanks to @ufika for reporting).
- API and CLI signatures now preserve URL-encoded values through HTTP serialization, including usernames with spaces or reserved characters. Saved tokens remain associated with their account platform.
- Authentication debug tracebacks no longer expose signed request URLs from aiohttp transport errors. CLI authentication clears old tokens before signing a new login. Both clients reject incomplete authentication responses, and Home Assistant cancellation propagates correctly.
- Explicit local tunnel code `2452` now tries P17/PI18 before SMG even when the collector reports code `258` or `1`. Automatic discovery and ambiguous code hints keep their existing order, and both drivers remain available as fallbacks (#32).
- A failed inverter on an otherwise healthy local collector no longer has its old readings republished with a fresh timestamp. Hybrid mode falls back to cloud data for that inverter and resumes local data under the same identity when it recovers.
- Invalid outbound local frames are rejected before allocating a pending request, avoiding orphaned futures and unhandled exceptions on disconnect.
- Local PI18 telemetry now selects its field layout and raw CRC encoding from the inverter's protocol ID. Corrected battery charging current, PV2 power, PV2 voltage, and firmware version decoding; PI18 no longer polls P17-only `GMN` or `GS2` commands. Existing P17 decoding and entity identifiers are preserved. These corrections address bugs found during #32's investigation; the reported connection failure still needs device evidence.
- Local ASCII parsing rejects unsupported protocol IDs and malformed length fields, and handles oversized numeric responses as recoverable protocol errors.

### Changed
- CLI analysis checksums now exclude `collector_alias` as well as `device_sn`, allowing contributors to redact or remove both fields from new exports. Cloud exports, combined reports, and verification share the same checksum implementation. Unchanged older reports still verify; older reports with a redacted alias must be regenerated.
- Unsupported devcode warnings now explain the raw-data fallback and link to instructions for requesting or adding support with a CLI analysis JSON and inverter model. The support guide includes reporting steps and uses a password prompt instead of asking reporters to share credentials.
- Local transport debug logs now correlate requests and replies with a random connection ID, transaction IDs, numeric routing fields, byte counts, and match outcomes. Late or unsolicited replies remain rejected; payloads and device identifiers are excluded from these records (#32).
- GitHub Actions workflows now use the Node.js 24-compatible `actions/checkout@v7` and `actions/setup-python@v7` releases, removing Node.js 20 deprecation warnings from CI.
- Development formatting and lint commands accept `PYTHON_PATHS` to scope checks to the files being changed.
- Expanded regression coverage for account platform selection, signed requests and authentication failures, report redaction and checksum compatibility, new device mappings, voltage-control validation, apparent-power unit changes, PI18 decoding, discovery diagnostics, transport matching, and partial inverter outages.
- Local discovery now distinguishes timeouts, empty responses, unsupported commands, CRC failures, and transport-header mismatches. Debug logs include bounded per-query routing and timing evidence without response payloads. CLI probes save private diagnostic reports on runtime failure as well as success (#32).

### Upgrade notes and known limitations
- Restart Home Assistant after updating. Existing account backends, entity identities, and recorder history are preserved.
- Remove any template workaround that multiplies the affected apparent-power sensor by 1000. Previously recorded incorrect apparent-power or PI18 readings are not rewritten.
- Devcode `2376` automations matching the raw charging-priority state `PV is at the same level as mains` should use `Solar and grid equal` after updating.
- Regenerate older analysis reports with the updated CLI and `--redacted` before sharing; blank top-level identifiers do not remove serial numbers from older nested samples. Review unexpected vendor fields and free text before uploading.
- Devcode `2477` support is based on the contributor's reported 48 V / 5 kW unit. The inverter brand/model and hardware write verification remain unconfirmed. Voltage controls remain unavailable when rated metadata or API options cannot be validated.
- Local compatibility for the setups in [#32](https://github.com/andreas-glaser/ha-dessmonitor/issues/32) and [#39](https://github.com/andreas-glaser/ha-dessmonitor/issues/39) remains under investigation. PI18 decoder corrections do not establish support for a collector/inverter that still fails discovery.

## [2.4.0-rc.3] - 2026-09-14

Third release candidate for 2.4.0, including all changes from [RC2](https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v2.4.0-rc.2). See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.4.0-rc.3/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

### Added
- Devcode `2477` cloud telemetry and priority mappings. Battery-voltage dropdowns select the API options for the reported 24 V or 48 V rating, covering bulk, float, equalization, battery/utility return, and low cut-off voltage. Missing, unsupported, or conflicting ratings make these controls unavailable and block writes until valid data arrives (#40, thanks to @albertdb for the analysis data).

### Fixed
- Devcode `2376` now maps `PV is at the same level as mains` to `Solar and grid equal`. Removed ineffective title mappings while preserving sensor identities, readings, and parameter-based State of Charge.

### Changed
- CLI `analyze --redacted` blanks `device_sn`, `collector_alias`, and known identifying values in telemetry samples, parameters, and unit-pattern samples, including the vendor's `devise serial number` and record IDs. Combined cloud/local reports use the same sanitization. All documented analysis examples recommend the flag for sharing; `--redacted` cannot be combined with `--raw`.
- Analysis checksums exclude both top-level identifiers and are computed after nested redaction. Control metadata and ordinary readings remain covered. Unchanged legacy reports still verify; legacy reports whose alias was already redacted must be regenerated.

### Upgrade and testing notes
- Restart Home Assistant after installing the candidate.
- Devcode `2477` testers: compare sensor readings, priorities, and the six voltage dropdowns with DessMonitor. The contributor's unit reports 48 V / 5 kW; inverter brand/model and hardware write verification remain unconfirmed. If a voltage control is unavailable, the related log message explains which metadata or options could not be validated.
- Devcode `2376` automations matching the raw charging-priority state `PV is at the same level as mains` should use `Solar and grid equal` after updating.
- Regenerate older analysis reports with the updated CLI and `--redacted` before sharing; blank top-level identifiers do not remove serial numbers from older nested samples. Review unexpected vendor fields and free text before uploading.
- Local compatibility for the setup in [#39](https://github.com/andreas-glaser/ha-dessmonitor/issues/39) remains under investigation.

## [2.4.0-rc.2] - 2026-09-13

Second release candidate for 2.4.0, including all changes from [RC1](https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v2.4.0-rc.1). See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.4.0-rc.2/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

### Added
- Devcode `6416` support for PowMr POW-HVM6.2M-48V-N: State of Charge, grid readings, both PV inputs and total PV power, load percentage, operating mode, and output/charging priorities. SOC uses the existing telemetry without an extra API request (#36, thanks to @ufika for the verified analysis data).

### Fixed
- Apparent-power readings reported in kVA are now converted to VA. For example, `0.360 kVA` correctly displays as `360 VA`, fixing the 1000x understatement on devcode `518`. Entity IDs and readings already in VA are preserved, including when updates switch between VA and kVA (#37, thanks to @trentas for the hardware report).

### Changed
- Added the verified BYD BYD-S-1P5K-2M model to devcode `518` metadata and the supported-device lists, with a link to its official INMETRO registration.

### Upgrade and testing notes
- If you created a template that multiplies the affected apparent-power sensor by 1000, remove that workaround after updating. Previously recorded incorrect readings are not rewritten.
- PowMr testers: confirm the unsupported-devcode warning is gone and compare SOC, PV1/PV2, grid readings, load percentage, and operating mode with DessMonitor.
- Devcode `518` testers: compare apparent power with SmartClient after accounting for the unit difference. Restart Home Assistant after installing the candidate.

## [2.4.0-rc.1] - 2026-09-12

First release candidate for 2.4.0. See the [HACS prerelease installation steps](https://github.com/andreas-glaser/ha-dessmonitor/blob/v2.4.0-rc.1/docs/RELEASE_CANDIDATES.md#install-the-rc-manually-in-hacs).

### Added
- Explicit account platform selection in cloud and hybrid setup and the CLI: DessMonitor remains the default, with ShineMonitor available for photovoltaic accounts. Existing entries retain their identities and backend (#31, thanks to @trentas for the contribution and device evidence).
- Devcode `518` grid-tie power, energy, PV voltage/current, temperature, and frequency mappings, with duplicate summary energy readings merged into the same entities.
- Devcode `6514` (ANENJI 5KW 48V Hybrid Solar Inverter) support for battery State of Charge, fetched from the device parameters endpoint and mapped from `Battery percentage` (#35, thanks to @vyore1980 for the CLI analysis data).

### Fixed
- Unsupported devcode warnings now appear once per devcode until Home Assistant restarts, preventing repeated sensor reads from flooding the logs (#36, thanks to @ufika for reporting).
- API and CLI signatures now preserve URL-encoded values through HTTP serialization, including usernames with spaces or reserved characters. Saved tokens remain associated with their account platform.
- Authentication debug tracebacks no longer expose signed request URLs from aiohttp transport errors. CLI authentication clears old tokens before signing a new login. Both clients reject incomplete authentication responses, and Home Assistant cancellation propagates correctly.
- Explicit local tunnel code `2452` now tries P17/PI18 before SMG even when the collector reports code `258` or `1`. Automatic discovery and ambiguous code hints keep their existing order, and both drivers remain available as fallbacks (#32).
- A failed inverter on an otherwise healthy local collector no longer has its old readings republished with a fresh timestamp. Hybrid mode falls back to cloud data for that inverter and resumes local data under the same identity when it recovers.
- Invalid outbound local frames are rejected before allocating a pending request, avoiding orphaned futures and unhandled exceptions on disconnect.
- Local PI18 telemetry now selects its field layout and raw CRC encoding from the inverter's protocol ID. Corrected battery charging current, PV2 power, PV2 voltage, and firmware version decoding; PI18 no longer polls P17-only `GMN` or `GS2` commands. Existing P17 decoding and entity identifiers are preserved. These corrections address bugs found during #32's investigation; the reported connection failure still needs device evidence.
- Local ASCII parsing rejects unsupported protocol IDs and malformed length fields, and handles oversized numeric responses as recoverable protocol errors.

### Changed
- Unsupported devcode warnings now explain the raw-data fallback and link to instructions for requesting or adding support with a CLI analysis JSON and inverter model. The support guide includes reporting steps and uses a password prompt instead of asking reporters to share credentials.
- Local transport debug logs now correlate requests and replies with a random connection ID, transaction IDs, numeric routing fields, byte counts, and match outcomes. Late or unsolicited replies remain rejected; payloads and device identifiers are excluded from these records (#32).
- GitHub Actions workflows now use the Node.js 24-compatible `actions/checkout@v7` and `actions/setup-python@v7` releases, removing Node.js 20 deprecation warnings from CI.
- Local discovery now distinguishes timeouts, empty responses, unsupported commands, CRC failures, and transport-header mismatches. Debug logs include bounded per-query routing and timing evidence without response payloads. CLI probes save private diagnostic reports on runtime failure as well as success (#32).

## [2.3.0] - 2026-08-31

### Added
- Optional read-only local telemetry for Eybond-compatible collectors, with cloud-only, local-only, and preferred-local hybrid modes. Hybrid mode keeps the DessMonitor API as the canonical source for identity, metadata, controls, and fallback data while overlaying faster local readings from one or more explicitly pinned private addresses (#27, thanks to @albertdb for proposing local and hybrid support).
- Guided local configuration, independent cloud/local polling intervals, source diagnostics, persisted cloud snapshots, automatic local reconnect and cloud fallback, and CLI discovery/probing tools with redacted evidence output.

### Changed
- Entity discovery and control loading now recover after delayed cloud availability without duplicating entities. Existing cloud entries, entity identities, recorder history, and cloud-backed controls remain compatible when local telemetry is enabled or disabled.
- Local telemetry startup logs now state the configured polling interval. A collector that does not connect within two minutes produces a clear warning covering the outbound UDP callback request, inbound TCP telemetry connection, and host or VLAN firewall rules.
- Local setup guidance now documents both network directions, recommends source-restricted firewall access, and includes a commented UFW example. Callback retries remain independent from the configured telemetry polling interval.

### Fixed
- Numeric voltage/current controls with missing or contradicted API range hints no longer derive a moving range from the value cached at startup. They now use a stable fallback, switch to box input, and widen for unusually large live values, preventing Home Assistant from rejecting valid changes before they reach DessMonitor. Numeric controls also refresh their state from the regular polled payload when available, so changes made in DessMonitor or the mobile app no longer require an integration reload (#30, thanks to @blihtar for tracing the stale-value behaviour and verifying the affected inverter's hardware limits).
- Fast local updates no longer postpone the independent cloud refresh timer. Hybrid mode retains per-device cached cloud data through vendor timeouts while healthy local collectors continue updating, and stale local tunnels are recycled into targeted reconnect attempts.
- Release packaging now keeps the API client's internal version aligned with `VERSION` and the integration manifest, preventing packaged releases from identifying themselves as the previous stable version.

## [2.2.0] - 2026-06-20

### Added
- Test suite: introduced a `pytest` suite under `tests/` running against a real Home Assistant core via `pytest-homeassistant-custom-component` (pinned in `requirements_test.txt`, configured in `pyproject.toml`). Covers the config-flow update-interval coercion (#29) and the number-entity slider range/step logic (#22/#23), with the latter at 100% line coverage. Run with `make test` / `make test-cov`; `make install` now also installs the test dependencies.
- CLI: `analyze` output now captures `hint` (e.g. `"48.0~56.0V"`) and `unit` for value-type control fields, so contributors debugging number-entity range issues have the API-provided min/max available directly in the analysis JSON. Bumped `analysis_version` to 3; existing v2 analyses still verify against their own checksum (#22, thanks to @arasuludag for the detailed bug report that exposed the gap).

### Fixed
- Charging-voltage and current number entities now stay usable when the DessMonitor API sends a wrong or missing `hint`. The slider range used to come straight from the hint, so a bad hint (e.g. `25-30V` reported on a 48V system whose live setting is `57.6V`) or a missing hint (HA defaulting to `0-100`) left the slider unusable and rejected valid `number.set_value` calls as "out of range". The range is now trusted only when the hint actually brackets the device's current value; otherwise it is synthesized around the live value (floored at `0` for V/A, generous headroom). Since the API rejects genuinely invalid writes, erring wide is safe. The range logic moved to a dependency-free `number_range.py` helper (#22, thanks to @arasuludag for confirming the API returns the wrong hint and @albertdb for the 12V data point and the "API rejects invalid writes anyway" insight; also resolves the range half of #23 reported by @Dymyk).
- Unloading a config entry no longer raises `KeyError` if the coordinator was never stored (e.g. when setup failed partway): `async_unload_entry` now pops from `hass.data` defensively and only closes the API session when a coordinator is present.
- Config flow: selecting an update interval no longer fails with `value must be one of [60, 300, 600, 1800, 3600]` on submit. The interval dropdown is backed by an integer-keyed `vol.In`, but the frontend returns the chosen value as a string, so validation rejected every selection and the integration could not be added. The schema now coerces the value to `int` before the membership check (`vol.All(vol.Coerce(int), vol.In(...))`) in both the initial setup and the options flow, mirroring Home Assistant core's own idiom (#29, thanks to @Obibokhomie for the detailed report and root-cause analysis, and to @mullerpetr76 and @Rybriz for confirming).
- Voltage and current number entities (e.g. bulk/floating charging voltage, max charging current) now get a `0.1` step even when the DessMonitor API omits the `hint` field for that control. Previously the step was only set when a hint was present, so hint-less fields fell back to Home Assistant's default step of `1`, making the slider too coarse for voltage adjustments (#23, thanks to @Dymyk for the screenshot showing the entity attributes).

## [2.1.0] - 2026-04-20

### Added
- Support for devcode 2507 (ANENJI ANJ-6200W-48PL-WIFI) with sensor title mappings for Battery SOC, energy totals, and temperature titles with API typos and double spaces. Operating mode normalisation fixes the "Grid mode" value so the Operating Mode sensor is available, and output/charger priority mappings cover the short codes returned by the collector (#21, thanks to @algrishina for the CLI analysis data).

### Fixed
- devcode 2452 (Axpert PI18): duplicate `Energy Today` / `Energy Total` entities caused by the summary endpoint (`webQueryDeviceEs`) returning `energyToday`/`energyTotal` alongside the lastData-sourced `Today/Total generation`; both are now mapped to the canonical names so the coordinator's summary-dedup logic skips them (#17, thanks to @DastardlyBaker for the HA screenshots and analysis data).
- devcode 2452 (Axpert PI18): `Energy Today`, `Energy Month`, and `Energy Year` values were inflated ~1000x because `queryDeviceLastData` reports these counters in Wh while the sensor unit is fixed to kWh; values are now scaled to kWh. `Total generation` is already reported in kWh and is left unchanged (#17).

### Changed
- Documentation: added a contributor guide in `custom_components/dessmonitor/device_support/README.md` covering the end-to-end devcode onboarding workflow (CLI analysis, mapping file layout, registry registration, and changelog conventions) so new devcode contributions can be prepared without reading the existing devcode files as examples.

## [2.0.0] - 2026-04-18

### Added
- **Device configuration control** - Read and write inverter settings directly from Home Assistant (#16, #18). All controllable fields are dynamically discovered from the DessMonitor API per device:
  - **Select entities** for settings with predefined options (Output Priority, Charger Source Priority, Battery Type, Buzzer Mode, Output Voltage/Frequency, Boot Method, and more).
  - **Number entities** for numeric settings with min/max ranges parsed from the API hint field (charging voltages, max currents, SOC protection values, EQ timers).
  - **Button entities** for single-action commands (Clear Record, Reset User Settings, Forced EQ Charging, Exit Fault Mode) - dynamically detected from API fields with exactly one option.
  - Current values are read from all devices in parallel at startup via `queryDeviceCtrlValue` and cached. Writes update the cache optimistically.
- Support for devcode 2452 (Axpert PI18 protocol, rebranded) with sensor mappings, output/charger priority normalization, and dual PV input / second AC output support (#17, thanks to @DastardlyBaker for the CLI analysis data).
- Support for devcode 2428 (Hybrid inverter) with sensor title mappings for output power/voltage/frequency, battery capacity to State of Charge, PV charging current/voltage, and load percent (#20, thanks to @KIBkz for the CLI analysis data).
- New sensor definitions: Energy Month, Energy Year, Second Output Frequency, Second Output Voltage.
- CLI: analysis output now includes `analysis_version` field (v2) and HMAC-SHA256 `checksum` for integrity verification. Device serial number is excluded from the checksum so users can redact it without breaking validation.
- CLI: new `verify` command to validate analysis JSON files against their checksum.

## [1.9.0] - 2026-03-01

### Added
- Support for devcode 6515 (ANENJI ANJ-HHS-11KW-48V-WIFI) with sensor mappings, operating mode normalization, and PV temperature support (#13, thanks to @dekov3 for the CLI analysis data).
- Support for devcode 6544 (ANENJI ANJ-HHS-11KW-48V) with sensor mappings, operating mode normalization, and split-phase output support (#11, thanks to @blihtar for the CLI analysis data).

### Fixed
- Fetch "Battery percentage" (SOC) from the parameters API endpoint for devcode 2376, since this sensor only exists in `queryDeviceParsEs` and not in `queryDeviceLastData`. The coordinator now fetches parameters in parallel when a devcode declares `parameter_sensor_names`, merges them with dedup into the device data, and the existing title mapping produces the State of Charge entity (#12, thanks to @baziliolg for reporting and providing analysis data).
- Graceful per-device error handling: a single device returning `ERR_NO_RECORD` (API error 12) no longer blocks all other devices from loading. Failed devices are skipped with a warning log, and `UpdateFailed` is only raised when every collector fails.

## [1.8.0] - 2026-01-28

### Added
- Support for devcode 2334 (EASUN 6.2KW Hybrid Solar Inverter) with sensor mappings and priority normalization (#8, thanks to @AndyTempleman for the CLI analysis data).
- Support for devcode 2449 (EASUN 8/11KWA, WKS Evo MAX II 10kVA 48V) with sensor mappings, priority normalization, and operating mode handling (#6, thanks to @TheJudge01 and @mielune for the CLI analysis data).
- New sensor definitions: Battery Charging Current, Battery Discharge Current, State of Charge, Output Frequency, Energy Today, Energy Total.

### Fixed
- Standardized sensor title casing across all devcode files (Output Frequency, State of Charge, Energy Today/Total now have proper SENSOR_TYPES metadata).
- Resolved mypy type errors in data coordinator for devcode type narrowing.

## [1.7.0] - 2025-12-11

### Added
- Support for devcode 2451 (Axpert MKS IV 5600VA) with sensor mappings and priority normalization (#5, thanks to @FifoTheHein for the CLI analysis data).

### Fixed
- Treat placeholder string values (e.g., "-"/"n/a") as unavailable so HA numeric sensors don't raise errors when PV readings are missing.
- Deduplicate summary energy sensors by mapping titles, preventing duplicate Energy Today/Total entities when summary data overlaps with device data.
- Lower duplicate sensor log level to DEBUG to reduce noise when duplicate titles are safely skipped.

## [1.6.0] - 2025-11-17

### Added
- Documented the `known_inverters` metadata field across device support docs/templates so contributors can record which inverter models have been validated per devcode.
- Device support for devcode 2361 (SRNE SR-EOV24-3.5K-5KWh) with sensor mappings and operating mode normalization (thanks to @pjJedi for the CLI analysis data).
- Additional sensor definitions (inverter current, load apparent power, PV/inverter radiator temperatures, battery energy charge/discharge counters, accumulated mains load energy, daily/total battery amp-hours, etc.) so devcode-specific mappings can surface the extended telemetry in Home Assistant.
- CLI `analyze` command now pulls control-field metadata and live parameter values so contributors can map diagnostics/configuration sensors without manually querying the API.

### Changed
- README device-support section now explicitly lists the confirmed inverter pairing for devcodes 2376 (POW-HVM6.2K-48V-LIP) and 6422 (Must PH19-6048 EXP) and clarifies how the generic fallback behaves.
- DessMonitor API and config flow now mask usernames, passwords, and tokens in logs and drop unused RC4 helper to avoid leaking sensitive data.
- Sensor setup now applies devcode transformations before filtering supported types, preventing SRNE/POW-HVM data from being dropped when titles differ from the canonical names.

### Fixed
- devcode 2361 operating mode mapping now handles the "Inverter Operation" string reported by SRNE SR-EOV24 collectors so the mode appears in Home Assistant (#3).
- Battery Energy Total (Charge/Discharge) sensors use the `measurement` state class to avoid Home Assistant Recorder warnings when devices report occasional counter decreases (#3).

## [1.5.0] - 2025-11-09

### Added
- Support for DessMonitor devcode 6422 used by Must PH19-6048 EXP collectors, including operating-mode normalization (thanks to @tosstosstoss for providing analysis data)
- New sensor definitions (SOC, PV string voltages/currents, accumulated energy counters, radiator temperatures, charger enable state, etc.) so the additional metrics surface in Home Assistant

## [1.4.10] - 2025-11-05

### Fixed
- Prevent entity disappearance during network errors by properly propagating exceptions instead of silently returning empty collector list

## [1.4.9] - 2025-09-30

### Added
- Persistent token caching and refresh mechanism to reduce authentication overhead and improve reliability

### Changed
- Modularized API data flow and diagnostics for improved maintainability

### Fixed
- Deduplicated diagnostic priority sensors to prevent duplicate entity creation

## [1.4.8] - 2025-09-26

### Fixed
- Resolve 500 Internal Server Error during integration configuration that prevented users from setting up the integration
- Remove problematic nested `vol.Schema(lambda)` validators in configuration flow that caused Voluptuous serialization errors
- Move string trimming functionality to validation function to maintain proper input sanitization

## [1.4.7] - 2025-09-25

### Changed
- Documented the requirement to wait for passing CI runs before tagging releases in the commit and release guides.

### Fixed
- Adjusted integration formatting to satisfy linting so the CI pipeline succeeds.

## [1.4.6] - 2025-09-25

### Fixed
- Treat DessMonitor authentication timeouts as retryable `ConfigEntryNotReady` errors so Home Assistant keeps retrying setup instead of failing permanently.
- Handle cancelled aiohttp requests as timeouts in the DessMonitor API client to avoid silent setup crashes.

## [1.4.5] - 2025-09-25

### Changed
- Improved DessMonitor API error logging with detailed HTTP status and response diagnostics for easier troubleshooting of 500 errors.
- Added Git/GitHub workflow guide covering branching, tagging, and release process.

### Fixed
- Normalized operating mode values reported as "Mains Mode" to prevent enum sensor setup failures in Home Assistant.

## [1.4.4] - 2025-09-14

### Added
- CLI: New `sp-keys` command to query SP Key Parameters for a device, with graceful fallbacks and `--raw` output option.
- CLI Docs: Usage section for `sp-keys` with examples and notes.

### Changed
- README: Added "Supported Inverter Brands" section (PowMr, EASUN Power, MPP Solar, MUST Power, Voltronic Axpert rebrands, Fronus Solar) and improved Quick Start HACS link formatting.
- Release Guide: Added practical git log commands and branch sync guidance for preparing changelogs.

### Removed
- Deprecated `custom_components/dessmonitor/device_mappings.py` in favor of `device_support/` devcode-based architecture.

## [1.4.3] - 2025-09-05

### Fixed
- Home Assistant warnings for apparent power sensors by setting device_class to `apparent_power` when unit is `VA` (Output Apparent Power)

### Changed
- Clarified unit/device class handling for apparent power in code comments

## [1.4.2] - 2025-08-31

### Fixed
- **Security Improvements**
  - Switched from HTTP to HTTPS for all API communications
  - Removed sensitive data from debug logs (company keys, full usernames)
  - Added input validation with length limits for config flow fields
- **Code Quality**
  - Resolved all mypy type annotation errors
  - Fixed ConfigFlow domain registration issue
  - Consolidated unit constants into centralized UNITS dictionary
  - Extracted common device info logic to reduce code duplication

### Changed
- **Technical Debt Reduction**
  - Created shared utils module for common functionality
  - Improved exception handling with better context
  - Enhanced input validation for user credentials

## [1.4.1] - 2025-08-31

### Changed
- **Documentation Updates**
  - Clarified update intervals are periodic, not real-time
  - Added "Detailed Data Collection Acceleration" subscription details (￥144 per collector)
  - Updated repository description to mention solar inverters instead of energy storage
  - Added Energy-Mate and Fronus Solar to list of compatible apps
  - Improved clarity on 1-minute update requirements

## [1.4.0] - 2025-08-29

### Added
- **Brand Assets** for improved HACS integration visibility
- **Screenshots Section** with visual documentation of the integration

### Changed
- **Documentation Improvements**
  - Enhanced README with quick start guide
  - Improved structure and navigation
  - Added visual examples with screenshots

## [1.3.1] - 2025-08-25

### Fixed
- **Release Workflow** ZIP file naming mismatch with hacs.json - now correctly creates `ha-dessmonitor.zip` for HACS compatibility

## [1.3.0] - 2025-08-24

### Added
- **Enhanced CLI Tool Features**
  - Device data fallback for devices not in collectors
  - DevCode template generation with `--template` flag
  - Automatic typo detection in sensor names
  - Sensor pattern analysis (units, priorities, operating modes)
  - Debug mode with `--debug` flag for verbose logging
  - Raw JSON output with `--raw` flag for all commands
- **HACS Repository Support**
  - Complete hacs.json configuration for HACS submission
  - Status badges in README (Release, Activity, License, HACS, Hassfest)
  - One-click HACS repository installation button
  - GitHub Actions validation for HACS and Hassfest

### Changed
- **Documentation Improvements**
  - Added visual status badges to README
  - Enhanced installation instructions with HACS button
  - Updated metadata for better HACS discovery

### Fixed
- **CLI Tool** inverter online/offline status display (status=0 means online)
- **HACS Validation** country code configuration (using ALL for worldwide)

## [1.2.0] - 2025-08-24

### Added
- **DessMonitor CLI Tool** for device analysis and development (`tools/cli/`)
  - Device discovery and analysis commands
  - Real-time sensor data querying
  - DevCode analysis for creating device support configurations
  - Comprehensive documentation for contributors
- **Device Support Architecture** with extensible DevCode system
  - Automatic device classification by DevCode
  - Device-specific sensor name and value mappings
  - Support for DevCode 2376 with complete transformations
  - Template system for adding new device support
- **Docker Development Environment** (`tools/docker/`)
  - Pre-configured Home Assistant development setup
  - Auto-mounted custom components for testing
  - Easy integration testing workflow
- **Enhanced Documentation**
  - Complete CLI tool usage guide
  - Device support contribution workflow
  - Development environment setup instructions

### Changed
- **API Version Update** to 1.1.0 for improved compatibility
- **Integration Architecture** now supports device-specific transformations
- **Sensor Creation** process enhanced with DevCode-based mappings
- **Operating Mode Options** now dynamically generated from device mappings

### Fixed
- **Code Quality** improvements with resolved linting issues
- **Import Optimization** removed unused imports across modules

## [1.1.0] - 2025-08-21

### Added
- **Diagnostic sensors** for battery and inverter configuration monitoring
  - Output Priority sensor (SBU/SUB/UTI/SOL settings)
  - Charger Source Priority sensor (PV First/Utility First/etc.)
  - Output Voltage Setting sensor (configured voltage target)
- **Energy tracking sensors** for better Home Assistant Energy Dashboard integration
  - Total PV Power (kW) - real-time solar output per inverter
  - Energy Today (kWh) - daily energy production per inverter
  - Energy Total (kWh) - lifetime energy production per inverter
- **Additional measurement sensors**
  - AC Charging Power and Current
  - PV Charging Power and Current
  - Output Apparent Power (VA)
- **Device diagnostics support** for advanced troubleshooting
- **Comprehensive documentation** with automation examples and diagnostic sensor usage

### Changed
- **Diagnostic sensors are disabled by default** to keep dashboards clean
- **Improved README** with detailed sensor descriptions and setup instructions
- **Enhanced API data processing** to support summary/total sensors from webQueryDeviceEs
- **Better device naming** and sensor organization

### Technical
- **New diagnostics.py platform** for configuration sensors (disabled by default)
- **Extended API client** with device summary data and control field support
- **Improved data coordinator** with control field caching and summary data integration
- **Enhanced sensor mapping** for text-based sensors (enum device class support)
- **Code cleanup** - removed all comment lines for cleaner codebase

## [1.0.0] - 2025-08-20

### Added
- Initial release of DessMonitor Home Assistant integration
- Support for multiple inverter/collector monitoring
- Real-time sensor data: power, voltage, current, frequency, temperature
- UI-based configuration with Home Assistant config flow
- Automatic device discovery via DessMonitor API
- Configurable update intervals (1-60 minutes)
- Secure token-based authentication with 7-day renewal
- Binary sensors for device status and operating mode
- Energy Dashboard integration compatibility
- Comprehensive error handling and logging
- Support for device naming with PN identifiers
- Duplicate sensor prevention
- HACS marketplace compatibility

### Technical
- SHA-1 signature-based API authentication
- Pagination support for multi-device discovery
- Async/await architecture for Home Assistant compatibility
- Complete GitHub Actions CI/CD pipeline
- Code quality enforcement (Black, isort, flake8)
- Hassfest and HACS validation

[Unreleased]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.2.0...HEAD
[3.2.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.1.0...v3.2.0
[3.2.0-rc.12]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.2.0-rc.11...v3.2.0-rc.12
[3.2.0-rc.11]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.2.0-rc.10...v3.2.0-rc.11
[3.2.0-rc.10]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.2.0-rc.9...v3.2.0-rc.10
[3.2.0-rc.9]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.2.0-rc.8...v3.2.0-rc.9
[3.2.0-rc.8]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.2.0-rc.7...v3.2.0-rc.8
[3.2.0-rc.7]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.2.0-rc.6...v3.2.0-rc.7
[3.2.0-rc.6]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.2.0-rc.5...v3.2.0-rc.6
[3.2.0-rc.5]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.2.0-rc.4...v3.2.0-rc.5
[3.2.0-rc.4]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.2.0-rc.3...v3.2.0-rc.4
[3.2.0-rc.3]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.2.0-rc.2...v3.2.0-rc.3
[3.2.0-rc.2]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.2.0-rc.1...v3.2.0-rc.2
[3.2.0-rc.1]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.1.0...v3.2.0-rc.1
[3.1.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.0.0...v3.1.0
[3.1.0-rc.2]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.1.0-rc.1...v3.1.0-rc.2
[3.1.0-rc.1]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.0.0...v3.1.0-rc.1
[3.0.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.8.0...v3.0.0
[3.0.0-rc.3]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.0.0-rc.2...v3.0.0-rc.3
[3.0.0-rc.2]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v3.0.0-rc.1...v3.0.0-rc.2
[3.0.0-rc.1]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.8.0...v3.0.0-rc.1
[2.8.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.7.0...v2.8.0
[2.8.0-rc.2]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.8.0-rc.1...v2.8.0-rc.2
[2.8.0-rc.1]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.7.0...v2.8.0-rc.1
[2.7.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.6.0...v2.7.0
[2.7.0-rc.2]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.7.0-rc.1...v2.7.0-rc.2
[2.7.0-rc.1]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.6.0...v2.7.0-rc.1
[2.6.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.5.0...v2.6.0
[2.6.0-rc.5]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.6.0-rc.4...v2.6.0-rc.5
[2.6.0-rc.4]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.6.0-rc.3...v2.6.0-rc.4
[2.6.0-rc.3]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.6.0-rc.2...v2.6.0-rc.3
[2.6.0-rc.2]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.6.0-rc.1...v2.6.0-rc.2
[2.6.0-rc.1]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.5.0...v2.6.0-rc.1
[2.5.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.4.0...v2.5.0
[2.5.0-rc.1]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.4.0...v2.5.0-rc.1
[2.4.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.3.0...v2.4.0
[2.4.0-rc.3]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.4.0-rc.2...v2.4.0-rc.3
[2.4.0-rc.2]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.4.0-rc.1...v2.4.0-rc.2
[2.4.0-rc.1]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.3.0...v2.4.0-rc.1
[2.3.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.9.0...v2.0.0
[1.9.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.8.0...v1.9.0
[1.8.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.7.0...v1.8.0
[1.7.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.6.0...v1.7.0
[1.6.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.4.10...v1.5.0
[1.4.10]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.4.9...v1.4.10
[1.4.9]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.4.8...v1.4.9
[1.4.8]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.4.7...v1.4.8
[1.4.7]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.4.6...v1.4.7
[1.4.6]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.4.5...v1.4.6
[1.4.5]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.4.4...v1.4.5
[1.4.4]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.4.3...v1.4.4
[1.1.0]: https://github.com/andreas-glaser/ha-dessmonitor/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/andreas-glaser/ha-dessmonitor/releases/tag/v1.0.0
