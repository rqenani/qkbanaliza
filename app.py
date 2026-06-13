"""
app.py  -  Parser QKB + API

Versioni FIX: lidhja me API nuk bën më shumë tentativa të gjata që e lënë
programin duke u rrotulluar. Lexon OpenAPI kur mundet, përdor path-et e sakta,
dhe jep debug të qartë kur API nuk kthen PDF.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from qkb_parser import parse_pdf
import database as db

from document_generator import (
    DOC_TYPES,
    clean_filename,
    docx_bytes,
    generate_document_text,
    subject_context,
    today_al,
)

from api_client import (
    ApiConfig,
    ApiError,
    DEFAULT_API_BASE,
    discover_openapi,
    download_document,
    search_subjects,
    test_api,
)

st.set_page_config(page_title="Parser QKB + API", page_icon="📄", layout="wide")
db.init_db()


# --------------------------------------------------------------------------- #
# Ndihmesa
# --------------------------------------------------------------------------- #
def _to_excel(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        df.to_excel(w, index=False, sheet_name="QKB")
    return buf.getvalue()


def _export_buttons(df: pd.DataFrame, base: str):
    c1, c2 = st.columns(2)
    c1.download_button(
        "⬇️ Shkarko Excel",
        _to_excel(df),
        f"{base}.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    c2.download_button(
        "⬇️ Shkarko CSV",
        df.to_csv(index=False).encode("utf-8-sig"),
        f"{base}.csv",
        "text/csv",
    )


def _doc_summary(doc) -> dict:
    if getattr(doc, "kind", "") == "simple_extract":
        return {
            "NUIS": doc.nuis,
            "Subjekti": doc.name,
            "Forma": doc.legal_form,
            "Kapitali": doc.capital,
            "Kapitali_numër": doc.capital_value,
            "Nr. kuotave": doc.quotes_total,
            "Administratorë": ", ".join(doc.administrators),
            "Afati administratorit": doc.admin_term,
            "Ortakë": "; ".join(
                f"{p.name} | kapital {p.capital_cash or '-'} | pjesë {p.shares or '-'} | {p.pct or '-'}%"
                for p in doc.partners
            ),
            "Status": doc.status,
            "Email": doc.email,
            "Telefon": doc.phone,
            "Data ekstraktit": doc.extract_date,
        }
    return {
        "NUIS": doc.subject.nuis,
        "Subjekti": doc.subject.name,
        "Forma": doc.subject.legal_form,
        "Administrator": doc.subject.administrator,
        "Pronarë përfitues": len(doc.beneficial_owners),
        "Dosja": doc.dossier_number,
    }


def _show_doc(doc):
    summ = _doc_summary(doc)
    st.dataframe(pd.DataFrame([summ]), use_container_width=True, hide_index=True)
    with st.expander("JSON i parsuar"):
        st.json(doc.to_dict() if hasattr(doc, "to_dict") else summ)


def _save_parsed_pdf(pdf_bytes: bytes, file_name: str):
    doc = parse_pdf(io.BytesIO(pdf_bytes))
    _, is_new = db.save(doc, file_name, pdf_bytes)
    return doc, is_new


def _get_config() -> ApiConfig:
    return ApiConfig(
        base_url=st.session_state.get("api_base", DEFAULT_API_BASE),
        search_path=st.session_state.get("search_path", "/api/v1/search"),
        document_path=st.session_state.get("document_path", "/api/v1/documents"),
        timeout=int(st.session_state.get("api_timeout", 120)),
        connect_timeout=int(st.session_state.get("connect_timeout", 8)),
        verify_ssl=bool(st.session_state.get("verify_ssl", True)),
        allow_fallback_paths=bool(st.session_state.get("allow_fallback_paths", False)),
        max_attempts=int(st.session_state.get("max_attempts", 8)),
        operations=st.session_state.get("operations", {"search": [], "document": []}),
    )


def _store_config(cfg: ApiConfig):
    st.session_state["api_base"] = cfg.base_url
    st.session_state["search_path"] = cfg.search_path
    st.session_state["document_path"] = cfg.document_path
    st.session_state["api_timeout"] = cfg.timeout
    st.session_state["connect_timeout"] = cfg.connect_timeout
    st.session_state["verify_ssl"] = cfg.verify_ssl
    st.session_state["allow_fallback_paths"] = cfg.allow_fallback_paths
    st.session_state["max_attempts"] = cfg.max_attempts
    st.session_state["operations"] = cfg.operations


def _ops_to_jsonable(ops):
    out = {"search": [], "document": []}
    for k in out:
        for o in ops.get(k, []):
            out[k].append({
                "path": o.path, "method": o.method, "summary": o.summary,
                "operation_id": o.operation_id, "fields": o.fields, "required": o.required,
            })
    return out


# --------------------------------------------------------------------------- #
# UI kryesore
# --------------------------------------------------------------------------- #
st.title("📄 Parser QKB + API")
st.caption("Shkarko ekstraktin nga API → parso me motorin e Claude → ruaje në SQLite.")

with st.sidebar:
    st.header("⚙️ API")
    st.text_input("URL e API-së", DEFAULT_API_BASE, key="api_base")
    with st.expander("Path-et", expanded=True):
        st.text_input("Path kërkimi", "/api/v1/search", key="search_path")
        st.text_input("Path dokumenti", "/api/v1/documents", key="document_path")
    with st.expander("Avancuar / anti-ngrirje", expanded=False):
        st.number_input("Connect timeout sekonda", min_value=3, max_value=30, value=8, step=1, key="connect_timeout")
        st.number_input("Read timeout sekonda", min_value=30, max_value=300, value=120, step=15, key="api_timeout")
        st.number_input("Maksimum tentativa", min_value=1, max_value=30, value=4, step=1, key="max_attempts")
        st.checkbox("Provo edhe fallback path-e", value=False, key="allow_fallback_paths")
        st.checkbox("Verify SSL", value=True, key="verify_ssl")
    st.info("Nëse API ngec, hiq fallback path-et dhe vendos path-in fiks nga /docs.")


tab_api, tab_up, tab_subj, tab_docs, tab_part, tab_bo = st.tabs(
    ["🌐 Nga API", "⬆️ Ngarko PDF", "🏢 Subjektet", "🧾 Dokumente AI", "🤝 Ortakët", "👤 Pronarët përfitues"]
)

# --------------------------------------------------------------------------- #
# TAB API
# --------------------------------------------------------------------------- #
with tab_api:
    cfg = _get_config()

    st.subheader("1) Testo dhe zbulo API-n")
    c1, c2, c3 = st.columns([1, 1.2, 2])
    if c1.button("Testo API"):
        with st.status("Po testohet API...", expanded=True) as status:
            res = test_api(cfg)
            st.session_state["api_test_result"] = res
            status.update(label="Testi mbaroi", state="complete")

    if c2.button("Lexo /openapi.json", type="primary"):
        with st.status("Po lexohet OpenAPI...", expanded=True) as status:
            try:
                found = discover_openapi(cfg)
                _store_config(cfg)
                st.session_state["openapi_found"] = found
                status.write(f"Path kërkimi: `{cfg.search_path}`")
                status.write(f"Path dokumenti: `{cfg.document_path}`")
                status.update(label="OpenAPI u lexua", state="complete")
            except Exception as e:
                status.update(label="OpenAPI nuk u lexua", state="error")
                st.error(f"Nuk u lexua OpenAPI: {e}")

    if c3.button("Pastro debug / ndalo tentativat e vjetra"):
        for k in ["api_test_result", "openapi_found", "last_api_attempts", "search_result"]:
            st.session_state.pop(k, None)
        st.success("U pastrua debug-u.")

    if "api_test_result" in st.session_state:
        with st.expander("Rezultati i testit API", expanded=False):
            st.json(st.session_state["api_test_result"])

    if "openapi_found" in st.session_state:
        with st.expander("Path-et e gjetura nga OpenAPI", expanded=True):
            st.json(st.session_state["openapi_found"])

    st.divider()
    st.subheader("2) Merr ekstrakt direkt nga API")
    st.caption("Ky version përdor path-et e sakta nga Docs: /api/v1/search dhe /api/v1/documents. Për dokument dërgon {nipt, doc_type}.")

    cc1, cc2, cc3 = st.columns([1.2, 1.2, 1])
    nipt_doc = cc1.text_input("NIPT / NUIS", value="", placeholder="p.sh. L12608207E", key="doc_nipt")
    doc_type = cc2.selectbox("Tipi i dokumentit", ["Ekstrakt i Thjeshtë", "Ekstrakt Historik", "Çertifikatë RPP"])
    save_pdf_copy = cc3.checkbox("Ruaj PDF në dosje", value=True)

    auto_openapi = st.checkbox("Para shkarkimit lexo automatikisht /openapi.json", value=True)

    if st.button("⬇️ Shkarko, parso & ruaj", type="primary"):
        st.session_state.pop("last_api_attempts", None)
        if not nipt_doc.strip():
            st.warning("Vendos NIPT/NUIS.")
        else:
            with st.status("Po komunikohet me API...", expanded=True) as status:
                try:
                    if auto_openapi:
                        try:
                            status.write("Po lexoj /openapi.json për path-et reale...")
                            discover_openapi(cfg)
                            _store_config(cfg)
                            status.write(f"Path dokumenti i zgjedhur: `{cfg.document_path}`")
                        except Exception as e:
                            status.write(f"OpenAPI nuk u lexua, do përdor path-in manual: `{cfg.document_path}`. Gabim: {e}")

                    status.write("Po kërkoj PDF-in...")
                    pdf_bytes, meta = download_document(cfg, nipt_doc, doc_type)
                    fname = f"{nipt_doc.strip().upper()}_{doc_type.replace(' ', '_')}.pdf"
                    if save_pdf_copy:
                        Path("downloads").mkdir(exist_ok=True)
                        Path("downloads", fname).write_bytes(pdf_bytes)

                    status.write("PDF u mor. Po bëhet parsing...")
                    doc, is_new = _save_parsed_pdf(pdf_bytes, fname)
                    status.update(label="U shkarkua, u parsua dhe u ruajt", state="complete")
                    st.success("U ruajt i ri." if is_new else "Ekzistonte më parë, nuk u dyfishua.")
                    st.download_button("⬇️ Shkarko PDF-in", pdf_bytes, fname, "application/pdf")
                    with st.expander("Meta nga API", expanded=False):
                        st.json(meta)
                    _show_doc(doc)
                except ApiError as e:
                    st.session_state["last_api_attempts"] = e.attempts
                    status.update(label="API nuk ktheu PDF", state="error")
                    st.error(str(e))
                except Exception as e:
                    status.update(label="Gabim", state="error")
                    st.error(str(e))

    if "last_api_attempts" in st.session_state:
        with st.expander("Debug i tentativave të API-së", expanded=True):
            st.json(st.session_state["last_api_attempts"][-20:])
        st.warning(
            "Nëse këtu del 404/405, path-i është gabim. Nëse del 422, payload-i është gabim. "
            "Nëse del TIMEOUT, endpoint-i po ngec ose QKB po vonon. Merr path-in dhe fushat nga /docs dhe vendosi te sidebar."
        )

    st.divider()
    st.subheader("3) Kërko subjekt në API")
    s1, s2, s3 = st.columns(3)
    q_nipt = s1.text_input("NIPT", key="q_nipt")
    q_name = s2.text_input("Emri i subjektit", key="q_name")
    q_trade = s3.text_input("Emri tregtar", key="q_trade")
    s4, s5, s6 = st.columns(3)
    q_legal = s4.selectbox("Forma ligjore", ["", "Person Fizik", "Sh.p.k.", "Sh.a.", "Shoqëri Kolektive", "Degë e Shoqërisë së Huaj"])
    q_city = s5.text_input("Qyteti", key="q_city")
    q_admin = s6.text_input("Administrator", key="q_admin")
    q_owner = st.selectbox("Pronësia", ["", "Shqiptare (100%)", "E Huaj (100%)", "E Përbashkët"])

    if st.button("🔎 Kërko në API"):
        with st.status("Po kërkohet...", expanded=True) as status:
            if auto_openapi:
                try:
                    discover_openapi(cfg)
                    _store_config(cfg)
                    status.write(f"Path kërkimi: `{cfg.search_path}`")
                except Exception as e:
                    status.write(f"OpenAPI nuk u lexua: {e}")
            res = search_subjects(
                cfg, nipt=q_nipt, name=q_name, trade_name=q_trade,
                legal_form=q_legal, ownership=q_owner, city=q_city,
                administrator=q_admin,
            )
            st.session_state["search_result"] = res
            status.update(label="Kërkimi mbaroi", state="complete" if res.get("ok") else "error")

    if "search_result" in st.session_state:
        res = st.session_state["search_result"]
        if res.get("ok"):
            st.success(f"Kërkimi u krye. Path: {res.get('path')}")
            data = res.get("data")
            if isinstance(data, list):
                st.dataframe(pd.DataFrame(data), use_container_width=True)
            elif isinstance(data, dict):
                arr = data.get("results") or data.get("data") or data.get("items")
                if isinstance(arr, list):
                    st.dataframe(pd.DataFrame(arr), use_container_width=True)
                st.json(data)
            else:
                st.text(str(data))
        else:
            st.error("Kërkimi nuk dha rezultat. Shiko tentativat.")
            st.json(res.get("attempts", [])[-12:])

    st.divider()
    st.subheader("4) Bulk nga lista e klientëve")
    bulk = st.text_area(
        "Vendos një NIPT për rresht, ose 'Emër, NIPT'",
        height=160,
        placeholder="DEVIDON,L12608207E\nAGIMI UNION,K82802203A",
    )
    if st.button("🚀 Shkarko & ruaj listën"):
        lines = [x.strip() for x in bulk.splitlines() if x.strip()]
        if not lines:
            st.warning("Lista është bosh.")
        else:
            prog = st.progress(0)
            rows, errors = [], []
            for i, line in enumerate(lines, start=1):
                nipt = line.split(",")[-1].strip().upper()
                try:
                    pdf_bytes, meta = download_document(cfg, nipt, doc_type)
                    fname = f"{nipt}_{doc_type.replace(' ', '_')}.pdf"
                    Path("downloads").mkdir(exist_ok=True)
                    Path("downloads", fname).write_bytes(pdf_bytes)
                    doc, is_new = _save_parsed_pdf(pdf_bytes, fname)
                    row = _doc_summary(doc)
                    row["I ri"] = "Po" if is_new else "Jo"
                    row["API path"] = meta.get("path")
                    rows.append(row)
                except Exception as e:
                    errors.append({"NIPT": nipt, "Gabim": str(e)[:500]})
                prog.progress(i / len(lines))
            if rows:
                st.success(f"U përpunuan {len(rows)} dokumente.")
                st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            if errors:
                st.error(f"Dështuan {len(errors)} dokumente.")
                st.dataframe(pd.DataFrame(errors), use_container_width=True, hide_index=True)

# --------------------------------------------------------------------------- #
# TAB 1 — Ngarkimi manual
# --------------------------------------------------------------------------- #
with tab_up:
    files = st.file_uploader("Zgjidh një ose disa PDF të QKB", type=["pdf"], accept_multiple_files=True)
    if files:
        added = skipped = failed = 0
        simple_rows, bo_rows = [], []
        for f in files:
            fb = f.getvalue()
            try:
                doc = parse_pdf(io.BytesIO(fb))
                _, is_new = db.save(doc, f.name, fb)
                added += int(is_new); skipped += int(not is_new)
                if getattr(doc, "kind", "") == "simple_extract":
                    simple_rows.append(_doc_summary(doc) | {"File": f.name})
                else:
                    for o in doc.beneficial_owners:
                        bo_rows.append({
                            "NUIS": doc.subject.nuis,
                            "Subjekti": doc.subject.name,
                            "Pronari": o.full_name,
                            "NID": o.nid,
                            "Statusi": o.status,
                            "% Pronësisë": o.ownership_pct,
                            "File": f.name,
                        })
            except Exception as e:
                failed += 1
                st.error(f"Gabim te '{f.name}': {e}")

        st.success(f"U shtuan {added} të reja · {skipped} ekzistonin · {failed} dështuan.")
        if simple_rows:
            st.subheader("Ekstrakte të thjeshta")
            st.dataframe(pd.DataFrame(simple_rows), use_container_width=True, hide_index=True)
        if bo_rows:
            st.subheader("Pronarë përfitues")
            st.dataframe(pd.DataFrame(bo_rows), use_container_width=True, hide_index=True)

# --------------------------------------------------------------------------- #
# TAB 2 — Subjektet
# --------------------------------------------------------------------------- #
with tab_subj:
    term = st.text_input("Kërko (NUIS, emër, emër tregtar)", key="subj")
    subs = db.search_subjects(term) if term else db.list_subjects()
    if subs:
        df = pd.DataFrame(subs).drop(columns=["file_hash"], errors="ignore")
        st.dataframe(df, use_container_width=True, hide_index=True)
        if "capital_value" in df:
            st.metric("Kapitali total (subjektet e shfaqura)", f"{df['capital_value'].fillna(0).sum():,.0f} Lekë")
        _export_buttons(df, "subjektet_qkb")
    else:
        st.info("Ende pa subjekte. Shkarko nga API ose ngarko ekstrakte te tab-i 'Ngarko PDF'.")


# --------------------------------------------------------------------------- #
# TAB 3 — Dokumente AI / Template
# --------------------------------------------------------------------------- #
with tab_docs:
    st.subheader("🧾 Gjenerim dokumentash nga lista QKB")
    st.caption("Zgjidh subjektin nga databaza, merr kapitalin/kuotat/ortakët/administratorin dhe gjenero shkresë me template ose AI.")

    subjects = db.list_subjects()
    if not subjects:
        st.info("Së pari shkarko ekstrakte nga API ose ngarko PDF, që lista të ketë subjekte.")
    else:
        left, right = st.columns([1.05, 1.2])
        with left:
            search_doc = st.text_input("Filtro listën", placeholder="emër ose NIPT", key="doc_filter")
            filtered = subjects
            if search_doc.strip():
                q = search_doc.strip().lower()
                filtered = [x for x in subjects if q in (x.get("name") or "").lower() or q in (x.get("nuis") or "").lower()]
            label_map = {
                f"{x.get('name','')}  —  {x.get('nuis','')}  —  kapital {x.get('capital','-')}  —  {x.get('status','')}": x["id"]
                for x in filtered
            }
            if not label_map:
                st.warning("Nuk u gjet subjekt me këtë filtër.")
                selected_id = None
            else:
                selected_label = st.selectbox("Subjekti", list(label_map.keys()))
                selected_id = label_map[selected_label]

            doc_kind_label = st.selectbox("Lloji i dokumentit", list(DOC_TYPES.values()))
            doc_kind = {v: k for k, v in DOC_TYPES.items()}[doc_kind_label]

            st.markdown("**Parametra**")
            p1, p2 = st.columns(2)
            date = p1.text_input("Data", value=today_al())
            place = p2.text_input("Vendi", value="Elbasan")
            authorized_person = st.text_input("Personi i autorizuar", value="Rubin Qenani")
            purpose = st.text_area(
                "Qëllimi / objekti i dokumentit",
                value="kryerjen e aplikimeve pranë Qendrës Kombëtare të Biznesit dhe ndjekjen e procedurave përkatëse",
                height=90,
            )

            with st.expander("Fusha shtesë sipas llojit të dokumentit", expanded=False):
                administrator_override = st.text_input("Administrator, nëse do ta vendosësh manualisht", value="")
                new_admin = st.text_input("Administrator i ri / riemëruar", value="")
                cfa, cfb = st.columns(2)
                new_admin_from = cfa.text_input("Afati nga", value=date)
                new_admin_to = cfb.text_input("Afati deri", value="")
                fiscal_year = st.text_input("Viti financiar", value=str(__import__('datetime').datetime.now().year - 1))
                profit = st.text_input("Fitimi / rezultati", value="")
                extra = st.text_area("Udhëzim i lirë për AI/template", value="", height=120)

            st.markdown("**AI API**")
            use_ai = st.toggle("Përdor AI për ta shkruar më bukur", value=False)
            ai_provider = st.selectbox("Provider", ["off", "openai", "anthropic", "openai-compatible"], index=0)
            ai_model = st.text_input("Modeli", value="")
            ai_base_url = st.text_input("Base URL OpenAI-compatible", value="")
            api_key_input = st.text_input("API Key", type="password", value="")
            st.caption("Në Railway mund t'i vendosësh edhe si Variables: AI_PROVIDER, AI_MODEL, OPENAI_API_KEY ose ANTHROPIC_API_KEY.")

            generate = st.button("✨ Gjenero dokumentin", type="primary")

        with right:
            if selected_id:
                full = db.get_subject_full(selected_id)
                if full:
                    st.markdown("**Të dhënat që do përdoren**")
                    st.code(subject_context(full), language="text")
                else:
                    st.error("Subjekti nuk u lexua nga databaza.")
                    full = None
            else:
                full = None

            if generate and full:
                params = {
                    "date": date,
                    "place": place,
                    "authorized_person": authorized_person,
                    "purpose": purpose,
                    "administrator": administrator_override,
                    "new_admin": new_admin,
                    "new_admin_from": new_admin_from,
                    "new_admin_to": new_admin_to,
                    "fiscal_year": fiscal_year,
                    "profit": profit,
                    "extra": extra,
                }
                provider = ai_provider if ai_provider != "off" else st.secrets.get("AI_PROVIDER", "off") if hasattr(st, "secrets") else "off"
                # Environment variables kanë përparësi kur app-i është në Railway.
                import os
                provider = os.getenv("AI_PROVIDER", provider)
                model = ai_model or os.getenv("AI_MODEL", "")
                base_url = ai_base_url or os.getenv("OPENAI_BASE_URL", "")
                key = api_key_input or os.getenv("OPENAI_API_KEY", "") or os.getenv("ANTHROPIC_API_KEY", "")
                if ai_provider == "anthropic":
                    key = api_key_input or os.getenv("ANTHROPIC_API_KEY", "")
                elif ai_provider in {"openai", "openai-compatible"}:
                    key = api_key_input or os.getenv("OPENAI_API_KEY", "")

                try:
                    with st.spinner("Po gjenerohet dokumenti..."):
                        text, source = generate_document_text(
                            doc_kind, full, params,
                            use_ai=use_ai,
                            provider=provider,
                            api_key=key,
                            model=model,
                            base_url=base_url,
                        )
                    st.session_state["generated_doc_text"] = text
                    st.session_state["generated_doc_source"] = source
                    st.session_state["generated_doc_title"] = doc_kind_label
                    st.success(f"Dokumenti u gjenerua me: {source}")
                except Exception as e:
                    st.error(str(e))

            if "generated_doc_text" in st.session_state:
                text = st.text_area("Dokumenti i gjeneruar", value=st.session_state["generated_doc_text"], height=420)
                st.session_state["generated_doc_text"] = text
                title = st.session_state.get("generated_doc_title", "Dokument")
                s = full.get("subject", {}) if full else {}
                base_name = clean_filename(f"{title}_{s.get('name','subjekt')}_{s.get('nuis','')}")
                cdx1, cdx2 = st.columns(2)
                cdx1.download_button(
                    "⬇️ Shkarko DOCX",
                    docx_bytes(title, text),
                    f"{base_name}.docx",
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
                cdx2.download_button(
                    "⬇️ Shkarko TXT",
                    text.encode("utf-8"),
                    f"{base_name}.txt",
                    "text/plain",
                )

# --------------------------------------------------------------------------- #
# TAB 3 — Ortakët
# --------------------------------------------------------------------------- #
with tab_part:
    parts = db.list_partners()
    if parts:
        df = pd.DataFrame(parts)
        st.dataframe(df, use_container_width=True, hide_index=True)
        _export_buttons(df, "ortaket_qkb")
    else:
        st.info("Ende pa ortakë të ruajtur.")

# --------------------------------------------------------------------------- #
# TAB 4 — Pronarët përfitues
# --------------------------------------------------------------------------- #
with tab_bo:
    owners = db.list_owners()
    if owners:
        df = pd.DataFrame(owners)
        st.dataframe(df, use_container_width=True, hide_index=True)
        _export_buttons(df, "pronaret_perfitues")
    else:
        st.info("Ende pa pronarë përfitues.")
