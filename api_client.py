"""
api_client.py
=============
Klient i qëndrueshëm për API-n QKB në Railway/FastAPI.

Qëllimi kryesor i këtij versioni është të mos "rrotullohet pa fund".
Ai bën:
  • zbulim nga /openapi.json kur është i hapur;
  • thirrje vetëm me pak tentativa të kontrolluara;
  • timeout të qartë;
  • debug të lexueshëm në Streamlit;
  • nxjerrje PDF-i nga response: application/pdf, URL, base64, nested JSON.
"""

from __future__ import annotations

import base64
import json
import re
import time
import os
from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import urlencode

import requests

DEFAULT_API_BASE = os.getenv("QKB_API_BASE", "https://qkbscrap-production.up.railway.app")

SEARCH_PATH_CANDIDATES = [
    "/api/search", "/search", "/qkb/search", "/subjects/search",
    "/subject/search", "/api/kerko", "/kerko", "/kerko-subjekt",
    "/api/kerko-subjekt", "/search-subjects", "/api/search-subjects",
    "/api/qkb/search", "/qkb/kerko",
]

DOCUMENT_PATH_CANDIDATES = [
    # Path real i dalë nga debug-u/OpenAPI i API-së tënde
    "/api/v1/documents",
    "/api/document", "/document", "/api/download", "/download",
    "/api/merr-dokument", "/merr-dokument", "/document/download",
    "/api/document/download", "/api/ekstrakt", "/ekstrakt", "/extract",
    "/api/extract", "/api/qkb/document", "/qkb/merr-dokument",
]

DOC_TYPE_ALIASES = {
    # API FastAPI pranon literal: simple, historical, rpp.
    # Vlerat shqip mbahen vetëm si fallback; canonical vjen i pari.
    "Ekstrakt i Thjeshtë": [
        "simple", "Ekstrakt i Thjeshtë", "Ekstrakt i Thjeshte",
        "ekstrakt_i_thjeshte", "simple_extract", "extract_simple", "EKSTRAKT_THJESHTE",
    ],
    "Ekstrakt Historik": [
        "historical", "Ekstrakt Historik", "ekstrakt_historik", "historik",
        "historic_extract", "EKSTRAKT_HISTORIK",
    ],
    "Çertifikatë RPP": [
        "rpp", "Çertifikatë RPP", "Certifikate RPP", "certifikate_rpp",
        "RPP", "CERTIFIKATE_RPP",
    ],
}


@dataclass
class Operation:
    path: str
    method: str = "POST"
    summary: str = ""
    operation_id: str = ""
    fields: list[str] = field(default_factory=list)
    required: list[str] = field(default_factory=list)

    def score_for_document(self) -> int:
        h = f"{self.path} {self.summary} {self.operation_id}".lower()
        score = 0
        for w in ["merr", "dokument", "document", "pdf", "download", "ekstrakt", "extract"]:
            if w in h:
                score += 2
        if "post" == self.method.lower():
            score += 1
        return score

    def score_for_search(self) -> int:
        h = f"{self.path} {self.summary} {self.operation_id}".lower()
        score = 0
        for w in ["kerko", "kërko", "search", "subject", "subjekt"]:
            if w in h:
                score += 2
        if "post" == self.method.lower():
            score += 1
        return score


@dataclass
class ApiConfig:
    base_url: str = DEFAULT_API_BASE
    search_path: str = "/api/v1/search"
    document_path: str = "/api/v1/documents"
    timeout: int = 120            # read timeout për endpoint-in e saktë
    connect_timeout: int = 8      # connect timeout
    verify_ssl: bool = True
    allow_fallback_paths: bool = False
    max_attempts: int = 4
    operations: dict[str, list[Operation]] = field(default_factory=lambda: {"search": [], "document": []})


class ApiError(RuntimeError):
    def __init__(self, message: str, attempts: Optional[list[dict[str, Any]]] = None):
        super().__init__(message)
        self.attempts = attempts or []


def _clean_base(base_url: str) -> str:
    base = (base_url or DEFAULT_API_BASE).strip().rstrip("/")
    if not re.match(r"^https?://", base, re.I):
        base = "https://" + base
    return base


def _url(base_url: str, path: str) -> str:
    base = _clean_base(base_url)
    if not path.startswith("/"):
        path = "/" + path
    return base + path


def _json_or_text(resp: requests.Response) -> Any:
    try:
        return resp.json()
    except Exception:
        try:
            return resp.text
        except Exception:
            return ""


def _looks_pdf(data: bytes) -> bool:
    return data[:5] == b"%PDF-" or b"%PDF-" in data[:500]


def _safe_sample(resp: requests.Response, limit: int = 500) -> str:
    ctype = resp.headers.get("content-type", "")
    if _looks_pdf(resp.content):
        return "%PDF-..."
    if "json" in ctype:
        try:
            return json.dumps(resp.json(), ensure_ascii=False)[:limit]
        except Exception:
            pass
    try:
        return resp.text[:limit]
    except Exception:
        return ""


def _extract_pdf_from_json(data: Any, base_url: str, timeout: tuple[int, int], verify_ssl: bool) -> Optional[bytes]:
    """Gjen PDF brenda JSON-it: url, base64, nested dict/list."""
    if isinstance(data, str):
        s = data.strip()
        if s.startswith("%PDF-"):
            return s.encode("latin-1", errors="ignore")
        if len(s) > 100 and not s.startswith("{") and not s.startswith("["):
            try:
                b = base64.b64decode(s.split(",", 1)[-1], validate=False)
                if _looks_pdf(b):
                    return b
            except Exception:
                pass
        try:
            return _extract_pdf_from_json(json.loads(s), base_url, timeout, verify_ssl)
        except Exception:
            return None

    if isinstance(data, list):
        for item in data:
            pdf = _extract_pdf_from_json(item, base_url, timeout, verify_ssl)
            if pdf:
                return pdf
        return None

    if not isinstance(data, dict):
        return None

    # URL e PDF-it ose status_url
    for key in ("url", "pdf_url", "download_url", "file_url", "href", "link"):
        v = data.get(key)
        if isinstance(v, str) and v.strip():
            u = v.strip()
            if u.startswith("/"):
                u = _clean_base(base_url) + u
            if re.match(r"^https?://", u, re.I):
                r = requests.get(u, timeout=timeout, verify=verify_ssl)
                if r.ok and _looks_pdf(r.content):
                    return r.content

    # base64
    for key in ("base64_data", "base64Data", "pdf_data", "pdfData", "base64", "pdf_base64", "file_base64", "content", "data", "file"):
        v = data.get(key)
        if isinstance(v, str) and len(v) > 100:
            s = v.strip()
            if "," in s and s.lower().startswith("data:"):
                s = s.split(",", 1)[1]
            try:
                b = base64.b64decode(s, validate=False)
                if _looks_pdf(b):
                    return b
            except Exception:
                pass

    for v in data.values():
        if isinstance(v, (dict, list, str)):
            pdf = _extract_pdf_from_json(v, base_url, timeout, verify_ssl)
            if pdf:
                return pdf
    return None



def _sanitize_meta(data: Any) -> Any:
    """Heq base64 shumë të gjatë nga meta që shfaqet në UI, pa prekur PDF-in."""
    if isinstance(data, dict):
        out = {}
        for k, v in data.items():
            if isinstance(v, str) and ("base64" in k.lower() or k.lower() in {"data", "content", "file"}) and len(v) > 300:
                out[k] = f"<base64 e fshehur, {len(v)} karaktere>"
            else:
                out[k] = _sanitize_meta(v)
        return out
    if isinstance(data, list):
        return [_sanitize_meta(x) for x in data]
    return data


def _resolve_schema(spec: dict[str, Any], schema: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(schema, dict):
        return {}
    if "$ref" in schema:
        ref = schema["$ref"]
        if isinstance(ref, str) and ref.startswith("#/components/schemas/"):
            name = ref.rsplit("/", 1)[-1]
            return spec.get("components", {}).get("schemas", {}).get(name, {}) or {}
    if "allOf" in schema and isinstance(schema["allOf"], list):
        merged: dict[str, Any] = {"properties": {}, "required": []}
        for s in schema["allOf"]:
            rs = _resolve_schema(spec, s)
            merged["properties"].update(rs.get("properties") or {})
            merged["required"] += rs.get("required") or []
        return merged
    return schema


def _request_fields_from_operation(spec: dict[str, Any], op: dict[str, Any]) -> tuple[list[str], list[str]]:
    fields: list[str] = []
    required: list[str] = []

    # Request body JSON/form
    rb = op.get("requestBody") or {}
    content = rb.get("content") or {}
    for media in ("application/json", "application/x-www-form-urlencoded", "multipart/form-data"):
        schema = _resolve_schema(spec, (content.get(media) or {}).get("schema"))
        props = schema.get("properties") or {}
        if isinstance(props, dict):
            fields += list(props.keys())
        req = schema.get("required") or []
        if isinstance(req, list):
            required += [str(x) for x in req]

    # Query params
    for p in op.get("parameters") or []:
        if isinstance(p, dict) and p.get("name"):
            fields.append(str(p["name"]))
            if p.get("required"):
                required.append(str(p["name"]))

    # unique
    fields = list(dict.fromkeys(fields))
    required = list(dict.fromkeys(required))
    return fields, required


def discover_openapi(config: ApiConfig) -> dict[str, list[dict[str, Any]]]:
    """Lexon /openapi.json dhe kthen operacionet e mundshme."""
    resp = requests.get(_url(config.base_url, "/openapi.json"),
                        timeout=(config.connect_timeout, 25), verify=config.verify_ssl)
    resp.raise_for_status()
    spec = resp.json()

    search_ops: list[Operation] = []
    doc_ops: list[Operation] = []
    for path, methods in (spec.get("paths") or {}).items():
        if not isinstance(methods, dict):
            continue
        for method, op in methods.items():
            if method.lower() not in {"get", "post", "put"} or not isinstance(op, dict):
                continue
            fields, required = _request_fields_from_operation(spec, op)
            operation = Operation(
                path=path,
                method=method.upper(),
                summary=str(op.get("summary") or ""),
                operation_id=str(op.get("operationId") or ""),
                fields=fields,
                required=required,
            )
            h = f"{path} {method} {operation.summary} {operation.operation_id} {op.get('description')} {op.get('tags')}".lower()
            if re.search(r"kerko|k[eë]rko|search|subject|subjekt", h):
                search_ops.append(operation)
            if re.search(r"merr|document|dokument|pdf|download|ekstrakt|extract|certifikat|rpp", h):
                doc_ops.append(operation)

    search_ops.sort(key=lambda x: x.score_for_search(), reverse=True)
    doc_ops.sort(key=lambda x: x.score_for_document(), reverse=True)
    config.operations = {"search": search_ops, "document": doc_ops}
    if search_ops:
        config.search_path = search_ops[0].path
    if doc_ops:
        config.document_path = doc_ops[0].path

    def as_dict(o: Operation) -> dict[str, Any]:
        return {
            "path": o.path, "method": o.method, "summary": o.summary,
            "operation_id": o.operation_id, "fields": o.fields, "required": o.required,
        }
    return {"search": [as_dict(o) for o in search_ops], "document": [as_dict(o) for o in doc_ops]}


def test_api(config: ApiConfig) -> dict[str, Any]:
    results = []
    for path in ["/", "/health", "/api/health", "/openapi.json", "/docs"]:
        t0 = time.time()
        try:
            r = requests.get(_url(config.base_url, path),
                             timeout=(config.connect_timeout, 20), verify=config.verify_ssl)
            results.append({
                "path": path,
                "status": r.status_code,
                "content_type": r.headers.get("content-type", ""),
                "ms": int((time.time() - t0) * 1000),
                "sample": _safe_sample(r, 220),
            })
        except Exception as e:
            results.append({"path": path, "error": str(e)})
    return {"base_url": _clean_base(config.base_url), "tests": results}


def _doc_type_aliases(doc_type: str) -> list[str]:
    return DOC_TYPE_ALIASES.get(doc_type, [doc_type])


def _canonical_doc_type(doc_type: str) -> str:
    """Vlera që pret API-ja FastAPI: simple, historical ose rpp."""
    s = (doc_type or "").strip().lower()
    if "histor" in s:
        return "historical"
    if "rpp" in s or "cert" in s or "çert" in s:
        return "rpp"
    return "simple"


def _payload_by_fields(fields: list[str], nipt: str, doc_type: str) -> list[dict[str, Any]]:
    """Ndërton payload sipas emrave që dalin te OpenAPI."""
    if not fields:
        return []
    nipt = (nipt or "").strip().upper()
    aliases = _doc_type_aliases(doc_type)
    fields_l = {f: f.lower() for f in fields}
    nipt_fields = [f for f, l in fields_l.items() if l in {"nipt", "nuis"} or "nipt" in l or "nuis" in l]
    type_fields = [f for f, l in fields_l.items()
                   if "type" in l or "tip" in l or "document" in l or "dokument" in l or "doc" in l]
    if not nipt_fields:
        nipt_fields = [fields[0]]
    out = []
    for alias in aliases[:3]:
        p: dict[str, Any] = {}
        for f in fields:
            l = f.lower()
            if f in nipt_fields:
                p[f] = nipt
            elif f in type_fields:
                p[f] = alias
            elif "histor" in l:
                p[f] = "historik" in doc_type.lower()
            elif "simple" in l or "thjesh" in l:
                p[f] = "historik" not in doc_type.lower()
            else:
                # Fusha opsionale lihen bosh që FastAPI të mos japë mungesë argumenti
                p[f] = ""
        out.append(p)
    return out


def _payload_variants_for_doc(nipt: str, doc_type: str, fields: Optional[list[str]] = None) -> list[dict[str, Any]]:
    nipt = (nipt or "").strip().upper()
    canonical = _canonical_doc_type(doc_type)
    out: list[dict[str, Any]] = []

    # Nga debug-u i API-së: fusha është doc_type dhe pranon vetëm
    # 'simple', 'historical' ose 'rpp'. Kjo vendoset e PARA që të mos humbasë
    # kohë me payload-e që kthejnë 422.
    out.extend([
        {"nipt": nipt, "doc_type": canonical},
    ])

    # Nëse OpenAPI jep fields/required, provo payload-in sipas tyre, por me alias-in canonical të parin.
    if fields:
        out.extend(_payload_by_fields(fields, nipt, doc_type))

    for typ in _doc_type_aliases(doc_type):
        out.extend([
            {"nipt": nipt, "doc_type": typ},
            {"nipt": nipt, "document_type": typ},
            {"nipt": nipt, "tipi_dokumentit": typ},
            {"nipt": nipt, "tip_dokumenti": typ},
            {"nipt": nipt, "type": typ},
            {"nipt": nipt, "documentType": typ},
            {"nuis": nipt, "document_type": typ},
            {"NUIS": nipt, "documentType": typ},
        ])
    seen = set(); uniq = []
    for p in out:
        # mos dërgo fusha bosh që nuk duhen
        p = {k: v for k, v in p.items() if v is not None}
        s = json.dumps(p, sort_keys=True, ensure_ascii=False)
        if s not in seen:
            seen.add(s); uniq.append(p)
    return uniq


def _payload_variants_for_search(fields: Optional[list[str]] = None, **kwargs) -> list[dict[str, Any]]:
    nipt = (kwargs.get("nipt") or "").strip().upper()
    name = (kwargs.get("name") or "").strip()
    trade_name = (kwargs.get("trade_name") or "").strip()
    legal_form = (kwargs.get("legal_form") or "").strip()
    ownership = (kwargs.get("ownership") or "").strip()
    city = (kwargs.get("city") or "").strip()
    administrator = (kwargs.get("administrator") or "").strip()
    vals = {
        "nipt": nipt, "nuis": nipt, "NUIS": nipt,
        "subject_name": name, "name": name, "emri": name,
        "trade_name": trade_name, "tradeName": trade_name, "emri_tregtar": trade_name,
        "legal_form": legal_form, "legalForm": legal_form, "forma_ligjore": legal_form,
        "ownership": ownership, "pronesia": ownership,
        "city": city, "qyteti": city,
        "administrator": administrator, "admin": administrator,
    }
    out = []
    if fields:
        p = {}
        for f in fields:
            lf = f.lower()
            match = ""
            for key, val in vals.items():
                if lf == key.lower() or key.lower() in lf or lf in key.lower():
                    match = val; break
            p[f] = match
        out.append(p)
    out.extend([
        {
            "nipt": nipt, "subject_name": name, "trade_name": trade_name,
            "legal_form": legal_form, "ownership": ownership, "city": city,
            "administrator": administrator,
        },
        {
            "nuis": nipt, "emri": name, "emri_tregtar": trade_name,
            "forma_ligjore": legal_form, "pronesia": ownership,
            "qyteti": city, "administrator": administrator,
        },
    ])
    seen = set(); uniq = []
    for p in out:
        # në kërkim i mbajmë fushat bosh sepse disa API i presin
        s = json.dumps(p, sort_keys=True, ensure_ascii=False)
        if s not in seen:
            seen.add(s); uniq.append(p)
    return uniq


def _operation_candidates(config: ApiConfig, kind: str) -> list[Operation]:
    ops = list(config.operations.get(kind, []))
    if kind == "document":
        if config.document_path:
            ops.insert(0, Operation(config.document_path, "POST", "manual"))
        if config.allow_fallback_paths:
            ops.extend(Operation(p, "POST", "fallback") for p in DOCUMENT_PATH_CANDIDATES)
    else:
        if config.search_path:
            ops.insert(0, Operation(config.search_path, "POST", "manual"))
        if config.allow_fallback_paths:
            ops.extend(Operation(p, "POST", "fallback") for p in SEARCH_PATH_CANDIDATES)
    # unique path/method
    seen = set(); out = []
    for op in ops:
        key = (op.path, op.method)
        if op.path and key not in seen:
            seen.add(key); out.append(op)
    return out


def _send(config: ApiConfig, op: Operation, payload: dict[str, Any]) -> requests.Response:
    url = _url(config.base_url, op.path)
    method = (op.method or "POST").upper()
    timeout = (config.connect_timeout, config.timeout)
    if method == "GET":
        return requests.get(url + "?" + urlencode(payload), timeout=timeout, verify=config.verify_ssl)
    # FastAPI zakonisht pret JSON. Nëse kthen 422, klienti provon payload tjetër; form e provojmë vetëm si fallback i fundit.
    return requests.request(method, url, json=payload, timeout=timeout, verify=config.verify_ssl)


def _read_pdf_response(config: ApiConfig, resp: requests.Response) -> tuple[Optional[bytes], Any]:
    if _looks_pdf(resp.content):
        return resp.content, None
    data = _json_or_text(resp)
    pdf = _extract_pdf_from_json(data, config.base_url, (config.connect_timeout, config.timeout), config.verify_ssl)
    return pdf, _sanitize_meta(data)


def download_document(config: ApiConfig, nipt: str, doc_type: str = "Ekstrakt i Thjeshtë") -> tuple[bytes, dict[str, Any]]:
    if not nipt or not nipt.strip():
        raise ValueError("Vendos NIPT/NUIS.")

    # Auto-discover, nëse nuk ka operacione dhe path-i nuk është vendosur nga përdoruesi.
    if not config.operations.get("document"):
        try:
            discover_openapi(config)
        except Exception:
            pass

    attempts: list[dict[str, Any]] = []
    ops = _operation_candidates(config, "document")
    if not ops:
        ops = [Operation(config.document_path or "/api/document", "POST", "manual")]

    for op in ops:
        payloads = _payload_variants_for_doc(nipt, doc_type, op.fields)[:4]
        for payload in payloads:
            if len(attempts) >= config.max_attempts:
                raise ApiError(
                    "U ndala pas disa tentativave që të mos ngecë programi. "
                    "Shiko debug-un dhe vendos path/payload-in e saktë nga /docs.", attempts,
                )
            t0 = time.time()
            try:
                resp = _send(config, op, payload)
                item = {
                    "path": op.path, "method": op.method, "status": resp.status_code,
                    "content_type": resp.headers.get("content-type", ""),
                    "payload": payload, "ms": int((time.time() - t0) * 1000),
                    "summary": op.summary,
                }
                if resp.ok:
                    pdf, data = _read_pdf_response(config, resp)
                    if pdf:
                        return pdf, item | {"json_response": data if isinstance(data, dict) else None}
                    item["sample"] = str(data)[:600]
                else:
                    item["sample"] = _safe_sample(resp, 600)
                attempts.append(item)

                # 404/405 do të thotë path gabim; kalojmë te path tjetër. 422 do të thotë payload gabim; kalojmë te payload tjetër.
                if resp.status_code in {401, 403}:
                    raise ApiError("API kërkon autorizim ose refuzoi thirrjen.", attempts)
            except requests.Timeout as e:
                attempts.append({"path": op.path, "method": op.method, "payload": payload, "error": f"TIMEOUT: {e}"})
                # mos provo 20 variante në të njëjtin endpoint kur ky po rri pezull
                break
            except requests.RequestException as e:
                attempts.append({"path": op.path, "method": op.method, "payload": payload, "error": str(e)})
                break

    raise ApiError("S’u mor PDF nga API. Shiko tentativat në debug.", attempts)


def search_subjects(config: ApiConfig, **kwargs) -> dict[str, Any]:
    if not config.operations.get("search"):
        try:
            discover_openapi(config)
        except Exception:
            pass
    attempts: list[dict[str, Any]] = []
    for op in _operation_candidates(config, "search"):
        payloads = _payload_variants_for_search(op.fields, **kwargs)[:3]
        for payload in payloads:
            if len(attempts) >= config.max_attempts:
                return {"ok": False, "attempts": attempts, "message": "U ndala për të mos ngecur."}
            t0 = time.time()
            try:
                resp = _send(config, op, payload)
                item = {
                    "path": op.path, "method": op.method, "status": resp.status_code,
                    "content_type": resp.headers.get("content-type", ""),
                    "payload": payload, "ms": int((time.time() - t0) * 1000),
                    "summary": op.summary,
                }
                if resp.ok:
                    return {"ok": True, "path": op.path, "payload": payload,
                            "data": _json_or_text(resp), "attempts": attempts + [item]}
                item["sample"] = _safe_sample(resp, 600)
                attempts.append(item)
            except requests.Timeout as e:
                attempts.append({"path": op.path, "payload": payload, "error": f"TIMEOUT: {e}"})
                break
            except requests.RequestException as e:
                attempts.append({"path": op.path, "payload": payload, "error": str(e)})
                break
    return {"ok": False, "attempts": attempts}
