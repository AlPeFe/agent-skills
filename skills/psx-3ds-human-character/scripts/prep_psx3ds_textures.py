#!/usr/bin/env python3
"""
Reusable Texture Prep & UV Calibration Helper for PSX/3DS Human Characters
==========================================================================
Takes:
  --face  : 1024x1024 flat orthographic symmetrical human face image
  --atlas : 1024x1024 2x2 outfit + hair atlas (TL=front, TR=back, BL=pants, BR=hair)

Produces in --out-dir:
  - tex_adult_face_512.png   (outer side-temple margins cleaned to prevent ear-front smear!)
  - tex_jacket_front_512.png
  - tex_jacket_back_512.png
  - tex_pants_512.png
  - tex_hair_512.png
  - tex_sleeve_256.png       (mirror-tiled clean cloth from jacket back — zero dark rings!)
  - tex_adult_skin_256.png   (sampled directly from face neck/cheek with subtle chin shadow!)
  - tex_adult_shoe_256.png   (grounded dark leather shoe grain)

Produces in --debug-dir (optional):
  - face_grid.png            (10% step green UV calibration overlay)
  - jacket_grid.png          (10% step green UV calibration overlay)
"""

import argparse
import os
import numpy as np
from PIL import Image, ImageDraw


def draw_grid(im, out_path):
    dbg = im.copy()
    W, H = dbg.size
    d = ImageDraw.Draw(dbg)
    for i in range(1, 10):
        px = int(W * i / 10)
        py = int(H * i / 10)
        d.line([(px, 0), (px, H)], fill=(0, 255, 0), width=1)
        d.line([(0, py), (W, py)], fill=(0, 255, 0), width=1)
        d.text((px + 2, 4), f"{i * 10}", fill=(0, 255, 0))
        d.text((4, py + 2), f"{i * 10}", fill=(0, 255, 0))
    dbg.save(out_path)


def clean_face_temple_margins(im_512):
    """
    Extend warm cheek skin cleanly across outer margins (x < 21.5% and x > 78.5%,
    below top hairline y > 18%) so side hair painted on the face map never smears
    horizontally across the temples in front of the 3D ears.
    """
    arr = np.array(im_512.convert("RGB"), dtype=np.float32)
    H, W, _ = arr.shape
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    y_norm, x_norm = yy / H, xx / W

    left_col = arr[:, int(W * 0.23):int(W * 0.26), :].mean(axis=1, keepdims=True)
    right_col = arr[:, int(W * 0.74):int(W * 0.77), :].mean(axis=1, keepdims=True)
    warm_l = arr[int(H * 0.46):int(H * 0.54), int(W * 0.23):int(W * 0.27), :].mean(axis=(0, 1))
    warm_r = arr[int(H * 0.46):int(H * 0.54), int(W * 0.73):int(W * 0.77), :].mean(axis=(0, 1))
    for y in range(int(H * 0.16), int(H * 0.50)):
        blend_y = min(1.0, max(0.0, (0.48 - y / H) / 0.14))
        left_col[y, 0, :] = left_col[y, 0, :] * (1.0 - blend_y) + warm_l * blend_y
        right_col[y, 0, :] = right_col[y, 0, :] * (1.0 - blend_y) + warm_r * blend_y

    y_mask = np.clip((y_norm - 0.18) / 0.10, 0.0, 1.0)
    l_mask = np.clip((0.215 - x_norm) / 0.04, 0.0, 1.0) * y_mask
    r_mask = np.clip((x_norm - 0.785) / 0.04, 0.0, 1.0) * y_mask

    out = arr.copy()
    out = out * (1.0 - l_mask[..., None]) + left_col * l_mask[..., None]
    out = out * (1.0 - r_mask[..., None]) + right_col * r_mask[..., None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


def main():
    ap = argparse.ArgumentParser(description="Prepare PSX/3DS NPC textures and UV grids.")
    ap.add_argument("--face", required=True, help="Path to generated orthographic face image")
    ap.add_argument("--atlas", required=True, help="Path to generated 2x2 outfit+hair atlas")
    ap.add_argument("--out-dir", required=True, help="Destination textures directory")
    ap.add_argument("--debug-dir", default="", help="Optional dir for 10%% UV calibration grids")
    ap.add_argument("--shoe-rgb", default="46,32,24", help="Base R,G,B for leather shoe texture")
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    im_f = Image.open(args.face).convert("RGB").resize((512, 512), Image.LANCZOS)
    im_a = Image.open(args.atlas).convert("RGB")
    W, H = im_a.size
    hw, hh = W // 2, H // 2

    # 1. Clean face texture (no temple smear)
    face_clean = clean_face_temple_margins(im_f)
    face_clean.save(os.path.join(args.out_dir, "tex_adult_face_512.png"))

    # 2. Split 2x2 outfit + hair quadrants
    front_j = im_a.crop((0, 0, hw, hh)).resize((512, 512), Image.LANCZOS)
    back_j  = im_a.crop((hw, 0, W, hh)).resize((512, 512), Image.LANCZOS)
    pants_q = im_a.crop((0, hh, hw, H)).resize((512, 512), Image.LANCZOS)
    hair_q  = im_a.crop((hw, hh, W, H)).resize((512, 512), Image.LANCZOS)

    front_j.save(os.path.join(args.out_dir, "tex_jacket_front_512.png"))
    back_j.save(os.path.join(args.out_dir, "tex_jacket_back_512.png"))
    pants_q.save(os.path.join(args.out_dir, "tex_pants_512.png"))
    hair_q.save(os.path.join(args.out_dir, "tex_hair_512.png"))

    # 3. Seamless mirror-tiled sleeve wool from clean mid-panel of jacket back
    clean_patch = back_j.crop((int(512 * 0.54), int(512 * 0.32), int(512 * 0.76), int(512 * 0.74)))
    p_arr = np.array(clean_patch.resize((128, 256), Image.LANCZOS))
    sleeve_tiled = np.concatenate([p_arr, p_arr[:, ::-1, :]], axis=1)
    Image.fromarray(sleeve_tiled, "RGB").save(os.path.join(args.out_dir, "tex_sleeve_256.png"))

    # 4. Matched warm skin swatch for neck, ears & hands (with soft under-chin shadow at top)
    arr_f = np.array(face_clean, dtype=np.float32)
    neck_c = arr_f[int(512 * 0.88):int(512 * 0.96), int(512 * 0.38):int(512 * 0.62)].mean(axis=(0, 1))
    cheek_c = arr_f[int(512 * 0.50):int(512 * 0.58), int(512 * 0.24):int(512 * 0.32)].mean(axis=(0, 1))
    rng = np.random.default_rng(101)
    skin_arr = np.zeros((256, 256, 3), dtype=np.float32)
    yy = np.linspace(0.0, 1.0, 256)[:, None]
    for c in range(3):
        skin_arr[:, :, c] = (neck_c[c] * 0.88) * (1.0 - yy) + (cheek_c[c] * 0.97) * yy
    skin_arr += rng.normal(0.0, 1.8, (256, 256, 1))
    Image.fromarray(np.clip(skin_arr, 0, 255).astype(np.uint8), "RGB").save(
        os.path.join(args.out_dir, "tex_adult_skin_256.png")
    )

    # 5. Grounded leather shoe texture
    sr, sg, sb = [float(v) for v in args.shoe_rgb.split(",")]
    sh = np.zeros((256, 256, 3), dtype=np.float32)
    sh[:, :] = (sr, sg, sb)
    sh += rng.normal(0.0, 3.0, (256, 256, 1))
    sh[210:256, :] *= 0.65
    Image.fromarray(np.clip(sh, 0, 255).astype(np.uint8), "RGB").save(
        os.path.join(args.out_dir, "tex_adult_shoe_256.png")
    )

    # 6. Optional calibration grids
    if args.debug_dir:
        os.makedirs(args.debug_dir, exist_ok=True)
        draw_grid(face_clean, os.path.join(args.debug_dir, "face_grid.png"))
        draw_grid(front_j, os.path.join(args.debug_dir, "jacket_grid.png"))
        print(f"Saved calibration grids in: {args.debug_dir}")

    print(f"Prepared all PSX/3DS NPC textures in: {args.out_dir}")


if __name__ == "__main__":
    main()
