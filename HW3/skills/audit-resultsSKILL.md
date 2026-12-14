---
name: audit-results
description: Audit numeric consistency between results/summary_metrics.json and paper/main.tex, ensuring zero stale or hallucinated numbers before submission.
---

# Skill: Results Audit

## When to Invoke
Invoke after running `run-benchmark` and before compiling or submitting the final PDF.

## Execution Steps
1. Execute the automated audit script:
   
```bash
   python scripts/audit_results.py