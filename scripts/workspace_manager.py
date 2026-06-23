import os
import shutil
import sys

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from scripts.logger import log_system_info, log_error

def validate_workspace(path: str) -> bool:
    """
    Verifies that the workspace path exists (or can be created) and is writable.
    """
    if not path or not isinstance(path, str):
        return False
    try:
        os.makedirs(path, exist_ok=True)
        # Test write capability
        temp_file = os.path.join(path, ".write_test")
        with open(temp_file, 'w', encoding='utf-8') as f:
            f.write("test")
        os.remove(temp_file)
        return True
    except Exception as e:
        log_error("WorkspaceManager", f"Workspace validation failed for path: {path}", e)
        return False

def copy_to_staging(task_id: str, project_meta: dict) -> str:
    """
    Copies generated code from generated_code/TASK-ID/ to {workspace_path}/staging/{task_id}/.
    Returns the absolute path to the staging directory on success.
    """
    workspace_path = project_meta.get("workspace_path")
    if not workspace_path:
        msg = f"Project metadata for Project[{project_meta.get('project_id')}] does not specify 'workspace_path'."
        log_error("WorkspaceManager", msg)
        raise ValueError(msg)
        
    if not validate_workspace(workspace_path):
        msg = f"Staging workspace path '{workspace_path}' is invalid or not writable."
        log_error("WorkspaceManager", msg)
        raise ValueError(msg)
        
    src_dir = os.path.join(PROJECT_ROOT, "generated_code", task_id)
    if not os.path.exists(src_dir):
        msg = f"No generated code found for Task[{task_id}] at: {src_dir}"
        log_error("WorkspaceManager", msg)
        raise FileNotFoundError(msg)
        
    # Target staging path: {workspace_path}/staging/{task_id}
    staging_dir = os.path.join(workspace_path, "staging", task_id).replace("\\", "/")
    
    try:
        shutil.copytree(src_dir, staging_dir, dirs_exist_ok=True)
        log_system_info(f"WorkspaceManager: Code for Task[{task_id}] copied to staging area: {staging_dir}")
        return staging_dir
    except Exception as e:
        log_error("WorkspaceManager", f"Failed to copy files to staging target: {staging_dir}", e)
        raise e

if __name__ == "__main__":
    print("Testing Workspace Manager...")
    dummy_meta = {
        "project_id": "test_proj",
        "workspace_path": os.path.join(PROJECT_ROOT, "workspace_staging", "test_proj")
    }
    # Ensure generated code dummy folder exists
    dummy_gen = os.path.join(PROJECT_ROOT, "generated_code", "task_test")
    os.makedirs(dummy_gen, exist_ok=True)
    with open(os.path.join(dummy_gen, "test.txt"), "w") as f:
        f.write("hello staging")
        
    try:
        path = copy_to_staging("task_test", dummy_meta)
        print(f"Code copied to staging: {path}")
        # Clean up
        shutil.rmtree(dummy_gen)
        shutil.rmtree(dummy_meta["workspace_path"])
    except Exception as err:
        print("Staging copy failed:", err)
