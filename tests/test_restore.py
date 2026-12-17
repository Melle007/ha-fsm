"""Tests for entity state restore behavior."""

from __future__ import annotations

from homeassistant.core import State
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache,
)

from custom_components.fsm.const import (
    CONF_ENTRY_DATA_FSM_CONFIG,
    CONF_FSM,
    DATA_RUNTIMES,
    DOMAIN,
)

FSM_DATA = {
    "id": "test_fsm",
    "name": "Test FSM",
    "states": ["idle", "active"],
    "initial_state": "idle",
    "triggers": [{"id": "go", "platform": "event", "event_type": "fsm_go"}],
    "transitions": [{"from": "idle", "to": "active", "trigger_id": "go"}],
}


async def _setup(hass, fsm_data: dict, restored: str | None = None):
    if restored is not None:
        mock_restore_cache(hass, [State("select.test_fsm", restored)])
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_ENTRY_DATA_FSM_CONFIG: fsm_data},
        unique_id=fsm_data["id"],
    )
    entry.add_to_hass(hass)

    assert await async_setup_component(hass, DOMAIN, {CONF_FSM: [fsm_data]})
    await hass.async_block_till_done()
    return hass.states.get("select.test_fsm")


async def test_restores_valid_last_state(hass) -> None:
    state = await _setup(hass, FSM_DATA, restored="active")

    assert state.state == "active"
    assert hass.data[DOMAIN][DATA_RUNTIMES]["test_fsm"].state_restored is True
    assert hass.data[DOMAIN][DATA_RUNTIMES]["test_fsm"].initialized is True


async def test_invalid_restored_state_falls_back_to_initial(hass) -> None:
    state = await _setup(hass, FSM_DATA, restored="bogus")

    assert state.state == "idle"
    assert hass.data[DOMAIN][DATA_RUNTIMES]["test_fsm"].state_restored is False


async def test_missing_last_state_starts_at_initial(hass) -> None:
    state = await _setup(hass, FSM_DATA)

    assert state.state == "idle"
    assert hass.data[DOMAIN][DATA_RUNTIMES]["test_fsm"].state_restored is False


async def test_restore_disabled_ignores_last_state(hass) -> None:
    fsm_data = {**FSM_DATA, "restore_state": False}

    state = await _setup(hass, fsm_data, restored="active")

    assert state.state == "idle"
    assert hass.data[DOMAIN][DATA_RUNTIMES]["test_fsm"].state_restored is False


async def test_entity_options_and_attributes(hass) -> None:
    state = await _setup(hass, FSM_DATA, restored="active")

    assert state.attributes["options"] == ["idle", "active"]
    assert state.attributes["fsm_id"] == "test_fsm"
    assert state.attributes["ready"] is True
