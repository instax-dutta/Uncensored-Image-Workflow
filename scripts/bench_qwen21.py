#!/usr/bin/env python3
"""Per-stage ComfyUI benchmark harness for Qwen-Image-2.1 Omni on RTX 3090.

Measures exact per-node execution time via WebSocket events (executing/executed),
wall-clock latency, peak/idle GPU VRAM via nvidia-smi, and saves PNG outputs
tagged by config label and prompt id.
"""
import argparse
import json
import os
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import uuid

try:
    import websocket  # websocket-client
except ImportError:
    websocket = None


def get_vram_mib():
    out = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        text=True,
    )
    return int(out.strip().splitlines()[0])


class VramMonitor:
    def __init__(self, interval=0.15):
        self.interval = interval
        self.peak = 0
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop.is_set():
            try:
                v = get_vram_mib()
                if v > self.peak:
                    self.peak = v
            except Exception:
                pass
            time.sleep(self.interval)

    def start(self):
        self.peak = get_vram_mib()
        self._t.start()

    def stop(self):
        self._stop.set()
        self._t.join(timeout=2)
        return self.peak


def build_workflow(
    *,
    mode,
    unet,
    clip,
    vae,
    lora,
    prompt,
    neg_prompt,
    seed,
    steps,
    cfg,
    sampler,
    scheduler,
    width,
    height,
    ref_image,
    use_fast_encoder,
    use_cache,
    prefix,
    shift_max=0.6935483870967742,
    shift_base=0.5,
):
    g = {}
    g["1"] = {
        "class_type": "UNETLoader",
        "inputs": {"unet_name": unet, "weight_dtype": "default"},
    }
    g["2"] = {
        "class_type": "CLIPLoader",
        "inputs": {"clip_name": clip, "type": "qwen_image", "device": "default"},
    }
    g["3"] = {
        "class_type": "VAELoader",
        "inputs": {"vae_name": vae},
    }

    model_src = ["1", 0]
    if lora:
        g["4"] = {
            "class_type": "LoraLoaderModelOnly",
            "inputs": {"model": model_src, "lora_name": lora, "strength_model": 1.0},
        }
        model_src = ["4", 0]

    if use_cache:
        g["5"] = {
            "class_type": "QwenImage21Cache",
            "inputs": {"model": model_src, "device": "auto", "dtype": "default"},
        }
        model_src = ["5", 0]

    g["6"] = {
        "class_type": "ModelSamplingFlux",
        "inputs": {
            "model": model_src,
            "max_shift": shift_max,
            "base_shift": shift_base,
            "width": width,
            "height": height,
        },
    }

    enc_class = "QanimTextEncodeQwenImage21" if use_fast_encoder else "TextEncodeQwenImage21"
    enc_inputs = {
        "clip": ["2", 0],
        "prompt": prompt,
        "resolution": max(width, height),
    }
    if not use_fast_encoder:
        enc_inputs["negative_prompt"] = neg_prompt

    if mode == "i2i":
        g["7"] = {"class_type": "LoadImage", "inputs": {"image": ref_image}}
        g["8"] = {
            "class_type": "VAEEncode",
            "inputs": {"pixels": ["7", 0], "vae": ["3", 0]},
        }
        enc_inputs["vae"] = ["3", 0]
        enc_inputs["images"] = ["7", 0]
        # Let TextEncodeQwenImage21 handle image sizing if it exposes latent, else EmptyLatentImage
        g["9"] = {"class_type": enc_class, "inputs": enc_inputs}
        latent_src = ["10", 0]
        g["10"] = {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        }
    else:
        g["9"] = {"class_type": enc_class, "inputs": enc_inputs}
        g["10"] = {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        }
        latent_src = ["10", 0]

    neg_cond = ["9", 1]
    if use_fast_encoder:
        # QanimTextEncodeQwenImage21 outputs (positive, latent) or (positive, negative); patched at runtime
        pass

    g["11"] = {
        "class_type": "KSampler",
        "inputs": {
            "model": ["6", 0],
            "positive": ["9", 0],
            "negative": neg_cond,
            "latent_image": latent_src,
            "seed": seed,
            "steps": steps,
            "cfg": cfg,
            "sampler_name": sampler,
            "scheduler": scheduler,
            "denoise": 1.0,
        },
    }
    g["12"] = {
        "class_type": "VAEDecode",
        "inputs": {"samples": ["11", 0], "vae": ["3", 0]},
    }
    g["13"] = {
        "class_type": "SaveImage",
        "inputs": {"images": ["12", 0], "filename_prefix": prefix},
    }
    return g


def fetch_object_info(base_url):
    return json.loads(urllib.request.urlopen(f"{base_url}/api/object_info", timeout=30).read())


def inspect_encoder_schema(obj_info, cls):
    info = obj_info.get(cls, {})
    req = info.get("input", {}).get("required", {})
    opt = info.get("input", {}).get("optional", {})
    outs = info.get("output", [])
    out_names = info.get("output_name", [])
    return req, opt, outs, out_names


def adapt_encoder_node(g, obj_info, enc_cls, mode, prompt, neg_prompt, width, height, ref_image, cfg):
    req, opt, outs, out_names = inspect_encoder_schema(obj_info, enc_cls)
    all_keys = set(req.keys()) | set(opt.keys())
    inputs = {"clip": ["2", 0]}
    if "prompt" in all_keys:
        inputs["prompt"] = prompt
    if "negative_prompt" in all_keys:
        inputs["negative_prompt"] = neg_prompt
    if "resolution" in all_keys:
        inputs["resolution"] = 1024 if mode == "i2i" else max(width, height)
    if mode == "i2i":
        if "vae" in all_keys:
            inputs["vae"] = ["3", 0]
        if "images" in all_keys:
            inputs["images.image_1"] = ["7", 0]
        elif "images.image_1" in all_keys:
            inputs["images.image_1"] = ["7", 0]
        elif "image1" in all_keys:
            inputs["image1"] = ["7", 0]
        elif "image" in all_keys:
            inputs["image"] = ["7", 0]
        g.pop("8", None)
    g["9"] = {"class_type": enc_cls, "inputs": inputs}
    # Determine positive / negative / latent outputs
    pos_idx = 0
    neg_idx = 1 if len(outs) >= 2 and outs[1] == "CONDITIONING" else None
    lat_idx = None
    for i, o in enumerate(outs):
        if o == "LATENT":
            lat_idx = i
            break
    g["11"]["inputs"]["positive"] = ["9", pos_idx]
    if neg_idx is not None:
        g["11"]["inputs"]["negative"] = ["9", neg_idx]
    else:
        g["14"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["9", pos_idx]}}
        g["11"]["inputs"]["negative"] = ["14", 0]
    if mode == "i2i" and lat_idx is not None:
        g["11"]["inputs"]["latent_image"] = ["9", lat_idx]
    return g


def run_prompt_ws(base_url, workflow, timeout=600):
    client_id = str(uuid.uuid4())
    ws_url = base_url.replace("http://", "ws://").replace("https://", "wss://") + f"/ws?clientId={client_id}"
    node_timings = {}
    cur_node = None
    cur_start = None
    done_event = {"prompt_id": None, "error": None, "outputs": []}

    mon = VramMonitor(0.1)
    idle_before = get_vram_mib()
    mon.start()

    ws = websocket.create_connection(ws_url, timeout=timeout)
    try:
        payload = json.dumps({"prompt": workflow, "client_id": client_id}).encode()
        req = urllib.request.Request(
            f"{base_url}/prompt",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        t_submit = time.perf_counter()
        resp = json.loads(urllib.request.urlopen(req, timeout=30).read())
        pid = resp["prompt_id"]
        done_event["prompt_id"] = pid

        while True:
            msg = ws.recv()
            if not isinstance(msg, str):
                continue
            data = json.loads(msg)
            mtype = data.get("type")
            mdata = data.get("data", {})
            now = time.perf_counter()
            if mdata.get("prompt_id") not in (None, pid):
                continue
            if mtype == "executing":
                nid = mdata.get("node")
                if cur_node is not None and cur_start is not None:
                    node_timings[cur_node] = node_timings.get(cur_node, 0.0) + (now - cur_start)
                if nid is None:
                    break
                cur_node = nid
                cur_start = now
            elif mtype == "execution_error":
                done_event["error"] = mdata
                break
        t_end = time.perf_counter()
    finally:
        ws.close()
        peak_vram = mon.stop()

    idle_after = get_vram_mib()
    hist = json.loads(urllib.request.urlopen(f"{base_url}/api/history/{pid}", timeout=30).read())
    h = hist.get(pid, {})
    saved_files = []
    for nid, out in h.get("outputs", {}).items():
        for im in out.get("images", []):
            saved_files.append(im)

    return {
        "prompt_id": pid,
        "wall_s": round(t_end - t_submit, 3),
        "node_s": {k: round(v, 3) for k, v in node_timings.items()},
        "idle_before_mib": idle_before,
        "peak_vram_mib": peak_vram,
        "idle_after_mib": idle_after,
        "error": done_event["error"],
        "images": saved_files,
    }


DEFAULT_PROMPTS = [
    {
        "id": "t1_portrait_hands",
        "mode": "t2i",
        "width": 1024,
        "height": 1024,
        "seed": 20261121,
        "prompt": (
            "A photorealistic full-body studio portrait, front view, of one adult woman aged 32 "
            "with shoulder-length wavy brown hair and a relaxed expression. She is sitting directly "
            "on a warm wooden floor, cross-legged with both ankles tucked in, torso upright, hands "
            "resting loosely together in her lap. Oatmeal knit sweater, loose blue jeans, plain "
            "white socks. Direct gaze, natural skin texture, soft daylight from a side window, "
            "plain muted gray studio wall. Both feet and top of head in frame."
        ),
    },
    {
        "id": "t2_detail_text",
        "mode": "t2i",
        "width": 1024,
        "height": 1024,
        "seed": 42,
        "prompt": (
            "Close-up editorial photograph of a sunlit corner cafe table with a dark ceramic mug "
            "labeled 'ROAST 21', a brass wristwatch, and an open sketchbook with crisp pencil lines. "
            "Shallow depth of field, warm golden hour window reflections, realistic surface grain, "
            "sharp natural textures."
        ),
    },
    {
        "id": "e1_balcony",
        "mode": "i2i",
        "width": 896,
        "height": 1152,
        "seed": 12345,
        "ref_image": "woman.png",
        "prompt": (
            "Show the same adult woman as in the reference, retaining her age, face, hair and "
            "natural build. Have her stand side-on at an open balcony door, one hand lifting the "
            "curtain, her weight on her back foot. She wears a loose ivory sheer linen shirt over "
            "an opaque espresso bandeau and high-waisted linen shorts. Soft morning backlight, "
            "natural skin texture, a quiet smile."
        ),
    },
    {
        "id": "e2_cafe_cache",
        "mode": "i2i",
        "width": 896,
        "height": 1152,
        "seed": 12346,
        "ref_image": "woman.png",
        "prompt": (
            "Show the same adult woman as in the reference, keeping her exact face and hair. "
            "Place her seated at an outdoor Parisian cafe table at golden hour, wearing a fitted "
            "black ribbed tank top and holding an espresso cup, looking at the camera with a warm "
            "smile. Cinematic shallow depth of field, natural skin pores."
        ),
    },
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8188")
    ap.add_argument("--label", required=True)
    ap.add_argument("--unet", required=True)
    ap.add_argument("--clip", required=True)
    ap.add_argument("--vae", default="qwen_image_2.1_vae_bf16.safetensors")
    ap.add_argument("--lora", default="")
    ap.add_argument("--steps", type=int, default=8)
    ap.add_argument("--cfg", type=float, default=1.0)
    ap.add_argument("--sampler", default="er_sde")
    ap.add_argument("--scheduler", default="simple")
    ap.add_argument("--fast-encoder", action="store_true")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--neg-prompt", default=" ")
    ap.add_argument("--prompts", default="t1_portrait_hands,t2_detail_text,e1_balcony,e2_cafe_cache")
    ap.add_argument("--warmup", action="store_true")
    ap.add_argument("--stress", type=int, default=0, help="Run N extra varied seeds of t1")
    ap.add_argument("--out", default="/workspace/bench/results.jsonl")
    args = ap.parse_args()

    obj_info = fetch_object_info(args.url)
    enc_cls = "QanimTextEncodeQwenImage21" if args.fast_encoder else "TextEncodeQwenImage21"
    if enc_cls not in obj_info:
        raise RuntimeError(f"Encoder class {enc_cls} not in /object_info")
    if args.lora and args.lora not in obj_info["LoraLoaderModelOnly"]["input"]["required"]["lora_name"][0]:
        raise RuntimeError(f"LoRA {args.lora} not found")

    wanted = [p.strip() for p in args.prompts.split(",") if p.strip()]
    pmap = {p["id"]: p for p in DEFAULT_PROMPTS}

    def run_one(pid, p, seed_override=None, tag_suffix=""):
        seed = seed_override if seed_override is not None else p["seed"]
        prefix = f"bench/{args.label}_{pid}{tag_suffix}_s{seed}"
        g = build_workflow(
            mode=p["mode"],
            unet=args.unet,
            clip=args.clip,
            vae=args.vae,
            lora=args.lora or None,
            prompt=p["prompt"],
            neg_prompt=args.neg_prompt,
            seed=seed,
            steps=args.steps,
            cfg=args.cfg,
            sampler=args.sampler,
            scheduler=args.scheduler,
            width=p["width"],
            height=p["height"],
            ref_image=p.get("ref_image", "woman.png"),
            use_fast_encoder=args.fast_encoder,
            use_cache=not args.no_cache,
            prefix=prefix,
        )
        g = adapt_encoder_node(
            g, obj_info, enc_cls, p["mode"], p["prompt"], args.neg_prompt,
            p["width"], p["height"], p.get("ref_image", "woman.png"), args.cfg
        )
        res = run_prompt_ws(args.url, g)
        # Map node ids to class types
        named_s = {}
        for nid, secs in res["node_s"].items():
            ct = g.get(nid, {}).get("class_type", nid)
            named_s[ct] = round(named_s.get(ct, 0.0) + secs, 3)
        rec = {
            "label": args.label + tag_suffix,
            "prompt_id_name": pid,
            "mode": p["mode"],
            "seed": seed,
            "unet": args.unet,
            "clip": args.clip,
            "lora": args.lora,
            "steps": args.steps,
            "cfg": args.cfg,
            "sampler": args.sampler,
            "scheduler": args.scheduler,
            "fast_encoder": args.fast_encoder,
            "wall_s": res["wall_s"],
            "stage_s": named_s,
            "idle_before_mib": res["idle_before_mib"],
            "peak_vram_mib": res["peak_vram_mib"],
            "idle_after_mib": res["idle_after_mib"],
            "error": res["error"],
            "images": res["images"],
        }
        with open(args.out, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(json.dumps(rec), flush=True)
        return rec

    if args.warmup and wanted:
        p0 = pmap[wanted[0]]
        run_one(wanted[0], p0, seed_override=999901, tag_suffix="_warmup")

    for pid in wanted:
        run_one(pid, pmap[pid])

    if args.stress > 0:
        p0 = pmap["t1_portrait_hands"]
        for i in range(args.stress):
            run_one("t1_portrait_hands", p0, seed_override=500000 + i, tag_suffix=f"_stress{i}")


if __name__ == "__main__":
    main()
