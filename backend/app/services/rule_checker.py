"""Deterministic electrical, pinout, power-budget, and safety rule checker (ZERO LLM)."""

from __future__ import annotations

from collections import defaultdict

from app.schemas.checks import PowerRailSummary, RuleCheckReport, RuleFinding
from app.schemas.project_spec import ProjectSpec
from app.services.parts_library import get_part_map, get_pin


def _add_finding(
    findings: list[RuleFinding],
    severity: str,
    rule_code: str,
    message: str,
    part_ids: list[str] | None = None,
    connection_ids: list[str] | None = None,
    suggestion: str = "",
) -> None:
    findings.append(
        RuleFinding(
            id=f"rf_{len(findings) + 1}",
            severity=severity,  # type: ignore[arg-type]
            rule_code=rule_code,
            message=message,
            part_ids=part_ids or [],
            connection_ids=connection_ids or [],
            suggestion=suggestion,
        )
    )


def run_rule_checks(spec: ProjectSpec) -> RuleCheckReport:
    """Validate pins, voltage, current, GND, I2C, UART, motor drives, and safety steps."""
    library = get_part_map()
    part_map = {p.instance_id: p for p in spec.parts}
    findings: list[RuleFinding] = []

    # 1. Part verification status
    for p in spec.parts:
        rec = library.get(p.library_id)
        if rec is None or not p.verified:
            _add_finding(
                findings,
                "warning",
                "UNVERIFIED_PART",
                f"Part '{p.name}' ({p.instance_id} / {p.library_id}) is not verified in parts_library.json.",
                part_ids=[p.instance_id],
                suggestion="Confirm pinout, voltage ratings, and current draw directly from the vendor datasheet.",
            )

    # Track pin usage & buses
    mcu_gpio_usage: dict[tuple[str, str], list[str]] = defaultdict(list)
    i2c_addrs_seen: dict[str, list[tuple[str, str]]] = defaultdict(list)
    gnd_connected_parts: set[str] = set()
    powered_parts: set[str] = set()

    # 2. Per-connection checks
    for conn in spec.connections:
        src = part_map.get(conn.from_part)
        dst = part_map.get(conn.to_part)
        if src is None:
            _add_finding(
                findings,
                "error",
                "UNKNOWN_PART_REF",
                f"Connection '{conn.signal_name}' references missing part '{conn.from_part}'.",
                connection_ids=[conn.id],
                suggestion="Remove the dangling wire or add the missing part instance.",
            )
            continue
        if dst is None:
            _add_finding(
                findings,
                "error",
                "UNKNOWN_PART_REF",
                f"Connection '{conn.signal_name}' references missing part '{conn.to_part}'.",
                connection_ids=[conn.id],
                suggestion="Remove the dangling wire or add the missing part instance.",
            )
            continue

        src_rec = library.get(src.library_id)
        dst_rec = library.get(dst.library_id)
        src_pin = get_pin(src_rec, conn.from_pin) if src_rec else None
        dst_pin = get_pin(dst_rec, conn.to_pin) if dst_rec else None

        if src_rec and src_pin is None:
            _add_finding(
                findings,
                "error",
                "INVALID_PIN",
                f"Pin '{conn.from_pin}' does not exist on '{src.name}' ({src.instance_id}).",
                part_ids=[src.instance_id],
                connection_ids=[conn.id],
                suggestion=f"Use a valid pin from {src.library_id} datasheet.",
            )
        if dst_rec and dst_pin is None:
            _add_finding(
                findings,
                "error",
                "INVALID_PIN",
                f"Pin '{conn.to_pin}' does not exist on '{dst.name}' ({dst.instance_id}).",
                part_ids=[dst.instance_id],
                connection_ids=[conn.id],
                suggestion=f"Use a valid pin from {dst.library_id} datasheet.",
            )

        if conn.net_type == "gnd":
            gnd_connected_parts.add(conn.from_part)
            gnd_connected_parts.add(conn.to_part)
        if conn.net_type == "power":
            powered_parts.add(conn.to_part)

        # Direct motor wired to MCU GPIO check
        if (src.category == "mcu" and dst.category == "actuator" and dst.library_id in {"tt_bo_motor", "water_pump_5v", "nema17_stepper"}) or (
            dst.category == "mcu" and src.category == "actuator" and src.library_id in {"tt_bo_motor", "water_pump_5v", "nema17_stepper"}
        ):
            if conn.net_type != "gnd":
                _add_finding(
                    findings,
                    "error",
                    "DIRECT_MOTOR_TO_MCU",
                    f"Inductive motor/pump '{conn.from_part}->{conn.to_part}' cannot be wired directly to an MCU GPIO pin.",
                    part_ids=[src.instance_id, dst.instance_id],
                    connection_ids=[conn.id],
                    suggestion="Insert an H-bridge (L298N/TB6612FNG), MOSFET/relay driver, or stepper driver (A4988).",
                )

        if src_pin is None or dst_pin is None:
            continue

        # Logic / supply voltage mismatch check (e.g. HC-SR04 5V ECHO -> ESP32 3.3V GPIO!)
        src_v = (
            src_pin.voltage_nominal
            if src_pin.voltage_nominal is not None
            else conn.voltage_v
        )
        if dst_pin.voltage_max is not None and conn.net_type != "gnd":
            if src_v > dst_pin.voltage_max + 0.35:
                _add_finding(
                    findings,
                    "error",
                    "VOLTAGE_MISMATCH",
                    f"{src.instance_id}.{src_pin.name} outputs ~{src_v:.1f}V into {dst.instance_id}.{dst_pin.name} (max {dst_pin.voltage_max:.1f}V) on '{conn.signal_name}'.",
                    part_ids=[src.instance_id, dst.instance_id],
                    connection_ids=[conn.id],
                    suggestion="Add a 10kΩ/20kΩ voltage divider, logic level shifter, or compatible regulator.",
                )

        # UART TX->TX / RX->RX crossover check
        if src_pin.type == "uart_tx" and dst_pin.type == "uart_tx":
            _add_finding(
                findings,
                "error",
                "UART_NOT_CROSSED",
                f"UART TX connected to TX ({src.instance_id}.{src_pin.name} → {dst.instance_id}.{dst_pin.name}).",
                part_ids=[src.instance_id, dst.instance_id],
                connection_ids=[conn.id],
                suggestion="Cross UART lines: connect TX → RX and RX → TX.",
            )
        if src_pin.type == "uart_rx" and dst_pin.type == "uart_rx":
            _add_finding(
                findings,
                "error",
                "UART_NOT_CROSSED",
                f"UART RX connected to RX ({src.instance_id}.{src_pin.name} → {dst.instance_id}.{dst_pin.name}).",
                part_ids=[src.instance_id, dst.instance_id],
                connection_ids=[conn.id],
                suggestion="Cross UART lines: connect TX → RX and RX → TX.",
            )

        # Input-only pin used as output (e.g. ESP32 GPIO34/35 driven OUT)
        if "input_only" in src_pin.capabilities and conn.net_type in {"pwm", "motor", "digital"}:
            if dst_pin.type in {"digital_in", "enable", "pwm"}:
                _add_finding(
                    findings,
                    "error",
                    "INPUT_ONLY_PIN_AS_OUTPUT",
                    f"{src.instance_id}.{src_pin.name} is input-only and cannot drive {dst.instance_id}.{dst_pin.name}.",
                    part_ids=[src.instance_id, dst.instance_id],
                    connection_ids=[conn.id],
                    suggestion="Move this output signal to an output-capable GPIO pin.",
                )

        # PWM capability check
        if conn.net_type == "pwm":
            if src.category == "mcu" and "pwm" not in src_pin.capabilities:
                _add_finding(
                    findings,
                    "error",
                    "PWM_UNSUPPORTED_PIN",
                    f"PWM signal '{conn.signal_name}' assigned to non-PWM pin {src.instance_id}.{src_pin.name}.",
                    part_ids=[src.instance_id],
                    connection_ids=[conn.id],
                    suggestion="Select a pin with PWM capability.",
                )

        # Analog capability check
        if conn.net_type == "analog":
            if dst.category == "mcu" and "adc" not in dst_pin.capabilities:
                _add_finding(
                    findings,
                    "error",
                    "ADC_UNSUPPORTED_PIN",
                    f"Analog signal '{conn.signal_name}' assigned to non-ADC pin {dst.instance_id}.{dst_pin.name}.",
                    part_ids=[dst.instance_id],
                    connection_ids=[conn.id],
                    suggestion="Move analog read to an ADC-capable pin.",
                )

        # Track shared MCU GPIO conflicts (ignore GND/power and I2C bus sharing)
        if conn.net_type not in {"gnd", "power", "i2c_sda", "i2c_scl"}:
            if src.category == "mcu":
                mcu_gpio_usage[(src.instance_id, src_pin.name)].append(conn.id)
            if dst.category == "mcu":
                mcu_gpio_usage[(dst.instance_id, dst_pin.name)].append(conn.id)

        # Track I2C addresses
        for inst, pin in ((src, src_pin), (dst, dst_pin)):
            if pin.i2c_addr and conn.net_type == "i2c_sda":
                entry = (inst.instance_id, inst.name)
                if entry not in i2c_addrs_seen[pin.i2c_addr]:
                    i2c_addrs_seen[pin.i2c_addr].append(entry)

    # 3. Duplicate GPIO conflicts
    for (inst_id, pin_name), conn_ids in mcu_gpio_usage.items():
        if len(conn_ids) > 1:
            _add_finding(
                findings,
                "error",
                "DUPLICATE_PIN_CONFLICT",
                f"MCU pin {inst_id}.{pin_name} is assigned to {len(conn_ids)} different non-bus signals.",
                part_ids=[inst_id],
                connection_ids=conn_ids,
                suggestion="Assign each exclusive signal to its own free GPIO pin.",
            )

    # 4. I2C address collisions
    for addr, devices in i2c_addrs_seen.items():
        if len(devices) > 1:
            _add_finding(
                findings,
                "error",
                "I2C_ADDR_COLLISION",
                f"I2C address collision at {addr}: " + ", ".join(f"{d[0]} ({d[1]})" for d in devices),
                part_ids=[d[0] for d in devices],
                suggestion="Change one device's AD0/address jumper or use an I2C multiplexer (TCA9548A).",
            )

    # 5. Common GND check (only for parts that actually have a GND pin!)
    if spec.connections:
        active_parts_with_power = {
            p.instance_id
            for p in spec.parts
            if p.instance_id in powered_parts
            and (
                (rec := library.get(p.library_id)) is None
                or any(pin.type == "ground" for pin in rec.pins)
            )
        }
        missing_gnd = active_parts_with_power - gnd_connected_parts
        for pid in sorted(missing_gnd):
            _add_finding(
                findings,
                "warning",
                "MISSING_COMMON_GND",
                f"Powered part '{pid}' has no explicit GND wire in the netlist.",
                part_ids=[pid],
                suggestion="Connect GND back to the common system ground rail.",
            )
        if not gnd_connected_parts:
            _add_finding(
                findings,
                "error",
                "NO_COMMON_GND",
                "No GND connections found anywhere in the wiring netlist.",
                suggestion="Tie battery NEG, regulator GND, MCU GND, and driver GND together.",
            )
    else:
        _add_finding(
            findings,
            "info",
            "EMPTY_NETLIST",
            "No pin-to-pin wiring connections are defined yet; electrical pin checks were skipped.",
            suggestion="Add pin connections in the Wiring tab or generate a full wired spec.",
        )

    # 6. Power rail current & runtime budget
    power_budget: list[PowerRailSummary] = []
    for rail in spec.power_rails:
        max_ma = max(rail.max_current_ma, 1.0)
        util = round((rail.estimated_draw_ma / max_ma) * 100.0, 1)
        runtime_min = (
            round((rail.battery_capacity_mah / max(rail.estimated_draw_ma, 1.0)) * 60.0, 1)
            if rail.battery_capacity_mah
            else None
        )
        if util > 100.0:
            st = "fail"
            _add_finding(
                findings,
                "error",
                "RAIL_OVERCURRENT",
                f"Power rail '{rail.name}' draws {rail.estimated_draw_ma:.0f}mA, exceeding max {rail.max_current_ma:.0f}mA ({util:.0f}%).",
                part_ids=[rail.regulator_part or rail.source_part],
                suggestion="Upgrade to a higher-current buck converter/battery or reduce actuator load.",
            )
        elif util > 80.0:
            st = "warn"
            _add_finding(
                findings,
                "warning",
                "RAIL_HIGH_UTILIZATION",
                f"Power rail '{rail.name}' is at {util:.0f}% capacity ({rail.estimated_draw_ma:.0f}/{rail.max_current_ma:.0f}mA).",
                part_ids=[rail.regulator_part or rail.source_part],
                suggestion="Add at least 20–30% current headroom for startup/stall spikes.",
            )
        else:
            st = "ok"

        power_budget.append(
            PowerRailSummary(
                name=rail.name,
                voltage_v=rail.voltage_v,
                max_current_ma=rail.max_current_ma,
                estimated_draw_ma=rail.estimated_draw_ma,
                utilization_pct=util,
                status=st,  # type: ignore[arg-type]
                estimated_runtime_min=runtime_min,
            )
        )

    # 7. Safety coverage check
    sensitive_tags = {"mains_voltage", "lithium_battery", "laser", "flying", "human_carrying"}
    for mod in spec.modules:
        risky = [t for t in mod.safety_tags if t in sensitive_tags]
        if risky and not mod.safety_steps:
            _add_finding(
                findings,
                "error",
                "MISSING_SAFETY_STEPS",
                f"Module '{mod.name}' carries safety tag(s) {risky} but has zero safety_steps.",
                suggestion="Add explicit safety precautions before powering or building this module.",
            )

    errors = sum(1 for f in findings if f.severity == "error")
    warnings = sum(1 for f in findings if f.severity == "warning")
    infos = sum(1 for f in findings if f.severity == "info")

    overall = "FAIL" if errors > 0 else "WARN" if warnings > 0 else "PASS"
    return RuleCheckReport(
        status=overall,  # type: ignore[arg-type]
        error_count=errors,
        warning_count=warnings,
        info_count=infos,
        findings=findings,
        power_budget=power_budget,
    )
