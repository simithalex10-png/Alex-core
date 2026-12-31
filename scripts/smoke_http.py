#!/usr/bin/env python3
"""Non-destructive HTTP smoke checks for ALEX CORE.

The script uses GET/HEAD only. It does not log in, write data, call chat, or
change remote configuration. Exit status is 0 only when every required check
passes.
"""
from __future__ import annotations

import argparse
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request


DEFAULT_BASE_URL = "https://alex-core-ve51.onrender.com"
USER_AGENT = "ALEX-CORE-smoke/1.0"


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Run non-destructive ALEX CORE HTTP smoke checks.")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("ALEX_SMOKE_BASE_URL", DEFAULT_BASE_URL),
        help="Service origin, without a trailing path.",
    )
    parser.add_argument("--timeout", type=float, default=60.0, help="Per-request timeout in seconds.")
    parser.add_argument(
        "--expect-commit",
        default=os.environ.get("ALEX_SMOKE_EXPECT_COMMIT", "").strip().lower(),
        help="Optional full or short SHA that /health must report.",
    )
    parser.add_argument(
        "--require-backup-route",
        action="store_true",
        help="Fail when GET /api/admin/database/backup is missing (HTTP 404).",
    )
    return parser.parse_args(argv)


def request(base_url, method, path, timeout):
    url = base_url.rstrip("/") + path
    req = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"})
    started = time.time()
    context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=context) as response:
            body = response.read()
            headers = {key.lower(): value for key, value in response.headers.items()}
            return {
                "method": method,
                "path": path,
                "status": int(response.status),
                "elapsed_ms": int((time.time() - started) * 1000),
                "headers": headers,
                "body": body,
                "error": None,
            }
    except urllib.error.HTTPError as exc:
        body = exc.read()
        headers = {key.lower(): value for key, value in exc.headers.items()} if exc.headers else {}
        return {
            "method": method,
            "path": path,
            "status": int(exc.code),
            "elapsed_ms": int((time.time() - started) * 1000),
            "headers": headers,
            "body": body,
            "error": None,
        }
    except Exception as exc:
        return {
            "method": method,
            "path": path,
            "status": None,
            "elapsed_ms": int((time.time() - started) * 1000),
            "headers": {},
            "body": b"",
            "error": type(exc).__name__ + ": " + str(exc)[:200],
        }


def decode_json(body):
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
        return None


def record(results, name, ok, detail):
    results.append({"check": name, "ok": bool(ok), "detail": detail})
    return ok


def run_checks(base_url, timeout, expect_commit="", require_backup_route=False):
    results = []

    health = request(base_url, "GET", "/health", timeout)
    health_json = decode_json(health["body"]) if health["body"] else None
    health_ok = (
        health["error"] is None
        and health["status"] == 200
        and isinstance(health_json, dict)
        and health_json.get("status") == "ok"
        and health_json.get("service") == "ALEX CORE"
    )
    record(results, "GET /health", health_ok, {
        "status": health["status"],
        "body": health_json if health_json is not None else health["body"][:180].decode("utf-8", "replace"),
        "error": health["error"],
        "elapsed_ms": health["elapsed_ms"],
        "request_id": health["headers"].get("x-request-id"),
    })

    if expect_commit:
        reported = str((health_json or {}).get("commit") or "").lower()
        commit_ok = bool(reported) and (reported == expect_commit or reported.startswith(expect_commit) or expect_commit.startswith(reported))
        record(results, "health commit matches expected SHA", commit_ok, {
            "expected": expect_commit,
            "reported": reported or None,
        })

    head = request(base_url, "HEAD", "/health", timeout)
    record(results, "HEAD /health", head["error"] is None and head["status"] == 200 and head["body"] == b"", {
        "status": head["status"],
        "body_len": len(head["body"] or b""),
        "error": head["error"],
        "elapsed_ms": head["elapsed_ms"],
    })

    home = request(base_url, "GET", "/", timeout)
    home_text = home["body"].decode("utf-8", "replace") if home["body"] else ""
    record(results, "GET /", home["error"] is None and home["status"] == 200 and "ALEX CORE" in home_text and "<html" in home_text.lower(), {
        "status": home["status"],
        "content_type": home["headers"].get("content-type"),
        "bytes": len(home["body"] or b""),
        "error": home["error"],
        "elapsed_ms": home["elapsed_ms"],
    })

    for path, expected_type in (
        ("/sw.js", "javascript"),
        ("/app.webmanifest", "json"),
        ("/alex-core-redesign.css", "css"),
        ("/alex-avatar.svg", "svg"),
    ):
        item = request(base_url, "GET", path, timeout)
        content_type = (item["headers"].get("content-type") or "").lower()
        record(results, "GET " + path, item["error"] is None and item["status"] == 200 and expected_type in content_type, {
            "status": item["status"],
            "content_type": item["headers"].get("content-type"),
            "bytes": len(item["body"] or b""),
            "error": item["error"],
            "elapsed_ms": item["elapsed_ms"],
        })

    status = request(base_url, "GET", "/api/status", timeout)
    status_json = decode_json(status["body"]) if status["body"] else None
    record(results, "GET /api/status without credentials", status["error"] is None and status["status"] == 401 and isinstance(status_json, dict) and status_json.get("status") == 401, {
        "status": status["status"],
        "body": status_json,
        "error": status["error"],
        "elapsed_ms": status["elapsed_ms"],
    })

    memory = request(base_url, "GET", "/api/memory", timeout)
    memory_json = decode_json(memory["body"]) if memory["body"] else None
    record(results, "GET /api/memory without credentials", memory["error"] is None and memory["status"] in (401, 429) and isinstance(memory_json, dict), {
        "status": memory["status"],
        "body": memory_json,
        "error": memory["error"],
        "elapsed_ms": memory["elapsed_ms"],
    })

    missing = request(base_url, "GET", "/nonexistent-smoke-path", timeout)
    missing_json = decode_json(missing["body"]) if missing["body"] else None
    record(results, "GET unknown path", missing["error"] is None and missing["status"] == 404 and isinstance(missing_json, dict), {
        "status": missing["status"],
        "body": missing_json,
        "error": missing["error"],
        "elapsed_ms": missing["elapsed_ms"],
    })

    mcp = request(base_url, "GET", "/mcp", timeout)
    record(results, "GET /mcp", mcp["error"] is None and mcp["status"] == 405, {
        "status": mcp["status"],
        "allow": mcp["headers"].get("allow"),
        "error": mcp["error"],
        "elapsed_ms": mcp["elapsed_ms"],
    })

    backup = request(base_url, "GET", "/api/admin/database/backup", timeout)
    backup_json = decode_json(backup["body"]) if backup["body"] else None
    backup_ok = backup["error"] is None and backup["status"] in (401, 429) and isinstance(backup_json, dict)
    if not require_backup_route and backup["status"] == 404:
        backup_ok = True
    if backup["status"] == 200:
        backup_ok = False
    record(results, "GET /api/admin/database/backup without credentials", backup_ok, {
        "status": backup["status"],
        "body": backup_json,
        "error": backup["error"],
        "elapsed_ms": backup["elapsed_ms"],
        "note": "HTTP 404 means the live process does not expose the backup route.",
    })

    search = request(base_url, "GET", "/api/search?q=alex-core-smoke", timeout)
    search_json = decode_json(search["body"]) if search["body"] else None
    record(results, "GET /api/search", search["error"] is None and search["status"] in (200, 429, 502) and isinstance(search_json, dict), {
        "status": search["status"],
        "body_keys": sorted(search_json) if isinstance(search_json, dict) else None,
        "error": search["error"] or (search_json.get("error") if isinstance(search_json, dict) else None),
        "elapsed_ms": search["elapsed_ms"],
        "required_success": False,
    })
    # Search availability is observational: 502 is recorded but does not fail the smoke.
    results[-1]["ok"] = search["error"] is None and search["status"] in (200, 429, 502)
    results[-1]["advisory"] = search["status"] != 200

    return results


def main(argv=None):
    args = parse_args(argv)
    results = run_checks(
        args.base_url,
        args.timeout,
        expect_commit=args.expect_commit,
        require_backup_route=args.require_backup_route,
    )
    failed = [item for item in results if not item["ok"]]
    report = {
        "base_url": args.base_url.rstrip("/"),
        "checked_at_unix": int(time.time()),
        "passed": not failed,
        "failed_count": len(failed),
        "results": results,
    }
    json.dump(report, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
