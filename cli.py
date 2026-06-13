"""
cli.py  -  Përpunim me shumicë nga linja e komandës (pa ndërfaqe web).

Shembuj:
    python cli.py skedari.pdf                  # parso & ruaj një file
    python cli.py /rruga/drejt/dosjes          # parso & ruaj të gjitha PDF-të
    python cli.py /rruga/drejt/dosjes --excel dalje.xlsx
    python cli.py skedari.pdf --json           # shfaq JSON, mos ruaj
"""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from qkb_parser import parse_pdf
import database as db


def gather_pdfs(target: Path) -> list[Path]:
    if target.is_dir():
        return sorted(target.rglob("*.pdf"))
    return [target]


def main() -> int:
    ap = argparse.ArgumentParser(description="Parser i ekstrakteve të QKB")
    ap.add_argument("path", help="PDF ose dosje me PDF")
    ap.add_argument("--json", action="store_true",
                    help="Shfaq JSON dhe mos ruaj në databazë")
    ap.add_argument("--excel", metavar="FILE",
                    help="Eksporto pronarët në një file Excel")
    args = ap.parse_args()

    target = Path(args.path)
    if not target.exists():
        print(f"Nuk u gjet: {target}", file=sys.stderr)
        return 1

    pdfs = gather_pdfs(target)
    if not pdfs:
        print("Nuk u gjetën PDF.", file=sys.stderr)
        return 1

    rows, added, skipped = [], 0, 0
    for pdf in pdfs:
        try:
            doc = parse_pdf(str(pdf))
        except Exception as e:  # noqa
            print(f"[GABIM] {pdf.name}: {e}", file=sys.stderr)
            continue

        if args.json:
            print(json.dumps(doc.to_dict(), ensure_ascii=False, indent=2))
            continue

        fb = pdf.read_bytes()
        _, is_new = db.save(doc, pdf.name, fb)
        added += int(is_new)
        skipped += int(not is_new)
        status = "i ri" if is_new else "ekzistues"

        if getattr(doc, "kind", "") == "simple_extract":
            print(f"[{status:9}] {pdf.name}  →  {doc.name} "
                  f"({len(doc.partners)} ortakë, kapital {doc.capital})")
            for p in doc.partners:
                rows.append({
                    "NUIS": doc.nuis, "Subjekti": doc.name,
                    "Forma": doc.legal_form, "Kapitali": doc.capital,
                    "Ortak": p.name, "% ": p.pct, "Status": doc.status,
                    "File": pdf.name,
                })
        else:
            print(f"[{status:9}] {pdf.name}  →  {doc.subject.name} "
                  f"({len(doc.beneficial_owners)} pronarë)")
            for o in doc.beneficial_owners:
                rows.append({
                    "NUIS": doc.subject.nuis, "Subjekti": doc.subject.name,
                    "Dosja": doc.dossier_number, "Pronari": o.full_name,
                    "NID": o.nid, "Gjinia": o.gender, "Statusi": o.status,
                    "% Pronësisë": o.ownership_pct, "File": pdf.name,
                })

    if not args.json:
        print(f"\nGjithsej: {added} të reja, {skipped} ekzistues. "
              f"Databaza: {db.DB_PATH}")
        if args.excel and rows:
            pd.DataFrame(rows).to_excel(args.excel, index=False)
            print(f"U eksportua: {args.excel}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
