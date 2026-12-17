"""Tests for FSM service registration and handlers."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import ANY, AsyncMock

import pytest
import voluptuous as vol
from homeassistant.core import ServiceCall
from homeassistant.exceptions import ServiceValidationError

from custom_components.fsm.const import (
    DATA_RUNTIMES,
    DOMAIN,
    SERVICE_SET_STATE,
    SERVICE_TRIGGER,
)
from custom_components.fsm.exceptions import FSMRuntimeError
from custom_components.fsm.services import _resolve_runtime, async_register_services


def _make_runtime(
    fsm_id: str = "fsm_a", entity_id: str = "select.fsm_a"
) -> SimpleNamespace:
    return SimpleNamespace(
        entity=SimpleNamespace(entity_id=entity_id),
        async_handle_trigger=AsyncMock(),
        async_force_state=AsyncMock(),
    )


async def _register(hass, runtimes: dict) -> None:
    hass.data[DOMAIN] = {DATA_RUNTIMES: runtimes}
    await async_register_services(hass)


async def test_register_services_registers_both_with_schemas(hass) -> None:
    await _register(hass, {})

    services = hass.services.async_services()[DOMAIN]
    assert SERVICE_TRIGGER in services
    assert SERVICE_SET_STATE in services
    # Each registration carries a voluptuous schema.
    assert services[SERVICE_TRIGGER].schema is not None
    assert services[SERVICE_SET_STATE].schema is not None


async def test_register_services_is_idempotent(hass) -> None:
    await _register(hass, {})
    first = hass.services.async_services()[DOMAIN][SERVICE_TRIGGER].job

    await async_register_services(hass)

    # The second call must be a no-op: the registered handler stays the same.
    assert hass.services.async_services()[DOMAIN][SERVICE_TRIGGER].job is first


async def test_trigger_resolves_by_fsm_id(hass) -> None:
    runtime = _make_runtime()
    await _register(hass, {"fsm_a": runtime})

    await hass.services.async_call(
        DOMAIN,
        SERVICE_TRIGGER,
        {"fsm_id": "fsm_a", "trigger_id": "go"},
        blocking=True,
    )

    runtime.async_handle_trigger.assert_awaited_once_with(
        "go", {"service": True}, ANY
    )


async def test_trigger_resolves_by_entity_id(hass) -> None:
    runtime = _make_runtime()
    await _register(hass, {"fsm_a": runtime})

    await hass.services.async_call(
        DOMAIN,
        SERVICE_TRIGGER,
        {"entity_id": "select.fsm_a", "trigger_id": "go"},
        blocking=True,
    )

    runtime.async_handle_trigger.assert_awaited_once_with(
        "go", {"service": True}, ANY
    )


async def test_trigger_accepts_matching_fsm_id_and_entity_id(hass) -> None:
    runtime = _make_runtime()
    await _register(hass, {"fsm_a": runtime})

    await hass.services.async_call(
        DOMAIN,
        SERVICE_TRIGGER,
        {"fsm_id": "fsm_a", "entity_id": "select.fsm_a", "trigger_id": "go"},
        blocking=True,
    )

    runtime.async_handle_trigger.assert_awaited_once_with(
        "go", {"service": True}, ANY
    )


async def test_trigger_rejects_conflicting_target(hass) -> None:
    runtime = _make_runtime()
    await _register(hass, {"fsm_a": runtime})

    with pytest.raises(ServiceValidationError, match="does not match"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_TRIGGER,
            {
                "fsm_id": "fsm_a",
                "entity_id": "select.other",
                "trigger_id": "go",
            },
            blocking=True,
        )


async def test_trigger_rejects_unknown_fsm_id(hass) -> None:
    await _register(hass, {})

    with pytest.raises(ServiceValidationError, match="Unknown FSM id"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_TRIGGER,
            {"fsm_id": "nope", "trigger_id": "go"},
            blocking=True,
        )


async def test_trigger_rejects_unknown_entity_id(hass) -> None:
    await _register(hass, {})

    with pytest.raises(ServiceValidationError, match="Unknown FSM entity_id"):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_TRIGGER,
            {"entity_id": "select.nope", "trigger_id": "go"},
            blocking=True,
        )


async def test_trigger_requires_a_target(hass) -> None:
    await _register(hass, {})

    # The service schema rejects calls without fsm_id or entity_id.
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_TRIGGER,
            {"trigger_id": "go"},
            blocking=True,
        )


async def test_resolve_runtime_without_target_raises(hass) -> None:
    """The resolver itself rejects a call without a target."""
    hass.data[DOMAIN] = {DATA_RUNTIMES: {}}

    with pytest.raises(ServiceValidationError, match="Either fsm_id or entity_id"):
        _resolve_runtime(hass, ServiceCall(hass, DOMAIN, SERVICE_TRIGGER, {}))


async def test_set_state_forces_state(hass) -> None:
    runtime = _make_runtime()
    await _register(hass, {"fsm_a": runtime})

    await hass.services.async_call(
        DOMAIN,
        SERVICE_SET_STATE,
        {"fsm_id": "fsm_a", "state": "active"},
        blocking=True,
    )

    runtime.async_force_state.assert_awaited_once_with("active")


async def test_set_state_wraps_runtime_error(hass) -> None:
    runtime = _make_runtime()
    runtime.async_force_state = AsyncMock(
        side_effect=FSMRuntimeError("Invalid state 'bad' for FSM 'fsm_a'")
    )
    await _register(hass, {"fsm_a": runtime})

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            SERVICE_SET_STATE,
            {"fsm_id": "fsm_a", "state": "bad"},
            blocking=True,
        )
