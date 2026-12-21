"""External ALEX CORE GPU worker for free/borrowed GPU runtimes.

Supported inference tiers:
- Wan 2.1 T2V 1.3B: GPUs with about 9 GB VRAM or more.
- Wan 2.2 TI2V 5B: GPUs with 24 GB VRAM or more.

The worker never provisions compute or enables paid fallback. Run it inside a
GPU runtime (for example a user-started Kaggle/Colab session) with a dedicated
ALEX_GPU_WORKER_TOKEN supplied through environment variables.
"""
from __future__ import annotations

import base64
import json
import os
import re
import socket
import threading
import time
import traceback
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


SERVER_URL = os.environ.get("ALEX_GPU_SERVER_URL", "https://alex-core-ve51.onrender.com").rstrip("/")
WORKER_TOKEN = os.environ.get("ALEX_GPU_WORKER_TOKEN", "").strip()
PROVIDER = os.environ.get("ALEX_GPU_PROVIDER", "external-free").strip()[:40]
WORKER_ID = re.sub(r"[^A-Za-z0-9_.:-]", "", os.environ.get(
    "ALEX_GPU_WORKER_ID", PROVIDER + "-" + socket.gethostname()))[:80]
MODEL_MODE = os.environ.get("ALEX_GPU_MODEL", "auto").strip().lower()
POLL_SECONDS = max(5, min(120, int(os.environ.get("ALEX_GPU_POLL_SECONDS", "15"))))
HEARTBEAT_SECONDS = 30
MAX_VIDEO_BYTES = 32 * 1024 * 1024
FPS = 16
OUTPUT_DIR = Path(os.environ.get("ALEX_GPU_OUTPUT_DIR", "./gpu-output"))
MODEL_IDS = {
    "wan21": "Wan-AI/Wan2.1-T2V-1.3B-Diffusers",
    "wan22": "Wan-AI/Wan2.2-TI2V-5B-Diffusers",
}


def choose_model_for_vram(vram_gb: float, mode: str = "auto") -> str:
    mode = (mode or "auto").lower()
    if mode not in ("auto", "wan21", "wan22"):
        raise ValueError("ALEX_GPU_MODEL deve ser auto, wan21 ou wan22.")
    if mode == "wan22":
        if vram_gb < 24:
            raise RuntimeError("Wan 2.2 TI2V-5B requer uma GPU com aproximadamente 24 GB de VRAM.")
        return "wan22"
    if mode == "wan21":
        if vram_gb < 9:
            raise RuntimeError("Wan 2.1 T2V-1.3B requer aproximadamente 9 GB de VRAM.")
        return "wan21"
    if vram_gb >= 24:
        return "wan22"
    if vram_gb >= 9:
        return "wan21"
    raise RuntimeError("GPU incompatível: são necessários aproximadamente 9 GB de VRAM para o modelo leve.")


def frame_count_for_duration(duration_seconds: int) -> int:
    duration = int(duration_seconds)
    if duration not in (4, 5, 6):
        raise ValueError("Duração de vídeo não suportada pelo worker.")
    return duration * FPS + 1


def dimensions_for_ratio(aspect_ratio: str) -> tuple[int, int]:
    if aspect_ratio == "16:9":
        return 480, 832
    if aspect_ratio == "9:16":
        return 832, 480
    raise ValueError("Proporção de vídeo não suportada.")


def _api(path: str, payload: dict | None = None, timeout: int = 45) -> dict:
    if not WORKER_TOKEN:
        raise RuntimeError("ALEX_GPU_WORKER_TOKEN não foi configurado.")
    url = SERVER_URL + path
    body = json.dumps(payload or {}).encode("utf-8") if payload is not None else None
    request = Request(url, data=body, method="POST" if body is not None else "GET", headers={
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-Alex-GPU-Token": WORKER_TOKEN,
        "User-Agent": "ALEX-CORE-GPU-Worker/1.0",
    })
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read(2048).decode("utf-8", "replace")
        raise RuntimeError("API ALEX CORE respondeu HTTP %s: %s" % (exc.code, detail)) from None
    except (URLError, TimeoutError) as exc:
        raise RuntimeError("Falha de conexão com ALEX CORE: %s" % type(exc).__name__) from None


def detect_gpu():
    try:
        import torch
    except ImportError as exc:
        raise RuntimeError("PyTorch não está instalado. Instale requirements-gpu-worker.txt.") from exc
    if not torch.cuda.is_available():
        raise RuntimeError("Nenhuma GPU CUDA disponível neste runtime.")
    device = torch.cuda.get_device_properties(0)
    vram_gb = round(device.total_memory / (1024 ** 3), 2)
    return torch, device.name, vram_gb, device.major


def load_pipeline(model_key: str, compute_major: int):
    import torch
    from diffusers import DiffusionPipeline

    model_id = MODEL_IDS[model_key]
    dtype = torch.bfloat16 if compute_major >= 8 else torch.float16
    print("[GPU] Carregando %s (%s), dtype=%s" % (model_key, model_id, dtype), flush=True)
    pipe = DiffusionPipeline.from_pretrained(model_id, torch_dtype=dtype)
    if hasattr(pipe, "enable_model_cpu_offload"):
        pipe.enable_model_cpu_offload()
    else:
        pipe.to("cuda")
    if hasattr(pipe, "enable_vae_slicing"):
        pipe.enable_vae_slicing()
    if hasattr(pipe, "enable_vae_tiling"):
        pipe.enable_vae_tiling()
    if hasattr(pipe, "set_progress_bar_config"):
        pipe.set_progress_bar_config(disable=True)
    return pipe


def generate_video(pipe, model_key: str, job: dict, output_path: Path):
    import torch
    from diffusers.utils import export_to_video

    height, width = dimensions_for_ratio(job["aspect_ratio"])
    frames = frame_count_for_duration(job["duration_seconds"])
    steps = 40 if model_key == "wan22" else 30
    guidance = 5.0 if model_key == "wan22" else 6.0
    prompt = str(job["prompt"]).strip()
    if not prompt:
        raise ValueError("Tarefa recebida sem prompt.")
    negative = (
        "low quality, blurry, distorted anatomy, deformed hands, extra limbs, "
        "flicker, subtitles, watermark, static frame, duplicate people"
    )
    print("[GPU] Gerando tarefa %s: %ss, %sx%s, %s frames" % (
        job["id"], job["duration_seconds"], width, height, frames), flush=True)
    with torch.inference_mode():
        result = pipe(
            prompt=prompt,
            negative_prompt=negative,
            height=height,
            width=width,
            num_frames=frames,
            guidance_scale=guidance,
            num_inference_steps=steps,
        )
    video_frames = result.frames[0]
    export_to_video(video_frames, str(output_path), fps=FPS, quality=5)
    if not output_path.exists() or output_path.stat().st_size < 12:
        raise RuntimeError("O modelo não produziu um MP4 válido.")
    if output_path.stat().st_size > MAX_VIDEO_BYTES:
        raise RuntimeError("O MP4 excedeu 32 MB; reduza resolução/duração ou taxa de bits.")
    with output_path.open("rb") as stream:
        header = stream.read(12)
    if header[4:8] != b"ftyp":
        raise RuntimeError("O arquivo exportado não possui assinatura MP4.")
    return output_path


def main():
    if not SERVER_URL.startswith("https://") and not SERVER_URL.startswith("http://127.0.0.1"):
        raise RuntimeError("ALEX_GPU_SERVER_URL deve usar HTTPS.")
    if not WORKER_TOKEN:
        raise RuntimeError("Configure ALEX_GPU_WORKER_TOKEN como variável secreta do runtime.")
    if not WORKER_ID:
        raise RuntimeError("ALEX_GPU_WORKER_ID inválido.")
    torch, device_name, vram_gb, compute_major = detect_gpu()
    model_key = choose_model_for_vram(vram_gb, MODEL_MODE)
    capabilities = [model_key, "text-to-video", "mp4"]
    print("[GPU] Worker %s | %s | %.2f GB VRAM | modelo %s" % (
        WORKER_ID, device_name, vram_gb, model_key), flush=True)

    state = {"job_id": None, "stop": False}

    def heartbeat_loop():
        while not state["stop"]:
            try:
                payload = {
                    "worker_id": WORKER_ID,
                    "provider": PROVIDER,
                    "device_name": device_name,
                    "vram_gb": vram_gb,
                    "slots": 1,
                    "capabilities": capabilities,
                }
                if state["job_id"]:
                    payload["job_id"] = state["job_id"]
                response = _api("/api/creative/gpu/worker/heartbeat", payload, timeout=30)
                if state["job_id"] and not response.get("lease_extended"):
                    print("[GPU] Aviso: lease da tarefa não foi renovado.", flush=True)
            except Exception as exc:
                print("[GPU] Heartbeat falhou: %s" % exc, flush=True)
            for _ in range(HEARTBEAT_SECONDS):
                if state["stop"]:
                    return
                time.sleep(1)

    thread = threading.Thread(target=heartbeat_loop, daemon=True)
    thread.start()
    pipe = None
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        while True:
            try:
                claim = _api("/api/creative/gpu/worker/claim", {"worker_id": WORKER_ID})
                job = claim.get("job")
                if not job:
                    time.sleep(max(5, min(POLL_SECONDS, int(claim.get("retry_after_seconds", POLL_SECONDS)))))
                    continue
                state["job_id"] = job["id"]
                output_path = OUTPUT_DIR / (job["id"] + ".mp4")
                try:
                    if pipe is None:
                        pipe = load_pipeline(model_key, compute_major)
                    generate_video(pipe, model_key, job, output_path)
                    encoded = base64.b64encode(output_path.read_bytes()).decode("ascii")
                    _api("/api/creative/gpu/worker/finish", {
                        "worker_id": WORKER_ID,
                        "job_id": job["id"],
                        "status": "succeeded",
                        "video_base64": encoded,
                    }, timeout=180)
                    print("[GPU] Tarefa concluída: %s" % job["id"], flush=True)
                except Exception as exc:
                    print("[GPU] Tarefa falhou: %s" % traceback.format_exc(limit=3), flush=True)
                    try:
                        _api("/api/creative/gpu/worker/finish", {
                            "worker_id": WORKER_ID,
                            "job_id": job["id"],
                            "status": "failed",
                            "error": (type(exc).__name__ + ": " + str(exc))[:450],
                        }, timeout=45)
                    except Exception as finish_error:
                        print("[GPU] Não foi possível registrar falha; lease permitirá recuperação: %s" % finish_error, flush=True)
                    if "out of memory" in str(exc).lower() or "cuda" in str(exc).lower():
                        pipe = None
                        torch.cuda.empty_cache()
                finally:
                    state["job_id"] = None
                    try:
                        output_path.unlink(missing_ok=True)
                    except OSError:
                        pass
            except KeyboardInterrupt:
                break
            except Exception as exc:
                print("[GPU] Loop de worker: %s" % exc, flush=True)
                time.sleep(POLL_SECONDS)
    finally:
        state["stop"] = True
        thread.join(timeout=5)
        try:
            _api("/api/creative/gpu/worker/heartbeat", {
                "worker_id": WORKER_ID, "provider": PROVIDER,
                "device_name": device_name, "vram_gb": vram_gb,
                "slots": 1, "capabilities": [],
            }, timeout=15)
        except Exception:
            pass
        if pipe is not None:
            del pipe
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
