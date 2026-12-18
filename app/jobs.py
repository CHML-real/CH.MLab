"""Generation jobs: upload inputs, queue the graph in ComfyUI, track it, collect results."""
import random
import shutil
import threading
import time
import traceback
from pathlib import Path

from . import graph as G
from . import media, sizing, store
from .comfy import ComfyError, outputs_of
from .config import CFG

MEDIA = Path(CFG["data_dir"]) / "media"
THUMBS = Path(CFG["data_dir"]) / "thumbs"


class Runner:
    def __init__(self, comfy):
        self.comfy = comfy
        self.by_prompt = {}      # prompt_id -> job id
        self.titles = {}         # job id -> {node_id: title}
        self.lock = threading.Lock()
        comfy.on_event(self._on_event)
        comfy.start_ws()
        threading.Thread(target=self._monitor, daemon=True).start()
        # resume jobs left running by a previous session
        for j in store.jobs(active=True, limit=200):
            if j.get("prompt_id"):
                self.by_prompt[j["prompt_id"]] = j["id"]

    # ---------------------------------------------------------- submit
    def submit(self, project, req):
        jid = store.add_job(project, req)
        threading.Thread(target=self._prepare, args=(jid, project, req), daemon=True).start()
        return jid

    def comfy_name(self, asset_id):
        """Upload a library asset into ComfyUI's input folder once and remember the name."""
        a = store.asset(asset_id)
        if not a:
            raise ValueError(f"Asset {asset_id} not found")
        meta = a.get("meta") or {}
        if meta.get("comfy_name"):
            return meta["comfy_name"]
        src = Path(a["path"])
        name = f"chmlab_{a['id']}{src.suffix.lower()}"
        cname = self.comfy.upload(src, name)
        meta["comfy_name"] = cname
        store.update_asset(asset_id, meta=meta)
        return cname

    def build_params(self, req):
        """Request from the UI -> params for graph.build (uploads referenced assets)."""
        p = {**G.DEFAULT_PARAMS, **{k: v for k, v in req.items() if k in G.DEFAULT_PARAMS}}
        p["models"] = req.get("models") or {}
        sv, sa = sizing.default_shift(int(p["width"]), int(p["height"]))
        if req.get("shift_video") is None:
            p["shift_video"] = sv
        if req.get("shift_audio") is None:
            p["shift_audio"] = sa
        if int(req.get("seed", -1)) < 0:
            p["seed"] = random.randint(0, 2**48)
        inputs, refs = {}, []
        mode = p["mode"]
        if mode == "frames":
            if req.get("first_frame"):
                inputs["first_frame"] = self.comfy_name(req["first_frame"])
            if req.get("last_frame"):
                inputs["last_frame"] = self.comfy_name(req["last_frame"])
        if mode == "ref":
            imgs, vids, auds = [], [], []
            ordered = []
            for r in req.get("refs", []):
                a = store.asset(r["asset_id"])
                if not a:
                    continue
                kind = a["kind"] if a["kind"] in ("image", "video", "audio") else "image"
                (imgs if kind == "image" else vids if kind == "video" else auds).append(self.comfy_name(a["id"]))
                ordered.append({"tag": r["tag"], "kind": kind, "role": r.get("role"), "name": r.get("name") or a["name"]})
            # the model numbers each kind in send order: images first, then videos, then audio
            refs = sorted(ordered, key=lambda r: ("image", "video", "audio").index(r["kind"]))
            inputs.update(ref_images=imgs, ref_videos=vids, ref_audios=auds)
            counts = {k: sum(1 for r in refs if r["kind"] == k) for k in G.MAX_REF}
            over = [f"{counts[k]} {k}s (max {G.MAX_REF[k]})" for k in G.MAX_REF if counts[k] > G.MAX_REF[k]]
            if over:
                raise ValueError("Too many references: " + ", ".join(over))
            # pass each reference video's own soundtrack when it has one
            inputs["ref_video_sound"] = [bool((store.asset(r["asset_id"]) or {}).get("meta", {}).get("probe", {}).get("has_audio"))
                                         for r in req.get("refs", []) if (store.asset(r["asset_id"]) or {}).get("kind") == "video"]
        elif mode == "frames":
            refs = [{"tag": "@Image1", "kind": "image"}]
            if req.get("last_frame"):
                refs.append({"tag": "@Image2", "kind": "image"})
        p["inputs"], p["refs"] = inputs, refs

        # seamless joins: pin the end of one clip at the start and/or the start of another at the end
        p["guides"], p["trim_head"], p["trim_tail"] = [], 0, 0
        pins = [x for x in ("pin_start", "pin_end") if req.get(x)]
        if pins:
            if mode == "frames":
                raise ValueError("Seamless joins work in Text or Reference mode (First / last frame mode uses 'From last frame').")
            shown = int(req.get("shown_frames") or p["frames"])
            p["frames"] = sizing.pinned_frames(shown, len(pins))
            if req.get("pin_start"):
                p["guides"].append({"file": self.pin_clip(req["pin_start"], "tail"), "frame_idx": 0,
                                    "audio": self._has_audio(req["pin_start"]) and p.get("audio", True),
                                    "label": "end of previous clip"})
                p["trim_head"] = media.PIN_FRAMES
            if req.get("pin_end"):
                p["guides"].append({"file": self.pin_clip(req["pin_end"], "head"), "frame_idx": -media.PIN_FRAMES,
                                    "audio": self._has_audio(req["pin_end"]) and p.get("audio", True),
                                    "label": "start of next clip"})
                p["trim_tail"] = media.PIN_FRAMES
        return p

    def _has_audio(self, asset_id):
        a = store.asset(asset_id) or {}
        return bool((a.get("meta") or {}).get("probe", {}).get("has_audio"))

    def pin_clip(self, asset_id, end):
        """39-frame window (with sound) from the tail or head of a clip, uploaded to ComfyUI once."""
        a = store.asset(asset_id)
        if not a or a["kind"] != "video":
            raise ValueError("Seamless joins need a video clip.")
        meta = a.get("meta") or {}
        key = f"pin_{end}"
        if meta.get(key):
            return meta[key]
        tmp = Path(CFG["data_dir"]) / "tmp" / f"pin_{a['id']}_{end}.mp4"
        (media.tail_window if end == "tail" else media.head_window)(a["path"], tmp)
        cname = self.comfy.upload(tmp, f"chmlab_pin_{a['id']}_{end}.mp4")
        tmp.unlink(missing_ok=True)
        meta[key] = cname
        store.update_asset(asset_id, meta=meta)
        return cname

    def _prepare(self, jid, project, req):
        try:
            store.update_job(jid, step="Uploading inputs")
            p = self.build_params(req)
            p["filename_prefix"] = f"CHMLab/{jid}"
            graph, info = G.build(p, G.Caps(self.comfy))
            if len(info["prompt"]) > G.MAX_PROMPT_CHARS:
                raise ValueError(f"Prompt is {len(info['prompt'])} characters after formatting; H3 takes up to "
                                 f"{G.MAX_PROMPT_CHARS}. Shorten it.")
            self.titles[jid] = {nid: n["_meta"]["title"] for nid, n in graph.items()}
            prompt_id = self.comfy.queue_prompt(graph)
            with self.lock:
                self.by_prompt[prompt_id] = jid
            store.update_job(jid, prompt_id=prompt_id, step="Waiting in ComfyUI queue",
                             params={**req, "seed": p["seed"], "generated_frames": p["frames"],
                                     "trim_head": p["trim_head"], "trim_tail": p["trim_tail"]},
                             info={"skipped": info["skipped"], "prompt": info["prompt"], "node": info["conditioning"],
                                   "pins": [g["label"] for g in p["guides"]]})
        except (ComfyError, ValueError) as e:
            store.update_job(jid, status="failed", error=str(e), finished=time.time())
        except Exception as e:
            traceback.print_exc()
            store.update_job(jid, status="failed", error=f"{type(e).__name__}: {e}", finished=time.time())

    def cancel(self, jid):
        j = store.job(jid)
        if not j:
            return
        if j["status"] == "running":
            self.comfy.interrupt()
        elif j.get("prompt_id"):
            try:
                self.comfy.cancel(j["prompt_id"])
            except Exception:
                pass
        store.update_job(jid, status="cancelled", finished=time.time())

    # ---------------------------------------------------------- tracking
    def _on_event(self, evt):
        t, d = evt.get("type"), evt.get("data") or {}
        jid = self.by_prompt.get(d.get("prompt_id"))
        if not jid:
            return
        if t == "execution_start":
            store.update_job(jid, status="running", started=time.time(), step="Starting")
        elif t == "executing" and d.get("node"):
            title = self.titles.get(jid, {}).get(str(d["node"]), "")
            store.update_job(jid, status="running", step=title or "Running")
        elif t == "progress":
            v, m = d.get("value", 0), d.get("max", 1) or 1
            title = self.titles.get(jid, {}).get(str(d.get("node")), "")
            if title == "Sample":
                store.update_job(jid, status="running", progress=round(v / m, 3), step=f"Sampling {v}/{m}")
            else:
                store.update_job(jid, status="running", step=f"{title or 'Working'} {v}/{m}")
        elif t == "execution_error":
            store.update_job(jid, status="failed", error=f"[{d.get('node_type')}] {d.get('exception_message','')}".strip(),
                             finished=time.time())
        elif t == "execution_interrupted":
            store.update_job(jid, status="cancelled", finished=time.time())

    def _monitor(self):
        while True:
            time.sleep(float(CFG.get("poll_interval", 1.0)))
            for pid, jid in list(self.by_prompt.items()):
                try:
                    self._check(pid, jid)
                except Exception:
                    traceback.print_exc()
            try:
                self._tick_sequences()
            except Exception:
                traceback.print_exc()

    def _check(self, pid, jid):
        j = store.job(jid)
        if not j or j["status"] in ("done", "failed", "cancelled"):
            self.by_prompt.pop(pid, None)
            return
        h = self.comfy.history(pid)
        if not h:
            return
        st = (h.get("status") or {})
        if st.get("status_str") == "error":
            msgs = [m[1].get("exception_message", "") for m in st.get("messages", [])
                    if isinstance(m, list) and m and m[0] == "execution_error"]
            store.update_job(jid, status="failed", error="; ".join(msgs) or "ComfyUI reported an error",
                             finished=time.time())
            self.by_prompt.pop(pid, None)
            return
        if not st.get("completed", True) and st.get("status_str") != "success":
            return
        files = outputs_of(h)
        vids = [f for f in files if media.is_video(f["filename"])] or files
        if not vids:
            return
        store.update_job(jid, step="Saving")
        self._collect(jid, j, vids[0])
        self.by_prompt.pop(pid, None)

    def _collect(self, jid, j, f):
        params = j.get("params") or {}
        project = j["project"]
        raw = MEDIA / f"{jid}_raw{Path(f['filename']).suffix or '.mp4'}"
        dest = MEDIA / f"{jid}.mp4"
        self.comfy.download(f["filename"], f.get("subfolder", ""), f.get("type", "output"), raw)

        # verify the saved video is the one this run asked for (frame count and size)
        check = {"expected_frames": params.get("generated_frames") or params.get("frames")}
        try:
            check["frames"] = media.count_frames(raw)
            pr = media.probe(raw)
            check["size_ok"] = (pr.get("width"), pr.get("height")) == (params.get("width"), params.get("height"))
            check["verified"] = bool(check["expected_frames"]) and abs(check["frames"] - check["expected_frames"]) <= 1 and check["size_ok"]
        except Exception as e:
            check.update(verified=False, error=str(e)[:200])

        # drop the pinned frames that were only there to carry motion and sound across the join
        head, tail = int(params.get("trim_head") or 0), int(params.get("trim_tail") or 0)
        if head or tail:
            store.update_job(jid, step="Trimming the join")
            try:
                check["trim"] = media.drop_frames(raw, dest, head, tail)
                raw.unlink(missing_ok=True)
            except Exception as e:
                store.update_job(jid, status="failed", error=f"Rendered, but trimming the join failed: {e}. "
                                 f"Raw file kept at {raw}", finished=time.time())
                return
        else:
            raw.replace(dest)

        thumb = THUMBS / f"{jid}.jpg"
        try:
            media.thumbnail(dest, thumb)
        except Exception:
            thumb = None
        try:
            info = media.probe(dest)
        except Exception:
            info = {}
        text = (params.get("prompt") or "").strip().splitlines()[0][:80] if params.get("prompt") else "Untitled clip"
        n = len(store.assets(project=project, source="generated")) + 1
        meta = {"prompt": params.get("prompt"), "params": params, "probe": info, "check": check,
                "seed": params.get("seed"), "duration": info.get("duration")}
        parent = params.get("parent") or params.get("pin_start") or params.get("pin_end")
        aid = store.add_asset("video", "generated", f"Clip {n} — {text}", dest, project=project,
                              thumb=thumb.name if thumb else None, parent=parent, job=jid, meta=meta)
        after, before = params.get("timeline_after"), params.get("timeline_before")
        if params.get("add_to_timeline") or after or before:
            tl = store.timeline(project)
            if after in tl:
                tl.insert(tl.index(after) + 1, aid)
            elif before in tl:
                tl.insert(tl.index(before), aid)
            else:
                tl.append(aid)
            store.set_timeline(project, tl)
        store.update_job(jid, status="done", progress=1.0, step="Done" if check.get("verified") else "Done (not verified)",
                         result={"asset": aid, "check": check}, finished=time.time())

    # ---------------------------------------------------------- long-video sequences
    def start_sequence(self, project, spec):
        """spec: {"base": generate request, "shots": [{"prompt", "seconds", "join"}], "assemble", "crossfade"}"""
        caps = G.Caps(self.comfy)
        can_join = caps.has("MiniMaxH3AddGuide") and caps.has("LoadVideo") and caps.has("GetVideoComponents")
        notes = []
        for i, s in enumerate(spec["shots"]):
            sec = float(s.get("seconds", 8))
            if i == 0 or s.get("join") != "continue":
                s["join"] = "cut" if i else "start"
                s["seconds"] = min(max(sec, 4), 15)
            elif not can_join:
                s["join"] = "cut"
                s["seconds"] = min(max(sec, 4), 15)
                notes.append(f"Shot {i+1}: this ComfyUI can't pin clips, so it cuts instead.")
            else:
                s["seconds"] = min(max(sec, 4), 13)  # a pinned segment shows at most ~13 s
        if spec["base"].get("mode") == "frames":
            spec["base"]["mode"] = "text"
        sid = store.add_sequence(project, spec, notes)
        self._submit_segment(sid)
        return sid

    def _submit_segment(self, sid):
        seq = store.sequence(sid)
        spec, idx = seq["spec"], seq["idx"]
        shot = spec["shots"][idx]
        req = {**spec["base"], "project": seq["project"], "prompt": shot["prompt"], "count": 1,
               "sequence_id": sid, "segment": idx + 1}
        shown = sizing.frames_for_seconds(shot["seconds"]) if shot["join"] != "continue" else int(round(shot["seconds"] * 24))
        req["frames"] = shown
        prev = seq["assets"][-1] if seq["assets"] else None
        if shot["join"] == "continue" and prev:
            req.update(pin_start=prev, shown_frames=shown, timeline_after=prev)
        elif prev:
            req.update(timeline_after=prev, parent=prev)
        else:
            req["add_to_timeline"] = bool(spec.get("add_to_timeline", True))
        jid = self.submit(seq["project"], req)
        store.update_sequence(sid, status="running", current_job=jid, error=None)

    def _tick_sequences(self):
        for seq in store.sequences(active=True):
            j = store.job(seq["current_job"]) if seq.get("current_job") else None
            if not j or j["status"] in ("queued", "running"):
                continue
            if j["status"] == "done":
                assets = seq["assets"] + [j["result"]["asset"]]
                idx = seq["idx"] + 1
                store.update_sequence(seq["id"], assets=assets, idx=idx, current_job=None)
                if idx < len(seq["spec"]["shots"]):
                    self._submit_segment(seq["id"])
                else:
                    self._finish_sequence(seq["id"])
            else:
                store.update_sequence(seq["id"], status="paused",
                                      error=f"Segment {seq['idx'] + 1} {j['status']}: {j.get('error') or ''}".strip())

    def _finish_sequence(self, sid):
        seq = store.sequence(sid)
        result = None
        if seq["spec"].get("assemble", True) and len(seq["assets"]) > 1:
            store.update_sequence(sid, status="assembling")
            try:
                paths = [store.asset(a)["path"] for a in seq["assets"]]
                tmp = Path(CFG["data_dir"]) / "tmp" / f"{sid}.mp4"
                res = media.stitch(paths, tmp, float(seq["spec"].get("crossfade", 0)), tmp.parent)
                result = import_file(tmp, seq["project"], name=f"Sequence · {len(paths)} segments", source="edit",
                                     move=True, meta={"from": seq["assets"], "stitch": res, "sequence": sid})
            except Exception as e:
                store.update_sequence(sid, status="paused", error=f"All segments done; joining failed: {e}")
                return
        store.update_sequence(sid, status="done", result=result)

    def resume_sequence(self, sid):
        seq = store.sequence(sid)
        if seq and seq["status"] in ("paused", "cancelled"):
            if seq["idx"] >= len(seq["spec"]["shots"]):
                self._finish_sequence(sid)
            else:
                self._submit_segment(sid)

    def cancel_sequence(self, sid):
        seq = store.sequence(sid)
        if not seq:
            return
        if seq.get("current_job"):
            self.cancel(seq["current_job"])
        store.update_sequence(sid, status="cancelled")


def import_file(src_path, project, name=None, source="upload", parent=None, meta=None, move=False):
    """Bring a file into the library (copy or move) and make its thumbnail."""
    src = Path(src_path)
    kind = "video" if media.is_video(src) else "audio" if media.is_audio(src) else "image"
    aid_tmp = store.new_id("f")
    dest = MEDIA / f"{aid_tmp}{src.suffix.lower()}"
    (shutil.move if move else shutil.copy2)(str(src), str(dest))
    thumb = THUMBS / f"{aid_tmp}.jpg"
    try:
        media.thumbnail(dest, thumb)
    except Exception:
        thumb = None
    m = dict(meta or {})
    try:
        if kind == "video":
            m["probe"] = media.probe(dest)
            m["duration"] = m["probe"].get("duration")
        elif kind == "image":
            w, h = media.image_size(dest)
            m["probe"] = {"width": w, "height": h}
    except Exception:
        pass
    return store.add_asset(kind, source, name or src.name, dest, project=project,
                           thumb=thumb.name if thumb else None, parent=parent, meta=m)
