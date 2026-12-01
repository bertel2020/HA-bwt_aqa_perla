"""Diagnostics support for BWT AQA Perla."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from homeassistant.components.diagnostics import REDACTED, async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from . import BwtAqaPerlaConfigEntry
from .const import CONF_SERIAL_PORT

TO_REDACT = {CONF_HOST, CONF_SERIAL_PORT}
_IPV4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")


def _redact_text(text: str, entry: BwtAqaPerlaConfigEntry) -> str:
    """Remove the configured target from free text such as exception messages."""

    config = {**entry.data, **entry.options}
    targets = {str(value) for key in TO_REDACT if (value := config.get(key))}
    if serial_port := config.get(CONF_SERIAL_PORT):
        parsed = urlparse(str(serial_port))
        if parsed.hostname:
            targets.add(parsed.hostname)
    # Longest first so a full URL is replaced before the host inside it.
    for target in sorted(targets, key=len, reverse=True):
        text = text.replace(target, REDACTED)
    return _IPV4.sub(REDACTED, text)


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: BwtAqaPerlaConfigEntry
) -> dict[str, Any]:
    """Return diagnostics: configuration, decoded values and raw frames."""

    entry_info = {
        "data": async_redact_data(dict(entry.data), TO_REDACT),
        "options": async_redact_data(dict(entry.options), TO_REDACT),
    }
    # Not set while the entry is not loaded, e.g. in SETUP_RETRY - exactly when
    # the user needs the download most.
    runtime_data = getattr(entry, "runtime_data", None)
    if runtime_data is None:
        return {
            "entry": entry_info,
            "state": entry.state.value,
            "reason": (_redact_text(entry.reason, entry) if entry.reason else None),
            "last_update_success": False,
            "last_exception": None,
            "values": {},
            "last_frames": {},
        }

    coordinator = runtime_data.coordinator
    last_exception = coordinator.last_exception
    return {
        "entry": entry_info,
        "last_update_success": coordinator.last_update_success,
        "last_exception": (
            _redact_text(repr(last_exception), entry) if last_exception else None
        ),
        "values": dict(coordinator.data or {}),
        "last_frames": {
            f"0x{command:02X}": frame
            for command, frame in sorted(runtime_data.client.last_frames.items())
        },
    }
