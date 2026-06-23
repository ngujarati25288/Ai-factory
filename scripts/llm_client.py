import os
import json
import urllib.request
import urllib.error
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

def call_llm(provider: str, system_prompt: str, user_prompt: str, config: dict = None) -> dict:
    """
    Generic provider abstraction to call LLMs.
    Supports 'deepseek' and 'mock' natively. Easy to extend for 'openai', 'claude', 'openrouter'.
    Returns a dictionary:
    {
        "text": str,
        "prompt_tokens": int,
        "completion_tokens": int,
        "total_tokens": int
    }
    """
    if not config:
        config = {}
        
    provider_lower = provider.lower()
    
    # 1. MOCK PROVIDER
    if provider_lower == "mock":
        # Extract Task ID from user prompt
        task_id = "task_001"
        for line in user_prompt.splitlines():
            if "Task ID:" in line:
                task_id = line.split("Task ID:")[-1].strip()
                break
                
        # Check if call is for Code Review or Code Generation/Repair
        if "review" in system_prompt.lower():
            log_system_info(f"LLMClient: Executing mock code review on Task[{task_id}].")
            
            # Check how many reports currently exist to simulate progressive improvements
            reports_dir = os.path.join(PROJECT_ROOT, "review_reports", task_id)
            report_count = 0
            if os.path.exists(reports_dir):
                report_count = len([f for f in os.listdir(reports_dir) if f.endswith(".json")])
                
            # First re-review (Attempt 1): Score improved but still failing (No criticals, score < 85)
            if report_count == 1:
                log_system_info("LLMClient: Simulating Attempt 1 Re-review (FAIL, Score: 75).")
                mock_review_response = """{
  "status": "FAIL",
  "score": 75,
  "category_scores": {
    "security": 80,
    "quality": 75,
    "architecture": 70,
    "performance": 80,
    "database": 70,
    "error_handling": 70,
    "requirements": 80
  },
  "issues": [
    {
      "severity": "high",
      "category": "error_handling",
      "message": "Missing try/except block around the SQLite connection in CustomerPage."
    }
  ],
  "strengths": [
    "Security issues and SQL injection vulnerabilities are resolved.",
    "Modular architecture layout is correct."
  ]
}"""
            # Second re-review (Attempt 2): Score passes threshold (Score >= 85, no criticals)
            elif report_count >= 2:
                log_system_info("LLMClient: Simulating Attempt 2 Re-review (PASS, Score: 90).")
                mock_review_response = """{
  "status": "PASS",
  "score": 90,
  "category_scores": {
    "security": 95,
    "quality": 90,
    "architecture": 90,
    "performance": 90,
    "database": 90,
    "error_handling": 85,
    "requirements": 90
  },
  "issues": [],
  "strengths": [
    "All security risks and missing error handlers are resolved.",
    "Code architecture is modular and clean."
  ]
}"""
            # Initial review: Failing (Critical SQL injection issues, score: 58)
            else:
                log_system_info("LLMClient: Simulating Initial Review (FAIL, Score: 58).")
                mock_review_response = """{
  "status": "FAIL",
  "score": 58,
  "category_scores": {
    "security": 40,
    "quality": 70,
    "architecture": 65,
    "performance": 80,
    "database": 50,
    "error_handling": 60,
    "requirements": 41
  },
  "issues": [
    {
      "severity": "critical",
      "category": "security",
      "message": "Hardcoded database queries are vulnerable to SQL Injection due to lack of parameterization."
    },
    {
      "severity": "high",
      "category": "error_handling",
      "message": "Missing try/except block around the SQLite connection in CustomerPage."
    }
  ],
  "strengths": [
    "Clean folder structures and modular components.",
    "React design parameters are correctly handled."
  ]
}"""
            return {
                "text": mock_review_response,
                "prompt_tokens": 150,
                "completion_tokens": 200,
                "total_tokens": 350
            }
        else:
            # Code Generation / Code Repair Mock
            log_system_info(f"LLMClient: Executing mock code generation/repair on Task[{task_id}].")
            mock_gen_response = """FILE: src/components/Customer.tsx
```tsx
import React from 'react';

export const Customer = () => {
  return (
    <div className="customer-card">
      <h3>Customer Information</h3>
      <p>Loaded from Mock AI Software Factory</p>
    </div>
  );
};
```

FILE: src/pages/CustomerPage.tsx
```tsx
import React from 'react';
import { Customer } from '../components/Customer';

export const CustomerPage = () => {
  try {
    return (
      <div className="page-container">
        <h2>Customer Dashboard</h2>
        <Customer />
      </div>
    );
  } catch (error) {
    console.error("Failed to load dashboard page:", error);
    return <div>Error loading customer dashboard.</div>;
  }
};
```"""
            return {
                "text": mock_gen_response,
                "prompt_tokens": 120,
                "completion_tokens": 250,
                "total_tokens": 370
            }
        
    # 2. DEEPSEEK PROVIDER
    elif provider_lower == "deepseek":
        api_key = os.environ.get("DEEPSEEK_API_KEY")
        if not api_key:
            msg = "DEEPSEEK_API_KEY environment variable not set."
            log_error("LLMClient", msg)
            raise ValueError(msg)
            
        api_base = config.get("api_base", "https://api.deepseek.com").rstrip("/")
        url = f"{api_base}/chat/completions"
        if not url.startswith("http"):
            url = f"https://{url}"
            
        model = config.get("model", "deepseek-chat")
        temperature = float(config.get("temperature", 0.2))
        max_tokens = int(config.get("max_tokens", 4096))
        
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": temperature,
            "max_tokens": max_tokens
        }
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        }
        
        log_system_info(f"LLMClient: Dispatching API request to DeepSeek ({model}) at {url}")
        
        try:
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data, headers=headers, method="POST")
            
            with urllib.request.urlopen(req, timeout=60) as response:
                res_body = response.read().decode("utf-8")
                res_json = json.loads(res_body)
                
                choice = res_json["choices"][0]
                text_content = choice["message"]["content"]
                
                usage = res_json.get("usage", {})
                prompt_tokens = usage.get("prompt_tokens", 0)
                completion_tokens = usage.get("completion_tokens", 0)
                total_tokens = usage.get("total_tokens", 0)
                
                return {
                    "text": text_content,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": total_tokens
                }
                
        except urllib.error.HTTPError as he:
            err_content = he.read().decode("utf-8") if he.fp else ""
            msg = f"HTTP Error {he.code}: {he.reason} | Body: {err_content}"
            log_error("LLMClient", msg)
            raise RuntimeError(msg) from he
        except Exception as e:
            log_error("LLMClient", "Failed calling DeepSeek API", e)
            raise e

    # 2.5. OLLAMA PROVIDER
    elif provider_lower == "ollama":
        import time
        start_time = time.time()
        
        task_id = config.get("task_id", "unknown_task")
        
        # 1. Save complete, uncompressed prompt to responses/TASK-ID/debug_prompt.txt
        debug_prompt_dir = os.path.join(PROJECT_ROOT, "responses", task_id)
        os.makedirs(debug_prompt_dir, exist_ok=True)
        debug_prompt_path = os.path.join(debug_prompt_dir, "debug_prompt.txt")
        try:
            with open(debug_prompt_path, "w", encoding="utf-8") as f:
                f.write(f"=== SYSTEM PROMPT ===\n{system_prompt}\n\n=== USER PROMPT ===\n{user_prompt}\n")
            log_system_info(f"LLMClient: Saved full debug prompt to: responses/{task_id}/debug_prompt.txt")
        except Exception as e:
            log_error("LLMClient", f"Failed saving debug prompt to {debug_prompt_path}", e)
            
        # 2. Apply Simple Mode Prompt Compression if enabled
        if config.get("simple_mode", False):
            log_system_info("LLMClient: simple_mode is enabled. Simplifying prompts to task profile and expected files.")
            
            # Simple System Prompt
            if "review" in system_prompt.lower():
                system_prompt = """You are the core code review agent of the AI Software Factory.
Output ONLY a valid JSON object. Do NOT wrap it in markdown code blocks, and do NOT include any introductory or concluding text.
Evaluate the code across the categories: security, quality, architecture, performance, database, error_handling, requirements.
Score each category 0-100.
List specific issues with severity ("critical", "high", "medium", "low") and category.
If any critical issue is found, status must be FAIL. Overall status is PASS if score >= 70 and no critical issues.

JSON Structure:
{
  "status": "PASS" | "FAIL",
  "score": number,
  "category_scores": {
    "security": number, "quality": number, "architecture": number, "performance": number, "database": number, "error_handling": number, "requirements": number
  },
  "issues": [
    {"severity": "critical"|"high"|"medium"|"low", "category": "category_name", "message": "description"}
  ],
  "strengths": ["strength_description"]
}"""
            else:
                system_prompt = """You are the core coding agent of the AI Software Factory.
Generate source code files based on the task specifications.
You must follow this formatting rule STRICTLY:
Each file MUST start with the line `FILE: path/to/file` followed by a markdown code block containing the exact file contents.
Do NOT provide any introductory text, descriptions, explanations, commentary, or summary before or after the code blocks.
"""
            
            # Simple User Prompt
            task_title = "N/A"
            task_desc = "N/A"
            expected_files = []
            
            task_file = os.path.join(PROJECT_ROOT, "tasks", f"{task_id}.json")
            if os.path.exists(task_file):
                try:
                    with open(task_file, 'r', encoding='utf-8') as f:
                        task_data = json.load(f)
                    task_title = task_data.get("title", "N/A")
                    task_desc = task_data.get("description", "N/A")
                    expected_files = task_data.get("expected_output_files", [])
                except Exception as e:
                    log_error("LLMClient", f"Failed to load task file for simple_mode", e)
            
            # Fallback parsing
            if task_title == "N/A" and "Title:" in user_prompt:
                for line in user_prompt.splitlines():
                    if line.strip().startswith("Title:"):
                        task_title = line.split("Title:")[-1].strip()
                    elif line.strip().startswith("Description:"):
                        task_desc = line.split("Description:")[-1].strip()
                        
            expected_files_str = ", ".join(expected_files) if expected_files else "N/A"
            
            simple_user_prompt = f"""### TASK SPECIFICATION
Title: {task_title}
Description: {task_desc}
Expected Output Files: {expected_files_str}"""

            # Keep generated code files to be reviewed or repaired
            if "### AI-GENERATED SOURCE CODE FILES" in user_prompt:
                code_part = user_prompt.split("### AI-GENERATED SOURCE CODE FILES")[-1]
                if "Please analyze the code above" in code_part:
                    code_part = code_part.split("Please analyze the code above")[0]
                simple_user_prompt += f"\n\n### SOURCE CODE TO REVIEW\n{code_part.strip()}"
                
            elif "### CURRENT GENERATED CODE FILES" in user_prompt:
                parts = user_prompt.split("### CURRENT GENERATED CODE FILES")
                remainder = parts[1]
                code_part = remainder
                if "### REPAIR INSTRUCTIONS" in remainder:
                    code_part = remainder.split("### REPAIR INSTRUCTIONS")[0]
                simple_user_prompt += f"\n\n### SOURCE CODE TO REPAIR\n{code_part.strip()}"
                
            if "### REPAIR INSTRUCTIONS (FROM CODE REVIEW)" in user_prompt:
                repair_part = user_prompt.split("### REPAIR INSTRUCTIONS (FROM CODE REVIEW)")[-1]
                if "Please rewrite the code" in repair_part:
                    repair_part = repair_part.split("Please rewrite the code")[0]
                simple_user_prompt += f"\n\n### REPAIR INSTRUCTIONS\n{repair_part.strip()}"
                
            user_prompt = simple_user_prompt.strip()

        # 3. Print Prompt Size Metrics & Estimates
        sys_len = len(system_prompt)
        usr_len = len(user_prompt)
        tot_len = sys_len + usr_len
        estimated_tokens = tot_len // 4
        
        print(f"Prompt Characters: {tot_len:,}")
        print(f"System Prompt Length: {sys_len:,} characters")
        print(f"User Prompt Length:   {usr_len:,} characters")
        print(f"Total Prompt Length:  {tot_len:,} characters")
        log_system_info(f"Prompt Characters: {tot_len:,}")
        log_system_info(f"System Prompt Length: {sys_len:,} characters")
        log_system_info(f"User Prompt Length:   {usr_len:,} characters")
        log_system_info(f"Total Prompt Length:  {tot_len:,} characters")
        log_system_info(f"LLMClient: Estimated Prompt Tokens: {estimated_tokens:,}")
        
        # 4. API Request Setup
        api_base = config.get("api_base", "http://localhost:11434").rstrip("/")
        url = f"{api_base}/api/chat"
        model = config.get("model", "qwen2.5-coder:7b")
        temperature = float(config.get("temperature", 0.2))
        timeout_seconds = int(config.get("ollama_timeout_seconds", 900))
        
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "stream": True,
            "options": {
                "temperature": temperature
            }
        }
        
        headers = {
            "Content-Type": "application/json"
        }
        
        log_system_info(f"LLMClient: Dispatching streaming API request to Ollama ({model}) at {url}")
        
        try:
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(url, data=data, headers=headers, method="POST")
            
            text_content = []
            received_tokens = 0
            last_logged_tokens = 0
            prompt_tokens = 0
            completion_tokens = 0
            
            with urllib.request.urlopen(req, timeout=timeout_seconds) as response:
                for line in response:
                    if line:
                        chunk = json.loads(line.decode("utf-8"))
                        message = chunk.get("message", {})
                        content = message.get("content", "")
                        if content:
                            text_content.append(content)
                            received_tokens += 1
                            
                        if chunk.get("done"):
                            prompt_tokens = chunk.get("prompt_eval_count", 0)
                            completion_tokens = chunk.get("eval_count", 0)
                            
                        if received_tokens >= last_logged_tokens + 500:
                            last_logged_tokens = (received_tokens // 500) * 500
                            log_system_info(f"LLMClient: Received {last_logged_tokens} tokens")
                            
            full_text = "".join(text_content)
            response_time = time.time() - start_time
            
            # Print Final Audit Report
            print("\n==================================================")
            print("                 OLLAMA AUDIT REPORT              ")
            print("==================================================")
            print(f"Prompt size:      {tot_len:,} characters")
            print(f"Token estimate:   {estimated_tokens:,}")
            print(f"Response time:    {response_time:.2f} seconds")
            print(f"Response size:    {len(full_text):,} characters")
            print(f"Actual prompt tokens:     {prompt_tokens}")
            print(f"Actual completion tokens: {completion_tokens}")
            print("Root cause:       N/A (Ollama responded successfully in streaming mode)")
            print("==================================================\n")
            
            # Fallbacks for token counts
            if not prompt_tokens:
                prompt_tokens = estimated_tokens
            if not completion_tokens:
                completion_tokens = received_tokens
            total_tokens = prompt_tokens + completion_tokens
            
            return {
                "text": full_text,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens
            }
            
        except urllib.error.HTTPError as he:
            err_content = he.read().decode("utf-8") if he.fp else ""
            msg = f"HTTP Error {he.code}: {he.reason} | Body: {err_content}"
            log_error("LLMClient", msg)
            raise RuntimeError(msg) from he
        except Exception as e:
            response_time = time.time() - start_time
            # Print failed audit report
            print("\n==================================================")
            print("             OLLAMA AUDIT REPORT (FAILED)         ")
            print("==================================================")
            print(f"Prompt size:      {tot_len:,} characters")
            print(f"Token estimate:   {estimated_tokens:,}")
            print(f"Response time:    {response_time:.2f} seconds")
            print(f"Root cause:       Timeout or connection failure: {str(e)}")
            print("==================================================\n")
            log_error("LLMClient", "Failed calling Ollama API", e)
            raise e
            
    # 3. OTHER FUTURE PROVIDERS
    elif provider_lower in ["openai", "claude", "openrouter"]:
        msg = f"Provider '{provider}' is supported by the architecture but not implemented in Phase 4."
        log_error("LLMClient", msg)
        raise NotImplementedError(msg)
        
    else:
        msg = f"Unsupported provider: '{provider}'"
        log_error("LLMClient", msg)
        raise ValueError(msg)

if __name__ == "__main__":
    print("Testing LLM Client in mock review mode...")
    try:
        res = call_llm("mock", "You are code reviewer", "User Code")
        print("Mock response:")
        print(res["text"])
    except Exception as err:
        print("Test failed:", err)
