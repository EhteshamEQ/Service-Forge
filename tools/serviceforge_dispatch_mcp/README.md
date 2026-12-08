# ServiceForge Dispatcher MCP server

A small **stdio** MCP server (Python, official `mcp==2.3.0` SDK) that lets an AI host answer a dispatcher's
question: *"Can someone cover job 2 this afternoon, and do we have the part in stock if we do?"*
It is a client of the running ServiceForge backend, not a rewrite of it: no data of its own, and the 45-minute
travel buffer is computed by the backend and only echoed here.

Design and review trail: `pipeline/feature2/tool-design.md`, `pipeline/feature2/tool-design-review.md`.
Exact tool contracts: `tools/parts-stock-tool.md`.

## What it exposes

| Primitive | Name | Notes |
|---|---|---|
| Tool (read) | `get_technician_availability` | technicianId, windowStart, windowEnd, optional excludeJobId; calls `GET /api/technicians/{id}/availability` |
| Tool (read) | `get_part_stock` | partId; calls `GET /api/parts/{id}` |
| Tool (**write**) | `reserve_part_for_job` | jobId, partId, quantity; calls `POST /api/jobs/{jobId}/reservations`; destructive, never retried |
| Resource | `serviceforge://catalog/parts` | partId, name, onHand |
| Resource | `serviceforge://session/dispatch-brief` | today's afternoon jobs, all technicians, active reservations; < 2 KB; no customer names |
| Prompt | `prep-job-dispatch(jobId)` | check availability, check stock, ask the human to confirm, then reserve |

## Run it

1. Start the backend (from the repo root): `mvn -f backend/pom.xml spring-boot:run` (serves `http://localhost:8080`).
2. One-time venv (already present in this repo): `python -m venv .venv`, then
   `./.venv/Scripts/python.exe -m pip install mcp==2.3.0`.
3. The repo-root `.mcp.json` already registers the server for Claude Code. To run it by hand:

```
PYTHONPATH=tools/serviceforge_dispatch_mcp ./.venv/Scripts/python.exe -m serviceforge_dispatch_mcp
```

## `mcp.json` snippet (Claude Desktop / Copilot / any stdio host)

Use absolute paths in hosts that do not start in the repo root (adjust to your checkout; on macOS/Linux use
`.venv/bin/python`):

```json
{
  "mcpServers": {
    "serviceforge-dispatch": {
      "command": "C:/Users/<you>/Desktop/repos/Service-Forge/.venv/Scripts/python.exe",
      "args": ["-m", "serviceforge_dispatch_mcp"],
      "env": {
        "PYTHONPATH": "C:/Users/<you>/Desktop/repos/Service-Forge/tools/serviceforge_dispatch_mcp",
        "SERVICEFORGE_BASE_URL": "http://localhost:8080"
      }
    }
  }
}
```

## Configuration (environment)

| Variable | Default | Purpose |
|---|---|---|
| `SERVICEFORGE_BASE_URL` | `http://localhost:8080` | Backend URL. Must be `http` on localhost, 127.0.0.1 or ::1 |
| `SERVICEFORGE_MAX_RESERVE_QUANTITY` | `5` | Per-call cap on `reserve_part_for_job` quantity (safety limit) |
| `SERVICEFORGE_MAX_SESSION_UNITS` | `10` | Units this server process may spend on reservations (per process, resets on restart) |

## Safety properties

- stdio only, no network listener, no API key, no proxy use for backend calls, 5 s timeout per call.
- Inputs are validated before any HTTP call; over-limit reservations make no backend call at all.
- The session budget is taken atomically before the POST and refunded only on a definitive 400/404/409 or a refused
  connection. A timeout or 5xx after sending keeps the units spent and says the outcome is unknown.
- Errors are one actionable sentence (backend message plus a fixed hint); no stack traces, no request bodies logged.
- **The host must prompt the human before running `reserve_part_for_job`.** The server marks it destructive, but
  cannot enforce approval. Judging whether a reservation is plausible is the B4 critic's job.

## Documented substitutions (assignment text vs this repo)

No technician skills exist, so every technician is checked; parts use numeric `partId` instead of a SKU; the scarce
demo part is id 4 (Refrigerant R-410A canister, 1 unit) instead of a compressor clutch; "J-104" is seeded job 2
(technician 1, 14:00-15:30 on the day the backend started).

## Tests

From `tools/serviceforge_dispatch_mcp`:

```
../../.venv/Scripts/python.exe -m unittest discover -s tests -t .
```

The tests run against an in-process stub backend, so cases the live backend cannot produce (such as a 409 for a
non-booked job) and timeouts are covered. The backend side is tested by `mvn -f backend/pom.xml test`.
