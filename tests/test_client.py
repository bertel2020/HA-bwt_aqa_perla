"""Tests for the asynchronous BWT AQA Perla client."""

from __future__ import annotations

import asyncio
import importlib.util
import sys
import types
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

PACKAGE = "bwt_client_pkg"
PACKAGE_PATH = Path(__file__).parents[1] / "custom_components" / "bwt_aqa_perla"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"{PACKAGE}.{name}", PACKAGE_PATH / f"{name}.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# Load protocol and client without importing the Home Assistant package.
sys.modules[PACKAGE] = types.ModuleType(PACKAGE)
sys.modules[PACKAGE].__path__ = [str(PACKAGE_PATH)]
protocol = _load("protocol")
client_module = _load("client")


class FakeWriter:
    """Writer that feeds scripted bytes into the paired reader."""

    def __init__(self, reader: asyncio.StreamReader, reply: bytes) -> None:
        self._reader = reader
        self._reply = reply
        self.written = b""
        self._closing = False

    def write(self, data: bytes) -> None:
        self.written += data
        self._reader.feed_data(self._reply)

    async def drain(self) -> None:
        return None

    def is_closing(self) -> bool:
        return self._closing

    def close(self) -> None:
        self._closing = True

    async def wait_closed(self) -> None:
        return None


def make_client(reply: bytes) -> client_module.BwtAqaPerlaClient:
    async def factory():
        reader = asyncio.StreamReader()
        return reader, FakeWriter(reader, reply)

    return client_module.BwtAqaPerlaClient(
        factory, response_timeout=0.2, command_delay=0
    )


SPEC = next(s for s in protocol.QUERY_SPECS if s.key == "water_consumption_24h")
QUERY = protocol.build_query(SPEC.command)
RESPONSE = protocol.build_frame(SPEC.command, (1234).to_bytes(2, "little"))


async def test_query_decodes_response() -> None:
    assert await make_client(RESPONSE).async_query(SPEC) == 1234


async def test_query_discards_noise_before_frame() -> None:
    assert await make_client(b"\x00\xff" + RESPONSE).async_query(SPEC) == 1234


async def test_query_resyncs_after_stray_start_byte() -> None:
    assert await make_client(b"\x0d" + RESPONSE).async_query(SPEC) == 1234
    assert await make_client(b"\x0d\x08" + RESPONSE).async_query(SPEC) == 1234


async def test_query_resyncs_after_tail_of_foreign_frame() -> None:
    # Payload of a foreign frame contains 0x0D (269 l = 0D 01).
    foreign = protocol.build_frame(protocol.Command.REGENERATION_COUNT, b"\x0d\x01")
    assert await make_client(foreign[3:] + RESPONSE).async_query(SPEC) == 1234


async def test_query_ignores_foreign_frame_without_end_marker() -> None:
    broken = protocol.build_frame(protocol.Command.REGENERATION_COUNT, b"\x01\x00")
    broken = broken[:-1] + b"\x00"
    assert await make_client(broken + RESPONSE).async_query(SPEC) == 1234


async def test_query_ignores_echoed_query() -> None:
    assert await make_client(QUERY + RESPONSE).async_query(SPEC) == 1234


async def test_query_skips_reply_to_other_command() -> None:
    other = protocol.build_frame(protocol.Command.REGENERATION_COUNT, b"\x01\x00")
    assert await make_client(other + RESPONSE).async_query(SPEC) == 1234


async def test_query_timeout_raises_connection_error() -> None:
    with pytest.raises(client_module.BwtConnectionError):
        await make_client(b"").async_query(SPEC)


async def test_timeout_mid_frame_raises_connection_error_and_closes() -> None:
    client = make_client(RESPONSE[:-3])  # frame is cut off before its end
    with pytest.raises(client_module.BwtConnectionError):
        await client.async_query(SPEC)
    assert client._writer is None


async def test_bad_checksum_raises_protocol_error() -> None:
    corrupt = RESPONSE[:-2] + bytes(((RESPONSE[-2] + 1) & 0xFF, RESPONSE[-1]))
    with pytest.raises(protocol.BwtProtocolError):
        await make_client(corrupt).async_query(SPEC)


async def test_only_wrong_command_times_out() -> None:
    other = protocol.build_frame(protocol.Command.REGENERATION_COUNT, b"\x01\x00")
    with pytest.raises(client_module.BwtConnectionError):
        await make_client(other).async_query(SPEC)


async def test_read_keeps_other_values_when_one_command_fails() -> None:
    other = next(s for s in protocol.QUERY_SPECS if s.key == "regeneration_count")
    client = make_client(RESPONSE)  # answers only the first command
    values = await client.async_read([SPEC, other])
    assert values == {"water_consumption_24h": 1234}


async def test_read_aborts_early_when_device_is_silent() -> None:
    connects = 0

    async def factory():
        nonlocal connects
        connects += 1
        reader = asyncio.StreamReader()
        return reader, FakeWriter(reader, b"")

    client = client_module.BwtAqaPerlaClient(
        factory, response_timeout=0.05, command_delay=0
    )
    with pytest.raises(client_module.BwtConnectionError, match="first 3 commands"):
        await client.async_read(list(protocol.QUERY_SPECS))
    assert connects == client_module.MAX_LEADING_FAILURES


async def test_read_does_not_abort_early_after_first_answer() -> None:
    other = next(s for s in protocol.QUERY_SPECS if s.key == "regeneration_count")
    specs = [SPEC, other, *list(protocol.QUERY_SPECS)[:5]]
    values = await make_client(RESPONSE).async_read(specs)
    assert values == {"water_consumption_24h": 1234}


async def test_read_raises_when_nothing_is_answered() -> None:
    with pytest.raises(client_module.BwtConnectionError):
        await make_client(b"").async_read([SPEC])


async def test_query_records_last_frame() -> None:
    client = make_client(RESPONSE)
    await client.async_query(SPEC)
    assert client.last_frames[int(SPEC.command)] == RESPONSE.hex(" ").upper()


def test_default_command_delay_matches_softcontrol_pace() -> None:
    assert client_module.COMMAND_DELAY == 0.2
    client = client_module.BwtAqaPerlaClient(lambda: None)  # type: ignore[arg-type]
    assert client._command_delay == 0.2


async def test_connect_failure_raises_connect_error_and_read_aborts_at_once() -> None:
    attempts = 0

    async def factory():
        nonlocal attempts
        attempts += 1
        raise OSError("unreachable")

    client = client_module.BwtAqaPerlaClient(factory, response_timeout=0.2)
    with pytest.raises(client_module.BwtConnectError, match="unreachable"):
        await client.async_query(SPEC)
    assert client._writer is None

    attempts = 0
    with pytest.raises(client_module.BwtConnectError):
        await client.async_read(list(protocol.QUERY_SPECS))
    assert attempts == 1


async def test_closed_connection_raises_connection_error() -> None:
    class HangUpWriter(FakeWriter):
        def write(self, data: bytes) -> None:
            self._reader.feed_eof()

    async def factory():
        reader = asyncio.StreamReader()
        return reader, HangUpWriter(reader, b"")

    client = client_module.BwtAqaPerlaClient(factory, response_timeout=0.2)
    with pytest.raises(client_module.BwtConnectionError):
        await client.async_query(SPEC)
    assert client._writer is None


async def test_wrong_payload_length_raises_protocol_error_and_closes() -> None:
    wrong = protocol.build_frame(SPEC.command, b"\x01")  # spec expects 2 bytes
    client = make_client(wrong)
    with pytest.raises(protocol.BwtProtocolError):
        await client.async_query(SPEC)
    assert client._writer is None


async def test_close_ignores_errors_while_closing() -> None:
    class BrokenWriter(FakeWriter):
        async def wait_closed(self) -> None:
            raise OSError("already gone")

    async def factory():
        reader = asyncio.StreamReader()
        return reader, BrokenWriter(reader, RESPONSE)

    client = client_module.BwtAqaPerlaClient(factory, response_timeout=0.2)
    await client.async_connect()
    await client.async_close()
    assert client._writer is None
    await client.async_close()  # closing twice is harmless


async def test_tcp_client_talks_to_a_real_socket(socket_enabled) -> None:
    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        assert await reader.readexactly(5) == QUERY
        writer.write(RESPONSE)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        client = client_module.BwtAqaPerlaClient.for_tcp(
            "127.0.0.1", port, response_timeout=2
        )
        assert await client.async_query(SPEC) == 1234
        await client.async_close()
    finally:
        server.close()
        await server.wait_closed()


async def test_tcp_client_cannot_connect_to_closed_port(socket_enabled) -> None:
    server = await asyncio.start_server(lambda r, w: None, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()
    client = client_module.BwtAqaPerlaClient.for_tcp(
        "127.0.0.1", port, response_timeout=2
    )
    with pytest.raises(client_module.BwtConnectError):
        await client.async_query(SPEC)


async def test_serial_client_opens_the_device_with_8n1_settings() -> None:
    reader = asyncio.StreamReader()
    writer = FakeWriter(reader, RESPONSE)
    with patch(
        "serial_asyncio_fast.open_serial_connection",
        new=AsyncMock(return_value=(reader, writer)),
    ) as opener:
        client = client_module.BwtAqaPerlaClient.for_serial(
            "/dev/ttyUSB0", 9600, response_timeout=0.2
        )
        assert await client.async_query(SPEC) == 1234
    opener.assert_awaited_once_with(
        url="/dev/ttyUSB0",
        baudrate=9600,
        bytesize=8,
        parity="N",
        stopbits=1,
        xonxoff=False,
        rtscts=False,
        dsrdtr=False,
    )


async def test_close_does_not_hang_when_the_peer_never_finishes_closing() -> None:
    class StuckWriter(FakeWriter):
        async def wait_closed(self) -> None:
            await asyncio.sleep(60)

    async def factory():
        reader = asyncio.StreamReader()
        return reader, StuckWriter(reader, RESPONSE)

    client = client_module.BwtAqaPerlaClient(factory, response_timeout=0.05)
    await client.async_connect()
    await asyncio.wait_for(client.async_close(), timeout=2)
    assert client._writer is None


async def test_exclusive_closes_the_connection_and_blocks_queries() -> None:
    client = make_client(RESPONSE)
    assert await client.async_query(SPEC) == 1234
    assert client._writer is not None

    async with client.exclusive():
        assert client._writer is None
        waiting = asyncio.create_task(client.async_query(SPEC))
        await asyncio.sleep(0.05)
        assert not waiting.done()

    assert await waiting == 1234
