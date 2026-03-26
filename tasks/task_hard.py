from env.models import TaskInfo
from .task_easy import ACTION_SCHEMA

TASK_HARD = TaskInfo(
    id="task_hard",
    name="Ghost incident (red herring)",
    difficulty="hard",
    description=(
        "Twelve alerts fire. Ten are from a synthetic load test (expected, "
        "non-incident). Two are real — a memory leak in a background worker "
        "that will cause an OOM in 20 minutes. Agent must ignore the noise, "
        "isolate the real threat, classify P2, choose scale_pods (buys time) "
        "then page_human, and not trigger a P1 response to the load test."
    ),
    max_steps=10,
    expected_score_range=[0.1, 0.6],
    action_schema=ACTION_SCHEMA
)
