"""Dates follow the Home Assistant time zone, not UTC.

Fixed calendar dates (meteorological seasons, traditional festivals) start at
local midnight (issue #14). Day counters compare local calendar days and are
refreshed at 00:00:00 local time, never a second earlier (issue #15). Each case
freezes a UTC instant and checks what the sensors report in a given time zone.
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from freezegun import freeze_time
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

sys.path.insert(0, str(Path(__file__).parent.parent / "custom_components"))

from solsticehub import calculations as calc  # noqa: E402
from solsticehub.const import DOMAIN  # noqa: E402

MET_NORTH = {
    "name": "Met N",
    "device_type": "four_seasons",
    "hemisphere": "northern",
    "mode": "meteorological",
}
MET_SOUTH = {**MET_NORTH, "name": "Met S", "hemisphere": "southern"}
CQ_TRADITIONAL = {
    "name": "CQ Trad",
    "device_type": "cross_quarter",
    "hemisphere": "northern",
    "mode": "traditional",
    "naming": "system",
}


async def _setup(hass: HomeAssistant, time_zone: str, data: dict, frozen: str) -> MockConfigEntry:
    await hass.config.async_set_time_zone(time_zone)
    entry = MockConfigEntry(domain=DOMAIN, data=data, unique_id=data["name"].lower(), version=1)
    entry.add_to_hass(hass)
    with freeze_time(frozen):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


def _state(hass: HomeAssistant, entry: MockConfigEntry, suffix: str):
    for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        if e.unique_id.endswith(suffix):
            return hass.states.get(e.entity_id)
    raise AssertionError(f"no entity with suffix {suffix}")


@pytest.mark.parametrize(
    ("time_zone", "frozen_utc", "data", "season", "next_change_utc"),
    [
        # New York, 28 Feb 19:30 local: still winter, spring starts at local midnight (05:00 UTC)
        ("America/New_York", "2027-03-01 00:30:00+00:00", MET_NORTH, "winter", "2027-03-01T05:00:00+00:00"),
        # Sydney, 1 Mar 09:00 local: autumn already (started 13:00 UTC the day before)
        ("Australia/Sydney", "2027-02-28 22:00:00+00:00", MET_SOUTH, "autumn", "2027-05-31T14:00:00+00:00"),
        # Berlin, 1 Mar 00:30 local: spring (started 23:00 UTC the day before)
        ("Europe/Berlin", "2027-02-28 23:30:00+00:00", MET_NORTH, "spring", "2027-05-31T22:00:00+00:00"),
    ],
)
async def test_meteorological_seasons_start_at_local_midnight(
    hass: HomeAssistant, time_zone, frozen_utc, data, season, next_change_utc
) -> None:
    entry = await _setup(hass, time_zone, data, frozen_utc)
    assert _state(hass, entry, "current_season").state == season
    assert _state(hass, entry, "next_season_change").state == next_change_utc


async def test_traditional_festivals_start_at_local_midnight(hass: HomeAssistant) -> None:
    """New York, 31 Oct 21:00 local: Samhain has not started yet."""
    entry = await _setup(hass, "America/New_York", CQ_TRADITIONAL, "2026-11-01 01:00:00+00:00")
    period = _state(hass, entry, "current_period")
    assert period.state == "mabon"
    assert _state(hass, entry, "next_period_change").state == "2026-11-01T04:00:00+00:00"


async def test_local_midnight_on_a_day_without_midnight(hass: HomeAssistant) -> None:
    """Chile, 5 Sep 2027: DST starts at 00:00, so the day begins at 01:00 local."""
    await hass.config.async_set_time_zone("America/Santiago")
    assert calc.local_midnight(2027, 9, 5) == datetime(2027, 9, 5, 4, tzinfo=timezone.utc)
    assert calc.local_midnight(2027, 9, 4) == datetime(2027, 9, 4, 4, tzinfo=timezone.utc)


# --------------------------------------------------------------------------- #
# Day counters use the local calendar date (issue #15)
# --------------------------------------------------------------------------- #

ASTRO_NORTH = {**MET_NORTH, "name": "Astro N", "mode": "astronomical"}
CQ_ASTRO = {**CQ_TRADITIONAL, "name": "CQ Astro", "mode": "astronomical"}
CHINESE_24 = {
    "name": "Chinese",
    "device_type": "chinese",
    "hemisphere": "northern",
    "scope": "all_24",
    "naming": "system",
}


async def test_days_until_counts_local_calendar_days(hass: HomeAssistant) -> None:
    """Berlin, 5 Mar 2027 00:00:30 local (still 4 Mar in UTC): 15 days to the equinox on 20 Mar."""
    entry = await _setup(hass, "Europe/Berlin", ASTRO_NORTH, "2027-03-04 23:00:30+00:00")
    assert _state(hass, entry, "spring_equinox").attributes["days_until"] == 15


@pytest.mark.parametrize(
    ("frozen_utc", "trend"),
    [
        ("2027-06-20 22:00:30+00:00", "solstice_today"),  # 21 Jun 00:00:30 Berlin, solstice day
        ("2027-06-21 22:00:30+00:00", "days_getting_shorter"),  # 22 Jun 00:00:30 Berlin
    ],
)
async def test_solstice_today_follows_local_date(hass: HomeAssistant, frozen_utc, trend) -> None:
    entry = await _setup(hass, "Europe/Berlin", ASTRO_NORTH, frozen_utc)
    assert _state(hass, entry, "daylight_trend").state == trend


async def test_period_age_counts_local_calendar_days(hass: HomeAssistant) -> None:
    """Tokyo, 10 Nov 2027 00:00:30 local: Samhain started 8 Nov 10:01 local, so day 2."""
    entry = await _setup(hass, "Asia/Tokyo", CQ_ASTRO, "2027-11-09 15:00:30+00:00")
    period = _state(hass, entry, "current_period")
    assert period.state == "samhain"
    assert period.attributes["period_age"] == 2


async def test_term_age_and_days_until_count_local_calendar_days(hass: HomeAssistant) -> None:
    """Tokyo, 10 Nov 2027: Lidong since 8 Nov local (day 2), Xiaoxue on 23 Nov local (13 days)."""
    entry = await _setup(hass, "Asia/Tokyo", CHINESE_24, "2027-11-09 15:00:30+00:00")
    term = _state(hass, entry, "current_term")
    assert term.state == "lidong"
    assert term.attributes["term_age"] == 2
    assert _state(hass, entry, "next_term_change").attributes["days_until"] == 13


async def test_last_start_is_the_local_date(hass: HomeAssistant) -> None:
    """New York: the 2026 autumn equinox (23 Sep 00:05 UTC) happened on 22 Sep local time."""
    entry = await _setup(hass, "America/New_York", ASTRO_NORTH, "2026-10-01 12:00:00+00:00")
    assert _state(hass, entry, "autumn_equinox").attributes["last_start"] == "2026-09-22"


async def test_midnight_refresh_moves_the_day_counters(hass: HomeAssistant, freezer) -> None:
    """Berlin, 4 Mar 2027 23:30 local: 16 days to the equinox. At 00:00:00 local it is 15.

    The refresh must run at local midnight (23:00 UTC) and count from 5 Mar,
    although the UTC date is still 4 Mar (issue #15).
    """
    freezer.move_to("2027-03-04 22:30:00+00:00")
    await hass.config.async_set_time_zone("Europe/Berlin")
    entry = MockConfigEntry(domain=DOMAIN, data=ASTRO_NORTH, unique_id="astro n", version=1)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    before = _state(hass, entry, "spring_equinox")
    assert before.attributes["days_until"] == 16

    midnight = datetime(2027, 3, 4, 23, 0, 0, tzinfo=timezone.utc)  # 5 Mar 00:00:00 Berlin
    freezer.move_to(midnight)
    async_fire_time_changed(hass, midnight)
    await hass.async_block_till_done()
    after = _state(hass, entry, "spring_equinox")
    assert after.attributes["days_until"] == 15
    assert after.last_updated == midnight

    # After unloading, the next midnight no longer refreshes anything
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    next_midnight = midnight + timedelta(days=1)
    freezer.move_to(next_midnight)
    async_fire_time_changed(hass, next_midnight)
    await hass.async_block_till_done()
    assert _state(hass, entry, "spring_equinox").state == "unavailable"
