@echo off
rem CH.MLab: start ComfyUI portable tuned for 12 GB GPUs (MiniMax H3 I2V).
rem Copy this file into your ComfyUI_windows_portable folder (next to run_nvidia_gpu.bat) and run it.
rem   --disable-pinned-memory      less locked RAM (16-32 GB systems)
rem   --disable-cuda-malloc + expandable_segments   avoids OOM from allocator fragmentation
rem   --use-sage-attention         only if SageAttention is installed (remove the flag otherwise)
set PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
cd /d "%~dp0"
if exist python_embeded\python.exe (
  python_embeded\python.exe -s ComfyUI\main.py --windows-standalone-build --disable-pinned-memory --disable-cuda-malloc --use-sage-attention
) else (
  python main.py --disable-pinned-memory --disable-cuda-malloc --use-sage-attention
)
pause
