"""
Citation Integrity Checker (invoked by the `check-citations` Agent Skill).
Scans paper/main.tex for all \\cite* keys and validates them against paper/references.bib.
"""

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MAIN_TEX = REPO_ROOT / "paper" / "main.tex"
BIB_FILE = REPO_ROOT / "paper" / "references.bib"


def parse_bib_entries(bib_text: str):
    entries = {}
    blocks = re.split(r"(?=@\w+\s*\{)", bib_text)
    for block in blocks:
        m = re.match(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", block)
        if not m:
            continue
        entry_type, key = m.group(1).lower(), m.group(2).strip()
        fields = {
            f.lower()
            for f in re.findall(r"^\s*([a-zA-Z]+)\s*=", block, flags=re.MULTILINE)
        }
        entries[key] = {"type": entry_type, "fields": fields}
    return entries


def main() -> int:
    if not MAIN_TEX.exists() or not BIB_FILE.exists():
        print("[FAIL] Missing paper/main.tex or paper/references.bib")
        return 1

    tex = MAIN_TEX.read_text(encoding="utf-8")
    bib = BIB_FILE.read_text(encoding="utf-8")

    cited_keys = set()
    for match in re.findall(r"\\cite[a-z]*\{([^}]+)\}", tex):
        for k in match.split(","):
            cited_keys.add(k.strip())

    bib_entries = parse_bib_entries(bib)
    bib_keys = set(bib_entries.keys())

    missing = sorted(cited_keys - bib_keys)
    unused = sorted(bib_keys - cited_keys)
    incomplete = []
    for k, meta in bib_entries.items():
        for req in ("title", "author", "year"):
            if req not in meta["fields"]:
                incomplete.append(f"{k} missing required field '{req}'")

    errors = []
    if missing:
        errors.append(f"Cited keys missing from references.bib: {missing}")
    if incomplete:
        errors.append(f"Incomplete BibTeX entries: {incomplete}")

    if unused:
        print(f"[WARN] Unused BibTeX entries in references.bib: {unused}")

    if errors:
        print("=== CITATION CHECK: FAILED ===")
        for e in errors:
            print(f"  - {e}")
        return 1

    print("=== CITATION CHECK: PASSED ===")
    print(f"All {len(cited_keys)} cited keys verified against {len(bib_keys)} complete BibTeX entries.")
    return 0


if __name__ == "__main__":
    sys.exit(main())