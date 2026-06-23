import os
import sys

# Ensure parent directory is in sys.path to allow relative/absolute imports if run directly
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPTS_DIR)
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from scripts.logger import log_system_info, log_error
except ImportError:
    def log_system_info(msg): print(f"[INFO] {msg}")
    def log_error(mod, msg, exc=None): print(f"[ERROR] [{mod}] {msg} {exc or ''}")

def parse_file_blocks(text: str) -> list[dict]:
    """
    Parses FILE blocks from LLM raw text content.
    Expects format:
    FILE: relative/path/to/file
    ```language
    code content
    ```
    
    Returns a list of dictionaries:
    [
        {"path": "relative/path/to/file", "content": "code content"}
    ]
    """
    results = []
    lines = text.splitlines()
    
    current_path = None
    in_code_block = False
    code_lines = []
    
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped_line = line.strip()
        
        # Check for file path header
        if stripped_line.upper().startswith("FILE:"):
            # If we were processing a previous file and hit a new FILE line, save it
            if current_path and code_lines:
                results.append({
                    "path": current_path,
                    "content": "\n".join(code_lines) + "\n"
                })
                
            # Extract path and strip any quotes or whitespace
            current_path = stripped_line[5:].strip().strip('"`\' ')
            in_code_block = False
            code_lines = []
            i += 1
            continue
            
        # Read contents if we have an active file path
        if current_path is not None:
            # Handle start/end of markdown code blocks
            if stripped_line.startswith("```"):
                if not in_code_block:
                    in_code_block = True
                else:
                    # Reached closing code fence
                    results.append({
                        "path": current_path,
                        "content": "\n".join(code_lines) + "\n"
                    })
                    current_path = None
                    in_code_block = False
                    code_lines = []
            else:
                if in_code_block:
                    code_lines.append(line)
        i += 1
        
    # Catch any trailing files not closed explicitly with a markdown block
    if current_path and code_lines:
        results.append({
            "path": current_path,
            "content": "\n".join(code_lines) + "\n"
        })
        
    log_system_info(f"ResponseParser: Parsed {len(results)} file blocks successfully.")
    return results

if __name__ == "__main__":
    print("Testing Response Parser...")
    test_text = """
Some commentary we want to ignore.

FILE: src/index.js
```javascript
console.log("hello index");
```

FILE: src/style.css
```css
body { color: red; }
```
"""
    files = parse_file_blocks(test_text)
    print("Parsed files:")
    for f in files:
        print(f"Path: {f['path']}")
        print(f"Content: {f['content'].strip()}")
        print("-" * 20)
