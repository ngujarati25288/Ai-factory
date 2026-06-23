import os
import subprocess
import sys
import hashlib
from datetime import datetime

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from scripts.logger import log_system_info, log_error

def run_git_cmd(repo_path: str, args: list[str]) -> tuple[int, str, str]:
    """Helper to execute git commands in the specified workspace path."""
    try:
        # Standardize executing commands in directory
        result = subprocess.run(
            ["git"] + args,
            cwd=repo_path,
            capture_output=True,
            text=True,
            check=False
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except Exception as e:
        return -1, "", str(e)

def is_git_repo(path: str) -> bool:
    """Checks if a directory is a Git repository."""
    code, stdout, stderr = run_git_cmd(path, ["status"])
    return code == 0

def initialize_git_repo(path: str) -> bool:
    """Initializes a new git repository in the workspace path if not already present."""
    if is_git_repo(path):
        return True
        
    log_system_info(f"GitAutomation: Initializing new Git repository at {path}")
    code, stdout, stderr = run_git_cmd(path, ["init"])
    if code == 0:
        # Set up an initial commit to avoid committing task branches to an empty repo
        with open(os.path.join(path, ".gitignore"), "w", encoding="utf-8") as f:
            f.write("*.log\n*.db\n")
        run_git_cmd(path, ["add", "."])
        run_git_cmd(path, ["commit", "-m", "Initial commit on main branch"])
        return True
    else:
        log_error("GitAutomation", f"Failed to initialize repository: {stderr}")
        return False

def get_current_branch(path: str) -> str:
    """Returns the name of the active Git branch."""
    code, stdout, stderr = run_git_cmd(path, ["branch", "--show-current"])
    if code == 0:
        return stdout
    return "unknown"

def create_git_branch(path: str, branch_name: str, mock: bool = False) -> bool:
    """Checks out a new task branch. Creates it if it does not exist."""
    if mock:
        log_system_info(f"GitAutomation [MOCK]: Checked out new branch '{branch_name}' at {path}.")
        return True
        
    if not initialize_git_repo(path):
        return False
        
    log_system_info(f"GitAutomation: Checking out branch '{branch_name}' in workspace {path}")
    
    # Try checking out branch (if it already exists)
    code, stdout, stderr = run_git_cmd(path, ["checkout", branch_name])
    if code == 0:
        return True
        
    # If checkout failed, create and checkout new branch
    code, stdout, stderr = run_git_cmd(path, ["checkout", "-b", branch_name])
    if code == 0:
        return True
        
    log_error("GitAutomation", f"Failed to check out branch '{branch_name}': {stderr}")
    return False

def commit_changes(path: str, message: str, mock: bool = False) -> str:
    """
    Stages all modified files and commits them to the active branch.
    Safeguard: Rejects committing if the current active branch is 'main' or 'master'.
    Returns the commit hash on success, or raises ValueError/RuntimeError on failures.
    """
    if mock:
        # Generate a mock commit hash using SHA-1 based on message and time
        hash_seed = f"{message}-{datetime.now().isoformat()}"
        mock_hash = hashlib.sha1(hash_seed.encode("utf-8")).hexdigest()
        log_system_info(f"GitAutomation [MOCK]: Staged all files and committed to branch with message: '{message}'. Hash: {mock_hash}")
        return mock_hash
        
    if not is_git_repo(path):
        raise RuntimeError(f"Path is not a Git repository: {path}")
        
    # Safeguard check: Block direct commits to master/main
    current_branch = get_current_branch(path).strip()
    if current_branch in ["main", "master", "unknown"]:
        raise ValueError(f"CRITICAL SAFEGUARD: Direct commits to '{current_branch}' branch are strictly forbidden!")
        
    # Stage all files
    add_code, add_out, add_err = run_git_cmd(path, ["add", "."])
    if add_code != 0:
        raise RuntimeError(f"Failed to stage files: {add_err}")
        
    # Commit changes
    commit_code, commit_out, commit_err = run_git_cmd(path, ["commit", "-m", message])
    if commit_code != 0:
        # Check if there was nothing to commit
        if "nothing to commit" in commit_out or "nothing to commit" in commit_err:
            log_system_info("GitAutomation: Nothing to commit, workspace is clean.")
            # Get latest commit hash
            hash_code, hash_out, hash_err = run_git_cmd(path, ["rev-parse", "HEAD"])
            return hash_out
        raise RuntimeError(f"Failed to commit changes: {commit_err}")
        
    # Retrieve the new commit hash
    hash_code, hash_out, hash_err = run_git_cmd(path, ["rev-parse", "HEAD"])
    if hash_code == 0:
        log_system_info(f"GitAutomation: Committed changes successfully. Commit Hash: {hash_out}")
        return hash_out
        
    raise RuntimeError(f"Failed to retrieve commit hash: {hash_err}")

def revert_commit(path: str, commit_hash: str, mock: bool = False) -> bool:
    """
    Reverts the changes introduced by a specific commit hash.
    For Phase 6, we execute a 'git revert' or a hard reset to the previous state.
    """
    if mock:
        log_system_info(f"GitAutomation [MOCK]: Reverted commit '{commit_hash}' in workspace {path}.")
        return True
        
    if not is_git_repo(path):
        return False
        
    log_system_info(f"GitAutomation: Reverting commit '{commit_hash}' in workspace {path}")
    
    # We run 'git revert' to create a revert commit (clean and preserves git history)
    # --no-edit bypasses launching interactive editor for commit message
    code, stdout, stderr = run_git_cmd(path, ["revert", "--no-edit", commit_hash])
    if code == 0:
        log_system_info(f"GitAutomation: Successfully reverted commit '{commit_hash}'")
        return True
        
    log_error("GitAutomation", f"Failed to revert commit '{commit_hash}': {stderr}")
    return False

if __name__ == "__main__":
    print("Testing Git Automation...")
    # Test mock modes
    mock_hash = commit_changes("c:/dummy", "feat: test", mock=True)
    print("Mock commit hash:", mock_hash)
