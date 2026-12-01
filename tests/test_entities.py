"""Setup, entity and diagnostics tests."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.bwt_aqa_perla.const import DOMAIN
from custom_components.bwt_aqa_perla.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.bwt_aqa_perla.sensor import (
    SENSOR_DESCRIPTIONS,
    BwtAqaPerlaSensor,
)

from .conftest import FakeClient


def _entity_id(hass: HomeAssistant, entry: MockConfigEntry, platform: str, key: str):
    return er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{entry.entry_id}_{key}"
    )


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_sensors_use_reported_values(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)

    water = hass.states.get(
        _entity_id(hass, tcp_entry, "sensor", "total_water_consumption")
    )
    assert water.state == "5000"
    device_type = hass.states.get(_entity_id(hass, tcp_entry, "sensor", "device_type"))
    assert device_type.state == "type_12"
    percent = hass.states.get(
        _entity_id(hass, tcp_entry, "sensor", "remaining_capacity_percent_column_1")
    )
    assert percent.state == "75.0"
    version = hass.states.get(
        _entity_id(hass, tcp_entry, "sensor", "software_version_power_electronics")
    )
    assert version.state == "3.94"


async def test_unreported_and_unused_values_get_no_entity(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)

    # Optional command the device did not answer.
    assert _entity_id(hass, tcp_entry, "sensor", "peak_flow_today") is None
    # Column 2 has a nominal capacity of 0, so no percentage exists.
    assert (
        _entity_id(hass, tcp_entry, "sensor", "remaining_capacity_percent_column_2")
        is None
    )


async def test_regeneration_binary_sensor(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    client.values["regeneration_step"] = 0x82  # step 2 with flag bit 7 set
    await _setup(hass, tcp_entry)

    entity_id = _entity_id(hass, tcp_entry, "binary_sensor", "regeneration_active")
    assert hass.states.get(entity_id).state == "on"
    step = hass.states.get(_entity_id(hass, tcp_entry, "sensor", "regeneration_step"))
    assert step.state == "step_2"
    assert step.attributes["flag_bit_7"] is True
    column = hass.states.get(
        _entity_id(hass, tcp_entry, "sensor", "regenerating_column")
    )
    assert column.state == "column_2"


async def test_regeneration_binary_sensor_ignores_operation_and_t_steps(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    client.values["regeneration_step"] = 17  # T-Power On
    await _setup(hass, tcp_entry)
    entity_id = _entity_id(hass, tcp_entry, "binary_sensor", "regeneration_active")
    assert hass.states.get(entity_id).state == "off"

    client.values["regeneration_step"] = 0
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20))
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "off"

    client.values["regeneration_step"] = 10
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=40))
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "on"


async def test_service_regeneration_counter_is_total_increasing(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    client.values["regeneration_count_since_service"] = 4
    await _setup(hass, tcp_entry)
    state = hass.states.get(
        _entity_id(hass, tcp_entry, "sensor", "regeneration_count_since_service")
    )
    assert state.attributes["state_class"] == "total_increasing"


async def test_failed_poll_marks_entities_unavailable_then_recovers(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    entity_id = _entity_id(hass, tcp_entry, "sensor", "total_water_consumption")

    client.fail = True
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20))
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "unavailable"

    client.fail = False
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=40))
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "5000"


async def test_unload_closes_client(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    closed = client.closed
    assert await hass.config_entries.async_unload(tcp_entry.entry_id)
    assert tcp_entry.state is ConfigEntryState.NOT_LOADED
    assert client.closed == closed + 1


async def test_failed_setup_closes_the_connection(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    client.fail = True
    tcp_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(tcp_entry.entry_id)
    await hass.async_block_till_done()
    assert tcp_entry.state is ConfigEntryState.SETUP_RETRY
    assert client.closed >= 1


async def test_unknown_device_type_and_step_give_unknown_state(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    client.values["device_type"] = 99
    client.values["regeneration_step"] = 45
    await _setup(hass, tcp_entry)

    assert (
        hass.states.get(_entity_id(hass, tcp_entry, "sensor", "device_type")).state
        == "unknown"
    )
    assert (
        hass.states.get(
            _entity_id(hass, tcp_entry, "sensor", "regeneration_step")
        ).state
        == "unknown"
    )
    binary = _entity_id(hass, tcp_entry, "binary_sensor", "regeneration_active")
    assert hass.states.get(binary).state == "off"


async def test_optional_sensor_appears_when_the_device_reports_it_later(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    now = [1000.0]
    with patch(
        "custom_components.bwt_aqa_perla.coordinator.time.monotonic",
        side_effect=lambda: now[0],
    ):
        await _setup(hass, tcp_entry)
        assert _entity_id(hass, tcp_entry, "sensor", "peak_flow_today") is None

        client.values["peak_flow_today"] = 7
        now[0] += 100
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20))
        await hass.async_block_till_done()

    entity_id = _entity_id(hass, tcp_entry, "sensor", "peak_flow_today")
    assert entity_id is not None
    assert hass.states.get(entity_id).state not in ("unknown", "unavailable")


async def test_value_that_stops_being_reported_expires_after_three_misses(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    now = [1000.0]
    with patch(
        "custom_components.bwt_aqa_perla.coordinator.time.monotonic",
        side_effect=lambda: now[0],
    ):
        await _setup(hass, tcp_entry)
        entity_id = _entity_id(hass, tcp_entry, "sensor", "total_water_consumption")
        del client.values["total_water_consumption"]

        for poll in range(1, 4):
            now[0] += 100
            async_fire_time_changed(
                hass, dt_util.utcnow() + timedelta(seconds=20 * poll)
            )
            await hass.async_block_till_done()
            expected = "5000" if poll < 3 else "unavailable"
            assert hass.states.get(entity_id).state == expected


async def test_old_values_are_dropped_after_a_long_outage(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    water = _entity_id(hass, tcp_entry, "sensor", "total_water_consumption")
    assert hass.states.get(water).state == "5000"

    client.fail = True
    for poll in range(1, 4):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20 * poll))
        await hass.async_block_till_done()

    # The device returns, but no longer reports the total.
    client.fail = False
    del client.values["total_water_consumption"]
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=100))
    await hass.async_block_till_done()

    assert hass.states.get(water).state == "unavailable"
    assert len(client.calls[-1]) > 1  # everything was read again


async def test_old_values_survive_a_short_outage(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    water = _entity_id(hass, tcp_entry, "sensor", "total_water_consumption")

    client.fail = True
    for poll in range(1, 3):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20 * poll))
        await hass.async_block_till_done()
    client.fail = False
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=100))
    await hass.async_block_till_done()

    assert hass.states.get(water).state == "5000"


async def test_raw_software_version_sensor_strips_the_prefix(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    description = next(d for d in SENSOR_DESCRIPTIONS if d.key == "software_version")
    sensor = BwtAqaPerlaSensor(
        tcp_entry.runtime_data.coordinator, tcp_entry, description
    )
    assert sensor.native_value == "3.94#155"


async def test_diagnostics_redacts_target(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    result = await async_get_config_entry_diagnostics(hass, tcp_entry)

    assert result["entry"]["data"]["serial_port"] == "**REDACTED**"
    assert result["last_update_success"] is True
    assert result["values"]["total_water_consumption"] == 5000
    assert result["last_frames"] == {"0x08": "0D 08 02 78 00 8F 0A"}


async def test_diagnostics_works_when_setup_failed(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    client.fail = True
    tcp_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(tcp_entry.entry_id)
    await hass.async_block_till_done()
    assert tcp_entry.state is ConfigEntryState.SETUP_RETRY

    result = await async_get_config_entry_diagnostics(hass, tcp_entry)

    assert result["entry"]["data"]["serial_port"] == "**REDACTED**"
    assert result["state"] == "setup_retry"
    assert result["values"] == {}
    assert result["last_frames"] == {}
    assert "192.0.2.10" not in str(result)


async def test_diagnostics_redacts_target_in_last_exception(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    tcp_entry.runtime_data.coordinator.last_exception = OSError(
        "Unable to connect: Connect call failed ('192.0.2.10', 8899) via "
        "socket://192.0.2.10:8899, also 198.51.100.7"
    )
    result = await async_get_config_entry_diagnostics(hass, tcp_entry)

    assert "192.0.2.10" not in result["last_exception"]
    assert "198.51.100.7" not in result["last_exception"]
    assert "Unable to connect" in result["last_exception"]


async def test_slow_values_are_polled_less_often_than_fast_values(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    now = [1000.0]
    with patch(
        "custom_components.bwt_aqa_perla.coordinator.time.monotonic",
        side_effect=lambda: now[0],
    ):
        await _setup(hass, tcp_entry)
        assert "total_water_consumption" in client.calls[0]
        assert "regeneration_step" in client.calls[0]

        # Next fast cycle: only the regeneration step is read.
        now[0] += 15
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=16))
        await hass.async_block_till_done()
        assert client.calls[-1] == ["regeneration_step"]

        # Once the slow interval has elapsed, everything is read again.
        now[0] += 50
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=32))
        await hass.async_block_till_done()
        assert "total_water_consumption" in client.calls[-1]
        assert "regeneration_step" in client.calls[-1]


async def test_diagnostic_sensors_track_polls_and_stay_available(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    last = _entity_id(hass, tcp_entry, "sensor", "last_successful_poll")
    failed = _entity_id(hass, tcp_entry, "sensor", "failed_polls")
    assert hass.states.get(last).state not in ("unknown", "unavailable")
    assert hass.states.get(failed).state == "0"

    client.fail = True
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20))
    await hass.async_block_till_done()
    assert hass.states.get(failed).state == "1"
    assert hass.states.get(last).state not in ("unknown", "unavailable")


async def test_no_data_issue_is_raised_after_long_outage_and_cleared(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    now = [1000.0]
    issue_id = f"no_data_{tcp_entry.entry_id}"
    with patch(
        "custom_components.bwt_aqa_perla.coordinator.time.monotonic",
        side_effect=lambda: now[0],
    ):
        await _setup(hass, tcp_entry)
        registry = ir.async_get(hass)

        client.fail = True
        now[0] += 300
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20))
        await hass.async_block_till_done()
        assert registry.async_get_issue(DOMAIN, issue_id) is None

        now[0] += 400
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=40))
        await hass.async_block_till_done()
        assert registry.async_get_issue(DOMAIN, issue_id) is not None

        client.fail = False
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=60))
        await hass.async_block_till_done()
        assert registry.async_get_issue(DOMAIN, issue_id) is None


async def test_failed_polls_sensor_updates_during_a_continuing_outage(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    failed = _entity_id(hass, tcp_entry, "sensor", "failed_polls")

    client.fail = True
    for i in range(1, 5):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20 * i))
        await hass.async_block_till_done()
    assert hass.states.get(failed).state == "4"


async def test_no_data_issue_is_raised_when_outage_exists_from_the_start(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    now = [1000.0]
    issue_id = f"no_data_{tcp_entry.entry_id}"
    client.fail = True
    with patch(
        "custom_components.bwt_aqa_perla.coordinator.time.monotonic",
        side_effect=lambda: now[0],
    ):
        tcp_entry.add_to_hass(hass)
        await hass.config_entries.async_setup(tcp_entry.entry_id)
        await hass.async_block_till_done()
        assert tcp_entry.state is ConfigEntryState.SETUP_RETRY
        registry = ir.async_get(hass)
        assert registry.async_get_issue(DOMAIN, issue_id) is None

        # Each retry builds a new coordinator; the outage timer must survive.
        now[0] += 700
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=1))
        await hass.async_block_till_done()
        assert registry.async_get_issue(DOMAIN, issue_id) is not None


async def test_no_data_issue_is_removed_with_the_entry(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    now = [1000.0]
    issue_id = f"no_data_{tcp_entry.entry_id}"
    with patch(
        "custom_components.bwt_aqa_perla.coordinator.time.monotonic",
        side_effect=lambda: now[0],
    ):
        await _setup(hass, tcp_entry)
        client.fail = True
        now[0] += 700
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20))
        await hass.async_block_till_done()
        registry = ir.async_get(hass)
        assert registry.async_get_issue(DOMAIN, issue_id) is not None

        assert await hass.config_entries.async_remove(tcp_entry.entry_id)
        await hass.async_block_till_done()
        assert registry.async_get_issue(DOMAIN, issue_id) is None


async def test_connection_is_closed_after_every_poll_by_default(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    await _setup(hass, tcp_entry)
    closed = client.closed
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20))
    await hass.async_block_till_done()
    assert client.closed == closed + 1


async def test_keep_connection_open_skips_close_but_closes_on_error(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    tcp_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        tcp_entry, options={"keep_connection_open": True}
    )
    await _setup(hass, tcp_entry)
    closed = client.closed
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=20))
    await hass.async_block_till_done()
    assert client.closed == closed

    client.fail = True
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=40))
    await hass.async_block_till_done()
    assert client.closed == closed + 1
