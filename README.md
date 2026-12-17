# Agent Detection Challenge

Agent Detection Challenge is a RedTeam Subnet evaluation service. A miner submits detector files (one per configured agent). The service opens a detection page, has each configured agent and two human sessions visit it, collects the detector results, and returns a score. For the full picture, read [How the challenge works](docs/challenge-overview.md).

## Components

The default Compose stack (`compose.yml`) starts one service:

| Component       | Role                                                                                                                                                                                                                                                   |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `challenge-api` | Public challenge API: accepts miner `commit_files`, serves the detection page at `/_web`, collects detector payloads at `/_payload`, runs the scoring session, and returns the score. Exposes the page over Tailscale Funnel when `TS_AUTHKEY` is set. |

External dependencies (not started by this Compose file):

| Dependency                              | Role                                                                                                                                                      |
| --------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Agent service (`rest-agent-automation`) | Drives the configured agents (CLI, browser, and API agents) toward the detection page. Set with `AGD_CHALLENGE_AGENT_BASE` and `AGD_CHALLENGE_AGENT_KEY`. |

## Quick start

Prerequisites: Docker Engine and Docker Compose. Python 3.10+ is needed only for local development.

```sh
git clone https://github.com/RedTeamSubnet/ag_detection_challenge.git
cd ag_detection_challenge
cp .env.example .env
./compose.sh validate
./compose.sh start -l
```

Equivalent Compose commands:

```sh
docker compose config
docker compose up -d --remove-orphans --force-recreate
docker compose logs -f -n 100
```

The default public API port is `10001`.

```sh
curl -s http://localhost:10001/health | jq
curl -s http://localhost:10001/openapi.json | jq
```

- Swagger UI: <http://localhost:10001/docs>
- ReDoc: <http://localhost:10001/redoc>
- OpenAPI JSON: <http://localhost:10001/openapi.json>

Stop the stack when finished:

```sh
./compose.sh stop
# or: docker compose down --remove-orphans
```

## Configuration

Copy `.env.example` before changing values. Keep secrets and deployment-specific values outside version control.

| Variable                     | Default                       | Purpose                                                                                                        |
| ---------------------------- | ----------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `AGD_CHALLENGE_API_PORT`     | `10001`                       | Public challenge API port.                                                                                     |
| `AGD_CHALLENGE_API_KEY`      | required                      | API key for `POST /score`. At least 32 characters; placeholder values are rejected and startup fails if unset. |
| `AGD_CHALLENGE_AGENT_KEY`    | required                      | Key for the agent service. At least 32 characters; must match the agent service key.                           |
| `AGD_CHALLENGE_API_LOGS_DIR` | `/var/log/rest-agd-challenge` | Log directory inside the container.                                                                            |
| `AGD_CHALLENGE_API_DATA_DIR` | `/var/lib/rest-agd-challenge` | Data directory inside the container.                                                                           |
| `TS_AUTHKEY`                 | empty                         | Tailscale auth key; needed only on first start.                                                                |
| `TS_HOSTNAME`                | `agd-challenge`               | Tailscale hostname.                                                                                            |

The configured agents, their endpoint paths, the agent service base URL, the web base URL, and timing (`wait_sec`, `next_sec`, `request_sec`) are defined in `src/ag_detection/challenge/api/configs/challenge.yml`. Detector files are named `<agent_name>.js`; the configured agents are `claude-code`, `codex`, `muse`, `cursor`, `comet`, `hark`, `aside-prompt`, `aside-open`, `claude-duet`, `grok`, `manus`, `gemini`, and `browserbase`, plus two human sessions.

## Miner evaluation workflow

1. The miner writes one detector file, `<agent_name>.js`, for each configured agent.
2. The miner sends the files to `POST /score` as `commit_files`, with the `X-API-Key` header.
3. The service writes the detector files and creates one session per configured agent plus two human sessions. It shuffles the sessions and visits them one at a time. Each session opens `/_web?session_id=...&run_id=...`, which records the arrival.
4. The detection page runs the detectors and posts the results to `POST /_payload`, which records the report.
5. `POST /score` returns the final score as a float once the run is scored.

The latest run can be read at any time with `GET /result`:

```sh
curl -s http://localhost:10001/result | jq
```

Use Swagger (`/docs`) or `/openapi.json` for exact request and response schemas. They are versioned with the running API, so do not hand-copy payload shapes.

Scoring session states, outcomes, and the `/result` fields are documented in [docs/feedback.md](docs/feedback.md).

### Score API authentication

`POST /score` requires `X-API-Key`. `POST /_payload` requires the one-time `X-Report-Token`, which the detection page fetches once from `GET /_web/token`; the API key is never sent to the detection page. `GET /result`, `GET /_web`, health, and documentation endpoints remain unauthenticated. Set a strong value in `AGD_CHALLENGE_API_KEY` before starting the service and distribute it only to authorized score clients.

```sh
curl -sS -X POST http://localhost:10001/score \
  -H "X-API-Key: $AGD_CHALLENGE_API_KEY" \
  -H 'Content-Type: application/json' \
  --data @score-payload.json | jq
```

`score-payload.json` contains `{"commit_files": [...]}`, with one `{"file_name": "<agent_name>.js", "content": "..."}` entry per configured agent.

The API returns `401` for a missing or invalid key. Keys must be 32–128 characters and contain only letters, digits, and hyphens. Keep the key in an environment variable or secret manager; never put it in a committed payload, URL, or shell history.

### Scoring

Scoring is computed from the agent sessions and the two human sessions:

- Each agent session passes (`found`) only if its own detector fired and no other detector fired.
- Both human sessions must pass. A human session fails if any detector fires.
- A session that does not report (timed out, never visited, or no payload) counts as `failed`.
- If either human session fails, the score is `0.0`.
- Otherwise the score is `found / total agent sessions`, rounded to 4 decimals.

If the run errors, the score is `0.0`.

## Operations and troubleshooting

- A session that never arrives or never reports is `failed`. A late or repeated `/_payload` returns `401` (token expired or already used).
- Validate configuration before rollout with `./compose.sh validate`, and check service readiness with `/health`.
- Check the service logs with `./compose.sh logs -f` when diagnosing a failed run. Logs are written under `volumes/storage/rest-agd-challenge/logs`.
- Miner submissions are untrusted code. Run the stack on a controlled host and keep the score API key out of version control.

## Documentation

| Document | Read it for |
| --- | --- |
| [How the challenge works](docs/challenge-overview.md) | What a miner submits, the run flow, the agents, and detector rules. Start here. |
| [Scoring feedback and payload format](docs/feedback.md) | Session states, `GET /result` fields, `POST /_payload` format, scoring formula, and limits. |
| [Report token flow](docs/token-flow.html) | How the one-time `X-Report-Token` is issued and spent. |
| [Miner commit example](examples/miner_commit/README.md) | Running the sample miner API, and the file rules checked by its ESLint config. |

## Development and references

```sh
pip install -e .[dev]
pre-commit install
```
