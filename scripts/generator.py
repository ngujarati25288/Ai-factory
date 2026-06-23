import os
import sys
import json
from datetime import datetime, timezone

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from scripts.logger import log_system_info, log_task, log_error
from scripts.task_loader import load_tasks, update_task_status
from scripts.project_loader import load_project
from scripts.prompt_builder import load_system_prompt, build_user_prompt
from scripts.llm_client import call_llm
from scripts.response_parser import parse_file_blocks
from database.db_init import get_db_connection

def find_project_by_id(project_id: str, projects_dir: str) -> dict:
    """Scans projects directory to find metadata matching the project_id."""
    if not os.path.exists(projects_dir):
        return None
        
    for entry in os.listdir(projects_dir):
        if entry.endswith(".json"):
            filepath = os.path.join(projects_dir, entry)
            try:
                meta = load_project(filepath)
                if meta and meta.get("project_id") == project_id:
                    return meta
            except Exception:
                continue
    return None

def sync_task_to_db(task_meta: dict, project_meta: dict):
    """
    Synchronizes project and task files into the SQLite database
    to satisfy foreign key constraints before writing usage metrics.
    """
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # 1. Sync Project
        cursor.execute("SELECT 1 FROM projects WHERE project_id = ?", (project_meta["project_id"],))
        if not cursor.fetchone():
            cursor.execute("""
                INSERT INTO projects (project_id, name, description, tech_stack, status, workspace_path, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?);
            """, (
                project_meta["project_id"],
                project_meta["name"],
                project_meta.get("description", ""),
                ",".join(project_meta.get("tech_stack", [])) if isinstance(project_meta.get("tech_stack"), list) else str(project_meta.get("tech_stack")),
                project_meta.get("status", "active"),
                project_meta.get("workspace_path"),
                project_meta.get("created_at", datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
            ))
        else:
            cursor.execute("UPDATE projects SET workspace_path = ? WHERE project_id = ? AND workspace_path IS NULL", (
                project_meta.get("workspace_path"),
                project_meta["project_id"]
            ))
            
        # 2. Sync Task
        cursor.execute("SELECT 1 FROM tasks WHERE task_id = ?", (task_meta["task_id"],))
        if not cursor.fetchone():
            cursor.execute("""
                INSERT INTO tasks (task_id, project_id, title, description, priority, status, depends_on, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                task_meta["task_id"],
                task_meta["project_id"],
                task_meta["title"],
                task_meta.get("description", ""),
                str(task_meta.get("priority", "medium")),
                task_meta["status"],
                ",".join(task_meta.get("depends_on", [])) if isinstance(task_meta.get("depends_on"), list) else "",
                task_meta.get("created_at", datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")),
                task_meta.get("updated_at", datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
            ))
        else:
            # Sync status if it already exists
            cursor.execute("UPDATE tasks SET status = ?, updated_at = ? WHERE task_id = ?", (
                task_meta["status"],
                datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                task_meta["task_id"]
            ))
            
        conn.commit()
        conn.close()
        log_system_info(f"Generator: Synchronized Task[{task_meta['task_id']}] metadata to DB.")
    except Exception as e:
        log_error("Generator", "Failed to sync task/project metadata to database", e)

def save_raw_response(task_id: str, content: str) -> str:
    """Saves raw LLM responses to responses/TASK-ID/response_vX.md."""
    responses_dir = os.path.join(PROJECT_ROOT, "responses", task_id)
    os.makedirs(responses_dir, exist_ok=True)
    
    # Resolve next version number dynamically
    version = 1
    while True:
        filepath = os.path.join(responses_dir, f"response_v{version}.md")
        if not os.path.exists(filepath):
            break
        version += 1
        
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
        
    log_system_info(f"Generator: Saved raw response to: responses/{task_id}/response_v{version}.md")
    return filepath

def record_api_usage(task_id: str, provider: str, model: str, prompt_tokens: int, completion_tokens: int, total_tokens: int):
    """Inserts a usage metric entry into the api_usage database table."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO api_usage (task_id, provider, model, prompt_tokens, completion_tokens, total_tokens, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?);
        """, (
            task_id,
            provider,
            model,
            prompt_tokens,
            completion_tokens,
            total_tokens,
            datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        ))
        conn.commit()
        conn.close()
        log_system_info(f"Generator: Recorded API usage for Task[{task_id}] successfully.")
    except Exception as e:
        log_error("Generator", f"Failed to record API usage in SQLite", e)

def generate_code_for_task(task_id: str, mock_mode: bool = False) -> bool:
    """
    Executes the main Phase 2 generation loop for a task.
    """
    tasks_dir = os.path.join(PROJECT_ROOT, "tasks")
    projects_dir = os.path.join(PROJECT_ROOT, "projects")
    
    # 1. Load tasks
    tasks = load_tasks(tasks_dir)
    task_meta = None
    for t in tasks:
        if t["task_id"] == task_id:
            task_meta = t
            break
            
    if not task_meta:
        log_error("Generator", f"Task ID {task_id} not found.")
        return False
        
    log_task(task_id, "Starting code generation workflow.")
    
    # Get associated project
    project_id = task_meta.get("project_id")
    project_meta = find_project_by_id(project_id, projects_dir)
    if not project_meta:
        log_error("Generator", f"Project ID {project_id} referenced by Task[{task_id}] not found.")
        return False
        
    # Sync task details to database to satisfy foreign keys
    sync_task_to_db(task_meta, project_meta)
    
    # 2. Transition status -> generating
    update_task_status(task_id, "generating", tasks_dir)
    
    # Retrieve updated task meta after status change for database synchronization consistency
    task_meta["status"] = "generating"
    sync_task_to_db(task_meta, project_meta)
    
    try:
        # 3. Build prompts
        system_prompt = load_system_prompt()
        user_prompt = build_user_prompt(project_meta, task_meta)
        
        # 4. Determine provider settings
        config_path = os.path.join(PROJECT_ROOT, "config", "settings.json")
        with open(config_path, 'r', encoding='utf-8') as f:
            settings = json.load(f)
            
        provider = "mock" if mock_mode else settings.get("generation_provider", settings.get("provider", "ollama"))
        model = "mock-model" if mock_mode else settings.get("generation_model", settings.get("model", "qwen2.5-coder:7b"))
        
        # 5. Call LLM provider
        log_task(task_id, f"Calling provider '{provider}'...")
        call_config = settings.copy()
        call_config["provider"] = provider
        call_config["model"] = model
        call_config["task_id"] = task_id
        llm_response = call_llm(provider, system_prompt, user_prompt, call_config)
        
        # 6. Save raw response
        raw_text = llm_response["text"]
        save_raw_response(task_id, raw_text)
        
        # 7. Parse FILE blocks
        parsed_files = parse_file_blocks(raw_text)
        if not parsed_files:
            log_task(task_id, "No files parsed from the LLM response.", "WARNING")
            
        # 8. Save files to generated_code/TASK-ID/
        gen_dir = os.path.join(PROJECT_ROOT, "generated_code", task_id)
        for pf in parsed_files:
            relative_path = pf["path"]
            cleaned_rel = relative_path.replace("\\", "/").strip("/")
            output_filepath = os.path.join(gen_dir, cleaned_rel)
            
            os.makedirs(os.path.dirname(output_filepath), exist_ok=True)
            
            with open(output_filepath, 'w', encoding='utf-8') as f:
                f.write(pf["content"])
                
            log_task(task_id, f"File generated: generated_code/{task_id}/{cleaned_rel}")
            
        # 9. Record API usage
        record_api_usage(
            task_id=task_id,
            provider=provider,
            model=model,
            prompt_tokens=llm_response["prompt_tokens"],
            completion_tokens=llm_response["completion_tokens"],
            total_tokens=llm_response["total_tokens"]
        )
        
        # 10. Transition status -> reviewing
        update_task_status(task_id, "reviewing", tasks_dir)
        task_meta["status"] = "reviewing"
        sync_task_to_db(task_meta, project_meta)
        
        log_task(task_id, "Workflow completed successfully.")
        return True
        
    except Exception as err:
        log_error("Generator", f"Error occurred during generation for task {task_id}", err)
        update_task_status(task_id, "failed", tasks_dir)
        task_meta["status"] = "failed"
        sync_task_to_db(task_meta, project_meta)
        return False

if __name__ == "__main__":
    print("Testing Generator in mock mode...")
    tasks_dir = os.path.join(PROJECT_ROOT, "tasks")
    os.makedirs(tasks_dir, exist_ok=True)
    
    # Try with task_001
    success = generate_code_for_task("task_001", mock_mode=True)
    print("Mock generation execution result:", "SUCCESS" if success else "FAILED")
