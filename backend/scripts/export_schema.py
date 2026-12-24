"""Export canonical ProjectSpec & PartsLibrary JSON Schemas to shared/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas import PartsLibrary, ProjectSpec  # noqa: E402


def main() -> None:
    shared_dir = ROOT / "shared"
    shared_dir.mkdir(parents=True, exist_ok=True)

    project_schema = ProjectSpec.model_json_schema()
    (shared_dir / "project_spec.schema.json").write_text(
        json.dumps(project_schema, indent=2), encoding="utf-8"
    )

    parts_schema = PartsLibrary.model_json_schema()
    (shared_dir / "parts_library.schema.json").write_text(
        json.dumps(parts_schema, indent=2), encoding="utf-8"
    )

    print(f"Exported schemas to {shared_dir}")


if __name__ == "__main__":
    main()
