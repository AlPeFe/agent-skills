---
name: 3d-character
description: >-
  End-to-end pipeline for creating grounded, human-looking semi-chibi 3D NPCs in the
  PSX / Dreamcast / PS2 (Tokyo Bus Annai 2, Tokyo Bus Guide, Shenmue) x Nintendo 3DS
  style using orthographic flat-lit diffuse textures, Blender 5.3 anatomical low-poly
  sculpting, calibrated UV projection, Cycles visual QA, and Godot 4 integration. Use
  whenever the user asks to create a new human character, crowd, or NPC matching the
  semi-chibi realistic-face aesthetic (point-5 canon). No usar para entornos, calles,
  arquitectura o vehículos (usar 3d-environment) ni para personajes cel-shading/cartoon.
---

# PSX / Tokyo Bus Annai 2 × Nintendo 3DS Human Character Pipeline

Creates low-poly, semi-chibi (~4.6–4.9 heads tall) human NPCs with sculpted realistic-anime
faces and hand-painted textures, avoiding plastic dolls, cartoon circle faces, and
ball-jointed limbs.

## Canon & non-goals

- **Only character canon (point 5):** grounded PSX/Dreamcast × Nintendo 3DS semi-chibi
  humans with a sculpted face, continuous body, hand-painted textures, and `DIFFUSE_BURLEY`
  / `DIFFUSE_LAMBERT` grounded shading.
- **Forbidden:** cel-shading + inverted-hull ink outlines (`DIFFUSE_TOON`, `Solidify`
  outlines, circle anime eyes, or toy-chibi proportions).
- **No usar para:** streets, buildings, buses, lighting, or web viewers (use
  `3d-environment`).
- **Target setting:** Tokyo, 2005 (Tokyo Bus Annai 2 / Toei Bus). Cast, uniforms, props,
  crowd LOD, and bus-scale metrics live in
  [tokyo-bus-annai-2-cast.md](references/tokyo-bus-annai-2-cast.md).

## Tools & references

- **Texture generation:** any flat-lit orthographic image generation workflow (zero
  directional shadows, borders, or text labels).
- **Texture slicing & calibration:** system `python3` with `Pillow` + `numpy` via
  [prep_psx3ds_textures.py](scripts/prep_psx3ds_textures.py) (Blender's embedded Python
  lacks Pillow; always run texture prep with system `python3`).
- **3D modeling, rigging & Cycles QA:** Blender 5.3+ (`--background --python`) using your
  project's base adult/citizen NPC builder script.
- **Formulas & Blender/Godot gotchas:**
  [anatomy-and-uv-calibration.md](references/anatomy-and-uv-calibration.md).
- **Cast, uniforms & 2005 Tokyo variation matrix:**
  [tokyo-bus-annai-2-cast.md](references/tokyo-bus-annai-2-cast.md).

---

## Step 0: Cast brief & anti-clone matrix

Pick an archetype from [tokyo-bus-annai-2-cast.md](references/tokyo-bus-annai-2-cast.md)
and record a compact brief table (archetype, height, palette, props, LOD):

1. **Archetype & role:** Toei driver, bus guide, salaryman, OL, student, schoolgirl,
   shopper, elder, child, worker, shop clerk, or koban officer.
2. **Variation set:** 3 face variants × 3 hair silhouettes × 3 outfit colourways × 2–3 props
   × 2 body proportions within 4.6–4.9 heads.
3. **LOD tier:** hero (2.5–5k tris), mid (1.2–2.5k, shared walk loop), crowd billboard
   (4–8 directions), or interior passenger (billboard/simple torso, low-fps stop-motion).
4. **Deterministic `npc_id` seed:** no identical combinations on screen, none within 10 m,
   and no clones side by side at a bus stop.
5. **Era check (2005 Tokyo):** no smartphones, modern logos, or post-2005 streetwear.

---

## Step 1: Generate flat orthographic diffuse textures

Produce two evenly lit `1024×1024` diffuse albedo maps (no directional shadows, frames, or
labels) and inspect both visually before continuing:

1. **Face UV map (`1024×1024`, straight-on frontal symmetry at `X = 50%`):**
   - Full-bleed skin edge-to-edge (no white/black background, no neck/clothes border).
   - Neutral human expression, realistic eyes/brows/nose/lips, subtle cheek warmth, painted
     PSX/Dreamcast/3DS grain, hairline confined to the top ~12%.
2. **Outfit & hair 2×2 atlas (`1024×1024`, borderless 2×2 grid):**
   - **Top-Left (`512×512`):** flat front of upper garment (collar, lapels, buttons, pockets).
   - **Top-Right (`512×512`):** matching flat back of upper garment (yoke, center seam, folds).
   - **Bottom-Left (`512×512`):** trouser/skirt fabric with vertical grain and creases.
   - **Bottom-Right (`512×512`):** seamless vertical brushed hair strands.

---

## Step 2: Slice textures & calibrate UV landmarks

Run the prep script with system `python3` to generate PoT textures (`512×512` / `256×256`),
clean dark temple margins, extract sleeve/skin swatches, and output 10% calibration grids:

```bash
python3 scripts/prep_psx3ds_textures.py \
  --face "<generated_face_path>" \
  --atlas "<generated_atlas_path>" \
  --out-dir "assets/<npc_folder>/textures" \
  --debug-dir "/tmp/<npc_name>_grids"
```

Inspect `/tmp/<npc_name>_grids/face_grid.png` and `jacket_grid.png` visually to record
`v = 1.0 - y_pct / 100` for hairline, brows, pupils (`u_L/R`, `v_eye`), nose bridge/tip/nostrils,
lips, chin, cheek edge `du`, and torso armpit-to-armpit `u` crop (typically `[0.13, 0.87]`).

---

## Step 3: Build anatomical head & continuous semi-chibi body in Blender

Follow the exact formulas and gotchas in
[anatomy-and-uv-calibration.md](references/anatomy-and-uv-calibration.md):

1. **Semi-chibi proportions:** ~4.6–4.9 heads tall (adult `1.68 m`, head `rx=0.112`,
   `ry=0.128`, `rz=0.146`).
2. **Anatomical head sculpt (never a plain sphere):** sculpt brow ridge, recessed eye sockets
   with subtle eyeball mound, 3D nose bridge/tip/nostrils, cheekbones, lips, chin, and jaw at
   the measured `(u, v)` coordinates. Blend UVs smoothly past `±90°` into lower cheek skin
   (never an abrupt seam). Add 3D ears, keep hair `tex.extension = "REPEAT"` with temple
   clearance `vol_x >= 1.11`, and tuck bang roots inside the hair shell.
3. **Unified continuous body (zero ball joints):** append both `mat_front` and `mat_back` to
   `mesh.materials` before assigning `poly.material_index = 1`; tuck tapered sleeve roots
   inside the shoulder slope; loft continuous arms (3 elbow loops), cuffs, hands, and
   trousers (3 knee loops) over flat-seated footwear (`Z = 0.0`).
4. **Rigging & weight isolation:** bind `Head`, `Ear_*`, and `Hair*` rigidly (`1.0`) to the
   `Head` bone. On body meshes (`ARMATURE_AUTO`), strip cross-bleed weights using exact side
   checks (`endswith("_L") or "_L_" in name`, never `"_L" in name`), name sleeve props with
   `_Sleeve_`, normalize, smooth, and keyframe a looping `Idle_Stand`.
5. **Export:** save `.glb` (`export_yup=True`, `export_skins=True`, `export_animations=True`)
   and editable `.blend`.

---

## Step 4: Mandatory multi-angle visual QA

Render two Cycles AgX studio QA sheets (neutral gray backdrop, 3-point area lights) and
inspect both before moving to Godot:

1. **4-View Full-Body Turnaround** (`Front`, `3/4`, `Profile`, `Back`).
2. **Tight 3-Angle Face Portrait** (`Front`, `3/4`, `Profile`).

Checklist (fix and re-render if any item fails):
- [ ] Face reads human from Front, 3/4, and Profile (recessed eyes, 3D nose, natural jaw/neck).
- [ ] Zero cheek/jaw UV seam and zero dark temple smear in front of ears.
- [ ] 3D ears visible, vertical hair flow 360° (no `EXTEND` striping), clean bang roots.
- [ ] Garment back shows the back texture (not a mirrored front).
- [ ] Zero shoulder steps, ball joints, sleeve striping, or wrist/ankle gaps; shoes flat at `Z = 0.0`.

---

## Step 5: Godot 4 / web viewer integration & headless validation

1. Place the `.glb` in the target `.tscn` scene using the LOD tiers in
   [tokyo-bus-annai-2-cast.md](references/tokyo-bus-annai-2-cast.md) §3 (hero within 25 m,
   billboards beyond, stop-motion interior passengers).
2. Prefix grounded materials with `PSX3DS_` (`DIFFUSE_BURLEY`, `metallic = 0.0` on cloth/skin,
   preserving `metallic` on brass/badges) so scene controllers never overwrite them with toon shading.
3. Import and verify zero errors in headless Godot:
   ```bash
   godot --headless --import --path "<project_root>"
   godot --headless --quit-after 2 --path "<project_root>"
   ```
4. Pass the cast QA in [tokyo-bus-annai-2-cast.md](references/tokyo-bus-annai-2-cast.md) §6.
   When validating in a headless engine or Three.js viewer, confirm the served build matches
   `HEAD`, mute audio, verify zero console/import errors, and never fall back to boxy primitives.
