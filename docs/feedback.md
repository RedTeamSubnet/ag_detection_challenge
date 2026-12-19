# Scoring feedback

This page describes what a scoring run produces: the score, the `GET /result` payload, and the
`POST /_payload` format the detection page sends. It is derived from the current implementation in
`src/ag_detection/challenge/api/endpoints/challenge/` (`payload_manager.py`, `service.py`,
`router.py`, `schemas.py`).

## Run flow

1. `POST /score` with the miner output (`commit_files`, one `<agent_name>.js` per configured agent).
   The files are written to the detections directory for this run only.
2. The service builds one session per configured agent plus `2` human sessions, shuffles them, and
   visits them one at a time.
3. Each session is opened at `/_web?session_id=...&run_id=...`. Each visit records an arrival. A session accepts up to `max_visits` visits (default `3`).
   The page contains this run's detector code, but it is inert: it sits in `text/plain` blocks.
4. The page's bootstrap script requests a report token from `GET /_web/token`, once per visit. Only after it
   holds the token does it insert the detector code and run the detectors.
5. The bootstrap posts the results to `POST /_payload` with the `X-Report-Token` header. The token is
   spent by that post.
6. When the run ends, the service revokes any unused tokens and drops the detector code from memory.
6. `POST /score` returns the final score (a float).

Timing (wait for arrival, wait for report, pause between sessions) is set in `challenge.yml`
(`wait_sec`, `request_sec`, `next_sec`).

## Session states

Each session has a `status` and, once the run is scored, an `outcome`.

| `status` | Meaning |
|----------|---------|
| `pending` | Not yet sent |
| `sent` | Agent request sent, no arrival yet |
| `arrived` | Session visited `/_web` (up to `max_visits` times); report token may be issued per visit; payload not yet received |
| `reported` | Payload received and recorded |
| `timed_out` | No arrival, or arrived with no payload within the window; token revoked |

| `outcome` | Meaning |
|-----------|---------|
| `found` | Agent session: its own detector fired, and no other detector fired. Human session: passed (no detector fired) |
| `failed` | Anything else. Agent session: detector did not fire, more than one detector fired, or no payload was received. Human session: a detector fired, or no payload was received |

## Scoring rule

Computed in `PayloadManager.get_score()`:

- `total` = number of agent sessions (one per configured agent).
- Any session that is not `reported` is `failed`.
- `humans_passed` = both human sessions have `outcome = found`.

Score:

- `humans_passed` is false → `0.0`
- otherwise → `round(found / total, 4)`

There is no tolerance for missing reports: an unreported agent session is a failed session.

If the run errors, the score is `0.0` and `phase` is `error`.

## Report token and `POST /_payload`

The detection page posts one result per configured agent. The request must carry the
`X-Report-Token` header with the token issued for that session on arrival.

- The token is random (32 bytes), issued once per visit by `GET /_web/token`, stored only as a hash,
  valid for 120 seconds after issue, and single-use. A new visit issues a new token and replaces the previous one. It is revoked when the run ends.
- Arrival is capped per session, not single-use: `/_web` accepts up to `challenge.max_visits` visits (set in `challenge.yml`). Visits beyond that are refused, as are visits after the session is reported or timed out.
- The API key is never sent to the detection page and is not accepted on `/_payload`.
- Detector code runs in the same page as the bootstrap, but only after the token is held. The token
  lives in a closure and never appears in the DOM, cookies, or the URL. The bootstrap captures the
  built-ins it needs (`fetch`, `Promise`, DOM functions) before any detector code exists, and builds
  the report body with string concatenation.
- Detector code cannot obtain the token, cannot send a report of its own, and gains nothing from
  reporting anything other than its real answers.

```json
{
  "session_id": "abcdef1234567890abcdef1234567890",
  "run_id": "1234567890abcdef1234567890abcdef",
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
| `results[].detected` | Boolean. Whether this detector returned `true` |
| `results[].raw` | Optional. Raw detector return value (non-boolean values are converted to a string) |

For a human session, `detected` true for any entry means the human failed.

## Response codes

| Endpoint | Status | Meaning |
|----------|--------|---------|
| `POST /_payload` | `200` | Payload recorded (`"Payload recorded."`) |
| `POST /_payload` | `401` | Missing, wrong, expired, or already used `X-Report-Token`. Also returned for an unknown session, so the response does not reveal which sessions exist |
| `GET /_web/token` | `200` | Returns `{"token": ...}`. Once per visit |
| `GET /_web/token` | `404` | No token: unknown session, not arrived, or no unissued visit left |
| `POST /_payload` | `422` | Invalid payload (results do not match the configured agents, bad ids, etc.) |
| `POST /_payload` | `413` | Request body too large |
| `GET /_web` | `404` | Missing `session_id`/`run_id`, unknown session, or a session that is already reported or timed out |
| `POST /score` | `401` | Missing or invalid `X-API-Key` |
| `POST /score` | `422` | Invalid miner output (file names, duplicates, too many lines, too many bytes) |
| `POST /score` | `413` | Request body too large |
| `POST /score` | `500` | Scoring failed internally |

## Limits on miner files

- Exactly one file per configured agent, named `<agent_name>.js`.
- At most 500 lines per file.
- At most 64 KiB per file (`MAX_FILE_BYTES`).
- At most 4 MiB per request body (`MAX_REQUEST_BYTES`).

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
    "failed": 3,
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

The report token fields are never included in `/result`.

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
| `detected_agents` | Names of every detector that fired in the payload. Empty until a payload is recorded |
| `collided` | Agent: more than one detector fired |
| `outcome` | `found`, `failed`, or `null` while the run is in progress (see Session states) |

Before the run is scored, `outcome` is `null` for sessions still in progress.
`summary` is empty until scoring completes.
