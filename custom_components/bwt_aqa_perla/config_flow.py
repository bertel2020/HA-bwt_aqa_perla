"""Config flow for BWT AQA Perla."""

from __future__ import annotations

import logging
from contextlib import nullcontext
from typing import Any
from urllib.parse import urlparse

import voluptuous as vol
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    SerialPortSelector,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from . import create_client
from .client import BwtAqaPerlaClient, BwtConnectionError
from .const import (
    CONF_BAUDRATE,
    CONF_FAST_POLL_INTERVAL,
    CONF_KEEP_CONNECTION,
    CONF_POLL_INTERVAL,
    CONF_SERIAL_PORT,
    CONF_TCP_PORT,
    DEFAULT_BAUDRATE,
    DEFAULT_FAST_POLL_INTERVAL,
    DEFAULT_KEEP_CONNECTION,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_TCP_PORT,
    DEFAULT_TITLE,
    DOMAIN,
    MAX_POLL_INTERVAL,
    MIN_FAST_POLL_INTERVAL,
    MIN_POLL_INTERVAL,
    SOCKET_PREFIX,
    SUPPORTED_BAUDRATES,
)
from .protocol import QUERY_SPECS, BwtProtocolError, QuerySpec

_LOGGER = logging.getLogger(__name__)


def _normalize(user_input: dict[str, Any]) -> dict[str, Any]:
    """Store whole-number selector values as integers instead of floats."""

    return {
        key: int(value) if isinstance(value, float) and value.is_integer() else value
        for key, value in user_input.items()
    }


def _same_target(existing: str | None, new: str) -> bool:
    """Return whether two connection paths address the same device.

    Network targets compare case-insensitively (host names); device paths
    are compared exactly because different paths cannot be resolved here.
    """

    if existing is None:
        return False
    if existing.startswith(SOCKET_PREFIX) and new.startswith(SOCKET_PREFIX):
        return existing.lower() == new.lower()
    return existing == new


def _is_auto_title(title: str) -> bool:
    """Return whether a title is one this flow generated itself."""

    return title == DEFAULT_TITLE or (
        title.startswith(f"{DEFAULT_TITLE} (") and title.endswith(")")
    )


def _query_spec(key: str) -> QuerySpec:
    """Return one query definition by key."""

    return next(spec for spec in QUERY_SPECS if spec.key == key)


class BwtAqaPerlaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for the appliance."""

    VERSION = 1
    MINOR_VERSION = 3

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> OptionsFlowWithReload:
        """Create the options flow."""

        return BwtAqaPerlaOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose how the appliance is connected."""

        return self.async_show_menu(step_id="user", menu_options=["usb", "tcp"])

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the connection type for an existing entry."""

        return self.async_show_menu(step_id="reconfigure", menu_options=["usb", "tcp"])

    async def _async_finish(
        self, data: dict[str, Any], title: str
    ) -> ConfigFlowResult | str:
        """Validate and store the connection; return an error key on failure."""

        if error := await self._async_validate(data):
            return error
        port = data[CONF_SERIAL_PORT]
        await self.async_set_unique_id(port)
        if self.source == SOURCE_RECONFIGURE:
            entry = self._get_reconfigure_entry()
            if any(
                other.entry_id != entry.entry_id and _same_target(other.unique_id, port)
                for other in self._async_current_entries(include_ignore=True)
            ):
                return self.async_abort(reason="already_configured")
            # A title the user chose is kept; a generated one follows the
            # new connection.
            if not _is_auto_title(entry.title):
                title = entry.title
            return self.async_update_reload_and_abort(
                entry, unique_id=port, title=title, data=data
            )
        if any(
            _same_target(other.unique_id, port)
            for other in self._async_current_entries(include_ignore=True)
        ):
            return self.async_abort(reason="already_configured")
        return self.async_create_entry(title=title, data=data)

    async def async_step_usb(  # type: ignore[override]
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Select a USB / serial device."""

        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = _normalize(user_input)
            data = {
                CONF_SERIAL_PORT: user_input[CONF_SERIAL_PORT],
                CONF_BAUDRATE: int(user_input[CONF_BAUDRATE]),
            }
            result = await self._async_finish(data, DEFAULT_TITLE)
            if not isinstance(result, str):
                return result
            errors["base"] = result

        return self.async_show_form(
            step_id="usb",
            data_schema=self.add_suggested_values_to_schema(
                USB_SCHEMA, user_input or self._current_values()
            ),
            errors=errors,
        )

    async def async_step_tcp(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure a raw serial-over-TCP bridge."""

        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = _normalize(user_input)
            # Host names are case-insensitive: one device, one unique ID.
            host = user_input[CONF_HOST].strip().lower()
            port = int(user_input[CONF_TCP_PORT])
            if not host or "/" in host or ":" in host.strip("[]"):
                errors["base"] = "invalid_host"
            else:
                result = await self._async_finish(
                    {CONF_SERIAL_PORT: f"{SOCKET_PREFIX}{host}:{port}"},
                    f"{DEFAULT_TITLE} ({host})",
                )
                if not isinstance(result, str):
                    return result
                errors["base"] = result

        return self.async_show_form(
            step_id="tcp",
            data_schema=self.add_suggested_values_to_schema(
                TCP_SCHEMA, user_input or self._current_values()
            ),
            errors=errors,
        )

    def _current_values(self) -> dict[str, Any] | None:
        """Return form values of the entry being reconfigured, if any."""

        if self.source != SOURCE_RECONFIGURE:
            return None
        data = self._get_reconfigure_entry().data
        port = data[CONF_SERIAL_PORT]
        if port.startswith(SOCKET_PREFIX):
            url = urlparse(port)
            return {CONF_HOST: url.hostname, CONF_TCP_PORT: url.port}
        return {
            CONF_SERIAL_PORT: port,
            CONF_BAUDRATE: str(data.get(CONF_BAUDRATE, DEFAULT_BAUDRATE)),
        }

    def _running_client_for(self, data: dict[str, Any]) -> BwtAqaPerlaClient | None:
        """Return the loaded entry's client if it uses the same target."""

        if self.source != SOURCE_RECONFIGURE:
            return None
        entry = self._get_reconfigure_entry()
        if (
            entry.state is not ConfigEntryState.LOADED
            or entry.data.get(CONF_SERIAL_PORT) != data[CONF_SERIAL_PORT]
        ):
            return None
        return entry.runtime_data.client

    async def _async_validate(self, data: dict[str, Any]) -> str | None:
        """Connect and read one documented value before saving."""

        client = create_client(data)
        running = self._running_client_for(data)
        try:
            # Free the target if the running entry holds it, so a bridge with
            # a single connection or the same serial port can be tested.
            async with running.exclusive() if running else nullcontext():
                await client.async_query(_query_spec("water_consumption_24h"))
        except BwtConnectionError:
            return "cannot_connect"
        except BwtProtocolError:
            return "invalid_response"
        except Exception:  # noqa: BLE001 - serial backends may raise platform errors
            _LOGGER.exception("Unexpected exception while validating the connection")
            return "unknown"
        finally:
            await client.async_close()
        return None


def _interval_selector(minimum: int) -> NumberSelector:
    """Return a seconds selector with the given minimum."""

    return NumberSelector(
        NumberSelectorConfig(
            min=minimum,
            max=MAX_POLL_INTERVAL,
            step=1,
            mode=NumberSelectorMode.BOX,
            unit_of_measurement="s",
        )
    )


def _baudrate_selector() -> SelectSelector:
    """Return baud rates supported by the original serial control."""

    return SelectSelector(
        SelectSelectorConfig(
            options=[str(value) for value in SUPPORTED_BAUDRATES],
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


USB_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SERIAL_PORT): SerialPortSelector(),
        vol.Optional(
            CONF_BAUDRATE, default=str(DEFAULT_BAUDRATE)
        ): _baudrate_selector(),
    }
)
TCP_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): TextSelector(
            TextSelectorConfig(type=TextSelectorType.TEXT)
        ),
        vol.Optional(CONF_TCP_PORT, default=DEFAULT_TCP_PORT): NumberSelector(
            NumberSelectorConfig(min=1, max=65535, step=1, mode=NumberSelectorMode.BOX)
        ),
    }
)


class BwtAqaPerlaOptionsFlow(OptionsFlowWithReload):
    """Allow changing the polling intervals after setup."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage integration options."""

        errors: dict[str, str] = {}
        if user_input is not None:
            user_input = _normalize(user_input)
            if user_input[CONF_FAST_POLL_INTERVAL] > user_input[CONF_POLL_INTERVAL]:
                errors["base"] = "fast_interval_too_long"
            else:
                return self.async_create_entry(data=user_input)

        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_POLL_INTERVAL,
                        default=int(
                            options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)
                        ),
                    ): _interval_selector(MIN_POLL_INTERVAL),
                    vol.Optional(
                        CONF_FAST_POLL_INTERVAL,
                        default=int(
                            options.get(
                                CONF_FAST_POLL_INTERVAL, DEFAULT_FAST_POLL_INTERVAL
                            )
                        ),
                    ): _interval_selector(MIN_FAST_POLL_INTERVAL),
                    vol.Optional(
                        CONF_KEEP_CONNECTION,
                        default=bool(
                            options.get(CONF_KEEP_CONNECTION, DEFAULT_KEEP_CONNECTION)
                        ),
                    ): bool,
                }
            ),
            errors=errors,
        )
