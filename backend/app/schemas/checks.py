"""Deterministic rule-check report schema."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

Severity = Literal["error", "warning", "info"]


class RuleFinding(BaseModel):
    id: str
    severity: Severity
    rule_code: str
    message: str
    part_ids: list[str] = Field(default_factory=list)
    connection_ids: list[str] = Field(default_factory=list)
    suggestion: str = ""


class PowerRailSummary(BaseModel):
    name: str
    voltage_v: float
    max_current_ma: float
    estimated_draw_ma: float
    utilization_pct: float
    status: Literal["ok", "warn", "fail"]
    estimated_runtime_min: float | None = None


class RuleCheckReport(BaseModel):
    status: Literal["PASS", "WARN", "FAIL"]
    error_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    findings: list[RuleFinding] = Field(default_factory=list)
    power_budget: list[PowerRailSummary] = Field(default_factory=list)
