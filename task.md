# Phase 2 Checklist

- [x] Update `config/settings.json` with the new schema and provider details.
- [x] Create `responses/` folder structure.
- [x] Extend SQLite database schema:
  - [x] Update `database/db_init.py` to create the `api_usage` table.
  - [x] Execute database migration to add the table.
- [x] Create system prompt template `prompts/system_prompt.txt` with strict output formatting rules.
- [x] Implement `scripts/prompt_builder.py` (`load_system_prompt()`, `build_user_prompt()`).
- [x] Implement Generic Provider API client `scripts/llm_client.py` (`call_llm()`).
- [x] Implement regex/string parser `scripts/response_parser.py` (parsing FILE blocks).
- [x] Implement `scripts/generator.py` coordinating the full workflow and logging metrics to `api_usage`.
- [x] Update `main.py` to include CLI arguments (`--run-task TASK-ID`, `--mock`).
- [x] Run verification tests in mock mode to check parsing and file generation functionality.
- [x] Update `README.md` to reflect Phase 2 capabilities and modules.
