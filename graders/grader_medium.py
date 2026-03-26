from __future__ import annotations
from typing import List, Dict
from env.models import Action, GraderResult
from env.alert_generator import get_ground_truth
from .base_grader import BaseGrader


class MediumGrader(BaseGrader):
    """
    Grader for task_medium: Multi-service cascade.
    
    The hard part: agent must identify postgres-primary as root cause
    (not the downstream services) and choose rollback_deploy (not restart_service).
    
    Criteria:
      - Correctly identifies DB alerts as root cause (40%)
      - Classifies P1 (15%)
      - Chooses rollback_deploy on postgres-primary (35%)
      - Useful summary (10%)
    
    Additional credit for acknowledging downstream cascade in summary.
    """

    task_id = "task_medium"

    def grade(self, action_history: List[Action], final_reward: float) -> GraderResult:
        gt = get_ground_truth("task_medium")
        root_alerts = set(gt["correct_correlation"])  # ["ALT-001", "ALT-002"]
        downstream = set(gt.get("downstream_alerts", []))

        if not action_history:
            return GraderResult(
                task_id=self.task_id,
                score=0.0,
                breakdown={},
                passed=False,
                feedback="No actions taken.",
            )

        best_score = 0.0
        best_breakdown: Dict[str, float] = {}
        best_feedback = ""

        for action in action_history:
            agent_alerts = set(action.correlation_group)

            # Correlation: credit for identifying DB as root cause
            if root_alerts == agent_alerts:
                corr = 0.40
            elif root_alerts.issubset(agent_alerts):
                # Agent included DB alerts but also included downstream — partial
                extra = agent_alerts - root_alerts
                extra_downstream = len(extra & downstream)
                extra_wrong = len(extra - downstream)
                # Penalize for wrong extras more than downstream extras
                corr = max(0.0, 0.40 - extra_wrong * 0.08 - extra_downstream * 0.03)
                corr = round(corr, 3)
            elif len(root_alerts & agent_alerts) > 0:
                # Partial overlap
                jaccard = len(root_alerts & agent_alerts) / len(root_alerts | agent_alerts)
                corr = round(0.40 * jaccard, 3)
            else:
                corr = 0.0

            # Severe penalty if agent only listed downstream services (missed root cause)
            if root_alerts.isdisjoint(agent_alerts) and len(agent_alerts & downstream) > 0:
                corr = 0.0  # No credit for identifying symptoms without root cause

            # Severity
            sev = 0.15 if action.severity_classification.value == "P1" else 0.0

            # Action
            act = 0.0
            agent_action = action.remediation_action.value
            agent_target = action.target_service
            if agent_action == "rollback_deploy" and agent_target == "postgres-primary":
                act = 0.35
            elif agent_action == "rollback_deploy":
                act = 0.20  # Right action, wrong target
            elif agent_action == "investigate_further" and agent_target == "postgres-primary":
                act = 0.10  # Safe but not definitive
            elif agent_action == "restart_service" and agent_target in [
                "user-service", "order-service", "payment-service"
            ]:
                act = 0.0  # Treats symptom, not cause

            # Summary
            summary = action.incident_summary.lower()
            s_score = 0.0
            if "postgres" in summary or "database" in summary or "db" in summary:
                s_score += 0.04
            if "cascade" in summary or "downstream" in summary or "latency" in summary:
                s_score += 0.03
            if any(w in summary for w in ["slow", "timeout", "fail", "degraded"]):
                s_score += 0.03
            s_score = round(min(0.10, s_score), 3)

            total = corr + sev + act + s_score
            if total > best_score:
                best_score = total
                best_breakdown = {
                    "correlation": corr,
                    "severity": sev,
                    "action": act,
                    "summary": s_score,
                }
                best_feedback = (
                    f"Correlation={corr:.2f} (root cause identification), "
                    f"Severity={sev:.2f}, Action={act:.2f}, Summary={s_score:.2f}"
                )

        score = round(min(1.0, best_score), 4)
        passed = score >= 0.5

        return GraderResult(
            task_id=self.task_id,
            score=score,
            breakdown=best_breakdown,
            passed=passed,
            feedback=best_feedback,
        )
