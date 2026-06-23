import os
import sys
import json
from datetime import datetime, timezone

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from scripts.logger import log_system_info, log_error

def find_latest_review_report(task_id: str) -> dict:
    """Reads the latest review JSON report file for the given task_id."""
    reports_dir = os.path.join(PROJECT_ROOT, "review_reports", task_id)
    if not os.path.exists(reports_dir):
        return None
        
    # Find all json review files
    files = [f for f in os.listdir(reports_dir) if f.startswith("review_v") and f.endswith(".json")]
    if not files:
        return None
        
    # Sort files by version number
    def get_version(filename):
        try:
            return int(filename.replace("review_v", "").replace(".json", ""))
        except ValueError:
            return 0
            
    files.sort(key=get_version)
    latest_file = files[-1]
    filepath = os.path.join(reports_dir, latest_file)
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        log_error("RepairPromptBuilder", f"Failed to read review report file: {filepath}", e)
        return None

def build_repair_prompt_markdown(task_id: str, review_data: dict) -> str:
    """Generates the markdown repair prompt text from code review data."""
    score = review_data.get("score", 0)
    status = review_data.get("status", "FAIL")
    
    prompt_md = f"""# Code Repair Instructions - {task_id}

Your previous code generation for task **{task_id}** did NOT pass the code review guidelines.
- **Evaluation Status:** {status}
- **Evaluation Score:** {score} / 100
- **Generated At:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}

Please update the generated code to fix the issues listed below.

---

## Issues to Repair

"""
    issues = review_data.get("issues", [])
    
    # Group issues by severity
    severity_order = ["critical", "high", "medium", "low"]
    grouped_issues = {s: [] for s in severity_order}
    
    for issue in issues:
        sev = issue.get("severity", "medium").lower()
        if sev not in grouped_issues:
            grouped_issues["low"].append(issue)
        else:
            grouped_issues[sev].append(issue)
            
    has_issues = False
    for sev in severity_order:
        sev_list = grouped_issues[sev]
        if sev_list:
            has_issues = True
            emoji = "🚨" if sev == "critical" else "⚠️" if sev == "high" else "📌" if sev == "medium" else "ℹ️"
            prompt_md += f"### {emoji} {sev.upper()} SEVERITY ISSUES\n\n"
            for item in sev_list:
                prompt_md += f"- **[{item.get('category', 'general').upper()}]**: {item.get('message', 'N/A')}\n"
            prompt_md += "\n"
            
    if not has_issues:
        prompt_md += "No issues identified to repair. Code is ready for completion.\n\n"
        
    prompt_md += """---

## Strengths to Preserve

"""
    strengths = review_data.get("strengths", [])
    if not strengths:
        prompt_md += "*No explicit strengths documented.*\n"
    else:
        for s in strengths:
            prompt_md += f"- {s}\n"
            
    prompt_md += """
---

## Response Formatting Rule
You must output the corrected, fully-implemented source code files using the exact format from your system prompt.
Format reminder:
FILE: path/to/file
```language
CODE HERE
```

Do not output any additional commentary. Output ONLY the file blocks.
"""
    return prompt_md

def create_repair_prompt(task_id: str, review_data: dict = None) -> str:
    """
    Orchestrates building and saving the repair prompt file.
    If review_data is not provided, it attempts to load the latest json report from review_reports/TASK-ID.
    Saves the prompt to repair_prompts/TASK-ID/repair_vX.md.
    Returns the filepath of the generated prompt, or None if failed.
    """
    if not review_data:
        review_data = find_latest_review_report(task_id)
        
    if not review_data:
        log_error("RepairPromptBuilder", f"No review report found for Task[{task_id}]. Cannot build repair prompt.")
        return None
        
    # Check if we actually need a repair prompt (i.e. status is FAIL)
    if review_data.get("status") != "FAIL":
        log_system_info(f"RepairPromptBuilder: Task[{task_id}] has status PASS. Skipping repair prompt generation.")
        return None
        
    # Generate prompt markdown
    prompt_content = build_repair_prompt_markdown(task_id, review_data)
    
    # Save file under repair_prompts/TASK-ID/repair_vX.md
    target_dir = os.path.join(PROJECT_ROOT, "repair_prompts", task_id)
    os.makedirs(target_dir, exist_ok=True)
    
    version = 1
    while True:
        filepath = os.path.join(target_dir, f"repair_v{version}.md")
        if not os.path.exists(filepath):
            break
        version += 1
        
    try:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(prompt_content)
        log_system_info(f"RepairPromptBuilder: Saved repair instructions at: repair_prompts/{task_id}/repair_v{version}.md")
        return filepath
    except Exception as e:
        log_error("RepairPromptBuilder", f"Failed to save repair prompt to file: {filepath}", e)
        return None

if __name__ == "__main__":
    print("Testing Repair Prompt Builder...")
    # Seed mock review data
    mock_data = {
        "status": "FAIL",
        "score": 58,
        "category_scores": {"security": 40, "quality": 70, "architecture": 65, "performance": 80, "database": 50, "error_handling": 60, "requirements": 41},
        "issues": [
            {"severity": "critical", "category": "security", "message": "SQL Injection risk."},
            {"severity": "high", "category": "error_handling", "message": "Missing try/except connection handling."}
        ],
        "strengths": ["Clean layout."]
    }
    path = create_repair_prompt("task_001", mock_data)
    print(f"Mock repair prompt created at: {path}")
