"""Button platform for CoverAutomatic: re-arm every latched cover."""
from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.button import ButtonEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CoverAutomaticCoordinator

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import CoverAutomaticConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CoverAutomaticConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up button entities."""
    async_add_entities([RearmAllButton(entry.runtime_data.coordinator, entry.entry_id)])


class RearmAllButton(CoordinatorEntity[CoverAutomaticCoordinator], ButtonEntity):
    """Re-arm every cover held by a safety rule with manual re-arm."""

    _attr_has_entity_name = True
    _attr_translation_key = "rearm_all"
    _attr_icon = "mdi:shield-refresh"

    def __init__(self, coordinator: CoverAutomaticCoordinator, entry_id: str) -> None:
        """Initialize the button."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{DOMAIN}_{entry_id}_rearm_all"
        self._attr_device_info = {"identifiers": {(DOMAIN, entry_id)}}

    async def async_press(self) -> None:
        """Re-arm (covers whose rule still matches are refused and logged)."""
        if self.coordinator.rearm()["rearmed"]:
            await self.coordinator.async_request_refresh()
