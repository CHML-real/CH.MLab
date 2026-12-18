"""Download the MiniMax H3 files CH.MLab needs straight into ComfyUI's models folder.

    python tools/download_models.py --comfy "C:/ComfyUI_windows_portable/ComfyUI" --profile i2v-12gb
    python tools/download_models.py --comfy ~/ComfyUI --profile full-12gb --dry-run

Files keep Hugging Face's folder names (diffusion_models/, text_encoders/, vae/, loras/), which are
exactly ComfyUI's models/ sub-folders. Already-downloaded files are skipped. Needs: pip install huggingface_hub
"""
import argparse
import sys
from pathlib import Path

H3 = "Comfy-Org/MiniMax-H3"
TURBO = "lightx2v/Minimax-h3-Turbo"
GB = 1_000_000_000

# (repo, path in repo, size in bytes, what it is)  sizes from the Hugging Face file listing, Dec 2026
FILES = {
    "fl2va_int8":   (H3, "diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors", 20_970_379_616, "I2V / text / first-last frame model (12 GB default)"),
    "fl2va_w6a8":   (H3, "diffusion_models/minimax_h3_fl2va_pruned_w6a8.safetensors", 15_983_746_636, "smallest I2V model (needs ComfyUI 0.38+)"),
    "ref2va_int8":  (H3, "diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors", 20_970_379_616, "reference-to-video model"),
    "te_nvfp4":     (H3, "text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", 15_687_142_551, "text encoder, smallest (native on RTX 50, dequantized on 30/40)"),
    "te_int8":      (H3, "text_encoders/qwen3vl_32b_minimax_h3_int8_convrot.safetensors", 27_141_342_152, "text encoder, int8 (needs more RAM)"),
    "vae_int8":     (H3, "vae/minimax_h3_video_vae_int8_convrot.safetensors", 2_811_065_184, "video VAE, int8 (12 GB default)"),
    "vae_fp16":     (H3, "vae/minimax_h3_video_vae_fp16.safetensors", 5_207_808_496, "video VAE, fp16 (Comfy template default)"),
    "vae_audio":    (H3, "vae/minimax_h3_audio_vae_fp32.safetensors", 605_254_808, "audio VAE (always needed)"),
    "lora_fl2v_4":  (H3, "loras/minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors", 1_956_192_992, "Turbo 4-step LoRA for I2V / text"),
    "lora_ref2v_4": (H3, "loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors", 1_956_193_000, "Turbo 4-step LoRA for reference mode"),
    "lora_fl2v_4_v13": (TURBO, "minimax_h3_fl2v_turbo_4step_v1.3_768p_comfyui_bf16.safetensors", 1_956_193_000, "newer Turbo 4-step LoRA for I2V (lightx2v v1.3, optional)"),
}
# lightx2v files sit at the repo root; put them in loras/
TARGET_OVERRIDE = {"lora_fl2v_4_v13": "loras/minimax_h3_fl2v_turbo_4step_v1.3_768p_comfyui_bf16.safetensors"}

PROFILES = {
    "i2v-12gb":  ["fl2va_int8", "te_nvfp4", "vae_int8", "vae_audio", "lora_fl2v_4"],
    "full-12gb": ["fl2va_int8", "ref2va_int8", "te_nvfp4", "vae_int8", "vae_audio", "lora_fl2v_4", "lora_ref2v_4"],
    "i2v-small": ["fl2va_w6a8", "te_nvfp4", "vae_int8", "vae_audio", "lora_fl2v_4"],
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--comfy", required=True, help="ComfyUI folder (the one that contains models/)")
    ap.add_argument("--profile", choices=sorted(PROFILES), default="i2v-12gb")
    ap.add_argument("--add", nargs="*", default=[], choices=sorted(FILES), help="extra files by key")
    ap.add_argument("--dry-run", action="store_true", help="only list what would be downloaded")
    a = ap.parse_args()

    models = Path(a.comfy).expanduser() / "models"
    if not models.is_dir():
        sys.exit(f"Not a ComfyUI folder (no models/ inside): {a.comfy}")
    keys = list(dict.fromkeys(PROFILES[a.profile] + a.add))
    todo, total = [], 0
    print(f"\nProfile {a.profile} -> {models}\n")
    for k in keys:
        repo, path, size, what = FILES[k]
        dest = models / TARGET_OVERRIDE.get(k, path)
        have = dest.exists() and dest.stat().st_size == size
        print(f"  {'OK  ' if have else 'GET '} {size / GB:6.2f} GB  {TARGET_OVERRIDE.get(k, path)}\n         {what}")
        if not have:
            todo.append(k)
            total += size
    print(f"\n  To download: {len(todo)} file(s), {total / GB:.1f} GB")
    if a.dry_run or not todo:
        return
    try:
        from huggingface_hub import hf_hub_download
    except ImportError:
        sys.exit("Install the downloader first:  pip install huggingface_hub")
    for k in todo:
        repo, path, size, _ = FILES[k]
        print(f"\n-> {path} ({size / GB:.2f} GB)")
        got = Path(hf_hub_download(repo_id=repo, filename=path, local_dir=str(models)))
        want = models / TARGET_OVERRIDE.get(k, path)
        if got != want:
            want.parent.mkdir(parents=True, exist_ok=True)
            got.replace(want)
    print("\nDone. Restart ComfyUI (or press R in its window) so it lists the new files.")


if __name__ == "__main__":
    main()
