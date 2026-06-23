# Code Repair Instructions - ccos_customer_search_api_real

Your previous code generation for task **ccos_customer_search_api_real** did NOT pass the code review guidelines.
- **Evaluation Status:** FAIL
- **Evaluation Score:** 65 / 100
- **Generated At:** 2026-06-23 21:00:43 UTC

Please update the generated code to fix the issues listed below.

---

## Issues to Repair

### 🚨 CRITICAL SEVERITY ISSUES

- **[DATABASE]**: SQLite database is used without proper connection handling and schema logic.

---

## Strengths to Preserve

- The API uses FastAPI for efficient routing and response generation.
- Error handling is implemented using FastAPI's exception handler mechanism.
- Pagination functionality is correctly implemented with query parameters.

---

## Response Formatting Rule
You must output the corrected, fully-implemented source code files using the exact format from your system prompt.
Format reminder:
FILE: path/to/file
```language
CODE HERE
```

Do not output any additional commentary. Output ONLY the file blocks.
