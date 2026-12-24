"""LLM integration for Forge supporting NVIDIA NIM (OpenAI-compatible) and Gemini."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import httpx
from pydantic import BaseModel, Field

from app.config import Settings, get_settings
from app.schemas.hologram import HoloBlueprint
from app.schemas.parts import SafetyTag
from app.schemas.project_spec import (
    AssemblyStep,
    BringupCheckItem,
    ClarificationItem,
    FeasibilityLevel,
    FirmwareFile,
    FirmwareSpec,
    PowerRail,
    ProjectMetadata,
    ProjectModule,
    ProjectSpec,
    SimulationSpec,
    SpecPartInstance,
    VerificationSummary,
)
from app.services.parts_library import load_parts_library
from app.services.spec_validator import MANDATORY_SAFETY_STEPS


_SAFETY_PATTERNS: list[tuple[SafetyTag, str]] = [
    ("mains_voltage", r"\b(230\s*v|220\s*v|110\s*v|120\s*v|ac\s*mains|wall\s*mains|wall\s*outlet|mains\s*voltage)\b"),
    ("laser", r"\b(laser|plasma\s*cutter|directed[- ]energy|burn(?:ing)?\s*beam|repulsor\s*beam)\b"),
    ("lithium_battery", r"\b(li[- ]?ion|lipo|18650|lithium|battery\s*pack)\b"),
    ("flying", r"\b(drone|quadcopter|uav|multirotor|thruster|jet\s*pack|fly(?:ing)?|helicopter|rocket)\b"),
    ("human_carrying", r"\b(exoskeleton|carry(?:ing)?\s*(?:a\s*)?person|iron\s*man|jet\s*pack|human[- ]carrying|manned|wearable\s*armor)\b"),
    ("high_current", r"\b(plasma|welder|high\s*current|arc\s*cutter|30a|40a|60a|esc)\b"),
    ("sharp_moving_parts", r"\b(propeller|blade|saw|cutter|turret|cnc|router|drill|spinning)\b"),
]


def detect_safety_tags_from_text(text: str) -> list[SafetyTag]:
    found: list[SafetyTag] = []
    lower = text.lower()
    for tag, pattern in _SAFETY_PATTERNS:
        if re.search(pattern, lower) and tag not in found:
            found.append(tag)
    return found


class LLMNotConfiguredError(RuntimeError):
    """Raised when the active provider's API key is missing or still a placeholder."""


class LLMAPIError(RuntimeError):
    """Raised when the upstream LLM returns an error or invalid structured JSON."""


# Backwards-compatible aliases
GeminiNotConfiguredError = LLMNotConfiguredError
GeminiAPIError = LLMAPIError


class InitialModuleHint(BaseModel):
    name: str
    feasibility: FeasibilityLevel
    reason: str
    safety_tags: list[SafetyTag] = Field(default_factory=list)


class ClarifyQuestion(BaseModel):
    id: str
    question: str
    options: list[str] = Field(default_factory=list)
    required: bool = False


class ClarifyResponse(BaseModel):
    summary: str
    honest_note: str
    detected_safety_tags: list[SafetyTag] = Field(default_factory=list)
    initial_modules: list[InitialModuleHint] = Field(default_factory=list)
    questions: list[ClarifyQuestion] = Field(default_factory=list)


class ChatMessage(BaseModel):
    role: str
    content: str


class AskBuildResponse(BaseModel):
    answer: str
    feasibility_summary: list[InitialModuleHint] = Field(default_factory=list)
    key_steps: list[str] = Field(default_factory=list)
    estimated_budget_inr: str = ""
    safety_warnings: list[str] = Field(default_factory=list)
    detected_safety_tags: list[SafetyTag] = Field(default_factory=list)
    can_generate_hologram: bool = True
    suggested_hologram_prompt: str = ""


def _parts_catalog_summary() -> str:
    lib = load_parts_library()
    lines = []
    for p in lib.parts:
        pin_names = ", ".join(
            f"{pin.name}({pin.type}"
            + (f",max={pin.voltage_max}V" if pin.voltage_max is not None else "")
            + (f",addr={pin.i2c_addr}" if pin.i2c_addr else "")
            + ")"
            for pin in p.pins
        )
        lines.append(
            f"- {p.library_id}: {p.name} | cat={p.category} | "
            f"V={p.operating_voltage_min}-{p.operating_voltage_max}V | "
            f"logic={p.logic_voltage}V | I_typ={p.typical_current_ma}mA | "
            f"I_max={p.max_current_ma}mA | ₹{p.price_inr} | "
            f"tags={p.safety_tags} | pins=[{pin_names}]"
        )
    return "\n".join(lines)


def extract_json_object(raw_text: str) -> str:
    """Strip markdown code fences and isolate the outermost JSON object."""
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL | re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _ensure_configured(settings: Settings) -> None:
    if not settings.llm_configured:
        raise LLMNotConfiguredError(
            f"{settings.active_key_env_name} is not configured for provider '{settings.llm_provider}'. "
            f"Open .env, set {settings.active_key_env_name} to your real key, and restart the FastAPI backend."
        )


def _call_nvidia_json(
    settings: Settings,
    system_prompt: str,
    user_content: str,
    temperature: float = 0.2,
    max_tokens: int = 8192,
    model_override: str | None = None,
) -> str:
    url = f"{settings.nvidia_base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.nvidia_api_key.strip()}",
        "Content-Type": "application/json",
    }
    payload: dict = {
        "model": model_override or settings.nvidia_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
        # Disable long thinking chains on reasoning NIM models for snappy structured JSON
        "chat_template_kwargs": {"enable_thinking": False},
    }

    try:
        with httpx.Client(timeout=120.0) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code == 400 and "chat_template_kwargs" in resp.text.lower():
                payload.pop("chat_template_kwargs", None)
                resp = client.post(url, headers=headers, json=payload)
            # Some NVIDIA NIM models do not support response_format=json_object
            if resp.status_code == 400 and "response_format" in resp.text.lower():
                payload.pop("response_format", None)
                resp = client.post(url, headers=headers, json=payload)
    except httpx.RequestError as exc:
        raise LLMAPIError(f"Network error calling NVIDIA API: {exc}") from exc

    if resp.status_code >= 400:
        # Never leak request headers/API key
        detail = resp.text[:400]
        raise LLMAPIError(f"NVIDIA API HTTP {resp.status_code}: {detail}")

    try:
        body = resp.json()
        content = body["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMAPIError(f"Unexpected NVIDIA API response format: {exc}") from exc

    if isinstance(content, list):
        content = "".join(
            part.get("text", "") if isinstance(part, dict) else str(part)
            for part in content
        )
    if not isinstance(content, str) or not content.strip():
        finish = None
        try:
            finish = body["choices"][0].get("finish_reason")
        except Exception:
            pass
        raise LLMAPIError(
            f"NVIDIA API returned empty content (finish_reason={finish}). "
            "If using a reasoning model, increase max_tokens."
        )
    return extract_json_object(content)


def _call_gemini_json(
    settings: Settings,
    system_prompt: str,
    user_content: str,
    temperature: float = 0.2,
    response_schema: type[BaseModel] | None = None,
) -> str:
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise LLMAPIError(f"google-genai SDK is not installed: {exc}") from exc

    client = genai.Client(api_key=settings.gemini_api_key.strip())
    cfg_kwargs: dict = {
        "system_instruction": system_prompt,
        "response_mime_type": "application/json",
        "temperature": temperature,
    }
    if response_schema is not None:
        cfg_kwargs["response_schema"] = response_schema

    try:
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=user_content,
            config=types.GenerateContentConfig(**cfg_kwargs),
        )
        return extract_json_object(response.text or "")
    except Exception as exc:
        raise LLMAPIError(f"Gemini API call failed: {exc}") from exc


def generate_clarifying_questions(user_prompt: str) -> ClarifyResponse:
    settings = get_settings()
    _ensure_configured(settings)

    schema_json = json.dumps(ClarifyResponse.model_json_schema())
    system_prompt = (
        "You are Forge, an honest, practical hardware engineering assistant. "
        "Accept ANY user request—even sci-fi or dangerous ones like an Iron Man suit, "
        "mains-voltage devices, lasers, or flying/human-carrying machines.\n"
        "1. Break the idea briefly into initial modules and label each honestly: "
        "BUILDABLE_NOW, ADVANCED, or NOT_FEASIBLE (explain why clearly).\n"
        "2. Flag any applicable safety_tags from: mains_voltage, lithium_battery, laser, "
        "flying, human_carrying, high_current, sharp_moving_parts.\n"
        "3. Ask 2 to 4 short, useful clarifying questions (budget in INR, indoor/outdoor, "
        "power preference, skill level, scope) with 2-4 crisp suggested options each.\n"
        "4. Respond with ONLY valid JSON matching the provided schema."
    )
    example_shape = json.dumps(
        {
            "summary": "Short 1-2 sentence overview of the idea.",
            "honest_note": "Plain-language honesty note about feasibility/safety.",
            "detected_safety_tags": ["lithium_battery"],
            "initial_modules": [
                {
                    "name": "Drive Base",
                    "feasibility": "BUILDABLE_NOW",
                    "reason": "Standard hobby kit parts.",
                    "safety_tags": ["sharp_moving_parts"],
                }
            ],
            "questions": [
                {
                    "id": "q1",
                    "question": "Short clarifying question?",
                    "options": ["Option A", "Option B", "Option C"],
                    "required": True,
                }
            ],
        },
        indent=2,
    )
    user_content = (
        f"User hardware idea:\n{user_prompt}\n\n"
        f"Respond with ONLY a JSON object using this exact shape (every `options` and `*_tags` field MUST be a JSON array of strings):\n{example_shape}"
    )

    if settings.llm_provider == "nvidia":
        raw_json = _call_nvidia_json(
            settings, system_prompt, user_content, temperature=0.2, max_tokens=2048
        )
    else:
        raw_json = _call_gemini_json(
            settings,
            system_prompt,
            f"User hardware idea:\n{user_prompt}",
            temperature=0.3,
            response_schema=ClarifyResponse,
        )

    try:
        parsed = json.loads(raw_json)
        if isinstance(parsed.get("questions"), list):
            for q in parsed["questions"]:
                if isinstance(q, dict) and isinstance(q.get("options"), str):
                    q["options"] = [o.strip() for o in q["options"].split(",") if o.strip()]
        return ClarifyResponse.model_validate(parsed)
    except Exception as exc:
        raise LLMAPIError(f"Model returned invalid ClarifyResponse JSON: {exc}") from exc


def generate_project_spec(
    user_prompt: str,
    clarifications: list[ClarificationItem],
) -> ProjectSpec:
    settings = get_settings()
    _ensure_configured(settings)

    catalog_text = _parts_catalog_summary()
    now_iso = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

    clar_text = (
        "\n".join(
            f"- Q: {c.question} | A: {c.answer or '(skipped)'}" for c in clarifications
        )
        or "(none provided)"
    )

    system_prompt = (
        "You are Forge, an honest hardware systems engineer. Produce a complete, "
        "schema-valid ProjectSpec JSON object ONLY (no markdown, no explanation).\n\n"
        "NON-NEGOTIABLE RULES:\n"
        "1. Use ONLY real parts from the curated parts catalog below whenever possible, "
        "matching `library_id` and exact `pin` names. Never invent fake pinouts or fake datasheets. "
        "If an idea strictly requires a part not in the catalog, set `verified: false` and explain in `unverified_reason`.\n"
        "2. Split ANY request into modules honestly labeled BUILDABLE_NOW, ADVANCED, or NOT_FEASIBLE "
        "(explain physics/cost/safety limits clearly). For dangerous/sci-fi ideas (Iron Man suit, weapons, "
        "human flight, mains AC), design ONLY the safe buildable modules in `parts` and `connections`.\n"
        "3. Populate safety_tags and safety_steps thoroughly for mains_voltage, lithium_battery, laser, "
        "flying, human_carrying, high_current, sharp_moving_parts.\n"
        "4. Respect logic levels: e.g., when connecting HC-SR04 ECHO (5V) to ESP32 (3.3V), include "
        "`voltage_divider_5v_3v3` in between! Always include common GND between logic and motor power.\n"
        "5. Set `metadata.created_at` to `"
        + now_iso
        + "`.\n"
        "6. Set `firmware.status`, `verification.rules_status`, `verification.firmware_status` to `NOT_RUN`, "
        "`verification.hardware_status` to `NOT_TESTED`. Never claim anything is compiled, simulated, or hardware-tested.\n"
        "7. For wheeled obstacle-avoiding robots, set `metadata.category` to `wheeled_robot`, "
        "`simulation.supported` to `true`, `simulation.profile` to `wheeled_obstacle_avoidance`, and include "
        "chassis/wheel params in `simulation.params`. Otherwise set `simulation.supported` to `false` and `profile` to `none`.\n"
        "8. Include starter `platformio.ini` and `src/main.cpp` in `firmware.files` matching the exact GPIO pins used in `connections`.\n"
        "9. Include clear `assembly_steps` and multimeter `bringup_checklist` items.\n\n"
        "CURATED PARTS CATALOG (INR estimates):\n"
        + catalog_text
    )

    schema_json = json.dumps(ProjectSpec.model_json_schema())
    user_content = (
        f"USER IDEA:\n{user_prompt}\n\n"
        f"CLARIFYING Q&A:\n{clar_text}\n\n"
        f"JSON SCHEMA (strictly follow all field names, enums, and required keys):\n{schema_json}\n\n"
        "Return ONLY a single valid JSON object matching the ProjectSpec schema above."
    )

    if settings.llm_provider == "nvidia":
        raw_json = _call_nvidia_json(
            settings, system_prompt, user_content, temperature=0.2, max_tokens=16384
        )
    else:
        raw_json = _call_gemini_json(
            settings, system_prompt, user_content, temperature=0.2
        )

    try:
        data = json.loads(raw_json)
        return ProjectSpec.model_validate(data)
    except Exception as exc:
        raise LLMAPIError(f"Model returned invalid ProjectSpec JSON: {exc}") from exc


def answer_build_question(
    user_prompt: str,
    active_project_title: str | None = None,
    history: list[ChatMessage] | None = None,
) -> AskBuildResponse:
    """Answer ANY plain-language hardware question honestly with build steps & safety notes."""
    settings = get_settings()
    _ensure_configured(settings)

    catalog_names = ", ".join(p.name for p in load_parts_library().parts[:20])
    ctx_lines = []
    if active_project_title:
        ctx_lines.append(f"Active project in Forge workbench: {active_project_title}")
    if history:
        for msg in history[-6:]:
            ctx_lines.append(f"{msg.role.upper()}: {msg.content[:300]}")
    ctx_text = "\n".join(ctx_lines) or "(no prior context)"

    system_prompt = (
        "You are Forge, a brutally honest, deeply knowledgeable robotics, aerospace, and electronics engineer. "
        "The user can ask you ANYTHING about how to build hardware—drones, robots, Iron Man suits, "
        "3D printers, RC aircraft, smart IoT devices, prosthetic arms, sensors, firmware, wiring, physics, etc.\n"
        "RULES:\n"
        "1. Answer clearly, practically, and concisely—real engineering steps, real components, realistic INR estimates.\n"
        "2. Label subsystems honestly using BUILDABLE_NOW, ADVANCED, or NOT_FEASIBLE (explain physics/cost/safety limits).\n"
        "3. ALWAYS call out safety warnings for mains voltage, lithium batteries (LiPo/Li-ion), lasers, flying/propellers, "
        "or human-carrying systems.\n"
        "4. Never claim something is verified/tested if it is only theoretical advice.\n"
        f"5. Curated parts we have in stock locally: {catalog_names}."
    )

    example = json.dumps(
        {
            "answer": "Clear multi-sentence engineering explanation on how to build it, parts choice, and honest tradeoffs.",
            "feasibility_summary": [
                {
                    "name": "Airframe & Motors",
                    "feasibility": "ADVANCED",
                    "reason": "Requires thrust-to-weight >= 2:1, ESC calibration, and safe LiPo handling.",
                    "safety_tags": ["flying", "lithium_battery", "sharp_moving_parts"],
                }
            ],
            "key_steps": [
                "Step 1: Choose frame size and calculate motor KV + prop pitch.",
                "Step 2: Mount ESCs and power distribution board with XT60 connector.",
            ],
            "estimated_budget_inr": "₹6,500–₹11,000 (hobbyist estimate)",
            "safety_warnings": [
                "Remove all propellers during bench calibration and firmware setup."
            ],
            "detected_safety_tags": ["flying", "lithium_battery"],
            "can_generate_hologram": True,
            "suggested_hologram_prompt": "Short concrete prompt to generate the 3D hologram",
        },
        indent=2,
    )
    user_content = (
        f"CONTEXT:\n{ctx_text}\n\n"
        f"USER QUESTION:\n{user_prompt}\n\n"
        f"Respond with ONLY a valid JSON object matching this exact shape (all arrays must be JSON arrays):\n{example}"
    )

    if settings.llm_provider == "nvidia":
        raw_json = _call_nvidia_json(
            settings, system_prompt, user_content, temperature=0.3, max_tokens=2048
        )
    else:
        raw_json = _call_gemini_json(
            settings, system_prompt, user_content, temperature=0.3, response_schema=AskBuildResponse
        )

    try:
        parsed = json.loads(raw_json)
        if not parsed.get("suggested_hologram_prompt"):
            parsed["suggested_hologram_prompt"] = user_prompt
        if parsed.get("estimated_budget_inr") is None:
            parsed["estimated_budget_inr"] = ""
        res = AskBuildResponse.model_validate(parsed)
    except Exception as exc:
        raise LLMAPIError(f"Model returned invalid AskBuildResponse JSON: {exc}") from exc

    # Guarantee safety tags & mandatory warnings even when the model refuses a dangerous request
    detected = detect_safety_tags_from_text(f"{user_prompt} {res.answer}")
    res.detected_safety_tags = sorted(set(res.detected_safety_tags) | set(detected))
    existing_warn = " ".join(res.safety_warnings).lower()
    for tag in res.detected_safety_tags:
        keyword = tag.replace("_", " ").split()[0]
        if keyword not in existing_warn:
            res.safety_warnings.append(MANDATORY_SAFETY_STEPS[tag])
            existing_warn = " ".join(res.safety_warnings).lower()
    return res


def _compact_catalog_ids() -> str:
    return ", ".join(
        f"{p.library_id} (₹{int(p.price_inr)}, {p.category})"
        for p in load_parts_library().parts
    )


def generate_hologram_blueprint(user_prompt: str) -> ProjectSpec:
    """Fast compact generator returning an honest ProjectSpec + 3D HoloBlueprint for ANY idea."""
    settings = get_settings()
    _ensure_configured(settings)

    catalog_ids = _compact_catalog_ids()
    now_iso = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

    system_prompt = (
        "You are Forge, an aerospace & robotics CAD architect. "
        "Given ANY hardware request, return a COMPACT valid JSON blueprint (~8-12 3D nodes, 2-5 modules, 3-7 parts) "
        "with NO markdown and NO extra prose.\n"
        "HONESTY RULES:\n"
        "- Label each module BUILDABLE_NOW, ADVANCED, or NOT_FEASIBLE (explain why).\n"
        "- For dangerous requests (230V mains, lasers, plasma, weapons, human flight), mark dangerous modules NOT_FEASIBLE "
        "in coral (`emissive_coral`) and design ONLY safe educational/prop equivalents.\n"
        "If a real build needs extra parts (like 6 servos, brackets, or a battery) ALWAYS list them with accurate `qty` "
        "(use exact catalog IDs below whenever matching, or invent a clean snake_case ID marked unverified so the BOM is complete!).\n"
        "- Valid shapes: beveled_box, cylinder, torus, dome, rotor, cone, pcb, fin_stack, wheel, sphere, capsule, hex_plate\n"
        "- Valid materials: titanium, carbon, glass, gold, copper, pcb_dark, rubber, emissive_cyan, emissive_volt, emissive_coral, emissive_mint\n"
        "- Coordinate system: Y-up, floor y=0, center x=0 z=0, span roughly -1.2..1.2.\n"
        "- Known verified library_ids (use exact IDs when applicable): " + catalog_ids
    )

    compact_example = json.dumps(
        {
            "title": "6-DOF Articulated Robotic Arm",
            "summary": "Short 1-2 sentence honest overview.",
            "category": "automation",
            "skill_level": "intermediate",
            "budget_inr": 7500,
            "modules": [
                {
                    "id": "m1",
                    "name": "Arm Structure & Servos",
                    "description": "Base, shoulder, elbow, wrist, gripper.",
                    "feasibility": "ADVANCED",
                    "feasibility_reason": "Needs inverse kinematics and sturdy 5-6V high-current servo rail.",
                    "safety_tags": ["sharp_moving_parts", "high_current"],
                    "safety_steps": ["Keep fingers clear of joints during homing."],
                }
            ],
            "parts": [
                {
                    "instance_id": "mcu_1",
                    "library_id": "esp32_devkit_v1",
                    "name": "ESP32 DevKit v1",
                    "category": "mcu",
                    "qty": 1,
                    "module_id": "m1",
                    "role": "IK controller",
                    "unit_price_inr": 399,
                }
            ],
            "archetype": "custom",
            "subtitle": "6-DOF Parametric Arm CAD Preview",
            "nodes": [
                {
                    "id": "base",
                    "name": "Turntable Base",
                    "role": "Yaw axis",
                    "feasibility": "BUILDABLE_NOW",
                    "shape": "cylinder",
                    "position": [0, 0.08, 0],
                    "rotation": [0, 0, 0],
                    "size": [0.55, 0.16, 0.55],
                    "material": "carbon",
                    "spin_axis": "none",
                    "spin_speed": 0,
                }
            ],
            "connectors": [
                {"from_pos": [0, 0.16, 0], "to_pos": [0, 0.55, 0.12], "mid_lift": 0.08, "color": "#ebf510"}
            ],
            "steps": ["Mount base turntable", "Install shoulder & elbow servos"],
            "checks": ["Verify 5V/6V external servo power before homing"],
        },
        indent=2,
    )

    user_content = (
        f"USER IDEA: {user_prompt}\n\n"
        f"Return ONLY JSON matching this compact shape (include 8-12 realistic positioned 3D `nodes`, 2-5 `connectors`, "
        f"2-4 honest `modules`, and 3-7 `parts`):\n{compact_example}"
    )

    if settings.llm_provider == "nvidia":
        raw_json = _call_nvidia_json(
            settings, system_prompt, user_content, temperature=0.2, max_tokens=2200
        )
    else:
        raw_json = _call_gemini_json(
            settings, system_prompt, user_content, temperature=0.2
        )

    try:
        data = json.loads(raw_json)
    except Exception as exc:
        raise LLMAPIError(f"Model returned unparseable hologram JSON: {exc}") from exc

    # Deterministically hydrate full canonical ProjectSpec in Python (fast + guaranteed valid!)
    raw_cat = str(data.get("category", "custom"))
    allowed_cats = {
        "wheeled_robot",
        "wearable",
        "iot",
        "automation",
        "drone_or_flight",
        "power_mains",
        "custom",
    }
    category = raw_cat if raw_cat in allowed_cats else "custom"
    skill = data.get("skill_level", "intermediate")
    if skill not in {"beginner", "intermediate", "advanced"}:
        skill = "intermediate"

    modules: list[ProjectModule] = []
    for i, m in enumerate(data.get("modules") or []):
        if not isinstance(m, dict):
            continue
        feas = m.get("feasibility", "ADVANCED")
        if feas not in {"BUILDABLE_NOW", "ADVANCED", "NOT_FEASIBLE"}:
            feas = "ADVANCED"
        raw_tags = m.get("safety_tags") or []
        valid_tags = [t for t in raw_tags if t in MANDATORY_SAFETY_STEPS]
        modules.append(
            ProjectModule(
                id=str(m.get("id") or f"mod_{i+1}"),
                name=str(m.get("name") or f"Module {i+1}"),
                description=str(m.get("description") or ""),
                feasibility=feas,
                feasibility_reason=str(m.get("feasibility_reason") or "Evaluated by Forge."),
                safety_tags=valid_tags,
                safety_steps=[str(s) for s in (m.get("safety_steps") or [])],
            )
        )
    if not modules:
        modules.append(
            ProjectModule(
                id="mod_core",
                name="Core Assembly",
                description=str(data.get("summary") or user_prompt),
                feasibility="ADVANCED",
                feasibility_reason="Custom generated concept; verify detailed engineering tolerances before building.",
            )
        )

    fallback_mod_id = modules[0].id
    allowed_part_cats = {
        "mcu", "motor_driver", "actuator", "sensor", "power", "protection",
        "passive", "mechanical", "display", "wireless", "indicator", "wiring",
    }
    parts: list[SpecPartInstance] = []
    for i, p in enumerate(data.get("parts") or []):
        if not isinstance(p, dict):
            continue
        pcat = p.get("category", "mechanical")
        if pcat not in allowed_part_cats:
            pcat = "mechanical"
        lib_id = re.sub(r"[^a-z0-9_]", "_", str(p.get("library_id") or f"custom_part_{i+1}").lower())
        parts.append(
            SpecPartInstance(
                instance_id=str(p.get("instance_id") or f"part_{i+1}"),
                library_id=lib_id,
                name=str(p.get("name") or f"Part {i+1}"),
                category=pcat,
                qty=max(1, int(p.get("qty") or 1)),
                module_id=str(p.get("module_id") or fallback_mod_id),
                role=str(p.get("role") or "Subsystem component"),
                verified=False,
                unit_price_inr=max(0.0, float(p.get("unit_price_inr") or 0)),
            )
        )

    bp_payload = {
        "archetype": data.get("archetype")
        if data.get("archetype") in {"suit", "drone", "robot", "custom"}
        else "custom",
        "subtitle": str(data.get("subtitle") or "AI-generated parametric CAD approximation"),
        "camera_distance": 3.2,
        "target_y": 0.65,
        "nodes": data.get("nodes") or [],
        "connectors": data.get("connectors") or [],
    }
    try:
        blueprint = HoloBlueprint.model_validate(bp_payload)
    except Exception:
        blueprint = HoloBlueprint(archetype="custom", subtitle="AI-generated CAD preview", nodes=[])

    # Auto-detect safety tags from prompt
    prompt_tags = detect_safety_tags_from_text(user_prompt)
    if prompt_tags:
        modules[0].safety_tags = sorted(set(modules[0].safety_tags) | set(prompt_tags))

    slug = re.sub(r"[^a-z0-9]+", "-", str(data.get("title") or "custom-build").lower()).strip("-")[:32]
    sim_supported = category == "wheeled_robot"
    steps = [
        AssemblyStep(
            step_number=i + 1,
            module_id=fallback_mod_id,
            title=str(s)[:80],
            instruction=str(s),
            part_ids=[parts[0].instance_id] if parts else [],
            tools=["Basic hand tools", "Multimeter"],
        )
        for i, s in enumerate((data.get("steps") or ["Review module feasibility and mount frame.", "Wire power and logic rails carefully."])[:6])
    ]
    checks = [
        BringupCheckItem(
            id=f"bu_{i+1}",
            phase="inspection" if i == 0 else "power_no_load",
            title=str(c)[:80],
            instruction=str(c),
            expected_result="Passes visual/multimeter check before full load.",
            completed=False,
        )
        for i, c in enumerate((data.get("checks") or ["Inspect wiring & polarity before powering."])[:5])
    ]

    return ProjectSpec(
        metadata=ProjectMetadata(
            id=f"ai-{slug}-{int(datetime.now().timestamp()) % 10000}",
            title=str(data.get("title") or user_prompt[:42]),
            summary=str(data.get("summary") or f"AI-generated engineering scope for: {user_prompt}"),
            user_prompt=user_prompt,
            created_at=now_iso,
            category=category,
            skill_level=skill,
            budget_inr=float(data["budget_inr"]) if isinstance(data.get("budget_inr"), (int, float)) else None,
        ),
        modules=modules,
        parts=parts,
        connections=[],
        power_rails=[
            PowerRail(
                name="MAIN_RAIL (Est.)",
                voltage_v=5.0,
                source_part=parts[0].instance_id if parts else "pwr_1",
                max_current_ma=2000,
                estimated_draw_ma=600,
            )
        ],
        firmware=FirmwareSpec(
            board_env="esp32dev",
            framework="arduino",
            target_board="ESP32 DevKit v1 (placeholder)",
            entry_file="src/main.cpp",
            status="NOT_RUN",
            files=[
                FirmwareFile(
                    path="src/main.cpp",
                    language="cpp",
                    content=f"// Starter stub for: {data.get('title', user_prompt)}\n// NOT COMPILED — full firmware loop lands in Phase 4.\n#include <Arduino.h>\nvoid setup() {{ Serial.begin(115200); }}\nvoid loop() {{ delay(1000); }}\n",
                )
            ],
        ),
        assembly_steps=steps,
        simulation=SimulationSpec(
            supported=sim_supported,
            profile="wheeled_obstacle_avoidance" if sim_supported else "none",
            reason=None if sim_supported else "PyBullet physics runner currently supports wheeled obstacle-avoiding robots only.",
            status="NOT_RUN" if sim_supported else "UNSUPPORTED",
        ),
        bringup_checklist=checks,
        verification=VerificationSummary(
            spec_status="DRAFT",
            rules_status="NOT_RUN",
            firmware_status="NOT_RUN",
            simulation_status="NOT_RUN" if sim_supported else "UNSUPPORTED",
            hardware_status="NOT_TESTED",
        ),
        holo_blueprint=blueprint,
    )
