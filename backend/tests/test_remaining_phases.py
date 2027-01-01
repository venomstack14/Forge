"""Tests for additive firmware and simulation runtime endpoints."""

from __future__ import annotations

from app.schemas.project_spec import ProjectSpec
from app.services.firmware_runner import compile_firmware
from app.services.simulation_runner import run_wheeled_simulation


def _wheeled_spec() -> ProjectSpec:
    return ProjectSpec(
        metadata={
            "id": "phase-test",
            "title": "Phase Test Rover",
            "summary": "Wheeled rover test",
            "user_prompt": "Build a wheeled obstacle robot",
            "created_at": "2027-01-01T14:40:00+05:30",
            "category": "wheeled_robot",
        },
        modules=[],
        firmware={
            "board_env": "esp32dev",
            "files": [
                {
                    "path": "src/main.cpp",
                    "language": "cpp",
                    "content": "#include <Arduino.h>\nvoid setup(){}\nvoid loop(){}\n",
                }
            ],
        },
        simulation={
            "supported": True,
            "profile": "wheeled_obstacle_avoidance",
            "params": {
                "duration_s": 8,
                "arena_preset": "indoor_obstacles",
            },
        },
        verification={"spec_status": "VALIDATED"},
    )


def test_compile_without_platformio_fails_honestly(monkeypatch):
    monkeypatch.setattr("app.services.firmware_runner.shutil.which", lambda _name: None)
    result = compile_firmware(_wheeled_spec())
    assert result.status == "FAILED"
    assert result.attempts
    assert "PlatformIO" in result.attempts[0].errors[0]


def test_wheeled_simulation_returns_trajectory_and_assertions():
    result = run_wheeled_simulation(_wheeled_spec())
    assert result.status == "SIMULATED"
    assert result.trajectory
    assert result.assertions
    assert result.distance_traveled_m is not None


def test_non_wheeled_simulation_is_unsupported():
    spec = _wheeled_spec()
    spec.metadata.category = "wearable"
    spec.simulation.supported = False
    spec.simulation.profile = "none"
    result = run_wheeled_simulation(spec)
    assert result.status == "UNSUPPORTED"
