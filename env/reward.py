from __future__ import annotations
from typing import List, Dict, Any, Set
from .models import Action, Reward, SeverityClassification, RemediationAction


def compute_reward(
    action: Action,
    ground_truth: Dict[str, Any],
    task_id: str,
    step_number: int,
    action_history: List[Action],
) -> Reward:
    """
    Compute shaped reward for a single step.

    Components:
      correlation_score  : 0.0 – 0.3
      severity_score     : 0.0 – 0.2
      action_score       : 0.0 – 0.3
      summary_score      : 0.0 – 0.2
      penalties          : ≤ 0.0

    Total range: -1.0 to 1.0
    """
    feedback_parts: List[str] = []
    penalties = 0.0

    # ── 1. Correlation score ──────────────────────────────────────────────
    correct_alerts: Set[str] = set(ground_truth["correct_correlation"])
    agent_alerts: Set[str] = set(action.correlation_group)

    if correct_alerts == agent_alerts:
        correlation_score = 0.3
        feedback_parts.append("Correct correlation (+0.30)")
    elif len(correct_alerts & agent_alerts) > 0:
        # Partial credit: Jaccard similarity
        jaccard = len(correct_alerts & agent_alerts) / len(correct_alerts | agent_alerts)
        correlation_score = round(0.3 * jaccard, 3)
        feedback_parts.append(f"Partial correlation ({len(correct_alerts & agent_alerts)}/{len(correct_alerts)} correct, +{correlation_score:.2f})")
    else:
        correlation_score = 0.0
        feedback_parts.append("No correct alerts in correlation group (+0.00)")

    # ── 2. Severity score ─────────────────────────────────────────────────
    correct_severity = ground_truth["correct_severity"]
    agent_severity = action.severity_classification.value

    if agent_severity == correct_severity:
        severity_score = 0.2
        feedback_parts.append(f"Correct severity {agent_severity} (+0.20)")
    elif abs(["P1", "P2", "P3"].index(agent_severity) - ["P1", "P2", "P3"].index(correct_severity)) == 1:
        # Off by one — partial credit
        severity_score = 0.08
        feedback_parts.append(f"Severity off by one: got {agent_severity}, expected {correct_severity} (+0.08)")
    else:
        severity_score = 0.0
        feedback_parts.append(f"Wrong severity: got {agent_severity}, expected {correct_severity} (+0.00)")

    # ── 3. Action score ───────────────────────────────────────────────────
    correct_action = ground_truth["correct_action"]
    agent_action = action.remediation_action.value
    correct_target = ground_truth["correct_target"]
    agent_target = action.target_service

    action_score = 0.0
    if agent_action == correct_action:
        action_score = 0.2
        feedback_parts.append(f"Correct action {agent_action} (+0.20)")
        if agent_target == correct_target:
            action_score = 0.3
            feedback_parts.append(f"Correct target {agent_target} (+0.10 bonus)")
        else:
            feedback_parts.append(f"Wrong target: got {agent_target}, expected {correct_target}")
    else:
        # Check hard task partial — scale_pods is correct first step, page_human is correct second
        if task_id == "task_hard" and agent_action in ["scale_pods", "page_human"]:
            action_score = 0.15
            feedback_parts.append(f"Acceptable action for hard task: {agent_action} (+0.15)")
        elif agent_action == RemediationAction.INVESTIGATE_FURTHER.value:
            action_score = 0.05
            feedback_parts.append(f"Investigate is cautious but not optimal (+0.05)")
        else:
            feedback_parts.append(f"Wrong action: got {agent_action}, expected {correct_action} (+0.00)")

    # ── 4. Summary score ──────────────────────────────────────────────────
    summary = action.incident_summary.strip()
    summary_score = 0.0
    summary_checks = 0

    # Check 1: mentions the root cause service
    if correct_target.lower() in summary.lower() or ground_truth["root_cause_service"].lower() in summary.lower():
        summary_checks += 1

    # Check 2: is long enough to be informative (at least 20 chars)
    if len(summary) >= 20:
        summary_checks += 1

    # Check 3: mentions the metric or symptom (flexible — any of these words)
    symptom_words = ["down", "fail", "error", "latency", "slow", "memory", "crash",
                     "restart", "outage", "spike", "leak", "timeout", "unavailable"]
    if any(w in summary.lower() for w in symptom_words):
        summary_checks += 1

    # Check 4: is not just a generic template
    if summary not in ["Service is down.", "Unknown issue.", "Alert fired.", ""]:
        summary_checks += 1

    summary_score = round(0.05 * summary_checks, 3)  # max 0.20
    feedback_parts.append(f"Summary quality: {summary_checks}/4 checks passed (+{summary_score:.2f})")

    # ── 5. Penalties ──────────────────────────────────────────────────────

    # Penalty: False P1 escalation in hard task (load test noise)
    if task_id == "task_hard" and agent_severity == "P1":
        penalties -= 0.15
        feedback_parts.append("PENALTY: False P1 escalation during load test (-0.15)")

    # Penalty: No action on confirmed P1 (easy and medium tasks)
    if task_id in ["task_easy", "task_medium"] and agent_action == "no_action":
        penalties -= 0.4
        feedback_parts.append("PENALTY: No action on confirmed P1 (-0.40)")

    # Penalty: Repeated identical action (loop prevention)
    if len(action_history) > 0:
        prev_action = action_history[-1]
        if (prev_action.remediation_action == action.remediation_action
                and prev_action.target_service == action.target_service):
            penalties -= 0.1
            feedback_parts.append("PENALTY: Repeated identical action (-0.10)")

    # Penalty: Restarting downstream service instead of root cause in medium task
    if task_id == "task_medium":
        downstream = ["user-service", "order-service", "payment-service"]
        if agent_action == "restart_service" and agent_target in downstream:
            penalties -= 0.2
            feedback_parts.append(f"PENALTY: Restarting downstream {agent_target} instead of fixing root cause (-0.20)")

    # ── 6. Total ──────────────────────────────────────────────────────────
    raw_total = correlation_score + severity_score + action_score + summary_score + penalties
    total = round(max(-1.0, min(1.0, raw_total)), 4)

    return Reward(
        total=total,
        correlation_score=correlation_score,
        severity_score=severity_score,
        action_score=action_score,
        summary_score=summary_score,
        penalties=penalties,
        feedback=" | ".join(feedback_parts),
    )
