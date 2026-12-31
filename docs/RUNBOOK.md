# Runbook

## Reach the VM

```bash
cp nossh.sh.example nossh.sh   # fill in NOSANA_SSH_HOST and NOSANA_SSH_KEY (gitignored)
printf 'echo health\nexit\n' | ./nossh.sh
```

Use `nossh.sh` for every remote command. Direct `ssh host 'cmd'` fails.

## Check health

From the local machine:

```
curl -s -o /dev/null -w '%{http_code}\n' --max-time 30 \
  -u comfy:PASSWORD \
  https://<tunnel-url>/api/system_stats
```

Or from the VM, inside `nossh.sh`:

```
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8188/api/system_stats
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8189/api/system_stats
tmux ls
tail -8 /workspace/comfy_supervisor.log
```

Expected: 200 for both, tmux session `comfy`, and the opentunnel service connected.

## Public URL

The URL is stable per tunnel identity: `https://comfy.<tunnel-id>.opentunnel.xyz`.
Check it with:

```
printf 'export PATH=/root/.local/bin:$PATH; export XDG_DATA_HOME=/workspace/.opentunnel/data XDG_CONFIG_HOME=/workspace/.opentunnel/config XDG_STATE_HOME=/workspace/.opentunnel/state; opentunnel status\nexit\n' | ./nossh.sh
```

Credentials are in `ARCHITECTURE.md`.

## Restart ComfyUI

The supervisor restarts it automatically. To restart manually:

```
tmux kill-session -t comfy
tmux new-session -d -s comfy 'source /workspace/venv/bin/activate && cd /workspace/ComfyUI && while true; do echo "START $(date)" >> /workspace/comfy_supervisor.log; python main.py --listen 127.0.0.1 --port 8188 --disable-dynamic-vram --disable-async-offload --disable-pinned-memory --disable-smart-memory >> /workspace/comfy.log 2>&1; echo "EXIT=$? $(date)" >> /workspace/comfy_supervisor.log; sleep 5; done'
```

Allow 10–90 s before health checks (ComfyUI `0.50.0` started in ~10 s; older
nodes took 60–90 s).

## Restart opentunnel

The identity lives in `/workspace/.opentunnel/`, so the hostname does not
change. After a reboot, or if the service is down:

```
printf 'export PATH=/root/.local/bin:$PATH; export XDG_DATA_HOME=/workspace/.opentunnel/data XDG_CONFIG_HOME=/workspace/.opentunnel/config XDG_STATE_HOME=/workspace/.opentunnel/state; opentunnel up\nexit\n' | ./nossh.sh
```

Check with `opentunnel status`; it should say `Service: connected`.

## Diagnose a crash

```
tail -40 /workspace/comfy_supervisor.log
grep -nE 'Fatal Python error|corrupted size|Traceback' /workspace/comfy.log | tail -20
```

A `START` line then `EXIT=139` means the process was killed by SIGSEGV and the
supervisor restarted it. A job queued at crash time is lost.

## Throughput and tuning

Current node measurements: `THROUGHPUT.md`. Current state is BF16 transformer,
GPU encoder, `--disable-smart-memory`. Historical figures from the previous
node, kept for context only:

- Cold start (weights from disk): 201.7 s and 269.3 s.
- Short text-to-image: 74.0-77.3 s (6 runs).
- Slightly longer prompts: 87.6-91.3 s (3 runs).
- Image-edit / detailed-prompt runs: 121.6-137.5 s (7 runs).

The diffusion loop is ~3.8 s/step; the rest is model loading from system RAM and
text encoding. Same weights, no quality trade.

What was tried, in order:

1. GPU encoder, no offload flags: ~50-70 s but crashes with a glibc heap abort
   after a few runs. Do not use.
2. CPU encoder: 270-500 s, stable. Superseded.
3. GPU encoder plus `--disable-smart-memory` and full unload: 74-91 s, stable.
   This is the current setting.

Knobs that affect speed:

- ComfyUI flags above. Removing `--disable-smart-memory` restores the crash.
- Steps and CFG: Turbo path is 8 steps / CFG 1.0; quality path is 35 / 5.0.
- Resolution: 1024x1024 baseline; i2i auto-sizes to about 1 MP.
- Prompt length: text encoding cost grows with tokens. Unmeasured on the GPU
  encoder; allow headroom for long prompts.
- Model build: BF16 is max fidelity (`14.23 GB`). On RTX 3090 (Ampere SM 8.6),
  prefer `INT8-ConvRot` (`7.26 GB`) over FP8 — SM 8.6 lacks native FP8 Tensor
  Cores. Check the loader log for skipped split LoRA keys on fused MLP layers
  before running Turbo LoRA on `INT8-ConvRot`.
- Prompt cache: identical graph and seed return from cache in ~0.0–2 s. Stress
  tests must vary the seed or they measure nothing.

ComfyUI `0.50.0` deprecates unprefixed routes; prefer `/api/system_stats`,
`/api/history?max_items=N`, and `/api/object_info`.

## Safety

- Never commit or paste HF tokens, SSH keys, node hostnames, or UI passwords.
- Rotate any token immediately if it is ever echoed in logs or transcripts.
- The public tunnel URL is protected by nginx basic auth but is still
  internet-facing.
