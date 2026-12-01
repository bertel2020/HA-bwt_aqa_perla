"""Tests for client creation and device removal."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.bwt_aqa_perla import (
    async_migrate_entry,
    async_remove_config_entry_device,
    create_client,
)
from custom_components.bwt_aqa_perla.client import BwtAqaPerlaClient
from custom_components.bwt_aqa_perla.const import DOMAIN

from .conftest import FakeClient


def test_create_client_uses_tcp_for_socket_urls() -> None:
    with patch.object(BwtAqaPerlaClient, "for_tcp") as for_tcp:
        create_client({"serial_port": "socket://192.0.2.10:8899"})
    for_tcp.assert_called_once_with("192.0.2.10", 8899)


def test_create_client_uses_serial_for_device_paths() -> None:
    with patch.object(BwtAqaPerlaClient, "for_serial") as for_serial:
        create_client({"serial_port": "/dev/ttyUSB0", "baudrate": "19200"})
    for_serial.assert_called_once_with("/dev/ttyUSB0", 19200)


def test_create_client_defaults_baudrate_for_serial() -> None:
    with patch.object(BwtAqaPerlaClient, "for_serial") as for_serial:
        create_client({"serial_port": "/dev/ttyUSB0"})
    for_serial.assert_called_once_with("/dev/ttyUSB0", 9600)


async def test_device_removal_is_allowed() -> None:
    assert await async_remove_config_entry_device(MagicMock(), MagicMock(), MagicMock())


async def test_migration_refuses_entries_from_a_newer_version(
    hass: HomeAssistant,
) -> None:
    entry = MockConfigEntry(domain=DOMAIN, version=2, data={})
    assert await async_migrate_entry(hass, entry) is False


async def test_device_gets_the_firmware_version(
    hass: HomeAssistant, client: FakeClient, tcp_entry: MockConfigEntry
) -> None:
    tcp_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(tcp_entry.entry_id)
    await hass.async_block_till_done()

    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, tcp_entry.entry_id), tcp_entry.entry_id
    )
    assert device is not None
    assert device.sw_version == "3.94"
    assert device.manufacturer == "BWT"
