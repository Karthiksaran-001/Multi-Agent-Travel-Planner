# 🧭 Voyagent — AI Multi-Agent Travel Planner

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.136-009688?logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-1.2-1C3C3C)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Neon-4169E1?logo=postgresql&logoColor=white)
![Groq](https://img.shields.io/badge/LLM-Groq-F55036)
![MCP](https://img.shields.io/badge/Model%20Context%20Protocol-enabled-6366F1)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)

Voyagent is an AI travel planner built on a **LangGraph multi-agent pipeline**. You describe a trip in
plain language — destination, days, budget — and five specialized agents run in sequence to look up
flights, find hotels, check the weather, build a day-by-day itinerary, and compile it all into one
final, ready-to-read travel plan.

> ⚠️ Live flight data (via AviationStack) reflects flight status/schedules, not ticket prices. Use it
> for route/schedule research, not fare booking.

---

## Table of contents

- [Overview](#overview)
- [Tech stack](#tech-stack)
- [Architecture](#architecture)
- [End-to-end request flow](#end-to-end-request-flow)
- [Project structure](#project-structure)
- [Getting started](#getting-started)
- [Environment variables](#environment-variables)
- [API reference](#api-reference)
- [Running with Docker](#running-with-docker)
- [Conversation memory / checkpointing](#conversation-memory--checkpointing)
- [Choosing a Groq model](#choosing-a-groq-model)
- [Roadmap](#roadmap)

---

## Overview

| | |
|---|---|
| **Input** | A free-text travel request, e.g. *"Plan a complete 7 day Japan trip from Chennai under 2 lakhs"* |
| **Output** | A formatted trip summary — flights, hotel suggestions, weather, day-by-day itinerary, estimated budget |
| **Orchestration** | A [LangGraph](https://www.langchain.com/langgraph) `StateGraph` with 5 sequential nodes |
| **Tool access** | Flights, hotel search, and weather are all exposed as [MCP](https://modelcontextprotocol.io/) servers, not hardcoded API wrappers |
| **Persistence** | Every conversation thread is checkpointed to Postgres, so a `thread_id` can be reused to continue a plan |
| **Frontend** | A single-page FastAPI + Jinja2 UI, no build step required |

---

## Tech stack

### At a glance

| Layer | Technology |
|---|---|
| **Language** | Python 3.13 |
| **Web framework** | FastAPI (served by Uvicorn) |
| **Agent orchestration** | LangGraph (`StateGraph`) + LangChain |
| **Tool protocol** | [MCP](https://modelcontextprotocol.io/) (Model Context Protocol) via `langchain-mcp-adapters` |
| **LLM provider** | Groq (model configurable — see [Choosing a Groq model](#choosing-a-groq-model)) |
| **Database** | PostgreSQL (hosted on Neon) |
| **DB access** | `psycopg` / `psycopg-pool` + `langgraph-checkpoint-postgres` |
| **Hotel/web search** | Tavily (remote MCP server) |
| **Flight data** | AviationStack (local MCP server via `uvx`) |
| **Weather data** | OpenWeather (custom local MCP server, `weather_mcp_server.py`) |
| **Frontend** | HTML5, CSS3, vanilla JavaScript, Jinja2 templates |
| **Package manager** | `uv` (with `pip` / `requirements.txt` fallback) |
| **Containerization** | Docker (`python:3.13-slim` + `uv`/`uvx`) |

### Detail

**Backend / AI**
- [FastAPI](https://fastapi.tiangolo.com/) — HTTP API and template serving
- [LangGraph](https://www.langchain.com/langgraph) — multi-agent orchestration (`StateGraph`)
- [LangChain](https://www.langchain.com/) / `langchain-groq` — LLM message plumbing
- [Groq](https://groq.com/) — LLM behind the flight, itinerary, weather-extraction and report agents
- `langchain-mcp-adapters` / `mcp` — connects to the Tavily, AviationStack and Weather MCP servers
- [Tavily](https://tavily.com/) — hotel/web search, via its hosted remote MCP endpoint
- [AviationStack](https://aviationstack.com/) — live airport/airline reference data, via the `aviationstack-mcp` package run through `uvx`
- [OpenWeather](https://openweathermap.org/) — current conditions + forecast, via our own `weather_mcp_server.py` (built with `FastMCP`)
- `psycopg` / `psycopg-pool` — PostgreSQL driver
- `langgraph-checkpoint-postgres` — persists LangGraph state per conversation thread
- `nest_asyncio` — lets the agent nodes call `asyncio.run()` for their MCP calls from inside FastAPI's already-running event loop

**Database**
- [Neon](https://neon.tech/) — serverless PostgreSQL, used as the LangGraph checkpoint store

**Frontend**
- Jinja2 templates + vanilla HTML/CSS/JS (no framework, no build step)
- [`marked.js`](https://github.com/markedjs/marked) — renders the AI's markdown response
- [`html2pdf.js`](https://github.com/eKoopmans/html2pdf.js) — exports the generated plan as a PDF

**Tooling / Ops**
- [`uv`](https://github.com/astral-sh/uv) — Python package/dependency manager (`pyproject.toml` + `uv.lock`), and the runtime used to launch the AviationStack MCP server via `uvx`
- Docker — containerized deployment (see [`Dockerfile`](Dockerfile))
- `python-dotenv` — loads secrets from `.env` in local development

---

## Architecture

Voyagent runs a fixed, single-pass LangGraph pipeline — each node below is a real graph node in
[`backend.py`](backend.py), not a simulated step. Flight, hotel, and weather data all come through
MCP tool servers rather than direct API wrappers:

```mermaid
flowchart LR
    START([User request]) --> A[✈️ Flight Agent]
    A --> B[🏨 Hotel Agent]
    B --> C[🌤️ Weather Agent]
    C --> D[🗺️ Itinerary Agent]
    D --> E[📋 Final Report Agent]
    E --> END([Formatted travel plan])

    A -. AviationStack MCP .-> A
    B -. Tavily MCP .-> B
    C -. Weather MCP .-> C
    D -. Groq LLM .-> D
    E -. Groq LLM .-> E
```

| Node | Function | What it does |
|---|---|---|
| Flight Agent | `flight_agent` | Calls the AviationStack MCP server for airport/airline data, then has the LLM turn that into route guidance |
| Hotel Agent | `hotel_agent` | Calls the Tavily MCP server to search for hotel options for the destination |
| Weather Agent | `weather_agent` | Extracts the destination city with the LLM, then calls the Weather MCP server for current conditions + a forecast |
| Itinerary Agent | `itinerary_agent` | Sends flight + hotel results to the Groq LLM to draft a day-by-day itinerary |
| Final Report Agent | `final_agent` | Sends everything (flights, hotels, weather, itinerary) to the Groq LLM to produce the final, formatted trip summary |

State flows through a shared `TravelState` (a `TypedDict`) that accumulates `flight_results`,
`hotel_results`, `weather_results`, `itinerary`, the running `messages` list, and an `llm_calls`
counter — all of which are returned to the frontend and rendered in separate tabs.

MCP tool results come back as a list of content blocks (`[{"type": "text", "text": "...", ...}]`),
not plain strings. `backend.py`'s `mcp_result_to_text()` extracts and caps that text before it's
embedded in any prompt, so a large raw tool result can't blow past Groq's per-request size limit.

---

## End-to-end request flow

```mermaid
sequenceDiagram
    participant U as Browser (index.html)
    participant F as FastAPI (app.py)
    participant G as LangGraph (backend.py)
    participant MC as mcp_client.py
    participant AV as AviationStack MCP
    participant TV as Tavily MCP
    participant WX as Weather MCP
    participant GQ as Groq LLM
    participant DB as Neon PostgreSQL

    U->>F: POST /api/travel {message, thread_id}
    F->>G: run_travel_agent(user_input, thread_id)
    G->>DB: load checkpoint for thread_id (if any)
    G->>MC: flight_agent -> aviation_mcp_call("list_airports"/"list_airlines")
    MC->>AV: MCP tool call (stdio, via uvx)
    AV-->>G: airport/airline data -> LLM -> flight guidance
    G->>MC: hotel_agent -> tavily_mcp_search(query)
    MC->>TV: MCP tool call (streamable_http)
    TV-->>G: hotel search results
    G->>MC: weather_agent -> weather_mcp_search / forecast_mcp_search
    MC->>WX: MCP tool call (stdio, local FastMCP server)
    WX-->>G: current weather + forecast
    G->>GQ: itinerary_agent -> llm.invoke(prompt)
    GQ-->>G: day-by-day itinerary
    G->>GQ: final_agent -> llm.invoke(prompt)
    GQ-->>G: formatted final plan
    G->>DB: save checkpoint for thread_id
    G-->>F: {answer, flight_results, hotel_results, weather_results, itinerary, llm_calls}
    F-->>U: JSON response
    U->>U: render markdown into Overview / Flights / Hotels / Weather / Itinerary tabs
```

**In short:**
1. The browser sends the free-text request plus an optional `thread_id` (used to continue a prior conversation).
2. FastAPI hands it to `run_travel_agent()`, which invokes the compiled LangGraph graph with Postgres checkpointing enabled.
3. The graph runs its five nodes in order, calling the AviationStack, Tavily and Weather MCP servers and Groq along the way.
4. The final state (answer + all intermediate results + call count) is returned as JSON.
5. The frontend renders the markdown response, splits results into tabs, and lets the user copy or download the plan as a PDF.

---

## Project structure

```
.
├── app.py                    # FastAPI app: routes, request/response models
├── backend.py                # LangGraph state, agent nodes, graph wiring, Postgres checkpointer
├── mcp_client.py              # MultiServerMCPClient config (Tavily, AviationStack, Weather) + wrapper functions
├── weather_mcp_server.py      # Custom FastMCP server wrapping the OpenWeather API
├── tools/
│   ├── flight_tool.py         # Standalone AviationStack REST wrapper + IATA resolution (used by test.py)
│   └── tavily_tool.py         # Standalone Tavily REST wrapper (used by test.py)
├── templates/
│   └── index.html             # Single-page UI (Jinja2)
├── static/
│   ├── style.css               # UI styling
│   └── script.js               # Frontend logic: API calls, tabs, PDF export
├── pyproject.toml / uv.lock   # Dependency manifest (managed with uv)
├── requirements.txt           # pip-installable dependency list (used by Dockerfile)
├── Dockerfile                 # Container build for deployment
├── test.py                    # Manual MCP connectivity check
├── test_model.py               # Manual Groq model sanity check
└── .env                        # Local secrets (not committed)
```

`tools/flight_tool.py` and `tools/tavily_tool.py` are the original direct-REST implementations from
before the MCP migration. `backend.py`'s live agents no longer call them — `flight_agent` and
`hotel_agent` go through `mcp_client.py` instead — but they're kept because `test.py` still exercises
them for quick manual checks against the raw APIs.

---

## Getting started

### Prerequisites

- Python 3.13+
- [`uv`](https://docs.astral.sh/uv/) (used to run the AviationStack MCP server via `uvx`, and as the recommended package manager)
- A [Neon](https://neon.tech/) (or any) PostgreSQL database
- API keys: [Groq](https://console.groq.com/), [Tavily](https://tavily.com/), [AviationStack](https://aviationstack.com/), [OpenWeather](https://openweathermap.org/api)

### 1. Clone and install dependencies

```bash
git clone <your-repo-url>
cd Multi-Agent-Travel-Planner

# using uv (recommended — matches the committed uv.lock)
uv sync

# or with plain pip
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

### 2. Configure environment variables

Create a `.env` file in the project root (see [Environment variables](#environment-variables) below).

### 3. Run the app

```bash
# with uv
uv run uvicorn app:app --reload

# or directly
python app.py
```

The app starts at **http://127.0.0.1:8000**. On first run, `backend.py` automatically creates the
LangGraph checkpoint tables in your Postgres database, and `mcp_client.py` spins up the AviationStack
and Weather MCP servers as subprocesses on demand.

---

## Environment variables

Create a `.env` file with the following:

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | ✅ | PostgreSQL (Neon) connection string used for LangGraph checkpointing |
| `GROQ_API_KEY` | ✅ | Groq API key — powers the flight, itinerary, weather-extraction and report agents |
| `TAVILY_API_KEY` | ✅ | Tavily API key — powers the hotel search MCP server |
| `AVIATIONSTACK_API_KEY` | ✅ | AviationStack API key — powers the flight MCP server |
| `OPENWEATHER_API_KEY` | ✅ | OpenWeather API key — powers the weather MCP server |
| `GROQ_MODEL` | optional | Groq model id to use (default: `openai/gpt-oss-20b`) — see [Choosing a Groq model](#choosing-a-groq-model) |
| `DEFAULT_ORIGIN` | optional | Fallback IATA origin code used when a request only mentions a destination |

Example `.env`:

```env
DATABASE_URL='postgresql://user:password@host/dbname?sslmode=require'
GROQ_API_KEY=your_groq_api_key
TAVILY_API_KEY=your_tavily_api_key
AVIATIONSTACK_API_KEY=your_aviationstack_api_key
OPENWEATHER_API_KEY=your_openweather_api_key
GROQ_MODEL=openai/gpt-oss-20b
DEFAULT_ORIGIN=DEL
```

---

## API reference

| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Serves the Voyagent UI (`templates/index.html`) |
| `POST` | `/api/travel` | Runs the multi-agent pipeline for a travel request |
| `GET` | `/health` | Health check |

### `POST /api/travel`

**Request body**

```json
{
  "message": "Plan a 3 day Goa trip from Chennai under 30000 rupees",
  "thread_id": null
}
```

`thread_id` is optional — omit it (or pass `null`) to start a new conversation; pass a previously
returned `thread_id` to continue an existing one using its saved checkpoint.

**Response**

```json
{
  "success": true,
  "thread_id": "user_3f9a1c2b...",
  "answer": "## Trip Summary\n...",
  "flight_results": "Likely departure airport: MAA...",
  "hotel_results": "1. Hotel XYZ\n...",
  "weather_results": "Current Weather:\n{...}\n\nForecast:\n{...}",
  "itinerary": "Day 1: Arrive in Goa...",
  "llm_calls": 4
}
```

On failure, the API returns a `4xx`/`5xx` status with `{"success": false, "error": "..."}`.

---

## Running with Docker

```bash
docker build -t voyagent .
docker run -p 8000:8000 --env-file .env voyagent
```

The image is built on `python:3.13-slim`, installs `uv`/`uvx` (needed to run the AviationStack MCP
server) via a multi-stage copy from the official `uv` image, installs dependencies from
`requirements.txt`, and starts `uvicorn app:app` on port `8000`.

---

## Conversation memory / checkpointing

Voyagent uses `langgraph-checkpoint-postgres` (`PostgresSaver`) so every run of the graph is saved
against a `thread_id`. This means:

- Reusing a `thread_id` resumes the same LangGraph conversation state instead of starting fresh.
- All checkpoint tables (`checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations`)
  live in your configured Postgres database and are created automatically via `checkpointer.setup()`
  on startup.
- The frontend stores the active `thread_id` in `localStorage` so a returning browser session continues
  the same plan; "New plan" clears it and starts a fresh thread.

---

## Choosing a Groq model

`GROQ_MODEL` (default `openai/gpt-oss-20b`) controls the model used by every LLM-calling agent. A few
things worth knowing before changing it:

- Groq's available models change over time — check what's actually live for your account at
  `GET https://api.groq.com/openai/v1/models` before picking one; a previously working model id can
  be deprecated without notice.
- The `on_demand` tier enforces a **tokens-per-minute (TPM)** cap per model. `openai/gpt-oss-20b`,
  `openai/gpt-oss-120b` and `qwen/qwen3.6-27b` currently share an 8,000 TPM budget — comfortably
  enough for one full 5-agent run now that MCP tool results are truncated before being embedded in
  prompts (see [Architecture](#architecture)), but a single itinerary request can still get close to
  it.
- `groq/compound` / `groq/compound-mini` report a much higher 70,000 TPM budget, but they're
  *agentic* models with their own internal multi-step tool-use — in testing, that internal overhead
  made them fail unpredictably (`413 Request Entity Too Large`) even on small prompts inside this
  pipeline's back-to-back LLM calls. They're worth revisiting if you need built-in web search, but
  aren't a drop-in fix for rate limits here.

---

## Roadmap

- [ ] Real-time streaming of agent progress (currently simulated client-side while waiting on the response)
- [ ] Conditional routing (e.g. skip the flight agent for hotel-only requests) instead of a fixed sequential graph
- [ ] Ticket pricing integration (AviationStack provides schedules/status, not fares)
- [ ] Multi-turn refinement within a thread (e.g. "make it cheaper", "add one more day")

---

## License

Add your license of choice here (e.g. MIT).
