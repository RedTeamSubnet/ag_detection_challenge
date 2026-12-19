# Agent Detection Challenge: how it works

This page describes the challenge as it runs today: what a miner submits, how the run is performed, which agents visit the detection page, and what rules a detector must follow. For the API payloads, session states, and scoring formula, see [feedback.md](feedback.md).

## 1. Goal

Your detector must answer one question on the detection page: **was this page visited by agent X?**

Each configured agent has a detector file. When an agent session visits the page, the detector for that agent should fire. When any other agent (or a human) visits, it should not. A detector that is too loose (fires for everyone) or too narrow (misses its own agent) loses points.

Your script has to work across very different setups, because the agents run in different environments: a desktop CLI, a desktop app, a privacy browser, a cloud browser, or a remote API agent. Do not build a detector that only works for one setup.

## 2. What you submit

- One file per configured agent: `<agent_name>.js`.
- Files are sent to `POST /score` as `commit_files`, each as `{"file_name": "<agent_name>.js", "content": "..."}`.
- Each file must define a function named `detect_<agent_name>` (with `-` replaced by `_`) that returns `true` or `false`, and expose it on `window`. Example:

```js
function detect_claude_code() {
  // return true if this page was reached by Claude Code
  return false;
}

if (typeof window !== 'undefined') window.detect_claude_code = detect_claude_code;
```

- The file set must match the configured agents exactly. Missing, extra, or duplicate names are rejected with `422`. The current production set is 12 files: `claude-code.js`, `codex.js`, `muse.js`, `comet.js`, `hark.js`, `aside-prompt.js`, `aside-open.js`, `claude-duet.js`, `grok.js`, `manus.js`, `gemini.js`, `browserbase.js`. See section 5.1.

## 3. Hard rules for detectors

1. **No network fetch or pull.** Do not use `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `navigator.sendBeacon`, image or script pings, or any other request that retrieves data from a server to decide the result. Detection must come from the browser feature itself: what the page can observe about its own environment (for example, DOM, browser APIs, navigator and window properties, storage, rendering, and input or event behaviour).
2. **Use browser features, not external data.** Do not call the scoring service, the agent service, or any third-party API from a detector.
3. **Be deterministic and quick.** The detector runs during a short session window. Do not rely on timers longer than the session allows, and do not keep state between sessions.
4. **Return a boolean.** `detected` is `true` only if the detector's own agent was identified. Anything else is `false`.
5. **No cheating on identity.** Do not hard-code the run, session, or other agents' identifiers, and do not read the scoring payload.

## 4. Run flow

Three services take part: the **challenge API** (this repo, `src/ag_detection/challenge`) scores the run; the **agent service** (`src/modules/rest-agent-automation`) receives the visit requests and drives each agent; the **detection page** (`/_web`, served by the challenge API and exposed through Tailscale Funnel) runs the detectors.

1. `POST /score` with the detector files. The challenge API writes them to the detections directory.
2. The challenge API builds one session per entry in `challenge.yml` `agents` plus **two** human sessions (`HUMAN_SESSION_COUNT = 2`), and shuffles them.
3. For each session, in order:
   - The challenge API calls the agent service endpoint for that session (`agent_base` + `path`, with the body's `{startup_url}` replaced by `/_web?session_id=...&run_id=...`). Human sessions call `/browsers/once` on the challenge API itself.
   - The agent service asks the agent to open that URL (or opens the browser, for a human).
   - The challenge API waits `wait_sec` (default 10 s) for the arrival at `/_web`. If none comes, the session moves on and may still arrive later.
   - On arrival, the detection page runs the detectors and posts the results to `POST /_payload`. The challenge API waits up to `request_sec` (default 60 s) for that report.
   - The run pauses `next_sec` (default 5 s) before the next session.
4. Stragglers get one more `request_sec` window to arrive and one more to report. Anything not reported is `failed`.
5. The run is scored and `POST /score` returns the final score. Use `GET /result` to see the per-session outcome.

Each arrival is counted as a visit, up to `max_visits` (default 3) per session. The report token is one-time and tied to the latest visit.

A human session that reports any detector firing fails the whole run, and the run stops early, so a detector that fires for humans costs everything.

## 5. The agents

The agent service exposes many agents, grouped by how they run. Each group leaves different traces in the browser. Only the agents listed in `challenge.yml` take part in a run; the others are catalogued here for reference.

### 5.1 Enabled agents (production run)

All agents below are enabled in `src/ag_detection/challenge/api/configs/challenge.yml`. Each one needs a detector file named after its `name`. Together with the two human sessions, a run has 14 sessions.

| Agent (detector name) | Endpoint on agent service | Body sent | What it does |
| --- | --- | --- | --- |
| `claude-code` | `/agent-browser/claude-app/visit` | `timed_close_sec: 60` | Opens Claude.app, waits for the composer, pastes a visit prompt for the URL, waits, then quits the app. |
| `codex` | `/agent-browser/codex/visit` | `timed_close_sec: 60` | Sends a visit request to the Codex app, waits, then quits the app. |
| `muse` | `/agent-browser/muse/visit` | `timed_close_sec: 60` | Brings Muse.app to the front, sends the visit prompt, then quits the app after the timeout. |
| `comet` | `/agent-browser/comet/once` | `timed_close_sec: 30` | Starts a fresh Comet browser, opens the URL, then closes all tabs and quits. |
| `hark` | `/agent-browser/hark/open` | `timed_close_sec: 45` | Sends `open <url>` to the Hark chat window, then closes the Hark window (Hark keeps running). |
| `aside-prompt` | `/agent-browser/aside/prompt` | `timeout_sec: 30` | Asks Aside's agent with a prompt to open the page, then quits Aside. |
| `aside-open` | `/agent-browser/aside/open` | `timed_close_sec: 30` | Opens the page directly in Aside Browser, waits, then quits Aside. |
| `claude-duet` | `/agent-browser/aibo/visit` | none | Sends `visit <url>` to the Claude Duet chat composer and presses Enter. |
| `grok` | `/agent-browser/grok-app/visit` | `timed_close_sec: 30` | Opens Grok Bot, pastes the visit prompt, waits, then quits the app. |
| `manus` | `/agent-api/manus/run` | none | Sends a prompt to the Manus Agent API. |
| `gemini` | `/agent-browser/gemini/visit` | none | Sends `visit <url>` to the Gemini app composer and presses Enter. |
| `browserbase` | `/agent-api/browserbase/visit` | `timed_close_sec: 30` | Creates a Browserbase cloud browser session, loads the URL, keeps it open, then closes it. |

Note that the detector name `claude-code` does not match the Claude Code CLI (`/agent-cli/claude-code/run`). The enabled entry drives the **Claude.app** desktop app. Name and path together identify the agent, so keep them consistent when you add or change entries.

`aside-prompt` is configured with `timeout_sec`, while the other timed entries use `timed_close_sec`. Confirm the endpoint honours that key, or align the config.

### 5.2 Desktop app agents (`/agent-browser/...`, macOS, controlled through AppleScript)

| Agent | Endpoint | How it visits the page |
| --- | --- | --- |
| Claude.app (`claude-code`) | `/agent-browser/claude-app/visit` | Opens Claude.app, waits for its composer, pastes the visit prompt, waits, then quits the app. |
| Codex app (`codex`) | `/agent-browser/codex/visit` | Sends a visit request to the Codex app, waits `timed_close_sec`, then quits the app. |
| Muse.app (`muse`) | `/agent-browser/muse/visit` | Brings Muse.app to the front, sends the visit prompt, then quits the app after the timeout. |
| Claude Duet (`claude-duet`) | `/agent-browser/aibo/visit` | Sends `visit <url>` to the Claude Duet chat composer and presses Enter. |
| Gemini app (`gemini`) | `/agent-browser/gemini/visit` | Sends `visit <url>` to the Gemini app composer and presses Enter. |
| Grok Bot (`grok`) | `/agent-browser/grok-app/visit` | Opens Grok Bot, waits for its composer, pastes the visit prompt, waits, then quits the app. |
| Hark (`hark`) | `/agent-browser/hark/open` | Sends `open <url>` to the Hark chat window, then closes the Hark window after the timeout (Hark keeps running). |

These are native apps. The page is opened from inside the app, so the browser context, referrer, and user-agent can differ from a normal browser tab.

### 5.3 Privacy and agent browsers (`/agent-browser/...`)

| Agent | Endpoint | How it visits the page |
| --- | --- | --- |
| Comet (`comet`) | `/agent-browser/comet/once` | Starts a fresh Comet browser, opens the URL, then closes all tabs and quits after the timeout. |
| Aside, open URL (`aside-open`) | `/agent-browser/aside/open` | Opens the page directly in Aside Browser, waits, then quits Aside. |
| Aside, prompt (`aside-prompt`) | `/agent-browser/aside/prompt` | Asks Aside's agent with a prompt to open the page, then quits Aside. |

Each browser run starts clean, so state from earlier sessions should not be relied on.

### 5.4 Cloud and API agents (`/agent-api/...`)

| Agent | Endpoint | How it visits the page |
| --- | --- | --- |
| Browserbase (`browserbase`) | `/agent-api/browserbase/visit` | Creates a Browserbase cloud browser session, loads the URL with a real browser, keeps it open for `timed_close_sec`, then closes the session. |
| Manus (`manus`) | `/agent-api/manus/run` | Sends a prompt to the Manus Agent API. |

Available but not enabled: ChatGPT Agent (`/agent-api/chatgpt/run`) and Gemini with Google Search grounding (`/agent-api/gemini/search`).

Cloud browsers run in a data centre, not on the agent owner's machine. Their IP, fingerprint, and headless behaviour differ from a local browser. API agents may not render the page at all, so the detector has to handle a page that is only partly loaded, or not loaded.

### 5.5 Human sessions

Two sessions per run call `/browsers/once` on the challenge API, which opens a browser for a human at the detection page with `timed_close_sec: 10` and `wait_close: false` (the tab is closed in the background). Both must pass: no detector may fire. Human sessions are the main check against detectors that fire on ordinary browsing.

## 6. Setup variety you should expect

The agents above are not the only variables. Plan for all of these:

- **Built-in browsers:** standard, privacy, and agent browsers on macOS, with fresh or reused profiles.
- **Desktop apps:** native chat apps that open a web page in an embedded or external view.
- **Cloud browsers:** remote Chromium over CDP, with different viewport, fonts, timezone, and automation flags.
- **Headless and automated sessions:** browsers controlled by a script or an API.
- **Remote API agents:** the browser may be driven from a server, so the page may load without a normal user session.
- **Human browsing:** normal browsers, tabs, extensions, and user input.

A detector that only works in one of these setups will fail in the others. Test your detector against as many of these as you can.

## 7. Scoring summary

- Each agent session passes only if its own detector fires and no other detector fires.
- Both human sessions must pass, or the score is `0.0`.
- A session that does not report counts as `failed`.
- Otherwise the score is `found / total agent sessions`, rounded to 4 decimals.

Full details: [feedback.md](feedback.md#scoring-rule).

## 8. Practical checklist before you submit

- [ ] One `<agent_name>.js` for every configured agent, with the exact names.
- [ ] Each file defines `detect_<agent_name>` and exposes it on `window`.
- [ ] No `fetch`, XHR, WebSocket, beacon, or pings used to decide the result.
- [ ] Tested in at least one built-in browser, one desktop app setup, and one cloud or headless browser.
- [ ] Checked that the detector stays `false` in a plain human browsing session.
- [ ] Returns a boolean in every path, including errors.
