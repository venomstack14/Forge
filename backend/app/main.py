"""FastAPI application entrypoint for Forge."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.config import get_settings
from app.schemas.checks import RuleCheckReport
from app.schemas.parts import PartsLibrary
from app.schemas.project_spec import ClarificationItem, ProjectSpec
from app.services.gemini_service import (
    AskBuildResponse,
    ChatMessage,
    ClarifyResponse,
    GeminiAPIError,
    GeminiNotConfiguredError,
    answer_build_question,
    generate_clarifying_questions,
    generate_hologram_blueprint,
    generate_project_spec,
)
from app.services.holo_enricher import enrich_hologram_blueprint
from app.services.parts_library import load_parts_library
from app.services.rule_checker import run_rule_checks
from app.services.spec_validator import ground_and_validate_spec
from app.services.firmware_runner import compile_firmware
from app.services.simulation_runner import run_wheeled_simulation

settings = get_settings()

app = FastAPI(
    title="Forge API",
    version="0.2.0",
    description="Plain-language hardware engineering backend (Phase 2).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ClarifyRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=2000)


class GenerateSpecRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=2000)
    clarifications: list[ClarificationItem] = Field(default_factory=list)


class GenerateSpecResponse(BaseModel):
    spec: ProjectSpec
    grounding_warnings: list[str] = Field(default_factory=list)


class AskBuildRequest(BaseModel):
    prompt: str = Field(..., min_length=2, max_length=2000)
    active_project_title: str | None = None
    history: list[ChatMessage] = Field(default_factory=list)


class HologramRequest(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=2000)


@app.get("/api/health")
def health() -> dict:
    current = get_settings()
    lib = load_parts_library()
    return {
        "status": "ok",
        "phase": 3,
        "llm_provider": current.llm_provider,
        "llm_configured": current.llm_configured,
        "llm_model": current.active_model,
        "key_env_name": current.active_key_env_name,
        "gemini_configured": current.gemini_configured,
        "gemini_model": current.gemini_model,
        "parts_count": len(lib.parts),
    }


@app.get("/api/parts", response_model=PartsLibrary)
def list_parts() -> PartsLibrary:
    return load_parts_library()


@app.post("/api/projects/clarify", response_model=ClarifyResponse)
def clarify_project(body: ClarifyRequest) -> ClarifyResponse:
    try:
        return generate_clarifying_questions(body.prompt.strip())
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GeminiAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/projects/generate", response_model=GenerateSpecResponse)
def generate_project(body: GenerateSpecRequest) -> GenerateSpecResponse:
    try:
        raw_spec = generate_project_spec(body.prompt.strip(), body.clarifications)
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GeminiAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    grounded_spec, warnings = ground_and_validate_spec(raw_spec)
    report = run_rule_checks(grounded_spec)
    grounded_spec.rule_report = report
    grounded_spec.verification.rules_status = report.status
    return GenerateSpecResponse(spec=grounded_spec, grounding_warnings=warnings)


@app.post("/api/projects/check", response_model=RuleCheckReport)
def check_project(spec: ProjectSpec) -> RuleCheckReport:
    return run_rule_checks(spec)


@app.post("/api/chat/ask", response_model=AskBuildResponse)
def ask_build(body: AskBuildRequest) -> AskBuildResponse:
    try:
        return answer_build_question(
            body.prompt.strip(),
            active_project_title=body.active_project_title,
            history=body.history,
        )
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GeminiAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/projects/hologram", response_model=GenerateSpecResponse)
def generate_hologram(body: HologramRequest) -> GenerateSpecResponse:
    try:
        raw_spec = generate_hologram_blueprint(body.prompt.strip())
    except GeminiNotConfiguredError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GeminiAPIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    grounded_spec, warnings = ground_and_validate_spec(raw_spec)
    grounded_spec = enrich_hologram_blueprint(grounded_spec)
    report = run_rule_checks(grounded_spec)
    grounded_spec.rule_report = report
    grounded_spec.verification.rules_status = report.status
    return GenerateSpecResponse(spec=grounded_spec, grounding_warnings=warnings)


@app.post("/api/projects/compile")
def compile_project(spec: ProjectSpec):
    result = compile_firmware(spec)
    spec.firmware.status = result.status
    spec.firmware.last_compile = result
    spec.verification.firmware_status = result.status
    return result


@app.post("/api/projects/simulate")
def simulate_project(spec: ProjectSpec):
    result = run_wheeled_simulation(spec)
    spec.simulation.status = result.status
    spec.simulation.last_run = result
    spec.verification.simulation_status = result.status
    return result
