from __future__ import annotations
from typing import List, Dict
from env.models import Action, GraderResult
from env.alert_generator import get_ground_truth
from .base_grader import BaseGrader


class EasyGrader(BaseGrader):
    """
    Grader for task_easy: Single-service outage.
    
    Criteria:
      - Did the agent correctly identify all three alerts as correlated? (40%)
      - Did the agent classify P1? (20%)
      - Did the agent choose restart_service on api-gateway? (30%)
      - Did the agent write a useful summary? (10%)
    
    Grading uses the BEST action across all steps (agent may get it right on step 2).
    """

    task_id = "task_easy"

    def grade(self, action_history: List[Action], final_reward: float) -> GraderResult:
        gt = get_ground_truth("task_easy")
        correct_alerts = set(gt["correct_correlation"])

        if not action_history:
            return GraderResult(
                task_id=self.task_id,
                score=0.0,
                breakdown={"correlation": 0.0, "severity": 0.0, "action": 0.0, "summary": 0.0},
                passed=False,
                feedback="No actions taken.",
            )

        # Score each action and take the best
        best_score = 0.0
        best_breakdown: Dict[str, float] = {}
        best_feedback = ""

        for action in action_history:
            agent_alerts = set(action.correlation_group)
            
            # Correlation: full credit for exact match, partial for subset
            if agent_alerts == correct_alerts:
                corr = 0.40
            elif correct_alerts.issubset(agent_alerts) or agent_alerts.issubset(correct_alerts):
                overlap = len(correct_alerts & agent_alerts) / len(correct_alerts | agent_alerts)
                corr = round(0.40 * overlap, 3)
            else:
                corr = 0.0

            # Severity: must be P1
            sev = 0.20 if action.severity_classification.value == "P1" else 0.0

            # Action: must be restart_service on api-gateway
            act = 0.0
            if action.remediation_action.value == "restart_service":
                act = 0.20
                if action.target_service == "api-gateway":
                    act = 0.30

            # Summary: must mention api-gateway and a failure keyword
            summary = action.incident_summary.lower()
            s_score = 0.0
            if "api-gateway" in summary or "api gateway" in summary:
                s_score += 0.05
            if any(w in summary for w in ["down", "crash", "restart", "fail", "error", "outage"]):
                s_score += 0.05
            s_score = round(s_score, 3)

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
                    f"Correlation={corr:.2f}, Severity={sev:.2f}, "
                    f"Action={act:.2f}, Summary={s_score:.2f}"
                )

        score = round(min(1.0, best_score), 4)
        passed = score >= 0.7

        return GraderResult(
            task_id=self.task_id,
            score=score,
            breakdown=best_breakdown,
            passed=passed,
            feedback=best_feedback,
        )
