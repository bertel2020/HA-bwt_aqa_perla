"""Config, options, reconfigure flow and migration tests."""

from __future__ import annotations

import pytest
import voluptuous_serialize
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_validation as cv
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.bwt_aqa_perla import migrate_legacy_data
from custom_components.bwt_aqa_perla.const import DOMAIN
from custom_components.bwt_aqa_perla.protocol import BwtProtocolError

from .conftest import FakeClient


async def _start_tcp(hass: HomeAssistant, host: str = "192.0.2.10") -> dict:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "tcp"}
    )
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": host, "tcp_port": 8899}
    )


async def test_tcp_flow_creates_entry(hass: HomeAssistant, client: FakeClient) -> None:
    result = await _start_tcp(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "BWT AQA Perla (192.0.2.10)"
    assert result["data"] == {"serial_port": "socket://192.0.2.10:8899"}
    assert result["result"].unique_id == "socket://192.0.2.10:8899"


async def test_tcp_host_is_normalized_to_lower_case(
    hass: HomeAssistant, client: FakeClient
) -> None:
    result = await _start_tcp(hass, host="Enthaerter.Local ")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"serial_port": "socket://enthaerter.local:8899"}


async def test_tcp_duplicate_with_different_case_aborts(
    hass: HomeAssistant, client: FakeClient
) -> None:
    existing = MockConfigEntry(
        domain=DOMAIN,
        title="BWT AQA Perla (Enthaerter.local)",
        unique_id="socket://Enthaerter.local:8899",
        version=1,
        minor_version=3,
        data={"serial_port": "socket://Enthaerter.local:8899"},
    )
    existing.add_to_hass(hass)
    result = await _start_tcp(hass, host="enthaerter.local")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_entry_without_unique_id_does_not_block_a_new_entry(
    hass: HomeAssistant, client: FakeClient
) -> None:
    MockConfigEntry(domain=DOMAIN, title="legacy", unique_id=None, data={}).add_to_hass(
        hass
    )
    result = await _start_tcp(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_tcp_flow_rejects_ipv6_host(
    hass: HomeAssistant, client: FakeClient
) -> None:
    result = await _start_tcp(hass, host="fe80::1")
    assert result["errors"] == {"base": "invalid_host"}


async def test_tcp_flow_rejects_invalid_host(
    hass: HomeAssistant, client: FakeClient
) -> None:
    result = await _start_tcp(hass, host="bad/host")
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_host"}


async def test_tcp_flow_cannot_connect_then_recovers(
    hass: HomeAssistant, client: FakeClient
) -> None:
    client.fail = True
    result = await _start_tcp(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}

    client.fail = False
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "192.0.2.10", "tcp_port": 8899}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_duplicate_tcp_entry_aborts(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    tcp_entry.add_to_hass(hass)
    result = await _start_tcp(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_usb_flow_stores_port_and_baudrate(
    hass: HomeAssistant, client: FakeClient
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["usb", "tcp"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "usb"}
    )
    assert result["step_id"] == "usb"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"serial_port": "/dev/serial/by-id/usb-test", "baudrate": "19200"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "BWT AQA Perla"
    assert result["data"] == {
        "serial_port": "/dev/serial/by-id/usb-test",
        "baudrate": 19200,
    }
    assert result["result"].unique_id == "/dev/serial/by-id/usb-test"


async def test_reconfigure_tcp_updates_host_unique_id_and_title(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    tcp_entry.add_to_hass(hass)
    result = await tcp_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "tcp"}
    )
    assert result["step_id"] == "tcp"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "192.0.2.20", "tcp_port": 8899}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert tcp_entry.data == {"serial_port": "socket://192.0.2.20:8899"}
    assert tcp_entry.unique_id == "socket://192.0.2.20:8899"
    assert tcp_entry.title == "BWT AQA Perla (192.0.2.20)"


async def test_reconfigure_switches_from_tcp_to_usb(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    tcp_entry.add_to_hass(hass)
    result = await tcp_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "usb"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"serial_port": "/dev/ttyUSB0", "baudrate": "9600"},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert tcp_entry.data == {"serial_port": "/dev/ttyUSB0", "baudrate": 9600}
    assert tcp_entry.unique_id == "/dev/ttyUSB0"


async def test_reconfigure_keeps_user_chosen_title(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    tcp_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(tcp_entry, title="Enthaerter Keller")
    result = await tcp_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "tcp"}
    )
    await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "192.0.2.20", "tcp_port": 8899}
    )
    assert tcp_entry.title == "Enthaerter Keller"


async def test_reconfigure_tcp_to_usb_resets_generated_title(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    tcp_entry.add_to_hass(hass)
    result = await tcp_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "usb"}
    )
    await hass.config_entries.flow.async_configure(
        result["flow_id"], {"serial_port": "/dev/ttyUSB0", "baudrate": "9600"}
    )
    assert tcp_entry.title == "BWT AQA Perla"


async def test_unexpected_validation_error_is_logged(
    hass: HomeAssistant,
    client: FakeClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    client.query_error = RuntimeError("boom")
    result = await _start_tcp(hass)
    assert result["errors"] == {"base": "unknown"}
    assert "Unexpected exception while validating" in caplog.text
    assert "boom" in caplog.text


async def test_invalid_response_is_reported(
    hass: HomeAssistant, client: FakeClient
) -> None:
    client.query_error = BwtProtocolError("garbage")
    result = await _start_tcp(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_response"}


async def test_usb_flow_shows_connection_error(
    hass: HomeAssistant, client: FakeClient
) -> None:
    client.fail = True
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "usb"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"serial_port": "/dev/ttyUSB0", "baudrate": "9600"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


def _usb_entry(port: str = "/dev/ttyUSB0") -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="BWT AQA Perla",
        unique_id=port,
        version=1,
        minor_version=3,
        data={"serial_port": port, "baudrate": 9600},
    )


async def test_reconfigure_frees_the_running_connection_for_the_same_target(
    hass: HomeAssistant, client: FakeClient
) -> None:
    entry = _usb_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "usb"}
    )
    await hass.config_entries.flow.async_configure(
        result["flow_id"], {"serial_port": "/dev/ttyUSB0", "baudrate": "19200"}
    )
    assert client.exclusive_entered == 1


async def test_reconfigure_to_another_target_leaves_the_running_connection_alone(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    tcp_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(tcp_entry.entry_id)
    await hass.async_block_till_done()

    result = await tcp_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "tcp"}
    )
    await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "192.0.2.20", "tcp_port": 8899}
    )
    assert client.exclusive_entered == 0


async def test_reconfigure_baudrate_only_keeps_port(
    hass: HomeAssistant, client: FakeClient
) -> None:
    entry = _usb_entry()
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "usb"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"serial_port": "/dev/ttyUSB0", "baudrate": "19200"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.data == {"serial_port": "/dev/ttyUSB0", "baudrate": 19200}


async def test_reconfigure_to_port_of_other_entry_aborts(
    hass: HomeAssistant, client: FakeClient
) -> None:
    entry = _usb_entry()
    entry.add_to_hass(hass)
    _usb_entry("/dev/ttyUSB1").add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "usb"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"serial_port": "/dev/ttyUSB1", "baudrate": "9600"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.unique_id == "/dev/ttyUSB0"


async def test_options_flow_saves_intervals(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    tcp_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(tcp_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "poll_interval": 120,
            "fast_poll_interval": 10,
            "keep_connection_open": True,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert tcp_entry.options == {
        "poll_interval": 120,
        "fast_poll_interval": 10,
        "keep_connection_open": True,
    }


async def test_options_flow_rejects_fast_interval_longer_than_poll_interval(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    tcp_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(tcp_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"poll_interval": 30, "fast_poll_interval": 60, "keep_connection_open": False},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "fast_interval_too_long"}

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"poll_interval": 60, "fast_poll_interval": 60, "keep_connection_open": False},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_options_change_reloads_entry(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    tcp_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(tcp_entry.entry_id)
    await hass.async_block_till_done()
    first_runtime = tcp_entry.runtime_data
    closed = client.closed

    result = await hass.config_entries.options.async_init(tcp_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "poll_interval": 120,
            "fast_poll_interval": 10,
            "keep_connection_open": True,
        },
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert tcp_entry.state is ConfigEntryState.LOADED
    assert tcp_entry.runtime_data is not first_runtime
    assert client.closed > closed


def test_migrate_legacy_tcp_data() -> None:
    data, options, unique_id = migrate_legacy_data(
        {
            "connection_type": "tcp",
            "host": "192.0.2.10",
            "tcp_port": 8899.0,
            "poll_interval": 90.0,
            "fast_poll_interval": 10.0,
        },
        {},
    )
    assert data == {"serial_port": "socket://192.0.2.10:8899"}
    assert options == {"poll_interval": 90, "fast_poll_interval": 10}
    assert unique_id == "socket://192.0.2.10:8899"


def test_migrate_legacy_serial_moves_baudrate_into_data() -> None:
    data, options, unique_id = migrate_legacy_data(
        {
            "connection_type": "serial",
            "serial_port": "/dev/ttyUSB0",
            "baudrate": "9600",
            "poll_interval": 60,
        },
        {"baudrate": "19200", "poll_interval": 120},
    )
    assert data == {"serial_port": "/dev/ttyUSB0", "baudrate": 19200}
    assert options == {"poll_interval": 120}
    assert unique_id == "/dev/ttyUSB0"


async def test_setup_migrates_legacy_entry(
    hass: HomeAssistant, client: FakeClient
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="BWT AQA Perla (192.0.2.10)",
        unique_id="tcp:192.0.2.10:8899.0",
        minor_version=2,
        data={
            "connection_type": "tcp",
            "host": "192.0.2.10",
            "tcp_port": 8899.0,
            "poll_interval": 60.0,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.data == {"serial_port": "socket://192.0.2.10:8899"}
    assert entry.options == {"poll_interval": 60}
    assert entry.unique_id == "socket://192.0.2.10:8899"
    assert entry.minor_version == 3


async def test_forms_can_be_serialized_for_the_frontend(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    tcp_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    for step in ("usb", "tcp"):
        form = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": step}
        )
        assert voluptuous_serialize.convert(
            form["data_schema"], custom_serializer=cv.custom_serializer
        )
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )

    options = await hass.config_entries.options.async_init(tcp_entry.entry_id)
    assert voluptuous_serialize.convert(
        options["data_schema"], custom_serializer=cv.custom_serializer
    )
