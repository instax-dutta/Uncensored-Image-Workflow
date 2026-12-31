# Reproducible setup

Build the verified good ComfyUI service from scratch on a fresh RTX 3090 24 GB
VM (tested on Ubuntu `24.04.4 LTS`, Python `3.12.3`, driver `595.99.02`, CUDA
`12.9`, root SSH access, and an HF token with read access). Target fresh-node
setup under 30 minutes. Every command below runs on the VM unless marked local.

## 1. SSH access

- Key must be mode 600: `chmod 600 /path/to/key`.
- Nosana nodes reject SSH `exec`, SFTP and `-L` forwarding. Use a PTY session
  with no remote command and feed stdin (copy `nossh.sh.example` to `nossh.sh`
  and set `NOSANA_SSH_HOST` / `NOSANA_SSH_KEY`).
- For long installs, downloads, or benchmarks, run inside `tmux` rather than
  feeding multi-minute commands straight over `ssh -tt` (a completed command can
  stall on the PTY prompt).

## 2. System packages

Install everything in one pass:

```bash
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip python3-dev \
  git tmux curl aria2 nginx apache2-utils build-essential libgl1 libglib2.0-0 \
  || apt-get -f install -y
```

`build-essential` is required for Triton JIT compilation. `aria2` is required
for parallel downloads in section 5.

## 3. HF token

Write the token to `/root/.cache/huggingface/token` with mode `600`. Transfer
after `stty -echo` using chunked base64 writes (never paste secrets in chat or
echo them over PTY):

```bash
mkdir -p /root/.cache/huggingface
chmod 600 /root/.cache/huggingface/token
```

Do not install `hf_xet` or probe Xet downloads; section 5 fetches directly with
`aria2c`.

## 4. ComfyUI and Python environment

Tested good stack (2026-12-30):

- ComfyUI `0.50.0` (tested at commit `b123640`)
- PyTorch `2.11.0+cu128` (see note on `cu130+` below)
- `comfy-kitchen 0.2.45`, `comfy-aimdo 0.6.2`, `triton 3.6.0`,
  `sageattention 1.0.6`

```bash
mkdir -p /workspace/ComfyUI
git clone --depth 50 https://github.com/Comfy-Org/ComfyUI.git /workspace/ComfyUI
# Optional pin to last verified commit:
# git -C /workspace/ComfyUI checkout b123640

python3 -m venv /workspace/venv
source /workspace/venv/bin/activate
pip install --upgrade pip wheel setuptools
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128
pip install -r /workspace/ComfyUI/requirements.txt
pip install websocket-client pillow numpy safetensors sageattention
```

Note: ComfyUI `0.50.0` logs a warning on SM 8.6 (RTX 3090) when PyTorch uses
CUDA below `13.0` (`cu128`) and recommends `cu130+`. That upgrade was **not
benchmarked** yet because the 2026-12-30 node was reclaimed; test `cu130` vs
`cu128` before adopting it.

## 5. Models (verified Omni v0.2 good config)

Download with `aria2c -j 3 -x16 -s16 -k1M -c --file-allocation=none` from the
first attempt. Do not probe Xet or single-stream HTTP first.

Core verified set (~25.9 GB total, keeps 32 GB RAM cache clean):

| Component | Repo / Path | Destination under `/workspace/ComfyUI/models/` | Exact bytes | Status |
| --- | --- | --- | ---: | --- |
| Transformer (BF16) | `chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized` → `omni_v0.2/qwen-image-2.1-omni-v0.2-BF16/diffusion_pytorch_model.safetensors` | `diffusion_models/qwen-image-2.1-omni-v0.2-BF16.safetensors` | `14230284784` | Verified |
| Turbo LoRA (8-step) | `chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized` → `omni_v0.2/chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors` | `loras/chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors` | `671150696` | Verified |
| Text encoder (base) | `Comfy-Org/Qwen-Image-2.1` → `text_encoders/qwen3vl_8b_int8_convrot.safetensors` | `text_encoders/qwen3vl_8b_int8_convrot.safetensors` | `9350798360` | Verified |
| VAE | `Comfy-Org/Qwen-Image-2.1` → `vae/qwen_image_2.1_vae_bf16.safetensors` | `vae/qwen_image_2.1_vae_bf16.safetensors` | `675509688` | Verified |

Optional candidate files (exact byte sizes verified on download; **inference
A/B not completed** before VM reclamation):

| Component | Repo / Path | Destination under `/workspace/ComfyUI/models/` | Exact bytes | Status |
| --- | --- | --- | ---: | --- |
| Transformer (INT8-ConvRot) | `chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized` → `omni_v0.2/qwen-image-2.1-omni-v0.2-INT8-ConvRot-comfy.safetensors` | `diffusion_models/qwen-image-2.1-omni-v0.2-INT8-ConvRot-comfy.safetensors` | `7256791144` | Untested |
| Turbo LoRA (4-step) | `chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized` → `omni_v0.2/chatrlabs-omni-turbo-v0.2-4step-fp32.safetensors` | `loras/chatrlabs-omni-turbo-v0.2-4step-fp32.safetensors` | `671150696` | Speed verified (`14.98 s` t2i); visual A/B pending |
| Text encoder (abliterated) | `NidAll/Qwen3VL-8B-Abliterated-INT8-ConvRot` → `qwen3vl_8b_abliterated_int8_convrot.safetensors` | `text_encoders/qwen3vl_8b_abliterated_int8_convrot.safetensors` | `9350798360` | Untested |

Superseded baseline (do **not** load alongside `v0.2` BF16 on 32 GB RAM —
alternating two 14 GB UNETs adds `~19 s` reloads):

- `chatrlabs_qwen_image21_step90000_bf16.safetensors` (`14230284680` B)
- `chatrlabs-omni-turbo-8step-fp32.safetensors` (`671148320` B)

Parallel download command:

```bash
TOKEN="$(cat /root/.cache/huggingface/token)"
mkdir -p /workspace/ComfyUI/models/{diffusion_models,text_encoders,vae,loras} /workspace/ComfyUI/input /workspace/bench
cat > /workspace/bench/urls.txt <<EOF
https://huggingface.co/chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized/resolve/main/omni_v0.2/qwen-image-2.1-omni-v0.2-BF16/diffusion_pytorch_model.safetensors
  dir=/workspace/ComfyUI/models/diffusion_models
  out=qwen-image-2.1-omni-v0.2-BF16.safetensors
  header=Authorization: Bearer ${TOKEN}

https://huggingface.co/chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized/resolve/main/omni_v0.2/chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors
  dir=/workspace/ComfyUI/models/loras
  out=chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors
  header=Authorization: Bearer ${TOKEN}

https://huggingface.co/Comfy-Org/Qwen-Image-2.1/resolve/main/text_encoders/qwen3vl_8b_int8_convrot.safetensors
  dir=/workspace/ComfyUI/models/text_encoders
  out=qwen3vl_8b_int8_convrot.safetensors
  header=Authorization: Bearer ${TOKEN}

https://huggingface.co/Comfy-Org/Qwen-Image-2.1/resolve/main/vae/qwen_image_2.1_vae_bf16.safetensors
  dir=/workspace/ComfyUI/models/vae
  out=qwen_image_2.1_vae_bf16.safetensors
  header=Authorization: Bearer ${TOKEN}
EOF
chmod 600 /workspace/bench/urls.txt
curl -sSL -H "Authorization: Bearer ${TOKEN}" \
  -o /workspace/ComfyUI/input/woman.png \
  "https://huggingface.co/chatrlabs/Qwen-Image-2.1-Uncensored-Omni-Quantized/resolve/main/omni_v0.2/ComfyUI_workflows/woman.png"
aria2c -i /workspace/bench/urls.txt -j 3 -x16 -s16 -k1M -c --file-allocation=none
stat -c "%s %n" /workspace/ComfyUI/models/*/*.safetensors
```

## 6. Workflows

Use the wiring contract in `WORKFLOWS.md`:

- `UNETLoader`: `qwen-image-2.1-omni-v0.2-BF16.safetensors`
- `CLIPLoader`: `qwen3vl_8b_int8_convrot.safetensors`, `type=qwen_image`,
  `device=default` (GPU)
- `VAELoader`: `qwen_image_2.1_vae_bf16.safetensors`
- `LoraLoaderModelOnly`: `chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors`,
  strength `1.0` (**required** — upstream `omni-v0.2-{4,8}step-t2i.json` omits
  it)
- `QwenImage21Cache`: `auto` / `default`
- `ModelSamplingFlux`: `max_shift=0.6935483870967742`, `base_shift=0.5`
- `KSampler`: `8` steps, `CFG 1.0`, `er_sde`, `simple` (matches `euler` speed)
- API graphs on ComfyUI `0.50.0`: pass reference images under `"images.image_1"`
  (Autogrow dict), not `"images"`.

## 7. ComfyUI launch (verified safe config)

Bind to `127.0.0.1` so ComfyUI is never exposed without nginx basic auth:

```bash
tmux new-session -d -s comfy 'source /workspace/venv/bin/activate && cd /workspace/ComfyUI && while true; do echo "START $(date)" >> /workspace/comfy_supervisor.log; python main.py --listen 127.0.0.1 --port 8188 --disable-dynamic-vram --disable-async-offload --disable-pinned-memory --disable-smart-memory >> /workspace/comfy.log 2>&1; echo "EXIT=$? $(date)" >> /workspace/comfy_supervisor.log; sleep 5; done'
```

Why each flag:

- `--listen 127.0.0.1`: only nginx on `:8189` should reach ComfyUI.
- `--disable-dynamic-vram`: avoids `comfy_aimdo` startup crashes seen on older
  builds (re-test only on a stress run before removing on `0.50.0`).
- `--disable-async-offload --disable-pinned-memory`: avoids buggy async offload
  paths.
- `--disable-smart-memory`: forces full offload because BF16 transformer
  (`14.23 GB`) + INT8 encoder (`9.35 GB`) + VAE (`0.68 GB`) = `24.26 GB` exceeds
  usable 3090 VRAM (`~23.6 GB`).

### Unverified speedups to test on the next node

Not benchmarked yet on Omni (2026-12-30 node was reclaimed mid-matrix):

- `https://huggingface.co/iamasifnawaz/comfyui-qwen-image-2.1-fast` — swap
  `TextEncodeQwenImage21` → `QanimTextEncodeQwenImage21` on CFG 1.0 graphs to
  skip encoding the negative prompt (and reference images) a second time, plus
  Triton bucket autotuning and `QWEN21_FAST_ROTQUANT=1` /
  `QWEN21_FAST_VISION_CACHE=8`.
- `--enable-triton-backend` (`comfy-kitchen 0.2.45` ships Triton backend
  `disabled: True` by default).
- `--use-sage-attention` (`sageattention 1.0.6` installs cleanly).
- `qwen-image-2.1-omni-v0.2-INT8-ConvRot-comfy.safetensors` (`7.26 GB`) hot in
  VRAM without `--disable-smart-memory` — check loader logs for skipped split
  LoRA keys on fused MLP layers before trusting Turbo LoRA with it.

## 8. Authenticated public access

```bash
htpasswd -cb /etc/nginx/.htpasswd comfy "$(openssl rand -hex 12)"
rm -f /etc/nginx/sites-enabled/default
cp templates/comfy.nginx.conf /etc/nginx/conf.d/comfy.conf
nginx -t && nginx -s reload
```

`templates/comfy.nginx.conf` listens on `8189` with `auth_basic`, proxies to
`http://127.0.0.1:8188`, sets literal `$http_upgrade` / `$host` WebSocket
headers, `client_max_body_size 50m`, and `600s` timeouts.

Expose `:8189` via opentunnel.xyz keeping XDG paths under `/workspace` so the
hostname stays stable across restarts:

```bash
curl -fsSL https://opentunnel.xyz/install | sh
mkdir -p /workspace/.opentunnel/{data,config,state}
export PATH=/root/.local/bin:$PATH
export XDG_DATA_HOME=/workspace/.opentunnel/data XDG_CONFIG_HOME=/workspace/.opentunnel/config XDG_STATE_HOME=/workspace/.opentunnel/state
opentunnel route add 8189 --name comfy
```

## 9. Validate

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8188/api/system_stats
curl -s -u comfy:PASSWORD -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8189/api/system_stats
curl -s -u comfy:PASSWORD -o /dev/null -w '%{http_code}\n' https://<tunnel-url>/api/system_stats
python3 -c 'import json,urllib.request; d=json.load(urllib.request.urlopen("http://127.0.0.1:8188/api/object_info/CLIPLoader")); print(d["CLIPLoader"]["input"]["required"]["clip_name"][0])'
```

Confirm all return `200` and list `qwen3vl_8b_int8_convrot.safetensors`. Then
run one 8-step `er_sde/simple` CFG 1.0 `t2i` and one `i2i` smoke test (varying
seeds to bypass prompt cache).

## 10. Throughput baseline

See `THROUGHPUT.md` for full verified per-stage numbers from the 2026-12-30 RTX
3090 node (`19.10–19.28 s` warm `t2i`, `12.38 s` TE-cached `t2i`, `26.87 s`
warm `i2i`).

## 11. Adapting to another GPU

Budget VRAM as `transformer + encoder + VAE + 2-3 GB overhead`. On Ampere
GPUs (RTX 3090, SM 8.6), prefer **INT8-ConvRot** over FP8 because SM 8.6 has no
native FP8 Tensor Cores.

- **48 GB+**: BF16 transformer + BF16 encoder fit; test without
  `--disable-smart-memory`.
- **32 GB**: BF16 transformer + INT8 encoder; test without
  `--disable-smart-memory` first.
- **24 GB**: verified good config — `omni-v0.2-BF16` + `qwen3vl_8b_int8_convrot`
  on GPU with `--disable-smart-memory` (or test `INT8-ConvRot` transformer
  `7.26 GB` to keep both resident in `~17.2 GB`).
- **16 GB**: `INT8-ConvRot` transformer + `INT8-ConvRot` encoder; fall back to
  encoder `device=cpu` only if VRAM overcommits.
- **8–12 GB**: Q4/Q5 GGUF plus CPU encoder (requires ComfyUI-GGUF and dynamic
  VRAM testing).
