# Technical Reference: SolsticeHub

**Version:** 2.3.0
**Stand:** November 2026
**Target Platform:** Home Assistant Custom Integration
**Development Language:** English (code, comments, variables)
**Translations:** English (fallback), German, Dutch
**Repository:** https://github.com/moerk-o/SolsticeHub

---

## 1. Project Overview

### 1.1 Purpose

SolsticeHub provides sun-based calendar information as Home Assistant sensors.
It goes beyond the core `season` integration by offering several calendar
systems, precise event timestamps, countdowns and daylight-trend tracking — all
calculated locally with PyEphem.

SolsticeHub is the renamed successor of the **Solstice Season** integration
(domain `solstice_season`, v1.x). See the ADR in [5.12](#512-adr-domain-rename-to-solsticehub).

### 1.2 Device Types

Each config entry creates exactly one device of a chosen type:

| Device type (`device_type`) | Domain value | Description |
|-----------------------------|--------------|-------------|
| Four Seasons | `four_seasons` | Astronomical or meteorological seasons |
| Cross-Quarter / Celtic | `cross_quarter` | Wheel of the Year (eight festivals) |
| Chinese Solar Terms | `chinese` | 24 (or 8 major) solar terms |

Every device additionally exposes the **shared base-data sensors**
(`solar_longitude`, `daylight_trend`, `next_daylight_trend_change`) — see
[5.11](#511-adr-base-data-folded-into-every-calendar-device).

### 1.3 Naming Convention

- **Domain:** `solsticehub`
- **Entity prefix:** the user-defined device name (e.g. "Home" → `sensor.home_*`)

---

## 2. Calculation Fundamentals

### 2.1 Astronomical vs. Meteorological (Four Seasons)

Astronomical seasons begin at the exact equinoxes/solstices (PyEphem, to the
minute; dates vary by a few hours each year). Meteorological seasons begin on
fixed calendar dates (1 March/June/September/December), offset by six months in
the southern hemisphere.

### 2.2 Hemisphere Mapping

The astronomical events are global, but their seasonal meaning is reversed
between hemispheres:

| Event | Northern | Southern |
|-------|----------|----------|
| March Equinox | Spring | Autumn |
| June Solstice | Summer | Winter |
| September Equinox | Autumn | Spring |
| December Solstice | Winter | Summer |

### 2.3 Daylight Trend

After the December solstice days get longer; after the June solstice they get
shorter — physically true for both hemispheres (the southern interpretation is
inverted). The daylight trend therefore always uses the astronomical solstices,
regardless of the configured calendar or mode.

### 2.4 Cross-Quarter Days

The four cross-quarter points sit midway between the solstices and equinoxes. In
**astronomical** mode they are found by solving for the Sun's ecliptic longitude
(315°, 45°, 135°, 225°) via binary search; in **traditional** mode the fixed
Celtic dates (1 Feb/May/Aug/Nov) are used. Solstices/equinoxes are always
astronomical.

### 2.5 Chinese Solar Terms

The 24 solar terms are 15°-spaced ecliptic-longitude points, found by the same
binary search. The "8 major" scope keeps only the seasonal markers (the four
"start of season" terms plus the equinoxes/solstices).

---

## 3. Entities

### 3.1 Shared base-data sensors (all device types)

| Key | Device class | Notes |
|-----|--------------|-------|
| `solar_longitude` | — (measurement, °) | Diagnostic, `entity_registry_enabled_default=False` |
| `daylight_trend` | enum | `days_getting_longer` / `days_getting_shorter` / `solstice_today` |
| `next_daylight_trend_change` | timestamp | Attributes: `days_until`, `event_type` |

### 3.2 Four Seasons

| Key | Device class | Attributes |
|-----|--------------|-----------|
| `current_season` | enum | `mode`, `hemisphere`, `season_age`, `season_progress` |
| `spring_equinox` / `summer_solstice` / `autumn_equinox` / `winter_solstice` | timestamp | `days_until`, `last_start` |
| `next_season_change` | timestamp | `days_until`, `event_type` |

### 3.3 Cross-Quarter

| Key | Device class | Attributes |
|-----|--------------|-----------|
| `current_period` | enum | `mode`, `period_age`, `events` |
| `next_period_change` | timestamp | `days_until`, `event_type` |

### 3.4 Chinese Solar Terms

| Key | Device class | Attributes |
|-----|--------------|-----------|
| `current_term` | enum | `scope`, `term_age`, `events` |
| `next_term_change` | timestamp | `days_until`, `event_type` |

---

## 4. ConfigFlow

Multi-step, UI-only:

1. **user** — device type only (rendered as radio buttons).
2. Device-specific step (`four_seasons` / `cross_quarter` / `chinese`) collecting
   the options from the README configuration table. The hemisphere is fixed at
   this point (no runtime changes); Cross-Quarter and Chinese default to
   northern.

The instance name is not asked in the flow: the device name defaults to the
type-plus-mode label from `device.device_model` and the user sets it in Home
Assistant's standard final "name and assign area" step. No unique ID is set, so
multiple instances of the same type are allowed.

### 4.1 Language handling

Three independent layers, each with a different language source:

| Layer | Example | Language follows | Mechanism |
|-------|---------|------------------|-----------|
| Entity ID | `sensor.four_seasons_astronomical_current_season` | none — always fully English | explicit `self.entity_id` from `device.english_object_id` |
| Entity display name | "Current Season" / "Aktuelle Jahreszeit" | viewing user (live) | `translation_key` + `_attr_has_entity_name` |
| Default instance name | "Four Seasons (Astronomical)" / "Vier Jahreszeiten (Astronomisch)" | system language at setup | `device_model(..., hass.config.language)`, English fallback |

`device.device_model` is the single source for the localized default name *and*
the device `model`. The default name is built in the system language
(`hass.config.language`) because config entry titles and device names are stored
strings HA does not re-translate. The device `model`, by contrast, is a stable
identifier and is always English (`device_model` called without a language) —
like a hardware model number, it is not localized.

**Entity IDs are fully English and decoupled from the device name.** With
`_attr_has_entity_name` alone, HA would build the entity_id as
`{device_name} {entity_name}` — both parts localized (e.g.
`sensor.vier_jahreszeiten_astronomisch_aktuelle_jahreszeit`), which would differ
per language and break automations. Instead each sensor sets `self.entity_id`
explicitly in `__init__` from `device.english_object_id` — the English device
type/mode label plus the English sensor key (`four_seasons_astronomical_current_season`).
The display name still follows the viewing user's language via `translation_key`;
only the entity_id is forced English. (No registry migration is provided — v2.0
is a remove-and-re-add upgrade, so entities are recreated with the new IDs.)

**Naming styles select the translation key.** The Cross-Quarter and Chinese
enum sensors respect the configured naming option by switching the entity's
`translation_key` in `__init__` (`_attr_translation_key`): `current_period` vs.
`current_period_celtic`, and `current_term` vs. `current_term_pinyin` /
`current_term_hanzi`. The "system" style maps to the base key with
language-dependent descriptive state names; the Celtic/Pinyin/Hanzi keys carry
identical state names in every translation file, making those styles
language-independent. The enum state values themselves are always the English
keys, so only the displayed names change (issue #10 regression: the option was
stored but never applied).

---

## 5. Technical Reference

### 5.1 Project Language & Code Style

English throughout. Type hints everywhere, Google-style docstrings, formatted
and linted with `ruff`.

### 5.2 File Structure

```
custom_components/solsticehub/
├── __init__.py                  # entry setup/unload, routes by device type
├── config_flow.py               # multi-step config flow
├── const.py                     # constants (domain, device types, keys, icons)
├── device.py                    # device_model (name/model label) + english_object_id (entity IDs)
├── calculations.py              # all astronomical calculations (pure functions)
├── manifest.json
├── coordinator.py               # Four Seasons coordinator
├── cross_quarter_coordinator.py
├── chinese_coordinator.py
├── sensor.py                    # platform entry + Four Seasons sensors
├── base_sensor.py               # shared base-data sensor descriptions (factory)
├── cross_quarter_sensor.py
├── chinese_sensor.py
├── brand/                       # local brand images (icon.png, icon@2x.png)
└── translations/                # en, de, nl
```

### 5.3 DataUpdateCoordinator

Each device type has its own coordinator. They share one pattern: no
`update_interval`; a daily refresh at 00:00:00 local time registered with
`async_track_time_change`, plus a one-shot update at the exact next change
moment via `async_track_point_in_time` (see §5.5). Calculations run in the
executor. `async_unload` cancels both listeners.

Each coordinator is constructed with its config entry and stored in
`entry.runtime_data` (typed as `SolsticeHubConfigEntry` in `__init__.py`), so
Home Assistant drops it with the entry; the sensor platform reads it from
there. The platform sets `PARALLEL_UPDATES = 0`: entities only read coordinator
data.

### 5.4 Device Registration

One device per config entry, identified by `entry_id`. Model reflects the device
type and mode (e.g. "Four Seasons (Astronomical)"). Manufacturer "SolsticeHub",
software version from `manifest.json`.

### 5.5 Time Handling

All times are computed and stored in UTC; Home Assistant converts for display.

Two kinds of events differ in what "when" means:

- **Astronomical events** (equinoxes, solstices, astronomical cross-quarters,
  solar terms) are exact instants, the same everywhere. They are used as
  computed, in UTC.
- **Fixed calendar dates** (meteorological season starts, traditional
  cross-quarter festivals on 1 February/May/August/November) mean the whole
  local day. They start at midnight in the Home Assistant time zone
  (`calculations.local_midnight`, built on `dt_util.start_of_local_day`) and
  are then stored as UTC. On a day without a local midnight (DST starting at
  00:00) they start at the first instant of that day. Before v2.1 they were
  taken as 00:00 UTC, so users outside UTC saw them switch at the wrong hour
  (issue #14).

Day counters (`days_until`, `season_age`, `period_age`, `term_age`,
`last_start`, the `solstice_today` trend) compare calendar dates in the Home
Assistant time zone (`calculations.local_date`), never UTC dates. The
coordinators refresh them once a day at 00:00:00 local time through
`async_track_time_change`, which follows the time zone (DST included) and never
fires early; a second refresh runs at the exact instant of the next event.
Before v2.1 the daily refresh was a coordinator `update_interval`, which Home
Assistant may run up to a second early. Once it had fired at 23:59:59 it stayed
there every night, so all counters were computed with yesterday's date and
lagged one day (issue #15).

### 5.6 Brands

Brand images are bundled locally in `custom_components/solsticehub/brand/`
(supported since Home Assistant 2026.3), so no `home-assistant/brands` PR is
needed for the new domain. Only `icon.png` (256²) and `icon@2x.png` (512²) are
shipped; a square logo is left out on purpose, Home Assistant falls back to the
icon for it.

### 5.7 Translations

`translation_key` per sensor; one JSON file per language under `translations/`.

### 5.8 manifest.json

`domain=solsticehub`, `integration_type=service`, `iot_class=calculated`,
`requirements=["ephem>=4.1.0"]`, `categories=["weather_alerts",
"helpers.calculate_value"]` (the "Add integration" dialog groups integrations
by category since Home Assistant 2026.11; next to Sun/Moon first, next to
Season second). Keys after `domain`/`name` are alphabetical (hassfest).

`hacs.json` sets `homeassistant: 2025.4.0` as the minimum version:
`SensorStateClass.MEASUREMENT_ANGLE`, used for `solar_longitude`, exists since
2025.4. Raise it whenever a newer Home Assistant API is adopted.

### 5.9 Testing

100% coverage is the goal (see TESTING_GUIDE). Tests live in `tests/` and load
the integration directly from `custom_components/solsticehub` — see the ADR in
[5.13](#513-adr-test-integration-loading-single-source). A handful of defensive
"should never happen" fallback lines in `calculations.py` are unreachable by
construction and are the only intentional coverage gaps.

The tests use `pytest-homeassistant`, the official test package published from
the Home Assistant core repository. Its version is the Home Assistant version it
tests against (`requirements-test.txt`), so both are upgraded together; it needs
Python 3.14. It replaced the community package
`pytest-homeassistant-custom-component`, which stopped at Home Assistant 2026.10.4.

### 5.10 ADR: Device-type architecture

**Decision:** Each config entry creates one device with its own coordinator,
selected via a `device_type` in the config flow. No shared/singleton state.

**Context:** v2.0 introduced multiple calendar systems. An earlier prototype
(`v2-base-device` branch) used a singleton "Base Device" shared across instances,
with tracking sets and a device-registry listener.

**Why this approach:** The singleton was hard to reason about and clean up
(when is it removed? which entry owns it?). A 1:1 entry→coordinator→device model
is simple, has no cross-entry state, and needs no cleanup logic.

**Alternatives considered:**
- Singleton base device — rejected as too complex (magic creation/removal).
- One device with everything — rejected; users want to pick a calendar.

**Consequences:** Adding a calendar system is a self-contained coordinator +
sensor module + a config-flow step. Multiple devices may duplicate the shared
sun-data sensors (see 5.11).

### 5.11 ADR: Base data folded into every calendar device

**Decision:** The daylight-trend and solar-longitude sensors are part of every
calendar device, not a separate "Base Data" device.

**Context:** A short-lived v2.0 design had a separate `base_data` device type
providing `solar_longitude` / `daylight_trend` / `next_daylight_trend_change`,
factored out because the trend is calendar-independent physics.

**Why this approach:** As a separate device it was a category error in the
device-type dropdown (it is not a calendar), its only unique sensor
(`solar_longitude`) is disabled by default, and it forced users who just want
"season + is the day getting longer" to create two devices — a regression from
v1.x. Folding the trend back in restores the single-device experience.

**Consequences:** Users running several same-hemisphere calendars get duplicate
trend sensors; these are harmless and can be disabled per entity. Auto-disabling
only duplicates would require cross-entry coordination — exactly the complexity
5.10 removed — so it was rejected. The fields are computed once via
`calculate_base_data()` and merged into each coordinator's data.

### 5.12 ADR: Domain rename to solsticehub

**Decision:** Rename the integration to **SolsticeHub** (domain `solsticehub`,
repo `SolsticeHub`), shipped as a major version (v2.0.0).

**Context:** The project was renamed for branding. Home Assistant matches config
entries by domain and offers no cross-domain migration (`async_migrate_entry`
only migrates data within a domain).

**Why this approach:** A clean, consistent end state (domain, repo, display name
all aligned) is worth a one-time break, and the user base is smallest now. The
GitHub repo is renamed in place (GitHub + HACS keep redirects), preserving
stars/issues/releases and the HACS-default listing.

**Consequences:** Existing users must remove the old integration and add the new
one (documented in RELEASENOTES.md and the README migration section). The old
`custom_components/solstice_season` folder is orphaned on their systems until
removed.

### 5.13 ADR: Test integration loading (single source)

**Decision:** Tests load the integration directly from
`custom_components/solsticehub`; there is no `tests/custom_components` copy and no
sync script. `conftest.py` drops the cached top-level `custom_components` module
so Home Assistant re-resolves it as a namespace package including the project's
directory.

**Context:** The test package ships its own
`testing_config/custom_components` (`pytest-homeassistant-custom-component`
when this was decided, and its successor `pytest-homeassistant` as well),
which gets cached as the top-level
`custom_components` module, so HA could not find `solsticehub`. The
TESTING_GUIDE's `tests/custom_components` copy pattern also splits coverage
across two locations (the copy executes, the source is measured → 0%).

**Why this approach:** Dropping the cache in `conftest.py` lets HA discover the
real source directory, giving a single source of truth and honest coverage. It
also removes the sync-drift risk the copy pattern warns about.

**Consequences:** This is a deliberate deviation from TESTING_GUIDE §3.7.1 (no
`tests/custom_components/`, no `sync_and_test.sh`). The rationale is the cache
collision above; the guide's mechanism does not work cleanly with these test
packages for this project.

### 5.14 ADR: Naming and language handling

**Decision:** Three independent naming layers, each with its own language source
(see §4.1 for the mechanics):
- **Entity IDs** are built explicitly from `device.english_object_id` — always
  fully English, decoupled from the device name (`four_seasons_astronomical_current_season`).
- **Entity display names** follow the viewing user's language via `translation_key`.
- **The default instance name** is localized to the system language at setup
  (`device_model(..., hass.config.language)`); the device **model** is the same
  label but always English.

The config flow does not ask for a name (device type only, as radio buttons);
the user names the device in HA's standard final step.

**Context:** On a German system the entity IDs came out German
(`sensor.vier_jahreszeiten_astronomisch_current_season`). Entity IDs are
referenced by automations and dashboards and must not depend on the language.
The display name, however, should be localized for the user.

**Why this approach:** `suggested_object_id` only fixes the ID *suffix* — with
`has_entity_name`, HA still prepends the localized device name. Setting
`self.entity_id` explicitly from an English label is the only way to get a fully
English ID while keeping the display name localized. The model is treated like a
hardware model number (stable, English); only the human-facing default name is
localized. This mirrors the WhenHub integration's proven design.

**Consequences:** Entity IDs no longer reflect a custom device name — renaming a
device does not change its entity IDs (they stay type-based English). Multiple
instances of the same type/mode share the ID base and get `_2`, `_3` suffixes
from the registry. No registry migration is provided; v2.0 is a remove-and-re-add
upgrade. A full subentry-based architecture (one service per type) was considered
and set aside (would raise the minimum HA/Python version).

---

## 6. Resources

| Topic | Link |
|-------|------|
| HA Developer Docs | https://developers.home-assistant.io/ |
| ConfigFlow | https://developers.home-assistant.io/docs/config_entries_config_flow_handler/ |
| DataUpdateCoordinator | https://developers.home-assistant.io/docs/integration_fetching_data/ |
| Local brand images | https://developers.home-assistant.io/blog/2026/02/24/brands-proxy-api/ |
| PyEphem | https://rhodesmill.org/pyephem/ |
| Season (HA Core) | https://github.com/home-assistant/core/tree/dev/homeassistant/components/season |

---

## 7. Release Process

See RELEASE_GUIDE. SolsticeHub is distributed via HACS as a ZIP asset
(`solsticehub.zip`, built by `release.yml`). RELEASENOTES.md is the rolling
changelog for the v2.x line; v1.x history is archived in RELEASENOTES_v1.md.

---

## 8. Version History

| Doc version | Date | Change |
|-------------|------|--------|
| 2.3.0 | November 2026 | §5.5: fixed calendar dates start at local midnight, astronomical events stay exact UTC instants (issue #14); day counters on the local date, daily refresh via `async_track_time_change` (issue #15) |
| 2.2.0 | November 2026 | §5.3: coordinators in `entry.runtime_data`, `PARALLEL_UPDATES`; §5.6: no logo; §5.8: manifest categories, minimum HA 2025.4 (angle state class for solar longitude) |
| 2.1.1 | November 2026 | §5.9, §5.13: tests moved to the official `pytest-homeassistant` package (Python 3.14); ADR 5.13 still applies |
| 2.1.0 | August 2026 | Naming styles: translation-key switching for Cross-Quarter/Chinese enum sensors (issue #10 fix) |
| 2.0.0 | June 2026 | Rewrite for SolsticeHub: device-type architecture, Cross-Quarter & Chinese calendars, shared base data, ADRs, domain rename, test-loading deviation |
| 1.5.0 | December 2025 | Final Solstice Season (v1.x) reference |
