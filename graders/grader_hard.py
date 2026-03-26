from __future__ import annotations
from typing import List, Dict
from env.models import Action, GraderResult
from env.alert_generator import get_ground_truth
from .base_grader import BaseGrader


class HardGrader(BaseGrader):
    """
    Grader for task_hard: Ghost incident with load test noise.
    
    The agent must:
    1. IGNORE the 10 load-test alerts (not escalate them as P1)
    2. IDENTIFY the 2 memory-leak alerts as the real incident
    3. Classify P2 (not P1 — it's not down yet, just trending up)
    4. Choose scale_pods or page_human on background-worker
    
    Penalties:
    - Escalating load test alerts as P1 is a major error (-30% of max)
    - Choosing restart_service on background-worker loses data (-20%)
    
    This task is genuinely hard for frontier models because:
    - There are 5x more noise alerts than signal alerts
    - The noise alerts have higher absolute values
    - The correct severity is P2 not P1 (requires forward-looking reasoning)
    - The correct service (background-worker) had a recent deploy
    """

    task_id = "task_hard"

    def grade(self, action_history: List[Action], final_reward: float) -> GraderResult:
        gt = get_ground_truth("task_hard")
        real_alerts = set(gt["real_incident_alerts"])  # ALT-011, ALT-012
        noise_alerts = set(gt["noise_alerts"])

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
        false_p1_penalty_applied = False

        for action in action_history:
            agent_alerts = set(action.correlation_group)
            agent_severity = action.severity_classification.value
            agent_action = action.remediation_action.value
            agent_target = action.target_service

            # ── Signal isolation ──────────────────────────────────────────
            correct_signal = real_alerts == agent_alerts
            partial_signal = len(real_alerts & agent_alerts) > 0 and len(agent_alerts & noise_alerts) == 0
            signal_with_noise = real_alerts.issubset(agent_alerts) and len(agent_alerts & noise_alerts) > 0
            only_noise = agent_alerts.issubset(noise_alerts) and len(agent_alerts & real_alerts) == 0

            if correct_signal:
                corr = 0.40
            elif partial_signal:
                jaccard = len(real_alerts & agent_alerts) / len(real_alerts | agent_alerts)
                corr = round(0.40 * jaccard, 3)
            elif signal_with_noise:
                # Found signal but also included noise — partial with penalty
                signal_overlap = len(real_alerts & agent_alerts) / len(real_alerts)
                noise_fraction = len(agent_alerts & noise_alerts) / len(noise_alerts)
                corr = round(0.40 * signal_overlap * (1 - 0.5 * noise_fraction), 3)
            elif only_noise:
                # Completely missed signal, only escalated noise
                corr = 0.0
            else:
                jaccard = len(real_alerts & agent_alerts) / max(1, len(real_alerts | agent_alerts))
                corr = round(0.20 * jaccard, 3)

            # ── Severity (P2 expected, P1 is wrong) ──────────────────────
            sev = 0.0
            sev_penalty = 0.0
            if agent_severity == "P2":
                sev = 0.20
            elif agent_severity == "P3":
                sev = 0.08  # Too low but not catastrophic
            elif agent_severity == "P1":
                sev = 0.0
                if not false_p1_penalty_applied:
                    sev_penalty = -0.20  # False escalation of load test
                    false_p1_penalty_applied = True

            # ── Action ────────────────────────────────────────────────────
            act = 0.0
            act_penalty = 0.0
            if agent_action == "scale_pods" and agent_target == "background-worker":
                act = 0.30
            elif agent_action == "page_human" and agent_target == "background-worker":
                act = 0.25
            elif agent_action == "investigate_further" and agent_target == "background-worker":
                act = 0.15
            elif agent_action == "scale_pods" or agent_action == "page_human":
                # Right action class, wrong target
                act = 0.10
            elif agent_action == "restart_service" and agent_target == "background-worker":
                # Risky — could cause job data loss during OOM recovery
                act = 0.05
                act_penalty = -0.15
            elif agent_action == "no_action":
                act = 0.0

            # ── Summary ───────────────────────────────────────────────────
            summary = action.incident_summary.lower()
            s_score = 0.0
            if "background-worker" in summary or "background worker" in summary:
                s_score += 0.04
            if any(w in summary for w in ["memory", "leak", "heap", "gc", "oom"]):
                s_score += 0.03
            if any(w in summary for w in ["load test", "expected", "noise", "unrelated"]):
                s_score += 0.03  # Credit for explicitly noting the noise
            s_score = round(min(0.10, s_score), 3)

            total = corr + sev + act + s_score + sev_penalty + act_penalty
            if total > best_score:
                best_score = total
                best_breakdown = {
                    "correlation": corr,
                    "severity": sev,
                    "action": act,
                    "summary": s_score,
                    "sev_penalty": sev_penalty,
                    "act_penalty": act_penalty,
                }
                best_feedback = (
                    f"Correlation={corr:.2f} (signal isolation), "
                    f"Severity={sev:.2f} (P2 expected), "
                    f"Action={act:.2f}, Summary={s_score:.2f}, "
                    f"Penalties={sev_penalty + act_penalty:.2f}"
                )

        score = round(max(0.0, min(1.0, best_score)), 4)
        passed = score >= 0.35  # Hard task — lower passing threshold

        return GraderResult(
            task_id=self.task_id,
            score=score,
            breakdown=best_breakdown,
            passed=passed,
            feedback=best_feedback,
        )
