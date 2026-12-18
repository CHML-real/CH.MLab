"""Checks that CH.MLab builds the same node chain as the sepiablue 12GB API workflows."""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import graph as G  # noqa: E402

REF = ROOT / "reference_workflows"


def classes(g):
    return Counter(n["class_type"] for n in g.values())


def find(g, ct):
    return [n for n in g.values() if n["class_type"] == ct]


def test_ref2va_matches_reference():
    ref = json.load(open(REF / "minimax_h3_ref2va_vram12gb_fdh_api.json"))
    p = {**G.DEFAULT_PARAMS, "mode": "ref", "prompt": "@Image1 smiles", "width": 1088, "height": 1920,
         "frames": 124, "seed": 42, "shift_video": 12, "sparse": {"on": False},
         "models": {"unet": "minimax_h3_ref2va_pruned_int8_convrot.safetensors",
                    "clip": "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
                    "vae_video": "minimax_h3_video_vae_fp16.safetensors",
                    "vae_audio": "minimax_h3_audio_vae_fp32.safetensors"},
         "loras": [{"name": "minimax-h3\\minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors", "strength": 1}],
         "inputs": {"ref_images": ["a.webp", "b.webp", "c.webp"]},
         "refs": [{"tag": "@Image1", "kind": "image"}, {"tag": "@Image2", "kind": "image"},
                  {"tag": "@Image3", "kind": "image"}]}
    g, info = G.build(p)
    assert classes(g) == classes(ref), (classes(g), classes(ref))
    c = find(g, "MiniMaxH3ReferenceToVideo")[0]["inputs"]
    rc = ref["12"]["inputs"]
    for k in ("width", "height", "length", "ref_image_size"):
        assert c[k] == rc[k]
    assert sorted(k for k in c if k.startswith("ref_images")) == sorted(k for k in rc if k.startswith("ref_images"))
    assert find(g, "BasicScheduler")[0]["inputs"]["steps"] == 4
    assert find(g, "MiniMaxH3SigmaShift")[0]["inputs"]["shift_video"] == 12
    assert "<Picture 1>" in info["prompt"] and "subject_definitions" in info["prompt"]
    # model chain order: UNET -> LoRA -> Shift -> LowVRAM -> ChunkFF -> scheduler/guider
    chain = []
    nid = find(g, "BasicGuider")[0]["inputs"]["model"][0]
    while True:
        n = g[nid]
        chain.append(n["class_type"])
        if "model" not in n["inputs"]:
            break
        nid = n["inputs"]["model"][0]
    assert chain[::-1] == ["UNETLoader", "LoraLoaderModelOnly", "MiniMaxH3SigmaShift",
                           "MiniMaxLowVRAMAttention", "MiniMaxChunkFeedForward"], chain


def test_fl2va_first_last_and_videoref():
    p = {**G.DEFAULT_PARAMS, "mode": "frames", "prompt": "she keeps walking", "frames": 124,
         "models": {"unet": "u", "clip": "c", "vae_video": "v", "vae_audio": "a"},
         "inputs": {"first_frame": "f.png", "last_frame": "l.png"},
         "refs": [{"tag": "@Image1", "kind": "image"}, {"tag": "@Image2", "kind": "image"}]}
    g, info = G.build(p)
    node = find(g, "MiniMaxH3ImageToVideo")[0]["inputs"]
    assert "first_frame" in node and "last_frame" in node
    assert "<Picture 2>" in info["prompt"] and "5.17 seconds" in info["prompt"]

    p2 = {**G.DEFAULT_PARAMS, "mode": "ref", "prompt": "@Image1 dances like @Video1",
          "models": {"unet": "u", "clip": "c", "vae_video": "v", "vae_audio": "a"},
          "inputs": {"ref_images": ["a.png"], "ref_videos": ["d.mp4"]},
          "refs": [{"tag": "@Image1", "kind": "image", "role": "subject", "name": "Mia"},
                   {"tag": "@Video1", "kind": "video", "role": "motion"}],
          "sparse": {"on": True, "keep_percent": 5}}
    g2, info2 = G.build(p2)
    assert classes(g2)["GetVideoComponents"] == 1 and classes(g2)["BlockSparseAttention"] == 1
    assert "<Video 1>" in info2["prompt"] and "Mia" in info2["prompt"]


def test_text_only_and_no_audio():
    p = {**G.DEFAULT_PARAMS, "mode": "text", "prompt": "rain on a window", "audio": False,
         "models": {"unet": "u", "clip": "c", "vae_video": "v", "vae_audio": "a"}}
    g, _ = G.build(p)
    assert "first_frame" not in find(g, "MiniMaxH3ImageToVideo")[0]["inputs"]
    assert "audio" not in find(g, "CreateVideo")[0]["inputs"]
    assert classes(g)["VAEDecodeAudio"] == 0


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)


def test_guides_pin_start_and_end():
    p = {**G.DEFAULT_PARAMS, "mode": "text", "prompt": "the dancer keeps spinning", "frames": 192,
         "models": {"unet": "u", "clip": "c", "vae_video": "v", "vae_audio": "a"},
         "guides": [{"file": "tail.mp4", "frame_idx": 0, "audio": True, "label": "end of previous clip"},
                    {"file": "head.mp4", "frame_idx": -39, "audio": False, "label": "start of next clip"}]}
    g, _ = G.build(p)
    guides = find(g, "MiniMaxH3AddGuide")
    assert len(guides) == 2
    assert guides[0]["inputs"]["frame_idx"] == 0 and "audio" in guides[0]["inputs"]
    assert guides[1]["inputs"]["frame_idx"] == -39 and "audio" not in guides[1]["inputs"]
    # second guide chains on the first; the guider uses the last one; latent comes from the H3 node
    assert guides[1]["inputs"]["positive"][0] in g and g[guides[1]["inputs"]["positive"][0]]["class_type"] == "MiniMaxH3AddGuide"
    guider = find(g, "BasicGuider")[0]["inputs"]["conditioning"][0]
    assert g[guider]["class_type"] == "MiniMaxH3AddGuide"
    lat_src = find(g, "SamplerCustomAdvanced")[0]["inputs"]["latent_image"][0]
    assert g[lat_src]["class_type"] == "MiniMaxH3ImageToVideo"
    assert "audio_vae" not in find(g, "MiniMaxH3ImageToVideo")[0]["inputs"]


def test_12gb_sizing():
    from app import sizing
    w, h = sizing.fit_to_budget(4000, 3000, "12gb")           # big phone photo -> 0.6 MP, same 4:3 shape
    assert w % 32 == 0 and h % 32 == 0 and 0.5 < w * h / 1e6 <= 0.65 and abs(w / h - 4 / 3) < 0.05, (w, h)
    assert sizing.fit_to_budget(640, 480, "standard") == (640, 480)   # never upscaled
    assert sizing.default_tier(12.0) == "12gb" and sizing.default_tier(16.0) == "standard"
    assert sizing.default_shift(1024, 576) == (6.0, 3.0) and sizing.default_shift(1088, 1920) == (12.0, 3.0)
    assert G.DEFAULT_PARAMS["sparse"]["on"] is True
    assert any("0.6 MP" in n for n in sizing.advice(1344, 768, 124, 12.0, 16.0))


def test_pinned_frame_math():
    from app import sizing
    assert sizing.pinned_frames(192, 1) == 243          # 8 s shown + 39 pinned -> 231 -> 243
    assert sizing.pinned_frames(120, 2) == 209          # bridge: 5 s + 2x39
    try:
        sizing.pinned_frames(14 * 24, 1)
        raise AssertionError("14 s + pin must exceed 362")
    except ValueError:
        pass


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and name in ("test_guides_pin_start_and_end", "test_pinned_frame_math", "test_12gb_sizing"):
            fn()
            print("ok", name)
