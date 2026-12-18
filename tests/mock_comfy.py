"""A fake ComfyUI for testing CH.MLab without a GPU.

Implements the endpoints CH.MLab uses. /prompt validates the graph against the
node list below and 'renders' a short ffmpeg test clip (with audio) as the output.
Run: python tests/mock_comfy.py  (port 8188)
"""
import json
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

app = FastAPI()
ROOT = Path(tempfile.mkdtemp(prefix="mockcomfy_"))
INPUT, OUTPUT = ROOT / "input", ROOT / "output"
INPUT.mkdir(); OUTPUT.mkdir()
HISTORY, QUEUE = {}, []

M = lambda xs: [xs]  # noqa: E731  combo spec
NODES = {
    "UNETLoader": {"required": {"unet_name": M(["minimax_h3_fl2va_pruned_int8_convrot.safetensors",
                                                 "minimax_h3_ref2va_pruned_int8_convrot.safetensors",
                                                 "minimax_h3_fl2va_pruned_w6a8.safetensors", "flux1-dev.safetensors"]),
                                "weight_dtype": M(["default", "fp8_e4m3fn"])}},
    "CLIPLoader": {"required": {"clip_name": M(["qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "t5xxl.safetensors"]),
                                "type": M(["minimax", "flux"]), "device": M(["default", "cpu"])}},
    "VAELoader": {"required": {"vae_name": M(["minimax_h3_video_vae_int8_convrot.safetensors",
                                              "minimax_h3_video_vae_fp16.safetensors",
                                              "minimax_h3_audio_vae_fp32.safetensors", "ae.safetensors"])}},
    "LoraLoaderModelOnly": {"required": {"model": ["MODEL"], "lora_name": M([
        "minimax-h3\\minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors",
        "minimax-h3\\minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors", "other_style.safetensors"]),
        "strength_model": ["FLOAT"]}},
    "MiniMaxH3SigmaShift": {"required": {"model": ["MODEL"], "shift_video": ["FLOAT"], "shift_audio": ["FLOAT"]}},
    "MiniMaxLowVRAMAttention": {"required": {"model": ["MODEL"], "head_chunks": ["INT"]}},
    "MiniMaxChunkFeedForward": {"required": {"model": ["MODEL"], "chunks": ["INT"], "seq_threshold": ["INT"]}},
    # current ComfyUI: DynamicCombo with keys spark-attn / sol-attn / sla / vsa
    "BlockSparseAttention": {"required": {"model": ["MODEL"], "selection": ["COMFY_DYNAMICCOMBO_V3", {"options": [
        {"key": "spark-attn", "inputs": {}}, {"key": "sol-attn", "inputs": {}}, {"key": "sla", "inputs": {}},
        {"key": "vsa", "inputs": {}}]}]}},
    # current ComfyUI: no audio_vae on image-to-video
    "MiniMaxH3ImageToVideo": {"required": {"prompt": ["STRING"], "width": ["INT"], "height": ["INT"], "length": ["INT"],
                                           "clip": ["CLIP"], "vae": ["VAE"]},
                              "optional": {"first_frame": ["IMAGE"], "last_frame": ["IMAGE"]}},
    "MiniMaxH3ReferenceToVideo": {"required": {"prompt": ["STRING"], "width": ["INT"], "height": ["INT"], "length": ["INT"],
                                               "clip": ["CLIP"], "ref_image_size": M(["match", "max"])},
                                  "optional": {"vae": ["VAE"], "audio_vae": ["VAE"], "ref_images": ["COMFY_AUTOGROW_V3"],
                                               "ref_videos": ["COMFY_AUTOGROW_V3"], "ref_video_audios": ["COMFY_AUTOGROW_V3"],
                                               "ref_audios": ["COMFY_AUTOGROW_V3"]}},
    "MiniMaxH3AddGuide": {"required": {"positive": ["CONDITIONING"], "latent": ["LATENT"], "frame_idx": ["INT"]},
                          "optional": {"vae": ["VAE"], "audio_vae": ["VAE"], "image": ["IMAGE"], "audio": ["AUDIO"]}},
    "LoadImage": {"required": {"image": M([])}}, "LoadVideo": {"required": {"file": M([])}},
    "LoadAudio": {"required": {"audio": M([])}}, "GetVideoComponents": {"required": {"video": ["VIDEO"]}},
    "RandomNoise": {"required": {"noise_seed": ["INT"]}},
    "KSamplerSelect": {"required": {"sampler_name": M(["euler", "res_multistep", "er_sde"])}},
    "BasicScheduler": {"required": {"model": ["MODEL"], "scheduler": M(["simple", "sgm_uniform"]), "steps": ["INT"], "denoise": ["FLOAT"]}},
    "BasicGuider": {"required": {"model": ["MODEL"], "conditioning": ["CONDITIONING"]}},
    "SamplerCustomAdvanced": {"required": {}}, "VAEDecode": {"required": {}}, "VAEDecodeAudio": {"required": {}},
    "CreateVideo": {"required": {"fps": ["FLOAT"], "images": ["IMAGE"]}, "optional": {"audio": ["AUDIO"]}},
    "SaveVideo": {"required": {"video": ["VIDEO"], "filename_prefix": ["STRING"]}},
}
LAST_GRAPH = {}


@app.get("/system_stats")
def system_stats():
    ram = 64 if PRETTY else 16  # demo pretends a well-equipped 12 GB box; tests keep the 16 GB warning path
    return {"system": {"os": "posix", "ram_total": ram * 1024**3, "ram_free": (ram - 7) * 1024**3, "comfyui_version": "0.45.0",
                       "pytorch_version": "2.9.1+cu130"},
            "devices": [{"name": "cuda:0 NVIDIA GeForce RTX 3060 : cudaMallocAsync", "vram_total": 12 * 1024**3,
                         "vram_free": 11 * 1024**3}]}


@app.get("/object_info")
def object_info():
    return {k: {"input": v} for k, v in NODES.items()}


@app.post("/upload/image")
async def upload(image: UploadFile = File(...), type: str = Form("input"), overwrite: str = Form("false")):
    dest = INPUT / image.filename
    dest.write_bytes(await image.read())
    return {"name": image.filename, "subfolder": "", "type": "input"}


PRETTY = False
DELAY = 1.5


def _render(pid, graph):
    time.sleep(DELAY)
    save = next(n for n in graph.values() if n["class_type"] == "SaveVideo")
    cond = next(n for n in graph.values() if n["class_type"] in ("MiniMaxH3ImageToVideo", "MiniMaxH3ReferenceToVideo"))
    frames = cond["inputs"]["length"]
    sec = frames / 24
    w, h = cond["inputs"]["width"], cond["inputs"]["height"]
    has_audio = "audio" in next(n for n in graph.values() if n["class_type"] == "CreateVideo")["inputs"]
    prefix = save["inputs"]["filename_prefix"]
    sub, name = str(Path(prefix).parent), Path(prefix).name + "_00001_.mp4"
    (OUTPUT / sub).mkdir(parents=True, exist_ok=True)
    src = f"testsrc2=s={w}x{h}:r=24"
    if PRETTY:
        import random as _r
        pal = _r.Random(pid).sample(["0x1d2b53", "0x7e2553", "0xff8a3d", "0x2ec4b6", "0x5b8cff", "0xf2b94b",
                                     "0x0e3b43", "0xc0392b", "0x8e44ad", "0x16a085"], 4)
        src = (f"gradients=s={w}x{h}:r=24:speed=0.015:c0={pal[0]}:c1={pal[1]}:c2={pal[2]}:c3={pal[3]}:"
               f"nb_colors=4:seed={_r.Random(pid).randint(1, 9999)}")
    args = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", src]
    if has_audio:
        args += ["-f", "lavfi", "-i", f"sine=f=440:d={sec}", "-c:a", "aac"]
    args += ["-frames:v", str(frames), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(OUTPUT / sub / name)]
    subprocess.run(args, check=True)
    HISTORY[pid] = {"prompt": [0, pid, graph], "status": {"status_str": "success", "completed": True, "messages": []},
                    "outputs": {"99": {"images": [{"filename": name, "subfolder": sub, "type": "output", "animated": [True]}]}}}
    QUEUE.remove(pid)


@app.post("/prompt")
async def prompt(req: Request):
    body = await req.json()
    graph = body["prompt"]
    errors = {}
    for nid, n in graph.items():
        if n["class_type"] not in NODES:
            errors[nid] = {"class_type": n["class_type"], "errors": [{"message": "Node not found", "details": n["class_type"]}]}
        for k, v in n["inputs"].items():
            if isinstance(v, list) and len(v) == 2 and isinstance(v[0], str) and v[0] not in graph:
                errors[nid] = {"class_type": n["class_type"], "errors": [{"message": "Bad link", "details": k}]}
        allowed = set(NODES.get(n["class_type"], {}).get("required", {})) | set(NODES.get(n["class_type"], {}).get("optional", {}))
        if n["class_type"].startswith("MiniMaxH3"):
            bad = [k for k in n["inputs"] if k.split(".")[0] not in allowed]
            if bad:
                errors[nid] = {"class_type": n["class_type"], "errors": [{"message": "Unknown input", "details": ",".join(bad)}]}
        if n["class_type"] == "BlockSparseAttention" and n["inputs"].get("selection") not in ("spark-attn", "sol-attn", "sla", "vsa"):
            errors[nid] = {"class_type": n["class_type"], "errors": [{"message": "Value not in list", "details": "selection"}]}
        if n["class_type"] == "MiniMaxH3AddGuide":
            src = graph[n["inputs"]["image"][0]]
            if src["class_type"] != "GetVideoComponents":
                errors[nid] = {"class_type": "MiniMaxH3AddGuide", "errors": [{"message": "image must be video frames", "details": ""}]}
        for key in ("image", "file", "audio"):
            if n["class_type"].startswith("Load") and key in n["inputs"] and not (INPUT / n["inputs"][key]).exists():
                errors[nid] = {"class_type": n["class_type"], "errors": [{"message": "Missing input file", "details": n["inputs"][key]}]}
    if errors:
        return JSONResponse({"error": {"message": "Prompt outputs failed validation"}, "node_errors": errors}, 400)
    pid = uuid.uuid4().hex
    LAST_GRAPH.clear(); LAST_GRAPH.update(graph)
    QUEUE.append(pid)
    threading.Thread(target=_render, args=(pid, graph), daemon=True).start()
    return {"prompt_id": pid, "number": 1, "node_errors": {}}


@app.get("/history/{pid}")
def history(pid: str):
    return {pid: HISTORY[pid]} if pid in HISTORY else {}


@app.get("/queue")
def queue():
    return {"queue_running": [[0, p] for p in QUEUE[:1]], "queue_pending": [[0, p] for p in QUEUE[1:]]}


@app.post("/queue")
def queue_del():
    return {}


@app.post("/interrupt")
def interrupt():
    return {}


@app.get("/view")
def view(filename: str, subfolder: str = "", type: str = "output"):
    return FileResponse((OUTPUT if type == "output" else INPUT) / subfolder / filename)


@app.get("/last_graph")
def last_graph():
    return LAST_GRAPH


if __name__ == "__main__":
    import argparse
    import uvicorn
    ap = argparse.ArgumentParser(description="Fake ComfyUI for tests and the no-GPU demo")
    ap.add_argument("--port", type=int, default=8188)
    ap.add_argument("--demo", action="store_true", help="colourful clips and a short render delay")
    a = ap.parse_args()
    if a.demo:
        PRETTY, DELAY = True, 4.0
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")
