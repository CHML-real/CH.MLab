"""Builds ComfyUI API graphs for MiniMax H3.

The node chain reproduces sepiablue-ai/minimax_h3_workflows (MIT):
  minimax_h3_fl2va_vram12gb_fdh_api.json   -> mode "frames" (first / last frame) and "text"
  minimax_h3_ref2va_vram12gb_fdh_api.json  -> mode "ref" (pictures)
  minimax_h3_videoref_api.json             -> mode "ref" with motion videos

Model chain: UNETLoader -> LoRA(s) -> [BlockSparseAttention] -> MiniMaxH3SigmaShift
             -> [MiniMaxLowVRAMAttention] -> [MiniMaxChunkFeedForward] -> sampler
Every optional node is added only when the connected ComfyUI has it (see Caps).
"""
import re


class Caps:
    """What the connected ComfyUI supports. Backed by /object_info."""

    def __init__(self, comfy=None):
        self.comfy = comfy

    def has(self, class_type):
        return True if self.comfy is None else self.comfy.has_node(class_type)

    def accepts(self, class_type, name):
        return True if self.comfy is None else self.comfy.accepts(class_type, name)

    def optional(self, class_type, name):
        if self.comfy is None:
            return True
        ins = self.comfy.node_inputs(class_type)
        return name in ins.get("optional", {}) or name not in ins.get("required", {})

    def sparse_method(self, wanted):
        """BlockSparseAttention's method names changed between ComfyUI versions
        ('top-k (SLA)' -> 'sla'); pick the live name closest to what was asked."""
        if self.comfy is None:
            return wanted
        opts = self.comfy.choices("BlockSparseAttention", "selection")
        if not opts or wanted in opts:
            return wanted
        w = wanted.lower()
        for o in opts:
            if w in str(o).lower():
                return o
        return opts[0]


# ---------------------------------------------------------------- prompts

TAG_RE = re.compile(r"@(Image|Video|Audio)(\d+)", re.I)


def resolve_tags(text, refs):
    """@Image1/@Video1/@Audio1 (UI tags) -> <Picture n>/<Video n>/<Audio n> (H3 tokens).

    refs: list of {"tag": "@Image1", "kind": "image"|"video"|"audio", ...} in send order.
    Each kind is numbered separately in the order it is sent to the model.
    """
    mapping, counters = {}, {"image": 0, "video": 0, "audio": 0}
    for r in refs:
        counters[r["kind"]] += 1
        token = {"image": "Picture", "video": "Video", "audio": "Audio"}[r["kind"]]
        mapping[r["tag"].lower()] = f"<{token} {counters[r['kind']]}>"

    def sub(m):
        return mapping.get(m.group(0).lower(), m.group(0))

    return TAG_RE.sub(sub, text or ""), mapping


ROLE_LINES = {
    "subject": "{tok} is a reference defining the identity and appearance of {name}.",
    "product": "{tok} is a reference of the product {name}; keep its shape, logo and colours exact.",
    "style": "{tok} is a style reference; match its look, palette and lighting.",
    "scene": "{tok} is a reference of the location {name}.",
    "motion": "{tok} is the motion reference video, providing movement, choreography and timing.",
    "camera": "{tok} is the camera reference video, providing the camera move and pacing.",
    "continue": "{tok} is the previous shot; continue it seamlessly.",
    "sound": "{tok} is the audio reference, providing sound, voice and rhythm.",
}


def format_prompt(mode, text, refs, mapping, seconds, has_last=False):
    """Wrap plain text in H3's structured prompt layout unless it is already structured."""
    if re.search(r"integrated_multimodal_description|subject_definitions|detailed_description", text):
        return text
    body = f"integrated_multimodal_description:\n\n[Shot 1] {text.strip()}"
    if mode == "frames":
        head = "For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced."
        if has_last:
            head += f"\nAt {seconds:.2f} seconds into the target video, <Picture 2> (from [Shot 1]) is fully referenced."
        return head + "\n\n" + body
    if mode == "ref" and refs:
        lines = []
        for r in refs:
            tok = mapping[r["tag"].lower()]
            role = (r.get("role") or ("motion" if r["kind"] == "video" else "sound" if r["kind"] == "audio" else "subject")).lower()
            tpl = ROLE_LINES.get(role, ROLE_LINES["subject"])
            lines.append(tpl.format(tok=tok, name=r.get("name") or "the subject"))
        return "subject_definitions:\n" + "\n".join(lines) + "\n\n" + body
    return body


# ---------------------------------------------------------------- graph

class G:
    def __init__(self):
        self.nodes, self.n = {}, 0

    def add(self, class_type, title=None, **inputs):
        self.n += 1
        nid = str(self.n)
        self.nodes[nid] = {"class_type": class_type, "inputs": inputs, "_meta": {"title": title or class_type}}
        return nid


def out(nid, idx=0):
    return [nid, idx]


def build(p, caps=None):
    """p: generation params (see DEFAULT_PARAMS). Returns (graph, info)."""
    caps = caps or Caps()
    mode = p["mode"]
    g = G()
    info = {"skipped": [], "mode": mode}

    # --- models
    m = g.add("UNETLoader", "Diffusion model", unet_name=p["models"]["unet"], weight_dtype="default")
    model = out(m)
    for lr in p.get("loras", []):
        if not lr.get("name") or float(lr.get("strength", 1)) == 0:
            continue
        model = out(g.add("LoraLoaderModelOnly", "LoRA", lora_name=lr["name"],
                          strength_model=float(lr.get("strength", 1)), model=model))

    sp = p.get("sparse", {})
    if sp.get("on"):
        if caps.has("BlockSparseAttention"):
            keep = float(sp.get("keep_percent", 10.0))
            method = caps.sparse_method(sp.get("method") or "sla")
            model = out(g.add("BlockSparseAttention", f"Sparse attention ({method})", model=model,
                              selection=method, start_percent=float(sp.get("start_percent", 0.2)),
                              end_percent=1.0, dense_blocks="", min_tokens=12288, extra_tokens=256,
                              sink_conditioning="exact_kv_and_rows", verbose=False,
                              **{"selection.keep_percent": keep}))
        else:
            info["skipped"].append("BlockSparseAttention (not in this ComfyUI)")

    model = out(g.add("MiniMaxH3SigmaShift", "Sigma shift", model=model,
                      shift_video=float(p.get("shift_video", 12)), shift_audio=float(p.get("shift_audio", 3))))

    lv = p.get("lowvram_attention", {})
    if lv.get("on"):
        if caps.has("MiniMaxLowVRAMAttention"):
            model = out(g.add("MiniMaxLowVRAMAttention", "Low VRAM attention", model=model,
                              head_chunks=int(lv.get("head_chunks", 4))))
        else:
            info["skipped"].append("MiniMaxLowVRAMAttention (not in this ComfyUI)")
    cf = p.get("chunk_ff", {})
    if cf.get("on"):
        if caps.has("MiniMaxChunkFeedForward"):
            model = out(g.add("MiniMaxChunkFeedForward", "Chunk feed-forward", model=model,
                              chunks=int(cf.get("chunks", 2)), seq_threshold=int(cf.get("seq_threshold", 4096))))
        else:
            info["skipped"].append("MiniMaxChunkFeedForward (not in this ComfyUI)")

    clip = out(g.add("CLIPLoader", "Text encoder", clip_name=p["models"]["clip"], type="minimax", device="default"))
    vae = out(g.add("VAELoader", "Video VAE", vae_name=p["models"]["vae_video"]))
    avae = out(g.add("VAELoader", "Audio VAE", vae_name=p["models"]["vae_audio"]))

    # --- prompt
    ins = p.get("inputs", {})
    refs = p.get("refs", [])
    text, mapping = resolve_tags(p.get("prompt", ""), refs)
    seconds = p["frames"] / 24.0
    if p.get("auto_format", True):
        text = format_prompt(mode, text, refs, mapping, seconds, has_last=bool(ins.get("last_frame")))
    info["prompt"] = text

    common = dict(prompt=text, width=int(p["width"]), height=int(p["height"]), length=int(p["frames"]),
                  clip=clip, vae=vae)

    # --- conditioning
    if mode in ("frames", "text"):
        node_type = "MiniMaxH3ImageToVideo"
        kw = dict(common)
        if caps.comfy is not None and caps.accepts(node_type, "audio_vae"):
            kw["audio_vae"] = avae  # older builds only; current ComfyUI has no such input
        if mode == "frames":
            if not ins.get("first_frame"):
                raise ValueError("First / last frame mode needs a first frame.")
            kw["first_frame"] = out(g.add("LoadImage", "First frame", image=ins["first_frame"]))
            if ins.get("last_frame"):
                if caps.accepts(node_type, "last_frame"):
                    kw["last_frame"] = out(g.add("LoadImage", "Last frame", image=ins["last_frame"]))
                else:
                    info["skipped"].append("last_frame (this ComfyUI's H3 node has no last-frame input)")
        cond = g.add(node_type, "MiniMax H3 Image to Video", **kw)
    else:
        node_type = "MiniMaxH3ReferenceToVideo"
        kw = dict(common, audio_vae=avae, ref_image_size=p.get("ref_image_size", "match"))
        for i, name in enumerate(ins.get("ref_images", [])):
            kw[f"ref_images.ref_image_{i}"] = out(g.add("LoadImage", f"Ref image {i+1}", image=name))
        sound = ins.get("ref_video_sound", [])
        for i, name in enumerate(ins.get("ref_videos", [])):
            lv_ = g.add("LoadVideo", f"Ref video {i+1}", file=name)
            parts = g.add("GetVideoComponents", f"Ref video {i+1} parts", video=out(lv_))
            kw[f"ref_videos.ref_video_{i}"] = out(parts, 0)
            if i < len(sound) and sound[i] and caps.accepts(node_type, f"ref_video_audios.ref_video_audio_{i}"):
                kw[f"ref_video_audios.ref_video_audio_{i}"] = out(parts, 1)  # the clip's own soundtrack
        for i, name in enumerate(ins.get("ref_audios", [])):
            if caps.accepts(node_type, f"ref_audios.ref_audio_{i}"):
                kw[f"ref_audios.ref_audio_{i}"] = out(g.add("LoadAudio", f"Ref audio {i+1}", audio=name))
            else:
                info["skipped"].append(f"ref audio {i+1} (not accepted by this ComfyUI)")
        cond = g.add(node_type, "MiniMax H3 Reference to Video", **kw)
    info["conditioning"] = node_type

    # --- guides: clips pinned at the start / end (seamless continue, prepend, bridge)
    positive = out(cond, 0)
    for k, gd in enumerate(p.get("guides", [])):
        if not caps.has("MiniMaxH3AddGuide"):
            raise ValueError("This ComfyUI has no MiniMaxH3AddGuide node; update ComfyUI or use 'From last frame'.")
        lv_ = g.add("LoadVideo", f"Guide clip {k+1}", file=gd["file"])
        parts = g.add("GetVideoComponents", f"Guide clip {k+1} parts", video=out(lv_))
        gkw = dict(positive=positive, vae=vae, latent=out(cond, 1), image=out(parts, 0),
                   frame_idx=int(gd.get("frame_idx", 0)))
        if gd.get("audio"):
            gkw.update(audio=out(parts, 1), audio_vae=avae)
        positive = out(g.add("MiniMaxH3AddGuide", f"Pin {gd.get('label', 'clip')}", **gkw))

    # --- sampling (SamplerCustomAdvanced, as in the reference workflows)
    noise = g.add("RandomNoise", "Seed", noise_seed=int(p["seed"]))
    sampler = g.add("KSamplerSelect", "Sampler", sampler_name=p.get("sampler", "euler"))
    sigmas = g.add("BasicScheduler", "Scheduler", scheduler=p.get("scheduler", "simple"),
                   steps=int(p.get("steps", 4)), denoise=float(p.get("denoise", 1.0)), model=model)
    guider = g.add("BasicGuider", "Guider", model=model, conditioning=positive)
    lat = g.add("SamplerCustomAdvanced", "Sample", noise=out(noise), guider=out(guider), sampler=out(sampler),
                sigmas=out(sigmas), latent_image=out(cond, 1))

    images = g.add("VAEDecode", "Decode video", samples=out(lat), vae=vae)
    cv = dict(fps=24, bit_depth=8, images=out(images))
    if p.get("audio", True):
        cv["audio"] = out(g.add("VAEDecodeAudio", "Decode audio", samples=out(lat), vae=avae))
    video = g.add("CreateVideo", "Create video", **cv)
    g.add("SaveVideo", "Save", video=out(video), filename_prefix=p.get("filename_prefix", "CHMLab/clip"),
          format="auto", codec="auto")
    return g.nodes, info


DEFAULT_PARAMS = {
    "mode": "frames",
    "prompt": "",
    "auto_format": True,
    "width": 1344, "height": 768, "frames": 124,
    "seed": 42, "steps": 4, "sampler": "euler", "scheduler": "simple", "denoise": 1.0,
    "shift_video": 6, "shift_audio": 3,
    "audio": True,
    "ref_image_size": "match",
    "models": {},
    "loras": [],
    # core-node 12 GB recipe (sepiablue, RTX 4070 12GB): SLA keep 10% from 0.2 -> ~4 min vs ~13 min dense
    "sparse": {"on": True, "method": "sla", "keep_percent": 10.0, "start_percent": 0.2},
    "lowvram_attention": {"on": True, "head_chunks": 4},
    "chunk_ff": {"on": True, "chunks": 2, "seq_threshold": 4096},
    "inputs": {},
    "refs": [],
    "guides": [],  # [{"file": comfy input name, "frame_idx": 0 | -39, "audio": bool, "label": str}]
}

# Limits of the current MiniMaxH3ReferenceToVideo node (Autogrow max) and of the text encoder
MAX_REF = {"image": 9, "video": 3, "audio": 3}
MAX_PROMPT_CHARS = 4096
