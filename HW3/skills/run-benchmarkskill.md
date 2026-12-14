---
name: run-benchmark
description: Regenerate the ReceiptDrift-600 benchmark, run all baselines and ablations with a fixed seed, and rebuild all LaTeX tables, macros, and PDF figures.
---

# Skill: Run Benchmark & Regenerate Paper Artifacts

## When to Invoke
Invoke this skill whenever code in `src/receipt_flow_v2.py` or `experiments/run_experiments.py` changes, or before compiling `paper/main.tex`.

## Execution Steps
1. Run the deterministic experiment pipeline:
   
```bash
   python experiments/run_experiments.py --seed 42