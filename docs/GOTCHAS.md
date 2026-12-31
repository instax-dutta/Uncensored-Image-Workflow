# Gotchas and fixes

## Remote access

- **SSH key rejected:** key file was mode 0644. Fix: `chmod 600` on the key.
- **SSH command had a literal placeholder:** `-i PATH_TO_PRIVATE_KEY`. Fix: use
  the real key path, quoted because it contains a space.
- **SSH exec rejected:** `exec request failed on channel 0`. The node only allows
  session channels. Fix: `ssh -tt` with no remote command, feed commands via
  stdin. Wrapper: `nossh.sh`.
- **SFTP/scp rejected:** `subsystem request failed on channel 0`. Fix: fetch
  generated files over ComfyUI's `/view` HTTP endpoint through the tunnel.
- **Local `-L` forwarding blocked:** `administratively prohibited: only sessions
  are allowed`. The local listen socket exists but connections reset. Fix:
  outbound Cloudflare Quick Tunnel from the VM.
- **Background SSH tunnel with `-f` dies:** socat's stdin closes and the proxy
  exits. Fix: not needed; keep the outbound tunnel in tmux on the VM.
- **`localhost.run` gave a TUI, no URL.** Fix: use cloudflared.
- **Cloudflare 429 on first quick-tunnel request:** transient. Fix: retry; it
  succeeded on the second attempt.

## VM bootstrap

- **Bare image:** no git, curl, wget, tmux, huggingface_hub, diffusers,
  transformers or safetensors. Fix: apt-install `git tmux curl build-essential
  nginx apache2-utils`, pip-install ComfyUI requirements (plus
  `websocket-client pillow numpy safetensors sageattention`).
- **Triton startup failure:** `Failed to find C compiler`. Fix: install
  `build-essential`.
- **Xet download looked stuck:** `du` reported only 576 KB while the
  `.incomplete` blob was growing. Fix: trust the blob size and the Xet log under
  `/root/.cache/huggingface/xet/logs/`.
- **Secret copy over PTY can echo the token:** sending multiple lines at once
  can echo a secret before `stty -echo` takes effect, and `cat` can swallow
  follow-up commands. Fix: disable echo first, then write the base64-encoded
  secret in chunks (avoid pasting tokens into chat or transcripts).
- **`hf_hub_download` failed on small JSON files:** `TypeError: process() takes no
  keyword arguments` in `httpx2` decompression. Large safetensors via Xet are
  unaffected. Fix: fetch small files with stdlib `urllib.request` or `curl` instead.
- **Slow model downloads on a new node:** Xet stalled at ~33 KB/s (adaptive
  controller dropped to 1 connection, "connection struggling"); plain
  single-stream CDN was ~2.5 MB/s, about 2.5 hours for the transformer.
  `HF_HUB_ENABLE_HF_TRANSFER` is deprecated and ignored. Fix: `apt-get install
  aria2` and fetch each `resolve` URL with `aria2c -x16 -s16 -k1M -c`; measured
  17-37 MB/s (transformer 13.5 min). Do not assume the previous node's speed.
- **`nginx -t` fails:** `socket() [::]:80 failed (97: Unknown error)` because the
  packaged default site binds port 80. Fix: `rm -f /etc/nginx/sites-enabled/default`
  before starting nginx; only the 8189 server is needed.
- **`413 - Request Entity Too Large` on image upload:** nginx defaults
  `client_max_body_size` to 1 MB, and reference images are larger. Fix: add
  `client_max_body_size 50m;` to the 8189 server block and reload nginx.
- **UI shows jobs queued but never completing, while `/history` shows them done:**
  the browser is not receiving WebSocket events. ComfyUI's UI depends on `/ws`
  for queue and progress updates, so a broken upgrade looks like a hung queue
  even though the backend finishes normally.
  - Symptom: Queue panel keeps the job queued; no progress bar; the image is
    absent from the node, but `GET /history` reports `success`.
  - Cause seen here: rewriting the nginx config through a shell command escaped
    the variables, leaving a literal `\$http_upgrade`. nginx then sent a bad
    `Upgrade` header, the handshake returned HTTP 400, and the UI never got
    `execution_success`.
  - Diagnose each hop. Direct 8188 and nginx 8189 should both print `101`
    (`--max-time` is needed because a successful upgrade stays open):
    ```
    curl -s -o /dev/null -w '%{http_code}\n' --max-time 5 'http://127.0.0.1:8188/ws?clientId=t'
    curl -s -o /dev/null -w '%{http_code}\n' --max-time 5 -u comfy:PASSWORD 'http://127.0.0.1:8189/ws?clientId=t'
    ```
    A `400` from 8189 while 8188 returns `101` isolates it to nginx.
  - Check the file has no escaped variables:
    ```
    grep -nE 'http_upgrade|upstream' /etc/nginx/conf.d/comfy.conf
    ```
    It must show `proxy_set_header Upgrade $http_upgrade;`, never `\$http_upgrade`.
  - Fix: write the config verbatim, then `nginx -t && nginx -s reload`. Confirm
    the public URL also upgrades: `wss://comfy.<id>.opentunnel.xyz/ws`.
  - After the fix, hard-refresh the browser tab so it opens a new WebSocket.
  - If the handshake returns `101` but frames never arrive, probe with the
    Python `websockets` package and read the first status frame. The ad hoc
    probe used here is `/workspace/ws_test.py` on the VM; it tries 8188, 8189
    and the public URL in turn.

## ComfyUI

- **Startup segfault in `comfy_aimdo.control.init`:** the native dynamic-VRAM
  offloader aborts on this image. Fix: `--disable-dynamic-vram`. Its own warning
  says the flag will be removed, and GGUF needs dynamic VRAM, so do not switch
  to GGUF without re-testing.
- **Repo workflow mismatches:** the published workflows load a BF16 text encoder
  we do not have, and the Turbo one references an unavailable DMD student LoRA.
  Fix: generated replacement workflows using INT8 ConvRot and the documented
  Turbo LoRA. See `WORKFLOWS.md`.
- **Repeated-run crash:** `corrupted size vs. prev_size while consolidating`,
  glibc abort inside `model_patcher.partially_load` during text encoding. The
  log showed `lowvram patches` climbing 5, 10, 15 per run. Root cause: ComfyUI
  kept the 14 GB transformer resident while loading the 9 GB encoder, so the
  VRAM estimate overcommitted and took the partial-load path.
- **CPU encoder workaround:** setting CLIPLoader `device=cpu` avoided the crash
  but cost 270-500 s per image. Superseded.
- **Current fix, quality-neutral:** `--disable-smart-memory` forces full offload
  instead of partial loads, so both models load completely and the encoder stays
  on GPU. Also `--disable-async-offload --disable-pinned-memory` and the
  supervisor. Verified on the previous node with 18 successful runs: cold 202-269 s, short t2i
  74-91 s, i2i/detailed prompts 122-137 s, no crash and no restart since 14:31
  UTC. Same BF16 and INT8 weights, no quality trade.
- **ComfyUI prompt cache:** identical graph and seed return from cache in ~2 s.
  Stress tests must vary the seed or they measure nothing.
- **Public URL changes on Cloudflare Quick Tunnel restart.** Replaced by
  opentunnel.xyz (identity in `/workspace/.opentunnel/`). Check status with
  `opentunnel status`.
- **ComfyUI `0.50.0` `TextEncodeQwenImage21` API input:** passing
  `"images": ["7", 0]` fails with
  `RuntimeError: Boolean value of Tensor with more than one value is ambiguous`
  at `comfy_extras/nodes_qwen.py:149`. Fix: pass reference images under the
  Autogrow key `"images.image_1"` (through `"images.image_16"`).
- **Upstream `omni-v0.2` t2i workflow bug:** `omni-v0.2-8step-t2i.json` and
  `omni-v0.2-4step-t2i.json` in ChatR Labs' repo omit `LoraLoaderModelOnly`.
  Always wire `chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors` (strength
  `1.0`) explicitly before `QwenImage21Cache`.
- **Fused MLP LoRA bypass warning on quantized transformers:** ChatR Labs'
  `omni_v0.2` README warns native `INT8-ConvRot`, `FP8`, and `NVFP4` builds use
  fused MLP layers, so some ComfyUI versions skip split LoRA targets in bypass
  mode. Check the loader log before trusting Turbo LoRA on those files.
- **ComfyUI `0.50.0` defaults & warnings on RTX 3090:** `comfy-kitchen 0.2.45`
  ships the Triton backend with `available: True, disabled: True` by default
  (pass `--enable-triton-backend` to test). Startup also warns that PyTorch
  below CUDA `13.0` (`cu128`) hurts SM 8.6 performance and recommends `cu130+`.
- **31 GiB RAM cache thrash with two BF16 UNETs:** alternating between `v0.1`
  and `v0.2` BF16 transformers (`14.23 GB` each) plus encoders (`9.35 GB` each)
  exceeds system RAM cache and triggers `~19 s` `UNETLoader` reloads per swap.
  Keep only one BF16 UNET active.
- **`apt-get` over `ssh -tt` can hang at the PTY prompt after finishing:** run
  long installs, downloads, and benchmarks inside `tmux` sessions on the VM.
- **Restart takes 10–90 s:** ComfyUI `0.50.0` started in ~10 s on Ubuntu
  `24.04.4`, though older nodes took 60–90 s. Poll `/api/system_stats` before
  assuming readiness.

## Content and license

- The model is the uncensored Omni build: no built-in prompt filter or output
  safety checker. "Uncensored" is a property of the checkpoint, not a guarantee
  of output.
- The license is Qwen Research License, non-commercial research/evaluation only.
