# AI Software Factory - Phase 2 with DeepSeek API Layer

The AI Software Factory is a modular, structured workspace orchestrating AI-driven software development workflows. Phase 2 introduces a generic provider LLM Client layer, prompt composition utilities, code block extraction, SQLite token usage logging, and an execution dashboard allowing direct command-line task execution.

---

## Workspace Directory Layout

```text
AI-FACTORY/
│
├── config/              # Configuration files (settings.json with provider parameters)
├── database/            # SQLite database files and connections (factory.db, db_init.py)
├── generated_code/      # Output directories for generated code, structured by task ID
├── logs/                # Log output directory (factory.log, task.log, error.log)
├── projects/            # Project definition JSON templates
├── prompts/             # Text files defining prompt templates (system_prompt.txt)
├── responses/           # Raw LLM markdown responses stored by task ID
├── reviews/             # Code review markdown documents
├── scripts/             # System core loader, parser, client, and runner scripts
└── main.py              # Main system status and CLI runner
```

---

## Getting Started

### Prerequisites
- Python 3.12+
- Windows 11 (or compatible OS)
- SQLite3

### Command Line Interface (CLI)

#### 1. Show Dashboard Status
To review current configuration metrics, connected database parameters, registered projects, and lists of pending, runnable, and blocked tasks:
```powershell
py main.py
```

#### 2. Execute Code Generation for a Task
To run code generation for a specific task using the configured provider (e.g. DeepSeek):
```powershell
# Set API Key in environment
$env:DEEPSEEK_API_KEY="your-api-key-here"

# Execute generation
py main.py --run-task task_001
```

#### 3. Execute in Mock Mode (Bypasses API call)
To run a generation pipeline without making external API calls (uses the built-in mock LLM payload to validate the builder, client, parser, directory creation, file writer, and database logger):
```powershell
py main.py --run-task task_001 --mock
```

---

## Core Modules & Functionality (Phase 2 Additions)

### 1. Database Schema Extension (`database/db_init.py`)
- Introduces the `api_usage` table to log usage metrics and cost structures:
  - `id`: Autoincrement primary key.
  - `task_id`: Linked task ID.
  - `provider`: Target LLM provider (e.g. `deepseek`, `mock`).
  - `model`: Model identifier (e.g. `deepseek-chat`).
  - `prompt_tokens`: Count of prompt tokens.
  - `completion_tokens`: Count of completion tokens.
  - `total_tokens`: Total token usage.
  - `created_at`: UTC timestamp of the request.

### 2. Provider Abstraction (`scripts/llm_client.py`)
- Provides a unified function `call_llm(provider, system_prompt, user_prompt, config)` that routes requests to providers.
- Supports `deepseek` and `mock` modes natively. Easily extensible to `openai`, `claude`, and `openrouter` with zero core code refactorings.
- Parses prompt, completion, and total tokens from standard response envelopes.

### 3. Prompt Builder (`scripts/prompt_builder.py`)
- Compiles the system prompt from `prompts/system_prompt.txt` to enforce strict response formats.
- Resolves and binds project profile metrics (name, tech stack, description) and task requirements (priority, descriptions, dependencies) into a structured user prompt context.

### 4. Response Code Parser (`scripts/response_parser.py`)
- Scans LLM responses line-by-line looking for file target tags starting with `FILE: path/to/file`.
- Extracts content inside matching markdown code blocks (e.g., ` ```tsx ... ``` `) and supports generating multiple files in a single pass.

### 5. Orchestrator (`scripts/generator.py`)
- Sets task status to `generating` on startup.
- Coordinates prompt construction, invokes the LLM client, and saves raw responses to `responses/TASK-ID/response_vX.md` (autoincrementing versions).
- Extracts file contents and saves them under `generated_code/TASK-ID/`.
- Records token counts in the `api_usage` SQLite database.
- Transition status to `reviewing` upon success or `failed` on exceptions.

---

## Configuration Settings (`config/settings.json`)

```json
{
  "project_name": "AI Factory",
  "version": "1.1",
  "provider": "deepseek",
  "api_base": "https://api.deepseek.com",
  "model": "deepseek-chat",
  "temperature": 0.2,
  "max_tokens": 4096,
  "auto_commit": false,
  "auto_file_replace": false
}
```

---

## System Logging Configuration
Event status updates are written to corresponding log files under `logs/`:
- `factory.log`: Logs workspace directories confirmation, configuration loading, database starts, and general logs.
- `task.log`: Logs specific task startups, state changes, LLM provider calls, generated files outputs, and task completion.
- `error.log`: Traps and formats exceptions and stack trace logs.
