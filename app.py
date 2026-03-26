from __future__ import annotations
import os
import asyncio
from datetime import datetime, timezone
from typing import Any, Dict
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

from env.environment import IRTriageEnv
from env.models import (
    Action, ResetRequest, StepResponse, Observation,
    GraderResult, TaskInfo, BaselineResult
)
from graders import GRADERS
from tasks.task_easy import TASK_EASY
from tasks.task_medium import TASK_MEDIUM
from tasks.task_hard import TASK_HARD

# ── Global environment state ──────────────────────────────────────────────────
# In production this would be session-scoped. For the hackathon, one global
# instance is fine — the validator calls reset() between runs.
_env = IRTriageEnv()
_session_action_history = []  # Tracked separately for grader endpoint

# ── App setup ─────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize environment on startup
    _env.reset("task_easy")
    yield

app = FastAPI(
    title="IRTriage-Env",
    description="OpenEnv Incident Response Triage Environment",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "name": "IRTriage-Env",
        "version": "1.0.0",
        "status": "healthy",
        "description": "OpenEnv Incident Response Triage Environment",
        "endpoints": ["/reset", "/step", "/state", "/tasks", "/grader", "/baseline"],
    }

@app.get("/health")
async def health():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}

# ── Core OpenEnv endpoints ────────────────────────────────────────────────────

@app.post("/reset", response_model=Observation)
async def reset(request: ResetRequest):
    """
    Start a new episode.
    Returns the initial observation (alert stream + context).
    """
    global _session_action_history
    try:
        obs = _env.reset(task_id=request.task_id, seed=request.seed)
        _session_action_history = []
        return obs
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/step", response_model=StepResponse)
async def step(action: Action):
    """
    Submit one agent action.
    Returns observation, shaped reward, done flag, and info dict.
    """
    global _session_action_history
    try:
        response = _env.step(action)
        _session_action_history.append(action)
        return response
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/state")
async def state():
    """Return current full environment state snapshot."""
    return _env.state()

# ── Required extra endpoints ──────────────────────────────────────────────────

@app.get("/tasks")
async def list_tasks():
    """
    Returns all available tasks with their action schemas.
    Required by OpenEnv spec.
    """
    return {
        "tasks": [
            TASK_EASY.model_dump(),
            TASK_MEDIUM.model_dump(),
            TASK_HARD.model_dump(),
        ],
        "action_schema": {
            "correlation_group": {"type": "array", "items": {"type": "string"}},
            "severity_classification": {"type": "string", "enum": ["P1", "P2", "P3"]},
            "remediation_action": {
                "type": "string",
                "enum": ["restart_service", "scale_pods", "rollback_deploy",
                         "page_human", "investigate_further", "no_action"]
            },
            "target_service": {"type": "string"},
            "incident_summary": {"type": "string", "maxLength": 200},
        }
    }


@app.post("/grader", response_model=GraderResult)
async def grade_episode():
    """
    Score the most recently completed episode.
    Call this after done=True is returned by /step.
    """
    current_state = _env.state()
    task_id = current_state.get("task_id")

    if task_id is None:
        raise HTTPException(status_code=400, detail="No episode has been run. Call /reset first.")

    if task_id not in GRADERS:
        raise HTTPException(status_code=400, detail=f"No grader for task '{task_id}'")

    grader = GRADERS[task_id]
    final_reward = current_state.get("cumulative_reward", 0.0)
    result = grader.grade(
        action_history=_session_action_history,
        final_reward=final_reward,
    )
    return result


@app.get("/baseline", response_model=BaselineResult)
async def run_baseline():
    """
    Trigger the baseline inference script against all 3 tasks.
    Uses the OpenAI API with gpt-4o-mini.
    Returns scores for all tasks.
    
    Requires OPENAI_API_KEY environment variable.
    """
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=500,
            detail="OPENAI_API_KEY not set. Set it as a HF Space secret."
        )

    try:
        from baseline.baseline import run_all_tasks
        scores, details = await asyncio.to_thread(run_all_tasks, api_key=api_key)
        return BaselineResult(
            scores=scores,
            details=details,
            model_used="gpt-4o-mini",
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Baseline run failed: {str(e)}")


# ── Exception handlers ────────────────────────────────────────────────────────

@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": f"Internal error: {str(exc)}"},
    )
