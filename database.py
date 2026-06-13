"""
database.py
===========
Ruajtja e te dhenave te ekstrakteve te QKB ne nje databaze SQLite.

Tabela `documents`         -> nje rresht per cdo ekstrakt
Tabela `beneficial_owners` -> nje rresht per cdo pronar perfitues (lidhur me dokumentin)

Shenim: cdo file ruhet vetem nje here. Identifikohet me hash-in (sha256) te permbajtjes,
keshtu nese ngarkohet i njejti PDF dy here, NUK dyfishohet.
"""

from __future__ import annotations
import sqlite3
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

from qkb_parser import QKBDocument

_DATA_DIR = Path(os.getenv("DATA_DIR", str(Path(__file__).parent)))
_DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = _DATA_DIR / "qkb.db"


SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    file_hash       TEXT UNIQUE,
    file_name       TEXT,
    imported_at     TEXT,
    doc_type        TEXT,
    dossier_number  TEXT,
    nuis            TEXT,
    subject_name    TEXT,
    legal_form      TEXT,
    administrator   TEXT,
    subject_phone   TEXT,
    subject_email   TEXT,
    subject_address TEXT,
    applicant_name  TEXT,
    applicant_nid   TEXT,
    applicant_phone TEXT,
    applicant_email TEXT,
    signed_by       TEXT,
    signed_date     TEXT,
    attached_documents TEXT
);

CREATE TABLE IF NOT EXISTS beneficial_owners (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id     INTEGER REFERENCES documents(id) ON DELETE CASCADE,
    owner_index     INTEGER,
    status          TEXT,
    doc_type        TEXT,
    nid             TEXT,
    first_name      TEXT,
    fatherhood      TEXT,
    last_name       TEXT,
    full_name       TEXT,
    gender          TEXT,
    citizenship     TEXT,
    dob             TEXT,
    prefecture      TEXT,
    municipality    TEXT,
    city            TEXT,
    street          TEXT,
    zip             TEXT,
    ownership_type  TEXT,
    control_type    TEXT,
    date_determined TEXT,
    ownership_pct   TEXT
);

CREATE INDEX IF NOT EXISTS idx_owner_nid  ON beneficial_owners(nid);
CREATE INDEX IF NOT EXISTS idx_doc_nuis   ON documents(nuis);

-- ===== Ekstrakti i thjeshtë i regjistrit tregtar =====
CREATE TABLE IF NOT EXISTS subjects (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    file_hash       TEXT UNIQUE,
    file_name       TEXT,
    imported_at     TEXT,
    doc_type        TEXT,
    nuis            TEXT,
    name            TEXT,
    legal_form      TEXT,
    reg_date        TEXT,
    founding_date   TEXT,
    duration        TEXT,
    address         TEXT,
    capital         TEXT,
    capital_value   REAL,
    quotes_total    TEXT,
    activity        TEXT,
    admin_term      TEXT,
    appointment_procedure TEXT,
    power_limits    TEXT,
    other_locations TEXT,
    trade_name      TEXT,
    email           TEXT,
    phone           TEXT,
    status          TEXT,
    extract_date    TEXT
);

CREATE TABLE IF NOT EXISTS administrators (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id  INTEGER REFERENCES subjects(id) ON DELETE CASCADE,
    name        TEXT,
    term        TEXT
);

CREATE TABLE IF NOT EXISTS partners (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id    INTEGER REFERENCES subjects(id) ON DELETE CASCADE,
    name          TEXT,
    capital_cash  TEXT,
    capital_kind  TEXT,
    shares        TEXT,
    pct           TEXT
);

CREATE INDEX IF NOT EXISTS idx_subj_nuis ON subjects(nuis);
"""


def get_conn(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Path | str = DB_PATH) -> None:
    conn = get_conn(db_path)
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


def file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def already_imported(file_bytes: bytes, db_path: Path | str = DB_PATH):
    """Kthen id-ne e dokumentit nese ky file eshte ruajtur me pare, perndryshe None."""
    conn = get_conn(db_path)
    row = conn.execute("SELECT id FROM documents WHERE file_hash = ?",
                       (file_hash(file_bytes),)).fetchone()
    conn.close()
    return row["id"] if row else None


def save_document(doc: QKBDocument, file_name: str, file_bytes: bytes,
                  db_path: Path | str = DB_PATH) -> tuple[int, bool]:
    """
    Ruan nje dokument te parsuar. Kthen (document_id, u_shtua_i_ri).
    Nese file-i eshte ruajtur me pare, kthen id-ne ekzistuese pa e dyfishuar.
    """
    init_db(db_path)
    h = file_hash(file_bytes)
    conn = get_conn(db_path)
    existing = conn.execute("SELECT id FROM documents WHERE file_hash = ?",
                            (h,)).fetchone()
    if existing:
        conn.close()
        return existing["id"], False

    cur = conn.execute(
        """INSERT INTO documents
           (file_hash, file_name, imported_at, doc_type, dossier_number, nuis,
            subject_name, legal_form, administrator, subject_phone, subject_email,
            subject_address, applicant_name, applicant_nid, applicant_phone,
            applicant_email, signed_by, signed_date, attached_documents)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (h, file_name, datetime.now().isoformat(timespec="seconds"),
         doc.doc_type, doc.dossier_number, doc.subject.nuis,
         doc.subject.name, doc.subject.legal_form, doc.subject.administrator,
         doc.subject.phone, doc.subject.email, doc.subject.address,
         f"{doc.applicant.first_name} {doc.applicant.last_name}".strip(),
         doc.applicant.nid, doc.applicant.phone, doc.applicant.email,
         doc.signed_by, doc.signed_date,
         json.dumps(doc.attached_documents, ensure_ascii=False)),
    )
    doc_id = cur.lastrowid

    for o in doc.beneficial_owners:
        conn.execute(
            """INSERT INTO beneficial_owners
               (document_id, owner_index, status, doc_type, nid, first_name,
                fatherhood, last_name, full_name, gender, citizenship, dob,
                prefecture, municipality, city, street, zip,
                ownership_type, control_type, date_determined, ownership_pct)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (doc_id, o.index, o.status, o.doc_type, o.nid, o.first_name,
             o.fatherhood, o.last_name, o.full_name, o.gender, o.citizenship,
             o.dob, o.prefecture, o.municipality, o.city, o.street, o.zip,
             o.ownership_type, o.control_type, o.date_determined, o.ownership_pct),
        )

    conn.commit()
    conn.close()
    return doc_id, True


# --------------------------------------------------------------------------- #
# Funksione leximi / kerkimi
# --------------------------------------------------------------------------- #
def list_documents(db_path: Path | str = DB_PATH) -> list:
    conn = get_conn(db_path)
    rows = conn.execute(
        "SELECT * FROM documents ORDER BY imported_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def list_owners(db_path: Path | str = DB_PATH) -> list:
    conn = get_conn(db_path)
    rows = conn.execute(
        """SELECT b.*, d.nuis, d.subject_name, d.dossier_number
           FROM beneficial_owners b JOIN documents d ON d.id = b.document_id
           ORDER BY b.document_id, b.owner_index""").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def search(term: str, db_path: Path | str = DB_PATH) -> list:
    like = f"%{term}%"
    conn = get_conn(db_path)
    rows = conn.execute(
        """SELECT * FROM documents
           WHERE nuis LIKE ? OR subject_name LIKE ? OR dossier_number LIKE ?
                 OR administrator LIKE ?
           ORDER BY imported_at DESC""",
        (like, like, like, like)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------- #
# Ruajtja e ekstraktit te thjeshtë
# --------------------------------------------------------------------------- #
def save_simple_extract(ex, file_name: str, file_bytes: bytes,
                        db_path: Path | str = DB_PATH) -> tuple[int, bool]:
    init_db(db_path)
    h = file_hash(file_bytes)
    conn = get_conn(db_path)
    existing = conn.execute("SELECT id FROM subjects WHERE file_hash = ?",
                            (h,)).fetchone()
    if existing:
        conn.close()
        return existing["id"], False

    cur = conn.execute(
        """INSERT INTO subjects
           (file_hash, file_name, imported_at, doc_type, nuis, name, legal_form,
            reg_date, founding_date, duration, address, capital, capital_value,
            quotes_total, activity, admin_term, appointment_procedure,
            power_limits, other_locations, trade_name, email, phone, status,
            extract_date)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (h, file_name, datetime.now().isoformat(timespec="seconds"),
         ex.doc_type, ex.nuis, ex.name, ex.legal_form, ex.reg_date,
         ex.founding_date, ex.duration, ex.address, ex.capital, ex.capital_value,
         ex.quotes_total, ex.activity, ex.admin_term, ex.appointment_procedure,
         ex.power_limits, ex.other_locations, ex.trade_name, ex.email, ex.phone,
         ex.status, ex.extract_date),
    )
    sid = cur.lastrowid

    for a in ex.administrators:
        conn.execute("INSERT INTO administrators (subject_id, name, term) "
                     "VALUES (?,?,?)", (sid, a, ex.admin_term))
    for p in ex.partners:
        conn.execute(
            """INSERT INTO partners
               (subject_id, name, capital_cash, capital_kind, shares, pct)
               VALUES (?,?,?,?,?,?)""",
            (sid, p.name, p.capital_cash, p.capital_kind, p.shares, p.pct))

    conn.commit()
    conn.close()
    return sid, True


def save(doc, file_name: str, file_bytes: bytes,
         db_path: Path | str = DB_PATH) -> tuple[int, bool]:
    """Ruan cilindo tip dokumenti, duke zbuluar vetvetiu se cilit i perket."""
    if getattr(doc, "kind", "") == "simple_extract":
        return save_simple_extract(doc, file_name, file_bytes, db_path)
    return save_document(doc, file_name, file_bytes, db_path)


def list_subjects(db_path: Path | str = DB_PATH) -> list:
    conn = get_conn(db_path)
    rows = conn.execute(
        "SELECT * FROM subjects ORDER BY imported_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def list_partners(db_path: Path | str = DB_PATH) -> list:
    conn = get_conn(db_path)
    rows = conn.execute(
        """SELECT p.*, s.nuis, s.name AS subjekti
           FROM partners p JOIN subjects s ON s.id = p.subject_id
           ORDER BY p.subject_id""").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def search_subjects(term: str, db_path: Path | str = DB_PATH) -> list:
    like = f"%{term}%"
    conn = get_conn(db_path)
    rows = conn.execute(
        """SELECT * FROM subjects
           WHERE nuis LIKE ? OR name LIKE ? OR trade_name LIKE ?
           ORDER BY imported_at DESC""", (like, like, like)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


if __name__ == "__main__":
    init_db()
    print("Databaza u inicializua ne:", DB_PATH)


def list_administrators(db_path: Path | str = DB_PATH) -> list:
    conn = get_conn(db_path)
    rows = conn.execute(
        """SELECT a.*, s.nuis, s.name AS subjekti
           FROM administrators a JOIN subjects s ON s.id = a.subject_id
           ORDER BY a.subject_id""").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_subject_full(subject_id: int, db_path: Path | str = DB_PATH) -> dict | None:
    """Kthen subjektin me administratorët dhe ortakët, gati për gjenerim dokumentash."""
    conn = get_conn(db_path)
    subj = conn.execute("SELECT * FROM subjects WHERE id = ?", (subject_id,)).fetchone()
    if not subj:
        conn.close()
        return None
    admins = conn.execute(
        "SELECT * FROM administrators WHERE subject_id = ? ORDER BY id", (subject_id,)
    ).fetchall()
    partners = conn.execute(
        "SELECT * FROM partners WHERE subject_id = ? ORDER BY id", (subject_id,)
    ).fetchall()
    conn.close()
    return {
        "subject": dict(subj),
        "administrators": [dict(r) for r in admins],
        "partners": [dict(r) for r in partners],
    }
