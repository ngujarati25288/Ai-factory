import os
import json
import sys

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from scripts.logger import log_system_info, log_error
except ImportError:
    # Direct execution fallback logging
    def log_system_info(msg): print(f"[INFO] {msg}")
    def log_error(mod, msg, exc=None): print(f"[ERROR] [{mod}] {msg} {exc or ''}")

def validate_project(data: dict) -> bool:
    """
    Validates the structure and mandatory fields of a project metadata dictionary.
    Required keys: project_id, name, tech_stack, status
    """
    required_keys = ["project_id", "name", "tech_stack", "status"]
    
    # 1. Check top-level type
    if not isinstance(data, dict):
        log_error("ProjectLoader", "Project definition must be a JSON object (dict).")
        return False
        
    # 2. Check required keys
    for key in required_keys:
        if key not in data:
            log_error("ProjectLoader", f"Missing mandatory project key: '{key}'")
            return False
            
    # 3. Validate specific field types
    if not isinstance(data["project_id"], str) or not data["project_id"].strip():
        log_error("ProjectLoader", "Field 'project_id' must be a non-empty string.")
        return False
        
    if not isinstance(data["name"], str) or not data["name"].strip():
        log_error("ProjectLoader", "Field 'name' must be a non-empty string.")
        return False
        
    if not isinstance(data["tech_stack"], list):
        log_error("ProjectLoader", "Field 'tech_stack' must be a list of strings.")
        return False
        
    for item in data["tech_stack"]:
        if not isinstance(item, str):
            log_error("ProjectLoader", "All elements of 'tech_stack' must be strings.")
            return False
            
    if not isinstance(data["status"], str) or not data["status"].strip():
        log_error("ProjectLoader", "Field 'status' must be a non-empty string.")
        return False
        
    return True

def load_project(filepath: str) -> dict:
    """
    Loads and validates a project definition JSON file.
    Returns the dictionary metadata if valid, otherwise raises ValueError or returns None.
    """
    if not os.path.exists(filepath):
        msg = f"Project file not found at path: {filepath}"
        log_error("ProjectLoader", msg)
        raise FileNotFoundError(msg)
        
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        if validate_project(data):
            log_system_info(f"Successfully loaded and validated project metadata from {os.path.basename(filepath)}")
            return data
        else:
            msg = f"Validation failed for project file: {filepath}"
            raise ValueError(msg)
            
    except json.JSONDecodeError as jde:
        msg = f"Invalid JSON format in project file: {filepath}"
        log_error("ProjectLoader", msg, jde)
        raise ValueError(msg) from jde
    except Exception as e:
        log_error("ProjectLoader", f"Error loading project file: {filepath}", e)
        raise e

def get_project_metadata(filepath: str) -> dict:
    """
    Convenience wrapper to retrieve project metadata, handling exceptions gracefully.
    Returns None if project loading failed.
    """
    try:
        return load_project(filepath)
    except Exception:
        return None

if __name__ == "__main__":
    # Test script directly if run as main
    print("Testing Project Loader...")
    sample_path = os.path.join(PROJECT_ROOT, "projects", "sample_project.json")
    if os.path.exists(sample_path):
        try:
            proj = load_project(sample_path)
            print("Project Loaded Successfully:", proj)
        except Exception as err:
            print("Error loading:", err)
    else:
        print(f"No sample project found at {sample_path} to test.")
