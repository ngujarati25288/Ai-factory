import os
import sys

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from scripts.logger import log_review, log_error

def save_task_review(task_id: str, version: str, content: str) -> str:
    """
    Saves a review markdown document for a specific task under reviews/TASK-ID/review_<version>.md.
    Example output path: reviews/task_001/review_v1.md
    """
    # Create the task-specific directory under reviews/
    reviews_dir = os.path.join(PROJECT_ROOT, "reviews", task_id)
    os.makedirs(reviews_dir, exist_ok=True)
    
    # Standardized version name format (e.g. v1, v2, v1.0)
    version_clean = version.lower() if version.lower().startswith("v") else f"v{version}"
    filename = f"review_{version_clean}.md"
    filepath = os.path.join(reviews_dir, filename)
    
    try:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        log_review(task_id, version_clean, f"Saved review successfully at: reviews/{task_id}/{filename}")
        return filepath
    except Exception as e:
        log_error("ReviewManager", f"Failed to save review for Task[{task_id}] version[{version_clean}]", e)
        raise e

if __name__ == "__main__":
    print("Testing Review Manager...")
    test_content = """# Code Review for Task 001 - Database Schema Setup

- Status: APPROVED
- Date: 2026-06-23

## Summary
The SQLite connection foundation is correctly established. Schema tables for projects, tasks, reviews, and logs are in place.

## Recommendations
No immediate recommendations for Phase 1.
"""
    try:
        path = save_task_review("task_001", "v1", test_content)
        print(f"Sample review written to: {path}")
    except Exception as err:
        print("Error saving sample review:", err)
