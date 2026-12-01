"""Shared entity base for BWT AQA Perla."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import BwtAqaPerlaConfigEntry
from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import BwtAqaPerlaCoordinator


class BwtAqaPerlaEntity(CoordinatorEntity[BwtAqaPerlaCoordinator]):
    """Base class: one device per config entry."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: BwtAqaPerlaCoordinator, entry: BwtAqaPerlaConfigEntry
    ) -> None:
        """Initialize the shared device information."""

        super().__init__(coordinator)
        info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer=MANUFACTURER,
            model=MODEL,
            name=entry.title,
        )
        if version := coordinator.data.get("software_version_power_electronics"):
            info["sw_version"] = str(version)
        self._attr_device_info = info
