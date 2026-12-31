# Throughput

Measured generation timings on Nosana RTX 3090 24 GB nodes (BF16 transformer,
INT8 text encoder on GPU, `--disable-smart-memory` full offload). All measured
runs below used `CFG 1.0` Turbo adapters.

## Verified baseline (2026-12-30 node)

- Host: RTX 3090 (24576 MiB total, 23821 MiB free), AMD Ryzen 5 5600 (12
  threads), 31 GiB RAM, Ubuntu `24.04.4 LTS`, Driver `595.99.02`.
- Stack: ComfyUI `0.50.0` (`b123640`), PyTorch `2.11.0+cu128`, `triton 3.6.0`,
  `sageattention 1.0.6`, `comfy-kitchen 0.2.45`, `comfy-aimdo 0.6.2`.
- Flags: `--listen 127.0.0.1 --port 8188 --disable-dynamic-vram
  --disable-async-offload --disable-pinned-memory --disable-smart-memory`.
- Method: per-node execution timings from ComfyUI WebSocket `executing` events
  plus `nvidia-smi` peak VRAM polling (`0.1 s` interval).
- Both 2026-12-30 node allocations were reclaimed before the second half of the
  matrix completed, so raw JSONL/PNG outputs lived only on the VM. The verified
  numbers below were captured directly from live runs before reclamation.

| Config | Mode / Case | Wall | `TextEncode` | `KSampler` | `VAEDecode` | Peak VRAM |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `v0.1` BF16 + 8s `euler` | `t2i` 1024×1024 (cold first run) | 83.81 s | 1.12 s *(+8.06 CLIPLoader)* | 45.87 s *(+22.74 UNETLoader)* | 3.95 s | 14,881 MiB |
| `v0.1` BF16 + 8s `euler` | `t2i` 1024×1024 (same prompt, TE cached) | **12.38 s** | cached | 10.80 s | 1.11 s | 14,851 MiB |
| `v0.1` BF16 + 8s `euler` | `t2i` 1024×1024 (warm fresh, `t1` warmup) | **21.50 s** | 2.52 s | 15.49 s | 1.09 s | 14,883 MiB |
| `v0.1` BF16 + 8s `euler` | `t2i` 1024×1024 (warm fresh, `t2`) | **21.45 s** | 2.82 s | 15.26 s | 1.14 s | 14,883 MiB |
| `v0.2` BF16 + 8s `euler` | `t2i` 1024×1024 (warm fresh, `t2`) | **19.28 s** | 2.56 s | 15.23 s | 1.09 s | 14,883 MiB |
| `v0.2` BF16 + 8s `er_sde` | `t2i` 1024×1024 (warm fresh, `t1`) | **19.10 s** | 2.41 s | 14.96 s | 1.07 s | 14,851 MiB |
| `v0.2` BF16 + 8s `er_sde` | `t2i` 1024×1024 (warm fresh, `t2`) | **19.28 s** | 2.41 s | 15.34 s | 1.09 s | 14,819 MiB |
| `v0.2` BF16 + 4s `er_sde` | `t2i` 1024×1024 (warm fresh, `t2`) | **14.98 s** | 2.53 s | 10.93 s | 1.10 s | 14,819 MiB |
| `v0.1` BF16 + 8s `euler` | `i2i` 1 ref image (`e2`, ~1 MP) | **26.87 s** | **5.83 s** | **18.07 s** | 1.16 s | 17,093 MiB |

Notes on verified measurements:

- `e1` (`i2i`) peaked at **17,125 MiB** VRAM. Idle VRAM returned to ~707–741 MiB
  after each run because `--disable-smart-memory` unloads weights every prompt.
- **Bottleneck breakdown (from 8-step vs 4-step `t2i` delta):**
  - `15.23 s − 10.93 s = 4.30 s` for 4 steps → **`~1.08 s/step`** denoising.
  - Fixed overhead inside `KSampler` = **`~6.6 s` per prompt** reloading the
    14.2 GB BF16 transformer from system RAM.
  - On `i2i`, `TextEncodeQwenImage21` alone costs **5.83 s** (>2× `t2i`)
    because it encodes the reference image **twice** (positive and negative)
    even at CFG 1.0.
- `er_sde` matches `euler` speed exactly (`19.28 s` vs `19.28 s`).
- Alternating between two 14 GB BF16 UNETs (`v0.1` and `v0.2`) on a 31 GiB RAM
  node exceeded RAM pressure cache and added `~19 s` `UNETLoader` reloads
  (excluded from steady-state rows above). Keep only one BF16 UNET active.

## Untested candidates (reclaimed before completion)

- `comfyui-qwen-image-2.1-fast` (`QanimTextEncodeQwenImage21` skipping negative
  encoding at CFG 1.0, Triton ConvRot kernels, vision cache).
- ComfyUI `--enable-triton-backend` (shipped `disabled: True` by default in
  `comfy-kitchen 0.2.45`) and `--use-sage-attention`.
- PyTorch `cu130+` vs `cu128` (ComfyUI `0.50.0` warns `< 13.0` hurts SM 8.6
  performance).
- `qwen-image-2.1-omni-v0.2-INT8-ConvRot-comfy.safetensors` LoRA-key check and
  hot-in-VRAM residency without `--disable-smart-memory`.
- `NidAll/Qwen3VL-8B-Abliterated-INT8-ConvRot` vs base `Comfy-Org` encoder.
- Non-turbo quality path (`35 steps CFG 5.0` vs `25 steps CFG 4.0`).
- Visual side-by-side PNG inspection across all variants.

## Historical baseline (2026-12-05 node)

ComfyUI `0.39.0` (`b0b743566`), `step90000-BF16` + `v0.1` 8-step `euler/simple`,
28 runs (25 real work, 3 cached at ~0.0 s):

| Group | n | Min | Max | Mean | Median |
| --- | ---: | ---: | ---: | ---: | ---: |
| Image edit, 8 steps, CFG 1.0 | 23 | 25.4 s | 31.2 s | 26.7 s | 26.1 s |
| Text to image, 8 steps, 1024×1024 | 2 | 21.5 s | 29.8 s | 25.7 s | 25.7 s |
| All real work | 25 | 21.5 s | 31.2 s | 26.6 s | 26.1 s |

Previous-node figures (19 runs: cold 225.7 s, warm i2i 78.5–88.9 s) are kept in
`RUNBOOK.md` for context only.
