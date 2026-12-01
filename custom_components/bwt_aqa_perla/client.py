"""Asynchronous USB-serial and serial-over-TCP client."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager

import serial_asyncio_fast

from .protocol import (
    END_BYTE,
    START_BYTE,
    BwtChecksumError,
    BwtProtocolError,
    QuerySpec,
    build_query,
    checksum,
    decode_value,
    parse_frame,
)

_LOGGER = logging.getLogger(__name__)

# SoftControl III spaces its telegrams 100-200 ms apart without retries, so
# this pace is known to be tolerated by the appliance.
COMMAND_DELAY = 0.2
# Abort a poll after this many failed commands in a row without any answer.
MAX_LEADING_FAILURES = 3

StreamFactory = Callable[
    [], Awaitable[tuple[asyncio.StreamReader, asyncio.StreamWriter]]
]


class BwtConnectionError(Exception):
    """Raised when communication with the device fails."""


class BwtConnectError(BwtConnectionError):
    """Raised when the connection itself cannot be established."""


class BwtAqaPerlaClient:
    """Client for one BWT AQA Perla connection."""

    def __init__(
        self,
        stream_factory: StreamFactory,
        *,
        response_timeout: float = 3.0,
        command_delay: float = COMMAND_DELAY,
    ) -> None:
        """Initialize the client."""

        self._stream_factory = stream_factory
        self._response_timeout = response_timeout
        self._command_delay = command_delay
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._lock = asyncio.Lock()
        self.last_frames: dict[int, str] = {}

    @classmethod
    def for_tcp(cls, host: str, port: int, **kwargs: float) -> BwtAqaPerlaClient:
        """Create a client using a raw serial-over-TCP socket."""

        async def open_tcp() -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
            return await asyncio.open_connection(host, port)

        return cls(open_tcp, **kwargs)

    @classmethod
    def for_serial(
        cls, device: str, baudrate: int, **kwargs: float
    ) -> BwtAqaPerlaClient:
        """Create a client using a local serial device."""

        async def open_serial() -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
            return await serial_asyncio_fast.open_serial_connection(
                url=device,
                baudrate=baudrate,
                bytesize=8,
                parity="N",
                stopbits=1,
                xonxoff=False,
                rtscts=False,
                dsrdtr=False,
            )

        return cls(open_serial, **kwargs)

    async def async_connect(self) -> None:
        """Open the connection if needed."""

        if self._writer is not None and not self._writer.is_closing():
            return
        try:
            async with asyncio.timeout(self._response_timeout):
                self._reader, self._writer = await self._stream_factory()
        except (TimeoutError, OSError, ValueError) as err:
            await self.async_close()
            raise BwtConnectError(f"Unable to connect: {err}") from err

    async def async_close(self) -> None:
        """Close the active connection."""

        writer, self._writer, self._reader = self._writer, None, None
        if writer is None:
            return
        writer.close()
        try:
            async with asyncio.timeout(self._response_timeout):
                await writer.wait_closed()
        except OSError, RuntimeError, TimeoutError:
            pass

    @asynccontextmanager
    async def exclusive(self) -> AsyncIterator[None]:
        """Hold the client idle with its connection closed.

        Lets a config flow test the same serial port or single-connection
        bridge without competing with the running entry. Polls wait until the
        block ends and then reconnect on demand.
        """

        async with self._lock:
            await self.async_close()
            yield

    async def _async_read_frame(self, command: int, echo: bytes) -> bytes:
        """Read the response to `command`, resynchronizing on every 0x0D.

        Bytes are collected in a buffer and every 0x0D is tried as a frame
        start: a candidate is accepted only with a matching end marker and
        checksum. A stray 0x0D or the tail of a foreign frame (whose payload
        may contain 0x0D) therefore costs one byte instead of the response.
        Valid frames that do not answer this command are skipped until the
        timeout expires: an echoed query, a late reply to the previous
        command, or a reply to another client sharing the bus or bridge.
        """

        assert self._reader is not None
        reader = self._reader
        buffer = bytearray()

        while True:
            start = buffer.find(START_BYTE)
            if start < 0:
                if buffer:
                    _LOGGER.debug("Discarding bytes before frame: %s", buffer.hex(" "))
                buffer.clear()
            else:
                if start:
                    _LOGGER.debug("Discarding %d byte(s) before frame", start)
                    del buffer[:start]
                frame = self._match_frame(buffer, command, echo)
                if frame is not None:
                    return frame
            chunk = await reader.read(256)
            if not chunk:
                raise EOFError("Connection closed while waiting for a response")
            buffer += chunk

    @staticmethod
    def _match_frame(buffer: bytearray, command: int, echo: bytes) -> bytes | None:
        """Return the first complete, valid frame for `command` in `buffer`.

        Candidates that are structurally invalid are dropped one start byte at
        a time. An incomplete candidate does not block later complete ones.
        """

        index = 0
        while (index := buffer.find(START_BYTE, index)) >= 0:
            if len(buffer) - index < 3:
                return None
            total = buffer[index + 2] + 5
            candidate = bytes(buffer[index : index + total])
            index += 1
            if len(candidate) < total or candidate[-1] != END_BYTE:
                continue
            if checksum(candidate[:-2]) != candidate[-2]:
                if candidate[1] == command:
                    raise BwtChecksumError("Invalid frame checksum")
                continue
            if candidate == echo or candidate[1] != command:
                _LOGGER.debug(
                    "Ignoring unrelated frame: %s", candidate.hex(" ").upper()
                )
                continue
            return candidate
        return None

    async def async_query(self, spec: QuerySpec) -> int | float | str:
        """Query and decode one register."""

        async with self._lock:
            try:
                await self.async_connect()
                assert self._reader is not None and self._writer is not None
                query = build_query(spec.command)
                _LOGGER.debug("TX: %s", query.hex(" ").upper())
                self._writer.write(query)
                await self._writer.drain()
                async with asyncio.timeout(self._response_timeout):
                    frame = await self._async_read_frame(spec.command, query)
                _LOGGER.debug("RX: %s", frame.hex(" ").upper())
                self.last_frames[int(spec.command)] = frame.hex(" ").upper()
                payload = parse_frame(frame, spec.command)
                return decode_value(payload, spec)
            except (
                TimeoutError,
                EOFError,
                asyncio.IncompleteReadError,
                OSError,
            ) as err:
                await self.async_close()
                raise BwtConnectionError(
                    f"Communication failed for command 0x{spec.command:02X}: {err}"
                ) from err
            except BwtProtocolError:
                # A corrupt or unexpected frame makes stream alignment uncertain.
                await self.async_close()
                raise

    async def async_read(
        self, specs: Sequence[QuerySpec]
    ) -> dict[str, int | float | str]:
        """Read the given values sequentially.

        A command that fails or is unsupported is left out of the result, so
        the other values stay usable. An error is raised only when the
        connection cannot be established or nothing could be read at all.
        A silent device is detected early: after MAX_LEADING_FAILURES failed
        commands without any answer the poll is aborted instead of waiting for
        every remaining command to time out.
        """

        values: dict[str, int | float | str] = {}
        last_error: Exception | None = None
        failures = 0
        for index, spec in enumerate(specs):
            try:
                values[spec.key] = await self.async_query(spec)
            except BwtConnectError:
                raise
            except (BwtConnectionError, BwtProtocolError) as err:
                last_error = err
                failures += 1
                _LOGGER.debug(
                    "Command 0x%02X failed: %s", spec.command, err, exc_info=True
                )
                if not values and failures >= MAX_LEADING_FAILURES:
                    raise BwtConnectionError(
                        f"No answer to the first {failures} commands: {err}"
                    ) from err
            if index != len(specs) - 1:
                await asyncio.sleep(self._command_delay)
        if specs and not values:
            raise BwtConnectionError(f"No command was answered: {last_error}")
        return values
