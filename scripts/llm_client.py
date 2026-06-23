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
