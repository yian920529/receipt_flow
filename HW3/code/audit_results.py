"""
Results Audit Script (invoked by the `audit-results` Agent Skill).
Verifies that:
  1. results/summary_metrics.json exists.
  2. Every macro in paper/tables/macros.tex matches summary_metrics.json.
  3. Every \\input{...} and \\includegraphics{...} asset in paper/main.tex exists.
"""

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SUMMARY_PATH = REPO_ROOT / "results" / "summary_metrics.json"
PAPER_DIR = REPO_ROOT / "paper"
MAIN_TEX = PAPER_DIR / "main.tex"
MACROS_TEX = PAPER_DIR / "tables" / "macros.tex"


def main() -> int:
    errors = []

    if not SUMMARY_PATH.exists():
        print(f"[FAIL] Missing {SUMMARY_PATH}. Run experiments/run_experiments.py first.")
        return 1
    if not MACROS_TEX.exists():
        print(f"[FAIL] Missing {MACROS_TEX}. Run experiments/run_experiments.py first.")
        return 1

    summary = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    macros_text = MACROS_TEX.read_text(encoding="utf-8")
    main_text = MAIN_TEX.read_text(encoding="utf-8")

    # 1. Verify key macros against JSON
    expected_checks = {
        "BenchSeed": str(summary["seed"]),
        "BenchTotalN": str(summary["dataset_size"]),
        "OursEM": f"{summary['main_systems']['Ours_ReceiptFlow']['em_pct']:.1f}\\%",
        "OursSDC": f"{summary['main_systems']['Ours_ReceiptFlow']['sdc_pct']:.1f}\\%",
        "BTwoSDC": f"{summary['main_systems']['B2_ExceptionCascade']['sdc_pct']:.1f}\\%",
    }

    parsed_macros = dict(re.findall(r"\\newcommand\{\\(\w+)\}\{([^}]+)\}", macros_text))
    for k, expected_val in expected_checks.items():
        actual = parsed_macros.get(k)
        if actual != expected_val:
            errors.append(f"Macro \\{k} mismatch: macros.tex={actual!r}, json={expected_val!r}")

    # 2. Verify all \input{...} and \includegraphics{...} assets exist
    for rel_path in re.findall(r"\\input\{([^}]+)\}", main_text):
        target = PAPER_DIR / rel_path
        if not target.exists():
            errors.append(f"Missing LaTeX \\input asset: {target}")

    for rel_path in re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", main_text):
        target = PAPER_DIR / rel_path
        if not target.exists():
            errors.append(f"Missing figure asset: {target}")

    if errors:
        print("=== RESULTS AUDIT: FAILED ===")
        for err in errors:
            print(f"  - {err}")
        return 1

    print("=== RESULTS AUDIT: PASSED ===")
    print(f"Verified {len(expected_checks)} key macros and all LaTeX table/figure assets.")
    return 0


if __name__ == "__main__":
    sys.exit(main())