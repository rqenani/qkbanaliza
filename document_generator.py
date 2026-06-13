from __future__ import annotations

import io
import os
import re
import json
import datetime as dt
from typing import Any

import requests
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH


DOC_TYPES = {
    "autorizim_qkb": "Autorizim për QKB",
    "vendim_admin": "Vendim riemërim / emërim administratori",
    "vendim_fitimi": "Vendim njohje rezultati dhe shpërndarje fitimi",
    "deklarate_adrese": "Deklaratë / kërkesë për të dhëna subjekti",
    "shkrese_lire": "Shkresë e lirë nga AI",
}


def today_al() -> str:
    return dt.datetime.now().strftime("%d/%m/%Y")


def clean_filename(s: str) -> str:
    s = re.sub(r"[^\w\-\.]+", "_", (s or "dokument").strip(), flags=re.UNICODE)
    return re.sub(r"_+", "_", s).strip("_") or "dokument"


def first_admin(full: dict[str, Any]) -> str:
    admins = full.get("administrators") or []
    if admins:
        return admins[0].get("name") or ""
    return (full.get("subject") or {}).get("administrator") or ""


def partners_text(full: dict[str, Any]) -> str:
    partners = full.get("partners") or []
    if not partners:
        return ""
    parts = []
    for p in partners:
        name = p.get("name") or ""
        pct = p.get("pct") or ""
        shares = p.get("shares") or ""
        capital = p.get("capital_cash") or ""
        bits = [name]
        if pct:
            bits.append(f"{pct}%")
        if shares:
            bits.append(f"{shares} kuota")
        if capital:
            bits.append(f"kapital {capital}")
        parts.append(" (".join([bits[0], ", ".join(bits[1:]) + ")"]) if len(bits) > 1 else bits[0])
    return "; ".join(parts)


def subject_context(full: dict[str, Any]) -> str:
    s = full.get("subject") or {}
    lines = [
        f"Subjekti: {s.get('name','')}",
        f"NUIS/NIPT: {s.get('nuis','')}",
        f"Forma ligjore: {s.get('legal_form','')}",
        f"Statusi: {s.get('status','')}",
        f"Kapitali: {s.get('capital','')}",
        f"Nr. i përgjithshëm i kuotave: {s.get('quotes_total','')}",
        f"Adresa: {s.get('address','')}",
        f"Objekti: {s.get('activity','')}",
        f"Administratori/ët: {', '.join([a.get('name','') for a in full.get('administrators', [])]) or s.get('administrator','')}",
        f"Afati administratorit: {s.get('admin_term','')}",
        f"Ortakët: {partners_text(full)}",
        f"Email: {s.get('email','')}",
        f"Telefon: {s.get('phone','')}",
        f"Data ekstraktit: {s.get('extract_date','')}",
    ]
    return "\n".join([x for x in lines if not x.endswith(": ")])


def local_template(doc_kind: str, full: dict[str, Any], params: dict[str, Any]) -> str:
    s = full.get("subject") or {}
    name = s.get("name") or "________________"
    nuis = s.get("nuis") or "________________"
    form = s.get("legal_form") or "________________"
    capital = s.get("capital") or "________________"
    quotes = s.get("quotes_total") or "________________"
    address = s.get("address") or "________________"
    status = s.get("status") or "________________"
    admin = params.get("administrator") or first_admin(full) or "________________"
    auth_person = params.get("authorized_person") or "Rubin Qenani"
    date = params.get("date") or today_al()
    place = params.get("place") or "Elbasan"
    purpose = params.get("purpose") or "kryerjen e aplikimeve pranë Qendrës Kombëtare të Biznesit dhe ndjekjen e procedurave përkatëse"
    partners = partners_text(full) or "sipas të dhënave të ekstraktit të QKB-së"
    profit = params.get("profit") or "________________"
    fiscal_year = params.get("fiscal_year") or str(dt.datetime.now().year - 1)
    new_admin = params.get("new_admin") or admin
    new_admin_from = params.get("new_admin_from") or date
    new_admin_to = params.get("new_admin_to") or "________________"
    extra = params.get("extra") or ""

    if doc_kind == "autorizim_qkb":
        return f"""AUTORIZIM

Sot, më datë {date}, në {place}, unë {admin}, në cilësinë e administratorit të subjektit {name}, me NUIS/NIPT {nuis}, forma ligjore {form}, autorizoj z. {auth_person} të kryejë në emër dhe për llogari të subjektit veprimet e nevojshme për {purpose}.

Personi i autorizuar ka të drejtë të paraqesë, nënshkruajë dhe tërheqë dokumentacionin përkatës, si dhe të ndjekë komunikimet me institucionet publike deri në përfundimin e procedurës.

Të dhënat e subjektit sipas ekstraktit:
Emri i subjektit: {name}
NUIS/NIPT: {nuis}
Kapitali: {capital}
Nr. i kuotave: {quotes}
Administrator: {admin}
Statusi: {status}
Adresa: {address}

Ky autorizim lëshohet për përdorim pranë QKB-së dhe institucioneve përkatëse.

AUTORIZUESI
{admin}
"""

    if doc_kind == "vendim_admin":
        return f"""VENDIM I ASAMBLESË SË ORTAKËVE
I SHOQËRISË “{name}”

Sot, më datë {date}, në {place}, ortaku/ortakët e shoqërisë “{name}”, me NUIS/NIPT {nuis}, forma ligjore {form}, me kapital {capital} dhe numër të përgjithshëm kuotash {quotes}, u mblodhën për të shqyrtuar çështjen e administrimit të shoqërisë.

Të pranishëm janë ortakët: {partners}.

Pas shqyrtimit të të dhënave të shoqërisë dhe nevojës për vijimin e administrimit, asambleja vendosi:

1. Të emërojë/riemërojë administrator të shoqërisë z. {new_admin}.
2. Afati i emërimit të administratorit të jetë nga data {new_admin_from} deri më datë {new_admin_to}.
3. Administratori ka të gjitha kompetencat e parashikuara nga ligji dhe aktet e shoqërisë, përveç rasteve kur kufizime të posaçme janë vendosur në statut ose në vendime të tjera të asamblesë.
4. Të autorizohet personi i ngarkuar për të kryer aplikimin dhe depozitimin e këtij vendimi pranë QKB-së.

Ky vendim hyn në fuqi menjëherë.

ORTAKU / ORTAKËT
____________________________
"""

    if doc_kind == "vendim_fitimi":
        return f"""VENDIM I ORTAKUT / ASAMBLESË SË ORTAKËVE
PËR NJOHJEN E REZULTATIT DHE SHPËRNDARJEN E FITIMIT

Sot, më datë {date}, në {place}, ortaku/ortakët e subjektit “{name}”, me NUIS/NIPT {nuis}, pasi shqyrtuan pasqyrat financiare dhe rezultatin tatimor për vitin ushtrimor {fiscal_year}, vendosën:

1. Të miratohet dhe të njihet rezultati financiar/tatimor i vitit {fiscal_year} në vlerën {profit} lekë, sipas pasqyrave financiare të përgatitura.
2. Rezultati i miratuar të pasqyrohet në librat kontabël dhe në dokumentacionin financiar të subjektit.
3. Shpërndarja ose mosshpërndarja e fitimit të kryhet sipas vendimmarrjes së ortakut/ortakëve dhe detyrimeve ligjore në fuqi.
4. Administratori të kryejë veprimet e nevojshme për zbatimin e këtij vendimi.

Të dhënat e shoqërisë: kapitali {capital}, nr. kuotave {quotes}, ortakët: {partners}.

Ky vendim u lexua, u miratua dhe u nënshkrua rregullisht.

ORTAKU / ORTAKËT
____________________________
"""

    if doc_kind == "deklarate_adrese":
        return f"""DEKLARATË

Unë {admin}, në cilësinë e administratorit të subjektit “{name}”, me NUIS/NIPT {nuis}, deklaroj se të dhënat e subjektit sipas ekstraktit të QKB-së janë si më poshtë:

Emri i subjektit: {name}
Forma ligjore: {form}
Statusi: {status}
Kapitali: {capital}
Nr. i kuotave: {quotes}
Administrator: {admin}
Ortakët: {partners}
Adresa: {address}

{extra}

Kjo deklaratë lëshohet me kërkesë të subjektit për përdorim sipas nevojës.

{place}, më {date}

DEKLARUESI
{admin}
"""

    return f"""SHKRESË

Të dhënat e subjektit:
{subject_context(full)}

Kërkesa / udhëzimi:
{extra or 'Shkruaj dokumentin sipas të dhënave të mësipërme.'}
"""


def make_prompt(doc_kind: str, full: dict[str, Any], params: dict[str, Any]) -> str:
    return f"""Je asistent për një zyrë kontabiliteti në Shqipëri. Shkruaj një dokument zyrtar në shqip, me stil të pastër, profesional dhe të shkurtër. Mos shpik të dhëna që nuk janë në kontekst. Nëse mungon një e dhënë, vendos vijë bosh __________.

Lloji i dokumentit: {DOC_TYPES.get(doc_kind, doc_kind)}

Të dhënat nga ekstrakti i QKB:
{subject_context(full)}

Parametra shtesë:
{json.dumps(params, ensure_ascii=False, indent=2)}

Kthe vetëm tekstin final të dokumentit, pa komente shpjeguese.
"""


def call_ai(prompt: str, provider: str, api_key: str, model: str, base_url: str = "", timeout: int = 90) -> str:
    provider = (provider or "").lower().strip()
    if not provider or provider == "off":
        raise RuntimeError("AI nuk është aktivizuar.")
    if not api_key:
        raise RuntimeError("Mungon API key për AI.")

    if provider in {"openai", "openai-compatible", "openai_compatible"}:
        url = (base_url.rstrip("/") if base_url else "https://api.openai.com/v1") + "/chat/completions"
        payload = {
            "model": model or "gpt-4o-mini",
            "messages": [
                {"role": "system", "content": "Përgjigju vetëm në shqip dhe vetëm me tekstin e dokumentit."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
        r = requests.post(url, headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, json=payload, timeout=timeout)
        if r.status_code >= 400:
            raise RuntimeError(f"AI gabim {r.status_code}: {r.text[:800]}")
        data = r.json()
        return data["choices"][0]["message"]["content"].strip()

    if provider in {"anthropic", "claude"}:
        url = "https://api.anthropic.com/v1/messages"
        payload = {
            "model": model or "claude-3-5-sonnet-latest",
            "max_tokens": 3000,
            "temperature": 0.2,
            "messages": [{"role": "user", "content": prompt}],
        }
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        r = requests.post(url, headers=headers, json=payload, timeout=timeout)
        if r.status_code >= 400:
            raise RuntimeError(f"Claude gabim {r.status_code}: {r.text[:800]}")
        data = r.json()
        parts = data.get("content", [])
        return "\n".join(p.get("text", "") for p in parts if p.get("type") == "text").strip()

    raise RuntimeError(f"Provider i panjohur AI: {provider}")


def generate_document_text(doc_kind: str, full: dict[str, Any], params: dict[str, Any], use_ai: bool = False,
                           provider: str = "off", api_key: str = "", model: str = "", base_url: str = "") -> tuple[str, str]:
    if use_ai:
        prompt = make_prompt(doc_kind, full, params)
        return call_ai(prompt, provider, api_key, model, base_url), "AI"
    return local_template(doc_kind, full, params), "Template"


def docx_bytes(title: str, body: str) -> bytes:
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Pt(56)
    section.bottom_margin = Pt(56)
    section.left_margin = Pt(56)
    section.right_margin = Pt(56)

    styles = doc.styles
    styles["Normal"].font.name = "Arial"
    styles["Normal"].font.size = Pt(11)

    first_line = (body.strip().splitlines() or [title])[0].strip()
    heading = doc.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = heading.add_run(first_line.upper() if first_line else title.upper())
    run.bold = True
    run.font.size = Pt(14)

    lines = body.strip().splitlines()
    start = 1 if lines and lines[0].strip().upper() == first_line.upper() else 0
    for raw in lines[start:]:
        line = raw.rstrip()
        if not line:
            doc.add_paragraph("")
            continue
        p = doc.add_paragraph()
        if line.isupper() and len(line) < 90:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(line)
            r.bold = True
        else:
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.add_run(line)

    bio = io.BytesIO()
    doc.save(bio)
    return bio.getvalue()
