"""End-to-end run of CH.MLab against tests/mock_comfy.py (no GPU needed).

python tests/e2e.py   -> starts the mock on :8188 and CH.MLab on :7861, drives the API.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
work = Path(tempfile.mkdtemp(prefix="chm_e2e_"))
cfg = work / "config.json"
cfg.write_text(json.dumps({"comfy_url": "http://127.0.0.1:8188", "data_dir": str(work / "data"), "port": 7861,
                           "poll_interval": 0.3}))
env = {**os.environ, "CHMLAB_CONFIG": str(cfg)}
procs = [subprocess.Popen([sys.executable, str(ROOT / "tests" / "mock_comfy.py")], cwd=ROOT),
         subprocess.Popen([sys.executable, "-m", "app.main"], cwd=ROOT, env=env)]
B = "http://127.0.0.1:7861"
c = httpx.Client(timeout=120)


def ok(cond, msg):
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        raise SystemExit(1)


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)


def wait(jid):
    for _ in range(120):
        j = c.get(f"{B}/api/jobs/{jid}").json()
        if j["status"] in ("done", "failed", "cancelled"):
            return j
        time.sleep(0.3)
    raise SystemExit("job timeout")


try:
    for _ in range(60):
        try:
            if c.get(f"{B}/api/status").json().get("comfy"):
                break
        except Exception:
            pass
        time.sleep(0.5)
    st = c.get(f"{B}/api/status").json()
    ok(st["comfy"] and not st["missing_nodes"], f"status: comfy up, gpu={st['gpu']['name'][:30]}, features={st['features']}")
    m = c.get(f"{B}/api/models").json()
    ok(m["defaults"]["unet_fl2va"].endswith("fl2va_pruned_int8_convrot.safetensors") and "flux1-dev.safetensors" not in m["unet"],
       f"models filtered to H3, lora default={m['defaults']['lora_fl2va']}")
    sz = c.post(f"{B}/api/sizing", json={"ratio": "9:16", "tier": "standard", "seconds": 8, "vram_gb": 12, "ram_gb": 16}).json()
    ok(sz["width"] % 32 == 0 and sz["height"] > sz["width"] and (sz["frames"] - 5) % 17 == 0, f"sizing {sz['width']}x{sz['height']} {sz['frames']}f advice={len(sz['advice'])}")

    fit = c.post(f"{B}/api/sizing", json={"tier": "12gb", "fit_width": 4000, "fit_height": 3000, "seconds": 5,
                                          "vram_gb": 12, "ram_gb": 16}).json()
    ok(fit["width"] * fit["height"] <= 650_000 and fit["width"] % 32 == 0 and fit["shift"]["video"] == 6,
       f"12 GB I2V: 4000x3000 photo fitted to {fit['width']}x{fit['height']} ({fit['megapixels']} MP), shift 6/3")
    st0 = c.get(f"{B}/api/status").json()
    ok(st0["default_tier"] == "12gb" and st0["tips"], "12 GB card starts at 0.6 MP and gets launch tips")

    # inputs
    img, vid, aud = work / "girl.png", work / "dance.mp4", work / "voice.wav"
    ff("-f", "lavfi", "-i", "testsrc2=s=768x1344", "-frames:v", "1", str(img))
    ff("-f", "lavfi", "-i", "testsrc=s=640x360:r=24:d=2", "-pix_fmt", "yuv420p", str(vid))
    ff("-f", "lavfi", "-i", "sine=f=330:d=2", str(aud))
    up = c.post(f"{B}/api/upload", files=[("files", (p.name, open(p, "rb"))) for p in (img, vid, aud)],
                data={"project": "default"}).json()
    ok([a["kind"] for a in up] == ["image", "video", "audio"] and all(a["thumb"] for a in up), "upload image/video/audio with thumbnails")
    a_img, a_vid, a_aud = (a["id"] for a in up)
    models = {"unet": m["defaults"]["unet_fl2va"], "clip": m["defaults"]["clip"],
              "vae_video": m["defaults"]["vae_video"], "vae_audio": m["defaults"]["vae_audio"]}

    # first-frame generation
    r = c.post(f"{B}/api/generate", json={"mode": "frames", "prompt": "@Image1 waves at the camera", "first_frame": a_img,
                                          "width": 224, "height": 384, "frames": 124, "models": models,
                                          "loras": [{"name": m["defaults"]["lora_fl2va"], "strength": 1}]}).json()
    j = wait(r["jobs"][0])
    ok(j["status"] == "done", f"frames job done ({j.get('error')})")
    g = c.get("http://127.0.0.1:8188/last_graph").json()
    i2v = next(n for n in g.values() if n["class_type"] == "MiniMaxH3ImageToVideo")["inputs"]
    ok("<Picture 1>" in i2v["prompt"] and "first_frame" in i2v and "audio_vae" not in i2v, "graph sent with <Picture 1> + first_frame")
    shift = next(n for n in g.values() if n["class_type"] == "MiniMaxH3SigmaShift")["inputs"]
    sla = [n for n in g.values() if n["class_type"] == "BlockSparseAttention"]
    ok(shift["shift_video"] == 6 and sla and sla[0]["inputs"]["selection"] == "sla",
       "I2V uses the 12 GB core recipe: shift 6/3 + sparse attention (sla 10%)")
    clip1 = j["result"]["asset"]

    # continue from last frame -> timeline_after
    fr = c.post(f"{B}/api/assets/{clip1}/frame", json={}).json()
    ok(fr["kind"] == "image" and fr["parent"] == clip1, "last frame extracted into library (parent linked)")
    c.put(f"{B}/api/projects/default/timeline", json={"asset_ids": [clip1]})
    r2 = c.post(f"{B}/api/generate", json={"mode": "frames", "prompt": "she keeps walking", "first_frame": fr["id"],
                                           "last_frame": a_img, "width": 224, "height": 384, "frames": 141, "models": models,
                                           "parent": clip1, "timeline_after": clip1}).json()
    j2 = wait(r2["jobs"][0])
    tl = [a["id"] for a in c.get(f"{B}/api/projects/default/timeline").json()]
    ok(j2["status"] == "done" and tl == [clip1, j2["result"]["asset"]], "continued clip auto-joined the timeline after its parent")
    lin = c.get(f"{B}/api/assets/{j2['result']['asset']}").json()["lineage"]
    ok(lin["ancestors"] and lin["ancestors"][-1]["id"] == clip1, "lineage: continued clip -> parent clip")

    # reference mode with image + video + audio, sparse on, 2 takes
    r3 = c.post(f"{B}/api/generate", json={
        "mode": "ref", "prompt": "@Image1 dances like @Video1 to @Audio1", "count": 2,
        "refs": [{"asset_id": a_vid, "tag": "@Video1", "role": "motion"}, {"asset_id": a_img, "tag": "@Image1", "role": "subject", "name": "Mia"},
                 {"asset_id": a_aud, "tag": "@Audio1", "role": "sound"}],
        "width": 384, "height": 224, "frames": 124, "models": {**models, "unet": m["defaults"]["unet_ref2va"]},
        "sparse": {"on": True, "keep_percent": 10}}).json()
    jobs3 = [wait(x) for x in r3["jobs"]]
    g = c.get("http://127.0.0.1:8188/last_graph").json()
    rv = next(n for n in g.values() if n["class_type"] == "MiniMaxH3ReferenceToVideo")["inputs"]
    ok(all(x["status"] == "done" for x in jobs3) and len(jobs3) == 2, "two reference takes done")
    ok("ref_videos.ref_video_0" in rv and "ref_audios.ref_audio_0" in rv and "<Video 1>" in rv["prompt"]
       and "<Audio 1>" in rv["prompt"] and "Mia" in rv["prompt"], "ref graph has image+video+audio and H3 tokens")
    ok(jobs3[0]["params"]["seed"] != jobs3[1]["params"]["seed"], "takes use different seeds")

    # text only, audio off
    r4 = c.post(f"{B}/api/generate", json={"mode": "text", "prompt": "rain on a window", "audio": False,
                                           "width": 384, "height": 224, "frames": 124, "models": models}).json()
    j4 = wait(r4["jobs"][0])
    info = c.get(f"{B}/api/assets/{j4['result']['asset']}").json()["meta"]["probe"]
    ok(j4["status"] == "done" and not info["has_audio"], "text-only, audio off -> silent clip")

    # stitch: lossless copy (same format) and crossfade with a silent + different-size clip
    s1 = c.post(f"{B}/api/stitch", json={"asset_ids": [clip1, j2["result"]["asset"]]}).json()
    ok(s1["meta"]["stitch"]["method"] == "copy", f"join same-format clips losslessly ({s1['meta']['duration']:.2f}s)")
    s2 = c.post(f"{B}/api/stitch", json={"asset_ids": [clip1, j4["result"]["asset"], a_vid], "crossfade": 0.5}).json()
    p2 = s2["meta"]["probe"]
    ok(s2["meta"]["stitch"]["method"] == "crossfade" and p2["has_audio"] and p2["width"] == c.get(f"{B}/api/assets/{clip1}").json()["meta"]["probe"]["width"],
       f"crossfade join of mixed sizes/silent clip ({p2['width']}x{p2['height']}, {p2['duration']:.2f}s)")

    # reframe video and image, trim, frame at time
    for meth in ("blur", "crop", "pad"):
        rf = c.post(f"{B}/api/assets/{clip1}/reframe", json={"ratio": "16:9", "method": meth}).json()
        pr = rf["meta"]["probe"]
        ok(abs(pr["width"] / pr["height"] - 16 / 9) < 0.02, f"reframe video 9:16 -> 16:9 via {meth} ({pr['width']}x{pr['height']})")
    rfi = c.post(f"{B}/api/assets/{a_img}/reframe", json={"ratio": "1:1", "method": "pad"}).json()
    ok(rfi["kind"] == "image" and rfi["meta"]["probe"]["width"] == rfi["meta"]["probe"]["height"], "reframe image to 1:1")
    tr = c.post(f"{B}/api/assets/{s1['id']}/trim", json={"start": 0.5, "end": 1.5}).json()
    ok(abs(tr["meta"]["duration"] - 1.0) < 0.15, f"trim 1.0s ({tr['meta']['duration']:.2f}s)")
    fa = c.post(f"{B}/api/assets/{clip1}/frame", json={"seconds": 0.5}).json()
    ok(fa["kind"] == "image", "frame at 0.5 s")

    # ---- v0.2: seamless continue (motion + sound pinned), prepend/bridge, verification
    st2 = c.get(f"{B}/api/status").json()
    ok(st2["features"]["seamless"], "status reports seamless joins available")
    base_t = {"mode": "text", "width": 224, "height": 384, "models": models,
              "loras": [{"name": m["defaults"]["lora_fl2va"], "strength": 1}]}
    r5 = c.post(f"{B}/api/generate", json={**base_t, "prompt": "she keeps dancing", "pin_start": clip1,
                                           "shown_frames": 192, "frames": 192, "timeline_after": clip1}).json()
    j5 = wait(r5["jobs"][0])
    ok(j5["status"] == "done", f"seamless continue job done ({j5.get('error')})")
    g = c.get("http://127.0.0.1:8188/last_graph").json()
    guide = [n for n in g.values() if n["class_type"] == "MiniMaxH3AddGuide"]
    h3n = next(n for n in g.values() if n["class_type"] == "MiniMaxH3ImageToVideo")["inputs"]
    ok(len(guide) == 1 and guide[0]["inputs"]["frame_idx"] == 0 and "audio" in guide[0]["inputs"] and h3n["length"] == 243
       and "first_frame" not in h3n, "graph pins the previous clip's last 39 frames + sound at frame 0, 243 frames generated")
    a5 = c.get(f"{B}/api/assets/{j5['result']['asset']}").json()
    ok(a5["meta"]["check"]["verified"] and a5["meta"]["check"]["trim"]["kept_frames"] == 243 - 39,
       f"render verified (243 frames) and the 39 pinned frames trimmed -> {a5['meta']['check']['trim']['kept_frames']} shown")
    tl = [x["id"] for x in c.get(f"{B}/api/projects/default/timeline").json()]
    ok(tl.index(a5["id"]) == tl.index(clip1) + 1 and a5["parent"] == clip1, "seamless clip placed right after its source")

    # bridge between two clips: pin A's end at 0 and B's start at -39
    nxt = tl[tl.index(a5["id"]) + 1]
    r6 = c.post(f"{B}/api/generate", json={**base_t, "prompt": "she walks to the door", "pin_start": a5["id"], "pin_end": nxt,
                                           "shown_frames": 120, "frames": 120, "timeline_after": a5["id"]}).json()
    j6 = wait(r6["jobs"][0])
    g = c.get("http://127.0.0.1:8188/last_graph").json()
    idxs = sorted(n["inputs"]["frame_idx"] for n in g.values() if n["class_type"] == "MiniMaxH3AddGuide")
    a6 = c.get(f"{B}/api/assets/{j6['result']['asset']}").json() if j6["status"] == "done" else {}
    ok(j6["status"] == "done" and idxs == [-39, 0] and a6["meta"]["check"]["trim"]["kept_frames"] == 209 - 78,
       f"bridge pins both ends and trims both ({a6.get('meta', {}).get('check', {}).get('trim')})")
    tl = [x["id"] for x in c.get(f"{B}/api/projects/default/timeline").json()]
    ok(tl.index(a6["id"]) == tl.index(a5["id"]) + 1 and tl.index(nxt) == tl.index(a6["id"]) + 1, "bridge sits between the two clips")
    too_long = c.post(f"{B}/api/generate", json={**base_t, "prompt": "x", "pin_start": clip1, "shown_frames": 14 * 24, "frames": 336})
    ok(too_long.status_code == 400 and "13" in too_long.text, "joined clip longer than ~13.4 s is refused with a clear limit")

    # sparse method name mapped to the live option list; ref video soundtrack passed
    r7 = c.post(f"{B}/api/generate", json={"mode": "ref", "prompt": "@Image1 moves like @Video1", "width": 384, "height": 224,
                                           "frames": 124, "models": {**models, "unet": m["defaults"]["unet_ref2va"]},
                                           "refs": [{"asset_id": a_img, "tag": "@Image1"}, {"asset_id": clip1, "tag": "@Video1", "role": "motion"}],
                                           "sparse": {"on": True, "method": "SLA", "keep_percent": 10}}).json()
    j7 = wait(r7["jobs"][0])
    g = c.get("http://127.0.0.1:8188/last_graph").json()
    bsa = next(n for n in g.values() if n["class_type"] == "BlockSparseAttention")["inputs"]
    rv = next(n for n in g.values() if n["class_type"] == "MiniMaxH3ReferenceToVideo")["inputs"]
    ok(j7["status"] == "done" and bsa["selection"] == "sla" and "ref_video_audios.ref_video_audio_0" in rv,
       "sparse method 'SLA' -> 'sla'; reference video's own soundtrack passed")
    many = c.post(f"{B}/api/generate", json={"mode": "ref", "prompt": "x", "models": models, "width": 384, "height": 224,
                                             "refs": [{"asset_id": clip1, "tag": f"@Video{i}"} for i in range(1, 5)]}).json()
    jm = wait(many["jobs"][0])
    ok(jm["status"] == "failed" and "max 3" in (jm["error"] or ""), f"too many reference videos refused: {jm['error']}")

    # long-video sequence: continue / cut / continue, one job at a time, assembled with a seam report
    seq = c.post(f"{B}/api/sequences", json={"base": {**base_t, "project": "seqproj"},
        "shots": [{"prompt": "a courier leaves the depot", "seconds": 5},
                  {"prompt": "the courier rides on", "seconds": 6, "join": "continue"},
                  {"prompt": "rain over the market", "seconds": 5, "join": "cut"},
                  {"prompt": "rain keeps falling", "seconds": 14, "join": "continue"}]}).json()
    sid = seq["id"]
    for _ in range(600):
        sq = next(x for x in c.get(f"{B}/api/sequences?project=seqproj").json() if x["id"] == sid)
        if sq["status"] in ("done", "paused", "cancelled"):
            break
        time.sleep(0.5)
    ok(sq["status"] == "done" and len(sq["assets"]) == 4 and sq["result"], f"sequence of 4 segments done ({sq.get('error')})")
    joins = [x["join"] for x in sq["spec"]["shots"]]
    ok(joins == ["start", "continue", "cut", "continue"] and sq["spec"]["shots"][3]["seconds"] == 13,
       "joins kept; a pinned segment capped at 13 s")
    jobs_seq = [x for x in c.get(f"{B}/api/jobs?project=seqproj").json()]
    pinned = [x for x in jobs_seq if (x["params"] or {}).get("pin_start")]
    ok(len(pinned) == 2, "two segments were pinned to the previous one, the cut was not")
    tl2 = [x["id"] for x in c.get(f"{B}/api/projects/seqproj/timeline").json()]
    ok(tl2 == sq["assets"], "sequence segments laid out in order on the timeline")
    film = c.get(f"{B}/api/assets/{sq['result']}").json()
    seams = film["meta"]["stitch"]["seams"]
    ok(len(seams) == 3 and all(x["label"] in ("smooth", "visible change", "not measured") for x in seams),
       f"assembled film with seam report: {[x['label'] for x in seams]}")

    # graph preview + validation errors + delete
    gp = c.post(f"{B}/api/graph", json={"mode": "frames", "prompt": "x", "first_frame": a_img, "models": models}).json()
    ok(any(n["class_type"] == "MiniMaxH3ImageToVideo" for n in gp["graph"].values()), "graph preview endpoint")
    bad = c.post(f"{B}/api/generate", json={"mode": "frames", "prompt": "x", "models": models})
    ok(bad.status_code == 400, "missing first frame rejected with 400")
    bad2 = c.post(f"{B}/api/generate", json={"mode": "text", "prompt": "x", "models": {**models, "unet": "nope.safetensors"}}).json()
    jb = wait(bad2["jobs"][0])
    ok(jb["status"] == "done" or jb["status"] == "failed", f"unknown model handled ({jb['status']})")
    d = c.delete(f"{B}/api/assets/{fa['id']}").json()
    ok(d["ok"] and c.get(f"{B}/api/assets/{fa['id']}").status_code == 404, "delete asset")
    ui = c.get(f"{B}/")
    ok(ui.status_code == 200 and "CH.MLab" in ui.text, "UI served")
    print("\nALL PASSED")
finally:
    for p in procs:
        p.terminate()
