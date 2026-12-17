"""Tests for template compilation and rendering helpers."""

from __future__ import annotations

import pytest
from homeassistant.exceptions import TemplateError
from homeassistant.helpers.template import Template

from custom_components.fsm.models import FSMConfig, TransitionConfig
from custom_components.fsm.runtime import FSMRuntime
from custom_components.fsm.templating import (
    build_fsm_context,
    compile_template_value,
    is_template_string,
    render_fsm_variables,
    render_template_value,
)


def test_is_template_string_detects_markers() -> None:
    assert is_template_string("{{ 1 + 1 }}")
    assert is_template_string("{% if true %}{% endif %}")
    assert is_template_string("{# comment #}")
    assert not is_template_string("idle")
    assert not is_template_string("50%")


async def test_compile_template_value_recurses_and_keeps_plain_values(hass) -> None:
    compiled = compile_template_value(
        hass,
        {
            "state": "idle",
            "count": 3,
            "label": "{{ 1 + 1 }}",
            "nested": ["plain", "{{ 2 + 2 }}"],
        },
    )

    assert compiled["state"] == "idle"
    assert compiled["count"] == 3
    assert isinstance(compiled["label"], Template)
    assert isinstance(compiled["nested"][1], Template)
    assert compiled["label"].async_render({}, parse_result=True) == 2


async def test_render_template_value_renders_and_parses_result(hass) -> None:
    assert render_template_value(hass, "{{ 1 + 1 }}", {}) == 2
    assert render_template_value(hass, "idle", {}) == "idle"

    rendered = render_template_value(
        hass,
        {"value": "{{ 6 * 7 }}", "items": ["{{ 1 + 1 }}"]},
        {},
    )
    assert rendered == {"value": 42, "items": [2]}


async def test_render_template_value_raises_for_invalid_template(hass) -> None:
    with pytest.raises(TemplateError):
        render_template_value(hass, "{{ 1 / 0 }}", {})

    assert render_template_value(hass, "{{ 1 / 0 }}", {}, safe=True) == "{{ 1 / 0 }}"


async def test_render_fsm_variables_resolves_chained_variables(hass) -> None:
    variables = {
        "base": 1,
        "next": "{{ variables.base + 1 }}",
    }

    assert render_fsm_variables(hass, variables, {}) == {"base": 1, "next": 2}
    assert render_fsm_variables(hass, variables, {}, iterative=True) == {
        "base": 1,
        "next": 2,
    }


async def test_build_fsm_context_exposes_fsm_trigger_and_transition(hass) -> None:
    config = FSMConfig(
        id="test_fsm",
        name="Test FSM",
        states=["idle", "active"],
        initial_state="idle",
        variables={"mirror": "{{ fsm.state }}"},
    )
    runtime = FSMRuntime(hass, config)
    transition = TransitionConfig(
        from_state="idle", to_state="active", trigger_id="go", id="idle_to_active"
    )

    context = build_fsm_context(
        hass,
        runtime,
        {"trigger": {"id": "go", "platform": "event"}},
        transition,
        trigger_id="go",
    )

    assert context["fsm"] == {
        "id": "test_fsm",
        "name": "Test FSM",
        "state": "idle",
        "previous_state": None,
    }
    assert context["trigger"] == {"id": "go", "platform": "event"}
    assert context["trigger_id"] == "go"
    assert context["from_state"] == "idle"
    assert context["to_state"] == "active"
    assert context["mirror"] == "idle"
