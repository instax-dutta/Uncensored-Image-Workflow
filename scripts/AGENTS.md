# scripts

## Purpose

Reusable Python automation for benchmarking ComfyUI image-generation configs,
comparing output quality across models/quantizations/GPUs, and running chunked
PTY SSH commands on ephemeral GPU nodes.

## Ownership

All executable/helper Python scripts under `scripts/`:

- `bench_qwen21.py` - per-stage WebSocket execution timing and `nvidia-smi`
  peak-VRAM harness using ComfyUI `/api/*` routes.
- `compare_outputs.py` - pixel MAE/PSNR delta calculator and side-by-side
  contact-sheet generator against a baseline run label.
- `vm_exec.py` - env-driven chunked PTY SSH runner for ephemeral nodes
  requiring session-only channels (`MAX_CANON`-safe base64 upload).

## Local Contracts

- Never hardcode hostnames, tunnel URLs, local key paths, tokens, or passwords.
  Read connection settings from environment variables (`NOSANA_SSH_HOST`,
  `NOSANA_SSH_KEY`, optional `NOSANA_PROXY_HOST` / `NOSANA_PROXY_PORT`).
- Prefer ComfyUI `/api/*` endpoints (`/api/object_info`, `/api/history/{id}`,
  `/api/system_stats`) rather than deprecated unprefixed routes.
- Pass reference images for `TextEncodeQwenImage21` under the Autogrow key
  `"images.image_1"` (ComfyUI `0.50.0+`).
- Vary seeds across stress runs so ComfyUI prompt caching does not skew
  timings.
- Keep scripts GPU- and model-agnostic where practical; when adding a new model
  family, add a sibling script or CLI flags instead of breaking existing
  baselines.

## Work Guidance

- Output structured JSONL for benchmark results and exclude `warmup`/`stress`
  rows when computing quality deltas.
- Redact any secrets passed to `ssh_run(..., redact=[...])`.

## Verification

- `python3 -m py_compile scripts/bench_qwen21.py scripts/compare_outputs.py scripts/vm_exec.py`
  succeeds with no errors.
- No hardcoded secrets, node hostnames, or personal filesystem paths appear in
  `scripts/`.

## Child DOX Index

No child DOX files.
