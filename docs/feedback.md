# Scoring feedback

This page describes what a scoring run produces: the score, the `GET /result` payload, and the
`POST /_payload` format the detection page sends. It is derived from the current implementation in
`src/ag_detection/challenge/api/endpoints/challenge/` (`payload_manager.py`, `service.py`,
`router.py`, `schemas.py`).

## Run flow

1. `POST /score` with the miner output (`commit_files`, one `<agent_name>.js` per configured agent).
   The miner files are written to the detections directory.
2. The service builds one session per configured agent plus `2` human sessions, shuffles them, and
   visits them one at a time.
3. Each session is opened at `/_web?session_id=...&run_id=...`. Visiting it records the arrival.
4. The detection page runs the detectors and posts the results to `POST /_payload`. Posting it records the report.
5. `POST /score` returns the final score (a float).

Timing (wait for arrival, wait for report, pause between sessions) is set in `challenge.yml`
(`wait_sec`, `request_sec`, `next_sec`).

## Session states

Each session has a `status` and, once the run is scored, an `outcome`.

| `status` | Meaning |
|----------|---------|
| `pending` | Not yet sent |
| `sent` | Agent request sent, no arrival yet |
| `arrived` | Session arrived at `/_web`, payload not yet received |
| `reported` | Payload received and recorded |
| `timed_out` | No arrival, or arrived with no payload within the window; late requests are rejected |

| `outcome` | Meaning |
|-----------|---------|
| `found` | Agent session: its own detector fired, and no other detector fired. Human session: passed (no detector fired) |
| `failed` | Agent session: its detector did not fire, or more than one detector fired. Human session: at least one detector fired, or a duplicate payload was received |
| `missed` | Session never reported (set when the run is scored) |

## Scoring rule

Computed in `PayloadManager.get_score()`:

- `total` = number of agent sessions (one per configured agent).
- `missed` = agent sessions not reported.
- `denominator` = `total - missed`.
- `humans_passed` = both human sessions have `outcome = found`.

Score:

- `humans_passed` is false → `0.0`
- `missed > max_missed` (`challenge.yml`) → `0.0`
- `denominator <= 0` → `0.0`
- otherwise → `round(found / denominator, 4)`

Failed agent sessions count in the denominator but not in `found`. Missed sessions reduce the
denominator, but only up to `max_missed`.

If the run errors, the score is `0.0` and `phase` is `error`.

## Payload (`POST /_payload`)

The detection page posts one result per configured agent. The request must carry the `X-API-Key` header.

```json
{
  "session_id": "abcdef1234567890",
  "run_id": "1234567890abcdef",
  "results": [
    { "agent_name": "claude-code", "detected": false, "raw": false }
  ]
}
```

| Field | Rule |
|-------|------|
| `session_id` | 8–64 alphanumeric characters, from the `/_web` URL |
| `run_id` | 8–64 alphanumeric characters, from the `/_web` URL |
| `results` | Non-empty. Must contain exactly one entry per configured agent. No duplicates, no unknown names |
| `results[].agent_name` | 1–64 characters |
| `results[].detected` | Boolean. Whether this detector fired |
| `results[].raw` | Optional. Raw detector return value |

For a human session, `detected` true for any entry means the human failed.

## Response codes

| Endpoint | Status | Meaning |
|----------|--------|---------|
| `POST /_payload` | `200` | Payload recorded (`"Payload recorded."`) |
| `POST /_payload` | `404` | Unknown `session_id`/`run_id`, or the session is `timed_out` |
| `POST /_payload` | `422` | Invalid payload (results do not match the configured agents, bad ids, etc.) |
| `POST /_payload` | `401` | Missing or invalid API key |
| `GET /_web` | `404` | Unknown `session_id`/`run_id`, or the session is `timed_out` |
| `POST /score` | `422` | Invalid miner output (file names, duplicates, too many lines) |
| `POST /score` | `500` | Scoring failed internally |

## Duplicate payloads

A second payload for an already `reported` session is accepted (`200`) but sets the session to
`outcome = failed` with `collided = true`. A duplicate therefore overrides an earlier `found`.

## `GET /result`

Returns the latest run (unauthenticated):

```json
{
  "run_id": "…",
  "phase": "completed",
  "score": 0.8333,
  "summary": {
    "total": 13,
    "found": 10,
    "failed": 2,
    "missed": 1,
    "denominator": 12,
    "humans_passed": true
  },
  "sessions": [
    {
      "order_number": 1,
      "session_id": "…",
      "run_id": "…",
      "kind": "agent",
      "agent_name": "claude-code",
      "agent_url": "…",
      "status": "reported",
      "arrived": true,
      "detected": true,
      "detected_agents": ["claude-code"],
      "collided": false,
      "outcome": "found"
    }
  ],
  "reported_agent_names": ["claude-code"]
}
```

| Field | Meaning |
|-------|---------|
| `phase` | `not_started`, `running`, `completed`, or `error` |
| `score` | Final score (`null` while running) |
| `summary` | Counts and `humans_passed`, set when the run is scored |
| `sessions` | Per-session state (see tables above). `kind` is `agent` or `human` |
| `reported_agent_names` | Agent names whose payload was received |

### Session fields

| Field | Meaning |
|-------|---------|
| `order_number` | Position in the shuffled run, starting at 1 |
| `session_id`, `run_id` | Identifiers used in `/_web` and `/_payload` |
| `kind`, `agent_name` | `agent` or `human`, and the configured name |
| `agent_url` | Endpoint the agent request was sent to |
| `status`, `arrived` | Session state (see Session states) |
| `detected` | Agent: its own detector fired. Human: no detector fired (passed) |
| `detected_agents` | Names of every detector that fired in the first payload. Empty until a payload is recorded |
| `collided` | Agent: more than one detector fired. Human: always `false` in the first payload; `true` after a duplicate payload |
| `outcome` | `found`, `failed`, `missed`, or `null` (see Session states) |

`detected_agents` is set only by the first payload. A duplicate payload sets `collided` and
`outcome` but does not change `detected_agents`.

Before the run is scored, `outcome` is `null` for sessions still in progress.
`summary` is empty until scoring completes.
