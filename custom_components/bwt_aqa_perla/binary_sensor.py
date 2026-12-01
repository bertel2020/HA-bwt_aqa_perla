"""Binary sensor platform for BWT AQA Perla."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import BwtAqaPerlaConfigEntry
from .coordinator import BwtAqaPerlaCoordinator
from .entity import BwtAqaPerlaEntity
from .protocol import normalize_regeneration_step
from .tracker import REGENERATION_LAST_STEP

PARALLEL_UPDATES = 0

REGENERATION_ACTIVE = BinarySensorEntityDescription(
    key="regeneration_active",
    translation_key="regeneration_active",
    device_class=BinarySensorDeviceClass.RUNNING,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BwtAqaPerlaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up binary sensors from a config entry."""

    async_add_entities(
        [BwtAqaPerlaRegenerationActive(entry.runtime_data.coordinator, entry)]
    )


class BwtAqaPerlaRegenerationActive(BwtAqaPerlaEntity, BinarySensorEntity):
    """On during the regeneration steps 1-10."""

    entity_description = REGENERATION_ACTIVE

    def __init__(
        self, coordinator: BwtAqaPerlaCoordinator, entry: BwtAqaPerlaConfigEntry
    ) -> None:
        """Initialize the binary sensor."""

        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_{REGENERATION_ACTIVE.key}"

    @property
    def available(self) -> bool:
        """Return whether the regeneration step was reported."""

        return super().available and "regeneration_step" in self.coordinator.data

    @property
    def is_on(self) -> bool | None:
        """Return whether a real regeneration step (1-10) is active.

        The T-steps (e.g. T-Power On), which also run every few hours outside
        a regeneration, do not count.
        """

        value = self.coordinator.data.get("regeneration_step")
        if not isinstance(value, int):
            return None
        return 1 <= normalize_regeneration_step(value) <= REGENERATION_LAST_STEP
