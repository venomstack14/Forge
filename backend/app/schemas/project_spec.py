"""Canonical ProjectSpec Pydantic v2 model — single source of truth for Forge."""

from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

from .checks import RuleCheckReport
from .hologram import HoloBlueprint
from .parts import DimensionsMM, PartCategory, SafetyTag
from .runs import CompileRunResult, SimulationRunResult

FeasibilityLevel = Literal["BUILDABLE_NOW", "ADVANCED", "NOT_FEASIBLE"]

NetType = Literal[
    "power",
    "gnd",
    "digital",
    "analog",
    "pwm",
    "i2c_sda",
    "i2c_scl",
    "uart_tx",
    "uart_rx",
    "spi",
    "motor",
    "signal",
]

BringupPhase = Literal[
    "inspection",
    "continuity",
    "power_no_load",
    "smoke_test",
    "firmware",
    "functional",
]


class ProjectMetadata(BaseModel):
    id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    summary: str = Field(..., min_length=1)
    user_prompt: str = Field(..., min_length=1)
    created_at: str = Field(..., description="ISO-8601 timestamp")
    schema_version: str = "1.0.0"
    category: Literal[
        "wheeled_robot",
        "wearable",
        "iot",
        "automation",
        "drone_or_flight",
        "power_mains",
        "custom",
    ] = "custom"
    skill_level: Literal["beginner", "intermediate", "advanced"] = "beginner"
    budget_inr: Optional[float] = Field(default=None, ge=0)


class ClarificationItem(BaseModel):
    id: str
    question: str
    answer: Optional[str] = None
    required: bool = False


class ProjectModule(BaseModel):
    id: str
    name: str
    description: str
    feasibility: FeasibilityLevel
    feasibility_reason: str
    safety_tags: list[SafetyTag] = Field(default_factory=list)
    safety_steps: list[str] = Field(default_factory=list)


class SpecPartInstance(BaseModel):
    instance_id: str = Field(..., description="Unique instance ID, e.g. mcu_1, us_1")
    library_id: str = Field(..., description="Matches parts_library.json when verified")
    name: str
    category: PartCategory
    qty: int = Field(default=1, ge=1)
    module_id: str
    role: str
    verified: bool = Field(
        default=False, description="True only when matched to verified parts library entry"
    )
    unverified_reason: Optional[str] = None
    unit_price_inr: float = Field(..., ge=0)
    price_source: Optional[str] = None
    datasheet_url: Optional[str] = None
    placement_hint: str = ""
    dimensions_mm: Optional[DimensionsMM] = None
    safety_tags: list[SafetyTag] = Field(default_factory=list)


class WireConnection(BaseModel):
    id: str
    from_part: str
    from_pin: str
    to_part: str
    to_pin: str
    net_type: NetType
    signal_name: str
    voltage_v: float = Field(..., ge=0)
    notes: Optional[str] = None


class PowerRail(BaseModel):
    name: str
    voltage_v: float = Field(..., ge=0)
    source_part: str
    regulator_part: Optional[str] = None
    max_current_ma: float = Field(..., ge=0)
    estimated_draw_ma: float = Field(..., ge=0)
    battery_capacity_mah: Optional[float] = Field(default=None, gt=0)


class FirmwareFile(BaseModel):
    path: str
    language: Literal["cpp", "c", "ini", "h", "json"] = "cpp"
    content: str


class FirmwareSpec(BaseModel):
    board_env: str = "esp32dev"
    framework: str = "arduino"
    target_board: str = "ESP32 DevKit v1"
    entry_file: str = "src/main.cpp"
    files: list[FirmwareFile] = Field(default_factory=list)
    status: Literal["NOT_RUN", "COMPILED", "FAILED"] = "NOT_RUN"
    last_compile: Optional[CompileRunResult] = None


class Vec3MM(BaseModel):
    x: float
    y: float
    z: float


class AssemblyStep(BaseModel):
    step_number: int = Field(..., ge=1)
    module_id: str
    title: str
    instruction: str
    part_ids: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    safety_note: Optional[str] = None
    camera_focus: Optional[Vec3MM] = None
    explode_offset_mm: Optional[Vec3MM] = None


class SimulationSpec(BaseModel):
    supported: bool = False
    profile: Literal["none", "wheeled_obstacle_avoidance"] = "none"
    reason: Optional[str] = None
    params: dict[str, Any] = Field(default_factory=dict)
    status: Literal["NOT_RUN", "SIMULATED", "UNSUPPORTED", "FAILED"] = "NOT_RUN"
    last_run: Optional[SimulationRunResult] = None


class BringupCheckItem(BaseModel):
    id: str
    phase: BringupPhase
    title: str
    instruction: str
    expected_result: str
    expected_voltage_v: Optional[float] = None
    safety_warning: Optional[str] = None
    completed: bool = False


class VerificationSummary(BaseModel):
    spec_status: Literal["SAMPLE", "DRAFT", "VALIDATED"] = "DRAFT"
    rules_status: Literal["NOT_RUN", "PASS", "WARN", "FAIL"] = "NOT_RUN"
    firmware_status: Literal["NOT_RUN", "COMPILED", "FAILED"] = "NOT_RUN"
    simulation_status: Literal["NOT_RUN", "SIMULATED", "UNSUPPORTED", "FAILED"] = "NOT_RUN"
    hardware_status: Literal["NOT_TESTED", "VERIFIED_ON_HARDWARE"] = "NOT_TESTED"
    notes: list[str] = Field(default_factory=list)


class ProjectSpec(BaseModel):
    metadata: ProjectMetadata
    clarifications: list[ClarificationItem] = Field(default_factory=list)
    modules: list[ProjectModule] = Field(default_factory=list)
    parts: list[SpecPartInstance] = Field(default_factory=list)
    connections: list[WireConnection] = Field(default_factory=list)
    power_rails: list[PowerRail] = Field(default_factory=list)
    firmware: FirmwareSpec
    assembly_steps: list[AssemblyStep] = Field(default_factory=list)
    simulation: SimulationSpec
    bringup_checklist: list[BringupCheckItem] = Field(default_factory=list)
    verification: VerificationSummary
    rule_report: Optional[RuleCheckReport] = None
    holo_blueprint: Optional[HoloBlueprint] = None
