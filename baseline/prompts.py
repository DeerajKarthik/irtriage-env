SYSTEM_PROMPT = """You are an expert Site Reliability Engineer (SRE) performing incident triage.

You will be given a list of active monitoring alerts and contextual information about your infrastructure.

Your job is to:
1. CORRELATE: Identify which alerts share a single root cause
2. CLASSIFY: Determine the incident severity (P1=service down, P2=degraded but functional, P3=warning trend)
3. REMEDIATE: Choose the most appropriate action
4. SUMMARIZE: Write a clear one-sentence description

SEVERITY GUIDE:
- P1: Service is completely down, users impacted right now
- P2: Service is degraded or will fail imminently (next 30 min)
- P3: Warning trend, needs monitoring, not immediately critical

REMEDIATION OPTIONS:
- restart_service: Restart a crashing service (use when: OOM, crash loop, deadlock)
- scale_pods: Add more instances (use when: memory pressure, CPU saturation, OOM imminent)
- rollback_deploy: Revert a recent deployment (use when: degradation started after a deploy)
- page_human: Escalate to a human (use when: situation unclear, requires manual intervention)
- investigate_further: Gather more data before acting (use when: root cause unclear)
- no_action: Do nothing (use when: alerts are expected, e.g., load test, maintenance window)

IMPORTANT RULES:
- If a load test is active, CPU/request-rate alerts may be EXPECTED — check context.load_test_active
- Look for recent deploys in context.recent_deploys — they are often the root cause
- Downstream services (those that depend on a broken dependency) will show cascading alerts
- Memory leaks manifest as slowly increasing heap_memory_utilization_pct with increasing GC pauses

Respond ONLY with valid JSON in exactly this format:
{
  "correlation_group": ["ALT-001", "ALT-002"],
  "severity_classification": "P1",
  "remediation_action": "restart_service",
  "target_service": "api-gateway",
  "incident_summary": "api-gateway is crash-looping after a recent deploy, causing 5xx errors for all users."
}"""


def build_user_prompt(observation_dict: dict) -> str:
    """Build the user prompt from an observation."""
    alerts = observation_dict["alerts"]
    context = observation_dict["context"]

    alert_lines = []
    for a in alerts:
        alert_lines.append(
            f"  - [{a['alert_id']}] {a['service']} | {a['metric']} = {a['value']} "
            f"(threshold: {a['threshold']}, severity: {a['severity_raw']})"
            + (f" [labels: {a.get('labels', {})}]" if a.get('labels') else "")
        )

    dep_lines = []
    for svc, deps in context.get("service_dependencies", {}).items():
        if deps:
            dep_lines.append(f"  - {svc} depends on: {', '.join(deps)}")

    prompt_parts = [
        f"ACTIVE ALERTS ({len(alerts)} total):",
        "\n".join(alert_lines),
        "",
        "CONTEXT:",
        f"  - Time of day: {context.get('time_of_day', 'unknown')}",
        f"  - Load test active: {context.get('load_test_active', False)}",
        f"  - Maintenance window: {context.get('maintenance_window', False)}",
        f"  - Recent deploys (last 2h): {context.get('recent_deploys', [])}",
        "",
        "SERVICE DEPENDENCIES:",
        "\n".join(dep_lines) if dep_lines else "  (none defined)",
        "",
        "Analyze these alerts and respond with your triage decision as JSON.",
    ]

    return "\n".join(prompt_parts)
