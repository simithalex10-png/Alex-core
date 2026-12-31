"""PWA service worker, GPU diagnostic CLI, and billed voice-design gate."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import create_frieren_voice
import gpu_runtime_check


ROOT = Path(__file__).resolve().parents[1]


class ServiceWorkerRuntimeGapTests(unittest.TestCase):
    def test_homepage_registers_the_service_worker_over_http(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("navigator.serviceWorker.register('/sw.js')", html)
        self.assertIn('rel="manifest" href="/app.webmanifest"', html)

    def test_service_worker_runtime_skips_api_and_falls_back_to_cached_shell(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const source = fs.readFileSync("sw.js", "utf8");
const listeners = {};
const cacheStore = new Map();
const cache = {
  addAll: async (urls) => { urls.forEach((url) => cacheStore.set(url, { url, shell: true })); },
  put: async (request, response) => { cacheStore.set(request.url || request, response); },
};
const caches = {
  open: async () => cache,
  keys: async () => ["alex-core-shell-v8", "stale-cache"],
  delete: async (key) => key !== "alex-core-shell-v8",
  match: async (request) => cacheStore.get(typeof request === "string" ? request : request.url) || cacheStore.get("/index.html"),
};
const selfObj = {
  location: { origin: "https://alex.example" },
  skipWaiting: () => {},
  clients: { claim: async () => {} },
  addEventListener: (type, handler) => { listeners[type] = handler; },
};
vm.runInNewContext(source, {
  self: selfObj,
  caches,
  fetch: async (request) => {
    if (String(request.url).includes("/offline")) throw new Error("offline");
    return { ok: true, clone() { return { cloned: true, url: request.url }; } };
  },
  URL,
  Promise,
  console,
});
if (!listeners.install || !listeners.activate || !listeners.fetch) {
  throw new Error("service worker must register install, activate and fetch");
}

let installWork;
listeners.install({ waitUntil(promise) { installWork = promise; } });
if (!installWork) throw new Error("install must wait for shell cache");

let activateWork;
listeners.activate({ waitUntil(promise) { activateWork = promise; } });
if (!activateWork) throw new Error("activate must wait for cache cleanup");

let apiResponded = false;
listeners.fetch({
  request: { method: "GET", url: "https://alex.example/api/status" },
  respondWith() { apiResponded = true; },
});
if (apiResponded) throw new Error("API requests must bypass the service worker cache");

let postResponded = false;
listeners.fetch({
  request: { method: "POST", url: "https://alex.example/index.html" },
  respondWith() { postResponded = true; },
});
if (postResponded) throw new Error("non-GET requests must bypass the service worker");

let cachedResponse;
listeners.fetch({
  request: { method: "GET", url: "https://alex.example/offline" },
  respondWith(promise) { cachedResponse = promise; },
});
if (!cachedResponse) throw new Error("offline GET must fall back through the cache");
"""
        completed = subprocess.run(
            ["node", "-e", script],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)


class GpuRuntimeCheckGapTests(unittest.TestCase):
    def test_command_output_captures_real_process_status(self):
        result = gpu_runtime_check.command_output([sys.executable, "-c", "print('gpu-check-ok')"])
        self.assertEqual(result["returncode"], 0)
        self.assertIn("gpu-check-ok", result["stdout"])

    def test_command_output_reports_missing_binary_without_raising(self):
        result = gpu_runtime_check.command_output(["alex-core-missing-gpu-binary"])
        self.assertEqual(result["error"], "FileNotFoundError")

    def test_main_emits_json_diagnostic_without_exposing_secrets(self):
        completed = subprocess.run(
            [sys.executable, str(ROOT / "gpu_runtime_check.py")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
            env={**os.environ, "CUDA_VISIBLE_DEVICES": "gap-test"},
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(completed.stdout)
        self.assertEqual(report["cuda_visible_devices"], "gap-test")
        self.assertIn(report["wan22_readiness"], {
            "not_checked",
            "no_cuda_gpu",
            "install_torch_with_cuda_first",
            "possible_with_offload_experiment",
            "insufficient_for_reliable_wan22",
        })
        self.assertTrue(report["notes"])
        self.assertNotIn("GEMINI_API_KEY", completed.stdout)
        self.assertNotIn("ALEX_SESSION_SIGNING_KEY", completed.stdout)


class CreateFrierenVoiceGateTests(unittest.TestCase):
    def test_cli_refuses_to_run_without_billing_confirmation(self):
        completed = subprocess.run(
            [sys.executable, str(ROOT / "create_frieren_voice.py")],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("--confirm-billed-operation", completed.stderr)
        self.assertNotIn("Voice created successfully.", completed.stdout)

    def test_confirmed_cli_still_requires_provider_and_does_not_print_success_on_failure(self):
        with patch("create_frieren_voice.frieren_tts.create_designed_voice", side_effect=RuntimeError("provider blocked")):
            with patch.object(sys, "argv", ["create_frieren_voice.py", "--confirm-billed-operation"]):
                with self.assertRaises(RuntimeError):
                    create_frieren_voice.main()


if __name__ == "__main__":
    unittest.main()
