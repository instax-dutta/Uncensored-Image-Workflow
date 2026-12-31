# Workflows

## Loading a workflow

In the hosted UI, open the Workflows panel (left sidebar) and select one of:

| Workflow | Use |
| --- | --- |
| `OMNI_Image_Edit_Turbo_8step` | Upload an image, enter an edit prompt, get an edited image |
| `OMNI_Turbo_8step` | Text to image, fast/primary |
| `OMNI_Quality_35step` | Text to image, non-turbo quality path (unmeasured on 2026-12-30 node) |
| `Qwen-Image-2.1-Uncensored-Omni-*` | Original repo reference workflows |

## Verified wiring contract (Omni v0.2)

All OMNI workflows use:

- `UNETLoader`: `qwen-image-2.1-omni-v0.2-BF16.safetensors`
- `CLIPLoader`: `qwen3vl_8b_int8_convrot.safetensors`, `type=qwen_image`,
  `device=default` (GPU)
- `VAELoader`: `qwen_image_2.1_vae_bf16.safetensors`
- `LoraLoaderModelOnly` (Turbo path):
  `chatrlabs-omni-turbo-v0.2-8step-fp32.safetensors`, strength `1.0`
- `QwenImage21Cache`: `auto` / `default`
- `ModelSamplingFlux`: `max_shift=0.6935483870967742`, `base_shift=0.5`
- `KSampler` (Turbo): `8` steps, CFG `1.0`, `er_sde` / `simple` (`er_sde`
  matches `euler` speed: `19.28 s` vs `19.28 s` on `t2i` BF16)
- `KSampler` (Quality): `35` steps, CFG `5.0`, `er_sde` / `simple`, no Turbo
  LoRA, negative prompt `" "`

Important notes:

- ChatR Labs' upstream `BENCHMARK.md` reports the 8-step Turbo LoRA **beats**
  35-step CFG 5.0 on identity kept (`72.1` vs `55.8`, `+16.3*`), edit score
  (`81.6` vs `78.9`, `+2.7*`), and anatomy (`72.9` vs `69.4`, `+3.5*`), with
  similar prompt adherence (`89.1` vs `89.7`). Watch for slightly over-sharpened
  or speckled skin on some adult renders.
- Do **not** blindly import ChatR Labs' upstream `omni-v0.2-8step-t2i.json` or
  `omni-v0.2-4step-t2i.json` — both omit the `LoraLoaderModelOnly` node. Verify
  the LoRA node is wired into `QwenImage21Cache` → `ModelSamplingFlux` →
  `KSampler`.
- On **ComfyUI `0.50.0` API graphs**, `TextEncodeQwenImage21` takes reference
  images under the Autogrow key `"images.image_1"` (not `"images"`), and its
  outputs are `(positive, negative, latent)`. Passing `"images"` as a tensor
  crashes with `Boolean value of Tensor with more than one value is ambiguous`.
- Keep `CLIPLoader` `device=default` while running with
  `--disable-smart-memory`.

## Image editing

1. Load `OMNI_Image_Edit_Turbo_8step`.
2. In node **1. UPLOAD YOUR IMAGE**, upload a reference image (`woman.png` is
   preloaded in `/workspace/ComfyUI/input/`).
3. In node **2. EDIT PROMPT**, describe the change.
4. Click **Queue Prompt**.
5. Output appears in the `SaveImage` node and under
   `/workspace/ComfyUI/output/omni_edit/`.

The graph feeds the reference image through `TextEncodeQwenImage21` at
resolution `1024` (~1 MP preserving aspect ratio).

## Optional future swaps (not yet A/B verified)

- `QanimTextEncodeQwenImage21` from `comfyui-qwen-image-2.1-fast` for CFG 1.0
  workflows (drop-in replacement with identical `images.image_1` input and
  output order; skips the redundant negative Qwen3-VL pass including reference
  images).
- `qwen3vl_8b_abliterated_int8_convrot.safetensors` (`NidAll`) for end-to-end
  uncensored prompt encoding (exact same byte size as base encoder).
- `chatrlabs-omni-turbo-v0.2-4step-fp32.safetensors` at `4` steps (`14.98 s`
  warm `t2i` on BF16; visual A/B pending).

## Verification evidence

- `test_output.png` and `edit_test_output.png` at repo root: historical smoke
  outputs from the earlier `v0.1` setup.
- Latest verified throughput and per-stage breakdown (2026-12-30, ComfyUI
  `0.50.0`, `v0.1` + `v0.2` BF16): `THROUGHPUT.md`.
