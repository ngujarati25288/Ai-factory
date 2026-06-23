# Code Repair Instructions - ccos_customer_search_api

Your previous code generation for task **ccos_customer_search_api** did NOT pass the code review guidelines.
- **Evaluation Status:** FAIL
- **Evaluation Score:** 58 / 100
- **Generated At:** 2026-06-23 19:51:20 UTC

Please update the generated code to fix the issues listed below.

---

## Issues to Repair

### 🚨 CRITICAL SEVERITY ISSUES

- **[SECURITY]**: Hardcoded database queries are vulnerable to SQL Injection due to lack of parameterization.

### ⚠️ HIGH SEVERITY ISSUES

- **[ERROR_HANDLING]**: Missing try/except block around the SQLite connection in CustomerPage.

---

## Strengths to Preserve

- Clean folder structures and modular components.
- React design parameters are correctly handled.

---

## Response Formatting Rule
You must output the corrected, fully-implemented source code files using the exact format from your system prompt.
Format reminder:
FILE: path/to/file
```language
CODE HERE
```

Do not output any additional commentary. Output ONLY the file blocks.
