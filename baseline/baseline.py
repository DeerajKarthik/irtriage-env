from __future__ import annotations
import os
import json
import time
from typing import Dict, Any, Tuple, List

import httpx
from openai import OpenAI

from .prompts import SYSTEM_PROMPT, build_user_prompt


BASE_URL = "http://localhost:7860"
MODEL = "gpt-4o-mini"
TASKS = ["task_easy", "task_medium", "task_hard"]
SEED = 42


def call_reset(task_id: str, seed: int = SEED) -> Dict[str, Any]:
    """Call /reset and return the initial observation."""
    r = httpx.post(
        f"{BASE_URL}/reset",
        json={"task_id": task_id, "seed": seed},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


def call_step(action: Dict[str, Any]) -> Dict[str, Any]:
    """Call /step with an action dict. Returns step response."""
    r = httpx.post(
        f"{BASE_URL}/step",
        json=action,
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


def call_grader() -> Dict[str, Any]:
    """Call /grader to get the episode score."""
    r = httpx.post(f"{BASE_URL}/grader", timeout=30)
    r.raise_for_status()
    return r.json()


def parse_llm_action(response_text: str) -> Dict[str, Any]:
    """Parse JSON action from LLM response. Handles markdown code fences."""
    text = response_text.strip()
    # Strip ```json ... ``` fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])
    return json.loads(text.strip())


def run_task(client: OpenAI, task_id: str) -> Tuple[float, Dict[str, Any]]:
    """
    Run a single task episode with the LLM agent.
    Returns (grader_score, episode_detail_dict).
    """
    print(f"\n{'='*60}")
    print(f"Running task: {task_id}")
    print(f"{'='*60}")

    # Reset
    obs = call_reset(task_id, seed=SEED)
    print(f"  Alerts received: {obs['active_alerts_count']}")

    step_results: List[Dict[str, Any]] = []
    done = False
    step_num = 0

    while not done:
        step_num += 1
        print(f"  Step {step_num}...")

        # Build prompt
        user_prompt = build_user_prompt(obs)

        # Call LLM
        try:
            completion = client.chat.completions.create(
                model=MODEL,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.0,  # Deterministic
                seed=SEED,
                max_tokens=512,
            )
            raw_response = completion.choices[0].message.content
            action_dict = parse_llm_action(raw_response)
            print(f"    Action: {action_dict.get('remediation_action')} on {action_dict.get('target_service')} [{action_dict.get('severity_classification')}]")
        except json.JSONDecodeError as e:
            print(f"    JSON parse error: {e}. Using fallback action.")
            action_dict = {
                "correlation_group": [a["alert_id"] for a in obs["alerts"][:1]],
                "severity_classification": "P2",
                "remediation_action": "investigate_further",
                "target_service": obs["alerts"][0]["service"] if obs["alerts"] else "unknown",
                "incident_summary": "Unable to parse — investigating.",
            }

        # Step
        step_resp = call_step(action_dict)
        reward = step_resp["reward"]
        done = step_resp["done"]

        step_results.append({
            "step": step_num,
            "action": action_dict,
            "reward_total": reward["total"],
            "reward_feedback": reward["feedback"],
            "done": done,
        })

        print(f"    Reward: {reward['total']:.3f} | {reward['feedback'][:80]}...")

        obs = step_resp["observation"]

        # Rate limit guard
        time.sleep(0.5)

    # Grade the episode
    grader_result = call_grader()
    score = grader_result["score"]
    print(f"\n  FINAL SCORE: {score:.4f} | passed={grader_result['passed']}")
    print(f"  Feedback: {grader_result['feedback']}")

    return score, {
        "task_id": task_id,
        "score": score,
        "passed": grader_result["passed"],
        "grader_feedback": grader_result["feedback"],
        "grader_breakdown": grader_result["breakdown"],
        "total_steps": step_num,
        "step_results": step_results,
    }


def run_all_tasks(api_key: str) -> Tuple[Dict[str, float], Dict[str, Any]]:
    """
    Run baseline agent on all 3 tasks. Returns (scores_dict, details_dict).
    This function is called by both the CLI entrypoint and the /baseline endpoint.
    """
    client = OpenAI(api_key=api_key)
    scores: Dict[str, float] = {}
    details: Dict[str, Any] = {}

    for task_id in TASKS:
        try:
            score, detail = run_task(client, task_id)
            scores[task_id] = score
            details[task_id] = detail
        except Exception as e:
            print(f"ERROR on {task_id}: {e}")
            scores[task_id] = 0.0
            details[task_id] = {"error": str(e), "task_id": task_id}

    print(f"\n{'='*60}")
    print("BASELINE RESULTS SUMMARY")
    print(f"{'='*60}")
    for task_id, score in scores.items():
        print(f"  {task_id}: {score:.4f}")
    avg = sum(scores.values()) / len(scores)
    print(f"  AVERAGE: {avg:.4f}")

    return scores, details


if __name__ == "__main__":
    """Run baseline from command line: python -m baseline.baseline"""
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("ERROR: OPENAI_API_KEY environment variable not set.")
    run_all_tasks(api_key=api_key)
