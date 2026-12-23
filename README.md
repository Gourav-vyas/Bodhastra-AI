# Bodhastra AI

Bodhastra AI is a local text chat app built with React, FastAPI and Ollama. Its default general chat model is `bodhastra:4b`, a local configuration of [Qwen3 4B](https://ollama.com/library/qwen3:4b) from Alibaba’s Qwen team. Chat requires no API key.

## What you can do

- Ask follow-up questions, search chat titles and switch between conversations.
- Read Markdown replies with syntax highlighting and copy an answer or a code block.
- Stop generation, regenerate the latest reply or enable **Deep Thinking** for a longer reasoning budget.

**Auto** routes conversations to Bodhastra, programming to Qwen Coder and math or logic to DeepSeek. Use the top-right menu to select an installed chat model manually. See the [Phase 6 guide](PHASE6.md) for the routing rules, checks and memory settings.

The attachment button displays a filename locally. Neither the filename nor the file contents go to the API. Paste text into the message to discuss it. The app cannot browse, execute code or analyze files.

## Architecture and privacy

```text
Browser · React + Vite (localhost:5173)
    │  POST /api/chat/stream with conversation history
    ▼
FastAPI (localhost:8000)
    │  POST /api/chat with a system prompt and recent messages
    ▼
Ollama (localhost:11434) → Bodhastra, Qwen Coder or DeepSeek
```

The [frontend](src/chatApi.js) sends completed turns and the latest question. The [backend](backend/services/ollama_service.py) limits context, calls Ollama and [filters the response](backend/services/answers.py) before streaming text back as newline-delimited JSON. Stopped and failed turns stay out of later requests.

Chats and settings live in the current tab. Reloading clears them. The backend has no conversation database or user authentication. Keep all three services on loopback and use a local model. Changing `VITE_API_URL` changes where the browser sends your conversations. Treat generated links and code as untrusted.

## Prerequisites

- [Python](https://www.python.org/downloads/) 3.11 or newer with pip and venv
- [Node.js](https://nodejs.org/) 24 with npm (recommended)
- [Ollama](https://ollama.com/download) with support for thinking, structured outputs and the supplied template
- A modern browser and enough disk space and memory for the 4B model

The Windows setup was checked with Python 3.13.14, Node.js 24 and Ollama 0.40.25. Initial package and model downloads require internet access. The repository contains the model configuration. Ollama stores the weights separately.

## Quick start on Windows

Open PowerShell in the project root, the folder containing `package.json`. Use that folder for each terminal. The defaults work without environment files.

### 1. Check the local models

With Ollama running, use `ollama list` or `(Invoke-RestMethod http://localhost:11434/api/tags).models.name`. The app detects completed tags automatically. Leave ongoing downloads running. The existing [Modelfile](Modelfile.bodhastra) defines the Bodhastra template and parameters.

### 2. Install and start the API

Create the virtual environment and install requirements on first use. Run the last command each time you start the API. These commands work without activating the environment.

```powershell
python -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

If needed, replace `python` in the first command with `py -3.13`. Open [health](http://127.0.0.1:8000/api/health) and check that both `ollama_connected` and `model_available` are `true`. The [interactive API docs](http://127.0.0.1:8000/docs) describe the request and response schemas.

### 3. Start the frontend

In a second PowerShell terminal, install the locked packages on first use and start Vite.

```powershell
npm.cmd ci --no-audit
npm.cmd run dev -- --port 5173 --strictPort
```

Open [Bodhastra AI](http://localhost:5173) and try “Explain gravity in one sentence.” Press **Enter** to send or **Shift+Enter** for a new line. Change the send shortcut in **Settings**. Use **Ctrl+K** to start a new chat. The square button stops generation. Regenerate replaces the latest reply using the currently selected thinking mode.

Stop foreground servers with **Ctrl+C**.

## Configuration

The defaults work without environment files. To override them, copy [backend/.env.example](backend/.env.example) to `backend/.env` and [.env.example](.env.example) to `.env.local` if those files do not already exist. Restart the relevant server after editing. Only public values belong in Vite variables.

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_API_URL` | `http://localhost:8000` | Backend origin without the `/api` suffix |
| `OLLAMA_URL` | `http://localhost:11434` | Loopback Ollama origin |
| `OLLAMA_MODEL` | `bodhastra:4b` | Default general chat tag. Keep the supplied tag for the custom template |
| `CORS_ORIGINS` | localhost and 127.0.0.1 on port 5173 | JSON list of allowed browser origins |
| `CONNECT_TIMEOUT` / `REQUEST_TIMEOUT` | 5 / 180 seconds | Connection and generation timeouts |
| `KEEP_ALIVE` | `10m` | Keep the model warm after use |
| `NUM_CTX` / `MAX_MESSAGES` | 4096 / 32 | Context window in tokens and history ceiling in messages |
| `NUM_PREDICT` / `DEEP_NUM_PREDICT` | 1536 / 2048 | Generation token limits, including thinking |
| `TEMPERATURE` / `DEEP_TEMPERATURE` | 0.4 / 0.6 | Sampling temperature by mode |
| `TOP_K` / `TOP_P` / `REPEAT_PENALTY` | 20 / 0.95 / 1.05 | Sampling controls |

The backend keeps recent turns, reserves response space and uses a conservative UTF-8 byte budget to avoid downloading a tokenizer. Long conversations can lose older context before the message ceiling, particularly in scripts with multibyte characters. The chat displays a note when the server omits messages. A single oversized question returns an error. Increase the context only if the machine has enough memory.

## API

All routes use the local backend origin. The API is intended for a single local user. Keep the server bound to loopback.

| Method and path | Result |
| --- | --- |
| `GET /api/health` | `backend`, `ollama_connected`, `active_model`, `model_available` and optional diagnostic `detail`. A reachable backend returns HTTP 200 even if Ollama is down. |
| `GET /api/models` | `active_model` and installed names in `models`, plus `registry` with role, tag, thinking mode and availability. |
| `POST /api/chat` | One JSON object with `model`, `message.role`, `message.content` and `metrics`. |
| `POST /api/chat/stream` | Newline-delimited JSON over a streaming HTTP response. Close the request to cancel generation. |

Both POST routes accept the same JSON body. Supply up to 256 ordered messages, ending with a user message. The backend supplies the system instruction. Only `user` and `assistant` messages are accepted. Use `model` with `"auto"` (default) or an exact chat tag. `previous_model` is an optional follow-up hint. `think` controls Bodhastra and defaults to false.

```json
{
  "messages": [
    {"role": "user", "content": "My project is called River."},
    {"role": "assistant", "content": "Understood."},
    {"role": "user", "content": "What is my project called?"}
  ],
  "model": "auto",
  "think": false
}
```

Try a request in PowerShell.

```powershell
$body = @{messages = @(@{role = 'user'; content = 'Explain gravity in one sentence.'}); think = $false} | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/chat -ContentType 'application/json' -Body ([Text.Encoding]::UTF8.GetBytes($body))
```

In streaming mode append `content` from each `delta` event. With `progress: true`, handle optional `queued` and `route` events. A fallback can issue a second route. The `done` event includes `model`, `fallback_from`, `think` and `metrics`. The non-streamed response includes `model` and `fallback_from` alongside the final message. A terminal `error` event contains `detail` and `status` because HTTP headers may already have been sent. Clients must buffer incomplete lines between reads. Use an AbortController to stop a browser request.

Metrics include backend elapsed time, time to first final text and Ollama token generation time in milliseconds (`elapsed_ms`, `first_text_ms`, `generation_ms`), plus `output_tokens`, `dropped_messages` and `finish_reason`. Generation time includes reasoning or format tokens. Cold starts can add loading time.

Bodhastra's normal mode uses a constrained JSON answer. The GUI sets `include_thinking: true` to display separate `thinking` events in a collapsed section. Non-streamed requests with this flag receive a separate `thinking` field. Legacy clients receive final text only. The parser filters inline tags across chunks and rejects ambiguous implicit thinking without an answer boundary. Review generated code and factual claims before relying on them.

If generation reaches the output limit, the API keeps any decoded answer text and reports `finish_reason` as `length`. The chat marks the answer as truncated. A long answer may fall outside the next request's context window. Include the last few lines when asking the assistant to continue, or request a smaller section at a time. If there is no visible answer yet, the API returns an error.

## Testing and troubleshooting

Run the offline API and frontend tests and build the frontend from the project root.

```powershell
.\backend\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v
node --test tests/chatApi.test.mjs
npm.cmd run build
```

For a live check, start Ollama and the API first. The following command uses the configured local model for seven requests. It checks model availability, multi-turn recall, identity, Hindi, Hinglish and both thinking modes. Timings vary with hardware and whether the model is warm. The language checks verify specific words and script, so review factual accuracy separately.

```powershell
.\backend\.venv\Scripts\python.exe -m backend.tests.live_smoke
```

- **Backend unreachable** — Check `/api/health`, the API port, `VITE_API_URL` and the exact browser origin in `CORS_ORIGINS`. Restart Vite after changing its environment.
- **Ollama unavailable or model missing** — Check `/api/tags` on port 11434. Verify the active tag and port. Wait for a pending download or select an installed model. Health checks list models without generating text.
- **Model load failure** — Free GPU memory or reduce `NUM_CTX` and the output limits together. Keep each output limit more than 1024 tokens below the context size.
- **Generation interrupted** — Check the Ollama process. Retry with a shorter request or disable Deep Thinking. Increase `REQUEST_TIMEOUT` for slow machines. Increase the output limit for long answers if memory permits.
- **Request rejected** — HTTP 422 indicates a malformed request. HTTP 413 indicates excessive input. Upstream errors use 502, 503 or 504, or the equivalent terminal stream event.

## Licensing

No project-wide license has been selected for the original Bodhastra AI code. Third-party materials retain their own terms. See [third-party notices](THIRD_PARTY_NOTICES.md) for the font, icons, dependencies and Qwen template.
