"""Tests for guard evaluation."""

from __future__ import annotations

import logging

from homeassistant.helpers.template import Template

from custom_components.fsm.guard import evaluate_guard
from custom_components.fsm.models import FSMConfig, TransitionConfig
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


def _transition(guard: str | None) -> TransitionConfig:
    return TransitionConfig(
        from_state="idle",
        to_state="active",
        trigger_id="go",
        guard=guard,
        id="idle_to_active",
    )


async def test_guard_absent_allows_transition(hass) -> None:
    assert await evaluate_guard(hass, _runtime(hass), _transition(None), None) is True


async def test_guard_true_and_false(hass) -> None:
    runtime = _runtime(hass)

    assert await evaluate_guard(hass, runtime, _transition("{{ 1 == 1 }}"), None)
    assert not await evaluate_guard(hass, runtime, _transition("{{ 1 == 2 }}"), None)


async def test_guard_uses_compiled_template(hass) -> None:
    compiled = Template("{{ 1 == 1 }}", hass)

    assert await evaluate_guard(
        hass,
        _runtime(hass),
        _transition("{{ 1 == 2 }}"),
        None,
        compiled_template=compiled,
    )


async def test_guard_error_returns_false_and_logs(hass, caplog) -> None:
    with caplog.at_level(logging.ERROR, logger="custom_components.fsm.guard"):
        result = await evaluate_guard(
            hass, _runtime(hass), _transition("{{ 1 / 0 }}"), None
        )

    assert result is False
    assert "Guard evaluation failed" in caplog.text
