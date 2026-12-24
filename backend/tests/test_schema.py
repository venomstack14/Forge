"""Integrity tests for ProjectSpec schema and curated parts_library.json."""

from __future__ import annotations

import json
from pathlib import Path

from app.schemas import ProjectSpec
from app.services.parts_library import get_part, get_part_map, get_pin, load_parts_library

SHARED_DIR = Path(__file__).resolve().parents[2] / "shared"


def test_parts_library_loads_and_has_minimum_parts():
    lib = load_parts_library()
    assert lib.currency == "INR"
    assert len(lib.parts) >= 20
    assert "estimate" in lib.disclaimer.lower()


def test_parts_library_ids_and_pins_are_unique():
    lib = load_parts_library()
    seen_ids: set[str] = set()
    for part in lib.parts:
        assert part.library_id not in seen_ids, f"Duplicate library_id: {part.library_id}"
        seen_ids.add(part.library_id)

        assert part.operating_voltage_min <= part.operating_voltage_max
        assert part.typical_current_ma <= part.max_current_ma
        assert part.price_inr >= 0

        pin_names: set[str] = set()
        for pin in part.pins:
            assert pin.name not in pin_names, (
                f"Duplicate pin {pin.name} on {part.library_id}"
            )
            pin_names.add(pin.name)


def test_critical_parts_and_safety_tags_present():
    parts = get_part_map()
    assert "esp32_devkit_v1" in parts
    assert "arduino_uno_r3" in parts
    assert "l298n_driver" in parts
    assert "hcsr04_ultrasonic" in parts
    assert "voltage_divider_5v_3v3" in parts

    esp32 = get_part("esp32_devkit_v1")
    assert esp32 is not None
    assert esp32.logic_voltage == 3.3
    gpio34 = get_pin(esp32, "GPIO34")
    assert gpio34 is not None and "input_only" in gpio34.capabilities

    hcsr04 = get_part("hcsr04_ultrasonic")
    assert hcsr04 is not None
    echo = get_pin(hcsr04, "ECHO")
    assert echo is not None and echo.voltage_nominal == 5.0

    liion = get_part("liion_18650_2s_pack")
    assert liion is not None
    assert "lithium_battery" in liion.safety_tags


def test_project_spec_validates_minimal_and_exports_schema():
    spec = ProjectSpec(
        metadata={
            "id": "test-bot",
            "title": "Test Bot",
            "summary": "Minimal validation test spec",
            "user_prompt": "build a test robot",
            "created_at": "2026-12-24T17:00:00+05:30",
        },
        modules=[
            {
                "id": "drive",
                "name": "Drive Base",
                "description": "Two BO motors on acrylic chassis",
                "feasibility": "BUILDABLE_NOW",
                "feasibility_reason": "Standard beginner kit parts",
            }
        ],
        firmware={"board_env": "esp32dev"},
        simulation={"supported": True, "profile": "wheeled_obstacle_avoidance"},
        verification={"spec_status": "SAMPLE"},
    )
    assert spec.verification.hardware_status == "NOT_TESTED"
    assert spec.firmware.status == "NOT_RUN"

    schema_file = SHARED_DIR / "project_spec.schema.json"
    assert schema_file.exists(), "Run backend/scripts/export_schema.py first"
    exported = json.loads(schema_file.read_text(encoding="utf-8"))
    assert exported.get("title") == "ProjectSpec"
    assert "modules" in exported.get("properties", {})
