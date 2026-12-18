# CH.MLab

**Make MiniMax H3 videos on your own 12 GB GPU — in a simple studio, not a node graph.**

> Non-commercial use only · commercial licenses available · see [LICENSE](LICENSE)
> 한국어 설치 가이드: **[docs/SETUP_KO.md](docs/SETUP_KO.md)**

![CH.MLab — library, preview, composer with @references, history](docs/images/main.png)
<sub>Demo mode screenshot: clips are colour placeholders because no GPU is attached. The UI also comes in 한국어 · 日本語 · 简体中文 ([Korean screenshot](docs/images/main-ko.png)).</sub>

CH.MLab is a local web app that sits in front of ComfyUI. You pick images, clips and sounds from a
library, write a prompt with `@Image1`-style references, and generate. Every result lands in the
history and the library, where one click continues it, uses it as a reference or puts it on the
timeline. Nothing about ComfyUI nodes is shown to the user.

| | |
|---|---|
| **Image / text / reference → video with sound** | MiniMax H3 through ComfyUI's own nodes, tuned for 12 GB cards |
| **Seamless continue, lead-in, bridge** | the next clip carries the previous clip's last 1.6 s of motion *and* sound |
| **Long video** | write shots, CH.MLab renders them one at a time and joins them into one film |
| **Timeline** | reorder, bridge gaps, join & export, with a smooth / visible-change report per join |
| **ffmpeg tools** | last frame, frame at playhead, reframe 16:9 ↔ 9:16, trim — no GPU needed |
| **Languages** | UI in English, 한국어, 日本語, 简体中文 — pick it in the header; the choice is remembered |
| **Demo mode** | the full UI with no GPU and no models, for showing the product |

<table><tr>
<td><img src="docs/images/continue.png" alt="Seamless continue in the composer"><br><sub>Continue a clip: motion and sound carry over</sub></td>
<td><img src="docs/images/long-video.png" alt="Long video planner"><br><sub>Long video: shots with Continue / Cut joins</sub></td>
</tr><tr>
<td><img src="docs/images/timeline.png" alt="Timeline with bridge buttons"><br><sub>Timeline: ⟷ bridges, amber = visible change after export</sub></td>
<td><img src="docs/images/advanced.png" alt="Advanced settings"><br><sub>Advanced: models, text encoder, VAEs, LoRAs, sampling, low-VRAM</sub></td>
</tr></table>

## Quick start

**See it first (no GPU):** run `run_demo.bat` (Windows) or `./run_demo.sh`, open http://127.0.0.1:7860.

**Use it for real:**

1. ComfyUI ≥ 0.45 (12 GB card: start it with `comfyui_12gb_launch.bat`)
2. Models (≈42 GB for image-to-video, ≈65 GB with reference mode):
   `pip install huggingface_hub` then
   `python tools/download_models.py --comfy "<your ComfyUI folder>" --profile i2v-12gb`
3. ffmpeg on PATH
4. `run.bat` (or `./run.sh`) → http://127.0.0.1:7860

Step-by-step (Korean), including which model / text encoder / VAE / LoRA to choose and why:
**[docs/SETUP_KO.md](docs/SETUP_KO.md)**

Generation uses the low-VRAM H3 graph from
[sepiablue-ai/minimax_h3_workflows](https://github.com/sepiablue-ai/minimax_h3_workflows) (MIT).

## What you need

| | |
|---|---|
| ComfyUI | 0.45.0 or newer, with core `MiniMaxH3AddGuide` for seamless joins (checked against ComfyUI master, Dec 2026) |
| GPU | 12 GB VRAM or more (RTX 3060 12 GB works, slowly) |
| RAM | 32 GB+ strongly advised (64 GB ideal). H3 files are ~42 GB and 12 GB cards keep much of the model in RAM. With 16 GB set a 64 GB+ page file on SSD. |
| Python | 3.10+ (separate from ComfyUI's embedded Python is fine) |
| ffmpeg | on PATH, or set the full path in `config.json` |

### Model files

All from Hugging Face [Comfy-Org/MiniMax-H3](https://huggingface.co/Comfy-Org/MiniMax-H3).
`tools/download_models.py` puts them in the right folders.

| `ComfyUI/models/…` | File | Size | Needed for |
|---|---|---|---|
| `diffusion_models/` | `minimax_h3_fl2va_pruned_int8_convrot.safetensors` | 20.97 GB | image / text / first-last frame |
| `text_encoders/` | `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` | 15.69 GB | everything |
| `vae/` | `minimax_h3_video_vae_int8_convrot.safetensors` | 2.81 GB | everything |
| `vae/` | `minimax_h3_audio_vae_fp32.safetensors` | 0.61 GB | everything |
| `loras/` | `minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors` | 1.96 GB | 4-step generation |
| `diffusion_models/` | `minimax_h3_ref2va_pruned_int8_convrot.safetensors` | 20.97 GB | reference mode |
| `loras/` | `minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors` | 1.96 GB | reference mode, 4 steps |

Other builds (w6a8 16 GB, fp8, bf16, int8 text encoder, fp16 VAE, 8-step and newer lightx2v LoRAs) also
work: pick them under **Advanced → Models**. The Korean guide explains when to choose which.

## Start

1. Start ComfyUI. On a 12 GB card copy `comfyui_12gb_launch.bat` into your ComfyUI portable folder and run it
   (Linux: `comfyui_12gb_launch.sh` from the ComfyUI folder). Remove `--use-sage-attention` from it if
   SageAttention isn't installed. Otherwise start ComfyUI as usual (portable: `run_nvidia_gpu.bat`).
   If ComfyUI runs on another PC, start it with `--listen` and set `comfy_url` in `config.json`.
2. Start CH.MLab:
   - Windows: double-click `run.bat`
   - Linux/macOS: `./run.sh`
3. Open http://127.0.0.1:7860. The pill at the top right shows GPU/RAM and whether every needed node is present (click it for details).

## Using it

- **Library** (left): upload images, clips, audio (button or drag files onto the panel). Hover a card for quick actions: `+ Ref`, `First`, `Last`, `Cont.`. Mark people/products as **Subjects** to find them fast.
- **Modes**
  - *Reference*: images keep identity, videos give motion/camera, audio gives sound. Each chip has a role. Type `@` in the prompt to insert a reference; CH.MLab converts `@Image1/@Video1/@Audio1` to H3's `<Picture 1>/<Video 1>/<Audio 1>`.
  - *First / last frame*: start from an image, optionally end on another (FL2VA).
  - *Text only*: no images.
  - *Auto-format prompt* wraps plain text in H3's structured layout (`subject_definitions` / `integrated_multimodal_description`). Turn it off to send your own structured prompt.
- **Size & length**: Quality (Draft 0.4 MP · Standard 768p · FHD 1080p · Custom), Ratio, ⇄ to swap portrait/landscape. Sizes snap to multiples of 32 and length snaps to H3's 17k+5 frame grid (5–15 s at 24 fps). Warnings appear when a size is risky for your VRAM/RAM.
- **Advanced**: diffusion model, text encoder, video/audio VAE, LoRAs (+ strength), steps, sampler, scheduler, seed (-1 random), sigma shift, low-VRAM attention, chunk feed-forward, sparse attention (SLA). *Download ComfyUI JSON* gives the exact graph so you can open it in ComfyUI.
- **History** (right): progress per job, `Continue`, `Use as ref`, `+ Timeline`. Failed jobs show ComfyUI's error and can reload their settings.
- **Continue**: takes the clip's exact last frame (ffmpeg), switches to First/last frame mode, locks the size to the clip, and places the new clip right after it on the timeline when it finishes.
- **Preview tools**: last frame or frame at the playhead into the library, reframe (crop / black bars / blur fill) to 9:16, 16:9, 1:1…, reuse settings, lineage (what a clip was made from / what was made from it).
- **Timeline** (bottom): reorder, remove, **Join & export**. Identical clips join losslessly in seconds; with a crossfade or mixed sizes the clips are normalised to the first clip and re-encoded. After export each join is labelled **smooth** or **visible change** (picture jump vs. normal motion, plus brightness change), and the ⟷ button between two clips turns green or amber.

### 12 GB image-to-video (v0.2.1)

What CH.MLab does on a 12 GB card, and where each setting comes from:

| Setting | Value | Source |
|---|---|---|
| Starting quality | **12 GB · 0.6 MP** (auto when VRAM ≤ 12.5 GB) | TheLocalLab (YouTube "Fastest MiniMax H3 Setup… 12GB"): 1 MP peaks just over 12 GB, stay at 0.6 MP; awesome-minimax-H3 3060 reports: 0.4–0.6 MP |
| First frame | fitted to the quality's pixel budget, **same aspect as the image**, multiples of 32, never upscaled | official ComfyUI I2V template (ImageScaleToTotalPixels); H3 stretches the first frame to the canvas |
| Model | `fl2va_pruned_int8_convrot` + Turbo 4-step LoRA, 4 steps | sepiablue (RTX 4070 12GB), Comfy template |
| Shift | **6 / 3** up to ~1.2 MP, 12 / 3 above (FHD) | sepiablue core-node 768p recipe vs their FHD workflows; TheLocalLab also uses 6 / 3 |
| Sparse attention | **on**, `sla`, keep 10 %, start 0.2 | sepiablue (core nodes only, 12 GB): ~4 min vs ~13 min dense for 243 frames |
| Text encoder | `nvfp4_awq` | on RTX 30/40 ComfyUI can't run NVFP4 natively and dequantizes it (works, slower); RTX 50 runs it natively |
| ComfyUI launch | `comfyui_12gb_launch.bat` / `.sh`: `--disable-pinned-memory --disable-cuda-malloc`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, `--use-sage-attention` if installed | sepiablue launch line; AMXELA 12 GB notes (allocator fragmentation OOM) |
| PyTorch | CUDA 13 build (cu130) recommended; the status panel warns on cu12x | RTX 3060 reports: cu130 ran settings that OOMed on cu128, and faster |
| System RAM | 32–64 GB in every working 12 GB report; with 16 GB set a 64 GB+ page file on SSD | sepiablue, tlano-z (3060, 64 GB), awesome-minimax-H3 |

Not used on purpose: setups that depend on extra custom nodes (Semantic Bridge, Spectrum, X2 VAE, LowVRAM PR nodes).
CH.MLab adds them only if your ComfyUI already has them.

### Seamless joins (v0.2)

Uses ComfyUI's core `MiniMaxH3AddGuide` node. Instead of starting from one still frame, the new clip is
generated with the previous clip's **last 39 frames and their sound** pinned at its start, so motion,
camera move and audio carry across the cut. The pinned frames are generated again and then trimmed off
(frame-exact, with the same span of audio), so nothing repeats.

| | Pins | Max shown length |
|---|---|---|
| **Continue** (default) | end of clip A at frame 0 | 13 s |
| **Lead-in** (preview → Lead-in) | start of clip B at the last 39 frames | 13 s |
| **Bridge** (⟷ between two timeline clips) | end of A at the start, start of B at the end | 11 s |

Joins run in Text or Reference mode (Reference keeps your references for consistency). *Use last frame
only* falls back to the v0.1 behaviour. Each pinned run generates 39–78 extra frames, so it needs a little
more VRAM than a plain clip of the same shown length. On 12 GB keep joins at Standard (768p) or lower.

### Long video (v0.2)

**Long video…** in the composer: write up to 32 shots (4–15 s each) and choose **Continue** or **Cut** for each
join. CH.MLab renders one segment at a time (only one clip in VRAM at once), pins each continued segment to
the previous one, places them in order on the timeline, then joins them into one film with a seam report.
If a segment fails the sequence pauses: **Retry segment N** picks up from there. Continued segments are
capped at 13 s. If this ComfyUI can't pin clips, continued joins become cuts and the card says so.

### Fast generation and checks (v0.2)

- **Fast generation line** next to Generate: reads the step count from the active LoRA's name
  (e.g. `turbo_4step` → 4 steps). With no Turbo/Lightning LoRA it switches to 20 steps and says so.
  Typing your own step count keeps it.
- **Verification**: every result's frame count and size are checked against the request; history shows
  *not verified* when they differ.
- **Limits checked before queueing**: 9 images / 3 videos / 3 audio references, 4,096-character prompt,
  362-frame trained ceiling for joined clips.
- **Reference videos** now pass their own soundtrack (`ref_video_audios`).
- **Sparse attention** method is read from ComfyUI (current builds: `spark-attn`, `sla`, `vsa`).
- **Low VRAM attention / chunk feed-forward** are not core ComfyUI nodes (they came from a PR build used by
  the sepiablue workflows). When missing they're switched off and skipped; ComfyUI's own offloading still applies.

## Files

```
app/main.py      REST API + static UI
app/graph.py     H3 graph builder (sepiablue chain; optional nodes added only if ComfyUI has them)
app/comfy.py     ComfyUI client (HTTP + WebSocket progress)
app/jobs.py      job queue, pinned joins, verification, long-video sequences
app/media.py     ffmpeg: frame-exact windows/trim, last frame, stitch, crossfade, seam report, reframe, thumbnails
app/store.py     SQLite library (data/chmlab.db)
app/sizing.py    sizes, frame grid, presets, hardware advice
static/          UI (plain HTML/CSS/JS, no build step)
tools/download_models.py   downloads the H3 files into ComfyUI/models (profiles: i2v-12gb, full-12gb, i2v-small)
docs/SETUP_KO.md           Korean setup guide;  docs/images/  screenshots
run_demo.bat / .sh         demo mode (fake ComfyUI in tests/mock_comfy.py --demo, data in data_demo/)
reference_workflows/  the sepiablue API workflows CH.MLab reproduces (MIT)
tests/           graph test, fake ComfyUI, end-to-end test
```

Tests (no GPU needed): `python tests/test_graph.py` and `python tests/e2e.py` (the fake ComfyUI in `tests/mock_comfy.py` mirrors the current H3 node schemas).

Ideas for joins, bridges and long videos were informed by rookiestar28/ComfyUI-MiniMaxH3-Studio (Apache-2.0); no code was copied.

## License

CH.MLab is under the **CH.MLab License** ([LICENSE](LICENSE)): non-commercial use only, adapted from the
terms of CC BY-NC 4.0, with one added restriction: no use by nationals or residents of the Republic of
Korea (the author excepted). Because of that restriction it is not a Creative Commons license.
**Commercial use needs a separate license from the author** (contact via https://github.com/CHML-real).

The reference workflows are MIT (sepiablue-ai).
MiniMax H3 weights and LoRAs have their own licences: the MiniMax H3 Community License limits the
territories where the weights may be used and needs written permission above a revenue threshold.
Check the current LICENSE files on Hugging Face before shipping.
