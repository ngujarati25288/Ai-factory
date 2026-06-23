# AI Software Factory - Phase 6 with Merge Manager and Git Automation

The AI Software Factory is a modular, structured workspace orchestrating AI-driven software development workflows. Phase 6 introduces the Merge Manager, task-specific Git automation, pre-merge snapshot backups, automated release notes generation, database merge logs, and an automated rollback system.

---

## Workspace Directory Layout

```text
AI-FACTORY/
│
├── config/              # settings.json config parameters
├── database/            # SQLite database files and connections (factory.db, db_init.py)
├── generated_code/      # Output directories for generated code, structured by task ID
├── logs/                # Log output directory (factory.log, task.log, error.log)
├── merge_reports/       # Diff previews generated before merge commits (merge_preview.md)
├── merge_snapshots/     # Pre-merge workspace file backups structured by task ID
├── projects/            # Project definition JSON templates
├── prompts/             # System instruction prompts (system_prompt.txt, review_system_prompt.txt)
├── release_notes/       # Compiled Markdown release notes structured by task ID
├── repair_prompts/      # Generated markdown prompts for fixing code (repair_vX.md)
├── repair_snapshots/    # Backups of previous attempts during self-healing
├── responses/           # Raw LLM markdown responses stored by task ID
├── review_reports/      # JSON and Markdown code review reports (review_vX.json, review_vX.md)
├── scripts/             # Modular python scripts for generators, reviewer, and merge manager
├── tasks/               # Task metadata JSON files (sample_task.json)
└── workspace_staging/   # Staging directories and actual active workspaces for projects
```

---

## Getting Started

### Command Line Interface (CLI)

#### 1. Show Dashboard Status
Review configuration parameters, database connection details, registered projects, task metrics, and tasks in active stages:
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

#### 4. Execute Self-Healing Repair Loop
```powershell
py main.py --repair-task task_002 --mock
```

#### 5. Approve / Reject Staging Task
Approve a task, establish a workspace lock, and copy generated code to the staging directory:
```powershell
py main.py --approve-task task_002
```
Or reject a task, returning it to the repair loop:
```powershell
py main.py --reject-task task_002
```

#### 6. Execute Merge and Release
Create a task-specific branch, generate a diff preview report, back up overwritten files, merge the code, commit, generate release notes, and release workspace locks:
```powershell
py main.py --merge-task task_002 --mock
```

#### 7. Execute Revert / Rollback
Revert the merged commit via Git and return the task back to `repairing` status:
```powershell
py main.py --rollback-task task_002 --mock
```

#### 8. Verify LLM Provider Health Connection
Run diagnostic connectivity check for the active LLM provider (Ollama local endpoint, model tags, etc.):
```powershell
py main.py --llm-health
```

---

## Core Modules & Functionality (Phase 6 Additions)

### 1. Database Schema Extension (`database/db_init.py`)
- **`approval_history`**: Tracks approval events.
  - `id`: Autoincrement primary key.
  - `task_id`: Linked task ID.
  - `action`: Approval action (`approved` or `rejected`).
  - `approved_by`: Approver username.
  - `review_score`: Score recorded at time of approval.
  - `review_version`: Review version checked.
  - `created_at`: Action timestamp.
- **`workspace_locks`**: Restricts projects to single active staging tasks.
  - `project_id`: Locked project ID (Primary key).
  - `task_id`: Active staging task ID.
  - `locked_at`: Lock establishment timestamp.
- **`merge_history`**: Tracks Git deployment details.
  - `id`: Autoincrement primary key.
  - `task_id`: Linked task ID.
  - `branch_name`: Name of task-specific Git branch (`task/TASK-ID`).
  - `commit_hash`: Commit hash created during release.
  - `merged_at`: Release timestamp.

### 2. Git Automation (`scripts/git_automation.py`)
- Automates Git repository initialization, branch checkout, file staging, committing, and reverting.
- **Safeguard**: Prevents direct commits or pushes to main/master branches. Raises exceptions if target branch is `main` or `master`.

### 3. Merge Manager (`scripts/merge_manager.py`)
- Orchestrates staging-to-workspace copy, pre-commit unified diff preview generation (`merge_reports/TASK-ID/merge_preview.md`), and workspace snapshots (`merge_snapshots/TASK-ID/pre_merge/`).
- Safely handles commit executions, merge history database updates, release notes trigger, and lock release.

### 4. Release Notes Generator (`scripts/release_notes.py`)
- Compiles a detailed markdown release report (`release_notes/TASK-ID/release_notes.md`) including baseline scores, final evaluation scores, number of repair attempts, and review version.

---

## Configuration Settings (`config/settings.json`)
Allows adjusting model provider configurations and self-healing variables:
```json
{
  "project_name": "AI Factory",
  "version": "1.4",
  "generation_provider": "ollama",
  "generation_model": "qwen2.5-coder:7b",
  "review_provider": "ollama",
  "review_model": "qwen2.5-coder:7b",
  "temperature": 0.2,
  "max_tokens": 4096,
  "pass_score": 85,
  "max_repair_attempts": 3,
  "min_score_improvement": 5,
  "require_human_approval": true,
  "auto_commit": false,
  "auto_file_replace": false
}
```
