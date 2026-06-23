import os
import sys
import json
from datetime import datetime, timezone

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from scripts.logger import log_system_info, log_review, log_error, log_task
from scripts.task_loader import load_tasks, update_task_status
from scripts.project_loader import load_project
from scripts.llm_client import call_llm
from database.db_init import get_db_connection
from scripts.generator import find_project_by_id, sync_task_to_db

def load_review_system_prompt() -> str:
    """Loads the review system prompt from prompts/review_system_prompt.txt."""
    prompt_path = os.path.join(PROJECT_ROOT, "prompts", "review_system_prompt.txt")
    if not os.path.exists(prompt_path):
        msg = f"Review system prompt template not found at {prompt_path}"
        log_error("ReviewEngine", msg)
        raise FileNotFoundError(msg)
    with open(prompt_path, 'r', encoding='utf-8') as f:
        return f.read().strip()

def load_generated_code(task_id: str) -> dict:
    """Reads all generated code files for the task recursively."""
    gen_dir = os.path.join(PROJECT_ROOT, "generated_code", task_id)
    if not os.path.exists(gen_dir):
        log_error("ReviewEngine", f"No generated code directory found at: {gen_dir}")
        return {}
        
    code_files = {}
    for root, _, files in os.walk(gen_dir):
        for file in files:
            filepath = os.path.join(root, file)
            rel_path = os.path.relpath(filepath, gen_dir).replace("\\", "/")
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    code_files[rel_path] = f.read()
            except Exception as e:
                log_error("ReviewEngine", f"Could not read generated file: {rel_path}", e)
    return code_files

def build_review_user_prompt(project_meta: dict, task_meta: dict, files_content: dict) -> str:
    """Compiles task details and file contents into the reviewer prompt."""
    tech_stack_str = ", ".join(project_meta.get("tech_stack", [])) if isinstance(project_meta.get("tech_stack"), list) else str(project_meta.get("tech_stack"))
    
    prompt = f"""### PROJECT DETAILS
Name: {project_meta.get('name', 'N/A')}
Tech Stack: {tech_stack_str}
Description: {project_meta.get('description', 'N/A')}

### TASK REQUIREMENT DETAILS
Task ID: {task_meta.get('task_id', 'N/A')}
Title: {task_meta.get('title', 'N/A')}
Description: {task_meta.get('description', 'N/A')}
Priority: {task_meta.get('priority', 'medium').upper()}

### AI-GENERATED SOURCE CODE FILES
"""
    if not files_content:
        prompt += "\nNo source code files were generated for this task.\n"
    else:
        for path, content in files_content.items():
            prompt += f"\nFILE: {path}\n```\n{content}\n```\n"
            
    prompt += "\nPlease analyze the code above and output your evaluation report strictly in the requested JSON structure."
    return prompt

def save_raw_review_response(task_id: str, content: str) -> str:
    """Saves raw LLM review response to responses/TASK-ID/review_raw_vX.md."""
    responses_dir = os.path.join(PROJECT_ROOT, "responses", task_id)
    os.makedirs(responses_dir, exist_ok=True)
    
    version = 1
    while True:
        filepath = os.path.join(responses_dir, f"review_raw_v{version}.md")
        if not os.path.exists(filepath):
            break
        version += 1
        
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
        
    log_system_info(f"ReviewEngine: Saved raw review output to responses/{task_id}/review_raw_v{version}.md")
    return filepath

def generate_markdown_report(task_id: str, review_data: dict, pass_score: int = 85) -> str:
    """Compiles a clean markdown representation from the review report dictionary."""
    status_emoji = "🔴 FAIL" if review_data["status"] == "FAIL" else "🟢 PASS"
    
    report_md = f"""# Code Review Report - {task_id}

- **Overall Status:** {status_emoji}
- **Overall Score:** {review_data.get('score', 0)} / 100 (Pass Threshold: {pass_score})
- **Evaluated At:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}

---

## Category Scores

| Category | Score | Status |
|---|---|---|
"""
    scores = review_data.get("category_scores", {})
    for category in ["security", "quality", "architecture", "performance", "database", "error_handling", "requirements"]:
        val = scores.get(category, 0)
        status = "🟢 PASS" if val >= pass_score else "🔴 FAIL"
        report_md += f"| {category.replace('_', ' ').capitalize()} | {val} | {status} |\n"
        
    report_md += """
---

## Identified Issues

"""
    issues = review_data.get("issues", [])
    if not issues:
        report_md += "*No issues identified in this review.*\n"
    else:
        for idx, issue in enumerate(issues, 1):
            severity = issue.get("severity", "medium").upper()
            badge = f"⚠️ {severity}" if severity != "CRITICAL" else "🚨 CRITICAL"
            report_md += f"### {idx}. [{badge}] Category: {issue.get('category', 'general')}\n"
            report_md += f"- **Issue:** {issue.get('message', 'N/A')}\n\n"
            
    report_md += """
---

## Key Strengths

"""
    strengths = review_data.get("strengths", [])
    if not strengths:
        report_md += "*No explicit strengths documented.*\n"
    else:
        for s in strengths:
            report_md += f"- {s}\n"
            
    return report_md

def save_review_reports(task_id: str, review_data: dict, pass_score: int = 85) -> tuple[str, str]:
    """
    Saves JSON and MD reports to review_reports/TASK-ID/review_vX.json and .md.
    Returns filepaths of the saved JSON and MD files.
    """
    reports_dir = os.path.join(PROJECT_ROOT, "review_reports", task_id)
    os.makedirs(reports_dir, exist_ok=True)
    
    version = 1
    while True:
        json_path = os.path.join(reports_dir, f"review_v{version}.json")
        md_path = os.path.join(reports_dir, f"review_v{version}.md")
        if not os.path.exists(json_path) and not os.path.exists(md_path):
            break
        version += 1
        
    # 1. Save JSON Report
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(review_data, f, indent=2)
        
    # 2. Save Markdown Report
    report_md = generate_markdown_report(task_id, review_data, pass_score)
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(report_md)
        
    log_review(task_id, f"v{version}", f"Review reports saved to review_reports/{task_id}/")
    return json_path, md_path

def record_review_history(task_id: str, version: str, status: str, score: int):
    """Inserts a code review record into the SQLite review_history database table."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO review_history (task_id, review_version, review_status, review_score, created_at)
            VALUES (?, ?, ?, ?, ?);
        """, (
            task_id,
            version,
            status,
            score,
            datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        ))
        conn.commit()
        conn.close()
        log_system_info(f"ReviewEngine: Recorded review metrics in DB for Task[{task_id}].")
    except Exception as e:
        log_error("ReviewEngine", f"Failed to save review metrics in DB", e)

def execute_review(task_id: str, mock_mode: bool = False) -> dict:
    """
    Runs the review pipeline on generated code files for the task.
    """
    tasks_dir = os.path.join(PROJECT_ROOT, "tasks")
    projects_dir = os.path.join(PROJECT_ROOT, "projects")
    
    # Load task details
    tasks = load_tasks(tasks_dir)
    task_meta = None
    for t in tasks:
        if t["task_id"] == task_id:
            task_meta = t
            break
            
    if not task_meta:
        log_error("ReviewEngine", f"Task ID {task_id} not found.")
        return None
        
    # Load project details
    project_id = task_meta.get("project_id")
    project_meta = find_project_by_id(project_id, projects_dir)
    if not project_meta:
        log_error("ReviewEngine", f"Project ID {project_id} referenced by Task[{task_id}] not found.")
        return None
        
    # Sync task details in DB
    sync_task_to_db(task_meta, project_meta)
    
    # Load generated files
    files_content = load_generated_code(task_id)
    if not files_content:
        log_review(task_id, "vN/A", "Cannot review task. No code files were generated.", "ERROR")
        return None
        
    log_task(task_id, "Initiating code review pipeline...")
    
    # Build prompt parameters
    system_prompt = load_review_system_prompt()
    user_prompt = build_review_user_prompt(project_meta, task_meta, files_content)
    
    # Resolve provider settings
    config_path = os.path.join(PROJECT_ROOT, "config", "settings.json")
    with open(config_path, 'r', encoding='utf-8') as f:
        settings = json.load(f)
        
    provider = "mock" if mock_mode else settings.get("review_provider", "ollama")
    model = "mock-reviewer" if mock_mode else settings.get("review_model", "qwen2.5-coder:7b")
    
    # Load pass_score threshold from settings
    pass_score = int(settings.get("pass_score", 85))
    
    # Call LLM client
    log_task(task_id, f"Calling reviewer model '{model}' via provider '{provider}'...")
    call_config = settings.copy()
    call_config["provider"] = provider
    call_config["model"] = model
    call_config["task_id"] = task_id
    llm_response = call_llm(provider, system_prompt, user_prompt, call_config)
    
    # Save raw review response
    raw_text = llm_response["text"]
    save_raw_review_response(task_id, raw_text)
    
    # Parse JSON block from output
    try:
        clean_json_text = raw_text.strip()
        if clean_json_text.startswith("```"):
            lines = clean_json_text.splitlines()
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines[-1].strip() == "```":
                lines = lines[:-1]
            clean_json_text = "\n".join(lines).strip()
            
        review_data = json.loads(clean_json_text)
    except Exception as e:
        log_error("ReviewEngine", f"Failed to parse JSON review response: {raw_text}", e)
        review_data = {
            "status": "FAIL",
            "score": 0,
            "category_scores": {"security": 0, "quality": 0, "architecture": 0, "performance": 0, "database": 0, "error_handling": 0, "requirements": 0},
            "issues": [{"severity": "critical", "category": "requirements", "message": f"Review response formatting error. Could not parse JSON: {str(e)}"}],
            "strengths": []
        }
        
    # Enforce MANDATORY PASS override logic:
    # 1. Any issue with critical severity forces FAIL.
    # 2. Overall score < pass_score forces FAIL.
    has_critical = False
    issues = review_data.get("issues", [])
    for issue in issues:
        if issue.get("severity", "").strip().lower() == "critical":
            has_critical = True
            break
            
    overall_score = review_data.get("score", 0)
    
    if has_critical or overall_score < pass_score:
        review_data["status"] = "FAIL"
        log_task(task_id, f"Review evaluated as FAIL (Score: {overall_score}, Critical Issues: {has_critical}, Pass Score: {pass_score}).")
    else:
        review_data["status"] = "PASS"
        log_task(task_id, f"Review evaluated as PASS (Score: {overall_score}, Pass Score: {pass_score}).")
        
    # Save Reports (.json and .md) using settings-defined pass score
    json_path, md_path = save_review_reports(task_id, review_data, pass_score)
    
    # Resolve version from filename
    version_str = os.path.basename(json_path).replace("review_", "").replace(".json", "")
    
    # Record database history
    record_review_history(
        task_id=task_id,
        version=version_str,
        status=review_data["status"],
        score=review_data["score"]
    )
    
    # Sync API usage
    try:
        from scripts.generator import record_api_usage
        record_api_usage(
            task_id=task_id,
            provider=provider,
            model=model,
            prompt_tokens=llm_response["prompt_tokens"],
            completion_tokens=llm_response["completion_tokens"],
            total_tokens=llm_response["total_tokens"]
        )
    except Exception as e:
        log_error("ReviewEngine", "Failed to record reviewer API usage in DB", e)
        
    return review_data

if __name__ == "__main__":
    print("Testing Review Engine in mock mode...")
    res = execute_review("task_001", mock_mode=True)
    if res:
        print("Review completed. Status:", res["status"], "Score:", res["score"])
    else:
        print("Review failed to execute.")
