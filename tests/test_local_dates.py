"""Fixed calendar dates follow the Home Assistant time zone (issue #14).

Meteorological seasons and traditional cross-quarter festivals start at local
midnight, not at 00:00 UTC. Each case freezes a UTC instant and checks what the
sensors report in a given time zone.
"""

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from freezegun import freeze_time
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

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
