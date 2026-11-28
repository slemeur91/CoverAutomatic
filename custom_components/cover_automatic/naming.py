"""Display name of the managed covers (issue slemeur91/CoverAutomatic#5).

A cover either has its own name (custom_name, set from the panel) or follows
the name of its Home Assistant entity, kept up to date when it changes. The
CoverAutomatic device of the cover is renamed along; its entity ids never
change (automations and dashboards keep working).

Mixin of CoverAutomaticCoordinator: it uses the coordinator's attributes."""
from __future__ import annotations

import logging
from typing import Any

from homeassistant.helpers import device_registry as dr

from .const import DOMAIN

_LOGGER = logging.getLogger(__package__ + ".coordinator")

# Longest cover name accepted from the panel
MAX_COVER_NAME = 100


def ha_cover_name(hass: Any, entity_id: str) -> str:
    """Name of the cover entity in Home Assistant (entity id when unknown)."""
    state = hass.states.get(entity_id) if hass is not None else None
    name = state.attributes.get("friendly_name") if state is not None else None
    return str(name).strip() if isinstance(name, str) and name.strip() else entity_id


class NamingMixin:
    """Cover names: custom name or the Home Assistant one."""

    def rename_cover(self, entity_id: str, name: str | None) -> bool:
        """Give the cover its own name; empty/None follows the HA name again.

        Returns True when the stored name or mode changed.
        """
        raw = self.storage.get_cover_raw(entity_id)
        if raw is None:
            return False
        clean = (name or "").strip()[:MAX_COVER_NAME]
        ha_name = ha_cover_name(self.hass, entity_id)
        # Typing the Home Assistant name itself keeps following it
        custom = bool(clean) and clean != ha_name
        new_name = clean if custom else ha_name
        if raw.get("name") == new_name and raw.get("custom_name", True) == custom:
            return False
        raw["name"] = new_name
        raw["custom_name"] = custom
        self.storage._invalidate_cache()
        self.storage._schedule_save()
        self._rename_cover_device(entity_id, new_name)
        return True

    def _follow_ha_name(self, entity_id: str, state: Any = None) -> bool:
        """Copy the HA name of a cover without a name of its own (True if changed)."""
        raw = self.storage.get_cover_raw(entity_id)
        if raw is None or raw.get("custom_name", True):
            return False
        name = state.attributes.get("friendly_name") if state is not None else None
        if state is None:
            name = ha_cover_name(self.hass, entity_id)
            if name == entity_id:
                return False  # not loaded yet: keep the stored name
        elif not isinstance(name, str) or not name.strip():
            return False
        name = name.strip()
        if raw.get("name") == name:
            return False
        _LOGGER.info("[%s] Name follows Home Assistant: %s -> %s", entity_id, raw.get("name"), name)
        raw["name"] = name
        self.storage._invalidate_cache()
        self.storage._schedule_save()
        self._rename_cover_device(entity_id, name)
        return True

    def _follow_ha_names(self) -> None:
        """Bring every cover without a name of its own in line with HA.

        Called by the update cycle, which notifies the entities afterwards.
        """
        for entity_id in list(self.storage._data.get("covers", {})):
            self._follow_ha_name(entity_id)

    def sync_cover_device_names(self) -> None:
        """Align every cover device with its stored name (after an import)."""
        for entity_id, raw in list(self.storage._data.get("covers", {}).items()):
            if isinstance(raw, dict) and raw.get("name"):
                self._rename_cover_device(entity_id, raw["name"])

    def _rename_cover_device(self, entity_id: str, name: str) -> None:
        """Rename the CoverAutomatic device of the cover (a user name is kept)."""
        try:
            dev_reg = dr.async_get(self.hass)
            device = dev_reg.async_get_device(identifiers={(DOMAIN, entity_id)})
        except Exception:  # noqa: BLE001 -- registry not available (tests, startup)
            return
        if device is None:
            return
        full = f"CoverAutomatic {name}"
        if device.name != full:
            dev_reg.async_update_device(device.id, name=full)
