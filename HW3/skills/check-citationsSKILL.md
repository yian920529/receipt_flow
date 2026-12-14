---
name: check-citations
description: Verify that all LaTeX citations in paper/main.tex exist in paper/references.bib and have complete bibliographic metadata.
---

# Skill: Citation Check

## When to Invoke
Invoke whenever editing `paper/main.tex` or `paper/references.bib`.

## Execution Steps
1. Run the citation checker:
   
```bash
   python scripts/check_citations.py