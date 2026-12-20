"""Submission ZIP builder enforcing course naming & hygiene rules (Section 6)."""

from __future__ import annotations

import argparse
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ASCII_MAP = str.maketrans(
    {
        "I": "I",
        "ı": "I",
        "İ": "I",
        "i": "i",
        "Ş": "S",
        "ş": "S",
        "Ğ": "G",
        "ğ": "G",
        "Ü": "U",
        "ü": "U",
        "Ö": "O",
        "ö": "O",
        "Ç": "C",
        "ç": "C",
    }
)

EXCLUDE_PARTS = {".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv", "venv"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".db", ".db-wal", ".db-shm", ".log"}

REQUIRED_SUPPORT = [
    "README.txt",
    "submission_support/Evidence_Index.csv",
    "submission_support/AI_Assistance.csv",
    "submission_support/Assets_Rights.csv",
    "submission_support/Recording_Chapters.csv",
]


def to_ascii_upper(text: str) -> str:
    cleaned = text.translate(ASCII_MAP).upper()
    cleaned = re.sub(r"[^A-Z0-9]+", "_", cleaned).strip("_")
    return cleaned


def build_zip_prefix(members: list[str]) -> str:
    parts = []
    for m in members:
        no, name = m.split(":", 1)
        parts.append(f"{to_ascii_upper(no)}_{to_ascii_upper(name)}")
    return "__".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and build LabReserve submission ZIP.")
    parser.add_argument(
        "--member",
        action="append",
        required=True,
        help="Format: STUDENTNO:FULL NAME (pass 2-4 times in report cover order)",
    )
    parser.add_argument("--report-docx", type=Path, help="Final report DOCX file")
    parser.add_argument("--report-pdf", type=Path, help="Final report PDF file")
    parser.add_argument("--video", type=Path, help="Final combined MP4/MKV presentation video")
    parser.add_argument("--out-dir", type=Path, default=ROOT.parent, help="Output directory for ZIP")
    args = parser.parse_args()

    if not (2 <= len(args.member) <= 4):
        raise SystemExit("ERROR: Group must contain 2 to 4 members (Section 1.5).")

    missing = [rel for rel in REQUIRED_SUPPORT if not (ROOT / rel).exists()]
    if missing:
        raise SystemExit(f"ERROR: Missing required support files: {missing}")

    prefix = build_zip_prefix(args.member)
    root_folder = f"{prefix}_Project"
    source_folder = f"{root_folder}/{prefix}_Project_Source_Code"
    zip_path = args.out_dir / f"{prefix}_Project.zip"

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(ROOT.rglob("*")):
            if not file_path.is_file():
                continue
            rel = file_path.relative_to(ROOT)
            if any(part in EXCLUDE_PARTS for part in rel.parts):
                continue
            if file_path.suffix.lower() in EXCLUDE_SUFFIXES:
                continue
            if file_path.name.endswith("_Taslak_v02.docx") and args.report_docx:
                continue
            zf.write(file_path, arcname=f"{source_folder}/{rel.as_posix()}")

        if args.report_docx and args.report_docx.exists():
            zf.write(args.report_docx, arcname=f"{root_folder}/{prefix}_Project_Report.docx")
        else:
            print("WARNING: --report-docx not provided; add final DOCX before submitting.")

        if args.report_pdf and args.report_pdf.exists():
            zf.write(args.report_pdf, arcname=f"{root_folder}/{prefix}_Project_Report.pdf")
        else:
            print("WARNING: --report-pdf not provided; add final PDF before submitting.")

        if args.video and args.video.exists():
            ext = args.video.suffix.lower()
            zf.write(args.video, arcname=f"{root_folder}/{prefix}_Project_Video{ext}")
        else:
            print("WARNING: --video not provided; add final 60+ min MP4/MKV before submitting.")

    print(f"Built submission package: {zip_path} ({zip_path.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
