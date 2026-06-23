# AI Software Factory - Phase 3 with Review Engine Layer

The AI Software Factory is a modular, structured workspace orchestrating AI-driven software development workflows. Phase 3 introduces a multi-dimensional Review Engine Layer, automated PASS/FAIL grading, severity-based overrides, category-wise score reporting, database history logging, and repair prompt generation.

---

## Workspace Directory Layout

```text
AI-FACTORY/
│
├── config/              # Settings.json with separate generation and review model parameters
├── database/            # SQLite database files and connections (factory.db, db_init.py)
├── generated_code/      # Output directories for generated code, structured by task ID
├── logs/                # Log output directory (factory.log, task.log, review.log, error.log)
├── projects/            # Project definition JSON templates
├── prompts/             # System instruction prompts (system_prompt.txt, review_system_prompt.txt)
├── repair_prompts/      # Generated markdown prompts for fixing code (repair_vX.md)
├── responses/           # Raw LLM markdown responses stored by task ID (generation and review)
├── review_reports/      # JSON and Markdown code review reports (review_vX.json, review_vX.md)
├── reviews/             # Legacy reviews logs directory
├── scripts/             # Core scripts (prompt_builder, llm_client, response_parser, generator, review_engine, repair_prompt_builder)
└── main.py              # Main system status and CLI runner
```

---

## Getting Started

### Command Line Interface (CLI)

#### 1. Show Dashboard Status
Review configuration parameters, database connection details, registered projects, task statuses, tasks in review, and tasks in repair:
```powershell
py main.py
```

#### 2. Execute Code Generation
```powershell
py main.py --run-task task_002 --mock
```

#### 3. Execute Code Review
Analyze generated files and output pass/fail JSON and markdown reports:
```powershell
py main.py --review-task task_002 --mock
```

---

## Core Modules & Functionality (Phase 3 Additions)

### 1. Database Schema Extension (`database/db_init.py`)
- Introduces the `review_history` table to track code review history:
  - `id`: Autoincrement primary key.
  - `task_id`: Linked task ID.
  - `review_version`: Incrementing version (e.g. `v1`, `v2`).
  - `review_status`: Final status (`PASS` or `FAIL`).
  - `review_score`: Overall numeric evaluation score (0-100).
  - `created_at`: UTC timestamp of the review.

### 2. Multi-Dimensional Review System Prompt (`prompts/review_system_prompt.txt`)
- Instructs the LLM to output a strict JSON layout evaluating code files across 7 categories:
  - **security**, **quality**, **architecture**, **performance**, **database**, **error_handling**, and **requirements**.
- Enforces severity grading levels: `critical`, `high`, `medium`, and `low`.
- Mandates that any `critical` severity issue automatically overrides the status to `FAIL` and drops the overall score below 70.

### 3. Review Engine (`scripts/review_engine.py`)
- Scans `generated_code/TASK-ID` recursively to load code contents.
- Compiles the system review template and calls the LLM via `llm_client.py` using configured reviewer models.
- Validates LLM output formats, overrides statuses on critical issues, and writes raw review markdown files under `responses/TASK-ID/review_raw_vX.md`.
- Generates structured JSON reports (`review_reports/TASK-ID/review_vX.json`) and formatted markdown reports (`review_reports/TASK-ID/review_vX.md`).
- Logs statistics to the SQLite `review_history` and `api_usage` tables.

### 4. Repair Prompt Builder (`scripts/repair_prompt_builder.py`)
- Reads the latest review JSON report.
- If status is `FAIL`, compiles a repair guide sorting identified issues by severity (critical, high, medium, low) to direct the generator model on how to fix issues.
- Writes the prompt to `repair_prompts/TASK-ID/repair_vX.md`.

---

## Configuration Settings (`config/settings.json`)
Allows separating generative models from evaluation models:
```json
{
  "project_name": "AI Factory",
  "version": "1.2",
  "generation_provider": "deepseek",
  "generation_model": "deepseek-chat",
  "review_provider": "deepseek",
  "review_model": "deepseek-chat",
  "temperature": 0.2,
  "max_tokens": 4096,
  "auto_commit": false,
  "auto_file_replace": false
}
```
