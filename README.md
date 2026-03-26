# IRTriage-Env

IRTriage-Env is a fully functional, production-ready OpenEnv environment designed for Reinforcement Learning (RL) and Large Language Model (LLM) agents. It simulates the role of a Site Reliability Engineer (SRE) performing incident triage.

## Motivation
Incident response triage is a complex, high-value task performed daily by production engineering teams across the world. An agent must process a high-volume stream of monitoring alerts (signal mixed with noise), correlate them to identify the root cause, classify the correct severity, choose an appropriate remediation action, and summarize the event. This environment provides realistic scenarios with shaped partial-credit rewards, making it an excellent benchmark for autonomous agent evaluation.

## Environment Specification (openenv.yaml)

### Observation Space
The agent receives a full view of the current alert stream and incident context:
- `alerts`: List of active monitoring alerts including alert ID, service, metric, value, threshold, timestamp, and severity.
- `active_alerts_count`: Total number of active alerts.
- `elapsed_seconds`: Time passed since episode start.
- `step_number`: Current step index.
- `task_id`: Current task scenario identifier.
- `context`: Additional background information such as recent deploy histories, service dependencies, and whether a load test or maintenance window is active.

### Action Space
At each step, the agent must submit a completely formed triage decision:
- `correlation_group` (list of strings): A list of alert IDs the agent believes share a common root cause.
- `severity_classification` (string): P1 (down), P2 (degraded), or P3 (warning).
- `remediation_action` (string): Options include `restart_service`, `scale_pods`, `rollback_deploy`, `page_human`, `investigate_further`, or `no_action`.
- `target_service` (string): Specify the service to target for the chosen remediation.
- `incident_summary` (string): A short one-sentence (up to 200 chars) textual summary of the incident.

### Reward Function
The environment provides a shaped reward `[-1.0, 1.0]` offering partial credit:
- Correct alert correlation: up to +0.3
- Correct severity classification: up to +0.2
- Correct remediation action & target: up to +0.3
- Quality incident summary: up to +0.2
- Penalties exist for detrimental actions, such as false P1 escalations (-0.15) or looping identical actions (-0.1). 

## Tasks

IRTriage-Env features 3 distinct tasks of increasing difficulty to rigorously evaluate the agent:

1. **task_easy (Single-service outage)**:
   - **Difficulty**: Easy
   - **Scenario**: A single service (`api-gateway`) is down, triggering three related alerts. 
   - **Expected Score**: `[0.7, 1.0]`
2. **task_medium (Multi-service cascade)**:
   - **Difficulty**: Medium
   - **Scenario**: A database backend slowdown is cascading and causing failures downstream. The agent must successfully trace through the cascade and target the database (`postgres-primary`) rather than symptoms. 
   - **Expected Score**: `[0.4, 0.8]`
3. **task_hard (Ghost incident / red herring)**:
   - **Difficulty**: Hard
   - **Scenario**: A massive synthetic load test generates high-volume warning noise. Simultaneously, a legitimate memory leak develops in a background worker. The agent must isolate the true signal from the noise, classifying a P2 incident instead of reacting entirely to the load test. 
   - **Expected Score**: `[0.1, 0.6]`

## Setup and Usage Instructions

### Run Locally (Without Docker)

1. Clone the project and navigate to the project directory:
   ```bash
   cd irtriage-env
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Start the FastAPI application:
   ```bash
   uvicorn app:app --host 0.0.0.0 --port 7860
   ```

### Run Locally (With Docker)

1. Build the Docker image:
   ```bash
   docker build -t irtriage-env .
   ```
2. Run the Docker container:
   ```bash
   docker run -p 7860:7860 irtriage-env
   ```

The FastAPI OpenEnv server will run on `http://localhost:7860`.

### Running on Hugging Face Spaces
This environment is inherently compatible with Hugging Face (HF) Spaces. Follow standard space building by providing this directory and its `Dockerfile`. It internally binds to the `7860` port required by HF.

## Baseline Run Verification
We include a robust baseline agent powered by OpenAI (`gpt-4o-mini`). To evaluate the tasks using the baseline model, provide your API key to run the baseline evaluation protocol:

```bash
export OPENAI_API_KEY=your-api-key-here
python -m baseline.baseline
```

Sample baseline behavior approximations (`gpt-4o-mini`):
- `task_easy`: ~0.85
- `task_medium`: ~0.55 
- `task_hard`: ~0.25

## API Endpoint Reference

The environment adheres fully to the OpenEnv JSON specification with the following core endpoints:

- `GET /`: Lists general environment metadata and status.
- `GET /health` (Standard health check endpoint).
- `POST /reset`: Initialize the environment for a specific task.
  ```json
  // Request
  { "task_id": "task_easy", "seed": 42 }
  ```
- `POST /step`: Applies an action from your agent and returns the reward structure.
  ```json
  // Request
  {
    "correlation_group": ["ALT-001"],
    "severity_classification": "P1",
    "remediation_action": "restart_service",
    "target_service": "api-gateway",
    "incident_summary": "Gateway offline."
  }
  ```
- `GET /state`: Dumps full underlying state for tracking/debugging.
- `GET /tasks`: Details all task configurations available (easy, medium, hard).
- `POST /grader`: Completes the episode analysis matching against absolute ground truth properties. 
- `GET /baseline`: Evaluates tasks across the provided baseline script.
