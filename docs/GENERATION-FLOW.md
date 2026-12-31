# Generation flow

What happens inside a generation, from Queue Prompt to a PNG on disk. Wiring
contract and node names are in `WORKFLOWS.md`; host and ports are in
`ARCHITECTURE.md`.

## Transport

```
Browser -> https://comfy.<tunnel-id>.opentunnel.xyz -> nginx :8189 (basic auth, WebSocket)
        -> ComfyUI :8188 on 127.0.0.1 -> RTX 3090 24 GB
```

ComfyUI runs under a tmux `comfy` supervisor. A crash restarts the process but
loses the queued job.

## Execution order

ComfyUI resolves the loaded workflow graph by walking links backwards from
`SaveImage`, then runs nodes in dependency order. The stages below are the same
for text-to-image and image editing until the latent is created.

## Text-to-image pipeline

```
prompt ──> Qwen3-VL 8B (INT8) ──> positive + negative embeddings
                                          │
noise latent (1024x1024x1) ───────────────┤
                                          v
                    ModelSamplingFlux: shift the timesteps
                                          │
                                          v
                    ┌── iterative denoising ──┐
                    │ transformer (BF16)      │
                    │ + Turbo LoRA fused      │
                    │ + KV cache              │
                    │ euler or er_sde / simple│
                    │ 8 steps, CFG 1.0        │
                    └─────────────────────────┘
                                          │
                                    clean latent
                                          │
                                          v
                              VAE decode ──> RGB pixels
                                          │
                                          v
                                    SaveImage PNG
```

1. **Encode text.** `CLIPLoader` loads `qwen3vl_8b_int8_convrot.safetensors`
   (9.35 GB, `type=qwen_image`, `device=default`, i.e. on the GPU).
   `TextEncodeQwenImage21` turns the prompt and the negative prompt (a single
   space) into positive and negative conditioning at resolution 1024.
2. **Create the starting latent.** `EmptyLatentImage` makes a 1024x1024x1
   tensor of noise. The blank canvas is latent space, not pixel space.
3. **Load and adapt the transformer.** `UNETLoader` loads
   `qwen-image-2.1-omni-v0.2-BF16.safetensors` (14.23 GB). On the Turbo path
   `LoraLoaderModelOnly` fuses
   `chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors` at strength 1.0. The LoRA
   is what makes 8 steps sufficient. `QwenImage21Cache` (`auto`/`default`)
   caches conditioning keys and values so they are not recomputed each step.
4. **Shift the schedule.** `ModelSamplingFlux` applies max shift
   `0.6935483870967742` and base shift `0.5` to the flow-matching timesteps.
   These are model settings, not hardware settings.
5. **Denoise.** `KSampler` runs 8 steps, CFG 1.0, `er_sde` sampler (same speed
   as `euler`), `simple` scheduler, denoise 1.0. The transformer predicts and
   removes noise until the latent is clean.
6. **Decode and save.** `VAELoader` supplies
   `qwen_image_2.1_vae_bf16.safetensors` (676 MB). `VAEDecode` maps the clean
   latent to RGB pixels and `SaveImage` writes the PNG to
   `/workspace/ComfyUI/output/omni_turbo/`.

The quality path is the same graph without the LoRA: 35 steps, CFG 5.0,
output under `/workspace/ComfyUI/output/omni_quality/`.

## Image editing pipeline

`OMNI_Image_Edit_Turbo_8step` adds a front half before the sampler:

1. `LoadImage` reads the upload, or the preloaded `woman.png`.
2. `JoinImageWithAlpha` restores the alpha channel.
3. `GetImageSize` and two `ComfyMathExpression` nodes compute output width and
   height: about 1 MP, source aspect ratio, rounded to multiples of 32, clamped
   between 0.25 and 4 times the aspect.
4. The reference image is passed to `TextEncodeQwenImage21` (API Autogrow key
   `"images.image_1"` in ComfyUI `0.50.0`) with the edit prompt and VAE. Note
   that stock `TextEncodeQwenImage21` runs a second full Qwen3-VL pass with the
   reference image for the negative prompt even at CFG `1.0` (`5.83 s` total on
   the 2026-12-30 node). `QwenImage21Cache` caches the reference latents as KV.
5. The same LoRA -> sampling -> decode -> save chain follows. Output goes to
   `/workspace/ComfyUI/output/omni_edit/`.

## Memory choreography

The 3090 has 23.6 GB usable. The transformer (14.2 GB) and encoder (9.35 GB)
leave almost no headroom, so model movement between RAM and GPU is the main
constraint:

- `--disable-smart-memory` forces full offload: each model loads completely
  onto the GPU, is used, then unloads. ComfyUI never keeps the transformer
  resident while streaming in the encoder.
- `--disable-dynamic-vram`: the `comfy_aimdo` native offloader segfaults on this
  VM image.
- `--disable-async-offload --disable-pinned-memory`: avoid the buggy async
  offload path.

Without these flags ComfyUI took its partial-load path, overcommitted VRAM and
aborted with a glibc heap error. Full offload is quality-neutral and faster
than the superseded CPU-encoder workaround.

Weights stay cached in system RAM between runs, which explains the timing
spread:

Verified 2026-12-30 timings (ComfyUI `0.50.0`, PyTorch `2.11.0+cu128`, safe
flags, see `THROUGHPUT.md` for full table):

- Cold first run: `83.81 s` (weights loaded from disk/page cache).
- Warm fresh `t2i` (`v0.2` BF16, 8s): `19.10–19.28 s` (`TextEncode` `2.41–2.56 s`,
  `KSampler` `14.96–15.34 s`, `VAEDecode` `1.07–1.09 s`).
- Same-prompt TE-cached `t2i` (`v0.1` BF16, 8s): `12.38 s`.
- Warm fresh `t2i` (`v0.2` BF16, 4s): `14.98 s` (`KSampler` `10.93 s`).
- Warm `i2i` (`v0.1` BF16, 8s, 1 ref image): `26.87 s` (`TextEncode` `5.83 s`,
  `KSampler` `18.07 s`, `VAEDecode` `1.16 s`, peak VRAM `17,093–17,125 MiB`).
- Exact split from 8s vs 4s delta: **`~1.08 s/step`** denoising plus **`~6.6 s`**
  reloading the BF16 transformer from system RAM inside `KSampler`.

Identical graph and seed hit ComfyUI's prompt cache and return in ~2 s. Stress
tests must vary the seed.

## Result retrieval

The UI shows the image in the `SaveImage` node. SFTP and `scp` are rejected on
this node, so files come back over ComfyUI's `/view` HTTP endpoint through the
tunnel, or are downloaded directly from the UI.
