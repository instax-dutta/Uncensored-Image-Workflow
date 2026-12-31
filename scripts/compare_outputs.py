#!/usr/bin/env python3
"""Compare benchmark PNGs against a baseline label (MAE, PSNR, contact sheets)."""
import argparse
import glob
import json
import math
import os
from collections import defaultdict

import numpy as np
from PIL import Image, ImageDraw


def load_rgb(path):
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float32)


def metrics(a, b):
    if a.shape != b.shape:
        # resize b to a for rough comparison
        b_im = Image.fromarray(b.astype(np.uint8)).resize((a.shape[1], a.shape[0]), Image.BICUBIC)
        b = np.asarray(b_im, dtype=np.float32)
    diff = np.abs(a - b)
    mae = float(diff.mean())
    mse = float(((a - b) ** 2).mean())
    psnr = 99.0 if mse < 1e-9 else 20.0 * math.log10(255.0 / math.sqrt(mse))
    return round(mae, 2), round(psnr, 2), a.shape[:2] == b.shape[:2]


def make_strip(items, out_path, tile_w=512):
    tiles = []
    for label, path in items:
        im = Image.open(path).convert("RGB")
        h = int(round(im.height * tile_w / im.width))
        im = im.resize((tile_w, h), Image.LANCZOS)
        canvas = Image.new("RGB", (tile_w, h + 28), (18, 18, 18))
        canvas.paste(im, (0, 28))
        d = ImageDraw.Draw(canvas)
        d.text((8, 7), label, fill=(240, 240, 240))
        tiles.append(canvas)
    max_h = max(t.height for t in tiles)
    strip = Image.new("RGB", (tile_w * len(tiles), max_h), (18, 18, 18))
    for i, t in enumerate(tiles):
        strip.paste(t, (i * tile_w, 0))
    strip.save(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="/workspace/bench/results.jsonl")
    ap.add_argument("--output-dir", default="/workspace/ComfyUI/output")
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--sheet-dir", default="/workspace/bench/sheets")
    args = ap.parse_args()

    os.makedirs(args.sheet_dir, exist_ok=True)
    by_prompt = defaultdict(dict)
    rows = []
    with open(args.results) as f:
        for line in f:
            r = json.loads(line)
            if "warmup" in r["label"] or "stress" in r["label"] or r.get("error"):
                continue
            if not r.get("images"):
                continue
            im = r["images"][0]
            p = os.path.join(args.output_dir, im.get("subfolder", ""), im["filename"])
            if os.path.exists(p):
                by_prompt[r["prompt_id_name"]][r["label"]] = p
                rows.append((r, p))

    print("\n=== QUALITY DELTA vs", args.baseline, "===")
    print(f"{'prompt':18s} {'label':26s} {'MAE/255':>8s} {'PSNR':>7s} {'same_sz':>8s}")
    for pid, lmap in sorted(by_prompt.items()):
        base_path = lmap.get(args.baseline)
        if not base_path:
            continue
        base = load_rgb(base_path)
        items = [(args.baseline, base_path)]
        for lbl, p in sorted(lmap.items()):
            if lbl == args.baseline:
                continue
            mae, psnr, same = metrics(base, load_rgb(p))
            print(f"{pid:18s} {lbl:26s} {mae:8.2f} {psnr:7.2f} {str(same):>8s}")
            items.append((f"{lbl} (mae={mae})", p))
        out_sheet = os.path.join(args.sheet_dir, f"sheet_{pid}.jpg")
        # limit strips to <= 6 wide by splitting if needed
        make_strip(items[:6], out_sheet, tile_w=512)
        if len(items) > 6:
            make_strip([items[0]] + items[6:], os.path.join(args.sheet_dir, f"sheet_{pid}_part2.jpg"), tile_w=512)
        print("  -> saved", out_sheet)


if __name__ == "__main__":
    main()
