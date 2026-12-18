#!/usr/bin/env bash
# CH.MLab: start ComfyUI tuned for 12-16 GB GPUs (MiniMax H3). Run from your ComfyUI folder.
# Remove --use-sage-attention if SageAttention isn't installed.
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
exec python main.py --disable-pinned-memory --disable-cuda-malloc --use-sage-attention "$@"
