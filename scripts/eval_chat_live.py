#!/usr/bin/env python3
"""Avaliação manual do chat contra um provedor real. Não roda no CI.

Uso:
  python3 scripts/eval_chat_live.py --base-url https://alex-core-ve51.onrender.com

A sessão administrativa, se existir, vem de ALEX_EVAL_SESSION e não é impressa.
O script não grava chave, senha nem token.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import chat_eval


def ask(base_url, question, session, timeout):
    headers = {"Content-Type": "application/json"}
    if session:
        headers["X-Alex-Session"] = session
    request = urllib.request.Request(
        base_url.rstrip("/") + "/api/chat",
        data=json.dumps({"message": question, "provider": "auto"}).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = {"error": raw[:300]}
        return exc.code, payload


def main():
    parser = argparse.ArgumentParser(description="Roda o conjunto logístico contra a API real.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--delay", type=float, default=6.0)
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--report", default="")
    args = parser.parse_args()
    session = os.environ.get("ALEX_EVAL_SESSION", "").strip()
    cases = chat_eval.load_cases()
    results = []
    for index, case in enumerate(cases):
        if index:
            time.sleep(max(0.0, args.delay))
        status, payload = ask(args.base_url, case["question"], session, args.timeout)
        reply = str(payload.get("reply") or "")
        citations = payload.get("citations") or []
        scored = chat_eval.score_reply(case, reply, citations) if status == 200 else {
            "ok": False,
            "issues": ["HTTP " + str(status) + ": " + str(payload.get("error") or "falha")],
            "cited_ids": [],
        }
        if case.get("kind") == "with_document" and status == 200 and not citations:
            scored = {
                "ok": False,
                "issues": list(scored["issues"]) + ["fonte não recuperada: a API não devolveu documento para citar"],
                "cited_ids": scored["cited_ids"],
            }
        results.append({
            "id": case["id"],
            "area": case["area"],
            "kind": case["kind"],
            "question": case["question"],
            "status": status,
            "ok": scored["ok"],
            "issues": scored["issues"],
            "citation_count": len(citations),
            "reply": reply[:800],
        })
        mark = "OK" if scored["ok"] else "FALHA"
        print(mark, case["id"], "; ".join(scored["issues"]), flush=True)
    failed = [item for item in results if not item["ok"]]
    summary = {"total": len(results), "failed": len(failed), "results": results}
    if args.report:
        Path(args.report).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("total", summary["total"], "falhas", summary["failed"])
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
