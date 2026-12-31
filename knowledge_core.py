"""Núcleo de conhecimento: extração real, limpeza, deduplicação e recuperação lexical."""
import csv
import hashlib
import io
import re
import shutil
import subprocess
import tempfile
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree

MAX_EXTRACT_CHARS = 100000
MAX_ZIP_MEMBER_BYTES = 8 * 1024 * 1024
MAX_ZIP_TOTAL_BYTES = 16 * 1024 * 1024
MAX_ZIP_MEMBERS = 40
OCR_TIMEOUT_SECONDS = 20

_W_NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
_A_NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
_SS_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def normalize_document(text, limit=20000):
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    if not value:
        raise ValueError("Documento vazio.")
    value = value[:max(100, min(100000, int(limit)))]
    digest = hashlib.sha256(value.casefold().encode("utf-8")).hexdigest()
    return {"content": value, "digest": digest}


def rank_documents(query, documents, limit=8):
    terms = set(re.findall(r"[a-z0-9á-ú]{2,}", str(query or "").casefold()))
    ranked = []
    query_fold = str(query or "").casefold().strip()
    for item in documents or []:
        if not isinstance(item, dict):
            continue
        content = str(item.get("content") or "").strip()
        title = str(item.get("title") or "").strip()
        haystack = (title + " " + content).strip()
        if not haystack:
            continue
        words = set(re.findall(r"[a-z0-9á-ú]{2,}", haystack.casefold()))
        overlap = len(terms & words) / max(1, len(terms)) if terms else 0
        phrase = 0.25 if query_fold and query_fold in haystack.casefold() else 0
        title_hit = 0.15 if terms and terms & set(re.findall(r"[a-z0-9á-ú]{2,}", title.casefold())) else 0
        score = overlap + phrase + title_hit
        ranked.append((score, item))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [item for score, item in ranked[:max(1, min(50, int(limit)))] if score > 0]


def extract_document(file_name, mime_type, data):
    """Extrai texto real do arquivo. Nunca inventa conteúdo a partir do nome ou metadados."""
    raw = bytes(data or b"")
    name = str(file_name or "").strip()
    mime = str(mime_type or "").split(";", 1)[0].strip().lower()
    extension = Path(name).suffix.lower()
    kind = _detect_kind(extension, mime)
    if not raw:
        return _result("", "empty", kind, "Arquivo vazio.")
    try:
        if kind in ("txt", "md", "json"):
            text = _decode_text(raw)
            return _finalize(text, kind, "Texto lido do arquivo.")
        if kind == "csv":
            return _finalize(_extract_csv(raw), kind, "Células CSV lidas do arquivo.")
        if kind == "docx":
            return _finalize(_extract_docx(raw), kind, "Texto lido do XML do DOCX.")
        if kind == "xlsx":
            return _finalize(_extract_xlsx(raw), kind, "Células lidas do XML do XLSX.")
        if kind == "pptx":
            return _finalize(_extract_pptx(raw), kind, "Texto lido dos slides PPTX.")
        if kind == "pdf":
            return _finalize(_extract_pdf(raw), kind, "Texto lido do PDF.")
        if kind == "image":
            return _extract_image(raw, extension or ".png")
        if kind == "zip":
            return _extract_zip(raw)
        if kind in ("doc", "xls", "ppt"):
            return _result("", "unsupported", kind, "Formato Office legado sem extrator binário neste servidor.")
        return _result("", "unsupported", kind or "unknown", "Formato sem extração de texto.")
    except Exception as exc:
        return _result("", "failed", kind or "unknown", "Falha na extração: " + type(exc).__name__)


def _result(text, status, kind, detail):
    clean = re.sub(r"\s+", " ", str(text or "")).strip()[:MAX_EXTRACT_CHARS]
    if status == "extracted" and not clean:
        status = "empty"
        detail = detail or "Nenhum texto extraível foi encontrado."
    return {"text": clean, "status": status, "format": kind, "detail": str(detail or "")[:300]}


def _finalize(text, kind, detail):
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return _result("", "empty", kind, "Nenhum texto extraível foi encontrado.")
    return _result(clean, "extracted", kind, detail)


def _detect_kind(extension, mime):
    mapping = {
        ".txt": "txt", ".md": "md", ".json": "json", ".csv": "csv",
        ".pdf": "pdf", ".docx": "docx", ".xlsx": "xlsx", ".pptx": "pptx",
        ".doc": "doc", ".xls": "xls", ".ppt": "ppt", ".zip": "zip",
        ".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image",
    }
    if extension in mapping:
        return mapping[extension]
    mime_map = {
        "text/plain": "txt", "text/markdown": "md", "application/json": "json",
        "text/csv": "csv", "application/csv": "csv", "application/pdf": "pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
        "image/png": "image", "image/jpeg": "image", "image/webp": "image",
        "application/zip": "zip",
    }
    return mime_map.get(mime, "")


def _decode_text(raw):
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _extract_csv(raw):
    text = _decode_text(raw)
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = []
    for row in csv.reader(io.StringIO(text), dialect):
        cells = [str(cell).strip() for cell in row if str(cell).strip()]
        if cells:
            rows.append(" ".join(cells))
    return "\n".join(rows)


def _safe_xml(raw):
    if not raw:
        raise ValueError("XML vazio.")
    if len(raw) > MAX_ZIP_MEMBER_BYTES:
        raise ValueError("XML grande demais.")
    lowered = raw[:4000].lower()
    if b"<!doctype" in lowered or b"<!entity" in lowered:
        raise ValueError("XML com DTD ou entidade não é aceito.")
    return ElementTree.fromstring(raw)


def _open_zip(raw):
    buffer = io.BytesIO(raw)
    if not zipfile.is_zipfile(buffer):
        raise ValueError("Arquivo ZIP/OOXML inválido.")
    buffer.seek(0)
    return zipfile.ZipFile(buffer)


def _read_zip_member(archive, name, total_read):
    info = archive.getinfo(name)
    if info.file_size > MAX_ZIP_MEMBER_BYTES:
        raise ValueError("Parte compactada grande demais.")
    data = archive.read(name)
    if len(data) > MAX_ZIP_MEMBER_BYTES:
        raise ValueError("Parte compactada grande demais.")
    total_read[0] += len(data)
    if total_read[0] > MAX_ZIP_TOTAL_BYTES:
        raise ValueError("Conteúdo descompactado excede o limite seguro.")
    return data


def _zip_names(archive):
    names = archive.namelist()
    if len(names) > 400:
        raise ValueError("Arquivo compactado com partes demais.")
    return names


def _extract_docx(raw):
    total = [0]
    chunks = []
    with _open_zip(raw) as archive:
        names = _zip_names(archive)
        targets = [name for name in names if name == "word/document.xml" or re.fullmatch(r"word/(header|footer)\d*\.xml", name)]
        if "word/document.xml" not in names:
            raise ValueError("DOCX sem word/document.xml.")
        for name in targets:
            root = _safe_xml(_read_zip_member(archive, name, total))
            texts = [node.text or "" for node in root.findall(".//w:t", _W_NS)]
            if not texts:
                texts = [node.text or "" for node in root.iter() if node.tag.endswith("}t") or node.tag == "t"]
            chunks.append(" ".join(part for part in texts if part))
    return "\n".join(chunks)


def _extract_xlsx(raw):
    total = [0]
    with _open_zip(raw) as archive:
        names = _zip_names(archive)
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = _safe_xml(_read_zip_member(archive, "xl/sharedStrings.xml", total))
            for item in root.findall("m:si", _SS_NS) or root.findall("si"):
                texts = [node.text or "" for node in item.findall(".//m:t", _SS_NS)]
                if not texts:
                    texts = [node.text or "" for node in item.iter() if node.tag.endswith("}t") or node.tag == "t"]
                shared.append("".join(texts))
        sheets = sorted(name for name in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name))
        if not sheets and not shared:
            raise ValueError("XLSX sem planilhas legíveis.")
        rows = []
        for sheet in sheets:
            root = _safe_xml(_read_zip_member(archive, sheet, total))
            for cell in list(root.findall(".//m:c", _SS_NS)) or [node for node in root.iter() if node.tag.endswith("}c") or node.tag == "c"]:
                cell_type = cell.attrib.get("t", "")
                if cell_type == "inlineStr":
                    texts = [node.text or "" for node in cell.findall(".//m:t", _SS_NS)]
                    if not texts:
                        texts = [node.text or "" for node in cell.iter() if node.tag.endswith("}t") or node.tag == "t"]
                    value = "".join(texts).strip()
                else:
                    raw_value = ""
                    for child in list(cell):
                        if child.tag.endswith("}v") or child.tag == "v":
                            raw_value = child.text or ""
                            break
                    if cell_type == "s":
                        try:
                            value = shared[int(raw_value)]
                        except (ValueError, IndexError):
                            value = ""
                    else:
                        value = raw_value
                if str(value).strip():
                    rows.append(str(value).strip())
        if not rows and shared:
            rows = [item for item in shared if item.strip()]
        return "\n".join(rows)


def _extract_pptx(raw):
    total = [0]
    chunks = []
    with _open_zip(raw) as archive:
        names = _zip_names(archive)
        slides = sorted(
            (name for name in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)),
            key=lambda name: int(re.search(r"(\d+)", Path(name).stem).group(1)),
        )
        notes = sorted(name for name in names if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", name))
        if not slides:
            raise ValueError("PPTX sem slides.")
        for name in slides + notes:
            root = _safe_xml(_read_zip_member(archive, name, total))
            texts = [node.text or "" for node in root.findall(".//a:t", _A_NS)]
            if not texts:
                texts = [node.text or "" for node in root.iter() if node.tag.endswith("}t") or node.tag == "t"]
            chunks.append(" ".join(part for part in texts if part))
    return "\n".join(chunks)


def _extract_pdf(raw):
    if not raw.startswith(b"%PDF"):
        raise ValueError("PDF inválido.")
    text = _extract_pdf_pypdf(raw)
    if text.strip():
        return text
    return _extract_pdf_stdlib(raw)


def _extract_pdf_pypdf(raw):
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    reader = PdfReader(io.BytesIO(raw))
    if getattr(reader, "is_encrypted", False):
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ValueError("PDF criptografado.") from exc
    pages = []
    for page in reader.pages:
        pages.append(page.extract_text() or "")
    return "\n".join(pages)


def _extract_pdf_stdlib(raw):
    chunks = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.S):
        payload = match.group(1)
        header = raw[max(0, match.start() - 180):match.start()]
        data = payload
        if b"/FlateDecode" in header:
            try:
                data = zlib.decompress(payload)
            except zlib.error:
                continue
        chunks.extend(_pdf_text_operators(data))
    if not chunks:
        chunks.extend(_pdf_text_operators(raw))
    return "\n".join(chunks)


def _pdf_text_operators(data):
    texts = []
    for match in re.finditer(rb"\((?:\\.|[^\\)])*\)\s*Tj", data):
        texts.append(_decode_pdf_literal(match.group(0).rsplit(b")", 1)[0][1:]))
    for match in re.finditer(rb"\[(.*?)\]\s*TJ", data, re.S):
        for literal in re.finditer(rb"\((?:\\.|[^\\)])*\)", match.group(1)):
            texts.append(_decode_pdf_literal(literal.group(0)[1:-1]))
    return [item for item in texts if item.strip()]


def _decode_pdf_literal(value):
    out = bytearray()
    index = 0
    raw = bytes(value)
    while index < len(raw):
        current = raw[index]
        if current == 0x5C and index + 1 < len(raw):
            nxt = raw[index + 1]
            mapping = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12, ord("("): 40, ord(")"): 41, ord("\\"): 92}
            if nxt in mapping:
                out.append(mapping[nxt])
                index += 2
                continue
            if 48 <= nxt <= 55:
                octal = chr(nxt)
                index += 2
                while index < len(raw) and len(octal) < 3 and 48 <= raw[index] <= 55:
                    octal += chr(raw[index])
                    index += 1
                out.append(int(octal, 8) & 0xFF)
                continue
            out.append(nxt)
            index += 2
            continue
        out.append(current)
        index += 1
    try:
        return bytes(out).decode("utf-8")
    except UnicodeDecodeError:
        return bytes(out).decode("latin-1", "replace")


def tesseract_available():
    return bool(shutil.which("tesseract"))


def _extract_image(raw, extension):
    if not tesseract_available():
        return _result("", "ocr_unavailable", "image", "OCR indisponível: Tesseract não está instalado neste servidor.")
    suffix = extension if extension in (".png", ".jpg", ".jpeg", ".webp") else ".png"
    with tempfile.TemporaryDirectory(prefix="alex-ocr-") as folder:
        source = Path(folder) / ("image" + suffix)
        source.write_bytes(raw)
        try:
            from PIL import Image
            with Image.open(source) as image:
                image = image.convert("RGB")
                prepared = Path(folder) / "prepared.png"
                image.save(prepared, format="PNG")
                source = prepared
        except Exception:
            pass
        languages = "por+eng" if _tesseract_has_lang("por") else "eng"
        try:
            completed = subprocess.run(
                ["tesseract", str(source), "stdout", "-l", languages, "--psm", "6"],
                check=False, capture_output=True, timeout=OCR_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return _result("", "failed", "image", "OCR falhou: " + type(exc).__name__)
        if completed.returncode != 0:
            detail = (completed.stderr or b"").decode("utf-8", "replace")[:180]
            return _result("", "failed", "image", "OCR falhou." + ((" " + detail) if detail else ""))
        text = (completed.stdout or b"").decode("utf-8", "replace")
        return _finalize(text, "image", "Texto reconhecido por OCR Tesseract.")


def _tesseract_has_lang(code):
    try:
        completed = subprocess.run(["tesseract", "--list-langs"], check=False, capture_output=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        return False
    listing = (completed.stdout or b"").decode("utf-8", "replace")
    return bool(re.search(r"^" + re.escape(code) + r"$", listing, re.M))


_CLAIM_RE = re.compile(
    r"\b(prazo|validade|meta|limite|estoque|quantidade|valor|sla|percentual|capacidade)\b"
    r".{0,40}?"
    r"(\d+(?:[.,]\d+)?)\s*"
    r"(dias?|horas?|%|reais|kg|unidades?)?",
    re.IGNORECASE,
)
_NEGATION_RE = re.compile(
    r"\bn[aã]o\s+(?:é|e|deve|pode|permite|permitido|permitida)\s+(.{8,80})",
    re.IGNORECASE,
)
_PERMISSION_RE = re.compile(
    r"(?<!n[aã]o\s)\b(?:é|e|deve|pode|permite|permitido|permitida)\s+(.{8,80})",
    re.IGNORECASE,
)


def extract_claims(text):
    """Lê afirmações reais do texto extraído. Não inventa campos ausentes."""
    source = re.sub(r"\s+", " ", str(text or "")).strip()
    claims = []
    if not source:
        return claims
    for match in _CLAIM_RE.finditer(source):
        label = match.group(1).casefold()
        number = match.group(2).replace(",", ".")
        unit = (match.group(3) or "").casefold()
        snippet = source[max(0, match.start() - 24):min(len(source), match.end() + 24)].strip()
        claims.append({
            "kind": "numeric",
            "label": label,
            "value": number + ((" " + unit) if unit else ""),
            "snippet": snippet[:180],
        })
    for match in _NEGATION_RE.finditer(source):
        phrase = re.sub(r"\s+", " ", match.group(1)).strip(" .;,:").casefold()
        if phrase:
            claims.append({
                "kind": "negation",
                "label": phrase[:80],
                "value": "nao",
                "snippet": match.group(0)[:180],
            })
    for match in _PERMISSION_RE.finditer(source):
        phrase = re.sub(r"\s+", " ", match.group(1)).strip(" .;,:").casefold()
        if phrase:
            claims.append({
                "kind": "permission",
                "label": phrase[:80],
                "value": "sim",
                "snippet": match.group(0)[:180],
            })
    return claims


def detect_document_conflicts(documents):
    """Compara textos extraídos. Sem texto real, não declara conflito."""
    prepared = []
    for item in documents or []:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or item.get("extracted_text") or "").strip()
        title = str(item.get("title") or "").strip()
        doc_id = str(item.get("id") or "").strip()
        if not doc_id:
            continue
        digest = ""
        if text:
            try:
                digest = normalize_document(text)["digest"]
            except ValueError:
                digest = ""
        prepared.append({
            "id": doc_id,
            "title": title,
            "text": text,
            "digest": digest,
            "version": int(item.get("version") or item.get("current_version") or 1),
            "claims": extract_claims(text) if text else [],
        })
    conflicts = []
    seen = set()
    for index, left in enumerate(prepared):
        for right in prepared[index + 1:]:
            pair = tuple(sorted((left["id"], right["id"])))
            if left["digest"] and left["digest"] == right["digest"]:
                continue
            title_left = left["title"].casefold()
            title_right = right["title"].casefold()
            if title_left and title_left == title_right and left["digest"] and right["digest"] and left["digest"] != right["digest"]:
                key = pair + ("same_title",)
                if key not in seen:
                    seen.add(key)
                    conflicts.append({
                        "document_a": left["id"],
                        "document_b": right["id"],
                        "version_a": left["version"],
                        "version_b": right["version"],
                        "kind": "same_title",
                        "summary": "Dois documentos com o mesmo título têm textos extraídos diferentes.",
                        "evidence_a": left["text"][:180],
                        "evidence_b": right["text"][:180],
                    })
            left_numeric = {claim["label"]: claim for claim in left["claims"] if claim["kind"] == "numeric"}
            right_numeric = {claim["label"]: claim for claim in right["claims"] if claim["kind"] == "numeric"}
            for label, claim_a in left_numeric.items():
                claim_b = right_numeric.get(label)
                if not claim_b or claim_a["value"] == claim_b["value"]:
                    continue
                key = pair + ("numeric_claim", label)
                if key in seen:
                    continue
                seen.add(key)
                conflicts.append({
                    "document_a": left["id"],
                    "document_b": right["id"],
                    "version_a": left["version"],
                    "version_b": right["version"],
                    "kind": "numeric_claim",
                    "summary": "O campo \"" + label + "\" aparece com valores diferentes nos textos extraídos.",
                    "evidence_a": claim_a["snippet"],
                    "evidence_b": claim_b["snippet"],
                })
            left_neg = {claim["label"] for claim in left["claims"] if claim["kind"] == "negation"}
            right_neg = {claim["label"] for claim in right["claims"] if claim["kind"] == "negation"}
            left_perm = {claim["label"] for claim in left["claims"] if claim["kind"] == "permission"}
            right_perm = {claim["label"] for claim in right["claims"] if claim["kind"] == "permission"}
            for phrase in (left_neg & right_perm) | (right_neg & left_perm):
                key = pair + ("permission", phrase)
                if key in seen:
                    continue
                seen.add(key)
                evidence_left = next((claim["snippet"] for claim in left["claims"] if claim["label"] == phrase), left["text"][:180])
                evidence_right = next((claim["snippet"] for claim in right["claims"] if claim["label"] == phrase), right["text"][:180])
                conflicts.append({
                    "document_a": left["id"],
                    "document_b": right["id"],
                    "version_a": left["version"],
                    "version_b": right["version"],
                    "kind": "permission",
                    "summary": "Um documento afirma e o outro nega a mesma permissão no texto extraído.",
                    "evidence_a": evidence_left,
                    "evidence_b": evidence_right,
                })
    return conflicts


def _extract_zip(raw):
    total = [0]
    chunks = []
    extracted_any = False
    with _open_zip(raw) as archive:
        names = [name for name in _zip_names(archive) if not name.endswith("/")]
        if len(names) > MAX_ZIP_MEMBERS:
            names = names[:MAX_ZIP_MEMBERS]
        for name in names:
            inner_name = Path(name).name
            kind = _detect_kind(Path(inner_name).suffix.lower(), "")
            if kind in ("", "zip", "image", "doc", "xls", "ppt"):
                continue
            payload = _read_zip_member(archive, name, total)
            nested = extract_document(inner_name, "", payload)
            if nested["status"] == "extracted" and nested["text"]:
                extracted_any = True
                chunks.append(nested["text"])
    if not extracted_any:
        return _result("", "empty", "zip", "ZIP sem texto extraível nos arquivos internos suportados.")
    return _finalize("\n".join(chunks), "zip", "Texto extraído dos arquivos internos do ZIP.")
