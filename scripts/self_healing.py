import os
import sys
import json
import shutil
from datetime import datetime, timezone

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from scripts.logger import log_system_info, log_task, log_error
from scripts.task_loader import load_tasks, update_task_status
from scripts.project_loader import load_project
from scripts.prompt_builder import load_system_prompt
from scripts.llm_client import call_llm
from scripts.response_parser import parse_file_blocks
from scripts.review_engine import execute_review, load_review_system_prompt
from scripts.repair_prompt_builder import create_repair_prompt, find_latest_review_report
from database.db_init import get_db_connection
from scripts.generator import find_project_by_id, sync_task_to_db

def backup_generated_code(task_id: str, attempt: int):
    """Backs up current generated files to repair_snapshots/TASK-ID/attempt_X/ before overwriting."""
    src_dir = os.path.join(PROJECT_ROOT, "generated_code", task_id)
    dst_dir = os.path.join(PROJECT_ROOT, "repair_snapshots", task_id, f"attempt_{attempt}")
    
    if not os.path.exists(src_dir):
        log_system_info(f"SelfHealing: No existing generated code for Task[{task_id}] to backup.")
        return
        
    try:
        shutil.copytree(src_dir, dst_dir, dirs_exist_ok=True)
        log_system_info(f"SelfHealing: Backed up code snapshot to repair_snapshots/{task_id}/attempt_{attempt}/")
    except Exception as e:
        log_error("SelfHealing", f"Failed to backup code snapshot for Task[{task_id}] attempt {attempt}", e)

def record_repair_attempt(task_id: str, attempt_number: int, review_score_before: int, review_score_after: int, status: str):
    """Inserts an execution entry in the SQLite repair_history table."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO repair_history (task_id, attempt_number, review_score_before, review_score_after, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?);
        """, (
            task_id,
            attempt_number,
            review_score_before,
            review_score_after,
            status,
            datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        ))
        conn.commit()
        conn.close()
        log_system_info(f"SelfHealing: Recorded repair history entry for Task[{task_id}] attempt {attempt_number} as '{status}'.")
    except Exception as e:
        log_error("SelfHealing", "Failed to record repair history in database", e)

def build_repair_generation_prompt(project_meta: dict, task_meta: dict, current_code_files: dict, repair_instructions: str) -> str:
    """Compiles the prompt to instruct the generator model on how to rewrite and fix code."""
    tech_stack_str = ", ".join(project_meta.get("tech_stack", [])) if isinstance(project_meta.get("tech_stack"), list) else str(project_meta.get("tech_stack"))
    
    prompt = f"""### PROJECT PROFILE
Name: {project_meta.get('name', 'N/A')}
Tech Stack: {tech_stack_str}
Description: {project_meta.get('description', 'N/A')}

### ORIGINAL TASK SPECIFICATION
Task ID: {task_meta.get('task_id', 'N/A')}
Title: {task_meta.get('title', 'N/A')}
Description: {task_meta.get('description', 'N/A')}

### CURRENT GENERATED CODE FILES
"""
    for path, content in current_code_files.items():
        prompt += f"\nFILE: {path}\n```\n{content}\n```\n"
        
    prompt += f"""
### REPAIR INSTRUCTIONS (FROM CODE REVIEW)
{repair_instructions}

Please rewrite the code files to fully resolve all the issues. You must output the entire, corrected file contents for each updated file in the exact output format specified by your system prompt.
"""
    return prompt

def save_raw_repair_response(task_id: str, content: str) -> str:
    """Saves raw repair response to responses/TASK-ID/repair_response_vX.md."""
    responses_dir = os.path.join(PROJECT_ROOT, "responses", task_id)
    os.makedirs(responses_dir, exist_ok=True)
    
    version = 1
    while True:
        filepath = os.path.join(responses_dir, f"repair_response_v{version}.md")
        if not os.path.exists(filepath):
            break
        version += 1
        
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
        
    log_system_info(f"SelfHealing: Saved raw repair response output to responses/{task_id}/repair_response_v{version}.md")
    return filepath

def execute_self_healing(task_id: str, mock_mode: bool = False) -> str:
    """
    Orchestrates the main self-healing loop for a failed task.
    Returns the final status of the task.
    """
    tasks_dir = os.path.join(PROJECT_ROOT, "tasks")
    projects_dir = os.path.join(PROJECT_ROOT, "projects")
    
    # 1. Load Configurations
    config_path = os.path.join(PROJECT_ROOT, "config", "settings.json")
    with open(config_path, 'r', encoding='utf-8') as f:
        settings = json.load(f)
        
    pass_score = int(settings.get("pass_score", 85))
    max_repair_attempts = int(settings.get("max_repair_attempts", 3))
    min_score_improvement = int(settings.get("min_score_improvement", 5))
    require_human_approval = bool(settings.get("require_human_approval", True))
    
    generation_provider = "mock" if mock_mode else settings.get("generation_provider", "ollama")
    generation_model = "mock-generator" if mock_mode else settings.get("generation_model", "qwen2.5-coder:7b")
    
    # 2. Load Task
    tasks = load_tasks(tasks_dir)
    task_meta = None
    for t in tasks:
        if t["task_id"] == task_id:
            task_meta = t
            break
            
    if not task_meta:
        log_error("SelfHealing", f"Task ID {task_id} not found.")
        return "failed"
        
    # Get associated project
    project_id = task_meta.get("project_id")
    project_meta = find_project_by_id(project_id, projects_dir)
    if not project_meta:
        log_error("SelfHealing", f"Project ID {project_id} referenced by Task[{task_id}] not found.")
        return "failed"
        
    sync_task_to_db(task_meta, project_meta)
    
    log_task(task_id, f"Initiating Self-Healing loop (Max attempts: {max_repair_attempts}, Pass score: {pass_score}, Min Improvement: {min_score_improvement}).")
    
    # Loop state
    attempt = 1
    current_status = task_meta["status"]
    
    # Retrieve latest review baseline score
    latest_review = find_latest_review_report(task_id)
    if not latest_review:
        log_task(task_id, "No code review report found. Running initial baseline code review.")
        latest_review = execute_review(task_id, mock_mode)
        
    if not latest_review:
        log_error("SelfHealing", "Baseline code review failed. Cannot run self-healing loop.")
        return "failed"
        
    baseline_score = latest_review.get("score", 0)
    baseline_status = latest_review.get("status", "FAIL")
    
    log_task(task_id, f"Baseline Review: Score = {baseline_score}/100, Status = {baseline_status}")
    
    # Check if task already meets PASS requirements
    # PASS requires: score >= pass_score AND no critical issues (status must be PASS)
    if baseline_status == "PASS" and baseline_score >= pass_score:
        resolved_status = "awaiting_approval" if require_human_approval else "completed"
        log_task(task_id, f"Task already meets passing criteria. Moving to '{resolved_status}'.")
        update_task_status(task_id, resolved_status, tasks_dir)
        task_meta["status"] = resolved_status
        sync_task_to_db(task_meta, project_meta)
        return resolved_status
        
    # Main Healing Loop
    current_score = baseline_score
    
    while attempt <= max_repair_attempts:
        log_task(task_id, f"--- REPAIR LOOP ATTEMPT {attempt} of {max_repair_attempts} ---")
        
        # 3. Create backup snapshot
        backup_generated_code(task_id, attempt)
        
        # 4. Generate repair prompt instructions
        latest_review = find_latest_review_report(task_id)
        repair_filepath = create_repair_prompt(task_id, latest_review)
        
        if not repair_filepath or not os.path.exists(repair_filepath):
            log_error("SelfHealing", "Failed to compile repair prompt instructions.")
            update_task_status(task_id, "failed", tasks_dir)
            return "failed"
            
        with open(repair_filepath, 'r', encoding='utf-8') as f:
            repair_instructions = f.read()
            
        # Load generated files
        from scripts.review_engine import load_generated_code
        generated_files = load_generated_code(task_id)
        
        # Build prompt
        system_prompt = load_system_prompt()
        user_prompt = build_repair_generation_prompt(project_meta, task_meta, generated_files, repair_instructions)
        
        # 5. Transition to generating
        update_task_status(task_id, "generating", tasks_dir)
        task_meta["status"] = "generating"
        sync_task_to_db(task_meta, project_meta)
        
        log_task(task_id, f"Calling generator model '{generation_model}' via provider '{generation_provider}' to apply repairs...")
        call_config = settings.copy()
        call_config["provider"] = generation_provider
        call_config["model"] = generation_model
        call_config["task_id"] = task_id
        llm_response = call_llm(generation_provider, system_prompt, user_prompt, call_config)
        
        # Save raw response
        save_raw_repair_response(task_id, llm_response["text"])
        
        # 7. Parse outputs and overwrite files
        parsed_files = parse_file_blocks(llm_response["text"])
        gen_dir = os.path.join(PROJECT_ROOT, "generated_code", task_id)
        
        for pf in parsed_files:
            relative_path = pf["path"]
            cleaned_rel = relative_path.replace("\\", "/").strip("/")
            output_filepath = os.path.join(gen_dir, cleaned_rel)
            
            os.makedirs(os.path.dirname(output_filepath), exist_ok=True)
            with open(output_filepath, 'w', encoding='utf-8') as f:
                f.write(pf["content"])
            log_task(task_id, f"Overwritten file: generated_code/{task_id}/{cleaned_rel}")
            
        # Record generator API usage
        try:
            from scripts.generator import record_api_usage
            record_api_usage(
                task_id=task_id,
                provider=generation_provider,
                model=generation_model,
                prompt_tokens=llm_response["prompt_tokens"],
                completion_tokens=llm_response["completion_tokens"],
                total_tokens=llm_response["total_tokens"]
            )
        except Exception as e:
            log_error("SelfHealing", "Failed to record generator API usage in DB", e)
            
        # 8. Transition back to reviewing
        update_task_status(task_id, "reviewing", tasks_dir)
        task_meta["status"] = "reviewing"
        sync_task_to_db(task_meta, project_meta)
        
        # 9. Trigger AUTO RE-REVIEW
        log_task(task_id, f"Running auto re-review for attempt {attempt}...")
        new_review = execute_review(task_id, mock_mode)
        
        if not new_review:
            log_error("SelfHealing", "Auto re-review failed to return report. Ending loop.")
            update_task_status(task_id, "failed", tasks_dir)
            return "failed"
            
        new_score = new_review.get("score", 0)
        new_status = new_review.get("status", "FAIL")
        
        log_task(task_id, f"Re-review Result: Score = {new_score}/100, Status = {new_status}")
        
        # 10. Check Score Improvement Stop Condition
        improvement = new_score - current_score
        log_task(task_id, f"Score change: {current_score} -> {new_score} (Improvement: {improvement}, Required min: {min_score_improvement})")
        
        if improvement < min_score_improvement:
            log_task(task_id, f"Score improvement ({improvement}) is less than minimum required ({min_score_improvement}). Stopping repair loop.", "WARNING")
            record_repair_attempt(
                task_id=task_id,
                attempt_number=attempt,
                review_score_before=current_score,
                review_score_after=new_score,
                status="stagnant_improvement"
            )
            update_task_status(task_id, "failed", tasks_dir)
            task_meta["status"] = "failed"
            sync_task_to_db(task_meta, project_meta)
            return "failed"
            
        # Update current score for next iteration checks
        current_score = new_score
        
        # 11. Check if PASS requirements are satisfied
        if new_status == "PASS" and new_score >= pass_score:
            resolved_status = "awaiting_approval" if require_human_approval else "completed"
            log_task(task_id, f"Task successfully repaired! Moving status to '{resolved_status}'.")
            
            record_repair_attempt(
                task_id=task_id,
                attempt_number=attempt,
                review_score_before=latest_review.get("score", 0) if latest_review else baseline_score,
                review_score_after=new_score,
                status="resolved"
            )
            
            update_task_status(task_id, resolved_status, tasks_dir)
            task_meta["status"] = resolved_status
            sync_task_to_db(task_meta, project_meta)
            return resolved_status
            
        else:
            log_task(task_id, f"Attempt {attempt} completed but code still failing review.", "WARNING")
            record_repair_attempt(
                task_id=task_id,
                attempt_number=attempt,
                review_score_before=latest_review.get("score", 0) if latest_review else baseline_score,
                review_score_after=new_score,
                status="failed"
            )
            
        attempt += 1
        
    # Exceeded max attempts
    log_task(task_id, f"Self-healing loop exceeded maximum repair attempts ({max_repair_attempts}) without passing.", "ERROR")
    update_task_status(task_id, "failed", tasks_dir)
    task_meta["status"] = "failed"
    sync_task_to_db(task_meta, project_meta)
    
    # Record max attempts in DB
    record_repair_attempt(
        task_id=task_id,
        attempt_number=max_repair_attempts,
        review_score_before=baseline_score,
        review_score_after=current_score,
        status="max_attempts_reached"
    )
    return "failed"

if __name__ == "__main__":
    print("Testing Self-Healing Loop in mock mode...")
    # Seed mock status
    status = execute_self_healing("task_002", mock_mode=True)
    print("Final status:", status)
