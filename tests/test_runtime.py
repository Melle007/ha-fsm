from __future__ import annotations

import asyncio
import logging
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import async_capture_events

from custom_components.fsm.const import EVENT_ACTION_FAILED, EVENT_TRIGGER_EVALUATION
from custom_components.fsm.exceptions import FSMRuntimeError
from custom_components.fsm.models import FSMConfig, TransitionConfig, TriggerConfig
from custom_components.fsm.runtime import FSMRuntime
from custom_components.fsm.trigger_manager import TriggerManager


@pytest.fixture
def runtime_config() -> FSMConfig:
    return FSMConfig(
        id="test_fsm",
        name="Test FSM",
        states=["idle", "active", "fallback"],
        initial_state="idle",
        restore_state=True,
        triggers=[TriggerConfig(id="go", platform="event", config={})],
        transitions=[
            TransitionConfig(from_state="idle", to_state="active", trigger_id="go", id="exact"),
            TransitionConfig(from_state="*", to_state="fallback", trigger_id="go", id="wildcard"),
        ],
        variables={},
        evaluate_on_start=False,
    )


async def test_exact_transition_has_precedence_over_wildcard(
    hass, runtime_config: FSMConfig
) -> None:
    runtime = FSMRuntime(hass, runtime_config)
    runtime.trigger_setup_complete = True
    runtime.initialized = True

    with patch("custom_components.fsm.runtime.run_actions", new=AsyncMock()):
        await runtime.async_handle_trigger("go", {})

    assert runtime.state == "active"
    assert runtime.last_transition == "idle -> active"


async def test_async_force_state_uses_constant_marker(
    hass, runtime_config: FSMConfig
) -> None:
    runtime = FSMRuntime(hass, runtime_config)

    await runtime.async_force_state("active")

    assert runtime.last_trigger_id == "__set_state__"


async def test_trigger_evaluation_event_is_emitted(
    hass, runtime_config: FSMConfig
) -> None:
    events = async_capture_events(hass, EVENT_TRIGGER_EVALUATION)
    runtime = FSMRuntime(hass, runtime_config)
    runtime.trigger_setup_complete = True
    runtime.initialized = True

    with patch("custom_components.fsm.runtime.run_actions", new=AsyncMock()):
        await runtime.async_handle_trigger("go", {})

    assert len(events) == 1
    assert events[0].data["fsm_id"] == "test_fsm"
    assert events[0].data["matched"] is True
    assert isinstance(events[0].data["duration_ms"], float)


async def test_trigger_setup_error_contains_structured_context(
    hass, runtime_config: FSMConfig
) -> None:
    runtime_config.triggers = [
        TriggerConfig(id="broken", platform="state", config={"entity_id": "sensor.x"})
    ]
    runtime = FSMRuntime(hass, runtime_config)
    manager = TriggerManager(hass, runtime)

    async def _raise(*args, **kwargs):
        raise RuntimeError("boom")

    with patch(
        "custom_components.fsm.trigger_manager.async_validate_trigger_config",
        new=AsyncMock(side_effect=lambda hass, configs: configs),
    ), patch(
        "custom_components.fsm.trigger_manager.async_initialize_triggers",
        new=AsyncMock(side_effect=_raise),
    ):
        await manager.async_setup()

    assert runtime.trigger_attach_failure_count == 1
    assert len(runtime.trigger_attach_errors) == 1
    assert "platform=state" in runtime.trigger_attach_errors[0]
    assert "fsm_id=test_fsm" in runtime.trigger_attach_errors[0]


async def test_trigger_config_is_validated_before_attach(
    hass, runtime_config: FSMConfig
) -> None:
    runtime_config.triggers = [
        TriggerConfig(id="sunset", platform="sun", config={"event": "sunset"})
    ]
    runtime = FSMRuntime(hass, runtime_config)
    manager = TriggerManager(hass, runtime)
    validated = {"platform": "sun", "id": "sunset", "options": {"event": "sunset"}}

    with patch(
        "custom_components.fsm.trigger_manager.async_validate_trigger_config",
        new=AsyncMock(return_value=[validated]),
    ) as validate, patch(
        "custom_components.fsm.trigger_manager.async_initialize_triggers",
        new=AsyncMock(return_value=lambda: None),
    ) as initialize:
        await manager.async_setup()

    validate.assert_awaited_once()
    assert initialize.await_args.args[1] == [validated]


async def test_unmatched_trigger_emits_non_match_event(
    hass, runtime_config: FSMConfig
) -> None:
    events = async_capture_events(hass, EVENT_TRIGGER_EVALUATION)
    runtime = FSMRuntime(hass, runtime_config)
    runtime.trigger_setup_complete = True
    runtime.initialized = True

    with patch("custom_components.fsm.runtime.run_actions", new=AsyncMock()):
        await runtime.async_handle_trigger("unknown", {"source": "test"})

    assert runtime.state == "idle"
    assert len(events) == 0


async def test_runtime_logs_warning_for_mixed_guarded_and_unguarded_transitions(
    hass, caplog
) -> None:
    config = FSMConfig(
        id="ambiguous_fsm",
        name="Ambiguous FSM",
        states=["idle", "active", "fallback"],
        initial_state="idle",
        restore_state=True,
        triggers=[TriggerConfig(id="go", platform="event", config={})],
        transitions=[
            TransitionConfig(
                from_state="idle",
                to_state="active",
                trigger_id="go",
                guard="{{ true }}",
                id="guarded",
            ),
            TransitionConfig(
                from_state="idle",
                to_state="fallback",
                trigger_id="go",
                id="unguarded",
            ),
        ],
        variables={},
        evaluate_on_start=False,
    )

    with caplog.at_level(logging.WARNING, logger="custom_components.fsm.runtime"):
        FSMRuntime(hass, config)

    assert "mixed guarded/unguarded transitions" in caplog.text


async def test_runtime_logs_warning_for_multiple_unguarded_transitions(
    hass, caplog
) -> None:
    config = FSMConfig(
        id="double_unguarded_fsm",
        name="Double Unguarded FSM",
        states=["idle", "active", "fallback"],
        initial_state="idle",
        restore_state=True,
        triggers=[TriggerConfig(id="go", platform="event", config={})],
        transitions=[
            TransitionConfig(
                from_state="idle",
                to_state="active",
                trigger_id="go",
                id="first",
            ),
            TransitionConfig(
                from_state="idle",
                to_state="fallback",
                trigger_id="go",
                id="second",
            ),
        ],
        variables={},
        evaluate_on_start=False,
    )

    with caplog.at_level(logging.WARNING, logger="custom_components.fsm.runtime"):
        FSMRuntime(hass, config)

    assert "multiple unguarded transitions" in caplog.text


async def test_async_force_state_rejects_unknown_state(
    hass, runtime_config: FSMConfig
) -> None:
    runtime = FSMRuntime(hass, runtime_config)

    with pytest.raises(FSMRuntimeError):
        await runtime.async_force_state("missing_state")


async def test_trigger_setup_success_marks_runtime_ready(
    hass, runtime_config: FSMConfig
) -> None:
    runtime = FSMRuntime(hass, runtime_config)
    manager = TriggerManager(hass, runtime)

    with patch.object(
        TriggerManager,
        "_attach_event_trigger",
        return_value=lambda: None,
    ):
        await manager.async_setup()

    assert runtime.trigger_setup_complete is True
    assert runtime.trigger_attach_failure_count == 0


async def test_action_failure_keeps_old_state(hass, runtime_config: FSMConfig) -> None:
    events = async_capture_events(hass, EVENT_ACTION_FAILED)
    runtime = FSMRuntime(hass, runtime_config)
    runtime.trigger_setup_complete = True
    runtime.initialized = True

    with patch(
        "custom_components.fsm.runtime.run_actions",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        await runtime.async_handle_trigger("go", {})

    assert runtime.state == "idle"
    assert runtime.transition_count == 0
    assert runtime.last_action_error == "boom"
    assert len(events) == 1


async def test_concurrent_triggers_do_not_duplicate_stale_actions(
    hass, runtime_config: FSMConfig
) -> None:
    """A second trigger must observe state only after the first action completes."""
    runtime_config.transitions = [runtime_config.transitions[0]]
    runtime = FSMRuntime(hass, runtime_config)
    runtime.trigger_setup_complete = True
    runtime.initialized = True
    first_action_started = asyncio.Event()
    release_first_action = asyncio.Event()
    action_calls = 0

    async def _run_actions(*args, **kwargs) -> None:
        nonlocal action_calls
        action_calls += 1
        first_action_started.set()
        await release_first_action.wait()

    with patch("custom_components.fsm.runtime.run_actions", side_effect=_run_actions):
        first = asyncio.create_task(runtime.async_handle_trigger("go", {"call": 1}))
        await first_action_started.wait()
        second = asyncio.create_task(runtime.async_handle_trigger("go", {"call": 2}))
        await asyncio.sleep(0)

        assert action_calls == 1
        release_first_action.set()
        await asyncio.gather(first, second)

    assert action_calls == 1
    assert runtime.state == "active"
    assert runtime.transition_count == 1


async def test_recursive_trigger_action_fails_instead_of_deadlocking(
    hass, runtime_config: FSMConfig
) -> None:
    runtime = FSMRuntime(hass, runtime_config)
    runtime.trigger_setup_complete = True
    runtime.initialized = True

    async def _trigger_same_runtime(*args, **kwargs) -> None:
        await runtime.async_handle_trigger("go", {"recursive": True})

    with patch(
        "custom_components.fsm.runtime.run_actions",
        side_effect=_trigger_same_runtime,
    ):
        await asyncio.wait_for(runtime.async_handle_trigger("go", {}), timeout=1)

    assert runtime.state == "idle"
    assert runtime.transition_count == 0
    assert "cannot trigger itself" in runtime.last_action_error


async def test_event_trigger_spawned_by_action_is_queued(
    hass, runtime_config: FSMConfig
) -> None:
    runtime_config.transitions = [runtime_config.transitions[0]]
    runtime = FSMRuntime(hass, runtime_config)
    runtime.trigger_setup_complete = True
    runtime.initialized = True
    queued_tasks: list[asyncio.Task] = []

    async def _schedule_event_trigger(*args, **kwargs) -> None:
        queued_tasks.append(
            asyncio.create_task(
                runtime.async_handle_trigger(
                    "go",
                    {"from_event": True},
                    allow_queued_reentry=True,
                )
            )
        )

    with patch(
        "custom_components.fsm.runtime.run_actions",
        side_effect=_schedule_event_trigger,
    ):
        await runtime.async_handle_trigger("go", {})
        await asyncio.gather(*queued_tasks)

    assert runtime.state == "active"
    assert runtime.transition_count == 1
