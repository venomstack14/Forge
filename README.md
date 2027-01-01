# Forge

Forge is a hardware-project workbench. Describe an idea in plain language and Forge can clarify it, produce a structured project specification, and help you review its parts, wiring, assembly, firmware, simulation, and bring-up steps.

The project is split into:

- **React + TypeScript frontend:** chat and clarifications, parts and estimated INR budget, wiring diagram and rule findings, 3D assembly preview, firmware editor, simulation results, and bring-up checklist.
- **FastAPI backend:** project generation, curated parts library, deterministic specification grounding and electrical checks, firmware compilation, and wheeled-robot simulation.
- **Canonical project model:** Pydantic `ProjectSpec` and exported JSON Schemas in `shared/`.

## Features and limitations

- LLM-backed clarification and specification generation using NVIDIA NIM or Gemini.
- Parts are grounded against the curated catalog. Unknown parts stay marked unverified; prices are estimates.
- Deterministic wiring checks cover such items as invalid pins, voltage mismatch, GPIO conflicts, common ground, and power-rail use.
- Firmware can be built with PlatformIO. If the build fails and an LLM is configured, Forge can request source repairs, up to five attempts.
- Simulation is limited to wheeled obstacle-avoidance projects. The runner uses PyBullet when installed and otherwise reports results from its deterministic kinematic fallback. Neither mode replaces physical testing.
- The assembly viewer is a parametric 3D approximation, not a manufacturing-ready CAD model.
- Forge never marks hardware as verified merely because a specification or simulation succeeded.

## Requirements

- Windows PowerShell
- Python 3.12 (the backend dependency set may not install on some Python 3.14 builds)
- Node.js and npm
- An NVIDIA API key or Gemini API key for live LLM features
- PlatformIO Core (`pio`) for firmware compilation (optional until using the Code tab)

## First-time setup

Run these commands from the repository root:

```powershell
cd C:\Users\Asus\Desktop\Coding\Forge

# Create an isolated backend environment with Python 3.12
py -3.12 -m venv .\backend\.venv
& .\backend\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt

# Set up the frontend
Set-Location .\frontend
npm install
Set-Location ..

# Create local configuration if it does not already exist
if (-not (Test-Path .\.env)) {
    Copy-Item .\.env.example .\.env
}
```

Edit `.env` locally and configure one provider. Do not commit or share this file.

### NVIDIA NIM

1. Sign in at [NVIDIA Build](https://build.nvidia.com/).
2. Select a model from the API Catalog and generate an API key.
3. Configure the key and provider in `.env`:

```dotenv
LLM_PROVIDER=nvidia
NVIDIA_API_KEY=nvapi-your-key
```

Keep the model and endpoint values from `.env.example`, or choose a model available to your NVIDIA account.

### Gemini alternative

```dotenv
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-gemini-key
```

For the default Vite frontend origin, make sure `.env` allows both local origins:

```dotenv
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

## Run the whole project

Start the backend and frontend in **two separate PowerShell terminals**. Start both from the repository root.

### Terminal 1 — backend

```powershell
cd C:\Users\Asus\Desktop\Coding\Forge
& .\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Backend API: <http://127.0.0.1:8000>
Interactive API docs: <http://127.0.0.1:8000/docs>

### Terminal 2 — frontend

```powershell
cd C:\Users\Asus\Desktop\Coding\Forge\frontend
npm run dev -- --host 127.0.0.1
```

Open the Vite URL shown in the terminal (normally <http://127.0.0.1:5173>).

## Check the backend and run tests

With the backend running, visit <http://127.0.0.1:8000/api/health>. Run backend tests from the repository root:

```powershell
& .\backend\.venv\Scripts\python.exe -m pytest .\backend\tests -q
```

Check the frontend production build:

```powershell
Set-Location .\frontend
npm run build
```

## Main API routes

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Backend and provider status |
| `GET` | `/api/parts` | Curated parts catalog |
| `POST` | `/api/projects/clarify` | Ask project clarification questions |
| `POST` | `/api/projects/generate` | Generate and ground a project specification |
| `POST` | `/api/projects/check` | Run deterministic wiring and safety checks |
| `POST` | `/api/projects/hologram` | Generate a 3D blueprint and project specification |
| `POST` | `/api/projects/compile` | Compile firmware with PlatformIO |
| `POST` | `/api/projects/simulate` | Simulate supported wheeled-robot projects |
| `POST` | `/api/chat/ask` | Ask a project-related build question |

## Optional tools

Install PlatformIO Core into the backend environment if you want to compile firmware:

```powershell
& .\backend\.venv\Scripts\python.exe -m pip install platformio
& .\backend\.venv\Scripts\pio.exe --version
```

The simulation endpoint has a deterministic fallback when PyBullet is unavailable. PyBullet is not a required dependency because installing it can require native build tools on some Windows/Python combinations.

## Export the canonical ProjectSpec JSON Schema

```powershell
& .\backend\.venv\Scripts\python.exe .\backend\scripts\export_schema.py
```

Generated schemas are stored in `shared/`.
