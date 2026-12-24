"""Optional parametric 3D holographic blueprint schema (CAD approximation)."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

from .parts import SafetyTag

HoloShape = Literal[
    "beveled_box",
    "cylinder",
    "torus",
    "dome",
    "rotor",
    "cone",
    "pcb",
    "fin_stack",
    "wheel",
    "sphere",
    "capsule",
    "hex_plate",
]

HoloMaterial = Literal[
    "titanium",
    "carbon",
    "glass",
    "gold",
    "copper",
    "pcb_dark",
    "rubber",
    "emissive_cyan",
    "emissive_volt",
    "emissive_coral",
    "emissive_mint",
]

HoloFeasibility = Literal["BUILDABLE_NOW", "ADVANCED", "NOT_FEASIBLE"]


class HoloNode(BaseModel):
    id: str
    name: str
    role: str = ""
    part_instance_id: Optional[str] = None
    module_id: Optional[str] = None
    feasibility: HoloFeasibility = "BUILDABLE_NOW"
    shape: HoloShape = "beveled_box"
    position: tuple[float, float, float] = (0.0, 0.5, 0.0)
    rotation: tuple[float, float, float] = (0.0, 0.0, 0.0)
    size: tuple[float, float, float] = (0.3, 0.1, 0.2)
    material: HoloMaterial = "titanium"
    spin_axis: Literal["none", "x", "y", "z"] = "none"
    spin_speed: float = 0.0
    safety_tags: list[SafetyTag] = Field(default_factory=list)
    detail: Optional[str] = None


class HoloConnector(BaseModel):
    from_pos: tuple[float, float, float]
    to_pos: tuple[float, float, float]
    mid_lift: float = 0.08
    color: str = "#5ce1ff"


class HoloBlueprint(BaseModel):
    archetype: Literal["suit", "drone", "robot", "custom"] = "custom"
    subtitle: str = "AI-generated parametric CAD approximation"
    camera_distance: float = Field(default=3.4, ge=1.2, le=10.0)
    target_y: float = Field(default=0.7, ge=-1.0, le=3.5)
    nodes: list[HoloNode] = Field(default_factory=list)
    connectors: list[HoloConnector] = Field(default_factory=list)
