import os
import json
import sys
import argparse
from datetime import datetime, timezone

# Import modular components
from scripts.logger import log_system_info, log_system_warning, log_error
from scripts.project_loader import get_project_metadata
from scripts.task_loader import load_tasks, get_pending_tasks, get_runnable_tasks, update_task_status
from database.db_init import init_database, DEFAULT_DB_PATH, get_db_connection
from scripts.generator import find_project_by_id, sync_task_to_db

REQUIRED_DIRECTORIES = [
    "projects",
    "tasks",
    "prompts",
    "reviews",
    "responses",
    "review_reports",
    "repair_prompts",
    "repair_snapshots",
    "generated_code",
    "repaired_code",
    "logs",
    "scripts",
    "config",
    "database"
]

class AIFactoryRunner:
    def __init__(self):
        self.project_root = os.path.dirname(os.path.abspath(__file__))
        self.config_path = os.path.join(self.project_root, "config", "settings.json")
        self.config = {}

    def ensure_directories(self):
        """Ensures all required workspace directories exist."""
        log_system_info("Checking directory structure...")
        for folder in REQUIRED_DIRECTORIES:
            path = os.path.join(self.project_root, folder)
            if not os.path.exists(path):
                os.makedirs(path, exist_ok=True)
                log_system_info(f"Created missing directory: /{folder}")
            else:
                log_system_info(f"Verified directory: /{folder}")

    def load_configuration(self) -> bool:
        """Loads and prints the global configurations from config/settings.json."""
        if not os.path.exists(self.config_path):
            log_error("MainRunner", f"Configuration file settings.json not found at: {self.config_path}")
            return False
            
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                self.config = json.load(f)
            log_system_info("Loaded system configuration successfully.")
            return True
        except Exception as e:
            log_error("MainRunner", "Failed to load system configuration.", e)
            return False

    def init_database_foundation(self):
        """Initializes the database layer foundation."""
        log_system_info(f"Initializing SQLite database at: {DEFAULT_DB_PATH}")
        try:
            init_database(DEFAULT_DB_PATH)
            log_system_info("Database foundation successfully initialized with schemas.")
        except Exception as e:
            log_error("MainRunner", "Failed to initialize SQLite database.", e)

    def display_dashboard(self):
        """Prints the system dashboard containing configuration details and tasks."""
        print("\n" + "=" * 60)
        print("          AI SOFTWARE DEVELOPMENT FACTORY - PHASE 5")
        print("=" * 60)
        
        # System Config Status
        print("\n--- SYSTEM CONFIGURATION ---")
        print(f"Project Name:      {self.config.get('project_name', 'N/A')}")
        print(f"Version:           {self.config.get('version', 'N/A')}")
        print(f"Gen Provider:      {self.config.get('generation_provider', 'N/A')}")
        print(f"Gen Model:         {self.config.get('generation_model', 'N/A')}")
        print(f"Review Provider:   {self.config.get('review_provider', 'N/A')}")
        print(f"Review Model:      {self.config.get('review_model', 'N/A')}")
        print(f"Pass Score:        {self.config.get('pass_score', 85)}")
        print(f"Max Attempts:      {self.config.get('max_repair_attempts', 3)}")
        print(f"Min Improvement:   {self.config.get('min_score_improvement', 5)}")
        print(f"Human Approval:    {self.config.get('require_human_approval', True)}")
        
        # Database Status
        print("\n--- DATABASE FOUNDATION ---")
        if os.path.exists(DEFAULT_DB_PATH):
            print(f"Database Status:   CONNECTED (SQLite)")
            print(f"Database Path:     {DEFAULT_DB_PATH}")
        else:
            print("Database Status:   DISCONNECTED / UNINITIALIZED")
            
        # Scan Projects
        projects_dir = os.path.join(self.project_root, "projects")
        project_files = [f for f in os.listdir(projects_dir) if f.endswith(".json")]
        print(f"\n--- REGISTERED PROJECTS ({len(project_files)}) ---")
        for pf in project_files:
            meta = get_project_metadata(os.path.join(projects_dir, pf))
            if meta:
                print(f"- {meta['name']} (ID: {meta['project_id']}, Status: {meta['status']})")
                print(f"  Tech Stack: {', '.join(meta['tech_stack'])}")
                print(f"  Workspace:  {meta.get('workspace_path', 'None')}")

        # Scan Tasks
        tasks_dir = os.path.join(self.project_root, "tasks")
        all_tasks = load_tasks(tasks_dir)
        
        # Group tasks by status
        tasks_by_status = {}
        for task in all_tasks:
            status = task["status"]
            if status not in tasks_by_status:
                tasks_by_status[status] = []
            tasks_by_status[status].append(task)
            
        print(f"\n--- TASK METRICS ---")
        print(f"Total Logged Tasks:  {len(all_tasks)}")
        for st in ["pending", "generating", "reviewing", "repairing", "awaiting_approval", "approved", "staged", "merge_preview", "ready_for_merge", "merged", "completed", "failed"]:
            count = len(tasks_by_status.get(st, []))
            print(f" - {st.capitalize().replace('_', ' ')}:".ljust(25) + f"{count}")
            
        # Details
        for st in ["reviewing", "repairing", "awaiting_approval", "staged"]:
            s_list = tasks_by_status.get(st, [])
            print(f"\n--- TASKS IN {st.replace('_', ' ').upper()} ({len(s_list)}) ---")
            if not s_list:
                print(f"No tasks in {st.replace('_', ' ')} status.")
            else:
                for task in s_list:
                    print(f"- Task ID: {task['task_id']} | Title: {task['title']}")
                    print(f"  Project ID: {task['project_id']} | Priority: {task['priority'].upper()}")
                
        print("\n" + "=" * 60 + "\n")

def is_workspace_locked(project_id: str) -> tuple[str, str]:
    """Checks if a workspace lock exists for a project. Returns (task_id, locked_at) if locked, else None."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT task_id, locked_at FROM workspace_locks WHERE project_id = ?", (project_id,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return row["task_id"], row["locked_at"]
        return None
    except Exception as e:
        log_error("MainRunner", "Failed to check workspace locks", e)
        return None

def acquire_workspace_lock(project_id: str, task_id: str) -> bool:
    """Acquires a lock for a project's workspace, linked to a specific task."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO workspace_locks (project_id, task_id, locked_at)
            VALUES (?, ?, ?);
        """, (project_id, task_id, datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")))
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        log_error("MainRunner", f"Failed to acquire workspace lock for Project[{project_id}] Task[{task_id}]", e)
        return False

def record_approval_event(task_id: str, action: str, approved_by: str, score: int, version: str):
    """Inserts a record in the SQLite approval_history database table."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO approval_history (task_id, action, approved_by, review_score, review_version, created_at)
            VALUES (?, ?, ?, ?, ?, ?);
        """, (task_id, action, approved_by, score, version, datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")))
        conn.commit()
        conn.close()
        log_system_info(f"MainRunner: Recorded approval event '{action}' for Task[{task_id}] in database.")
    except Exception as e:
        log_error("MainRunner", "Failed to record approval history in DB", e)

def check_llm_health(runner):
    """Executes diagnostic checks for the configured LLM provider."""
    provider = runner.config.get("generation_provider", runner.config.get("provider", "ollama"))
    model = runner.config.get("generation_model", runner.config.get("model", "qwen2.5-coder:7b"))
    
    provider_lower = provider.lower()
    if provider_lower == "mock":
        status = "OK"
        api_base = "(mock)"
    elif provider_lower == "ollama":
        api_base = runner.config.get("api_base", "http://localhost:11434").rstrip("/")
        import urllib.request
        import json
        try:
            req = urllib.request.Request(f"{api_base}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=5) as response:
                if response.status == 200:
                    status = "OK"
                else:
                    status = f"ERROR (HTTP {response.status})"
        except Exception as e:
            status = f"ERROR (Connection failed: {str(e)})"
    elif provider_lower == "deepseek":
        api_base = runner.config.get("api_base", "https://api.deepseek.com").rstrip("/")
        api_key = os.environ.get("DEEPSEEK_API_KEY")
        if not api_key:
            status = "ERROR (DEEPSEEK_API_KEY environment variable not set)"
        else:
            status = "OK"
    else:
        status = f"ERROR (Unsupported provider '{provider}')"
        api_base = "unknown"
        
    print(f"Provider: {provider}")
    print(f"Model: {model}")
    print(f"Status: {status}")
    print(f"Endpoint: {api_base}")

def main():
    parser = argparse.ArgumentParser(description="AI Software Factory CLI Runner")
    parser.add_argument(
        "--run-task", 
        type=str, 
        help="Executes the code generation pipeline for a specific task ID."
    )
    parser.add_argument(
        "--review-task",
        type=str,
        help="Executes the code review pipeline for a specific task ID."
    )
    parser.add_argument(
        "--repair-task",
        type=str,
        help="Executes the self-healing repair loop for a specific task ID."
    )
    parser.add_argument(
        "--approve-task",
        type=str,
        help="Approves a task, locks the workspace, and copies files to staging area."
    )
    parser.add_argument(
        "--reject-task",
        type=str,
        help="Rejects a task and routes it back into the repair loop."
    )
    parser.add_argument(
        "--merge-task",
        type=str,
        help="Orchestrates the merge and release sequence for a staged task."
    )
    parser.add_argument(
        "--rollback-task",
        type=str,
        help="Rolls back a merged task's changes."
    )
    parser.add_argument(
        "--next-task",
        action="store_true",
        help="Queries the task orchestrator queue and returns the next runnable task."
    )
    parser.add_argument(
        "--llm-health",
        action="store_true",
        help="Executes health diagnostics for the configured LLM provider."
    )
    parser.add_argument(
        "--mock", 
        action="store_true", 
        help="Flag to bypass calling the real LLM APIs and execute mock provider calls."
    )
    
    args = parser.parse_args()
    runner = AIFactoryRunner()
    
    # 1. Directory Checks
    runner.ensure_directories()
    
    # 2. Config Check
    if not runner.load_configuration():
        log_system_warning("Continuing execution with default configuration settings.")
        runner.config = {
            "project_name": "AI Factory (Default)",
            "version": "1.4",
            "generation_provider": "ollama",
            "generation_model": "qwen2.5-coder:7b",
            "review_provider": "ollama",
            "review_model": "qwen2.5-coder:7b",
            "temperature": 0.2,
            "max_tokens": 4096,
            "auto_commit": False,
            "auto_file_replace": False,
            "pass_score": 85,
            "max_repair_attempts": 3,
            "min_score_improvement": 5,
            "require_human_approval": True,
            "simple_mode": True,
            "ollama_timeout_seconds": 900
        }
        
    # 3. Database Initialization
    runner.init_database_foundation()
    
    # Run LLM health check
    if args.llm_health:
        check_llm_health(runner)
        sys.exit(0)
        
    # Run code generation
    if args.run_task:
        task_id = args.run_task
        tasks_dir = os.path.join(runner.project_root, "tasks")
        
        # Load tasks
        tasks = load_tasks(tasks_dir)
        target_task = None
        for t in tasks:
            if t["task_id"] == task_id:
                target_task = t
                break
                
        if not target_task:
            print(f"\n[ERROR] Task with ID '{task_id}' not found.")
            sys.exit(1)
            
        # Verify dependencies: Predecessors must have status == 'completed' or 'approved' or 'staged' or 'ready_for_merge'
        status_map = {t["task_id"]: t["status"] for t in tasks}
        blocked = False
        unmet_dependencies = []
        for dep_id in target_task.get("depends_on", []):
            dep_status = status_map.get(dep_id, "unknown")
            if dep_status not in ["completed", "approved", "staged", "ready_for_merge"]:
                blocked = True
                unmet_dependencies.append(f"{dep_id} ({dep_status})")
                
        if blocked:
            print(f"\n[ERROR] Cannot execute Task[{task_id}] because predecessor dependencies are not completed:")
            for unmet in unmet_dependencies:
                print(f"  - Dependency unmet: {unmet}")
            print("Please complete dependencies first.")
            sys.exit(1)
            
        print(f"\n[INFO] Pre-execution dependency validation succeeded.")
        print(f"[INFO] Launching generation pipeline for Task[{task_id}] (Mock Mode: {args.mock})...")
        
        from scripts.generator import generate_code_for_task
        success = generate_code_for_task(task_id, mock_mode=args.mock)
        
        if success:
            print(f"[SUCCESS] Generation finished. Outputs written to generated_code/{task_id}/")
            sys.exit(0)
        else:
            print(f"[FAILED] Generation workflow failed. Please view task.log and error.log.")
            sys.exit(1)
            
    # Run code review
    elif args.review_task:
        task_id = args.review_task
        tasks_dir = os.path.join(runner.project_root, "tasks")
        
        # Load tasks
        tasks = load_tasks(tasks_dir)
        target_task = None
        for t in tasks:
            if t["task_id"] == task_id:
                target_task = t
                break
                
        if not target_task:
            print(f"\n[ERROR] Task with ID '{task_id}' not found.")
            sys.exit(1)
            
        # Validate task status
        current_status = target_task.get("status")
        if current_status not in ["reviewing", "generating"]:
            print(f"\n[ERROR] Cannot review Task[{task_id}]. Current status is '{current_status}', but it must be 'reviewing' or 'generating'.")
            print("Please run code generation first using --run-task.")
            sys.exit(1)
            
        print(f"\n[INFO] Launching review pipeline for Task[{task_id}] (Mock Mode: {args.mock})...")
        from scripts.review_engine import execute_review
        from scripts.repair_prompt_builder import create_repair_prompt
        
        review_data = execute_review(task_id, mock_mode=args.mock)
        if not review_data:
            print(f"[FAILED] Code review execution failed. Check logs for details.")
            sys.exit(1)
            
        status = review_data.get("status", "FAIL")
        score = review_data.get("score", 0)
        pass_score = int(runner.config.get("pass_score", 85))
        require_human_approval = bool(runner.config.get("require_human_approval", True))
        
        if status == "FAIL":
            # Transition task status to 'repairing'
            update_task_status(task_id, "repairing", tasks_dir)
            target_task["status"] = "repairing"
            
            # Sync database
            projects_dir = os.path.join(runner.project_root, "projects")
            project_meta = find_project_by_id(target_task["project_id"], projects_dir)
            if project_meta:
                sync_task_to_db(target_task, project_meta)
                
            # Compile repair prompt
            repair_path = create_repair_prompt(task_id, review_data)
            
            print(f"\n[FAIL] Code review failed with score: {score}/{pass_score} (Pass score is {pass_score}).")
            print(f"[FAIL] Task status transitioned to 'repairing'.")
            if repair_path:
                print(f"[FAIL] Repair prompt instructions generated at: {os.path.relpath(repair_path, runner.project_root)}")
            sys.exit(0)
            
        elif status == "PASS":
            # Transition task status
            resolved_status = "awaiting_approval" if require_human_approval else "completed"
            update_task_status(task_id, resolved_status, tasks_dir)
            target_task["status"] = resolved_status
            
            # Sync database
            projects_dir = os.path.join(runner.project_root, "projects")
            project_meta = find_project_by_id(target_task["project_id"], projects_dir)
            if project_meta:
                sync_task_to_db(target_task, project_meta)
                
            print(f"\n[PASS] Code review passed with score: {score}/{pass_score}!")
            print(f"[PASS] Task status transitioned to '{resolved_status}'.")
            sys.exit(0)
            
    # Run self-healing repair loop
    elif args.repair_task:
        task_id = args.repair_task
        tasks_dir = os.path.join(runner.project_root, "tasks")
        
        # Load tasks
        tasks = load_tasks(tasks_dir)
        target_task = None
        for t in tasks:
            if t["task_id"] == task_id:
                target_task = t
                break
                
        if not target_task:
            print(f"\n[ERROR] Task with ID '{task_id}' not found.")
            sys.exit(1)
            
        # Validate status: Must be exactly 'repairing'
        current_status = target_task.get("status")
        if current_status != "repairing":
            print(f"\n[ERROR] Cannot repair Task[{task_id}]. Current status is '{current_status}', but it must be 'repairing'.")
            print("Please run code review first using --review-task.")
            sys.exit(1)
            
        print(f"\n[INFO] Launching self-healing repair loop for Task[{task_id}] (Mock Mode: {args.mock})...")
        from scripts.self_healing import execute_self_healing
        final_status = execute_self_healing(task_id, mock_mode=args.mock)
        
        print(f"\n[SUCCESS] Self-healing cycle finished. Final task status: {final_status}")
        sys.exit(0)
        
    elif args.approve_task:
        task_id = args.approve_task
        tasks_dir = os.path.join(runner.project_root, "tasks")
        projects_dir = os.path.join(runner.project_root, "projects")
        
        # Load tasks
        tasks = load_tasks(tasks_dir)
        target_task = None
        for t in tasks:
            if t["task_id"] == task_id:
                target_task = t
                break
                
        if not target_task:
            print(f"\n[ERROR] Task with ID '{task_id}' not found.")
            sys.exit(1)
            
        # Validate status
        current_status = target_task.get("status")
        if current_status != "awaiting_approval":
            print(f"\n[ERROR] Cannot approve Task[{task_id}]. Current status is '{current_status}', but it must be 'awaiting_approval'.")
            sys.exit(1)
            
        project_id = target_task["project_id"]
        project_meta = find_project_by_id(project_id, projects_dir)
        if not project_meta:
            print(f"\n[ERROR] Project referenced by Task[{task_id}] not found.")
            sys.exit(1)
            
        # Safeguard: Check workspace locks (only one active staging task per project allowed)
        lock_info = is_workspace_locked(project_id)
        if lock_info:
            locked_task_id, locked_at = lock_info
            print(f"\n[ERROR] Staging rejected for Task[{task_id}].")
            print(f"[ERROR] Staging workspace for Project[{project_id}] is locked by active Task[{locked_task_id}] since {locked_at}.")
            print("Only one active staging task per project is allowed.")
            sys.exit(1)
            
        print(f"\n[INFO] Starting approval workflow for Task[{task_id}]...")
        
        # Retrieve latest review details
        from scripts.repair_prompt_builder import find_latest_review_report
        latest_review = find_latest_review_report(task_id)
        score = latest_review.get("score", 100) if latest_review else 100
        version = os.path.basename(latest_review.get("_filepath", "v1.json")).replace("review_", "").replace(".json", "") if latest_review else "v1"
        if not latest_review:
            # Fallback if no report in files
            version = "v1"
            
        # 1. Transition status to approved
        update_task_status(task_id, "approved", tasks_dir)
        target_task["status"] = "approved"
        sync_task_to_db(target_task, project_meta)
        
        # 2. Record approval in database
        record_approval_event(task_id, "approved", "human_admin", score, version)
        
        # 3. Create lock in workspace_locks
        acquire_workspace_lock(project_id, task_id)
        
        # 4. Copy generated code to staging area
        from scripts.workspace_manager import copy_to_staging
        try:
            staging_path = copy_to_staging(task_id, project_meta)
        except Exception as e:
            print(f"\n[ERROR] Workspace staging failed: {str(e)}")
            sys.exit(1)
            
        # 5. Transition status to staged
        update_task_status(task_id, "staged", tasks_dir)
        target_task["status"] = "staged"
        sync_task_to_db(target_task, project_meta)
        
        print(f"\n[SUCCESS] Task[{task_id}] approved and staged successfully.")
        print(f"[SUCCESS] Code copied to staging: {staging_path}")
        print(f"[SUCCESS] Workspace lock established for Project[{project_id}].")
        sys.exit(0)
        
    # Reject task
    elif args.reject_task:
        task_id = args.reject_task
        tasks_dir = os.path.join(runner.project_root, "tasks")
        projects_dir = os.path.join(runner.project_root, "projects")
        
        # Load tasks
        tasks = load_tasks(tasks_dir)
        target_task = None
        for t in tasks:
            if t["task_id"] == task_id:
                target_task = t
                break
                
        if not target_task:
            print(f"\n[ERROR] Task with ID '{task_id}' not found.")
            sys.exit(1)
            
        # Validate status
        current_status = target_task.get("status")
        if current_status != "awaiting_approval":
            print(f"\n[ERROR] Cannot reject Task[{task_id}]. Current status is '{current_status}', but it must be 'awaiting_approval'.")
            sys.exit(1)
            
        project_id = target_task["project_id"]
        project_meta = find_project_by_id(project_id, projects_dir)
        if not project_meta:
            print(f"\n[ERROR] Project referenced by Task[{task_id}] not found.")
            sys.exit(1)
            
        print(f"\n[INFO] Starting rejection workflow for Task[{task_id}]...")
        
        # Retrieve latest review details
        from scripts.repair_prompt_builder import find_latest_review_report
        latest_review = find_latest_review_report(task_id)
        score = latest_review.get("score", 0) if latest_review else 0
        version = os.path.basename(latest_review.get("_filepath", "v1.json")).replace("review_", "").replace(".json", "") if latest_review else "v1"
        if not latest_review:
            version = "v1"
            
        # 1. Transition status to rejected
        update_task_status(task_id, "rejected", tasks_dir)
        target_task["status"] = "rejected"
        sync_task_to_db(target_task, project_meta)
        
        # 2. Record rejection in DB
        record_approval_event(task_id, "rejected", "human_admin", score, version)
        
        # 3. Route task back into the repair loop (transition to repairing)
        update_task_status(task_id, "repairing", tasks_dir)
        target_task["status"] = "repairing"
        sync_task_to_db(target_task, project_meta)
        
        print(f"\n[SUCCESS] Task[{task_id}] rejected. Status set to 'repairing' for code repair cycles.")
        sys.exit(0)
        
    # Merge task staged code
    elif args.merge_task:
        task_id = args.merge_task
        tasks_dir = os.path.join(runner.project_root, "tasks")
        
        # Load tasks
        tasks = load_tasks(tasks_dir)
        target_task = None
        for t in tasks:
            if t["task_id"] == task_id:
                target_task = t
                break
                
        if not target_task:
            print(f"\n[ERROR] Task with ID '{task_id}' not found.")
            sys.exit(1)
            
        # Validate status: Must be exactly 'staged'
        current_status = target_task.get("status")
        if current_status != "staged":
            print(f"\n[ERROR] Cannot merge Task[{task_id}]. Current status is '{current_status}', but it must be 'staged'.")
            sys.exit(1)
            
        print(f"\n[INFO] Launching merge pipeline for Task[{task_id}] (Mock Mode: {args.mock})...")
        from scripts.merge_manager import merge_and_release
        success = merge_and_release(task_id, mock_git=args.mock)
        
        if success:
            print(f"\n[SUCCESS] Merge finished. Branch committed, snapshots created, lock released.")
            sys.exit(0)
        else:
            print(f"\n[FAILED] Merge manager execution failed. Check logs for details.")
            sys.exit(1)
            
    # Rollback task merge
    elif args.rollback_task:
        task_id = args.rollback_task
        print(f"\n[INFO] Launching rollback pipeline for Task[{task_id}] (Mock Mode: {args.mock})...")
        from scripts.merge_manager import rollback_merge
        success = rollback_merge(task_id, mock_git=args.mock)
        
        if success:
            print(f"\n[SUCCESS] Rollback completed successfully. Workspace reverted.")
            sys.exit(0)
        else:
            print(f"\n[FAILED] Rollback execution failed. Check logs for details.")
            sys.exit(1)
            
    # Task Queue Order / Next Task
    elif args.next_task:
        tasks_dir = os.path.join(runner.project_root, "tasks")
        from scripts.task_orchestrator import get_next_runnable_task
        
        next_runnable = get_next_runnable_task(tasks_dir)
        if next_runnable:
            print(f"\n--- NEXT RUNNABLE TASK ---")
            print(f"Task ID:     {next_runnable['task_id']}")
            print(f"Title:       {next_runnable['title']}")
            print(f"Priority:    {str(next_runnable['priority']).upper()}")
            print(f"Project ID:  {next_runnable['project_id']}")
            print(f"Description: {next_runnable['description']}")
            print(f"Depends On:  {', '.join(next_runnable['depends_on']) if next_runnable['depends_on'] else 'None'}")
            print("-" * 30 + "\n")
            sys.exit(0)
        else:
            print("\nNo runnable pending tasks found.\n")
            sys.exit(0)
            
    else:
        # Standard status dashboard display
        runner.display_dashboard()

if __name__ == "__main__":
    main()
