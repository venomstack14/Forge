"""Comprehensive pytest suite for Forge's deterministic electrical/safety rule checker."""

from __future__ import annotations

from app.schemas.project_spec import ProjectSpec, SpecPartInstance, WireConnection
from app.services.rule_checker import run_rule_checks


def _base_valid_esp32_robot() -> ProjectSpec:
    return ProjectSpec(
        metadata={
            "id": "valid-esp32",
            "title": "Valid ESP32 Robot",
            "summary": "Properly wired with divider and common GND",
            "user_prompt": "build obstacle robot",
            "created_at": "2026-12-24T18:00:00+05:30",
            "category": "wheeled_robot",
        },
        modules=[
            {
                "id": "m1",
                "name": "Drive & Logic",
                "description": "ESP32 + L298N + HC-SR04 with divider",
                "feasibility": "BUILDABLE_NOW",
                "feasibility_reason": "Standard parts",
                "safety_tags": ["lithium_battery"],
                "safety_steps": ["Use protected BMS pack and dedicated charger."],
            }
        ],
        parts=[
            {"instance_id": "mcu_1", "library_id": "esp32_devkit_v1", "name": "ESP32", "category": "mcu", "qty": 1, "module_id": "m1", "role": "MCU", "verified": True, "unit_price_inr": 399},
            {"instance_id": "us_1", "library_id": "hcsr04_ultrasonic", "name": "HC-SR04", "category": "sensor", "qty": 1, "module_id": "m1", "role": "Sonar", "verified": True, "unit_price_inr": 79},
            {"instance_id": "div_1", "library_id": "voltage_divider_5v_3v3", "name": "Divider", "category": "passive", "qty": 1, "module_id": "m1", "role": "Level shift", "verified": True, "unit_price_inr": 10},
            {"instance_id": "drv_1", "library_id": "l298n_driver", "name": "L298N", "category": "motor_driver", "qty": 1, "module_id": "m1", "role": "Driver", "verified": True, "unit_price_inr": 175},
            {"instance_id": "mot_l", "library_id": "tt_bo_motor", "name": "BO Motor", "category": "actuator", "qty": 1, "module_id": "m1", "role": "Left wheel", "verified": True, "unit_price_inr": 65},
            {"instance_id": "bat_1", "library_id": "liion_18650_2s_pack", "name": "2S Pack", "category": "power", "qty": 1, "module_id": "m1", "role": "Battery", "verified": True, "unit_price_inr": 499},
            {"instance_id": "buck_1", "library_id": "lm2596_buck", "name": "LM2596", "category": "power", "qty": 1, "module_id": "m1", "role": "5V Buck", "verified": True, "unit_price_inr": 95},
        ],
        connections=[
            {"id": "c1", "from_part": "bat_1", "from_pin": "BAT_POS", "to_part": "buck_1", "to_pin": "IN_POS", "net_type": "power", "signal_name": "VBAT", "voltage_v": 7.4},
            {"id": "c2", "from_part": "bat_1", "from_pin": "BAT_NEG", "to_part": "buck_1", "to_pin": "IN_NEG", "net_type": "gnd", "signal_name": "GND", "voltage_v": 0},
            {"id": "c3", "from_part": "buck_1", "from_pin": "OUT_POS", "to_part": "mcu_1", "to_pin": "VIN", "net_type": "power", "signal_name": "5V", "voltage_v": 5.0},
            {"id": "c4", "from_part": "buck_1", "from_pin": "OUT_POS", "to_part": "us_1", "to_pin": "VCC", "net_type": "power", "signal_name": "5V", "voltage_v": 5.0},
            {"id": "c5", "from_part": "buck_1", "from_pin": "OUT_NEG", "to_part": "mcu_1", "to_pin": "GND", "net_type": "gnd", "signal_name": "GND", "voltage_v": 0},
            {"id": "c6", "from_part": "mcu_1", "from_pin": "GND", "to_part": "us_1", "to_pin": "GND", "net_type": "gnd", "signal_name": "GND", "voltage_v": 0},
            {"id": "c7", "from_part": "mcu_1", "from_pin": "GND", "to_part": "div_1", "to_pin": "GND", "net_type": "gnd", "signal_name": "GND", "voltage_v": 0},
            {"id": "c8", "from_part": "mcu_1", "from_pin": "GPIO13", "to_part": "us_1", "to_pin": "TRIG", "net_type": "digital", "signal_name": "TRIG", "voltage_v": 3.3},
            {"id": "c9", "from_part": "us_1", "from_pin": "ECHO", "to_part": "div_1", "to_pin": "IN_5V", "net_type": "digital", "signal_name": "ECHO_5V", "voltage_v": 5.0},
            {"id": "c10", "from_part": "div_1", "from_pin": "OUT_3V3", "to_part": "mcu_1", "to_pin": "GPIO34", "net_type": "digital", "signal_name": "ECHO_3V3", "voltage_v": 3.3},
            {"id": "c11", "from_part": "mcu_1", "from_pin": "GPIO25", "to_part": "drv_1", "to_pin": "ENA", "net_type": "pwm", "signal_name": "PWM_L", "voltage_v": 3.3},
            {"id": "c12", "from_part": "drv_1", "from_pin": "OUT1", "to_part": "mot_l", "to_pin": "POS", "net_type": "motor", "signal_name": "MOT_L+", "voltage_v": 5.5},
        ],
        power_rails=[
            {"name": "5V_REG", "voltage_v": 5.0, "source_part": "bat_1", "regulator_part": "buck_1", "max_current_ma": 2000, "estimated_draw_ma": 150, "battery_capacity_mah": 2000}
        ],
        firmware={"board_env": "esp32dev"},
        simulation={"supported": True, "profile": "wheeled_obstacle_avoidance"},
        verification={"spec_status": "VALIDATED"},
    )


def test_valid_esp32_robot_passes():
    report = run_rule_checks(_base_valid_esp32_robot())
    assert report.status == "PASS"
    assert report.error_count == 0
    assert report.power_budget[0].estimated_runtime_min is not None


def test_catches_5v_echo_directly_into_3v3_esp32():
    spec = _base_valid_esp32_robot()
    spec.connections.append(
        WireConnection(id="bad_v", from_part="us_1", from_pin="ECHO", to_part="mcu_1", to_pin="GPIO32", net_type="digital", signal_name="ECHO_RAW", voltage_v=5.0)
    )
    report = run_rule_checks(spec)
    assert report.status == "FAIL"
    assert any(f.rule_code == "VOLTAGE_MISMATCH" for f in report.findings)


def test_catches_duplicate_gpio_and_invalid_pin():
    spec = _base_valid_esp32_robot()
    spec.connections.append(
        WireConnection(id="dup", from_part="mcu_1", from_pin="GPIO25", to_part="drv_1", to_pin="IN1", net_type="digital", signal_name="CONFLICT", voltage_v=3.3)
    )
    spec.connections.append(
        WireConnection(id="bad_p", from_part="mcu_1", from_pin="GPIO99", to_part="drv_1", to_pin="IN2", net_type="digital", signal_name="FAKE", voltage_v=3.3)
    )
    codes = {f.rule_code for f in run_rule_checks(spec).findings}
    assert "DUPLICATE_PIN_CONFLICT" in codes
    assert "INVALID_PIN" in codes


def test_catches_input_only_esp32_pin_used_as_output():
    spec = _base_valid_esp32_robot()
    spec.connections.append(
        WireConnection(id="io_err", from_part="mcu_1", from_pin="GPIO34", to_part="drv_1", to_pin="IN3", net_type="digital", signal_name="BAD_OUT", voltage_v=3.3)
    )
    assert any(f.rule_code == "INPUT_ONLY_PIN_AS_OUTPUT" for f in run_rule_checks(spec).findings)


def test_catches_direct_motor_to_mcu():
    spec = _base_valid_esp32_robot()
    spec.connections.append(
        WireConnection(id="mot_bad", from_part="mcu_1", from_pin="GPIO26", to_part="mot_l", to_pin="NEG", net_type="digital", signal_name="DEAD_MCU", voltage_v=3.3)
    )
    assert any(f.rule_code == "DIRECT_MOTOR_TO_MCU" for f in run_rule_checks(spec).findings)


def test_catches_uart_tx_to_tx_and_i2c_collision():
    spec = _base_valid_esp32_robot()
    spec.parts.extend([
        SpecPartInstance(instance_id="gps_1", library_id="neo6m_gps", name="GPS", category="sensor", qty=1, module_id="m1", role="GPS", verified=True, unit_price_inr=349),
        SpecPartInstance(instance_id="oled_1", library_id="oled_ssd1306_096", name="OLED1", category="display", qty=1, module_id="m1", role="HUD", verified=True, unit_price_inr=235),
        SpecPartInstance(instance_id="oled_2", library_id="oled_ssd1306_096", name="OLED2", category="display", qty=1, module_id="m1", role="HUD2", verified=True, unit_price_inr=235),
    ])
    spec.connections.extend([
        WireConnection(id="u_bad", from_part="mcu_1", from_pin="GPIO17", to_part="gps_1", to_pin="TX", net_type="uart_tx", signal_name="UART_BUG", voltage_v=3.3),
        WireConnection(id="i2c_1", from_part="mcu_1", from_pin="GPIO21", to_part="oled_1", to_pin="SDA", net_type="i2c_sda", signal_name="SDA", voltage_v=3.3),
        WireConnection(id="i2c_2", from_part="mcu_1", from_pin="GPIO21", to_part="oled_2", to_pin="SDA", net_type="i2c_sda", signal_name="SDA", voltage_v=3.3),
    ])
    codes = {f.rule_code for f in run_rule_checks(spec).findings}
    assert "UART_NOT_CROSSED" in codes
    assert "I2C_ADDR_COLLISION" in codes


def test_catches_overcurrent_unverified_and_missing_safety_steps():
    spec = _base_valid_esp32_robot()
    spec.power_rails[0].estimated_draw_ma = 2400
    spec.parts.append(
        SpecPartInstance(instance_id="u1", library_id="mystery_chip", name="Mystery", category="sensor", qty=1, module_id="m1", role="Unknown", verified=False, unit_price_inr=99)
    )
    spec.modules[0].safety_steps = []
    report = run_rule_checks(spec)
    codes = {f.rule_code for f in report.findings}
    assert report.status == "FAIL"
    assert "RAIL_OVERCURRENT" in codes
    assert "UNVERIFIED_PART" in codes
    assert "MISSING_SAFETY_STEPS" in codes


def test_catches_missing_common_gnd_on_powered_part():
    spec = _base_valid_esp32_robot()
    spec.connections = [c for c in spec.connections if not (c.net_type == "gnd" and c.to_part == "us_1")]
    report = run_rule_checks(spec)
    assert any(f.rule_code == "MISSING_COMMON_GND" for f in report.findings)


def test_inline_spst_switch_without_gnd_pin_does_not_false_warn():
    spec = _base_valid_esp32_robot()
    spec.parts.append(
        SpecPartInstance(instance_id="sw_1", library_id="spst_rocker_switch", name="Rocker Switch", category="protection", qty=1, module_id="m1", role="Cutoff", verified=True, unit_price_inr=15)
    )
    spec.connections.append(
        WireConnection(id="sw_in", from_part="bat_1", from_pin="BAT_POS", to_part="sw_1", to_pin="IN", net_type="power", signal_name="VBAT_RAW", voltage_v=7.4)
    )
    report = run_rule_checks(spec)
    assert report.status == "PASS"
    assert not any(f.rule_code == "MISSING_COMMON_GND" for f in report.findings)
