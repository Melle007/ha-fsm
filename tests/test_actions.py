"""Tests for running transition actions."""

from __future__ import annotations

import pytest
from homeassistant.core import Context

from custom_components.fsm.actions import run_actions
from custom_components.fsm.exceptions import FSMActionError
from custom_components.fsm.models import FSMConfig
from custom_components.fsm.runtime import FSMRuntime


def _runtime(hass) -> FSMRuntime:
    return FSMRuntime(
        hass,
        FSMConfig(
            id="test_fsm",
            name="Test FSM",
            states=["idle", "active"],
            initial_state="idle",
        ),
    )


async def test_run_actions_calls_service_with_rendered_variables_and_context(
    hass,
) -> None:
    calls = []

    async def handler(call) -> None:
        calls.append(call)

    hass.services.async_register("test", "record", handler)
    context = Context()

    await run_actions(
        hass,
        _runtime(hass),
        [
            {
                "action": "test.record",
                "data": {"value": "{{ variables.value }}"},
            }
        ],
        None,
        context,
        rendered_context={"variables": {"value": 42}},
    )

    assert len(calls) == 1
    assert calls[0].data["value"] == 42
    assert calls[0].context.id == context.id


async def test_run_actions_raises_for_invalid_template(hass) -> None:
    with pytest.raises(FSMActionError):
        await run_actions(
            hass,
            _runtime(hass),
            [{"action": "test.record", "data": {"value": "{{ 1 / 0 }}"}}],
            None,
            rendered_context={},
        )


async def test_run_actions_wraps_service_failure(hass) -> None:
    with pytest.raises(FSMActionError):
        await run_actions(
            hass,
            _runtime(hass),
            [{"action": "test.does_not_exist"}],
            None,
        )


async def test_run_actions_without_actions_is_a_noop(hass) -> None:
    await run_actions(hass, _runtime(hass), [], None)
