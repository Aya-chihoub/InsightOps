# InsightOps — Autonomous AI Data Analyst

[![Live Demo](docs/live-demo.svg)](https://insightops-aya.onrender.com/) &nbsp; [Instant browser demo](https://aya-chihoub.github.io/InsightOps/)

**Try the LangGraph agent.** Ask “Which quarter had the most casual trips?” and open **Execution plan & SQL** to inspect the model, tool calls and verification. No visitor account or key is required. The free server may take a minute to wake up. Use the instant browser demo if the shared quota is exhausted.

[![Windows and Linux CI](https://github.com/Aya-chihoub/InsightOps/actions/workflows/ci.yml/badge.svg)](https://github.com/Aya-chihoub/InsightOps/actions/workflows/ci.yml)
[Quick start](#windows-quick-start) · [Architecture](#how-it-works) · [Evaluation](#reproducible-evaluation) · [Dataset](data/README.md)

**Which month had the highest bike demand, even after adjusting for month length?** InsightOps answers questions like this by turning plain English into read-only SQL, checking every result against Pandas and showing the evidence behind each recommendation.

The analyst uses **LangGraph** to coordinate retrieval, planning, execution and error recovery. Run the rule-based demo on a CPU without an API key, or connect a tool-calling LLM to plan queries using retrieved business definitions.

| What was tested | Recorded result |
|---|---|
| Offline question answering | [32 of 32 curated questions](benchmark/offline.json) matched independent CSV calculations |
| Reliability | [71 automated tests](tests/) covering SQL restrictions, retries, provider failures, quotas and analytical results |
| Data coverage | 731 consecutive days of Capital Bikeshare rentals across 2011 and 2012 |

![Monthly demand, chart and analyst brief in the running dashboard](docs/dashboard.png)

**September 2012 led on both measures**, with 218,573 rides and a daily average of 7,285.77. Reproduce the comparison with “How did monthly rentals trend?” and “Which month had the highest average daily demand?” Open **Execution plan & SQL** to audit the interpretation or export the evidence as CSV.

## Hosted LangGraph agent

The [public AI agent](https://insightops-aya.onrender.com/) runs the FastAPI container on [Render Free](https://render.com/docs/free). Each submitted question goes to [Groq](https://console.groq.com/docs/model/openai/gpt-oss-20b) for tool selection with the schema, retrieved definitions and any validation feedback. Use public rental questions only. The server validates the chosen plan, compiles read-only SQL, checks the result with Pandas and renders a report from the verified rows. The model never receives the server key as prompt content.

[render.yaml](render.yaml) documents the single-instance configuration. Supply a dedicated Groq Free key as `LLM_API_KEY` in the hosting dashboard. Keep it out of source control and browser assets. `/live` checks the container and dataset. `/health` checks configuration without invoking the model. Only a successful `/analyze` request confirms inference. Manual deployment keeps unreviewed pushes away from the server secret.

The demo admits up to two questions per minute and 40 per rolling day across the process, plus five per ten minutes per observed peer. Each question permits up to two model calls. Shared proxies may group visitors. Counters reset on process restarts, so [provider limits](https://console.groq.com/docs/rate-limits) remain important. There is no automatic paid upgrade or silent switch to rule-based answers in this app.

To verify a deployment, run `python tests/check_deployment.py` from the repository root. This consumes one public question and checks the September 2012 peak, model token usage, retrieved references and Pandas verification. It does not require a local key.

## Browser demo

The [live demo](https://aya-chihoub.github.io/InsightOps/) runs a rule-based planner and SQLite via WebAssembly entirely in your browser. Questions stay on your device. Each query runs against the public dataset and a separate JavaScript calculation checks the result. The demo uses the Python project's dashboard, data projection and TF-IDF index. The full LangGraph workflow, Pandas verification, retries and optional LLM integration are available in the Python version below.

To reproduce the public build, install the Python requirements and Node.js 24, then run these commands from the repository root.

```sh
npm ci --prefix demo --ignore-scripts
python -m demo.build
node demo/test.mjs
python -m http.server 8080 --bind 127.0.0.1 --directory demo/dist
```

Open [the local browser demo](http://127.0.0.1:8080/). The [Pages workflow](.github/workflows/pages.yml) compares all 32 cases against the CSV reference before publishing the static files. The browser build includes [sql.js](https://github.com/sql-js/sql.js) and its license.

## Windows quick start

Use 64-bit Python 3.12 with the Windows Python launcher. Open PowerShell in the repository root and run `.\run.cmd`. On first use the launcher creates a virtual environment and installs the dependencies. Go to [the dashboard](http://127.0.0.1:8765) or [interactive API docs](http://127.0.0.1:8765/docs). Press Ctrl+C in the terminal to stop.

For manual setup, or to refresh the environment after dependency changes, run the following. Virtual environment activation is optional.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn insightops.api:app --port 8765
```

If `py` is unavailable, substitute the full path to a Python 3.12 interpreter. If the port is occupied, open the existing service or specify another port. On Linux use `python3.12 -m venv .venv` and substitute `.venv/bin/python` in the remaining commands.

**Docker option** · Run `docker compose up --build` with Docker Desktop running. Stop with `docker compose down`. The app binds to host loopback. Compose reads an optional local `.env` based on [.env.example](.env.example). The native Python process reads environment variables directly. Docker build and hosted CI execution remain unverified locally.

## What the analyst can answer

| Goal | Example | Evidence |
|---|---|---|
| Size demand | How many rides were recorded in February 2012? | Sum and exposure days |
| Plan operations | Average daily rentals by weather in 2012 | Category means and counts |
| Examine mix | Weekend casual share by quarter | Ratio of sums within each quarter |
| Find a peak | Which quarter had the most casual trips? | 2012 Q3, 128,680 trips |
| Investigate exceptions | Find unusual daily rentals in 2012 | 16 flagged observations with dates |

Ask for one metric, one grouping dimension and optionally one rider segment, one calendar year, one named month and one day subset. The offline parser understands a limited English vocabulary. Inspect the displayed filters before acting. “By weekday” gives seven categories, while “on weekdays” filters to Monday–Friday. Use “working days” to exclude holidays. Rankings return a single result and break ties by label.

### Investigating a demand drop

On October 29, 2012, the system recorded just **22 rides** against a median of **5,927** for the year. The orange markers show dates that exceeded the local anomaly threshold. An operations analyst could compare these dates with weather and service logs before revising a staffing forecast.

![Daily rental demand in 2012 with 16 unusual dates highlighted in orange](docs/anomalies.png)

## How it works

```mermaid
flowchart LR
    UI[Browser dashboard] --> API[FastAPI]
    API --> G[LangGraph]
    G --> R[TF-IDF retrieval]
    R --> D[(Local glossary)]
    G --> P{Planner}
    P --> O[Offline rules]
    P --> L[HTTPS LLM tool call]
    O --> T[Pydantic plan]
    L --> T
    T --> Q[SQL compiler]
    Q --> S[(Read-only SQLite)]
    S --> V[Pandas reconciliation]
    V --> A[Statistics and report]
    A --> UI
```

The implementation uses a small browser client served directly by FastAPI to keep the UI and API on one port. Charts use Canvas and local assets. SQLite is recreated per request for isolation. The included [dataset](data/README.md) has 731 rows, so no database service or vector server is needed.

```mermaid
flowchart TD
    Start[Guard question] --> Profile[Inspect schema and coverage]
    Profile --> Search[Retrieve definitions]
    Search --> Plan[Select typed analysis tool arguments]
    Plan -->|valid| Query[Compile and execute]
    Query -->|success| Check[Recompute in Pandas]
    Plan -->|invalid| Retry{Recoverable and under budget?}
    Query -->|error| Retry
    Check -->|mismatch| Retry
    Retry -->|yes| Plan
    Retry -->|no| Stop[Return error without evidence]
    Check -->|match| Stats[Describe groups and optionally screen dates]
    Stats --> Report[Choose chart and render report]
```

- [agent.py](insightops/agent.py) maintains per-request state, branches on tool outcomes and feeds errors into replanning. Two planning attempts and a graph recursion ceiling bound execution. Invalid offline intents stop immediately.
- [planning.py](insightops/planning.py) defines the provider interface and tool schema. The remote planner gets column types, coverage, retrieved definitions and repair feedback. The offline planner uses rules and surfaces retrieved documentation in the response. Both share the same compiler.
- [tools.py](insightops/tools.py) indexes [business definitions](data/glossary.txt) using normalized sparse TF-IDF unigram and bigram vectors. Dot products rank up to three positive matches, with a default demand definition if none match. Lexical search is inexpensive and can miss synonyms.
- SQL groups are checked against Pandas labels, values and exposure counts. Statistics describe returned group values without weighting. The dashboard shows population standard deviation. Anomaly screening uses up to 14 neighboring days on either side plus the observation itself. A flag requires absolute deviation above 3.5 × 1.4826 × local median absolute deviation. Zero-scale windows are skipped. The centered window uses future observations and is for retrospective analysis.
- Report text comes from verified rows and predefined guidance. Recommendations suggest operational checks. The dataset cannot establish causes, stockouts or financial returns.

## API

```powershell
Invoke-RestMethod http://127.0.0.1:8765/health
$result = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/analyze -ContentType 'application/json' -Body '{"question":"Registered share by quarter"}'
$result.report
$result.rows
```

Successful responses include the plan, SQL and bound parameters, retrieved references, trace, chart type, rows, statistics, report, latency and usage. Check `error` for a nonempty string before consuming results. Unsupported analyses return an application error in HTTP 200 without rows. Invalid request bodies return HTTP 422.

## Optional LLM mode

Use a trusted HTTPS endpoint implementing OpenAI-compatible Chat Completions with function calling. Supply the base URL including any version suffix, without `/chat/completions`. Choose a tool-capable model that accepts `max_tokens`. Set these variables in the same PowerShell session before starting the server.

```powershell
$env:PROVIDER = "compatible"
$env:LLM_BASE_URL = Read-Host "Provider HTTPS base URL"
$env:LLM_MODEL = Read-Host "Model identifier"
$env:LLM_API_KEY = [System.Net.NetworkCredential]::new("", (Read-Host "API key" -AsSecureString)).Password
.\.venv\Scripts\python.exe -m uvicorn insightops.api:app --port 8765
```

For cost estimates set `INPUT_USD_PER_M` and `OUTPUT_USD_PER_M` to the provider's USD prices per million tokens. Unavailable usage or pricing yields an unknown cost. Estimates exclude tier discounts, caching and special charges. Set `$env:PROVIDER = "offline"` and restart to return to the local planner. Clear the session key with `Remove-Item Env:LLM_API_KEY`.

External mode sends the question, tool schema, metadata, glossary excerpts and any retry context to your chosen endpoint. Raw CSV rows stay on the server. The UI only runs an automatic initial example in offline mode. Keep custom deployments on localhost. The public demo limits apply only with `PUBLIC_AGENT=1` and the pinned Groq endpoint and model. This app has no production authentication.

## Reproducible evaluation

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check insightops tests benchmark
.\.venv\Scripts\python.exe -m benchmark.evaluate
```

**Recorded run** · Windows, Python 3.12.14, offline planner. [Per-question measurements](benchmark/offline.json) and [32 labeled questions](benchmark/questions.txt) are included. The benchmark contains 10 easy, 10 medium and 12 hard cases.

| Metric | Observed offline | Definition |
|---|---:|---|
| Answer correctness | 32/32 | Expected plan plus every ordered group, value, day count and anomaly label |
| SQL execution success | 32/32 | Successful nonempty executions divided by attempts |
| Task completion | 32/32 | Reports produced divided by questions |
| Numerical hallucination proxy | 0/32 | Completed reports with inconsistent evidence or ungrounded numeric tokens |
| Mean / median latency | 8.672 / 6.315 ms | In-process wall time per question, excluding imports, HTTP transport and UI |
| Input / output tokens | 0 / 0 | No external inference |
| Estimated API cost | $0 | Offline mode |

The [reference implementation](benchmark/evaluate.py) uses the raw CSV, Python arithmetic and manually assigned intent labels. Correctness requires exact plan agreement and relative tolerance of 1e-8 for values. The hallucination proxy checks the chosen plan independently of intent and looks for unsupported numbers in the headline, detail and recommendation. It cannot catch every misleading interpretation, swapped labels or qualitative claim. The curated regression set is visible during development. These scores do not estimate open-ended accuracy or model performance.

**Live comparison** · After configuring the endpoint, run `.\.venv\Scripts\python.exe -m benchmark.evaluate --live`. This explicitly uses the external planner for both arms and may incur charges for up to 96 requests. The single-call baseline uses the same model, typed tool, SQL compiler and reporting logic, skipping retrieval, schema exploration, intent checks, reconciliation and retries. Compare both summaries and inspect `.live/results.json`. No live measurements are included. The provider tests use simulated responses.

**Browser checks** · With the offline app on port 8765 and Chrome installed, run `.\.venv\Scripts\python.exe -m pip install playwright==1.66.1` then `.\.venv\Scripts\python.exe tests/browser_demo.py`. This exercises the five examples, checks the download filename and mobile width, tests a blocked request and refreshes the screenshots. The [CI workflow](.github/workflows/ci.yml) runs lint, formatting, Pytest and the offline benchmark on Windows and Linux and builds the container on Linux.

## Safety and scope

The HTTP interface accepts a question only. A keyword filter blocks common injection patterns. A closed Pydantic schema prevents arbitrary SQL, file paths or code from becoming tool arguments. Identifiers come from allowlists and filter values are bound. The SQLite authorizer restricts reads and functions, query-only mode blocks writes, and statement, row and instruction bounds constrain execution. Prompt filtering is heuristic. A valid plan can still misunderstand a question, and aggregate verification shares the source projection.

The project targets one documented rental dataset. It does not ingest arbitrary uploads. Future work includes explicit clarification for ambiguous questions, held-out paraphrases reviewed by analysts, additional dataset adapters with independent tests, and a time-aware detector validated against labeled incidents.

See [dataset attribution and field definitions](data/README.md).
