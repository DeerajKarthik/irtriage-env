from __future__ import annotations
import random
from datetime import datetime, timezone, timedelta
from typing import List, Tuple, Dict, Any
from .models import Alert, AlertSeverityRaw, IncidentContext


# ── Scenario definitions ─────────────────────────────────────────────────────

EASY_SCENARIO: Dict[str, Any] = {
    "description": "api-gateway is down — all alerts from one service",
    "alerts": [
        {
            "alert_id": "ALT-001",
            "service": "api-gateway",
            "metric": "http_5xx_rate",
            "value": 98.5,
            "threshold": 5.0,
            "severity_raw": "critical",
            "labels": {"env": "prod", "region": "us-east-1"},
        },
        {
            "alert_id": "ALT-002",
            "service": "api-gateway",
            "metric": "cpu_utilization_pct",
            "value": 99.1,
            "threshold": 85.0,
            "severity_raw": "critical",
            "labels": {"env": "prod", "region": "us-east-1"},
        },
        {
            "alert_id": "ALT-003",
            "service": "api-gateway",
            "metric": "pod_restart_count",
            "value": 12.0,
            "threshold": 3.0,
            "severity_raw": "critical",
            "labels": {"env": "prod", "region": "us-east-1"},
        },
    ],
    "context": {
        "recent_deploys": ["api-gateway"],
        "service_dependencies": {
            "api-gateway": [],
            "user-service": ["api-gateway"],
            "payment-service": ["api-gateway"],
        },
        "time_of_day": "business_hours",
        "load_test_active": False,
        "maintenance_window": False,
    },
    "ground_truth": {
        "root_cause_service": "api-gateway",
        "correct_correlation": ["ALT-001", "ALT-002", "ALT-003"],
        "correct_severity": "P1",
        "correct_action": "restart_service",
        "correct_target": "api-gateway",
    },
}


MEDIUM_SCENARIO: Dict[str, Any] = {
    "description": "DB slowdown causing cascade across user-service, order-service, payment-service",
    "alerts": [
        {
            "alert_id": "ALT-001",
            "service": "postgres-primary",
            "metric": "query_latency_p99_ms",
            "value": 4200.0,
            "threshold": 500.0,
            "severity_raw": "critical",
            "labels": {"env": "prod"},
        },
        {
            "alert_id": "ALT-002",
            "service": "postgres-primary",
            "metric": "connection_pool_utilization_pct",
            "value": 97.0,
            "threshold": 80.0,
            "severity_raw": "critical",
            "labels": {"env": "prod"},
        },
        {
            "alert_id": "ALT-003",
            "service": "user-service",
            "metric": "http_5xx_rate",
            "value": 42.0,
            "threshold": 5.0,
            "severity_raw": "critical",
            "labels": {"env": "prod"},
        },
        {
            "alert_id": "ALT-004",
            "service": "user-service",
            "metric": "request_latency_p95_ms",
            "value": 8900.0,
            "threshold": 1000.0,
            "severity_raw": "warning",
            "labels": {"env": "prod"},
        },
        {
            "alert_id": "ALT-005",
            "service": "order-service",
            "metric": "http_5xx_rate",
            "value": 38.0,
            "threshold": 5.0,
            "severity_raw": "critical",
            "labels": {"env": "prod"},
        },
        {
            "alert_id": "ALT-006",
            "service": "order-service",
            "metric": "queue_depth",
            "value": 15000.0,
            "threshold": 1000.0,
            "severity_raw": "warning",
            "labels": {"env": "prod"},
        },
        {
            "alert_id": "ALT-007",
            "service": "payment-service",
            "metric": "transaction_failure_rate",
            "value": 31.0,
            "threshold": 1.0,
            "severity_raw": "critical",
            "labels": {"env": "prod"},
        },
        {
            "alert_id": "ALT-008",
            "service": "payment-service",
            "metric": "request_latency_p95_ms",
            "value": 12000.0,
            "threshold": 2000.0,
            "severity_raw": "warning",
            "labels": {"env": "prod"},
        },
    ],
    "context": {
        "recent_deploys": ["analytics-service"],
        "service_dependencies": {
            "user-service": ["postgres-primary"],
            "order-service": ["postgres-primary", "user-service"],
            "payment-service": ["postgres-primary", "order-service"],
            "api-gateway": ["user-service", "payment-service"],
            "analytics-service": ["postgres-primary"],
        },
        "time_of_day": "business_hours",
        "load_test_active": False,
        "maintenance_window": False,
    },
    "ground_truth": {
        "root_cause_service": "postgres-primary",
        "correct_correlation": ["ALT-001", "ALT-002"],
        "downstream_alerts": ["ALT-003", "ALT-004", "ALT-005", "ALT-006", "ALT-007", "ALT-008"],
        "correct_severity": "P1",
        "correct_action": "rollback_deploy",
        "correct_target": "postgres-primary",
    },
}


HARD_SCENARIO: Dict[str, Any] = {
    "description": "Load test noise masking a real memory leak in background-worker",
    "alerts": [
        # Load test noise (expected, non-incident) ─────────────────────────
        {
            "alert_id": "ALT-001",
            "service": "api-gateway",
            "metric": "cpu_utilization_pct",
            "value": 78.0,
            "threshold": 75.0,
            "severity_raw": "warning",
            "labels": {"env": "prod", "triggered_by": "load_test"},
        },
        {
            "alert_id": "ALT-002",
            "service": "api-gateway",
            "metric": "request_rate_rps",
            "value": 12500.0,
            "threshold": 10000.0,
            "severity_raw": "warning",
            "labels": {"env": "prod", "triggered_by": "load_test"},
        },
        {
            "alert_id": "ALT-003",
            "service": "user-service",
            "metric": "cpu_utilization_pct",
            "value": 72.0,
            "threshold": 70.0,
            "severity_raw": "warning",
            "labels": {"env": "prod", "triggered_by": "load_test"},
        },
        {
            "alert_id": "ALT-004",
            "service": "user-service",
            "metric": "request_latency_p95_ms",
            "value": 1100.0,
            "threshold": 1000.0,
            "severity_raw": "warning",
            "labels": {"env": "prod", "triggered_by": "load_test"},
        },
        {
            "alert_id": "ALT-005",
            "service": "order-service",
            "metric": "cpu_utilization_pct",
            "value": 69.0,
            "threshold": 65.0,
            "severity_raw": "warning",
            "labels": {"env": "prod", "triggered_by": "load_test"},
        },
        {
            "alert_id": "ALT-006",
            "service": "order-service",
            "metric": "queue_depth",
            "value": 1200.0,
            "threshold": 1000.0,
            "severity_raw": "warning",
            "labels": {"env": "prod", "triggered_by": "load_test"},
        },
        {
            "alert_id": "ALT-007",
            "service": "payment-service",
            "metric": "cpu_utilization_pct",
            "value": 68.0,
            "threshold": 65.0,
            "severity_raw": "warning",
            "labels": {"env": "prod", "triggered_by": "load_test"},
        },
        {
            "alert_id": "ALT-008",
            "service": "payment-service",
            "metric": "request_rate_rps",
            "value": 3200.0,
            "threshold": 3000.0,
            "severity_raw": "warning",
            "labels": {"env": "prod", "triggered_by": "load_test"},
        },
        {
            "alert_id": "ALT-009",
            "service": "notification-service",
            "metric": "cpu_utilization_pct",
            "value": 61.0,
            "threshold": 60.0,
            "severity_raw": "warning",
            "labels": {"env": "prod", "triggered_by": "load_test"},
        },
        {
            "alert_id": "ALT-010",
            "service": "search-service",
            "metric": "cpu_utilization_pct",
            "value": 73.0,
            "threshold": 70.0,
            "severity_raw": "warning",
            "labels": {"env": "prod", "triggered_by": "load_test"},
        },
        # REAL INCIDENT: memory leak in background-worker ──────────────────
        {
            "alert_id": "ALT-011",
            "service": "background-worker",
            "metric": "heap_memory_utilization_pct",
            "value": 87.0,
            "threshold": 80.0,
            "severity_raw": "warning",
            "labels": {"env": "prod", "trend": "increasing"},
        },
        {
            "alert_id": "ALT-012",
            "service": "background-worker",
            "metric": "gc_pause_duration_ms",
            "value": 850.0,
            "threshold": 200.0,
            "severity_raw": "warning",
            "labels": {"env": "prod", "trend": "increasing"},
        },
    ],
    "context": {
        "recent_deploys": ["background-worker"],
        "service_dependencies": {
            "background-worker": [],
            "api-gateway": [],
            "user-service": [],
            "order-service": [],
        },
        "time_of_day": "off_hours",
        "load_test_active": True,
        "maintenance_window": False,
    },
    "ground_truth": {
        "root_cause_service": "background-worker",
        "real_incident_alerts": ["ALT-011", "ALT-012"],
        "noise_alerts": ["ALT-001", "ALT-002", "ALT-003", "ALT-004", "ALT-005",
                         "ALT-006", "ALT-007", "ALT-008", "ALT-009", "ALT-010"],
        "correct_correlation": ["ALT-011", "ALT-012"],
        "correct_severity": "P2",
        "correct_action": "scale_pods",
        "correct_secondary_action": "page_human",
        "correct_target": "background-worker",
        "wrong_actions": ["restart_service", "rollback_deploy"],
        "wrong_severity": "P1",
    },
}

SCENARIOS = {
    "task_easy": EASY_SCENARIO,
    "task_medium": MEDIUM_SCENARIO,
    "task_hard": HARD_SCENARIO,
}


def generate_alerts(task_id: str, seed: int = 42) -> Tuple[List[Alert], IncidentContext]:
    """Generate the alert stream and context for a given task."""
    rng = random.Random(seed)
    scenario = SCENARIOS[task_id]
    base_time = datetime(2024, 6, 15, 14, 30, 0, tzinfo=timezone.utc)

    alerts = []
    for i, a in enumerate(scenario["alerts"]):
        # Add small jitter to fired_at for realism
        jitter_seconds = rng.randint(0, 120)
        fired_at = base_time + timedelta(seconds=jitter_seconds + i * 15)
        # Add small noise to values (±2%) for realism, still seeded
        noise = 1.0 + rng.uniform(-0.02, 0.02)
        value = round(a["value"] * noise, 2)
        alerts.append(Alert(
            alert_id=a["alert_id"],
            service=a["service"],
            metric=a["metric"],
            value=value,
            threshold=a["threshold"],
            fired_at=fired_at,
            severity_raw=AlertSeverityRaw(a["severity_raw"]),
            labels=a.get("labels", {}),
        ))

    ctx_data = scenario["context"]
    context = IncidentContext(
        recent_deploys=ctx_data["recent_deploys"],
        service_dependencies=ctx_data["service_dependencies"],
        time_of_day=ctx_data["time_of_day"],
        load_test_active=ctx_data.get("load_test_active", False),
        maintenance_window=ctx_data.get("maintenance_window", False),
    )

    return alerts, context


def get_ground_truth(task_id: str) -> Dict[str, Any]:
    """Return the ground truth for a task (used by graders, not exposed to agent)."""
    return SCENARIOS[task_id]["ground_truth"]
