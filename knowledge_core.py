"""Núcleo de conhecimento: limpeza, deduplicação e recuperação lexical segura."""
import re
import hashlib


def normalize_document(text, limit=20000):
    value = re.sub(r"\\s+", " ", str(text or "")).strip()
    if not value:
        raise ValueError("Documento vazio.")
    value = value[:max(100, min(100000, int(limit)))]
    digest = hashlib.sha256(re.sub(r"\\s+", " ", value.casefold()).strip().encode("utf-8")).hexdigest()
    return {"content": value, "digest": digest}


def rank_documents(query, documents, limit=8):
    terms = set(re.findall(r"[a-z0-9á-ú]{3,}", str(query or "").casefold()))
    ranked = []
    for item in documents or []:
        if not isinstance(item, dict) or not str(item.get("content") or "").strip():
            continue
        words = set(re.findall(r"[a-z0-9á-ú]{3,}", str(item["content"]).casefold()))
        score = len(terms & words) / max(1, len(terms))
        ranked.append((score, item))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return [item for score, item in ranked[:max(1, min(50, int(limit)))] if score > 0]
