"""Resolution, frame-count and preset math for MiniMax H3.

H3 rules (Comfy docs / sepiablue workflows):
- width and height are multiples of 32
- frames follow 17k+5 at 24 fps (124 = 5.0 s ... 362 = 15.0 s)
- 0.4 MP is draft size, ~0.98 MP (768x1344) is native 768p, 1088x1920 is the FHD the 12GB workflows use
"""
import math

FPS = 24
K_MIN, K_MAX = 7, 21  # 124 .. 362 frames (trained range)

RATIOS = {
    "16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1), "4:3": (4, 3),
    "3:4": (3, 4), "21:9": (21, 9), "2:3": (2, 3), "3:2": (3, 2),
}

# pixel budgets in megapixels
TIERS = {
    "draft": 0.41,     # 864x480 at 16:9 (Comfy template default for drafts)
    "12gb": 0.6,       # ~1024x576: what 12 GB I2V guides settle on (1 MP peaks just over 12 GB)
    "standard": 0.98,  # 1344x768 at 16:9 (768p native)
    "fhd": 2.09,       # 1920x1088 at 16:9 (sepiablue FHD, needs their low-VRAM nodes on 12 GB)
}


def default_tier(vram_gb):
    """12 GB and below start at 0.6 MP; bigger cards at native 768p."""
    return "12gb" if vram_gb and vram_gb <= 12.5 else "standard"

PRESETS = {
    # steps / shift come from the sepiablue 12GB API workflows (4 steps, euler/simple, shift 12/3)
    "12gb":     {"tier": "12gb",     "steps": 4, "sampler": "euler", "scheduler": "simple", "sparse": True},
    "draft":    {"tier": "draft",    "steps": 4, "sampler": "euler", "scheduler": "simple", "sparse": True},
    "standard": {"tier": "standard", "steps": 4, "sampler": "euler", "scheduler": "simple", "sparse": True},
    "fhd":      {"tier": "fhd",      "steps": 4, "sampler": "euler", "scheduler": "simple", "sparse": True},
}


def snap32(x):
    return max(32, int(round(x / 32.0)) * 32)


def size_for(ratio, tier=None, megapixels=None, landscape=None):
    """Width/height (multiples of 32) closest to a pixel budget for a ratio."""
    rw, rh = RATIOS.get(ratio, (16, 9))
    if landscape is not None and (rw >= rh) != landscape:
        rw, rh = rh, rw
    mp = megapixels if megapixels else TIERS.get(tier or "standard", 0.98)
    px = mp * 1_000_000
    h = math.sqrt(px * rh / rw)
    w = h * rw / rh
    return snap32(w), snap32(h)


def custom_size(w, h):
    return snap32(w), snap32(h)


def fit_to_budget(src_w, src_h, tier="standard", megapixels=None):
    """Keep an input's aspect ratio but bring it to the tier's pixel budget (never above the input).

    MiniMaxH3ImageToVideo stretches the first frame to the canvas, so the canvas must have the
    image's aspect; a raw 4000x3000 photo must not become a 12 MP canvas on a 12 GB card.
    """
    mp = megapixels if megapixels else TIERS.get(tier, TIERS["standard"])
    scale = min(1.0, math.sqrt(mp * 1_000_000 / float(src_w * src_h)))
    return snap32(src_w * scale), snap32(src_h * scale)


def default_shift(w, h):
    """sepiablue: 768p core-node FL2VA recipe uses shift 6/3, the 1080p (FHD) workflows 12/3."""
    return (12.0, 3.0) if w * h > 1_200_000 else (6.0, 3.0)


def align_up(frames):
    """Smallest 17k+5 frame count >= frames."""
    k = max(0, math.ceil((frames - 5) / 17.0))
    return 17 * k + 5


MAX_FRAMES = 17 * K_MAX + 5  # 362, the trained ceiling


def pinned_frames(shown_frames, pins):
    """Frames to generate when `pins` 39-frame guide clips are added (continue / prepend / bridge).

    Each pin is generated again and trimmed off afterwards, so it costs frames but is not shown.
    Raises ValueError when the result would pass the trained ceiling.
    """
    from .media import PIN_FRAMES
    total = align_up(shown_frames + PIN_FRAMES * pins)
    if total > MAX_FRAMES:
        max_shown = (MAX_FRAMES - PIN_FRAMES * pins) / FPS
        raise ValueError(f"Too long for a joined clip: keep it to {max_shown:.1f} s or less.")
    return total


def frames_for_seconds(seconds):
    """Nearest valid 17k+5 frame count inside the trained range."""
    k = round((seconds * FPS - 5) / 17.0)
    k = min(K_MAX, max(K_MIN, k))
    return 17 * k + 5


def valid_lengths():
    return [{"frames": 17 * k + 5, "seconds": round((17 * k + 5) / FPS, 2)} for k in range(K_MIN, K_MAX + 1)]


def megapixels(w, h):
    return round(w * h / 1_000_000, 2)


def advice(w, h, frames, vram_gb, ram_gb, lowvram_nodes=None):
    """Plain warnings for the UI before a run."""
    notes = []
    mp = w * h / 1_000_000
    if vram_gb and vram_gb <= 12.5 and mp > 1.2 and lowvram_nodes is False:
        notes.append("1080p on 12 GB was measured with low-VRAM nodes this ComfyUI doesn't have. "
                     "Use Standard (768p) with sparse attention, then upscale.")
    if vram_gb and vram_gb <= 12.5 and mp > 0.7:
        notes.append(f"{mp:.2f} MP on a 12 GB card: guides report ~1 MP peaking just over 12 GB. "
                     "The '12 GB · 0.6 MP' quality is the safe setting; upscale afterwards.")
    if vram_gb and vram_gb <= 12.5 and frames > 243:
        notes.append("Clips over ~10 s at this size often run out of VRAM on 12 GB. Chain shorter clips instead.")
    if ram_gb and ram_gb < 31:
        notes.append(f"System RAM is {ram_gb:.0f} GB. The I2V files are ~42 GB and 12 GB cards offload most of the "
                     "20 GB DiT to RAM; 12 GB setups that work use 32-64 GB RAM. Set a page file of 64 GB+ on a fast SSD.")
    return notes
