import os
import sys

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from scripts.logger import log_system_info, log_error
from scripts.task_loader import load_tasks

SATISFIED_STATUSES = ["completed", "approved", "staged", "ready_for_merge"]

def get_queue_order(tasks_dir: str) -> list[dict]:
    """
    Computes a topological sort of all active (unsatisfied) tasks based on their dependencies.
    Dependencies are prioritized so that prerequisites always appear before dependents.
    Within branches of the dependency graph, tasks are ordered by priority (critical > high > medium > low).
    """
    tasks = load_tasks(tasks_dir)
    
    # Active tasks are those that are NOT satisfied (completed, approved, staged, ready_for_merge)
    active_tasks = [t for t in tasks if t["status"] not in SATISFIED_STATUSES]
    active_ids = {t["task_id"] for t in active_tasks}
    
    # Map task ID to metadata
    task_map = {t["task_id"]: t for t in tasks}
    
    visited = {}
    ordered_tasks = []
    
    def visit(task_id):
        if visited.get(task_id) == "visiting":
            # Cycle detected. Log a warning and treat it as resolved (break dependency) to prevent infinite loops
            log_error("TaskOrchestrator", f"Dependency cycle detected at Task[{task_id}]. Breaking cycle.")
            return
        if visited.get(task_id) == "visited":
            return
            
        visited[task_id] = "visiting"
        
        task = task_map.get(task_id)
        if task:
            for dep_id in task.get("depends_on", []):
                # Only traverse if the dependency is still unsatisfied/active
                if dep_id in active_ids:
                    visit(dep_id)
                    
        visited[task_id] = "visited"
        
        if task_id in active_ids:
            ordered_tasks.append(task_map[task_id])
            
    # Priority sorting weights
    priority_weights = {"critical": 4, "high": 3, "medium": 2, "low": 1}
    
    def get_priority_weight(t):
        p = str(t.get("priority", "medium")).lower()
        return priority_weights.get(p, 2)
        
    # Sort active tasks so that we visit branches with higher priority tasks first
    sorted_active = sorted(active_tasks, key=lambda x: (get_priority_weight(x), x.get("created_at", "")), reverse=True)
    
    for task in sorted_active:
        visit(task["task_id"])
        
    return ordered_tasks

def get_next_runnable_task(tasks_dir: str) -> dict:
    """
    Scans the computed queue order and returns the first task that is in 'pending' status
    and has all of its dependencies satisfied.
    """
    queue = get_queue_order(tasks_dir)
    tasks = load_tasks(tasks_dir)
    status_map = {t["task_id"]: t["status"] for t in tasks}
    
    for task in queue:
        # We only return tasks that are currently 'pending' (ready to start generation)
        if task["status"] != "pending":
            continue
            
        # Check if all dependencies are satisfied
        deps_satisfied = True
        for dep_id in task.get("depends_on", []):
            dep_status = status_map.get(dep_id, "unknown")
            if dep_status not in SATISFIED_STATUSES:
                deps_satisfied = False
                break
                
        if deps_satisfied:
            return task
            
    return None

if __name__ == "__main__":
    print("Testing Task Orchestrator...")
    tasks_folder = os.path.join(PROJECT_ROOT, "tasks")
    q = get_queue_order(tasks_folder)
    print("Execution Queue Order:")
    for t in q:
        print(f"  - {t['task_id']} (Priority: {t['priority']}, Status: {t['status']})")
        
    next_task = get_next_runnable_task(tasks_folder)
    if next_task:
        print(f"Next Runnable Task: {next_task['task_id']} - {next_task['title']}")
    else:
        print("No runnable pending tasks found.")
