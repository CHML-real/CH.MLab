"""Video work that needs no ComfyUI: frames, stitching, reframing, thumbnails.

All calls run ffmpeg/ffprobe with argument lists (no shell).
"""
import json
import subprocess
from pathlib import Path

from .config import CFG

FF, FP = CFG["ffmpeg"], CFG["ffprobe"]


class MediaError(RuntimeError):
    pass


def _run(args, timeout=1800):
    r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        tail = "\n".join(r.stderr.strip().splitlines()[-6:])
        raise MediaError(tail or "ffmpeg failed")
    return r


def probe(path):
    r = _run([FP, "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)], 60)
    d = json.loads(r.stdout or "{}")
    v = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
    info = {"duration": float(d.get("format", {}).get("duration") or 0), "has_audio": a is not None}
    if v:
        num, _, den = (v.get("r_frame_rate") or "24/1").partition("/")
        fps = float(num) / float(den or 1) if float(den or 1) else 24.0
        info.update(width=int(v.get("width", 0)), height=int(v.get("height", 0)), fps=round(fps, 3),
                    vcodec=v.get("codec_name"), pix_fmt=v.get("pix_fmt"))
        if not info["duration"]:
            info["duration"] = float(v.get("duration") or 0)
    if a:
        info.update(acodec=a.get("codec_name"), sample_rate=int(a.get("sample_rate", 0) or 0),
                    channels=int(a.get("channels", 0) or 0))
    return info


def is_video(path):
    return Path(path).suffix.lower() in {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi"}


def is_audio(path):
    return Path(path).suffix.lower() in {".wav", ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus"}


# ---------------------------------------------------------------- frames

def last_frame(video, dest):
    """Exact final frame as PNG (decodes the last ~1 s and keeps the last one)."""
    _run([FF, "-y", "-v", "error", "-sseof", "-1", "-i", str(video), "-update", "1", "-vsync", "0", str(dest)])
    if not Path(dest).exists():
        _run([FF, "-y", "-v", "error", "-i", str(video), "-update", "1", str(dest)])
    return dest


def frame_at(video, seconds, dest):
    _run([FF, "-y", "-v", "error", "-ss", f"{max(0.0, float(seconds)):.3f}", "-i", str(video),
          "-frames:v", "1", str(dest)])
    return dest


def thumbnail(src, dest, width=360):
    """Small JPEG for library cards (middle frame of a video, or the image itself)."""
    src = str(src)
    if is_video(src):
        dur = probe(src).get("duration", 0) or 0
        _run([FF, "-y", "-v", "error", "-ss", f"{dur/2:.2f}", "-i", src, "-frames:v", "1",
              "-vf", f"scale={width}:-2", "-q:v", "4", str(dest)])
    elif is_audio(src):
        _run([FF, "-y", "-v", "error", "-i", src, "-filter_complex",
              f"showwavespic=s={width}x{width*9//16}:colors=0x8FB0FF", "-frames:v", "1", str(dest)])
    else:
        _run([FF, "-y", "-v", "error", "-i", src, "-vf", f"scale={width}:-2", "-q:v", "4", str(dest)])
    return dest


def image_size(path):
    r = _run([FP, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
              "-of", "json", str(path)], 60)
    s = json.loads(r.stdout)["streams"][0]
    return int(s["width"]), int(s["height"])


# ---------------------------------------------------------------- reframe

def _even(x):
    return max(2, int(x) // 2 * 2)


def reframe(src, dest, ratio_w, ratio_h, method="crop", width=None):
    """Change aspect ratio. method: crop (centre), pad (black bars), blur (blurred fill)."""
    info = probe(src) if is_video(src) else dict(zip(("width", "height"), image_size(src)))
    sw, sh = info["width"], info["height"]
    target = ratio_w / ratio_h
    if method == "crop":
        if sw / sh > target:
            cw, ch = _even(sh * target), _even(sh)
        else:
            cw, ch = _even(sw), _even(sw / target)
        tw = _even(width or cw)
        vf = f"crop={cw}:{ch},scale={tw}:{_even(tw / target)}"
    else:
        if sw / sh > target:
            ow, oh = _even(sw), _even(sw / target)
        else:
            ow, oh = _even(sh * target), _even(sh)
        if width:
            ow, oh = _even(width), _even(width / target)
        if method == "pad":
            vf = (f"scale={ow}:{oh}:force_original_aspect_ratio=decrease,"
                  f"pad={ow}:{oh}:(ow-iw)/2:(oh-ih)/2:color=black")
        else:  # blur
            vf = None
            fc = (f"[0:v]scale={ow}:{oh}:force_original_aspect_ratio=increase,crop={ow}:{oh},"
                  f"scale={ow//4}:{oh//4},boxblur=10:2,scale={ow}:{oh}[bg];"
                  f"[0:v]scale={ow}:{oh}:force_original_aspect_ratio=decrease[fg];"
                  f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[v]")
    args = [FF, "-y", "-v", "error", "-i", str(src)]
    if is_video(src):
        if vf:
            args += ["-vf", vf + ",setsar=1"]
        else:
            args += ["-filter_complex", fc, "-map", "[v]", "-map", "0:a?"]
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy",
                 "-movflags", "+faststart", str(dest)]
    else:
        if vf:
            args += ["-vf", vf]
        else:
            args += ["-filter_complex", fc, "-map", "[v]"]
        args += ["-frames:v", "1", str(dest)]
    _run(args)
    return dest


# ---------------------------------------------------------------- frame-exact windows

PIN_FRAMES = 39  # 17*2+5: the clip length MiniMaxH3AddGuide anchors without cropping


def count_frames(path):
    """Exact decoded frame count (reads packets; fast for short clips)."""
    r = _run([FP, "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
              "stream=nb_read_packets", "-of", "csv=p=0", str(path)], 120)
    try:
        return int(r.stdout.strip().split(",")[0])
    except ValueError:
        info = probe(path)
        return int(round(info.get("duration", 0) * (info.get("fps") or 24)))


def frame_window(src, dest, start_frame, n_frames, with_audio=True):
    """Exactly n_frames frames from start_frame, with the matching span of audio.

    Encoded near-lossless (x264 CRF 12) because it is only an input for MiniMaxH3AddGuide.
    """
    info = probe(src)
    fps = info.get("fps") or 24.0
    t0, t1 = start_frame / fps, (start_frame + n_frames) / fps
    v = f"[0:v]trim=start_frame={start_frame}:end_frame={start_frame + n_frames},setpts=PTS-STARTPTS[v]"
    args = [FF, "-y", "-v", "error", "-i", str(src)]
    if with_audio and info.get("has_audio"):
        a = f"[0:a]atrim=start={t0:.6f}:end={t1:.6f},asetpts=PTS-STARTPTS[a]"
        args += ["-filter_complex", f"{v};{a}", "-map", "[v]", "-map", "[a]", "-c:a", "aac", "-b:a", "256k"]
    else:
        args += ["-filter_complex", v, "-map", "[v]"]
    args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p",
             "-r", f"{fps}", "-movflags", "+faststart", str(dest)]
    _run(args)
    return dest


def tail_window(src, dest, n_frames=PIN_FRAMES):
    total = count_frames(src)
    if total < n_frames:
        raise MediaError(f"Clip has {total} frames; seamless joins need at least {n_frames}.")
    return frame_window(src, dest, total - n_frames, n_frames)


def head_window(src, dest, n_frames=PIN_FRAMES):
    total = count_frames(src)
    if total < n_frames:
        raise MediaError(f"Clip has {total} frames; seamless joins need at least {n_frames}.")
    return frame_window(src, dest, 0, n_frames)


def drop_frames(src, dest, head=0, tail=0):
    """Remove whole frames (and the same span of audio) from the start and/or end."""
    total = count_frames(src)
    keep = total - head - tail
    if keep < 24:
        raise MediaError("Nothing would be left after trimming the pinned frames.")
    info = probe(src)
    fps = info.get("fps") or 24.0
    v = f"[0:v]trim=start_frame={head}:end_frame={head + keep},setpts=PTS-STARTPTS[v]"
    args = [FF, "-y", "-v", "error", "-i", str(src)]
    if info.get("has_audio"):
        a = f"[0:a]atrim=start={head / fps:.6f}:end={(head + keep) / fps:.6f},asetpts=PTS-STARTPTS[a]"
        args += ["-filter_complex", f"{v};{a}", "-map", "[v]", "-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    else:
        args += ["-filter_complex", v, "-map", "[v]"]
    args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
             "-r", f"{fps}", "-movflags", "+faststart", str(dest)]
    _run(args)
    return {"kept_frames": keep, "total_frames": total}


# ---------------------------------------------------------------- seam check

_SW, _SH = 64, 36


def _gray_frames(path, first, count):
    """Small greyscale frames as bytes (no numpy needed)."""
    r = subprocess.run([FF, "-v", "error", "-i", str(path), "-vf",
                        f"select='between(n\\,{first}\\,{first + count - 1})',scale={_SW}:{_SH},format=gray",
                        "-vsync", "0", "-f", "rawvideo", "-"], capture_output=True, timeout=120)
    if r.returncode != 0:
        raise MediaError(r.stderr.decode(errors="ignore")[-300:])
    size = _SW * _SH
    return [r.stdout[i:i + size] for i in range(0, len(r.stdout) - size + 1, size)]


def _diff(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / max(1, len(a))


def seam_report(clips):
    """For each boundary: picture jump across the cut vs. normal motion just before it.

    ratio < 2.5 -> 'smooth', otherwise 'visible change'. Brightness jump is reported too.
    """
    out = []
    for i in range(len(clips) - 1):
        try:
            na = count_frames(clips[i])
            a = _gray_frames(clips[i], max(0, na - 4), 4)
            b = _gray_frames(clips[i + 1], 0, 2)
            if len(a) < 2 or not b:
                raise MediaError("too few frames")
            diffs = sorted(_diff(a[k], a[k + 1]) for k in range(len(a) - 1))
            motion = diffs[len(diffs) // 2]
            jump = _diff(a[-1], b[0])
            ratio = jump / max(motion, 1.0)
            bright = abs(sum(a[-1]) - sum(b[0])) / (len(b[0]) * 2.55)
            out.append({"boundary": i + 1, "jump": round(jump, 2), "motion": round(motion, 2),
                        "ratio": round(ratio, 2), "brightness_change_pct": round(bright, 1),
                        "label": "smooth" if ratio < 2.5 and bright < 8 else "visible change"})
        except Exception as e:  # never block an export on the report
            out.append({"boundary": i + 1, "label": "not measured", "error": str(e)[:120]})
    return out


def trim(src, dest, start, end):
    _run([FF, "-y", "-v", "error", "-ss", f"{float(start):.3f}", "-to", f"{float(end):.3f}", "-i", str(src),
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac",
          "-b:a", "192k", "-movflags", "+faststart", str(dest)])
    return dest


# ---------------------------------------------------------------- stitch

def _same_format(infos):
    keys = ("width", "height", "vcodec", "pix_fmt", "has_audio", "acodec", "sample_rate", "channels")
    first = infos[0]
    return all(all(i.get(k) == first.get(k) for k in keys) and abs(i.get("fps", 0) - first.get("fps", 0)) < 0.01
               for i in infos[1:])


def stitch(clips, dest, crossfade=0.0, tmp_dir=None):
    """Join clips in order.

    crossfade == 0 and identical formats -> stream copy (lossless, seconds).
    Otherwise every clip is normalised to the first clip's size/fps, with silent
    audio added where missing, then joined (with xfade/acrossfade if asked).
    """
    clips = [str(c) for c in clips]
    if len(clips) < 2:
        raise MediaError("Pick at least two clips to join.")
    infos = [probe(c) for c in clips]
    tmp_dir = Path(tmp_dir or Path(dest).parent)
    seams = seam_report(clips)

    if crossfade <= 0 and _same_format(infos):
        lst = tmp_dir / (Path(dest).stem + "_list.txt")
        lst.write_text("".join("file '{}'\n".format(c.replace("'", "'\\''")) for c in clips), encoding="utf-8")
        try:
            _run([FF, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                  "-movflags", "+faststart", str(dest)])
        finally:
            lst.unlink(missing_ok=True)
        return {"method": "copy", "duration": sum(i["duration"] for i in infos), "seams": seams}

    W, H = _even(infos[0]["width"]), _even(infos[0]["height"])
    fps = infos[0].get("fps") or 24
    args = [FF, "-y", "-v", "error"]
    for c in clips:
        args += ["-i", c]
    parts = []
    for i, inf in enumerate(infos):
        parts.append(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,"
                     f"setsar=1,fps={fps},format=yuv420p,settb=AVTB[v{i}]")
        if inf["has_audio"]:
            parts.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,asetpts=PTS-STARTPTS[a{i}]")
        else:
            parts.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{inf['duration']:.3f}[a{i}]")
    n = len(clips)
    if crossfade > 0:
        d = min(float(crossfade), min(i["duration"] for i in infos) / 2)
        vprev, aprev, offset = "v0", "a0", 0.0
        for i in range(1, n):
            offset += infos[i - 1]["duration"] - d
            vo, ao = (f"vx{i}", f"ax{i}") if i < n - 1 else ("vout", "aout")
            parts.append(f"[{vprev}][v{i}]xfade=transition=fade:duration={d:.3f}:offset={offset:.3f}[{vo}]")
            parts.append(f"[{aprev}][a{i}]acrossfade=d={d:.3f}[{ao}]")
            vprev, aprev = vo, ao
        total = sum(i["duration"] for i in infos) - d * (n - 1)
    else:
        parts.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vout][aout]")
        total = sum(i["duration"] for i in infos)
    args += ["-filter_complex", ";".join(parts), "-map", "[vout]", "-map", "[aout]",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dest)]
    _run(args)
    return {"method": "crossfade" if crossfade > 0 else "reencode", "duration": total, "seams": seams}
