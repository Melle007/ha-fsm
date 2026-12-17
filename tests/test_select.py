"""Tests for the select platform setup entry."""

from __future__ import annotations

import logging

from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.fsm.const import (
    CONF_ENTRY_DATA_FSM_CONFIG,
    CONF_FSM,
    CONF_ID,
    CONF_NAME,
    DOMAIN,
)
from custom_components.fsm.select import async_setup_entry

FSM_DATA = {
    CONF_ID: "test_fsm",
    CONF_NAME: "Test FSM",
    "states": ["idle", "active"],
    "initial_state": "idle",
    "triggers": [{"id": "go", "platform": "event", "event_type": "fsm_go"}],
    "transitions": [{"from": "idle", "to": "active", "trigger_id": "go"}],
}


async def test_setup_entry_adds_registered_entity(hass) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_ENTRY_DATA_FSM_CONFIG: FSM_DATA},
        unique_id=FSM_DATA[CONF_ID],
    )
    entry.add_to_hass(hass)

    assert await async_setup_component(hass, DOMAIN, {CONF_FSM: [FSM_DATA]})
    await hass.async_block_till_done()

    state = hass.states.get("select.test_fsm")
    assert state is not None
    assert state.state == "idle"
    assert state.attributes["options"] == ["idle", "active"]


async def test_setup_entry_without_registered_entity_does_not_add(
    hass, caplog
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_ENTRY_DATA_FSM_CONFIG: {CONF_ID: "missing", CONF_NAME: "Missing"}},
        unique_id="missing",
    )
    added: list = []

    with caplog.at_level(logging.WARNING, logger="custom_components.fsm.select"):
        await async_setup_entry(hass, entry, added.extend)

    assert added == []
    assert "No FSM entity found for id 'missing'" in caplog.text
