"""Loader and lookup utilities for Forge's curated parts library."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

from app.schemas.parts import PartRecord, PartsLibrary, PinSpec

PARTS_LIBRARY_PATH = Path(__file__).resolve().parents[1] / "data" / "parts_library.json"


@lru_cache(maxsize=1)
def load_parts_library(path: Optional[Path] = None) -> PartsLibrary:
    target = path or PARTS_LIBRARY_PATH
    raw = json.loads(target.read_text(encoding="utf-8"))
    return PartsLibrary.model_validate(raw)


def get_part_map(path: Optional[Path] = None) -> dict[str, PartRecord]:
    lib = load_parts_library(path)
    return {p.library_id: p for p in lib.parts}


def get_part(library_id: str, path: Optional[Path] = None) -> Optional[PartRecord]:
    return get_part_map(path).get(library_id)


def get_pin(part: PartRecord, pin_name: str) -> Optional[PinSpec]:
    for pin in part.pins:
        if pin.name == pin_name:
            return pin
    return None
