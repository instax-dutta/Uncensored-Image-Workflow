# Changelog

Track verified runtime upgrades, model swaps, and benchmark baselines here.

## 2026-12-30 — ComfyUI `0.50.0` + Omni `v0.2` baseline

- Upgraded stack to Ubuntu `24.04.4 LTS`, Python `3.12.3`, ComfyUI `0.50.0`
  (`b123640`), PyTorch `2.11.0+cu128`, `comfy-kitchen 0.2.45`,
  `comfy-aimdo 0.6.2`, `triton 3.6.0`, `sageattention 1.0.6`.
- Moved primary model contract to `Omni v0.2` BF16 + `v0.2` 8-step Turbo LoRA
  with `er_sde`/`simple` (same speed as `euler`/`simple`).
- Captured per-stage RTX 3090 timings (`19.10–19.28 s` warm `t2i`, `12.38 s`
  TE-cached, `14.98 s` 4-step, `26.87 s` `i2i` with `5.83 s` `TextEncode`).
- Proven bottleneck split from 8s vs 4s delta: `~1.08 s/step` denoising +
  `~6.6 s` fixed BF16 UNET RAM→GPU reload per prompt.
- Security & infra fixes: switched ComfyUI to `--listen 127.0.0.1`, added
  `templates/comfy.nginx.conf`, parallel `aria2c -j 3 -x16 -s16` download
  manifest, and promoted reusable benchmark scripts to `scripts/`.
- Documented ComfyUI `0.50.0` `images.image_1` Autogrow API fix, upstream
  `t2i` workflow missing-LoRA bug, fused-MLP LoRA bypass warning, Triton
  `disabled: True` default, and `cu130+` recommendation.
- Queued for next VM session: `comfyui-qwen-image-2.1-fast`,
  `--enable-triton-backend`, `--use-sage-attention`, `PyTorch cu130+`,
  `INT8-ConvRot` transformer hot-in-VRAM test, and `NidAll` abliterated text
  encoder A/B.

## 2026-12-05 — ComfyUI `0.39.0` + Omni `v0.1` (`step90000`) baseline

- Verified `--disable-smart-memory` full-offload fix eliminating glibc
  partial-load crash while keeping INT8 encoder on GPU.
- Switched public tunnel from Cloudflare Quick Tunnel to `opentunnel.xyz` for
  stable hostname identity.
- Measured 25 real runs (8-step `euler/simple`): `25.4–31.2 s` `i2i` (median
  `26.1 s`), `21.5–29.8 s` `t2i` (mean `25.7 s`).
