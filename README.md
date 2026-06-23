# AI Software Factory - Phase 1 Foundation

The AI Software Factory is a modular, structured, and production-ready workspace orchestrating AI-driven software development workflows. Phase 1 establishes the directory structure, configuration settings, task dependency loaders, a database connection and schema initialization layer, and a multi-file system logging framework.

---

## Workspace Directory Layout

Upon initialization, the workspace generates the following architectural structure:

```text
AI-FACTORY/
│
├── config/              # Configuration file directories (e.g., settings.json)
├── database/            # SQLite databases and database connection scripts
├── generated_code/      # AI generated source code files
├── logs/                # Log output directory (factory.log, task.log, etc.)
├── projects/            # Project definition files (e.g., sample_project.json)
├── prompts/             # System prompts and instructions for AI agents
├── repaired_code/       # Code files undergoing self-healing/repair loops
├── reviews/             # Code review markdown documents stored by TASK-ID
├── scripts/             # Core scripts and utilities
└── main.py              # Main system status runner
```

---

## Getting Started

### Prerequisites
- Python 3.12+
- Windows 11 (or compatible OS)
- Git (for future source control automation)

### Installation
Clone or navigate to the project directory:
```powershell
cd c:\Users\Nayan\OneDrive\Desktop\AI-FACTORY
```

### Running the System Runner
Initialize the directory architecture, load the global configuration, execute SQLite database initialization, and print the dashboard of pending tasks by running:
```powershell
python main.py
```

---

## Core Modules & Functionality

### 1. Main Runner (`main.py`)
- **Folder Validation**: Inspects and constructs any missing directories specified in the workspace layout.
- **Config Loader**: Reads and parses settings from `config/settings.json`.
- **Database Initialization**: Starts the schema initialization layer.
- **CLI Dashboard**: Prints the active configuration settings, database status, registered projects, task count metrics, and detailed schedules for runnable vs. blocked pending tasks.

### 2. Database Foundation (`database/db_init.py`)
- **SQLite Database**: Generates a connection and structures the local database file `database/factory.db`.
- **Tables Structuring**:
  - `projects`: Tracks project IDs, names, status, and active tech stacks.
  - `tasks`: Records task requirements, priorities, status, creation times, and explicit task dependencies.
  - `reviews`: Stores paths and statuses of reviews linked back to tasks.
  - `system_logs`: Serves as an auxiliary database-level logs table for system components.

### 3. Extended Logging (`scripts/logger.py`)
- Logs are routed to specific files depending on their context:
  - `factory.log`: General system executions, setups, and global workflows.
  - `task.log`: Log task loader activity, updates, and status transitions.
  - `review.log`: Review generations, locations, and actions.
  - `error.log`: Traps and formats exceptions and runtime errors.

### 4. Project Loader (`scripts/project_loader.py`)
- Parses `.json` specifications in the `projects/` directory.
- Validates the presence and data types of required parameters (`project_id`, `name`, `tech_stack`, `status`).

### 5. Task Loader (`scripts/task_loader.py`)
- Scans `tasks/` directory for task JSONs.
- Evaluates task statuses: `pending`, `generating`, `reviewing`, `repairing`, `completed`, `failed`.
- **Dependency & Priority Resolution**:
  - `depends_on`: List of predecessor task IDs required to be `completed` before a task is runnable.
  - `priority`: Levels of priority (`low`, `medium`, `high`, `critical`) for tasks.
  - Exposes `get_runnable_tasks()` to fetch tasks whose dependencies have been fully completed, and filters out blocked tasks.

### 6. Review Manager (`scripts/review_manager.py`)
- Creates folder structures for reviews by task ID: `reviews/TASK-ID/`.
- Saves reviews in markdown files matching versioning patterns (e.g. `review_v1.md`).

---

## Configuration Settings (`config/settings.json`)

```json
{
  "project_name": "AI Factory",
  "version": "1.0",
  "default_model": "deepseek",
  "auto_commit": false,
  "auto_file_replace": false
}
```

---

## Future Integrations (Phase 2 & Beyond)
- **DeepSeek & OpenAI API Integrations**: Hooking task generation loops to large language models.
- **Feedback & Code Repair Loops**: Executing code reviews under `reviews/` and performing self-healing on codes within `repaired_code/`.
- **Git Auto-Commits**: Automatic branch creation, commits, and pull request tracking matching configuration rules.
