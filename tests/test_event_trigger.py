"""Tests for the event trigger path in the trigger manager."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import async_capture_events

from custom_components.fsm.const import EVENT_TRANSITION
from custom_components.fsm.models import FSMConfig, TransitionConfig, TriggerConfig
from custom_components.fsm.runtime import FSMRuntime
from custom_components.fsm.trigger_manager import TriggerManager


def _config(trigger_config: dict) -> FSMConfig:
    return FSMConfig(
        id="test_fsm",
        name="Test FSM",
        states=["idle", "active"],
        initial_state="idle",
        triggers=[TriggerConfig(id="go", platform="event", config=trigger_config)],
        transitions=[
            TransitionConfig(
                from_state="idle",
                to_state="active",
                trigger_id="go",
                id="idle_to_active",
            )
        ],
    )


@pytest.fixture
def runtime(hass) -> FSMRuntime:
    runtime = FSMRuntime(hass, _config({"event_type": "fsm_go"}))
    runtime.initialized = True
    return runtime


async def test_event_trigger_fires_transition(hass, runtime: FSMRuntime) -> None:
    manager = TriggerManager(hass, runtime)
    await manager.async_setup()
    events = async_capture_events(hass, EVENT_TRANSITION)

    hass.bus.async_fire("fsm_go")
    await hass.async_block_till_done()

    assert runtime.state == "active"
    assert len(events) == 1
    assert events[0].data["fsm_id"] == "test_fsm"
    assert events[0].data["trigger_id"] == "go"
    await manager.async_unload()


async def test_event_trigger_respects_event_data_filter(hass) -> None:
    runtime = FSMRuntime(
        hass,
        _config({"event_type": "fsm_go", "event_data": {"kind": "wanted"}}),
    )
    runtime.initialized = True
    manager = TriggerManager(hass, runtime)
    await manager.async_setup()

    hass.bus.async_fire("fsm_go", {"kind": "other"})
    await hass.async_block_till_done()
    assert runtime.state == "idle"

    hass.bus.async_fire("fsm_go", {"kind": "wanted"})
    await hass.async_block_till_done()
    assert runtime.state == "active"
    await manager.async_unload()


async def test_unload_removes_event_listener(hass, runtime: FSMRuntime) -> None:
    manager = TriggerManager(hass, runtime)
    await manager.async_setup()
    await manager.async_unload()
    events = async_capture_events(hass, EVENT_TRANSITION)

    hass.bus.async_fire("fsm_go")
    await hass.async_block_till_done()

    assert runtime.state == "idle"
    assert events == []
