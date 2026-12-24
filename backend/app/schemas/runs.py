"""Compile & simulation run result schemas."""

from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class CompileAttempt(BaseModel):
    attempt_no: int = Field(..., ge=1, le=5)
    status: Literal["success", "error", "timeout"]
    duration_s: float = Field(..., ge=0)
    errors: list[str] = Field(default_factory=list)
    stdout_tail: str = ""
    stderr_tail: str = ""
    fix_summary: Optional[str] = None


class CompileRunResult(BaseModel):
    status: Literal["NOT_RUN", "COMPILED", "FAILED"]
    board_env: str
    attempts: list[CompileAttempt] = Field(default_factory=list)
    total_duration_s: float = Field(default=0, ge=0)
    artifact_size_bytes: Optional[int] = None
    message: str = ""


class SimPosePoint(BaseModel):
    t: float
    x: float
    y: float
    yaw: float
    distance_cm: float
    left_speed: float
    right_speed: float
    state: Literal["FORWARD", "BACKUP", "TURN_LEFT", "TURN_RIGHT", "STOP"]
    collision: bool = False


class SimAssertion(BaseModel):
    name: str
    passed: bool
    detail: str


class SimulationRunResult(BaseModel):
    status: Literal["NOT_RUN", "SIMULATED", "UNSUPPORTED", "FAILED"]
    engine: Literal["pybullet", "none"] = "none"
    arena_preset: Optional[str] = None
    duration_s: float = Field(default=0, ge=0)
    collision_count: int = Field(default=0, ge=0)
    min_clearance_cm: Optional[float] = None
    distance_traveled_m: Optional[float] = None
    trajectory: list[SimPosePoint] = Field(default_factory=list)
    obstacles: list[dict[str, Any]] = Field(default_factory=list)
    assertions: list[SimAssertion] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    message: str = ""
