#!/usr/bin/env python3
"""Diagnóstico seguro do runtime GPU do ALEX CORE.

Este script não baixa pesos, não inicia servidor público e não altera a aplicação.
Execute dentro de um notebook GPU (ex.: Kaggle) para validar o hardware antes de
instalar os pesos do Wan 2.2.
"""
import json
import os
import platform
import shutil
import subprocess
import sys


def command_output(command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=15, check=False)
        return {"returncode": result.returncode, "stdout": result.stdout.strip()[-4000:],
                "stderr": result.stderr.strip()[-1000:]}
    except Exception as exc:
        return {"error": type(exc).__name__}


def main():
    report = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES", "(default)"),
        "nvidia_smi": command_output(["nvidia-smi"]) if shutil.which("nvidia-smi") else None,
        "torch": None,
        "gpu": None,
        "wan22_readiness": "not_checked",
        "notes": [
            "GPU gratuita é temporária e não garantida.",
            "Não exponha tokens ou portas administrativas publicamente.",
            "Wan 2.2 TI2V-5B pode exigir offload e ainda assim ficar lento ou sem memória em GPUs pequenas."
        ],
    }
    try:
        import torch
        report["torch"] = {"version": torch.__version__, "cuda_available": torch.cuda.is_available(),
                           "cuda_version": torch.version.cuda}
        if torch.cuda.is_available():
            props = torch.cuda.get_device_properties(0)
            vram_gib = round(props.total_memory / (1024 ** 3), 2)
            report["gpu"] = {"name": props.name, "vram_gib": vram_gib,
                             "compute_capability": list(torch.cuda.get_device_capability(0))}
            report["wan22_readiness"] = (
                "possible_with_offload_experiment" if vram_gib >= 16
                else "insufficient_for_reliable_wan22"
            )
        else:
            report["wan22_readiness"] = "no_cuda_gpu"
    except Exception as exc:
        report["torch_error"] = type(exc).__name__ + ": " + str(exc)[:300]
        report["wan22_readiness"] = "install_torch_with_cuda_first"
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
