import os
import json
import sys
from datetime import datetime

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from scripts.logger import log_task, log_error
except ImportError:
    # Direct execution fallback logging
    def log_task(task_id, msg, level="INFO"): print(f"[{level}] Task[{task_id}]: {msg}")
    def log_error(mod, msg, exc=None): print(f"[ERROR] [{mod}] {msg} {exc or ''}")

VALID_STATUSES = [
    "pending",
    "generating",
    "reviewing",
    "repairing",
    "completed",
    "failed",
    "awaiting_approval",
    "approved",
    "staged",
    "ready_for_merge",
    "merge_preview",
    "merged"
]

VALID_PRIORITIES = ["low", "medium", "high", "critical"]

def validate_task(data: dict) -> bool:
    """
    Validates a task structure.
    Required keys: task_id, project_id, title, description, priority, status, depends_on, created_at
    """
    required_keys = [
        "task_id",
        "project_id",
        "title",
        "description",
        "priority",
        "status",
        "depends_on",
        "created_at"
    ]
    
    if not isinstance(data, dict):
        log_error("TaskLoader", "Task definition must be a JSON object (dict).")
        return False
        
    for key in required_keys:
        if key not in data:
            log_error("TaskLoader", f"Missing mandatory task key: '{key}'")
            return False
            
    # Validate string fields
    for field in ["task_id", "project_id", "title", "description", "status", "created_at"]:
        if not isinstance(data[field], str) or not data[field].strip():
            log_error("TaskLoader", f"Field '{field}' must be a non-empty string.")
            return False
            
    # Validate status values
    if data["status"] not in VALID_STATUSES:
        log_error("TaskLoader", f"Invalid status: '{data['status']}'. Must be one of {VALID_STATUSES}")
        return False
        
    # Validate priority values
    if isinstance(data["priority"], str):
        if data["priority"].lower() not in VALID_PRIORITIES:
            log_error("TaskLoader", f"Invalid priority string: '{data['priority']}'. Valid ones: {VALID_PRIORITIES}")
            return False
    elif not isinstance(data["priority"], (int, float)):
        log_error("TaskLoader", "Field 'priority' must be a string or number.")
        return False
        
    # Validate depends_on list
    if not isinstance(data["depends_on"], list):
        log_error("TaskLoader", "Field 'depends_on' must be a list of task IDs.")
        return False
        
    for item in data["depends_on"]:
        if not isinstance(item, str):
            log_error("TaskLoader", "All task IDs in 'depends_on' must be strings.")
            return False
            
    return True

def load_tasks(tasks_dir: str) -> list[dict]:
    """
    Reads all .json files in the specified directory, validates them,
    and returns a list of task metadata dictionaries.
    """
    if not os.path.exists(tasks_dir):
        log_error("TaskLoader", f"Tasks directory not found: {tasks_dir}")
        return []
        
    tasks = []
    for entry in os.listdir(tasks_dir):
        if entry.endswith(".json"):
            filepath = os.path.join(tasks_dir, entry)
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                if validate_task(data):
                    data["_filepath"] = filepath  # Keep track of file path internally
                    tasks.append(data)
                else:
                    log_error("TaskLoader", f"Task file validation failed: {filepath}")
            except Exception as e:
                log_error("TaskLoader", f"Failed to load task file {filepath}", e)
                
    return tasks

def get_pending_tasks(tasks_dir: str) -> list[dict]:
    """
    Returns tasks that are in 'pending' status.
    """
    tasks = load_tasks(tasks_dir)
    return [task for task in tasks if task["status"] == "pending"]

def get_runnable_tasks(tasks_dir: str) -> list[dict]:
    """
    Returns pending tasks whose dependencies are fully completed.
    A dependency is complete if its status in the system is 'completed'.
    """
    tasks = load_tasks(tasks_dir)
    
    # Map task_id to its current status
    status_map = {t["task_id"]: t["status"] for t in tasks}
    
    runnable = []
    for task in tasks:
        if task["status"] != "pending":
            continue
            
        # Check dependencies
        deps_satisfied = True
        for dep_id in task["depends_on"]:
            # If dependency status is not completed (or doesn't exist, which implies not completed/not run yet)
            dep_status = status_map.get(dep_id, "unknown")
            if dep_status != "completed":
                deps_satisfied = False
                break
                
        if deps_satisfied:
            runnable.append(task)
            
    return runnable

def update_task_status(task_id: str, new_status: str, tasks_dir: str) -> bool:
    """
    Finds the task JSON file by its task_id in tasks_dir,
    and updates its status, documenting the change in logs.
    """
    if new_status not in VALID_STATUSES:
        log_error("TaskLoader", f"Cannot update Task[{task_id}] to invalid status: '{new_status}'")
        return False
        
    tasks = load_tasks(tasks_dir)
    target_task = None
    for task in tasks:
        if task["task_id"] == task_id:
            target_task = task
            break
            
    if not target_task:
        log_error("TaskLoader", f"Task[{task_id}] not found in directory: {tasks_dir}")
        return False
        
    filepath = target_task["_filepath"]
    old_status = target_task["status"]
    
    # Remove internal metadata before writing
    clean_task = target_task.copy()
    clean_task.pop("_filepath", None)
    
    # Update fields
    clean_task["status"] = new_status
    clean_task["updated_at"] = datetime.utcnow().isoformat() + "Z"
    
    try:
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(clean_task, f, indent=2)
            
        log_task(task_id, f"Transitioned status from '{old_status}' to '{new_status}' successfully.")
        return True
    except Exception as e:
        log_error("TaskLoader", f"Failed to save updated task {task_id} to file {filepath}", e)
        return False

if __name__ == "__main__":
    print("Testing Task Loader...")
    tasks_folder = os.path.join(PROJECT_ROOT, "tasks")
    all_tasks = load_tasks(tasks_folder)
    print(f"Total tasks found: {len(all_tasks)}")
    pending_tasks = get_pending_tasks(tasks_folder)
    print(f"Pending tasks: {len(pending_tasks)}")
