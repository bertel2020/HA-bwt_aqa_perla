"""Constants for the BWT AQA Perla integration."""

from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "bwt_aqa_perla"
PLATFORMS: Final = [Platform.BINARY_SENSOR, Platform.SENSOR]

# Legacy keys of entries created before the single-URL data model.
CONF_CONNECTION_TYPE: Final = "connection_type"
CONF_SERIAL_PORT: Final = "serial_port"
CONF_BAUDRATE: Final = "baudrate"
CONF_TCP_PORT: Final = "tcp_port"
CONF_POLL_INTERVAL: Final = "poll_interval"
CONF_FAST_POLL_INTERVAL: Final = "fast_poll_interval"
CONF_KEEP_CONNECTION: Final = "keep_connection_open"

CONNECTION_SERIAL: Final = "serial"
CONNECTION_TCP: Final = "tcp"

# A raw TCP bridge is stored as "socket://host:port" in CONF_SERIAL_PORT.
SOCKET_PREFIX: Final = "socket://"

DEFAULT_BAUDRATE: Final = 9600
SUPPORTED_BAUDRATES: Final = (1200, 2400, 4800, 9600, 19200, 38400, 56000)
DEFAULT_TCP_PORT: Final = 8899
DEFAULT_POLL_INTERVAL: Final = 60
DEFAULT_FAST_POLL_INTERVAL: Final = 15
DEFAULT_KEEP_CONNECTION: Final = False
MIN_POLL_INTERVAL: Final = 30
MIN_FAST_POLL_INTERVAL: Final = 5
MAX_POLL_INTERVAL: Final = 3600

MANUFACTURER: Final = "BWT"
MODEL: Final = "AQA Perla"
DEFAULT_TITLE: Final = "BWT AQA Perla"

# A repair issue is raised after this long without a successful poll.
NO_DATA_ISSUE_AFTER: Final = 600  # seconds

# hass.data key holding the per-entry time of the last successful poll.
OUTAGE_STORE: Final = "last_success_times"
