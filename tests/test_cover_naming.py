"""Cover names: own name from the panel, else the Home Assistant name (issue #5)."""
# ruff: noqa: F811 -- pytest fixtures are imported from sibling test modules
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.cover_automatic import naming
from custom_components.cover_automatic.models import CoverConfig
from tests.test_coordinator import (  # noqa: F401 -- pytest fixtures
    coordinator,
    mock_hass,
    mock_storage,
)

SALON = "cover.salon"


def _state(name, state="open"):
    return SimpleNamespace(state=state, attributes={"friendly_name": name} if name else {})


@pytest.fixture
def coord(coordinator, mock_storage, mock_hass):
    raw = {"entity_id": SALON, "name": "Volet salon", "custom_name": False}
    mock_storage._data["covers"] = {SALON: raw}
    mock_storage.get_cover_raw.side_effect = lambda e: mock_storage._data["covers"].get(e)
    mock_hass.states.get.side_effect = lambda e: _state("Volet du salon") if e == SALON else None
    coordinator.async_update_listeners = MagicMock()
    return coordinator


@pytest.fixture
def devices():
    device = SimpleNamespace(id="dev1", name="CoverAutomatic Volet salon")
    reg = MagicMock()
    reg.async_get_device.return_value = device
    with patch.object(naming.dr, "async_get", return_value=reg):
        yield reg


def _raw(storage):
    return storage._data["covers"][SALON]


class TestModel:
    def test_old_covers_keep_their_name(self) -> None:
        assert CoverConfig.from_dict({"entity_id": SALON, "name": "X"}).custom_name is True

    def test_round_trip(self) -> None:
        cover = CoverConfig.from_dict({"entity_id": SALON, "name": "X", "custom_name": False})
        assert cover.custom_name is False and cover.to_dict()["custom_name"] is False


class TestRename:
    def test_own_name(self, coord, mock_storage, devices) -> None:
        assert coord.rename_cover(SALON, "  Baie vitrée  ") is True
        assert _raw(mock_storage) == {"entity_id": SALON, "name": "Baie vitrée", "custom_name": True}
        devices.async_update_device.assert_called_once_with("dev1", name="CoverAutomatic Baie vitrée")

    def test_empty_back_to_ha_name(self, coord, mock_storage, devices) -> None:
        _raw(mock_storage).update(name="Baie vitrée", custom_name=True)
        assert coord.rename_cover(SALON, "") is True
        assert _raw(mock_storage)["name"] == "Volet du salon"
        assert _raw(mock_storage)["custom_name"] is False

    def test_truncated(self, coord, mock_storage, devices) -> None:
        coord.rename_cover(SALON, "x" * 300)
        assert len(_raw(mock_storage)["name"]) == naming.MAX_COVER_NAME

    def test_unchanged(self, coord, mock_storage, devices) -> None:
        _raw(mock_storage).update(name="Baie", custom_name=True)
        assert coord.rename_cover(SALON, "Baie") is False
        devices.async_update_device.assert_not_called()

    def test_typing_the_ha_name_keeps_following_it(self, coord, mock_storage, devices) -> None:
        _raw(mock_storage).update(name="Baie", custom_name=True)
        assert coord.rename_cover(SALON, "Volet du salon") is True
        assert _raw(mock_storage)["custom_name"] is False

    def test_device_names_after_import(self, coord, devices) -> None:
        coord.sync_cover_device_names()  # device already right: untouched
        devices.async_update_device.assert_not_called()
        devices.async_get_device.return_value.name = "CoverAutomatic Ancien nom"
        coord.sync_cover_device_names()
        devices.async_update_device.assert_called_once_with("dev1", name="CoverAutomatic Volet salon")

    def test_unknown_cover(self, coord) -> None:
        assert coord.rename_cover("cover.x", "Y") is False


class TestFollowHaName:
    def test_follows_the_ha_name(self, coord, mock_storage, devices) -> None:
        coord._follow_ha_names()
        assert _raw(mock_storage)["name"] == "Volet du salon"
        devices.async_update_device.assert_called_once_with("dev1", name="CoverAutomatic Volet du salon")

    def test_own_name_kept(self, coord, mock_storage, devices) -> None:
        _raw(mock_storage).update(name="Baie", custom_name=True)
        coord._follow_ha_names()
        assert _raw(mock_storage)["name"] == "Baie"

    def test_not_loaded_yet(self, coord, mock_storage, mock_hass, devices) -> None:
        mock_hass.states.get.side_effect = lambda e: None
        coord._follow_ha_names()
        assert _raw(mock_storage)["name"] == "Volet salon"

    def test_state_change(self, coord, mock_storage, devices) -> None:
        assert coord._follow_ha_name(SALON, _state("Salon sud")) is True
        assert _raw(mock_storage)["name"] == "Salon sud"
        assert coord._follow_ha_name(SALON, _state(None, "unavailable")) is False

    def test_no_device_yet(self, coord, devices) -> None:
        devices.async_get_device.return_value = None
        coord.rename_cover(SALON, "Baie")
        devices.async_update_device.assert_not_called()


class TestApi:
    @pytest.mark.asyncio
    async def test_cover_update_renames(self) -> None:
        from custom_components.cover_automatic import api
        storage = MagicMock()
        storage.get_cover_raw.return_value = {"entity_id": SALON, "name": "A"}
        storage.facades = {}
        storage.async_save = AsyncMock()
        coord = MagicMock()
        coord.rename_cover.return_value = True
        coord.async_request_refresh = AsyncMock()
        conn = MagicMock()
        with patch.object(api, "_build_config_response", return_value={}):
            await api.ws_cover_update(MagicMock(), conn, {"id": 1, "entity_id": SALON, "name": "B"},
                                      storage, coord)
        coord.rename_cover.assert_called_once_with(SALON, "B")
        coord.async_update_listeners.assert_called_once()
        conn.send_result.assert_called_once()

    @pytest.mark.asyncio
    async def test_added_cover_follows_ha(self) -> None:
        from custom_components.cover_automatic import api
        hass = MagicMock()
        hass.states.get.return_value = _state("Volet cuisine")
        storage = MagicMock()
        storage.covers = {}
        storage.async_add_cover = AsyncMock()
        storage.async_save = AsyncMock()
        with patch.object(api, "_build_config_response", return_value={}):
            await api.ws_cover_add(hass, MagicMock(), {"id": 1, "entity_ids": ["cover.cuisine"]},
                                   storage, MagicMock())
        cover = storage.async_add_cover.call_args.args[0]
        assert cover.name == "Volet cuisine" and cover.custom_name is False
