# Forge

Describe any hardware idea in plain language. Forge asks clarifying questions, decomposes it honestly (`BUILDABLE_NOW`, `ADVANCED`, `NOT_FEASIBLE`), and generates a validated `ProjectSpec` driving:

- **Parts** with INR price estimates, pinouts, datasheet links, and verification flags
- **Wiring** diagram (React Flow, Phase 3) with deterministic pin/voltage/current checks
- **Assembly** 3D step-by-step view (Three.js, Phase 6)
- **Code** firmware viewer + PlatformIO compile-repair loop (max 5 tries, Phase 4)
- **Simulation** physics runner for wheeled obstacle-avoiding robots (PyBullet, Phase 5)
- **Bring-up** multimeter & safety checklist

## Current Status
**Complete backend foundations plus Phases 3–6 workbench runtime**
- FastAPI backend (`GET /api/health`, `GET /api/parts`, `POST /api/projects/clarify`, `POST /api/projects/generate`)
- Gemini API (`google-genai`) structured JSON output with 2-step clarifying questions → full `ProjectSpec`
- Deterministic post-validator (`spec_validator.py`) that grounds known parts strictly against `parts_library.json`, flags unknown parts `UNVERIFIED`, injects mandatory safety steps, and blocks fake `COMPILED`/`SIMULATED`/`VERIFIED_ON_HARDWARE` claims
- Frontend chat panel connected live to backend with clear progress, error states, and missing-key banner
- **Phase 1 foundations retained:** canonical `ProjectSpec` schema, 26-part INR library, dark workshop UI shell with 6 tabs, and 2 static sample projects

- **Phase 3:** React workbench with parts, wiring netlist, rule findings, and hologram assembly views
- **Phase 4:** PlatformIO compile endpoint with up to five attempts and optional LLM source repair
- **Phase 5:** Wheeled-obstacle PyBullet simulation with deterministic fallback
- **Phase 6:** Three.js assembly view and interactive bring-up checklist

## Local Setup

### Backend API & tests
```powershell
backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
backend\.venv\Scripts\python -m pytest backend\tests
backend\.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

### Export canonical JSON Schema
```powershell
backend\.venv\Scripts\python backend\scripts\export_schema.py
```

### Frontend
```powershell
cd frontend
npm install
npm run dev
```

Copy `.env.example` to `.env` before Phase 2 (never commit `.env`).
