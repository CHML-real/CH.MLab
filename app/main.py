"""CH.MLab web server: REST API + static UI. Run with: python -m app.main"""
import json
import shutil
import time
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import graph as G
from . import media, sizing, store
from .comfy import Comfy, ComfyError
from .config import CFG, ROOT, tool_ok
from .jobs import MEDIA, THUMBS, Runner, import_file

VERSION = (Path(__file__).resolve().parent.parent / "VERSION").read_text().strip()
app = FastAPI(title="CH.MLab", version=VERSION)
comfy = Comfy(CFG["comfy_url"])
runner = Runner(comfy)
TMP = Path(CFG["data_dir"]) / "tmp"

REQUIRED_NODES = ["UNETLoader", "CLIPLoader", "VAELoader", "LoraLoaderModelOnly", "MiniMaxH3SigmaShift",
                  "MiniMaxH3ImageToVideo", "MiniMaxH3ReferenceToVideo", "RandomNoise", "KSamplerSelect",
                  "BasicScheduler", "BasicGuider", "SamplerCustomAdvanced", "VAEDecode", "VAEDecodeAudio",
                  "CreateVideo", "SaveVideo", "LoadImage"]
OPTIONAL_NODES = ["MiniMaxH3AddGuide", "LoadVideo", "GetVideoComponents", "LoadAudio", "BlockSparseAttention",
                  "MiniMaxLowVRAMAttention", "MiniMaxChunkFeedForward"]


def _gb(x):
    return round((x or 0) / 1024 ** 3, 1)


# ------------------------------------------------------------------ status
@app.get("/api/status")
def status():
    out = {"product": "CH.MLab", "version": VERSION, "comfy_url": CFG["comfy_url"], "comfy": False, "demo": bool(CFG.get("demo")),
           "ffmpeg": tool_ok(CFG["ffmpeg"]) and tool_ok(CFG["ffprobe"])}
    try:
        s = comfy.system_stats()
        out["comfy"] = True
        dev = (s.get("devices") or [{}])[0]
        sysi = s.get("system", {})
        out["gpu"] = {"name": dev.get("name", "GPU"), "vram_total": _gb(dev.get("vram_total")),
                      "vram_free": _gb(dev.get("vram_free"))}
        out["ram"] = {"total": _gb(sysi.get("ram_total")), "free": _gb(sysi.get("ram_free"))}
        out["comfy_version"] = sysi.get("comfyui_version")
        out["pytorch"] = sysi.get("pytorch_version")
        out["default_tier"] = sizing.default_tier(out["gpu"]["vram_total"])
        tips = []
        pv = str(sysi.get("pytorch_version") or "")
        if out["gpu"]["vram_total"] <= 12.5 and "+cu" in pv and "+cu13" not in pv:
            tips.append(f"PyTorch is {pv}. On 12 GB cards a CUDA 13 build (cu130) ran settings that ran out of memory "
                        "on cu128, and faster. Consider updating ComfyUI's PyTorch to cu130.")
        if out["gpu"]["vram_total"] <= 12.5:
            tips.append("Out of memory with plenty free? Start ComfyUI with comfyui_12gb_launch.bat (disables pinned "
                        "memory and cudaMallocAsync, sets expandable_segments).")
        out["tips"] = tips
        oi = comfy.object_info()
        out["missing_nodes"] = [n for n in REQUIRED_NODES if n not in oi]
        out["optional_nodes"] = {n: n in oi for n in OPTIONAL_NODES}
        caps = G.Caps(comfy)
        out["features"] = {
            "last_frame": caps.accepts("MiniMaxH3ImageToVideo", "last_frame"),
            "text_only": caps.optional("MiniMaxH3ImageToVideo", "first_frame"),
            "video_refs": "LoadVideo" in oi and "GetVideoComponents" in oi,
            "audio_refs": "LoadAudio" in oi and caps.accepts("MiniMaxH3ReferenceToVideo", "ref_audios.ref_audio_0"),
            "sparse": "BlockSparseAttention" in oi,
            "seamless": all(n in oi for n in ("MiniMaxH3AddGuide", "LoadVideo", "GetVideoComponents")),
            "lowvram_nodes": "MiniMaxLowVRAMAttention" in oi and "MiniMaxChunkFeedForward" in oi,
        }
        try:
            q = comfy.queue_state()
            out["queue"] = len(q.get("queue_running", [])) + len(q.get("queue_pending", []))
        except Exception:
            out["queue"] = None
    except Exception as e:
        out["error"] = f"Can't reach ComfyUI at {CFG['comfy_url']} ({type(e).__name__}). Start ComfyUI first (default port 8188), or fix comfy_url in config.json."
    return out


def _pick(options, wanted):
    """Match a default file name against what ComfyUI offers (ignores subfolders)."""
    if not wanted:
        return options[0] if options else None
    for o in options:
        if o == wanted or o.replace("\\", "/").split("/")[-1] == wanted:
            return o
    return None


@app.get("/api/models")
def models():
    try:
        comfy.object_info(refresh=True)
    except Exception as e:
        raise HTTPException(503, f"ComfyUI not reachable: {e}")

    def h3(xs):
        f = [x for x in xs if "h3" in x.lower() or "minimax" in x.lower()]
        return f or xs

    unets = h3(comfy.choices("UNETLoader", "unet_name"))
    clips = h3(comfy.choices("CLIPLoader", "clip_name"))
    vaes = h3(comfy.choices("VAELoader", "vae_name"))
    loras = comfy.choices("LoraLoaderModelOnly", "lora_name")
    loras_h3 = [x for x in loras if "h3" in x.lower() or "minimax" in x.lower()]
    d = CFG["defaults"]
    defaults = {
        "unet_fl2va": _pick([u for u in unets if "fl2va" in u.lower()] or unets, d["unet_fl2va"]),
        "unet_ref2va": _pick([u for u in unets if "ref2va" in u.lower()] or unets, d["unet_ref2va"]),
        "clip": _pick(clips, d["clip"]),
        "vae_video": _pick([v for v in vaes if "audio" not in v.lower()] or vaes, d["vae_video"]),
        "vae_audio": _pick([v for v in vaes if "audio" in v.lower()] or vaes, d["vae_audio"]),
        "lora_fl2va": _pick(loras, d["lora_fl2va"]),
        "lora_ref2va": _pick(loras, d["lora_ref2va"]),
    }
    return {"unet": unets, "clip": clips, "vae": vaes, "lora": loras_h3 or loras, "defaults": defaults,
            "samplers": comfy.choices("KSamplerSelect", "sampler_name"),
            "schedulers": comfy.choices("BasicScheduler", "scheduler"),
            "sparse_methods": [m for m in comfy.choices("BlockSparseAttention", "selection") if m != "sol-attn"]}


# ------------------------------------------------------------------ sizing
@app.get("/api/sizing")
def sizing_info():
    return {"ratios": list(sizing.RATIOS), "tiers": sizing.TIERS, "presets": sizing.PRESETS,
            "lengths": sizing.valid_lengths()}


class SizeReq(BaseModel):
    ratio: str = "16:9"
    tier: str = "standard"
    width: Optional[int] = None
    height: Optional[int] = None
    fit_width: Optional[int] = None   # size of an input image/clip to fit to the tier budget
    fit_height: Optional[int] = None
    exact: bool = False               # keep a generated clip's own (already valid) size
    seconds: float = 5.0
    vram_gb: Optional[float] = None
    ram_gb: Optional[float] = None


@app.post("/api/sizing")
def sizing_calc(r: SizeReq):
    if r.fit_width and r.fit_height:
        w, h = (sizing.custom_size(r.fit_width, r.fit_height) if r.exact else
                sizing.fit_to_budget(r.fit_width, r.fit_height, r.tier if r.tier in sizing.TIERS else "standard"))
    elif r.width and r.height:
        w, h = sizing.custom_size(r.width, r.height)
    else:
        w, h = sizing.size_for(r.ratio, r.tier)
    frames = sizing.frames_for_seconds(r.seconds)
    lv = None
    try:
        lv = comfy.has_node("MiniMaxLowVRAMAttention") if comfy.alive() else None
    except Exception:
        pass
    sv, sa = sizing.default_shift(w, h)
    return {"width": w, "height": h, "frames": frames, "seconds": round(frames / 24, 2),
            "megapixels": sizing.megapixels(w, h), "shift": {"video": sv, "audio": sa},
            "advice": sizing.advice(w, h, frames, r.vram_gb, r.ram_gb, lv)}


# ------------------------------------------------------------------ projects / assets
@app.get("/api/projects")
def list_projects():
    return store.projects()


class NameReq(BaseModel):
    name: str


@app.post("/api/projects")
def create_project(r: NameReq):
    return {"id": store.add_project(r.name.strip() or "Untitled project")}


@app.get("/api/assets")
def list_assets(project: str = "all", kind: Optional[str] = None, source: Optional[str] = None,
                q: Optional[str] = None, subjects: bool = False):
    return store.assets(project=project, kind=kind, source=source, q=q, subjects=subjects)


def _asset_or_404(aid):
    a = store.asset(aid)
    if not a:
        raise HTTPException(404, "Asset not found")
    return a


@app.get("/api/assets/{aid}")
def get_asset(aid: str):
    a = _asset_or_404(aid)
    a["lineage"] = store.lineage(aid)
    return a


class AssetPatch(BaseModel):
    name: Optional[str] = None
    fav: Optional[bool] = None
    is_subject: Optional[bool] = None
    project: Optional[str] = None


@app.patch("/api/assets/{aid}")
def patch_asset(aid: str, r: AssetPatch):
    _asset_or_404(aid)
    fields = {k: (int(v) if isinstance(v, bool) else v) for k, v in r.model_dump().items() if v is not None}
    if fields:
        store.update_asset(aid, **fields)
    return store.asset(aid)


@app.delete("/api/assets/{aid}")
def delete_asset(aid: str):
    a = _asset_or_404(aid)
    store.delete_asset(aid)
    for p in (Path(a["path"]), THUMBS / (a.get("thumb") or "_none_")):
        if p.exists() and (MEDIA in p.parents or THUMBS in p.parents):
            p.unlink()
    return {"ok": True}


@app.post("/api/upload")
async def upload(files: List[UploadFile] = File(...), project: str = Form("default")):
    ids = []
    for f in files:
        safe = Path(f.filename or "upload.bin").name
        tmp = TMP / f"{store.new_id('up')}_{safe}"
        with open(tmp, "wb") as out:
            shutil.copyfileobj(f.file, out)
        ids.append(import_file(tmp, project, name=safe, source="upload", move=True))
    return [store.asset(i) for i in ids]


# ------------------------------------------------------------------ ffmpeg tools (no ComfyUI)
class FrameReq(BaseModel):
    seconds: Optional[float] = None  # None = last frame


@app.post("/api/assets/{aid}/frame")
def extract_frame(aid: str, r: FrameReq):
    a = _asset_or_404(aid)
    if a["kind"] != "video":
        raise HTTPException(400, "Frames can only be taken from a video")
    tmp = TMP / f"{store.new_id('fr')}.png"
    try:
        if r.seconds is None:
            media.last_frame(a["path"], tmp)
            label = "last frame"
        else:
            media.frame_at(a["path"], r.seconds, tmp)
            label = f"frame {r.seconds:.2f}s"
    except media.MediaError as e:
        raise HTTPException(500, str(e))
    short = a["name"].split(" — ")[0]
    nid = import_file(tmp, a["project"], name=f"{short} · {label}", source="frame", parent=aid, move=True,
                      meta={"from": aid, "seconds": r.seconds})
    return store.asset(nid)


class ReframeReq(BaseModel):
    ratio: str = "9:16"
    method: str = "blur"  # crop | pad | blur
    width: Optional[int] = None


@app.post("/api/assets/{aid}/reframe")
def reframe(aid: str, r: ReframeReq):
    a = _asset_or_404(aid)
    rw, rh = sizing.RATIOS.get(r.ratio, (9, 16))
    ext = Path(a["path"]).suffix if a["kind"] == "video" else ".png"
    tmp = TMP / f"{store.new_id('rf')}{ext}"
    try:
        media.reframe(a["path"], tmp, rw, rh, r.method, r.width)
    except media.MediaError as e:
        raise HTTPException(500, str(e))
    short = a["name"].split(" — ")[0]
    nid = import_file(tmp, a["project"], name=f"{short} · {r.ratio} {r.method}", source="edit", parent=aid,
                      move=True, meta={"from": aid, "reframe": r.model_dump()})
    return store.asset(nid)


class TrimReq(BaseModel):
    start: float
    end: float


@app.post("/api/assets/{aid}/trim")
def trim(aid: str, r: TrimReq):
    a = _asset_or_404(aid)
    tmp = TMP / f"{store.new_id('tr')}.mp4"
    try:
        media.trim(a["path"], tmp, r.start, r.end)
    except media.MediaError as e:
        raise HTTPException(500, str(e))
    short = a["name"].split(" — ")[0]
    nid = import_file(tmp, a["project"], name=f"{short} · trim", source="edit", parent=aid, move=True)
    return store.asset(nid)


class StitchReq(BaseModel):
    asset_ids: List[str]
    crossfade: float = 0.0
    project: str = "default"
    name: Optional[str] = None


@app.post("/api/stitch")
def stitch(r: StitchReq):
    paths = [Path(_asset_or_404(i)["path"]) for i in r.asset_ids]
    tmp = TMP / f"{store.new_id('st')}.mp4"
    try:
        res = media.stitch(paths, tmp, r.crossfade, TMP)
    except media.MediaError as e:
        raise HTTPException(500, str(e))
    nid = import_file(tmp, r.project, name=r.name or f"Sequence · {len(paths)} clips", source="edit", move=True,
                      meta={"from": r.asset_ids, "stitch": res})
    return store.asset(nid)


@app.get("/api/projects/{pid}/timeline")
def get_timeline(pid: str):
    return [a for a in (store.asset(i) for i in store.timeline(pid)) if a]


class TimelineReq(BaseModel):
    asset_ids: List[str]


@app.put("/api/projects/{pid}/timeline")
def put_timeline(pid: str, r: TimelineReq):
    store.set_timeline(pid, [i for i in r.asset_ids if store.asset(i)])
    return get_timeline(pid)


# ------------------------------------------------------------------ generation
class GenReq(BaseModel):
    project: str = "default"
    mode: str = "frames"          # frames | ref | text
    prompt: str = ""
    auto_format: bool = True
    refs: list = []               # [{asset_id, tag, role, name}]
    first_frame: Optional[str] = None
    last_frame: Optional[str] = None
    width: int = 1344
    height: int = 768
    frames: int = 124
    seed: int = -1
    steps: int = 4
    sampler: str = "euler"
    scheduler: str = "simple"
    denoise: float = 1.0
    shift_video: Optional[float] = None   # None = by size (6 for 768p, 12 for 1080p)
    shift_audio: Optional[float] = None
    audio: bool = True
    ref_image_size: str = "match"
    models: dict = {}
    loras: list = []
    sparse: dict = {"on": True, "method": "sla", "keep_percent": 10.0, "start_percent": 0.2}
    lowvram_attention: dict = {"on": True, "head_chunks": 4}
    chunk_ff: dict = {"on": True, "chunks": 2, "seq_threshold": 4096}
    parent: Optional[str] = None
    timeline_after: Optional[str] = None
    timeline_before: Optional[str] = None
    add_to_timeline: bool = False
    count: int = 1                # >1 = queue several seeds
    pin_start: Optional[str] = None   # seamless continue: carry the end of this clip (motion + sound)
    pin_end: Optional[str] = None     # prepend / bridge: land on the start of this clip
    shown_frames: Optional[int] = None


def _validate(r: GenReq):
    if r.mode not in ("frames", "ref", "text"):
        raise HTTPException(400, "mode must be frames, ref or text")
    if r.mode == "frames" and not r.first_frame:
        raise HTTPException(400, "First / last frame mode needs a first frame")
    if r.mode == "ref" and not r.refs:
        raise HTTPException(400, "Reference mode needs at least one reference")
    if (r.pin_start or r.pin_end) and r.mode == "frames":
        raise HTTPException(400, "Seamless joins use Text or Reference mode")
    if r.pin_start or r.pin_end:
        try:
            sizing.pinned_frames(r.shown_frames or r.frames, int(bool(r.pin_start)) + int(bool(r.pin_end)))
        except ValueError as e:
            raise HTTPException(400, str(e))
    if not r.models.get("unet"):
        raise HTTPException(400, "Pick a diffusion model in Advanced")


@app.post("/api/generate")
def generate(r: GenReq):
    _validate(r)
    req = r.model_dump()
    ids = []
    for i in range(max(1, min(r.count, 8))):
        one = dict(req)
        if i > 0:
            one["seed"] = -1
        ids.append(runner.submit(r.project, one))
    return {"jobs": ids}


@app.post("/api/graph")
def preview_graph(r: GenReq):
    """The exact ComfyUI API JSON a run would send (input file names are placeholders)."""
    _validate(r)
    req = r.model_dump()
    p = {**G.DEFAULT_PARAMS, **{k: v for k, v in req.items() if k in G.DEFAULT_PARAMS}}
    p["seed"] = p["seed"] if p["seed"] >= 0 else 42
    sv, sa = sizing.default_shift(int(p["width"]), int(p["height"]))
    p["shift_video"] = sv if r.shift_video is None else r.shift_video
    p["shift_audio"] = sa if r.shift_audio is None else r.shift_audio
    if r.mode == "frames":
        p["inputs"] = {"first_frame": "first_frame.png", **({"last_frame": "last_frame.png"} if r.last_frame else {})}
        p["refs"] = [{"tag": "@Image1", "kind": "image"}] + ([{"tag": "@Image2", "kind": "image"}] if r.last_frame else [])
    elif r.mode == "ref":
        refs, imgs, vids, auds = [], [], [], []
        for x in r.refs:
            a = store.asset(x["asset_id"]) or {"kind": "image", "name": "ref"}
            k = a["kind"]
            (imgs if k == "image" else vids if k == "video" else auds).append(f"{x['asset_id']}")
            refs.append({"tag": x["tag"], "kind": k, "role": x.get("role"), "name": x.get("name") or a["name"]})
        p["inputs"] = {"ref_images": imgs, "ref_videos": vids, "ref_audios": auds}
        p["refs"] = sorted(refs, key=lambda q: ("image", "video", "audio").index(q["kind"]))
    try:
        caps = G.Caps(comfy) if comfy.alive() else G.Caps()
        graph, info = G.build(p, caps)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"graph": graph, "info": info}


class Shot(BaseModel):
    prompt: str
    seconds: float = 8
    join: str = "continue"  # continue | cut


class SeqReq(BaseModel):
    base: GenReq
    shots: List[Shot]
    assemble: bool = True
    crossfade: float = 0.0


@app.post("/api/sequences")
def start_sequence(r: SeqReq):
    if not 1 <= len(r.shots) <= 32:
        raise HTTPException(400, "A sequence has 1 to 32 shots")
    if any(not s.prompt.strip() for s in r.shots):
        raise HTTPException(400, "Every shot needs a prompt")
    base = r.base.model_dump()
    base.update(pin_start=None, pin_end=None, timeline_after=None, timeline_before=None, count=1,
                mode="text" if base["mode"] == "frames" else base["mode"])
    tmp = GenReq(**{**base, "prompt": r.shots[0].prompt})
    _validate(tmp)
    spec = {"base": base, "shots": [s.model_dump() for s in r.shots], "assemble": r.assemble,
            "crossfade": r.crossfade}
    return {"id": runner.start_sequence(r.base.project, spec)}


@app.get("/api/sequences")
def list_sequences(project: str = "all"):
    return store.sequences(project=project)


@app.post("/api/sequences/{sid}/resume")
def resume_sequence(sid: str):
    runner.resume_sequence(sid)
    return store.sequence(sid)


@app.post("/api/sequences/{sid}/cancel")
def cancel_sequence(sid: str):
    runner.cancel_sequence(sid)
    return store.sequence(sid)


@app.get("/api/jobs")
def list_jobs(project: str = "all", limit: int = 50):
    return store.jobs(project=project, limit=limit)


@app.get("/api/jobs/{jid}")
def get_job(jid: str):
    j = store.job(jid)
    if not j:
        raise HTTPException(404, "Job not found")
    return j


@app.post("/api/jobs/{jid}/cancel")
def cancel_job(jid: str):
    runner.cancel(jid)
    return store.job(jid)


# ------------------------------------------------------------------ files + UI
@app.get("/media/{name}")
def media_file(name: str):
    p = (MEDIA / name).resolve()
    if MEDIA.resolve() not in p.parents or not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


@app.get("/thumbs/{name}")
def thumb_file(name: str):
    p = (THUMBS / name).resolve()
    if THUMBS.resolve() not in p.parents or not p.exists():
        raise HTTPException(404)
    return FileResponse(p, headers={"Cache-Control": "max-age=86400"})


app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="ui")


def run():
    import uvicorn
    print(f"\n  CH.MLab  ->  http://{CFG['host']}:{CFG['port']}   (ComfyUI: {CFG['comfy_url']})\n")
    uvicorn.run(app, host=CFG["host"], port=int(CFG["port"]), log_level="warning")


if __name__ == "__main__":
    run()
