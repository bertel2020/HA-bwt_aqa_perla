"""Tests for the polling coordinator."""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.bwt_aqa_perla.protocol import (
    FAST_SPECS,
    SLOW_SPECS,
    BwtProtocolError,
)

from .conftest import FakeClient


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_first_poll_reads_all_values_then_only_fast_ones(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    assert client.calls[0] == [s.key for s in FAST_SPECS + SLOW_SPECS]

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20))
    await hass.async_block_till_done()
    assert client.calls[1] == [s.key for s in FAST_SPECS]


async def test_connection_error_raises_update_failed_and_counts(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    coordinator = tcp_entry.runtime_data.coordinator
    client.fail = True
    closed = client.closed

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert coordinator.failed_polls == 1
    assert client.closed == closed + 1


async def test_protocol_error_raises_update_failed(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    coordinator = tcp_entry.runtime_data.coordinator

    async def broken(specs):
        raise BwtProtocolError("bad frame")

    client.async_read = broken  # type: ignore[method-assign]
    with pytest.raises(UpdateFailed, match="bad frame"):
        await coordinator._async_update_data()
    assert coordinator.failed_polls == 1
