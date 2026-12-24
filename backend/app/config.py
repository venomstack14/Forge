"""Environment configuration loader for Forge backend (NVIDIA NIM & Gemini)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")

LLMProvider = Literal["nvidia", "gemini"]


@dataclass(frozen=True)
class Settings:
    llm_provider: LLMProvider
    nvidia_api_key: str
    nvidia_base_url: str
    nvidia_model: str
    nvidia_code_model: str
    gemini_api_key: str
    gemini_model: str
    gemini_code_model: str
    cors_origins: list[str]
    backend_host: str
    backend_port: int

    @property
    def nvidia_configured(self) -> bool:
        key = self.nvidia_api_key.strip()
        return bool(key) and key != "your_nvidia_api_key_here"

    @property
    def gemini_configured(self) -> bool:
        key = self.gemini_api_key.strip()
        return bool(key) and key != "your_gemini_api_key_here"

    @property
    def llm_configured(self) -> bool:
        if self.llm_provider == "nvidia":
            return self.nvidia_configured
        return self.gemini_configured

    @property
    def active_model(self) -> str:
        return self.nvidia_model if self.llm_provider == "nvidia" else self.gemini_model

    @property
    def active_code_model(self) -> str:
        return (
            self.nvidia_code_model
            if self.llm_provider == "nvidia"
            else self.gemini_code_model
        )

    @property
    def active_key_env_name(self) -> str:
        return "NVIDIA_API_KEY" if self.llm_provider == "nvidia" else "GEMINI_API_KEY"


def get_settings() -> Settings:
    # Re-read .env overrides cleanly if updated while running/testing
    load_dotenv(ROOT_DIR / ".env", override=False)

    raw_provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    provider: LLMProvider = "nvidia" if raw_provider == "nvidia" else "gemini"

    raw_origins = os.getenv(
        "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    )
    origins = [o.strip() for o in raw_origins.split(",") if o.strip()]

    return Settings(
        llm_provider=provider,
        nvidia_api_key=os.getenv("NVIDIA_API_KEY", ""),
        nvidia_base_url=os.getenv(
            "NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1"
        ).rstrip("/"),
        nvidia_model=os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b"),
        nvidia_code_model=os.getenv(
            "NVIDIA_CODE_MODEL",
            os.getenv("NVIDIA_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b"),
        ),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        gemini_code_model=os.getenv("GEMINI_CODE_MODEL", "gemini-2.5-flash"),
        cors_origins=origins,
        backend_host=os.getenv("BACKEND_HOST", "127.0.0.1"),
        backend_port=int(os.getenv("BACKEND_PORT", "8000")),
    )
