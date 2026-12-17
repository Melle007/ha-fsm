"""Tests for the FSM config flow."""

from __future__ import annotations

import pytest
from homeassistant import data_entry_flow
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.fsm.const import (
    CONF_ENTRY_DATA_FSM_CONFIG,
    CONF_FSM,
    CONF_ID,
    CONF_NAME,
    DOMAIN,
)

FSM_DATA = {
    CONF_ID: "test_light",
    CONF_NAME: "Test Light",
    "states": ["off", "on"],
    "initial_state": "off",
    "triggers": [
        {"id": "toggle", "platform": "event", "event_type": "fsm_toggle"}
    ],
    "transitions": [{"from": "off", "to": "on", "trigger_id": "toggle"}],
}


def _import_data(fsm_id: str, name: str) -> dict:
    return {**FSM_DATA, CONF_ID: fsm_id, CONF_NAME: name}


@pytest.fixture(autouse=True)
async def integration_setup(hass) -> None:
    """Set the integration up first, as HA does before YAML imports run."""
    assert await async_setup_component(hass, DOMAIN, {CONF_FSM: []})


async def test_user_step_aborts_yaml_only(hass) -> None:
    """User-initiated flow should abort with YAML-only message."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )

    assert result["type"] is data_entry_flow.FlowResultType.ABORT
    assert result["reason"] == "yaml_only"


async def test_import_creates_entry(hass) -> None:
    """Import step should create a config entry with proper data."""
    import_data = _import_data("test_light", "Test Light")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "import"}, data=import_data
    )

    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["title"] == "Test Light"
    assert result["data"][CONF_ENTRY_DATA_FSM_CONFIG] == import_data
    assert hass.config_entries.async_entries(DOMAIN) == [result["result"]]


async def test_import_sets_unique_id(hass) -> None:
    """Import step should set unique_id from the import data."""
    import_data = _import_data("my_fsm_123", "My FSM")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "import"}, data=import_data
    )

    assert result["type"] is data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "my_fsm_123"


async def test_import_aborts_on_duplicate_unique_id(hass) -> None:
    """Import step should abort when unique_id is already configured."""
    MockConfigEntry(
        domain=DOMAIN,
        data={CONF_ENTRY_DATA_FSM_CONFIG: _import_data("duplicate_fsm", "Duplicate")},
        unique_id="duplicate_fsm",
    ).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "import"},
        data=_import_data("duplicate_fsm", "Duplicate"),
    )

    assert result["type"] is data_entry_flow.FlowResultType.ABORT
    assert result["reason"] == "already_configured"
