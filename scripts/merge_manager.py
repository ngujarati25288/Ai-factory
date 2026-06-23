import os
import sys
import shutil
import difflib
from datetime import datetime, timezone

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from scripts.logger import log_system_info, log_task, log_error
from scripts.task_loader import load_tasks, update_task_status
from scripts.project_loader import load_project
from scripts.git_automation import create_git_branch, commit_changes, revert_commit
from scripts.release_notes import generate_release_notes
from database.db_init import get_db_connection
from scripts.generator import find_project_by_id, sync_task_to_db

def release_workspace_lock(project_id: str, task_id: str) -> bool:
    """Removes a lock from the workspace_locks database table."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM workspace_locks WHERE project_id = ? AND task_id = ?", (project_id, task_id))
        conn.commit()
        conn.close()
        log_system_info(f"MergeManager: Released workspace lock for Project[{project_id}] Task[{task_id}] in database.")
        return True
    except Exception as e:
        log_error("MergeManager", "Failed to release workspace lock in DB", e)
        return False

def record_merge_history(task_id: str, branch_name: str, commit_hash: str):
    """Logs the branch name and commit hash in the SQLite merge_history table."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO merge_history (task_id, branch_name, commit_hash, merged_at)
            VALUES (?, ?, ?, ?);
        """, (
            task_id,
            branch_name,
            commit_hash,
            datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        ))
        conn.commit()
        conn.close()
        log_system_info(f"MergeManager: Recorded merge history for Task[{task_id}] branch[{branch_name}].")
    except Exception as e:
        log_error("MergeManager", "Failed to record merge history in DB", e)

def generate_merge_preview_report(task_id: str, staging_dir: str, workspace_path: str) -> str:
    """
    Compares staged files with workspace files and compiles a unified diff markdown summary
    written to merge_reports/TASK-ID/merge_preview.md.
    """
    preview_dir = os.path.join(PROJECT_ROOT, "merge_reports", task_id)
    os.makedirs(preview_dir, exist_ok=True)
    report_filepath = os.path.join(preview_dir, "merge_preview.md")
    
    added_files = []
    modified_files = []
    unchanged_files = []
    diffs = {}
    
    # Traverse staging directory recursively
    for root, _, files in os.walk(staging_dir):
        for file in files:
            staged_file_path = os.path.join(root, file)
            # Find path relative to staging_dir
            rel_path = os.path.relpath(staged_file_path, staging_dir).replace("\\", "/")
            workspace_file_path = os.path.join(workspace_path, rel_path)
            
            # Check if file exists in workspace
            if not os.path.exists(workspace_file_path):
                added_files.append(rel_path)
            else:
                # Compare contents
                with open(staged_file_path, 'r', encoding='utf-8') as f:
                    content_staged = f.read()
                with open(workspace_file_path, 'r', encoding='utf-8') as f:
                    content_workspace = f.read()
                    
                if content_staged == content_workspace:
                    unchanged_files.append(rel_path)
                else:
                    modified_files.append(rel_path)
                    # Compute diff
                    diff = difflib.unified_diff(
                        content_workspace.splitlines(),
                        content_staged.splitlines(),
                        fromfile=f"workspace/{rel_path}",
                        tofile=f"staged/{rel_path}"
                    )
                    diffs[rel_path] = "\n".join(diff)
                    
    # Compile markdown text
    report_md = f"""# Merge Preview Report - {task_id}

- **Evaluated At:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}
- **Staging Source:** `{staging_dir}`
- **Workspace Destination:** `{workspace_path}`

---

## Files Summary
- **Added Files:** {len(added_files)}
- **Modified Files:** {len(modified_files)}
- **Unchanged Files:** {len(unchanged_files)}

---

## File Listing

"""
    if added_files:
        report_md += "### [NEW] Added Files:\n"
        for f in added_files:
            report_md += f"- `{f}`\n"
        report_md += "\n"
        
    if modified_files:
        report_md += "### [EDIT] Modified Files:\n"
        for f in modified_files:
            report_md += f"- `{f}`\n"
        report_md += "\n"
        
    report_md += """---

## Detailed Code Diffs

"""
    if not diffs:
        report_md += "*No code changes detected in modified files.*\n"
    else:
        for filepath, diff_text in diffs.items():
            report_md += f"### File: `{filepath}`\n"
            report_md += f"```diff\n{diff_text}\n```\n\n"
            
    with open(report_filepath, 'w', encoding='utf-8') as f:
        f.write(report_md)
        
    log_system_info(f"MergeManager: Generated merge preview report at merge_reports/{task_id}/merge_preview.md")
    return report_filepath

def capture_pre_merge_snapshot(task_id: str, staging_dir: str, workspace_path: str):
    """
    Backs up current workspace files that are about to be overwritten into
    merge_snapshots/TASK-ID/pre_merge/.
    """
    snapshot_dir = os.path.join(PROJECT_ROOT, "merge_snapshots", task_id, "pre_merge")
    
    # Scan files in staging folder that already exist in the workspace path
    for root, _, files in os.walk(staging_dir):
        for file in files:
            staged_file_path = os.path.join(root, file)
            rel_path = os.path.relpath(staged_file_path, staging_dir).replace("\\", "/")
            workspace_file_path = os.path.join(workspace_path, rel_path)
            
            if os.path.exists(workspace_file_path):
                # Copy from workspace to pre_merge snapshot path preserving directory structure
                snapshot_file_path = os.path.join(snapshot_dir, rel_path)
                os.makedirs(os.path.dirname(snapshot_file_path), exist_ok=True)
                shutil.copy2(workspace_file_path, snapshot_file_path)
                
    log_system_info(f"MergeManager: Pre-merge snapshots backed up to merge_snapshots/{task_id}/pre_merge/")

def merge_and_release(task_id: str, mock_git: bool = False) -> bool:
    """
    Orchestrates the Git merge and release sequence for a staged task.
    """
    tasks_dir = os.path.join(PROJECT_ROOT, "tasks")
    projects_dir = os.path.join(PROJECT_ROOT, "projects")
    
    # 1. Load task details
    tasks = load_tasks(tasks_dir)
    target_task = None
    for t in tasks:
        if t["task_id"] == task_id:
            target_task = t
            break
            
    if not target_task:
        log_error("MergeManager", f"Task ID {task_id} not found.")
        return False
        
    project_id = target_task["project_id"]
    project_meta = find_project_by_id(project_id, projects_dir)
    if not project_meta:
        log_error("MergeManager", f"Project referenced by Task[{task_id}] not found.")
        return False
        
    workspace_path = project_meta.get("workspace_path")
    if not workspace_path:
        log_error("MergeManager", f"Project workspace_path is not defined.")
        return False
        
    staging_dir = os.path.join(workspace_path, "staging", task_id).replace("\\", "/")
    if not os.path.exists(staging_dir):
        log_error("MergeManager", f"Staged code directory not found at: {staging_dir}")
        return False
        
    log_task(task_id, "Starting merge process...")
    
    # 2. Set status -> merge_preview
    update_task_status(task_id, "merge_preview", tasks_dir)
    target_task["status"] = "merge_preview"
    sync_task_to_db(target_task, project_meta)
    
    # 3. Create merge preview
    generate_merge_preview_report(task_id, staging_dir, workspace_path)
    
    # 4. Create pre-merge snapshots
    capture_pre_merge_snapshot(task_id, staging_dir, workspace_path)
    
    # 5. Set status -> ready_for_merge
    update_task_status(task_id, "ready_for_merge", tasks_dir)
    target_task["status"] = "ready_for_merge"
    sync_task_to_db(target_task, project_meta)
    
    # 6. Copy files from staging area to actual project workspace root tree
    log_task(task_id, "Merging files from staging into project workspace...")
    try:
        # We copy all staging files to the workspace path directory
        for root, _, files in os.walk(staging_dir):
            for file in files:
                src_file_path = os.path.join(root, file)
                rel_path = os.path.relpath(src_file_path, staging_dir).replace("\\", "/")
                dst_file_path = os.path.join(workspace_path, rel_path)
                
                os.makedirs(os.path.dirname(dst_file_path), exist_ok=True)
                shutil.copy2(src_file_path, dst_file_path)
                
    except Exception as e:
        log_error("MergeManager", "Failed copying staged files to workspace directory", e)
        update_task_status(task_id, "failed", tasks_dir)
        return False
        
    # 7. Git Automations: Create branch task/TASK-ID and commit changes
    branch_name = f"task/{task_id}"
    log_task(task_id, f"Switching to git branch '{branch_name}'...")
    if not create_git_branch(workspace_path, branch_name, mock=mock_git):
        log_error("MergeManager", f"Failed checking out Git branch: {branch_name}")
        update_task_status(task_id, "failed", tasks_dir)
        return False
        
    log_task(task_id, "Committing merged changes in branch...")
    commit_msg = f"feat: {task_id} - {target_task.get('title')}"
    try:
        commit_hash = commit_changes(workspace_path, commit_msg, mock=mock_git)
    except Exception as e:
        log_error("MergeManager", "Git commit failed", e)
        update_task_status(task_id, "failed", tasks_dir)
        return False
        
    # 8. Record merge history details
    record_merge_history(task_id, branch_name, commit_hash)
    
    # 9. Generate Release Notes
    generate_release_notes(task_id, commit_hash, branch_name)
    
    # 10. Release lock in workspace_locks
    release_workspace_lock(project_id, task_id)
    
    # 11. Transition task status -> merged -> completed
    update_task_status(task_id, "merged", tasks_dir)
    target_task["status"] = "merged"
    sync_task_to_db(target_task, project_meta)
    
    update_task_status(task_id, "completed", tasks_dir)
    target_task["status"] = "completed"
    sync_task_to_db(target_task, project_meta)
    
    log_task(task_id, "Task successfully merged and completed.")
    return True

def rollback_merge(task_id: str, mock_git: bool = False) -> bool:
    """
    Rollbacks the merged code by reverting the Git commit hash and releasing locks.
    """
    tasks_dir = os.path.join(PROJECT_ROOT, "tasks")
    projects_dir = os.path.join(PROJECT_ROOT, "projects")
    
    # Load task details
    tasks = load_tasks(tasks_dir)
    target_task = None
    for t in tasks:
        if t["task_id"] == task_id:
            target_task = t
            break
            
    if not target_task:
        log_error("MergeManager", f"Task ID {task_id} not found.")
        return False
        
    project_id = target_task["project_id"]
    project_meta = find_project_by_id(project_id, projects_dir)
    if not project_meta:
        log_error("MergeManager", f"Project referenced by Task[{task_id}] not found.")
        return False
        
    workspace_path = project_meta.get("workspace_path")
    if not workspace_path:
        log_error("MergeManager", f"Project workspace_path is not defined.")
        return False
        
    # Retrieve branch and commit details from merge_history database table
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT branch_name, commit_hash FROM merge_history WHERE task_id = ?", (task_id,))
        row = cursor.fetchone()
        conn.close()
    except Exception as e:
        log_error("MergeManager", "Failed to retrieve merge history from database", e)
        return False
        
    if not row:
        log_error("MergeManager", f"No merge history records found for Task[{task_id}]. Cannot execute rollback.")
        return False
        
    branch_name = row["branch_name"]
    commit_hash = row["commit_hash"]
    
    log_task(task_id, f"Initiating rollback. Reverting Git commit '{commit_hash}' in branch '{branch_name}'...")
    
    # Revert Git commit
    if not revert_commit(workspace_path, commit_hash, mock=mock_git):
        log_error("MergeManager", f"Failed reverting commit hash '{commit_hash}' via Git.")
        return False
        
    # Release lock if still present in workspace_locks
    release_workspace_lock(project_id, task_id)
    
    # Transition task status back to repairing
    update_task_status(task_id, "repairing", tasks_dir)
    target_task["status"] = "repairing"
    sync_task_to_db(target_task, project_meta)
    
    log_task(task_id, "Rollback completed. Task routed back to 'repairing' status.")
    return True
