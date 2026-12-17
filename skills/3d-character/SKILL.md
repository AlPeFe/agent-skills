---
name: 3d-character
description: >-
  End-to-end pipeline for creating grounded, human-looking semi-chibi 3D NPCs in the
  PSX / Dreamcast / PS2 (Tokyo Bus Annai 2, Tokyo Bus Guide, Shenmue) x Nintendo 3DS
  style using image-generator orthographic textures, Blender 5.3 anatomical low-poly
  sculpting, calibrated UV projection, Cycles visual QA, and Godot 4 integration. Use
  whenever the user asks to create a new human character, crowd or NPC matching the
  project's semi-chibi realistic-face aesthetic (point-5 canon).
---

# PSX / Tokyo Bus Annai 2 × Nintendo 3DS Human Character Pipeline

Creates low-poly, semi-chibi (~4.6–4.9 heads tall) human NPCs with genuinely human
semi-polygonal faces and hand-painted realistic textures — avoiding plastic dolls,
cartoon circle faces, and ball-jointed limbs.

## Canon & non-goals (read first)

- **This is the only character canon of the project (point 5):** grounded PSX/Dreamcast ×
  Nintendo 3DS semi-chibi humans with a sculpted realistic-anime face, continuous body,
  hand-painted textures, `DIFFUSE_BURLEY` / `DIFFUSE_LAMBERT`-style grounded shading.
- **Deprecated and forbidden:** the old "Pokémon 3DS" cel-shading + inverted-hull ink
  outline style (former README section 6 / `characters_bus_wait`, `npc_bus_driver`). It
  doubles triangles (outline hull), clashes with the serious Tokyo Bus Annai 2 environment
  and was explicitly retired in favor of point 5. Do not use `DIFFUSE_TOON`, `Solidify`
  outlines, circle anime eyes or chibi proportions.
- **Target setting:** Tokyo, 2005 — a Tokyo Bus Annai 2 / Toei Bus reboot. Cast, uniforms,
  props, era details, crowd LOD and bus-scale facts live in
  [tokyo-bus-annai-2-cast.md](./references/tokyo-bus-annai-2-cast.md).

## Prerequisites & Tools
- **Texture generation:** `image-generator` subagent (orthographic flat-lit diffuse maps).
- **Texture slicing & calibration:** System `python3` with `Pillow` + `numpy` via
  [prep_psx3ds_textures.py](./scripts/prep_psx3ds_textures.py) (note: Blender's embedded
  Python does **not** include Pillow — always run texture prep with system `python3`).
- **3D modeling, rigging & Cycles QA:** Blender 5.3+ (`--background --python`).
- **Reference implementations:** `scripts/build_psx3ds_adult_npc.py` (male commuter base),
  `scripts/build_psx3ds_new_cast.py` (female bob + peaked-cap bus driver variants) and
  `scripts/build_psx3ds_city_citizens.py` (walking student/shopper/elder cast).
- **Detailed formulas & gotchas:** [anatomy-and-uv-calibration.md](./references/anatomy-and-uv-calibration.md).
- **Cast, uniforms, crowd LOD & 2005 Tokyo variation matrix:**
  [tokyo-bus-annai-2-cast.md](./references/tokyo-bus-annai-2-cast.md).

---

## Step 0 — Cast brief & anti-clone variation matrix

Before generating textures, pick the archetype from
[tokyo-bus-annai-2-cast.md](./references/tokyo-bus-annai-2-cast.md) and define:

1. **Archetype & role** (Toei driver, bus guide, salaryman, OL, student, schoolgirl,
   shopper/housewife, ojīsan, obāsan, child, construction worker, shop clerk, koban officer…).
2. **Variation set:** 3 face variants × 3 hair silhouettes × 3 outfit colourways × 2–3 props
   (bag, umbrella, cap, clipboard, newspaper) × 2 body proportions within 4.6–4.9 heads.
3. **LOD tier:** hero (2.5–5k tris, full pipeline), mid (1.2–2.5k, shared walk loop), crowd
   card (billboard, 4–8 directions), or interior passenger (billboard/simple torso, low-fps
   stop-motion). Tokyo Bus Guide used billboards for pedestrians/interior passengers — use
   that budget ladder deliberately instead of making every background person a hero.
4. **Deterministic `npc_id` seed** for choosing face/hair/outfit/prop; no two identical
   combinations on the same screen, none within 10 m of each other, and no clones side by
   side at a bus stop.
5. **Era check:** 2005 Tokyo. No smartphones, modern logos or post-2005 streetwear.

Record the brief in a short table (archetype, height, palette, props, LOD) and keep it next
to the textures so QA can verify the cast against it.

---

## Step 1 — Generate Flat Orthographic Diffuse Textures (`image-generator`)

Launch two `image-generator` subagents in parallel to create **flat, evenly lit diffuse
albedo textures** (zero directional shadows, zero borders, zero labels):

1. **Face UV Map (`1024×1024`, symmetrical straight-on frontal view):**
   - Full-bleed edge-to-edge skin texture (NO white/black background, NO clothes/neck border).
   - Strict horizontal symmetry centered at `X = 50%`, calm neutral human expression.
   - Realistic East Asian / target-ethnicity human eyes, eyebrows, nose bridge/nostrils,
     natural lips, subtle cheek warmth, and painted PSX/Dreamcast/3DS game-texture grain.
   - Hairline confined to top ~12% edge so side cheeks remain clean warm skin.
2. **Outfit & Hair 2×2 UV Atlas (`1024×1024`, borderless 2×2 grid):**
   - **Top-Left (`512×512`):** Straight-on flat front of upper garment (collar, lapels, shirt,
     tie/zipper, buttons, pockets, woven fabric grain & painted folds).
   - **Top-Right (`512×512`):** Matching straight-on flat back of upper garment (shoulder yoke,
     center seam, vent, folds).
   - **Bottom-Left (`512×512`):** Trouser/skirt fabric with vertical grain and realistic creases.
   - **Bottom-Right (`512×512`):** Seamless vertical brushed hair strands matching the character.

Inspect both generated images with `read_file` before proceeding.

---

## Step 2 — Slice Textures, Clean Temple Margins & Calibrate UVs

Run the helper script with system `python3` to prepare power-of-two game textures (`512×512`
and `256×256`), clean dark side-hair margins from the face edges, extract seamless sleeve/skin
swatches, and output 10%-step calibration grids:

```bash
python3 .agents/skills/3d-character/scripts/prep_psx3ds_textures.py \
  --face "<generated_face_path>" \
  --atlas "<generated_atlas_path>" \
  --out-dir "assets/<npc_folder>/textures" \
  --debug-dir "/tmp/<npc_name>_grids"
```

Then inspect `/tmp/<npc_name>_grids/face_grid.png` and `jacket_grid.png` with `read_file`
to record the exact percentage coordinates (`v = 1.0 - y_pct / 100`) for:
- **Face:** Hairline, eyebrows, eye pupils (`u_L/R`, `v_eye`), nose bridge/tip/nostrils,
  upper/lower lips, chin tip, and outer cheek edge `du`.
- **Torso front/back:** Armpit-to-armpit `u` crop range (typically `[0.13, 0.87]`) so sleeve
  edges in the atlas never bleed onto the torso.

---

## Step 3 — Build Sculpted Anatomical Head & Semi-Chibi Body in Blender

Use `scripts/build_psx3ds_adult_npc.py` as the base template and adapt proportions,
textures, clothing details, and pose. Follow every rule in
[anatomy-and-uv-calibration.md](./references/anatomy-and-uv-calibration.md):

1. **Semi-chibi 3DS Proportions:** ~4.6–4.9 heads tall (adult ~`1.68 m`, head `rx=0.112`,
   `ry=0.128`, `rz=0.146`) so the realistic face reads clearly on handheld/overworld cameras
   while keeping a natural human body.
2. **Anatomical Head Sculpt (NEVER a plain sphere):**
   - Sculpt supraorbital brow ridge, recessed orbital eye sockets + subtle eyeball mound,
     3D protruding nasal bridge/tip/nostril alae, zygomatic cheekbones, mouth muzzle/lips,
     chin mound, and gonial jaw taper **at the exact measured `(u, v)` coordinates**.
   - Use **continuous seam-free UV blending** past `±90°` into lower cheek skin (never an
     abrupt `if/else` jump across adjacent quads).
   - Add 3D sculpted ears aligned between brow and nose base, sculpt hair with `tex.extension = "REPEAT"`
     (NEVER `EXTEND` when `uv_scale[0] > 1.0`), keep temple shell clearance `vol_x >= 1.11` over the
     `1.08` skull width, and tuck bang roots slightly inside the hair shell (`sc = 1.01 -> 1.08`).
3. **Unified Continuous Body (ZERO Ball Joints):**
   - Assign **both** `mat_front` and `mat_back` slots to the torso `Mesh` *before* writing
     `poly.material_index = 1` on back faces (otherwise Blender clamps slot indices to 0).
   - Tuck sleeve roots smoothly inside the torso shoulder slope (`z_shoulder - 0.036*h`,
     tapered root radius) so shoulders fall naturally with zero square step.
   - Loft continuous arms (3 elbow loops, shirt cuffs, sculpted hands with deep wrist overlap)
     and continuous trousers (3 knee loops) over flat-seated footwear (`Z = 0.0`).
4. **Rigging & Weight Isolation:**
   - Bind `Head`, `Ear_*`, and `Hair*` rigidly (`1.0` weight) to the `Head` bone so facial
     geometry never warps.
   - Use `ARMATURE_AUTO` on body meshes, strip cross-bleed weights (e.g., remove arm bones
     from torso/pelvis; name sleeve accessories with `_Sleeve_` so arm isolation catches them;
     check exact suffixes `endswith("_L") or "_L_" in name`, NEVER `"_L" in name` which falsely
     matches `_LegSkin_R`), normalize, and smooth.
   - Pose with subtle natural contrapposto and keyframe a looping `Idle_Stand` animation.
5. **Export:** Save both `.glb` (`export_yup=True`, `export_skins=True`,
   `export_animations=True`) and editable `.blend`.

---

## Step 4 — Mandatory Multi-Angle Visual QA

In the same Blender run, render two Cycles AgX studio QA sheets (neutral gray backdrop,
3-point Key/Fill/Rim area lights) and inspect **both** with `read_file`:
1. **4-View Full-Body Turnaround** (`Front`, `3/4`, `Profile`, `Back`).
2. **Tight 3-Angle Face Portrait** (`Front`, `3/4`, `Profile`).

Verify every item before moving to Godot (fix and re-render if any check fails):
- [ ] Face reads unmistakably human from Front, 3/4, **and** Profile (eyes in sockets,
      3D nose relief, natural forehead height, soft jaw-to-neck transition).
- [ ] Zero UV seam line on cheeks/jaw and zero dark temple smear in front of ears.
- [ ] 3D ears cleanly visible, hair strands flow vertically 360° (no `EXTEND` horizontal smear),
      bang roots blend cleanly into the crown, and temples/nape sit smoothly over the skull (and under any cap).
- [ ] Back of jacket/garment displays the back texture (yoke/seam), not a mirrored front.
- [ ] Zero shoulder steps, zero ball joints, zero sleeve striping, zero wrist/ankle gaps.
- [ ] Both shoes sit dead flat on `Z = 0.0`.

---

## Step 5 — Godot 4 Integration & Headless Validation

1. Reference the `.glb` in the target `.tscn` scene (e.g., `godot/nagoya_district.tscn` or
   the Tokyo Bus Annai 2 scene). Place hero/mid/crowd tiers according to
   [tokyo-bus-annai-2-cast.md](./references/tokyo-bus-annai-2-cast.md) §3: hero within
   25 m, crowd billboards beyond, interior passengers in low-fps stop-motion.
2. Keep grounded semi-realistic shading (`DIFFUSE_BURLEY`, preserving `metallic` on brass/badge
   accents and `metallic = 0.0` on cloth/skin) on materials prefixed with `PSX3DS_` so scene
   controllers do not overwrite them with flat `DIFFUSE_TOON`.
3. Import new `.glb` resources and verify zero load/script errors in headless Godot:
   ```bash
   godot --headless --import --path "<project_root>"
   godot --headless --quit-after 2 --path "<project_root>"
   ```
4. Optionally render an in-street Cycles preview next to existing props/vehicles to verify
   scale, grounding, and palette harmony before committing.
5. Run the cast QA in [tokyo-bus-annai-2-cast.md](./references/tokyo-bus-annai-2-cast.md) §6
   (no cel shading, no clones within 10 m, 2005 Tokyo wardrobe, Toei crew details, crowd
   card alpha, bus scale) before closing the task.
