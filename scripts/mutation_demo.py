"""Simple mutation testing demonstration - Week 8 (Member B).

Copies the project into an isolated temporary directory, injects intentional
single-point faults (mutants) into critical business/security rules, runs the
pytest suite against each mutant, and verifies that the tests KILL every mutant.

Safe to run repeatedly: never modifies the working tree.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Mutant:
    id: str
    title: str
    target_relpath: str
    original: str
    mutated: str
    rationale: str


MUTANTS: list[Mutant] = [
    Mutant(
        id="M1",
        title="Half-open overlap boundary (< -> <=)",
        target_relpath="app/domain.py",
        original="return a0 < b1 and b0 < a1",
        mutated="return a0 <= b1 and b0 <= a1",
        rationale="Breaks touching reservations [10:00,11:00) and [11:00,12:00).",
    ),
    Mutant(
        id="M2",
        title="IDOR ownership check bypass",
        target_relpath="app/service.py",
        original='if actor["role"] != "admin" and reservation["user_id"] != actor_user_id:',
        mutated="if False:  # MUTANT: ownership check disabled",
        rationale="Allows any student to cancel or check-in another user's reservation.",
    ),
    Mutant(
        id="M3",
        title="Minimum duration boundary (< -> <=)",
        target_relpath="app/domain.py",
        original="if duration_minutes < min_minutes:",
        mutated="if duration_minutes <= min_minutes:",
        rationale="Incorrectly rejects valid 30-minute boundary reservations.",
    ),
]


def _extract_failed_tests(output: str) -> list[str]:
    failed: list[str] = []
    for line in output.splitlines():
        if line.startswith("FAILED "):
            failed.append(line.removeprefix("FAILED ").strip())
    return failed


def run_mutation_demo() -> dict:
    results: list[dict] = []
    env = {
        **os.environ,
        "LABRESERVE_PBKDF2_ITERATIONS": "1000",
    }

    with tempfile.TemporaryDirectory(prefix="labreserve_mut_") as tmp:
        tmp_root = Path(tmp)
        for mutant in MUTANTS:
            sandbox = tmp_root / mutant.id
            shutil.copytree(ROOT / "app", sandbox / "app")
            shutil.copytree(ROOT / "tests", sandbox / "tests")
            shutil.copy2(ROOT / "pytest.ini", sandbox / "pytest.ini")

            target = sandbox / mutant.target_relpath
            src = target.read_text(encoding="utf-8")
            if mutant.original not in src:
                raise RuntimeError(f"Pattern not found for {mutant.id} in {mutant.target_relpath}")
            target.write_text(src.replace(mutant.original, mutant.mutated, 1), encoding="utf-8")

            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "--tb=no"],
                cwd=sandbox,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            killed = proc.returncode != 0
            failed_tests = _extract_failed_tests(proc.stdout)
            results.append(
                {
                    "id": mutant.id,
                    "title": mutant.title,
                    "target": mutant.target_relpath,
                    "original": mutant.original,
                    "mutated": mutant.mutated,
                    "rationale": mutant.rationale,
                    "status": "KILLED" if killed else "SURVIVED",
                    "exit_code": proc.returncode,
                    "failing_test_count": len(failed_tests),
                    "sample_failing_tests": failed_tests[:5],
                }
            )

    killed_count = sum(1 for r in results if r["status"] == "KILLED")
    summary = {
        "total_mutants": len(results),
        "killed": killed_count,
        "survived": len(results) - killed_count,
        "mutation_score_pct": round((killed_count / len(results)) * 100.0, 1) if results else 0.0,
        "mutants": results,
    }

    out_path = ROOT / "data" / "mutation_results.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main() -> None:
    summary = run_mutation_demo()
    print("=== LabReserve Mutasyon Testi Ozeti (Hafta 8) ===")
    for m in summary["mutants"]:
        print(f"[{m['status']}] {m['id']} - {m['title']} ({m['target']})")
        print(f"    Kural : {m['original']}  -->  {m['mutated']}")
        print(f"    Yakalayan test sayisi: {m['failing_test_count']}")
        for test_name in m["sample_failing_tests"]:
            print(f"      - {test_name}")
    print(
        f"Toplam: {summary['killed']}/{summary['total_mutants']} mutant olduruldu "
        f"(Mutasyon Skoru: %{summary['mutation_score_pct']})"
    )


if __name__ == "__main__":
    main()
