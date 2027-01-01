"""PlatformIO compile workflow for Forge firmware projects."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from pathlib import Path
import json
import re

from app.config import get_settings
from app.schemas.project_spec import ProjectSpec
from app.schemas.runs import CompileAttempt, CompileRunResult
from app.services import gemini_service


def _write_project(root: Path, spec: ProjectSpec) -> None:
    for firmware_file in spec.firmware.files:
        target = root / firmware_file.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(firmware_file.content, encoding="utf-8")

    platformio = next(
        (file.content for file in spec.firmware.files if file.path == "platformio.ini"),
        (
            "[env:esp32dev]\n"
            "platform = espressif32\n"
            "board = esp32dev\n"
            "framework = arduino\n"
            "monitor_speed = 115200\n"
        ),
    )
    (root / "platformio.ini").write_text(platformio, encoding="utf-8")


def _repair_source(spec: ProjectSpec, diagnostics: str) -> str:
    settings = get_settings()
    if not settings.llm_configured:
        return ""

    source = "\n\n".join(
        f"FILE {item.path}:\n{item.content}"
        for item in spec.firmware.files
        if item.language in {"cpp", "c", "h"}
    )
    system_prompt = (
        "You repair Arduino firmware for PlatformIO. Return ONLY JSON "
        '{"source":"complete corrected src/main.cpp content","summary":"brief fix summary"}'
    )
    user_prompt = (
        f"Board environment: {spec.firmware.board_env}\n"
        f"Compiler diagnostics:\n{diagnostics[-12000:]}\n\n"
        f"Current project source:\n{source}"
    )
    try:
        if settings.llm_provider == "nvidia":
            raw = gemini_service._call_nvidia_json(
                settings,
                system_prompt,
                user_prompt,
                temperature=0.1,
                max_tokens=8192,
                model_override=settings.active_code_model,
            )
        else:
            raw = gemini_service._call_gemini_json(
                settings,
                system_prompt,
                user_prompt,
                temperature=0.1,
            )
        data = json.loads(gemini_service.extract_json_object(raw))
        repaired = str(data.get("source", "")).strip()
        return repaired if repaired else ""
    except Exception:
        return ""


def compile_firmware(spec: ProjectSpec) -> CompileRunResult:
    """Compile with PlatformIO, without claiming success unless PlatformIO exits zero."""
    pio = shutil.which("pio") or shutil.which("platformio")
    if pio is None:
        attempt = CompileAttempt(
            attempt_no=1,
            status="error",
            duration_s=0,
            errors=["PlatformIO CLI (pio/platformio) is not installed or not on PATH."],
            stderr_tail="",
            fix_summary="Install PlatformIO Core, then run the compile again.",
        )
        return CompileRunResult(
            status="FAILED",
            board_env=spec.firmware.board_env,
            attempts=[attempt],
            message="Compile could not start because PlatformIO Core is unavailable.",
        )

    temp_parent = Path(".tmp_builds")
    temp_parent.mkdir(parents=True, exist_ok=True)
    temp_root = Path(tempfile.mkdtemp(prefix="forge_compile_", dir=str(temp_parent)))
    _write_project(temp_root, spec)
    attempts: list[CompileAttempt] = []

    for attempt_no in range(1, 6):
        started = time.monotonic()
        try:
            proc = subprocess.run(
                [pio, "run", "-d", str(temp_root)],
                capture_output=True,
                text=True,
                timeout=300,
                check=False,
            )
            duration = round(time.monotonic() - started, 3)
            output = "\n".join(part for part in (proc.stdout, proc.stderr) if part).strip()
            if proc.returncode == 0:
                attempts.append(
                    CompileAttempt(
                        attempt_no=attempt_no,
                        status="success",
                        duration_s=duration,
                        stdout_tail=proc.stdout[-4000:],
                        stderr_tail=proc.stderr[-4000:],
                    )
                )
                artifacts = list(temp_root.rglob("*"))
                elf_files = [path for path in artifacts if path.suffix.lower() in {".elf", ".bin"} and path.is_file()]
                artifact_size = sum(path.stat().st_size for path in elf_files)
                return CompileRunResult(
                    status="COMPILED",
                    board_env=spec.firmware.board_env,
                    attempts=attempts,
                    total_duration_s=round(sum(a.duration_s for a in attempts), 3),
                    artifact_size_bytes=artifact_size or None,
                    message="PlatformIO build completed successfully.",
                )

            errors = [line.strip() for line in output.splitlines() if "error:" in line.lower()][-20:]
            attempts.append(
                CompileAttempt(
                    attempt_no=attempt_no,
                    status="error",
                    duration_s=duration,
                    errors=errors or ["PlatformIO build failed."],
                    stdout_tail=proc.stdout[-4000:],
                    stderr_tail=proc.stderr[-4000:],
                    fix_summary="Review compiler diagnostics and correct the generated source.",
                )
            )

            if attempt_no < 5:
                repaired = _repair_source(spec, output)
                if repaired:
                    entry_file = spec.firmware.entry_file or "src/main.cpp"
                    (temp_root / entry_file).write_text(repaired, encoding="utf-8")
                    for firmware_file in spec.firmware.files:
                        if firmware_file.path == entry_file:
                            firmware_file.content = repaired
                            break
        except subprocess.TimeoutExpired as exc:
            duration = round(time.monotonic() - started, 3)
            attempts.append(
                CompileAttempt(
                    attempt_no=attempt_no,
                    status="timeout",
                    duration_s=duration,
                    errors=["PlatformIO build timed out after 300 seconds."],
                    stdout_tail=str(exc.stdout or "")[-4000:],
                    stderr_tail=str(exc.stderr or "")[-4000:],
                )
            )

    return CompileRunResult(
        status="FAILED",
        board_env=spec.firmware.board_env,
        attempts=attempts,
        total_duration_s=round(sum(a.duration_s for a in attempts), 3),
        message="PlatformIO failed after the maximum of 5 attempts.",
    )
