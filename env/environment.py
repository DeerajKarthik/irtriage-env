from __future__ import annotations
import time
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime, timezone

from .models import (
    Observation, Action, StepResponse, Reward,
    IncidentContext, Alert
)
from .alert_generator import generate_alerts, get_ground_truth
from .reward import compute_reward


TASK_MAX_STEPS = {
    "task_easy": 5,
    "task_medium": 8,
    "task_hard": 10,
}


class IRTriageEnv:
    """
    Incident Response Triage Environment.

    One instance per session. Call reset(task_id) to start an episode,
    then call step(action) repeatedly until done=True.
    """

    def __init__(self) -> None:
        self._task_id: Optional[str] = None
        self._seed: int = 42
        self._alerts: List[Alert] = []
        self._context: Optional[IncidentContext] = None
        self._ground_truth: Optional[Dict[str, Any]] = None
        self._step_number: int = 0
        self._episode_start_time: Optional[float] = None
        self._action_history: List[Action] = []
        self._cumulative_reward: float = 0.0
        self._done: bool = False
        self._max_steps: int = 5

    # ── Public API ────────────────────────────────────────────────────────

    def reset(self, task_id: str, seed: Optional[int] = None) -> Observation:
        """Start a new episode. Returns the initial observation."""
        if task_id not in TASK_MAX_STEPS:
            raise ValueError(f"Unknown task_id '{task_id}'. Valid: {list(TASK_MAX_STEPS.keys())}")

        self._task_id = task_id
        self._seed = seed if seed is not None else 42
        self._step_number = 0
        self._action_history = []
        self._cumulative_reward = 0.0
        self._done = False
        self._max_steps = TASK_MAX_STEPS[task_id]
        self._episode_start_time = time.time()

        self._alerts, self._context = generate_alerts(task_id, seed=self._seed)
        self._ground_truth = get_ground_truth(task_id)

        return self._build_observation(done=False)

    def step(self, action: Action) -> StepResponse:
        """Execute one agent action. Returns observation, reward, done, info."""
        if self._task_id is None:
            raise RuntimeError("Call reset() before step()")
        if self._done:
            raise RuntimeError("Episode is done. Call reset() to start a new episode.")

        # Compute reward
        reward = compute_reward(
            action=action,
            ground_truth=self._ground_truth,
            task_id=self._task_id,
            step_number=self._step_number,
            action_history=self._action_history,
        )

        self._action_history.append(action)
        self._cumulative_reward += reward.total
        self._step_number += 1

        # Episode ends if max steps reached OR agent chose a terminal action
        # with high enough confidence (reward ≥ 0.85 before penalties)
        raw_positive = reward.correlation_score + reward.severity_score + reward.action_score + reward.summary_score
        episode_success = raw_positive >= 0.85
        max_steps_reached = self._step_number >= self._max_steps

        self._done = episode_success or max_steps_reached

        obs = self._build_observation(done=self._done)

        info = {
            "step_number": self._step_number,
            "cumulative_reward": round(self._cumulative_reward, 4),
            "max_steps": self._max_steps,
            "episode_success": episode_success,
            "max_steps_reached": max_steps_reached,
            "reward_feedback": reward.feedback,
        }

        return StepResponse(
            observation=obs,
            reward=reward,
            done=self._done,
            info=info,
        )

    def state(self) -> Dict[str, Any]:
        """Return full internal state snapshot (for debugging and /state endpoint)."""
        return {
            "task_id": self._task_id,
            "seed": self._seed,
            "step_number": self._step_number,
            "max_steps": self._max_steps,
            "done": self._done,
            "cumulative_reward": round(self._cumulative_reward, 4),
            "active_alerts_count": len(self._alerts),
            "action_history_count": len(self._action_history),
            "action_history": [
                {
                    "step": i,
                    "correlation_group": a.correlation_group,
                    "severity": a.severity_classification.value,
                    "action": a.remediation_action.value,
                    "target": a.target_service,
                    "summary": a.incident_summary,
                }
                for i, a in enumerate(self._action_history)
            ],
            "elapsed_seconds": int(time.time() - self._episode_start_time)
            if self._episode_start_time else 0,
        }

    # ── Internal helpers ─────────────────────────────────────────────────

    def _build_observation(self, done: bool) -> Observation:
        elapsed = int(time.time() - self._episode_start_time) if self._episode_start_time else 0
        return Observation(
            alerts=self._alerts,
            active_alerts_count=len(self._alerts),
            elapsed_seconds=elapsed,
            step_number=self._step_number,
            task_id=self._task_id,
            context=self._context,
            done=done,
            info={
                "max_steps": self._max_steps,
                "cumulative_reward": round(self._cumulative_reward, 4),
            },
        )
