import os
import json
import sys
import argparse
from datetime import datetime

# Import modular components
from scripts.logger import log_system_info, log_system_warning, log_error
from scripts.project_loader import get_project_metadata
from scripts.task_loader import load_tasks, get_pending_tasks, get_runnable_tasks
from database.db_init import init_database, DEFAULT_DB_PATH

REQUIRED_DIRECTORIES = [
    "projects",
    "tasks",
    "prompts",
    "reviews",
    "responses",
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
        print("          AI SOFTWARE DEVELOPMENT FACTORY - PHASE 2")
        print("=" * 60)
        
        # System Config Status
        print("\n--- SYSTEM CONFIGURATION ---")
        print(f"Project Name:      {self.config.get('project_name', 'N/A')}")
        print(f"Version:           {self.config.get('version', 'N/A')}")
        print(f"Provider:          {self.config.get('provider', 'N/A')}")
        print(f"Model:             {self.config.get('model', 'N/A')}")
        print(f"Temperature:       {self.config.get('temperature', 0.2)}")
        print(f"Max Tokens:        {self.config.get('max_tokens', 4096)}")
        print(f"Auto Commit:       {self.config.get('auto_commit', False)}")
        print(f"Auto File Replace: {self.config.get('auto_file_replace', False)}")
        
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

        # Scan Tasks
        tasks_dir = os.path.join(self.project_root, "tasks")
        all_tasks = load_tasks(tasks_dir)
        pending_tasks = get_pending_tasks(tasks_dir)
        runnable_tasks = get_runnable_tasks(tasks_dir)
        
        # Map task ID to its status
        status_map = {t["task_id"]: t["status"] for t in all_tasks}
        
        print(f"\n--- TASK METRICS ---")
        print(f"Total Logged Tasks:  {len(all_tasks)}")
        print(f"Pending Tasks:       {len(pending_tasks)}")
        print(f"Runnable (Ready):    {len(runnable_tasks)}")
        print(f"Blocked Tasks:       {len(pending_tasks) - len(runnable_tasks)}")
        
        print(f"\n--- PENDING TASKS DETAIL ---")
        if not pending_tasks:
            print("No pending tasks found.")
        else:
            for task in pending_tasks:
                is_runnable = task in runnable_tasks
                status_indicator = "[RUNNABLE]" if is_runnable else "[BLOCKED]"
                print(f"\n{status_indicator} Task ID: {task['task_id']}")
                print(f"  Title:        {task['title']}")
                print(f"  Priority:     {task['priority'].upper()}")
                print(f"  Project ID:   {task['project_id']}")
                if task['depends_on']:
                    deps_list = [f"{dep_id} ({status_map.get(dep_id, 'missing')})" for dep_id in task['depends_on']]
                    print(f"  Depends On:   {', '.join(deps_list)}")
                else:
                    print("  Depends On:   None")
                print(f"  Description:  {task['description']}")
                
        print("\n" + "=" * 60 + "\n")

def main():
    parser = argparse.ArgumentParser(description="AI Software Factory CLI Runner")
    parser.add_argument(
        "--run-task", 
        type=str, 
        help="Executes the code generation pipeline for a specific task ID."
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
            "version": "1.1",
            "provider": "deepseek",
            "api_base": "https://api.deepseek.com",
            "model": "deepseek-chat",
            "temperature": 0.2,
            "max_tokens": 4096,
            "auto_commit": False,
            "auto_file_replace": False
        }
        
    # 3. Database Initialization
    runner.init_database_foundation()
    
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
            
        # Verify dependencies: Predecessors must have status == 'completed'
        status_map = {t["task_id"]: t["status"] for t in tasks}
        blocked = False
        unmet_dependencies = []
        for dep_id in target_task.get("depends_on", []):
            dep_status = status_map.get(dep_id, "unknown")
            if dep_status != "completed":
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
            
    else:
        # Standard status dashboard display
        runner.display_dashboard()

if __name__ == "__main__":
    main()
