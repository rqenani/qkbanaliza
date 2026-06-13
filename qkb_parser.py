"""
qkb_parser.py
=============
Parser per ekstraktet/aplikimet e QKB (Qendra Kombetare e Biznesit) ne format PDF.

Versioni aktual mbeshtet plotesisht dokumentet e tipit:
    "APLIKIM PER NDRYSHIM TE TE DHENAVE TE PRONARIT PERFITUES"
dhe eshte ndertuar qe te zgjerohet lehte per tipe te tjera ekstraktesh.

Perdorimi:
    from qkb_parser import parse_pdf
    data = parse_pdf("Signed_agimiporosia.pdf")
"""

from __future__ import annotations
import re
import unicodedata
from dataclasses import dataclass, field, asdict
from typing import Optional

import pdfplumber


# --------------------------------------------------------------------------- #
# Strukturat e te dhenave
# --------------------------------------------------------------------------- #
@dataclass
class Subject:
    nuis: str = ""
    name: str = ""
    legal_form: str = ""
    administrator: str = ""
    phone: str = ""
    email: str = ""
    address: str = ""


@dataclass
class Applicant:
    doc_type: str = ""
    nid: str = ""
    first_name: str = ""
    fatherhood: str = ""
    last_name: str = ""
    dob: str = ""
    auth_doc_date: str = ""
    phone: str = ""
    email: str = ""
    address: str = ""


@dataclass
class BeneficialOwner:
    index: Optional[int] = None
    status: str = ""            # I RI / I NDRYSHUAR / LARGOHET
    doc_type: str = ""
    nid: str = ""
    first_name: str = ""
    fatherhood: str = ""
    last_name: str = ""
    gender: str = ""
    citizenship: str = ""
    dob: str = ""
    # adresa e rezidences
    prefecture: str = ""
    municipality_unit: str = ""
    municipality: str = ""
    city: str = ""
    street: str = ""
    zip: str = ""
    # pronesia
    ownership_type: str = ""
    control_type: str = ""
    date_determined: str = ""
    ownership_pct: str = ""

    @property
    def full_name(self) -> str:
        return " ".join(p for p in (self.first_name, self.last_name) if p).strip()


@dataclass
class QKBDocument:
    kind: str = "bo_app"          # aplikim per pronar perfitues
    doc_type: str = ""
    dossier_number: str = ""
    subject: Subject = field(default_factory=Subject)
    applicant: Applicant = field(default_factory=Applicant)
    beneficial_owners: list = field(default_factory=list)
    attached_documents: list = field(default_factory=list)
    signed_by: str = ""
    signed_date: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


# --------------------------------------------------------------------------- #
# Ndihmesa per normalizimin e etiketave
# --------------------------------------------------------------------------- #
def _norm(s: Optional[str]) -> str:
    """Normalizon nje etikete: heq numerimin, hapesirat e tepruara, ':' fundore."""
    if not s:
        return ""
    s = s.replace("\n", " ")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^\d+\.\s*", "", s)          # heq "1." "2." ne fillim
    s = s.rstrip(":").strip()
    return s.lower()


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if unicodedata.category(c) != "Mn")


def _key(s: Optional[str]) -> str:
    """Celes pa thekse per krahasim te qendrueshem."""
    return _strip_accents(_norm(s))


# Hartat etikete -> fushe, per cdo kontekst
SUBJECT_LABELS = {
    "nuis": "nuis",
    "emri i subjektit raportues": "name",
    "forma ligjore": "legal_form",
    "administrator": "administrator",
    "nr. tel": "phone",
    "email": "email",
    "adresa": "address",
}

APPLICANT_LABELS = {
    "lloji i dokumentit te identifikimit": "doc_type",
    "nid": "nid",
    "emri": "first_name",
    "atesia": "fatherhood",
    "mbiemri": "last_name",
    "datelindja": "dob",
    "data e dokumentit te autorizimit": "auth_doc_date",
    "nr. tel": "phone",
    "email": "email",
    "adresa": "address",
}

OWNER_IDENT_LABELS = {
    "lloji i dokumentit te identifikimit": "doc_type",
    "nid": "nid",
    "emri": "first_name",
    "atesia": "fatherhood",
    "mbiemri": "last_name",
    "gjinia": "gender",
    "shtetesia": "citizenship",
    "datelindja": "dob",
}

OWNER_ADDR_LABELS = {
    "prefektura/qarku": "prefecture",
    "njesia bashkiake": "municipality_unit",
    "bashkia": "municipality",
    "qyteti/fshati": "city",
    "rruga": "street",
    "kodi zip": "zip",
}

OWNER_OWN_LABELS = {
    "lloji i pronesise": "ownership_type",
    "lloji i kontrollit": "control_type",
    "data e percaktimit si pronar perfitues": "date_determined",
    "perqindja e pronesise": "ownership_pct",
}

# Etiketat e seksioneve (rreshta nje-qelizore)
SEC_SUBJECT = "te dhenat e pergjithshme te subjektit raportues"
SEC_APPLICANT = "te dhenat mbi aplikantin"
SEC_ADDR = "adresa e rezidences se perhershme"
SEC_OWN = "pronesia"
SEC_DOCS = "lista e dokumenteve shoqeruese"

# Etiketat e statusit te pronarit perfitues
STATUS_MAP = [
    ("ndryshim i te dhenave ekzistuese", "I NDRYSHUAR"),
    ("qe largohet", "LARGOHET"),
    ("i ri", "I RI"),
    ("qe shtohet", "I RI"),
]


def _owner_index(cell: str):
    m = re.search(r"pronari perfitues nr\.?\s*(\d+)", _key(cell))
    return int(m.group(1)) if m else None


def _status_from(cell_key: str):
    for needle, status in STATUS_MAP:
        if needle in cell_key:
            return status
    return None


# --------------------------------------------------------------------------- #
# Zbulimi i gjinise (kutiza me shenje ✓ eshte grafik vektorial, jo tekst)
# --------------------------------------------------------------------------- #
def _selected_genders(page) -> list:
    """Kthen listen e gjinive te zgjedhura ne rendin vertikal (lart -> poshte)."""
    words = page.extract_words()
    gender_words = [w for w in words if w["text"] in ("Femer", "Femër", "Mashkull")]
    curves = page.curves
    small_rects = [r for r in page.rects
                   if (r["x1"] - r["x0"]) < 12 and (r["bottom"] - r["top"]) < 12]

    events = []
    for w in gender_words:
        cy = (w["top"] + w["bottom"]) / 2
        box = None
        for r in small_rects:
            ry = (r["top"] + r["bottom"]) / 2
            if abs(ry - cy) < 6 and r["x1"] <= w["x0"] and (w["x0"] - r["x1"]) < 18:
                box = r
                break
        if not box:
            continue
        checked = any(
            box["x0"] - 1 <= (c["x0"] + c["x1"]) / 2 <= box["x1"] + 1
            and box["top"] - 1 <= (c["top"] + c["bottom"]) / 2 <= box["bottom"] + 1
            for c in curves
        )
        if checked:
            label = "Mashkull" if w["text"] == "Mashkull" else "Femër"
            events.append((round(w["top"], 1), label))
    events.sort()
    return [g for _, g in events]


# --------------------------------------------------------------------------- #
# Ndihmesa per rreshtat e tabeles
# --------------------------------------------------------------------------- #
def _clean(v):
    if v is None:
        return None
    return re.sub(r"[ \t]+", " ", v.replace("\n", " ")).strip()


def _pairs(row) -> list:
    """
    Nga nje rresht tabele kthen cifte (etikete, vlere).
    Heq qelizat None por ruan stringjet bosh (vlere e zbrazet eshte e vlefshme).
    """
    cells = [c for c in row if c is not None]
    out = []
    i = 0
    all_label_keys = (set(SUBJECT_LABELS) | set(APPLICANT_LABELS)
                      | set(OWNER_IDENT_LABELS) | set(OWNER_ADDR_LABELS)
                      | set(OWNER_OWN_LABELS))
    while i < len(cells):
        k = _key(cells[i])
        if k in all_label_keys:
            val = ""
            if i + 1 < len(cells) and _key(cells[i + 1]) not in all_label_keys:
                val = _clean(cells[i + 1]) or ""
                i += 1
            out.append((k, val))
        i += 1
    return out


# --------------------------------------------------------------------------- #
# Parser-i kryesor
# --------------------------------------------------------------------------- #
def parse_bo_app(src) -> QKBDocument:
    """Parser per 'Aplikim per ndryshim te te dhenave te pronarit perfitues'."""
    doc = QKBDocument(kind="bo_app")
    section = None
    current_owner: Optional[BeneficialOwner] = None
    pending_status = ""
    gender_queue: list = []

    _seek(src)
    with pdfplumber.open(src) as pdf:
        for page in pdf.pages:
            gender_queue = _selected_genders(page)   # rivendoset per faqe
            page_text = page.extract_text() or ""

            # Titulli / tipi i dokumentit (faqja e pare)
            if not doc.doc_type:
                m = re.search(r"(APLIKIM[^\n]+|EKSTRAKT[^\n]+)", page_text)
                if m:
                    doc.doc_type = _clean(m.group(1))
            if not doc.dossier_number:
                m = re.search(r"(RPP\w+|[A-Z]{2,3}\d{10,})", page_text)
                if m:
                    doc.dossier_number = m.group(1)

            # Nenshkrimi (faqja e fundit)
            m = re.search(r"N[eë]nshkrimi:\s*(.+?)\s*(?:Data:|$)", page_text)
            if m:
                doc.signed_by = _clean(m.group(1))
            m = re.search(r"Data:\s*([0-3]?\d/[01]?\d/\d{4})", page_text)
            if m:
                doc.signed_date = m.group(1)

            # Dokumentet e bashkangjitura (emrat e file-ave .pdf)
            for fn in re.findall(r"([^\n]+?\.pdf)", page_text):
                fn = _clean(fn)
                if fn and fn not in doc.attached_documents:
                    doc.attached_documents.append(fn)

            for table in page.extract_tables():
                for row in table:
                    non_empty = [c for c in row if c]
                    # ----- rreshtat nje-qelizore = tituj seksionesh / status -----
                    if len(non_empty) == 1:
                        ck = _key(non_empty[0])
                        idx = _owner_index(non_empty[0])
                        status = _status_from(ck)
                        if status:
                            pending_status = status
                            continue
                        if idx is not None:
                            current_owner = BeneficialOwner(index=idx,
                                                            status=pending_status)
                            doc.beneficial_owners.append(current_owner)
                            section = "owner_ident"
                            continue
                        if SEC_SUBJECT in ck:
                            section = "subject"; continue
                        if SEC_APPLICANT in ck:
                            section = "applicant"; continue
                        if SEC_ADDR in ck:
                            section = "owner_addr"; continue
                        if ck == SEC_OWN or ck.startswith("pronesia"):
                            section = "owner_own"; continue
                        if SEC_DOCS in ck:
                            section = "docs"; current_owner = None; continue
                        # tituj te tjere -> i injorojme
                        continue

                    # ----- rreshtat me cifte etikete/vlere -----
                    for lk, val in _pairs(row):
                        if section == "subject" and lk in SUBJECT_LABELS:
                            setattr(doc.subject, SUBJECT_LABELS[lk], val)
                        elif section == "applicant" and lk in APPLICANT_LABELS:
                            setattr(doc.applicant, APPLICANT_LABELS[lk], val)
                        elif section == "owner_ident" and current_owner:
                            f = OWNER_IDENT_LABELS.get(lk)
                            if f == "gender":
                                current_owner.gender = (gender_queue.pop(0)
                                                        if gender_queue else "")
                            elif f:
                                setattr(current_owner, f, val)
                        elif section == "owner_addr" and current_owner:
                            f = OWNER_ADDR_LABELS.get(lk)
                            if f:
                                setattr(current_owner, f, val)
                        elif section == "owner_own" and current_owner:
                            f = OWNER_OWN_LABELS.get(lk)
                            if f:
                                setattr(current_owner, f, val)

    return doc


# =========================================================================== #
#  EKSTRAKT I THJESHTE I REGJISTRIT TREGTAR
# =========================================================================== #
@dataclass
class Partner:
    name: str = ""
    capital_cash: str = ""        # vlera ne para
    capital_kind: str = ""        # vlera ne natyre
    shares: str = ""              # numri i pjeseve
    pct: str = ""                 # perqindja


@dataclass
class SimpleExtract:
    kind: str = "simple_extract"
    doc_type: str = "Ekstrakt i Thjeshtë"
    nuis: str = ""
    name: str = ""
    legal_form: str = ""
    reg_date: str = ""
    founding_date: str = ""
    duration: str = ""
    address: str = ""
    capital: str = ""             # teksti origjinal p.sh. "100.000,00"
    capital_value: Optional[float] = None   # numri i pastruar
    quotes_total: str = ""
    activity: str = ""
    administrators: list = field(default_factory=list)   # lista emrash
    admin_term: str = ""
    appointment_procedure: str = ""
    power_limits: str = ""
    partners: list = field(default_factory=list)         # lista Partner
    other_locations: str = ""
    trade_name: str = ""
    email: str = ""
    phone: str = ""
    status: str = ""
    extract_date: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# nen-etikete (e normalizuar, pa thekse) -> celes i brendshem
_SIMPLE_LABELS = [
    ("nuis", "nuis"), ("numri unik", "nuis"),
    ("data e regjistrimit", "reg_date"),
    ("emri i subjektit", "name"),
    ("forma ligjore", "legal_form"),
    ("data e themelimit", "founding_date"),
    ("kohezgjatja", "duration"),
    ("zyra qendrore", "address"),
    ("vlera e kapitalit", "p_capital"),
    ("numri i pergjithshem i kuotave", "quotes_total"),
    ("kapitali", "capital"),
    ("objekti i aktivitetit", "activity"),
    ("administratori", "administrators"),
    ("afati i emerimit", "admin_term"),
    ("procedura e emerimit", "appointment_procedure"),
    ("kufizimet e kompetencave", "power_limits"),
    ("ortaket", "p_name"),
    ("numri i pjeseve", "p_shares"),
    ("pjesemarrja ne perqindje", "p_pct"),
    ("komente", "p_comments"),
    ("vende te tjera", "other_locations"),
    ("te dhena qe njoftohen", "voluntary_data"),
    ("statusi", "status"),
]


def _simple_label_key(norm: str):
    for needle, key in _SIMPLE_LABELS:
        if needle in norm:
            return key
    return None


def _norm_simple(s: Optional[str]) -> str:
    """Normalizon nje nen-etikete te ekstraktit (heq numerimin 8. / 8.1 etj.)."""
    if not s:
        return ""
    s = s.replace("\n", " ")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"^\d+(?:\.\d+)?\.?\s*", "", s)
    return _strip_accents(s).rstrip(":").strip().lower()


def _flatten(v: str) -> str:
    """Kthen nje vlere shumerreshtore ne nje rresht te vetem."""
    return re.sub(r"\s+", " ", (v or "").replace("\n", " ")).strip()


def _alb_number(s: str):
    """'100.000,00' -> 100000.0 ; kthen None nese s'gjendet numer."""
    if not s:
        return None
    m = re.search(r"[\d.\s]*\d(?:[.,]\d+)*", s)
    if not m:
        return None
    raw = m.group(0).strip().replace(" ", "")
    raw = raw.replace(".", "").replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return None


def parse_simple_extract(src) -> SimpleExtract:
    """Parser per 'Ekstrakt i Regjistrit Tregtar' (ekstrakt i thjeshtë)."""
    rows = []
    full_text = ""
    _seek(src)
    with pdfplumber.open(src) as pdf:
        for page in pdf.pages:
            full_text += (page.extract_text() or "") + "\n"
            for t in page.extract_tables():
                rows.extend(t)

    raw: dict = {}
    i, n = 0, len(rows)
    while i < n:
        col0 = rows[i][0]
        if col0 is None or not str(col0).strip():
            i += 1
            continue
        sublabels = [s for s in str(col0).split("\n") if s.strip()]
        keys = [_simple_label_key(_norm_simple(s)) for s in sublabels]
        values = [_clean(" ".join(c for c in rows[i][1:] if c)) or ""]
        j = i + 1
        while j < n and (rows[j][0] is None or not str(rows[j][0]).strip()):
            values.append(_clean(" ".join(c for c in rows[j][1:] if c)) or "")
            j += 1
        for idx, key in enumerate(keys):
            if key and idx < len(values) and key not in raw:
                raw[key] = values[idx]
        i = j

    ex = SimpleExtract()
    ex.nuis = _flatten(raw.get("nuis", ""))
    ex.name = _flatten(raw.get("name", ""))
    ex.legal_form = _flatten(raw.get("legal_form", ""))
    ex.reg_date = _flatten(raw.get("reg_date", ""))
    ex.founding_date = _flatten(raw.get("founding_date", ""))
    ex.duration = _flatten(raw.get("duration", ""))
    ex.address = _flatten(raw.get("address", ""))
    ex.capital = _flatten(raw.get("capital", ""))
    ex.capital_value = _alb_number(ex.capital)
    ex.quotes_total = _flatten(raw.get("quotes_total", ""))
    ex.activity = _flatten(raw.get("activity", ""))
    ex.admin_term = _flatten(raw.get("admin_term", ""))
    ex.appointment_procedure = _flatten(raw.get("appointment_procedure", ""))
    ex.power_limits = _flatten(raw.get("power_limits", ""))
    ex.other_locations = _flatten(raw.get("other_locations", ""))
    ex.status = _flatten(raw.get("status", ""))

    # administratoret (mund te jene disa, te ndare me presje ose rresht te ri)
    admins = re.split(r"[\n,]+", raw.get("administrators", ""))
    ex.administrators = [a.strip() for a in admins if a.strip()]

    # ortaket
    pnames = re.split(r"[\n,]+", raw.get("p_name", ""))
    pnames = [p.strip() for p in pnames if p.strip()]
    pcap = raw.get("p_capital", "")
    cash = re.search(r"Para:\s*([\d.,]+)", pcap)
    kind = re.search(r"Natyr[eë]:\s*([\d.,]+)", pcap)
    for k, nm in enumerate(pnames):
        ex.partners.append(Partner(
            name=nm,
            capital_cash=cash.group(1) if (cash and k == 0) else "",
            capital_kind=kind.group(1) if (kind and k == 0) else "",
            shares=_flatten(raw.get("p_shares", "")) if k == 0 else "",
            pct=_flatten(raw.get("p_pct", "")) if k == 0 else "",
        ))

    # te dhenat vullnetare (emri tregtar, email, telefon)
    vol = raw.get("voluntary_data", "")
    m = re.search(r"Emri Tregtar:\s*(.+?)(?:\s+E-?Mail:|\s+Telefon:|$)", vol)
    if m:
        ex.trade_name = m.group(1).strip()
    m = re.search(r"E-?Mail:\s*([^\s]+)", vol)
    if m:
        ex.email = m.group(1).strip()
    m = re.search(r"Telefon:\s*([+\d]+)", vol)
    if m:
        ex.phone = m.group(1).strip()

    # data e ekstraktit
    m = re.search(r"Dat[eë]:\s*([0-3]?\d/[01]?\d/\d{4})", full_text)
    if m:
        ex.extract_date = m.group(1)

    return ex


# =========================================================================== #
#  DISPECER: zbulon tipin e dokumentit dhe therret parser-in e duhur
# =========================================================================== #
def _seek(src):
    try:
        src.seek(0)
    except Exception:
        pass


def _first_text(src) -> str:
    _seek(src)
    with pdfplumber.open(src) as pdf:
        return (pdf.pages[0].extract_text() or "")


def detect_kind(text: str) -> str:
    u = _strip_accents(text or "").upper()
    if "EKSTRAKT I REGJISTRIT TREGTAR" in u:
        return "simple_extract"
    if "PRONARIT PERFITUES" in u or "PRONARI PERFITUES" in u:
        return "bo_app"
    return "unknown"


def parse_pdf(src):
    """
    Pika kryesore e hyrjes. Zbulon vetvetiu tipin e ekstraktit dhe kthen:
      - SimpleExtract  per ekstraktin e thjeshtë
      - QKBDocument    per aplikimin e pronarit perfitues
    'src' mund te jete rruge skedari ose objekt file-i (BytesIO).
    """
    kind = detect_kind(_first_text(src))
    if kind == "simple_extract":
        return parse_simple_extract(src)
    if kind == "bo_app":
        return parse_bo_app(src)
    raise ValueError("Tipi i dokumentit nuk u njoh (jo ekstrakt i thjeshtë "
                     "as aplikim pronari përfitues).")


if __name__ == "__main__":
    import json
    import sys
    p = sys.argv[1] if len(sys.argv) > 1 else \
        "/mnt/user-data/uploads/ekstrakt_i_thjeshtë_2026-06-13T13-48-15-422Z.pdf"
    res = parse_pdf(p)
    print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
