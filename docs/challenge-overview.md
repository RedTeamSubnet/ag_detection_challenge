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

- The file set must match the configured agents exactly. Missing, extra, or duplicate names are rejected with `422`.

## 3. Hard rules for detectors

1. **No network fetch or pull.** Do not use `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `navigator.sendBeacon`, image or script pings, or any other request that retrieves data from a server to decide the result. Detection must come from the browser feature itself: what the page can observe about its own environment (for example, DOM, browser APIs, navigator and window properties, storage, rendering, and input or event behaviour).
2. **Use browser features, not external data.** Do not call the scoring service, the agent service, or any third-party API from a detector.
3. **Be deterministic and quick.** The detector runs during a short session window. Do not rely on timers longer than the session allows, and do not keep state between sessions.
4. **Return a boolean.** `detected` is `true` only if the detector's own agent was identified. Anything else is `false`.
5. **No cheating on identity.** Do not hard-code the run, session, or other agents' identifiers, and do not read the scoring payload.

## 4. Run flow

1. `POST /score` with the detector files. The service writes them to the detections directory.
2. The service builds one session per agent listed in `challenge.yml` and two human sessions. It shuffles them.
3. For each session, in order:
   - The service asks the matching agent (or opens the browser for a human) to visit `/_web?session_id=...&run_id=...`.
   - The service waits for the arrival. If none comes within the wait window, the session is `timed_out`.
   - The detection page runs the detectors and posts the results to `POST /_payload`.
   - The service waits a short pause before the next session.
4. The run is scored and `POST /score` returns the final score. Use `GET /result` to see the per-session outcome.

A human session that reports any detector firing fails the whole run, so a detector that fires for humans costs everything.

## 5. The agents

The table lists every configured agent, the way the service reaches it, and what it is. Agents are grouped by how they run. Use this to design your detector: each group leaves different traces in the browser.

### 5.1 Desktop CLI agents (run through a local command)

| Agent | Reached by | How it visits the page |
| --- | --- | --- |
| `claude-code` | `agent-cli/claude-code/run` | Claude Code CLI is started with a prompt to open the URL in a browser. |
| `cursor` | `agent-cli/cursor/run` | Cursor CLI is started with a prompt to open the URL in a browser. |

These agents drive a real browser through their own tooling. Their browser activity can differ from a human's in timing, input events, and automation flags.

### 5.2 Desktop app agents (macOS, controlled through AppleScript)

| Agent | Reached by | How it visits the page |
| --- | --- | --- |
| `muse` | `agent-browser/muse/visit` | Muse.app is brought to the front, receives the visit prompt for the URL, then is quit after the timeout. |
| `codex` | `agent-browser/codex/visit` | The ChatGPT/Codex app receives a visit request, the session waits, then the app is quit. |
| `gemini` | `agent-browser/gemini/visit` | The Gemini app composer receives `visit <url>` and Enter is pressed. |
| `claude-duet` | `agent-browser/aibo/visit` | The Claude Duet chat composer receives `visit <url>` and Enter is pressed. |
| `hark` | `agent-browser/hark/open` | The Hark chat window receives `open <url>`, then Hark is quit after the timeout. |

These agents are native apps. The page is opened from inside the app, so the browser context, referrer, and user-agent can differ from a normal browser tab.

### 5.3 Privacy and agent browsers

| Agent | Reached by | How it visits the page |
| --- | --- | --- |
| `comet` | `agent-browser/comet/once` | A fresh Comet browser is started with an empty profile, opens the URL, then closes all tabs and quits. |
| `aside-open` | `agent-browser/aside/open` | The Aside browser opens the URL directly, then quits. |
| `aside-prompt` | `agent-browser/aside/prompt` | The Aside agent is given a prompt to open the URL, then Aside quits. |

Each browser run starts clean, so state from earlier sessions should not be relied on.

### 5.4 Cloud and API agents

| Agent | Reached by | How it visits the page |
| --- | --- | --- |
| `browserbase` | `agent-api/browserbase/visit` | A new Browserbase cloud browser session is created, the page is loaded with a remote browser over CDP, kept open, then closed. |
| `grok` | `agent-api/grok/run` | The Grok API is sent a prompt that asks it to visit the URL. |
| `manus` | `agent-api/manus/run` | The Manus agent API is sent a prompt that asks it to visit the URL. |

Cloud browsers run in a data centre, not on the agent owner's machine. Their IP, fingerprint, and headless behaviour differ from a local browser. API agents may not render the page at all, so the detector has to handle a page that is only partly loaded.

### 5.5 Human sessions

Two sessions per run open a browser for a human at `/browsers/once` (with the page left open). Both must pass: no detector may fire. Human sessions are the main check against detectors that fire on ordinary browsing.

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
