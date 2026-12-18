"""CH.MLab settings.

Values come from config.json next to the project root (copy config.example.json).
Every key has a default, so a missing file still starts the app.
"""
import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DEFAULTS = {
    # ComfyUI server (same PC: default http://127.0.0.1:8188; another PC: start ComfyUI with --listen)
    "comfy_url": "http://127.0.0.1:8188",
    # Where CH.MLab keeps its library (videos, images, thumbnails, database)
    "data_dir": str(ROOT / "data"),
    # ffmpeg / ffprobe executables (names on PATH or full paths)
    "ffmpeg": "ffmpeg",
    "ffprobe": "ffprobe",
    # Web UI
    "host": "127.0.0.1",
    "port": 7860,
    # Seconds between /history checks while a job runs
    "poll_interval": 1.0,
    # true = demo mode (fake ComfyUI, no GPU); the UI shows a DEMO badge
    "demo": False,
    # Default model files (taken from sepiablue-ai 12GB workflows)
    "defaults": {
        "unet_fl2va": "minimax_h3_fl2va_pruned_int8_convrot.safetensors",
        "unet_ref2va": "minimax_h3_ref2va_pruned_int8_convrot.safetensors",
        "clip": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
        "vae_video": "minimax_h3_video_vae_int8_convrot.safetensors",
        "vae_audio": "minimax_h3_audio_vae_fp32.safetensors",
        "lora_fl2va": "minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors",
        "lora_ref2va": "minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors",
    },
}


def _merge(base, extra):
    out = dict(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load():
    cfg = dict(DEFAULTS)
    path = Path(os.environ.get("CHMLAB_CONFIG", ROOT / "config.json"))
    if path.exists():
        with open(path, encoding="utf-8") as f:
            cfg = _merge(cfg, json.load(f))
    d = Path(cfg["data_dir"]).expanduser()
    cfg["data_dir"] = str((d if d.is_absolute() else ROOT / d).resolve())
    for sub in ("media", "thumbs", "tmp"):
        Path(cfg["data_dir"], sub).mkdir(parents=True, exist_ok=True)
    return cfg


def tool_ok(name):
    return shutil.which(name) is not None or Path(name).exists()


CFG = load()
