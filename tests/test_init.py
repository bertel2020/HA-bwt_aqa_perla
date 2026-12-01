"""Tests for client creation and device removal."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from custom_components.bwt_aqa_perla import (
    async_remove_config_entry_device,
    create_client,
)
from custom_components.bwt_aqa_perla.client import BwtAqaPerlaClient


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
