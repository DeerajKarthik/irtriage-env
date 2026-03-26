from env.models import TaskInfo

ACTION_SCHEMA = {
    "correlation_group": {
        "type": "array",
        "items": {"type": "string"},
        "description": "List of alert_ids sharing one root cause",
        "example": ["ALT-001", "ALT-002", "ALT-003"]
    },
    "severity_classification": {
        "type": "string",
        "enum": ["P1", "P2", "P3"],
        "description": "P1=service down, P2=degraded, P3=warning"
    },
    "remediation_action": {
        "type": "string",
        "enum": ["restart_service", "scale_pods", "rollback_deploy",
                 "page_human", "investigate_further", "no_action"]
    },
    "target_service": {
        "type": "string",
        "description": "Which service to apply the remediation to"
    },
    "incident_summary": {
        "type": "string",
        "description": "One-sentence description of the incident (max 200 chars)"
    }
}

TASK_EASY = TaskInfo(
    id="task_easy",
    name="Single-service outage",
    difficulty="easy",
    description=(
        "api-gateway is down. Three alerts all fired from the same service. "
        "Correlate them, classify P1, choose restart_service on api-gateway, "
        "and write a clear incident summary."
    ),
    max_steps=5,
    expected_score_range=[0.7, 1.0],
    action_schema=ACTION_SCHEMA
)
