# Miner Commit - Agent Detection Challenge

This is a miner commit API example for Agent Detection Challenge. The `/solve` endpoint returns the detector files in `detections/` as JSON.

## ✨ Features

- `/solve` endpoint: reads every `detections/*.js` file and returns them as `commit_files`
- Validation of each file against the `MinerOutput` schema rules
- Health check endpoint
- FastAPI
- Web service

---

## 🛠 Installation

### 1. 🚧 Prerequisites

- Install **Python (>= v3.10)** and **pip (>= 23)**:
    - **[RECOMMENDED] [Miniconda (v3)](https://www.anaconda.com/docs/getting-started/miniconda/install)**
    - *[arm64/aarch64] [Miniforge (v3)](https://github.com/conda-forge/miniforge)*
    - *[Python virtual environment] [venv](https://docs.python.org/3/library/venv.html)*

[OPTIONAL] For **DEVELOPMENT** environment:

- Install [**git**](https://git-scm.com/downloads)
- Setup an [**SSH key**](https://docs.github.com/en/github/authenticating-to-github/connecting-to-github-with-ssh)

### 2. 📦 Install dependencies

```sh
pip install -r ./requirements.txt
```

### 3. 🏁 Start the server

```sh
cd src
uvicorn app:app --host="0.0.0.0" --port=10002 --no-access-log --no-server-header --proxy-headers --forwarded-allow-ips="*"

# For DEVELOPMENT:
uvicorn app:app --host="0.0.0.0" --port=10002 --no-access-log --no-server-header --proxy-headers --forwarded-allow-ips="*" --reload
```

By default the server reads detections from `<miner_commit>/detections`. To use another folder, set `DETECTIONS_DIR`:

```sh
DETECTIONS_DIR=/path/to/detections uvicorn app:app --port=10002
```

### 4. ✅ Check server is running

Check with CLI (curl):

```sh
# Send a health request with 'curl' to API server:
curl -s http://localhost:10002/health
```

Check with web browser:

- Health check: <http://localhost:10002/health>
- Swagger: <http://localhost:10002/docs>
- Redoc: <http://localhost:10002/redoc>
- OpenAPI JSON: <http://localhost:10002/openapi.json>

---

## 📋 Submission Requirements

Your submission is the set of detector files in `detections/`. `/solve` reads them and returns them as `commit_files`. It is evaluated only if every file meets the rules below.

### 1. 📁 File names

- Only files ending in `.js` in the top level of `detections/` are read. Subfolders are ignored.
- Each file name must match `^[a-z0-9-]+\.js$`: lowercase letters, digits and `-`, then `.js`.
- Name length is 4 to 80 characters.
- Each file is named `<agent_name>.js`, for example `claude-code.js`.
- No duplicate names.

### 2. 📄 File content

- Content is read as UTF-8 and stripped of leading and trailing whitespace.
- Content must be at least **2** characters.
- Each file has at most **500** lines.
- Each file is at most **64 KB** (65536 bytes).
- Content must not contain `</script` or `<!--`, in any letter case.
- Each file defines `detect_<agent_name>()` on `window`.

### 3. 🧹 ESLint must pass for every file

Each file must pass ESLint with the provided `eslint.config-1.mjs`. The check runs on every file separately, so lint each file on its own command. A problem in any one file fails the submission.

The config requires `eslint`, `@eslint/js`, and `globals`:

```sh
npm install --save-dev eslint @eslint/js globals
```

Lint one file at a time:

```sh
npx eslint -c eslint.config-1.mjs detections/claude-code.js
npx eslint -c eslint.config-1.mjs detections/cursor.js
# ...repeat for every file in detections/
```

The config sets these rules:

- Recommended `@eslint/js` rules, with browser globals.
- `max-len`: 100 characters per line (URLs are ignored).
- `indent`: 2 spaces, with `SwitchCase: 1`.
- `semi`: semicolons required.
- `quotes`: double quotes, except where a single quote avoids escaping.
- `no-trailing-spaces`, `eol-last`: no trailing spaces, and a newline at end of file.
- `object-curly-spacing`: spaces inside `{ }`.
- `array-bracket-spacing`: no spaces inside `[ ]`.
- `space-before-blocks`, `keyword-spacing`, `arrow-spacing`, `comma-spacing`: standard spacing.
- `arrow-parens`: parentheses around arrow function parameters.
- `comma-dangle`: trailing commas in multi-line literals.

`noInlineConfig` is enabled, so `// eslint-disable` comments are ignored and do not suppress errors.

### 4. 🧾 Response format

`POST /solve` returns:

```json
{
  "commit_files": [
    { "file_name": "claude-code.js", "content": "function detect_claude_code() { return false; }" }
  ]
}
```

If any file breaks the rules above, `/solve` returns HTTP 500 with the reason in `detail`.

### 5. 🔍 Validate before submission

```sh
# Confirm the detections are valid and the response contains your files:
curl -s -X POST http://localhost:10002/solve -H "Content-Type: application/json" -d '{}' | jq '.commit_files[].file_name'
```

The platform also checks that the file set matches the agents configured for the challenge. Local validation does not run that check, because the agent list lives in the challenge config and not in this example.

---

## 🏗️ Build Docker Image

The Dockerfile copies `src/` and `detections/` into the image, and sets `DETECTIONS_DIR=/app/detections`. To build the docker image, run the following command:

```sh
docker build -t myhub/rest-agd-commit:0.0.1 .

# For MacOS (Apple Silicon) to build AMD64:
DOCKER_BUILDKIT=1 docker build --platform linux/amd64 -t myhub/rest-agd-commit:0.0.1 .
```
