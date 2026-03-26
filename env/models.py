from __future__ import annotations
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any, Literal
from datetime import datetime
from enum import Enum


class AlertSeverityRaw(str, Enum):
    WARNING = "warning"
    CRITICAL = "critical"


class SeverityClassification(str, Enum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"


class RemediationAction(str, Enum):
    RESTART_SERVICE = "restart_service"
    SCALE_PODS = "scale_pods"
    ROLLBACK_DEPLOY = "rollback_deploy"
    PAGE_HUMAN = "page_human"
    INVESTIGATE_FURTHER = "investigate_further"
    NO_ACTION = "no_action"


class Alert(BaseModel):
    """A single monitoring alert from the observability system."""
    alert_id: str = Field(..., description="Unique alert identifier e.g. 'ALT-001'")
    service: str = Field(..., description="Service name e.g. 'api-gateway'")
    metric: str = Field(..., description="Metric name e.g. 'cpu_utilization_pct'")
    value: float = Field(..., description="Current metric value")
    threshold: float = Field(..., description="Threshold that triggered the alert")
    fired_at: datetime = Field(..., description="When the alert fired")
    severity_raw: AlertSeverityRaw = Field(..., description="Raw severity from alerting system")
    labels: Dict[str, str] = Field(default_factory=dict, description="Key-value alert labels")


class ServiceDependency(BaseModel):
    """Describes a service and what it depends on."""
    name: str
    depends_on: List[str] = Field(default_factory=list)
    is_critical: bool = False


class IncidentContext(BaseModel):
    """Background context provided to the agent alongside alerts."""
    recent_deploys: List[str] = Field(
        default_factory=list,
        description="Services deployed in the last 2 hours"
    )
    service_dependencies: Dict[str, List[str]] = Field(
        default_factory=dict,
        description="Map of service -> list of services it depends on"
    )
    time_of_day: str = Field(..., description="'business_hours' or 'off_hours'")
    load_test_active: bool = Field(
        default=False,
        description="Whether a load test is currently running"
    )
    maintenance_window: bool = Field(
        default=False,
        description="Whether a maintenance window is active"
    )


class Observation(BaseModel):
    """
    Full observation returned by step() and reset().
    This is what the agent sees at each timestep.
    """
    alerts: List[Alert] = Field(..., description="All currently active alerts")
    active_alerts_count: int = Field(..., description="Number of active alerts")
    elapsed_seconds: int = Field(..., description="Seconds since episode start")
    step_number: int = Field(ge=0, description="Current step index (0-indexed)")
    task_id: str = Field(..., description="Which task is being run")
    context: IncidentContext = Field(..., description="Background incident context")
    done: bool = Field(default=False, description="Whether the episode is over")
    info: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata (for debugging, not for agent)"
    )


class Action(BaseModel):
    """
    The action the agent submits via step().
    All fields are required — the agent must make a complete decision.
    """
    correlation_group: List[str] = Field(
        ...,
        description="alert_ids the agent believes share one root cause",
        min_length=1
    )
    severity_classification: SeverityClassification = Field(
        ...,
        description="Agent's severity assessment of the incident"
    )
    remediation_action: RemediationAction = Field(
        ...,
        description="Recommended remediation"
    )
    target_service: str = Field(
        ...,
        description="Which service the remediation targets",
        min_length=1
    )
    incident_summary: str = Field(
        ...,
        description="One-sentence incident description",
        max_length=200
    )

    @field_validator("incident_summary")
    @classmethod
    def summary_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("incident_summary cannot be empty")
        return v.strip()


class Reward(BaseModel):
    """
    Shaped reward returned at each step.
    Provides partial credit across the trajectory.
    """
    total: float = Field(..., ge=-1.0, le=1.0, description="Total reward this step")
    correlation_score: float = Field(
        ..., ge=0.0, le=0.3,
        description="Reward component for correct alert correlation"
    )
    severity_score: float = Field(
        ..., ge=0.0, le=0.2,
        description="Reward component for correct severity classification"
    )
    action_score: float = Field(
        ..., ge=0.0, le=0.3,
        description="Reward component for correct remediation action"
    )
    summary_score: float = Field(
        ..., ge=0.0, le=0.2,
        description="Reward component for quality of incident summary"
    )
    penalties: float = Field(
        ..., le=0.0,
        description="Sum of all penalties applied this step"
    )
    feedback: str = Field(
        ...,
        description="Human-readable explanation of the reward breakdown"
    )


class StepResponse(BaseModel):
    """Full response returned by POST /step."""
    observation: Observation
    reward: Reward
    done: bool
    info: Dict[str, Any]


class ResetRequest(BaseModel):
    """Body for POST /reset."""
    task_id: str = Field(
        ...,
        description="Which task to run",
        pattern="^task_(easy|medium|hard)$"
    )
    seed: Optional[int] = Field(
        default=None,
        description="Random seed for reproducibility"
    )


class GraderResult(BaseModel):
    """Result returned by POST /grader."""
    task_id: str
    score: float = Field(..., ge=0.0, le=1.0)
    breakdown: Dict[str, float]
    passed: bool
    feedback: str


class TaskInfo(BaseModel):
    """Task metadata returned by GET /tasks."""
    id: str
    name: str
    difficulty: Literal["easy", "medium", "hard"]
    description: str
    max_steps: int
    expected_score_range: List[float]
    action_schema: Dict[str, Any]


class BaselineResult(BaseModel):
    """Result returned by GET /baseline."""
    scores: Dict[str, float]
    details: Dict[str, Any]
    model_used: str
    timestamp: str
