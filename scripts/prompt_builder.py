import os
import sys

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from scripts.logger import log_error
except ImportError:
    def log_error(mod, msg, exc=None): print(f"[ERROR] [{mod}] {msg} {exc or ''}")

def load_system_prompt() -> str:
    """
    Loads the system prompt from prompts/system_prompt.txt.
    """
    prompt_path = os.path.join(PROJECT_ROOT, "prompts", "system_prompt.txt")
    if not os.path.exists(prompt_path):
        msg = f"System prompt template not found at {prompt_path}"
        log_error("PromptBuilder", msg)
        raise FileNotFoundError(msg)
        
    try:
        with open(prompt_path, 'r', encoding='utf-8') as f:
            return f.read().strip()
    except Exception as e:
        log_error("PromptBuilder", f"Failed to read system prompt file", e)
        raise e

def build_user_prompt(project_meta: dict, task_meta: dict) -> str:
    """
    Combines project and task metadata to form the user prompt.
    """
    if not project_meta:
        project_meta = {}
    if not task_meta:
        task_meta = {}
        
    tech_stack_str = ", ".join(project_meta.get("tech_stack", [])) if isinstance(project_meta.get("tech_stack"), list) else str(project_meta.get("tech_stack", "N/A"))
    
    user_prompt = f"""### PROJECT PROFILE
Name: {project_meta.get('name', 'N/A')}
Tech Stack: {tech_stack_str}
Description: {project_meta.get('description', 'N/A')}

### TASK TO EXECUTE
Task ID: {task_meta.get('task_id', 'N/A')}
Title: {task_meta.get('title', 'N/A')}
Priority: {task_meta.get('priority', 'medium').upper()}
Description: {task_meta.get('description', 'N/A')}
Dependencies: {', '.join(task_meta.get('depends_on', [])) if task_meta.get('depends_on') else 'None'}

Please generate all required files to fulfill this task. Ensure you output them in the exact format specified by the system prompt.
"""
    return user_prompt.strip()

if __name__ == "__main__":
    print("Testing Prompt Builder...")
    try:
        sys_p = load_system_prompt()
        print(f"System prompt loaded ({len(sys_p)} chars).")
        
        proj = {"name": "Test Project", "tech_stack": ["React", "CSS"], "description": "A test web application"}
        tsk = {"task_id": "TSK-001", "title": "Add Button", "description": "Create a button component", "priority": "high", "depends_on": []}
        user_p = build_user_prompt(proj, tsk)
        print("User prompt built:\n", user_p)
    except Exception as err:
        print("Test failed:", err)
