"""Pydantic schema for the curated hardware parts library."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field, HttpUrl

SafetyTag = Literal[
    "mains_voltage",
    "lithium_battery",
    "laser",
    "flying",
    "human_carrying",
    "high_current",
    "sharp_moving_parts",
]

PartCategory = Literal[
    "mcu",
    "motor_driver",
    "actuator",
    "sensor",
    "power",
    "protection",
    "passive",
    "mechanical",
    "display",
    "wireless",
    "indicator",
    "wiring",
]

PinType = Literal[
    "power_in",
    "power_out",
    "ground",
    "digital_io",
    "digital_in",
    "digital_out",
    "analog_in",
    "pwm",
    "i2c_sda",
    "i2c_scl",
    "uart_tx",
    "uart_rx",
    "spi",
    "motor_out",
    "passive",
    "enable",
]


class DimensionsMM(BaseModel):
    l: float = Field(..., gt=0, description="Length in millimeters")
    w: float = Field(..., gt=0, description="Width in millimeters")
    h: float = Field(..., gt=0, description="Height in millimeters")


class PinSpec(BaseModel):
    name: str = Field(..., min_length=1)
    type: PinType
    voltage_max: Optional[float] = Field(
        default=None, ge=0, description="Max safe voltage on this pin (V)"
    )
    voltage_nominal: Optional[float] = Field(
        default=None, ge=0, description="Nominal operating/output voltage (V)"
    )
    max_current_ma: Optional[float] = Field(
        default=None, ge=0, description="Max source/sink or pass-through current (mA)"
    )
    capabilities: list[str] = Field(default_factory=list)
    i2c_addr: Optional[str] = Field(
        default=None, description="Default 7-bit hex I2C address, e.g. 0x68"
    )
    notes: Optional[str] = None


class PartRecord(BaseModel):
    library_id: str = Field(..., pattern=r"^[a-z0-9_]+$")
    name: str = Field(..., min_length=1)
    category: PartCategory
    manufacturer: Optional[str] = None
    operating_voltage_min: float = Field(..., ge=0)
    operating_voltage_max: float = Field(..., ge=0)
    logic_voltage: Optional[float] = Field(
        default=None, ge=0, description="Logic I/O voltage level if applicable"
    )
    typical_current_ma: float = Field(..., ge=0)
    max_current_ma: float = Field(..., ge=0)
    max_output_current_ma: Optional[float] = Field(
        default=None, ge=0, description="For regulators/batteries/sources"
    )
    capacity_mah: Optional[float] = Field(
        default=None, gt=0, description="For batteries/power banks"
    )
    price_inr: float = Field(..., ge=0)
    price_source: str = Field(..., min_length=1)
    price_checked_date: str = Field(
        ..., pattern=r"^\d{4}-\d{2}-\d{2}$", description="YYYY-MM-DD"
    )
    datasheet_url: HttpUrl
    verified: bool = Field(
        default=True, description="True only when pinout/specs checked against datasheet"
    )
    dimensions_mm: DimensionsMM
    mass_g: Optional[float] = Field(default=None, ge=0)
    safety_tags: list[SafetyTag] = Field(default_factory=list)
    pins: list[PinSpec] = Field(default_factory=list)
    notes: Optional[str] = None


class PartsLibrary(BaseModel):
    schema_version: str = "1.0.0"
    currency: Literal["INR"] = "INR"
    updated_at: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    disclaimer: str
    parts: list[PartRecord]
