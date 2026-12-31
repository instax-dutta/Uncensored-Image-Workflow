# Architecture

## Host (latest verified allocation: 2026-12-30, reclaimed)

- Nosana Kubernetes RTX 3090 node, Ubuntu `24.04.4 LTS` (ephemeral container
  hostname `<container-id>`).
- RTX 3090 24 GB (`24576 MiB` total, `23821 MiB` free), driver `595.99.02`,
  CUDA `12.9`, AMD Ryzen 5 5600 (12 threads), 31 GiB RAM, 8 GiB swap.
- SSH: PTY session only via `socat - PROXY:node.k8s.prd.nos.ci:%h:%p,proxyport=5002`.
  Nosana nodes are ephemeral; update `nossh.sh` and `README.md` on each new
  allocation.

## Access path

```
browser --> https://comfy.<tunnel-id>.opentunnel.xyz
        --> nginx :8189 (HTTP basic auth, WebSocket proxy)
        --> ComfyUI :8188 on 127.0.0.1
```

SSH `-L` forwarding and SFTP are rejected by node policy. `opentunnel.xyz`
carries raw TCP with identity persisted in `/workspace/.opentunnel/`, and nginx
enforces HTTP basic auth (`client_max_body_size 50m`).

## Credentials

- ComfyUI UI basic auth: user `comfy`, password on VM at
  `/workspace/ui_password.txt`, htpasswd at `/etc/nginx/.htpasswd`.
- HF token: on VM at `/root/.cache/huggingface/token` (mode `600`). Never paste
  tokens or passwords into chat or docs.

## Services on the VM

| Service | Location | Purpose |
| --- | --- | --- |
| ComfyUI | `/workspace/ComfyUI`, venv `/workspace/venv`, tmux `comfy` | Web UI + HTTP API on `127.0.0.1:8188` |
| Supervisor | same tmux `comfy` loop | Auto-restarts ComfyUI after crash; logs to `/workspace/comfy_supervisor.log` |
| nginx | `/etc/nginx/conf.d/comfy.conf`, port `8189` | Basic auth + WebSocket proxy (`50m` uploads) |
| opentunnel | `/root/.local/bin/opentunnel serve`, identity `/workspace/.opentunnel/` | Stable tunnel `comfy.<id>.opentunnel.xyz` → `:8189` |

Verified runtime stack (2026-12-30):

- ComfyUI `0.50.0` (`b123640`), PyTorch `2.11.0+cu128`, `comfy-kitchen 0.2.45`,
  `comfy-aimdo 0.6.2`, `triton 3.6.0`, `sageattention 1.0.6`.
- ComfyUI arguments:

```
--listen 127.0.0.1 --port 8188
--disable-dynamic-vram
--disable-async-offload
--disable-pinned-memory
--disable-smart-memory
```

`--disable-smart-memory` forces full offload so the BF16 transformer (`14.23 GB`)
and INT8 encoder (`9.35 GB`) never overcommit 3090 VRAM (`~23.6 GB` usable).
`--listen 127.0.0.1` keeps unauthenticated `:8188` off container interfaces.

## Models

Under `/workspace/ComfyUI/models/`:

| Component | File | Exact bytes | Status |
| --- | --- | ---: | --- |
| Transformer (BF16) | `diffusion_models/qwen-image-2.1-omni-v0.2-BF16.safetensors` | `14230284784` | Verified primary |
| Text encoder (base) | `text_encoders/qwen3vl_8b_int8_convrot.safetensors` | `9350798360` | Verified base |
| VAE | `vae/qwen_image_2.1_vae_bf16.safetensors` | `675509688` | Verified |
| Turbo LoRA (8-step) | `loras/chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors` | `671150696` | Verified primary |

Optional candidate swaps downloaded and size-verified, **not yet A/B tested**:

- `diffusion_models/qwen-image-2.1-omni-v0.2-INT8-ConvRot-comfy.safetensors`
  (`7256791144` B) — fits resident with encoder + VAE (`~17.2 GB`), needs fused
  MLP LoRA-key check.
- `loras/chatrlabs-omni-turbo-v0.2-4step-fp32.safetensors` (`671150696` B) —
  speed measured (`14.98 s` t2i), visual A/B pending.
- `text_encoders/qwen3vl_8b_abliterated_int8_convrot.safetensors` (`9350798360` B,
  `NidAll/Qwen3VL-8B-Abliterated-INT8-ConvRot`) — exact-size drop-in for base
  encoder, removes refusal directions from text encoder.

Transformer and Turbo LoRA are from `chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized`.
Base text encoder and VAE are from `Comfy-Org/Qwen-Image-2.1`.

## Workflows & generation settings

Stored on VM at `/workspace/ComfyUI/user/default/workflows/`. See `WORKFLOWS.md`.

- Fast/primary path: `v0.2` 8-step Turbo LoRA strength `1.0`, `8` steps, CFG
  `1.0`, `er_sde`/`simple` (same speed as `euler`/`simple`), KV cache
  `auto`/`default`, `ModelSamplingFlux` `0.6935483870967742` / `0.5`.
- Quality path (unmeasured on 2026-12-30 node): no Turbo LoRA, `35` steps, CFG
  `5.0`, `er_sde`/`simple`, negative prompt `" "`.
- Model license: Qwen Research License, non-commercial research/evaluation only.

Measured timings and bottlenecks: `THROUGHPUT.md`. Pipeline detail:
`GENERATION-FLOW.md`.
