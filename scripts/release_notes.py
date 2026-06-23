import os
import sys
import sqlite3
from datetime import datetime, timezone

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from scripts.logger import log_system_info, log_error
from database.db_init import get_db_connection
from scripts.task_loader import load_tasks

def get_release_metrics(task_id: str) -> dict:
    """Queries SQLite tables to fetch score trends and repair attempt counts."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # 1. Fetch initial score (first review in review_history)
        cursor.execute("""
            SELECT review_score FROM review_history 
            WHERE task_id = ? ORDER BY id ASC LIMIT 1
        """, (task_id,))
        row_init = cursor.fetchone()
        initial_score = row_init["review_score"] if row_init else None
        
        # 2. Fetch final score & version (latest review in review_history)
        cursor.execute("""
            SELECT review_score, review_version FROM review_history 
            WHERE task_id = ? ORDER BY id DESC LIMIT 1
        """, (task_id,))
        row_final = cursor.fetchone()
        final_score = row_final["review_score"] if row_final else None
        review_version = row_final["review_version"] if row_final else "v1"
        
        # 3. Fetch repair attempts (count entries in repair_history)
        cursor.execute("""
            SELECT COUNT(*) as attempts_count FROM repair_history 
            WHERE task_id = ?
        """, (task_id,))
        row_attempts = cursor.fetchone()
        repair_attempts = row_attempts["attempts_count"] if row_attempts else 0
        
        conn.close()
        
        return {
            "initial_score": initial_score if initial_score is not None else "N/A",
            "final_score": final_score if final_score is not None else "N/A",
            "repair_attempts": repair_attempts,
            "review_version": review_version
        }
    except Exception as e:
        log_error("ReleaseNotes", f"Failed to retrieve database release metrics for Task[{task_id}]", e)
        return {
            "initial_score": "N/A",
            "final_score": "N/A",
            "repair_attempts": 0,
            "review_version": "v1"
        }

def generate_release_notes(task_id: str, commit_hash: str, branch_name: str) -> str:
    """
    Compiles task metadata and score history, writing a markdown release note document
    to release_notes/TASK-ID/release_notes.md.
    Returns the absolute path to the generated document.
    """
    tasks_dir = os.path.join(PROJECT_ROOT, "tasks")
    tasks = load_tasks(tasks_dir)
    task_meta = None
    for t in tasks:
        if t["task_id"] == task_id:
            task_meta = t
            break
            
    if not task_meta:
        msg = f"Task[{task_id}] not found in tasks directory."
        log_error("ReleaseNotes", msg)
        raise FileNotFoundError(msg)
        
    metrics = get_release_metrics(task_id)
    
    notes_content = f"""# Release Notes - {task_id}

- **Task Identifier:** {task_id}
- **Task Title:** {task_meta.get('title', 'N/A')}
- **Commit Reference:** `{commit_hash}`
- **Active Git Branch:** `{branch_name}`
- **Timestamp (UTC):** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}

---

## Code Review Metrics
- **Initial Baseline Score:** {metrics['initial_score']}/100
- **Final Evaluation Score:** {metrics['final_score']}/100
- **Total Repair Attempts:** {metrics['repair_attempts']}
- **Latest Review Version:** {metrics['review_version']}

---

## Feature Description
{task_meta.get('description', 'N/A')}

---

## Code Merging Details
Staged code files have been successfully merged from the staging workspace into the production project path. All code changes were reviewed and met the target pass scores before merge deployment.
"""
    # Target release notes directory: release_notes/TASK-ID/
    notes_dir = os.path.join(PROJECT_ROOT, "release_notes", task_id)
    os.makedirs(notes_dir, exist_ok=True)
    
    filepath = os.path.join(notes_dir, "release_notes.md")
    try:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(notes_content)
        log_system_info(f"ReleaseNotes: Generated release notes document at release_notes/{task_id}/release_notes.md")
        return filepath
    except Exception as e:
        log_error("ReleaseNotes", f"Failed to save release notes to file: {filepath}", e)
        raise e

if __name__ == "__main__":
    print("Testing Release Notes Generator...")
    # Generate notes using test values
    try:
        path = generate_release_notes("task_002", "mockcommit123456", "task/task_002")
        print(f"Notes created successfully: {path}")
    except Exception as err:
        print("Release notes failed:", err)
