"""Tests for FastAPI endpoints and deterministic ProjectSpec grounding/validation."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.project_spec import ProjectSpec
from app.services.spec_validator import ground_and_validate_spec

client = TestClient(app)


def test_health_and_parts_endpoints():
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["phase"] >= 2
    assert data["parts_count"] >= 40
    assert isinstance(data["gemini_configured"], bool)

    p = client.get("/api/parts")
    assert p.status_code == 200
    lib = p.json()
    assert lib["currency"] == "INR"
    assert len(lib["parts"]) == data["parts_count"]


def test_clarify_and_generate_fail_honestly_without_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    r1 = client.post("/api/projects/clarify", json={"prompt": "Build an obstacle robot"})
    assert r1.status_code == 503
    assert "GEMINI_API_KEY" in r1.json()["detail"]

    r2 = client.post(
        "/api/projects/generate",
        json={"prompt": "Build an obstacle robot", "clarifications": []},
    )
    assert r2.status_code == 503
    assert "GEMINI_API_KEY" in r2.json()["detail"]


def test_nvidia_provider_missing_key_and_json_extraction(monkeypatch):
    from app.services.gemini_service import extract_json_object

    monkeypatch.setenv("LLM_PROVIDER", "nvidia")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    h = client.get("/api/health").json()
    assert h["llm_provider"] == "nvidia"
    assert h["key_env_name"] == "NVIDIA_API_KEY"

    r = client.post("/api/projects/clarify", json={"prompt": "Build a line follower"})
    assert r.status_code == 503
    assert "NVIDIA_API_KEY" in r.json()["detail"]

    fenced = 'Here is the JSON:\n```json\n{"summary":"ok","questions":[]}\n```'
    assert extract_json_object(fenced) == '{"summary":"ok","questions":[]}'


def test_deterministic_safety_tag_detection():
    from app.services.gemini_service import detect_safety_tags_from_text

    tags = detect_safety_tags_from_text(
        "Build a handheld plasma cutter laser turret plugged into 230V AC wall mains"
    )
    assert "mains_voltage" in tags
    assert "laser" in tags
    assert "high_current" in tags
    assert "sharp_moving_parts" in tags

    drone_tags = detect_safety_tags_from_text(
        "Quadcopter drone with 3S LiPo battery and spinning propellers"
    )
    assert "flying" in drone_tags
    assert "lithium_battery" in drone_tags
    assert "sharp_moving_parts" in drone_tags


def test_ground_and_validate_grounds_known_parts_and_flags_unknown():
    raw_spec = ProjectSpec(
        metadata={
            "id": "gen-1",
            "title": "Test Spec",
            "summary": "Check grounding",
            "user_prompt": "Make a robot with a fake flux capacitor",
            "created_at": "2026-12-24T17:15:00+05:30",
            "category": "wearable",
        },
        modules=[
            {
                "id": "m1",
                "name": "Core",
                "description": "Main module",
                "feasibility": "BUILDABLE_NOW",
                "feasibility_reason": "Demo",
                "safety_tags": ["mains_voltage", "laser", "flying", "human_carrying"],
                "safety_steps": [],
            }
        ],
        parts=[
            {
                "instance_id": "mcu_1",
                "library_id": "esp32_devkit_v1",
                "name": "Hallucinated Name",
                "category": "mcu",
                "qty": 1,
                "module_id": "m1",
                "role": "Controller",
                "verified": False,
                "unit_price_inr": 1,  # Spoofed price must be overwritten
                "datasheet_url": "https://example.com/fake.pdf",
            },
            {
                "instance_id": "mystery_1",
                "library_id": "flux_capacitor_9000",
                "name": "Flux Capacitor",
                "category": "power",
                "qty": 1,
                "module_id": "m1",
                "role": "Sci-fi core",
                "verified": True,  # LLM tried to spoof verified=True
                "unit_price_inr": 500,
                "datasheet_url": "https://example.com/spoofed.pdf",
            },
        ],
        firmware={
            "board_env": "esp32dev",
            "status": "COMPILED",  # LLM must NOT pre-claim COMPILED
        },
        simulation={
            "supported": True,  # Must become unsupported for wearable
            "profile": "wheeled_obstacle_avoidance",
            "status": "SIMULATED",
        },
        verification={
            "spec_status": "VALIDATED",
            "rules_status": "PASS",
            "firmware_status": "COMPILED",
            "simulation_status": "SIMULATED",
            "hardware_status": "VERIFIED_ON_HARDWARE",
        },
    )

    grounded, warnings = ground_and_validate_spec(raw_spec)

    # Known part overwritten from authoritative catalog
    mcu = grounded.parts[0]
    assert mcu.verified is True
    assert mcu.unit_price_inr == 399
    assert "espressif.com" in (mcu.datasheet_url or "")

    # Unknown part flagged unverified & spoofed datasheet cleared
    mystery = grounded.parts[1]
    assert mystery.verified is False
    assert mystery.unverified_reason is not None
    assert mystery.datasheet_url is None
    assert any("flux_capacitor_9000" in w for w in warnings)

    # Mandatory safety steps injected for every sensitive tag
    joined_steps = " ".join(grounded.modules[0].safety_steps).upper()
    assert "MAINS VOLTAGE" in joined_steps
    assert "LASER" in joined_steps
    assert "FLIGHT" in joined_steps
    assert "HUMAN-CARRYING" in joined_steps

    # Honesty gates enforced
    assert grounded.verification.spec_status == "DRAFT"
    assert grounded.verification.rules_status == "NOT_RUN"
    assert grounded.verification.firmware_status == "NOT_RUN"
    assert grounded.verification.simulation_status == "UNSUPPORTED"
    assert grounded.verification.hardware_status == "NOT_TESTED"
    assert grounded.firmware.status == "NOT_RUN"
    assert grounded.simulation.supported is False


def test_generate_endpoint_with_mocked_gemini(monkeypatch):
    def fake_generate(prompt, clarifications):
        return ProjectSpec(
            metadata={
                "id": "mocked-bot",
                "title": "Mocked Rover",
                "summary": "Generated via test stub",
                "user_prompt": prompt,
                "created_at": "2026-12-24T17:15:00+05:30",
                "category": "wheeled_robot",
            },
            modules=[
                {
                    "id": "drive",
                    "name": "Drive",
                    "description": "Wheels",
                    "feasibility": "BUILDABLE_NOW",
                    "feasibility_reason": "Standard parts",
                }
            ],
            parts=[
                {
                    "instance_id": "bat_1",
                    "library_id": "liion_18650_2s_pack",
                    "name": "2S Pack",
                    "category": "power",
                    "qty": 1,
                    "module_id": "drive",
                    "role": "Power",
                    "verified": True,
                    "unit_price_inr": 499,
                }
            ],
            firmware={"board_env": "esp32dev"},
            simulation={"supported": True, "profile": "wheeled_obstacle_avoidance"},
            verification={"spec_status": "DRAFT"},
        )

    monkeypatch.setattr("app.main.generate_project_spec", fake_generate)
    res = client.post(
        "/api/projects/generate",
        json={"prompt": "Build a wheeled robot", "clarifications": []},
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["spec"]["verification"]["spec_status"] == "VALIDATED"
    assert payload["spec"]["verification"]["simulation_status"] == "NOT_RUN"
    # Battery safety tag propagated to module + mandatory safety step added
    assert "lithium_battery" in payload["spec"]["modules"][0]["safety_tags"]
    assert len(payload["spec"]["modules"][0]["safety_steps"]) >= 1
