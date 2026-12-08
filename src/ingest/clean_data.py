"""Phase 1: Load all sheets from PlacementPulse Excel workbooks, clean data, and strip PII."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import openpyxl
import pandas as pd

from src.app.config import settings

DEPARTMENT_MAP: dict[str, tuple[str, str]] = {
    "civil": ("CIVIL", "Civil Engineering"),
    "civil engineering": ("CIVIL", "Civil Engineering"),
    "cv": ("CIVIL", "Civil Engineering"),
    "cse": ("CSE", "Computer Science and Engineering"),
    "computer science and engineering": ("CSE", "Computer Science and Engineering"),
    "ece": ("ECE", "Electronics and Communication Engineering"),
    "ec": ("ECE", "Electronics and Communication Engineering"),
    "electronics and communication engineering": (
        "ECE",
        "Electronics and Communication Engineering",
    ),
    "ise": ("ISE", "Information Science and Engineering"),
    "information science and engineering": (
        "ISE",
        "Information Science and Engineering",
    ),
    "information and science engineering": (
        "ISE",
        "Information Science and Engineering",
    ),
    "mechanical": ("Mechanical", "Mechanical Engineering"),
    "mechanical engineering": ("Mechanical", "Mechanical Engineering"),
    "mech": ("Mechanical", "Mechanical Engineering"),
    "mba": ("MBA", "Master of Business Administration"),
    "mba - 26": ("MBA", "Master of Business Administration"),
    "mba 26": ("MBA", "Master of Business Administration"),
    "mca": ("MCA", "Master of Computer Applications"),
    "mca - 26": ("MCA", "Master of Computer Applications"),
    "mca-26": ("MCA", "Master of Computer Applications"),
    "ai": ("AI", "Artificial Intelligence"),
    "cse-ai": ("AI", "Artificial Intelligence"),
    "ds": ("DS", "Data Science"),
    "csds": ("DS", "Data Science"),
    "csbs": ("CSBS", "Computer Science and Business Systems"),
    "bs": ("CSBS", "Computer Science and Business Systems"),
    "cb": ("CSBS", "Computer Science and Business Systems"),
    "bca": ("BCA", "Bachelor of Computer Applications"),
}

COMPANY_EXACT_MAP: dict[str, str] = {
    "aarbee structures": "Aarbee Structures",
    "aarbee structures pvt ltd": "Aarbee Structures",
    "advanced transmission": "Advanced Transmission",
    "advanced transmission pvt, ltd": "Advanced Transmission",
    "anasol counsultancy services": "Anasol Consultancy Services",
    "coforge bps": "Coforge BPS",
    "coforge bps pvt., ltd.": "Coforge BPS",
    "dyashin technosoft pvt ltd": "Dyashin Technosoft",
    "dyashin technosoft pvt. ltd": "Dyashin Technosoft",
    "edustation": "EduStation",
    "emmvee energy pvt ltd": "Emmvee Energy",
    "emmvee energy private limited": "Emmvee Energy",
    "ethnus": "Ethnus",
    "intrainz innovation": "Intrainz Innovation",
    "intrainz innovation private ltd": "Intrainz Innovation",
    "iopex": "IOPEX Technologies",
    "iopex technologies": "IOPEX Technologies",
    "iqvia, as software developer": "IQVIA",
    "k12 technologies": "K12 Technologies",
    "kaynes technology": "Kaynes Technology",
    "kaynes technology india limited": "Kaynes Technology",
    "l & t": "L&T",
    "mgh infrastructure": "MGH Infrastructure",
    "mgh infrastructures": "MGH Infrastructure",
    "pentagon space": "Pentagon Space",
    "skillumini": "Skillumini",
    "skilluminy": "Skillumini",
    "skyra, bengaluru": "Skyra",
    "sonata software": "Sonata Software",
    "talent pace": "TalentPace",
    "talentpace": "TalentPace",
    "tcs, bengaluru": "TCS",
    "tcs - digital": "TCS Digital",
    "tcs digital": "TCS Digital",
    "tcs - ninja": "TCS Ninja",
    "tcs ninja": "TCS Ninja",
    "teachnook": "Teachnook",
    "tech mahindra": "Tech Mahindra",
    "tech-mahindra": "Tech Mahindra",
    "techmahindra": "Tech Mahindra",
    "wizzybox": "WizzyBox",
    "wizzybox pvt ltd": "WizzyBox",
}


def _collapse_ws(value: Any) -> str:
    """Convert a cell value to a trimmed single-space string."""
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def extract_academic_year(filename: str) -> str:
    """Extract academic year (e.g., '2022-23') from workbook filename."""
    match = re.search(r"(20\d{2}-\d{2})", filename)
    if not match:
        raise ValueError(f"Could not extract academic year from filename: {filename}")
    return match.group(1)


def normalize_department(raw_dept: str) -> tuple[str, str]:
    """Map raw department strings to (canonical_code, full_name)."""
    cleaned = _collapse_ws(raw_dept)
    key = cleaned.lower()
    if key in DEPARTMENT_MAP:
        return DEPARTMENT_MAP[key]
    return cleaned.upper(), cleaned


def normalize_company(raw_company: str) -> str:
    """Normalize company name casing, punctuation, and known variants."""
    cleaned = _collapse_ws(raw_company)
    key = cleaned.lower()
    if key in COMPANY_EXACT_MAP:
        return COMPANY_EXACT_MAP[key]
    # Normalize all-caps company names to title case while preserving short acronyms
    if cleaned.isupper() and len(cleaned) > 4:
        return cleaned.title()
    return cleaned


def anonymize_student(student_name: str, department: str, academic_year: str) -> str:
    """Create a deterministic, non-reversible student UID for deduplication."""
    norm_name = _collapse_ws(student_name).upper()
    payload = f"{academic_year}|{department}|{norm_name}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:12]


def _find_header_index(rows: list[tuple[Any, ...]]) -> int:
    """Locate the header row containing 'Student Name', 'Department', and 'Company Name'."""
    for idx, row in enumerate(rows):
        cells = {_collapse_ws(c).lower() for c in row if c is not None}
        if {"student name", "department", "company name"}.issubset(cells):
            return idx
    raise ValueError("Could not locate expected header row in worksheet.")


def clean_all_workbooks(
    data_dir: Path | None = None, processed_dir: Path | None = None
) -> dict[str, Any]:
    """Load all sheets from placement Excel files, clean rows, strip PII, and save outputs."""
    data_path = data_dir or settings.data_dir
    out_dir = processed_dir or settings.processed_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    excel_files = sorted(data_path.glob("Placements-Summary-*.xlsx"))
    if not excel_files:
        raise FileNotFoundError(f"No placement Excel files found in {data_path}")

    clean_records: list[dict[str, Any]] = []
    seen_offer_keys: set[tuple[str, str, str, str]] = set()
    dropped_rows: list[dict[str, Any]] = []
    duplicate_rows: list[dict[str, Any]] = []
    file_summaries: list[dict[str, Any]] = []
    raw_dept_to_canonical: dict[str, str] = {}
    raw_comp_to_canonical: dict[str, str] = {}

    for xlsx_path in excel_files:
        academic_year = extract_academic_year(xlsx_path.name)
        wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
        try:
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                rows = list(ws.iter_rows(values_only=True))
                header_idx = _find_header_index(rows)
                header_cells = [_collapse_ws(c).lower() for c in rows[header_idx]]
                name_col = header_cells.index("student name")
                dept_col = header_cells.index("department")
                comp_col = header_cells.index("company name")

                raw_non_empty = 0
                sheet_kept = 0
                sheet_dropped = 0
                sheet_dups = 0

                for row_num, row in enumerate(
                    rows[header_idx + 1 :], start=header_idx + 2
                ):
                    if not row or not any(_collapse_ws(c) for c in row):
                        continue
                    raw_non_empty += 1

                    raw_name = _collapse_ws(
                        row[name_col] if name_col < len(row) else None
                    )
                    raw_dept = _collapse_ws(
                        row[dept_col] if dept_col < len(row) else None
                    )
                    raw_comp = _collapse_ws(
                        row[comp_col] if comp_col < len(row) else None
                    )

                    if not raw_name or not raw_dept or not raw_comp:
                        missing = [
                            field
                            for field, val in (
                                ("student_name", raw_name),
                                ("department", raw_dept),
                                ("company_name", raw_comp),
                            )
                            if not val
                        ]
                        dropped_rows.append(
                            {
                                "file": xlsx_path.name,
                                "sheet": sheet_name,
                                "excel_row": row_num,
                                "academic_year": academic_year,
                                "reason": f"Missing required field(s): {', '.join(missing)}",
                            }
                        )
                        sheet_dropped += 1
                        continue

                    dept_code, dept_full = normalize_department(raw_dept)
                    company_clean = normalize_company(raw_comp)
                    student_uid = anonymize_student(raw_name, dept_code, academic_year)

                    raw_dept_to_canonical[raw_dept] = dept_code
                    raw_comp_to_canonical[raw_comp] = company_clean

                    dedup_key = (academic_year, student_uid, dept_code, company_clean.lower())
                    if dedup_key in seen_offer_keys:
                        duplicate_rows.append(
                            {
                                "file": xlsx_path.name,
                                "sheet": sheet_name,
                                "excel_row": row_num,
                                "academic_year": academic_year,
                                "department": dept_code,
                                "company": company_clean,
                            }
                        )
                        sheet_dups += 1
                        continue

                    seen_offer_keys.add(dedup_key)
                    sheet_kept += 1
                    clean_records.append(
                        {
                            "offer_id": f"{academic_year}_{len(clean_records) + 1:04d}",
                            "academic_year": academic_year,
                            "student_uid": student_uid,
                            "department": dept_code,
                            "department_full": dept_full,
                            "company": company_clean,
                            "source_file": xlsx_path.name,
                            "source_sheet": sheet_name,
                        }
                    )

                file_summaries.append(
                    {
                        "file": xlsx_path.name,
                        "sheet": sheet_name,
                        "academic_year": academic_year,
                        "raw_rows": raw_non_empty,
                        "kept_offers": sheet_kept,
                        "dropped_invalid": sheet_dropped,
                        "duplicates_removed": sheet_dups,
                    }
                )
        finally:
            wb.close()

    # Compute per-year offer & unique placed student counts for the audit report
    by_year_offers: Counter[str] = Counter()
    by_year_students: dict[str, set[str]] = defaultdict(set)
    for rec in clean_records:
        yr = rec["academic_year"]
        by_year_offers[yr] += 1
        by_year_students[yr].add(rec["student_uid"])

    year_summary = {
        yr: {
            "total_offers": by_year_offers[yr],
            "unique_placed_students": len(by_year_students[yr]),
        }
        for yr in sorted(by_year_offers)
    }

    report: dict[str, Any] = {
        "files_processed": len(excel_files),
        "sheets_processed": len(file_summaries),
        "total_raw_rows": sum(s["raw_rows"] for s in file_summaries),
        "total_clean_offers": len(clean_records),
        "total_unique_placed_students": sum(
            v["unique_placed_students"] for v in year_summary.values()
        ),
        "dropped_invalid_count": len(dropped_rows),
        "duplicates_removed_count": len(duplicate_rows),
        "distinct_departments": sorted({r["department"] for r in clean_records}),
        "distinct_companies": len({r["company"] for r in clean_records}),
        "year_summary": year_summary,
        "file_summaries": file_summaries,
        "dropped_rows": dropped_rows,
        "duplicate_rows": duplicate_rows,
        "department_normalization_map": dict(sorted(raw_dept_to_canonical.items())),
    }

    (out_dir / "placements_clean.json").write_text(
        json.dumps(clean_records, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    pd.DataFrame(clean_records).to_csv(
        out_dir / "placements_clean.csv", index=False, encoding="utf-8"
    )
    (out_dir / "cleaning_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    summary = clean_all_workbooks()
    print(
        json.dumps(
            {
                "total_raw_rows": summary["total_raw_rows"],
                "total_clean_offers": summary["total_clean_offers"],
                "total_unique_placed_students": summary["total_unique_placed_students"],
                "dropped_invalid_count": summary["dropped_invalid_count"],
                "duplicates_removed_count": summary["duplicates_removed_count"],
                "distinct_departments": summary["distinct_departments"],
                "distinct_companies": summary["distinct_companies"],
                "year_summary": summary["year_summary"],
            },
            indent=2,
        )
    )
