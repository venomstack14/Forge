"""Deterministic post-validator that grounds LLM-generated specs against parts_library.json."""

from __future__ import annotations

from app.schemas.parts import SafetyTag
from app.schemas.project_spec import ProjectSpec
from app.services.parts_library import get_part_map

MANDATORY_SAFETY_STEPS: dict[SafetyTag, str] = {
    "mains_voltage": (
        "MAINS VOLTAGE HAZARD (110/230V AC): Never wire exposed AC mains on a breadboard. "
        "Use a certified enclosed power supply or qualified electrician; disconnect AC and verify 0V before touching."
    ),
    "lithium_battery": (
        "LITHIUM BATTERY SAFETY: Use only a protected cell/pack with a BMS and dedicated Li-ion charger. "
        "Stop immediately if swollen, punctured, or hot; never short terminals or charge unattended."
    ),
    "laser": (
        "LASER HAZARD: Never use Class 3B/4 or uncertified lasers near eyes, reflective surfaces, or crowds. "
        "Confirm laser class rating and wear proper wavelength-specific eye protection if applicable."
    ),
    "flying": (
        "FLIGHT SAFETY: Never attempt DIY human-carrying flight systems. For small UAVs, remove propellers "
        "during bench tests, respect local DGCA/aviation regulations, and keep a kill-switch ready."
    ),
    "human_carrying": (
        "HUMAN-CARRYING SAFETY: Do not build uncertified load-bearing or motorized human-carrying hardware; "
        "mechanical or actuator failure can cause severe injury or death."
    ),
    "high_current": (
        "HIGH CURRENT: Add a physical cutoff switch and appropriate fuse/wire gauge; check connectors for overheating."
    ),
    "sharp_moving_parts": (
        "MOVING PARTS: Keep fingers, hair, and loose wires clear of wheels/servos/blades during testing."
    ),
}


def ground_and_validate_spec(spec: ProjectSpec) -> tuple[ProjectSpec, list[str]]:
    """Ground parts strictly against parts_library.json and enforce honesty/safety invariants."""
    library = get_part_map()
    warnings: list[str] = []
    unverified_count = 0

    for part in spec.parts:
        rec = library.get(part.library_id)
        if rec is None:
            part.verified = False
            part.unverified_reason = (
                f"'{part.library_id}' is not in curated parts_library.json. "
                "Pinout, voltage, current, and INR price are unverified estimates."
            )
            part.datasheet_url = None
            unverified_count += 1
            warnings.append(
                f"Unverified part flagged: {part.name} ({part.instance_id} / {part.library_id})"
            )
        else:
            # Ground authoritative fields from our verified catalog (LLM cannot spoof these)
            part.verified = rec.verified
            part.unverified_reason = None
            part.name = rec.name
            part.category = rec.category
            part.unit_price_inr = rec.price_inr
            part.price_source = rec.price_source
            part.datasheet_url = str(rec.datasheet_url)
            part.dimensions_mm = rec.dimensions_mm
            part.safety_tags = sorted(set(part.safety_tags) | set(rec.safety_tags))

    # Propagate part safety tags up to their parent modules and guarantee safety_steps exist
    module_map = {m.id: m for m in spec.modules}
    for part in spec.parts:
        mod = module_map.get(part.module_id)
        if mod and part.safety_tags:
            mod.safety_tags = sorted(set(mod.safety_tags) | set(part.safety_tags))

    for mod in spec.modules:
        existing_lower = " ".join(mod.safety_steps).lower()
        for tag in mod.safety_tags:
            step = MANDATORY_SAFETY_STEPS[tag]
            keyword = tag.replace("_", " ").split()[0]
            if keyword not in existing_lower:
                mod.safety_steps.append(step)
                existing_lower = " ".join(mod.safety_steps).lower()

    # Enforce honest simulation support policy
    if (
        spec.metadata.category != "wheeled_robot"
        or spec.simulation.profile != "wheeled_obstacle_avoidance"
    ):
        if spec.simulation.supported:
            warnings.append(
                "Simulation marked UNSUPPORTED: PyBullet currently simulates wheeled obstacle-avoiding robots only."
            )
        spec.simulation.supported = False
        spec.simulation.profile = "none"
        if not spec.simulation.reason:
            spec.simulation.reason = (
                "PyBullet physics simulation currently supports wheeled obstacle-avoiding robots only."
            )
        spec.simulation.status = "UNSUPPORTED"
    else:
        spec.simulation.status = "NOT_RUN"

    # Never allow LLM to pre-claim compilation, rules pass, simulation, or hardware verification
    spec.firmware.status = "NOT_RUN"
    spec.firmware.last_compile = None
    spec.simulation.last_run = None
    spec.rule_report = None

    spec.verification.spec_status = "DRAFT" if unverified_count > 0 else "VALIDATED"
    spec.verification.rules_status = "NOT_RUN"
    spec.verification.firmware_status = "NOT_RUN"
    spec.verification.simulation_status = (
        "NOT_RUN" if spec.simulation.supported else "UNSUPPORTED"
    )
    spec.verification.hardware_status = "NOT_TESTED"

    notes = list(spec.verification.notes)
    if unverified_count > 0:
        notes.append(
            f"{unverified_count} part(s) were not found in parts_library.json and are flagged UNVERIFIED."
        )
    notes.append(
        "INR prices for verified parts come from approximate Indian hobbyist retail estimates."
    )
    notes.append(
        "No rule check, compile, physics simulation, or hardware test has run yet."
    )
    spec.verification.notes = notes

    return spec, warnings
