"""Data coordinator for BWT AQA Perla."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import BwtAqaPerlaClient, BwtConnectionError
from .const import CONF_SERIAL_PORT, DOMAIN, NO_DATA_ISSUE_AFTER, OUTAGE_STORE
from .protocol import FAST_SPECS, SLOW_SPECS, BwtProtocolError
from .tracker import MAX_MISSES, ValueTracker

_LOGGER = logging.getLogger(__name__)


class BwtAqaPerlaCoordinator(DataUpdateCoordinator[dict[str, int | float | str]]):
    """Coordinate sequential polling of the serial bus."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: BwtAqaPerlaClient,
        poll_interval: int,
        fast_poll_interval: int,
        keep_connection: bool = False,
    ) -> None:
        """Initialize the coordinator."""

        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=min(poll_interval, fast_poll_interval)),
        )
        self.client = client
        self._tracker = ValueTracker()
        self._poll_interval = poll_interval
        self._keep_connection = keep_connection
        self._last_slow_poll: float | None = None
        # Kept in hass.data so that setup retries and reloads, which build a
        # new coordinator, do not restart the outage timer.
        self._last_success_times: dict[str, float] = hass.data.setdefault(
            DOMAIN, {}
        ).setdefault(OUTAGE_STORE, {})
        self._last_success_times.setdefault(entry.entry_id, time.monotonic())
        self.last_success: datetime | None = None
        self.failed_polls = 0
        self._consecutive_failures = 0

    async def _async_update_data(self) -> dict[str, int | float | str]:
        """Fetch all values from the appliance."""

        succeeded = False
        try:
            now = time.monotonic()
            # Fast values (regeneration step) are read on every cycle; the
            # remaining values only when the slower interval has elapsed.
            slow_due = (
                self._last_slow_poll is None
                or now - self._last_slow_poll >= self._poll_interval - 1
            )
            specs = FAST_SPECS + SLOW_SPECS if slow_due else FAST_SPECS
            received = await self.client.async_read(specs)
            if slow_due:
                self._last_slow_poll = now
            values = self._tracker.update((spec.key for spec in specs), received)
            succeeded = True
        except (BwtConnectionError, BwtProtocolError) as err:
            self.failed_polls += 1
            self._consecutive_failures += 1
            if self._consecutive_failures >= MAX_MISSES:
                # Stale values must not look current after the device comes
                # back with only some answers; the next poll reads everything.
                self._tracker.clear()
                self._last_slow_poll = None
            self._update_no_data_issue(failed=True)
            # Consecutive failures do not notify listeners by themselves.
            self.async_update_listeners()
            raise UpdateFailed(str(err)) from err
        finally:
            # By default a fresh connection is used for every poll: it avoids
            # stale USB and bridge sessions (a known failure mode of this
            # appliance generation) and keeps a bridge free for a second
            # client. The "keep connection open" option skips the close.
            if not self._keep_connection or not succeeded:
                await self.client.async_close()
        self._consecutive_failures = 0
        self.last_success = dt_util.utcnow()
        self._last_success_times[self.config_entry.entry_id] = time.monotonic()
        self._update_no_data_issue(failed=False)
        return values

    def _update_no_data_issue(self, *, failed: bool) -> None:
        """Raise a repair issue after a long outage and clear it on recovery."""

        issue_id = f"no_data_{self.config_entry.entry_id}"
        if not failed:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
        elif (
            time.monotonic() - self._last_success_times[self.config_entry.entry_id]
            > NO_DATA_ISSUE_AFTER
        ):
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key="no_data",
                translation_placeholders={
                    "port": self.config_entry.data[CONF_SERIAL_PORT]
                },
            )


def async_forget_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Drop the outage timer and repair issue of a removed entry."""

    hass.data.get(DOMAIN, {}).get(OUTAGE_STORE, {}).pop(entry.entry_id, None)
    ir.async_delete_issue(hass, DOMAIN, f"no_data_{entry.entry_id}")
