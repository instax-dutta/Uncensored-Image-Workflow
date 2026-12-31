# Uncensored-Image-Workflow

Universal, reproducible reference repo for deploying, benchmarking, and
improving **uncensored text-to-image and image-editing workflows** across
multiple GPUs and models (ComfyUI-based). Tracks verified hardware/model
profiles, per-stage throughput baselines, gotchas, templates, and benchmark
scripts so new GPUs, checkpoints, and optimizations can be compared cleanly.

> No secrets, tokens, private keys, or live node endpoints are stored in this
> repository.

## Verified Profile: RTX 3090 + Qwen-Image-2.1 Omni v0.2 (2026-12-30)

- **Target hardware:** NVIDIA RTX 3090 24 GB (Ampere SM 8.6), 31 GiB RAM,
  Ubuntu `24.04.4 LTS`, Python `3.12.3`, driver `595.99.02`.
- **Stack:** ComfyUI `0.50.0` (`b123640`), PyTorch `2.11.0+cu128`,
  `comfy-kitchen 0.2.45`, `comfy-aimdo 0.6.2`, `triton 3.6.0`,
  `sageattention 1.0.6`.
- **Runtime flags:**
  ```
  --listen 127.0.0.1 --port 8188
  --disable-dynamic-vram --disable-async-offload
  --disable-pinned-memory --disable-smart-memory
  ```
- **Primary models (Omni v0.2):**
  | Component | File | Repo | Size |
  | --- | --- | --- | ---: |
  | Transformer (BF16) | `qwen-image-2.1-omni-v0.2-BF16.safetensors` | [`chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized`](https://huggingface.co/chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized) | 14.23 GB |
  | Turbo LoRA (8-step) | `chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors` | [`chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized`](https://huggingface.co/chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized) | 671 MB |
  | Text encoder (INT8-ConvRot) | `qwen3vl_8b_int8_convrot.safetensors` | [`Comfy-Org/Qwen-Image-2.1`](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) | 9.35 GB |
  | VAE (BF16) | `qwen_image_2.1_vae_bf16.safetensors` | [`Comfy-Org/Qwen-Image-2.1`](https://huggingface.co/Comfy-Org/Qwen-Image-2.1) | 676 MB |
- **Sampler:** `8` steps, CFG `1.0`, `er_sde` / `simple` (same speed as
  `euler` / `simple`).
- **Access:** nginx basic auth on `:8189` (`templates/comfy.nginx.conf`)
  proxying ComfyUI on `127.0.0.1:8188`, exposed via `opentunnel.xyz`.

## Measured Throughput (warm, RTX 3090)

Full per-stage breakdown in [docs/THROUGHPUT.md](docs/THROUGHPUT.md):

| Mode | Config | Wall | `TextEncode` | `KSampler` | `VAEDecode` | Peak VRAM |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `t2i` 1024×1024 (fresh prompt) | `v0.2` BF16 + 8s `er_sde` | **19.10–19.28 s** | 2.41 s | 14.96–15.34 s | 1.07–1.09 s | 14.8 GiB |
| `t2i` 1024×1024 (TE cached) | `v0.1` BF16 + 8s `euler` | **12.38 s** | cached | 10.80 s | 1.11 s | 14.9 GiB |
| `t2i` 1024×1024 (fresh prompt) | `v0.2` BF16 + 4s `er_sde` | **14.98 s** | 2.53 s | 10.93 s | 1.10 s | 14.8 GiB |
| `i2i` ~1 MP (1 ref image) | `v0.1` BF16 + 8s `euler` | **26.87 s** | **5.83 s** | 18.07 s | 1.16 s | 17.1 GiB |

Key finding from 8-step vs 4-step delta: **`~1.08 s/step`** of denoising plus
**`~6.6 s`** fixed overhead per prompt reloading the 14.2 GB BF16 transformer
from RAM. On `i2i`, stock `TextEncodeQwenImage21` encodes the reference image
**twice** (positive + negative) even at CFG `1.0`.

## Quick Start

1. Follow [docs/SETUP.md](docs/SETUP.md) (one-pass apt/pip + parallel
   `aria2c -j 3 -x16 -s16`, target `< 30 min`).
2. Copy `nossh.sh.example` → `nossh.sh` (gitignored) if using an ephemeral
   Nosana node.
3. Install `templates/comfy.nginx.conf` to `/etc/nginx/conf.d/comfy.conf`.
4. Benchmark future model/config swaps with `scripts/bench_qwen21.py` and
   `scripts/compare_outputs.py`.

## Repository Layout

```
.
├── AGENTS.md                   # DOX repo rules and index
├── CHANGELOG.md                # Dated config/model upgrades and baselines
├── README.md                   # Overview and verified good config
├── nossh.sh.example            # Env-driven PTY SSH wrapper template
├── templates/
│   ├── AGENTS.md               # Template contracts and verification
│   └── comfy.nginx.conf        # Authenticated WebSocket reverse proxy
├── scripts/
│   ├── AGENTS.md               # Tooling contracts and verification
│   ├── bench_qwen21.py         # Per-stage WebSocket + VRAM benchmark harness
│   ├── compare_outputs.py      # MAE/PSNR delta + side-by-side contact sheets
│   └── vm_exec.py              # Env-driven chunked PTY SSH helper
├── docs/
│   ├── AGENTS.md               # Documentation contracts and verification
│   ├── SETUP.md                # Fresh-VM build & multi-GPU adaptation guide
│   ├── ARCHITECTURE.md         # Host, access path, services, model inventory
│   ├── GENERATION-FLOW.md      # Pipeline & VRAM offload choreography
│   ├── WORKFLOWS.md            # Wiring contract & ComfyUI 0.50.0 notes
│   ├── THROUGHPUT.md           # Verified baselines & untested queue
│   ├── GOTCHAS.md              # Failure modes & verified fixes
│   └── RUNBOOK.md              # Health checks, restart, crash diagnosis
├── test_output.png             # Historical t2i smoke output (blue mug)
└── edit_test_output.png        # Historical i2i smoke output
```

## Untested Queue (Next Benchmarks)

- [`comfyui-qwen-image-2.1-fast`](https://huggingface.co/iamasifnawaz/comfyui-qwen-image-2.1-fast)
  (`QanimTextEncodeQwenImage21` skipping redundant negative encode on CFG 1.0,
  Triton ConvRot kernels, vision cache)
- `--enable-triton-backend` (shipped `disabled: True` in `comfy-kitchen 0.2.45`)
  and `--use-sage-attention`
- PyTorch `cu130+` vs `cu128` (ComfyUI `0.50.0` warns `< 13.0` hurts SM 8.6)
- `qwen-image-2.1-omni-v0.2-INT8-ConvRot-comfy.safetensors` (`7.26 GB`) hot in
  VRAM (check loader log for fused-MLP LoRA bypass before trusting)
- [`NidAll/Qwen3VL-8B-Abliterated-INT8-ConvRot`](https://huggingface.co/NidAll/Qwen3VL-8B-Abliterated-INT8-ConvRot)
  vs base `Comfy-Org` text encoder (refusal + prompt-nuance A/B)
- Visual A/B inspection of `v0.2` 4-step vs 8-step and `35-step CFG 5.0` vs
  `25-step CFG 4.0`

## Caveats

- **Model license:** Qwen-Image-2.1 and derivatives are under the Qwen Research
  License (non-commercial research/evaluation only).
- **Security:** Never commit HF tokens, SSH keys, node hostnames, tunnel IDs,
  or UI passwords. Rotate any credential immediately if echoed in logs.
