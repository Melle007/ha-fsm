"""Tests for config-entry lifecycle behavior."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryError, ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.fsm import (
    _async_update_listener,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.fsm.const import (
    CONF_ENTRY_DATA_FSM_CONFIG,
    CONF_FSM,
    CONF_ID,
    CONF_NAME,
    DATA_RUNTIMES,
    DOMAIN,
    SERVICE_TRIGGER,
)


def _fsm_data(fsm_id: str = "test_fsm", name: str = "Test FSM") -> dict:
    return {
        CONF_ID: fsm_id,
        CONF_NAME: name,
        "states": ["idle", "active"],
        "initial_state": "idle",
        "triggers": [
            {"id": "go", "platform": "event", "event_type": "fsm_go"}
        ],
        "transitions": [{"from": "idle", "to": "active", "trigger_id": "go"}],
    }


def _entry(fsm_data: dict) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        data={CONF_ENTRY_DATA_FSM_CONFIG: fsm_data},
        unique_id=fsm_data[CONF_ID],
    )


async def _setup_entry(hass, fsm_data: dict) -> MockConfigEntry:
    entry = _entry(fsm_data)
    entry.add_to_hass(hass)
    assert await async_setup_component(
        hass, DOMAIN, {CONF_FSM: [fsm_data]}
    )
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry


async def test_update_listener_reloads_entry(hass) -> None:
    entry = await _setup_entry(hass, _fsm_data())

    await _async_update_listener(hass, entry)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("select.test_fsm") is not None


async def test_unload_failure_preserves_registered_runtime(hass) -> None:
    entry = await _setup_entry(hass, _fsm_data())

    with patch.object(
        hass.config_entries, "async_unload_platforms", return_value=False
    ):
        assert await async_unload_entry(hass, entry) is False

    assert "test_fsm" in hass.data[DOMAIN][DATA_RUNTIMES]
    assert hass.states.get("select.test_fsm") is not None


async def test_successful_unload_unregisters_runtime(hass) -> None:
    entry = await _setup_entry(hass, _fsm_data())

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.data[DOMAIN][DATA_RUNTIMES] == {}
    assert hass.states.get("select.test_fsm").state == STATE_UNAVAILABLE


async def test_platform_setup_failure_rolls_back_registered_runtime(hass) -> None:
    assert await async_setup_component(hass, DOMAIN, {CONF_FSM: []})
    entry = _entry(_fsm_data())

    with patch.object(
        hass.config_entries,
        "async_forward_entry_setups",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        with pytest.raises(RuntimeError, match="boom"):
            await async_setup_entry(hass, entry)

    assert "test_fsm" not in hass.data[DOMAIN][DATA_RUNTIMES]


async def test_setup_entry_success_returns_bool(hass) -> None:
    """Regression: async_setup_entry must return a bool.

    Home Assistant (config_entries.py) requires a bool return; a None return
    (e.g. from a missing `return True`) marks the entry as SETUP_ERROR with
    "did not return boolean" in the logs and "Failed to set up" in the UI.
    """
    entry = await _setup_entry(hass, _fsm_data())

    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("select.test_fsm") is not None


async def test_setup_entry_duplicate_active_raises_config_entry_error(hass) -> None:
    """Duplicate setup of an already-active FSM raises ConfigEntryError."""
    await _setup_entry(hass, _fsm_data())
    duplicate = _entry(_fsm_data())
    duplicate.add_to_hass(hass)

    with pytest.raises(ConfigEntryError, match="already active"):
        await async_setup_entry(hass, duplicate)


async def test_async_setup_removes_orphaned_entries(hass, caplog) -> None:
    keep = _entry(_fsm_data("keep", "Keep"))
    orphan = _entry(_fsm_data("orphan", "Orphan"))
    keep.add_to_hass(hass)
    orphan.add_to_hass(hass)

    with caplog.at_level(logging.INFO, logger="custom_components.fsm"):
        assert await async_setup_component(
            hass, DOMAIN, {CONF_FSM: [_fsm_data("keep", "Keep")]}
        )
        await hass.async_block_till_done()

    assert hass.config_entries.async_get_entry(orphan.entry_id) is None
    assert hass.config_entries.async_get_entry(keep.entry_id) is not None
    assert "Removing orphaned config entry" in caplog.text


async def test_async_setup_keeps_matching_entries(hass) -> None:
    keep = _entry(_fsm_data("keep", "Keep"))
    keep.add_to_hass(hass)

    assert await async_setup_component(
        hass, DOMAIN, {CONF_FSM: [_fsm_data("keep", "Keep")]}
    )
    await hass.async_block_till_done()

    assert hass.config_entries.async_get_entry(keep.entry_id) is keep


async def test_async_setup_empty_fsm_does_not_defer_import(hass) -> None:
    assert await async_setup_component(hass, DOMAIN, {CONF_FSM: []})
    await hass.async_block_till_done()

    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_async_setup_defers_import_when_fsm_present(hass) -> None:
    assert await async_setup_component(
        hass, DOMAIN, {CONF_FSM: [_fsm_data()]}
    )
    await hass.async_block_till_done()

    entries = hass.config_entries.async_entries(DOMAIN)
    assert [entry.unique_id for entry in entries] == ["test_fsm"]
    assert hass.services.has_service(DOMAIN, SERVICE_TRIGGER)
    assert hass.states.get("select.test_fsm") is not None
