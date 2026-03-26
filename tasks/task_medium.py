from env.models import TaskInfo
from .task_easy import ACTION_SCHEMA

TASK_MEDIUM = TaskInfo(
    id="task_medium",
    name="Multi-service cascade",
    difficulty="medium",
    description=(
        "A database slowdown is causing cascading failures in three downstream "
        "services. Eight alerts across four services. Agent must trace root "
        "cause to the DB, classify P1, and choose the correct remediation "
        "(investigate_further then rollback_deploy), not just restart the "
        "downstream services."
    ),
    max_steps=8,
    expected_score_range=[0.4, 0.8],
    action_schema=ACTION_SCHEMA
)
