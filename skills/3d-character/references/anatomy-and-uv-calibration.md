# Anatomy, UV Calibration & Technical Gotchas Reference

Reference parameters distilled from `scripts/build_psx3ds_adult_npc.py` for building
additional PSX / Dreamcast (*Tokyo Bus Guide / Shenmue*) × Nintendo 3DS NPCs.

---

## 1. Semi-Chibi 3DS Proportion Table

| Archetype | Total Height | Heads Ratio | Head `(rx, ry, rz)` | Shoulder Width | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Adult Male** (reference) | `1.68 m` | ~4.8 heads | `(0.112, 0.128, 0.146)` | `0.388 m` | Structured jaw, balanced forehead |
| **Adult Female** | `1.60 m` | ~4.7 heads | `(0.106, 0.120, 0.140)` | `0.340 m` | Softer gonial jaw, narrower waist |
| **Teen / Student** | `1.54 m` | ~4.5 heads | `(0.108, 0.120, 0.138)` | `0.335 m` | Slightly larger head-to-shoulder ratio |
| **Child** | `1.28 m` | ~4.1 heads | `(0.102, 0.112, 0.126)` | `0.285 m` | Fuller lower cheeks, softer nose bridge |
| **Elder** | `1.62 m` | ~4.7 heads | `(0.110, 0.126, 0.144)` | `0.365 m` | Subtle forward spine/neck lean |

---

## 2. Exact Facial Landmark Sculpting & Continuous UV Mapping

Given a symmetrical `512×512` orthographic face map (`u = x_pct / 100`, `v = 1.0 - y_pct / 100`):

### Frontal-to-Side Seam-Free UV Formula
```python
v_tex = 0.550 + z_n * 0.420  # maps z_n=-0.94 -> chin (0.155), z_n=0.0 -> mid-eye/bridge (0.550)
xn_clamped = max(-1.0, min(1.0, x / (head_rx * 0.98)))
u_front = 0.5 + xn_clamped * 0.305
v_front = max(0.04, min(0.96, 0.550 + ((z - center_z) / head_rz) * 0.420))

if cos_t >= 0.0:
    u_t, v_t = u_front, v_front
else:
    # Smoothly blend past cheeks into clean lower-side skin (NEVER abrupt jump!)
    back_blend = _smoothstep(0.0, -0.45, cos_t)
    u_side = 0.86 if sin_t >= 0 else 0.14
    v_side = min(v_front, 0.45)
    u_t = u_front * (1.0 - back_blend) + u_side * back_blend
    v_t = v_front * (1.0 - back_blend) + v_side * back_blend
```

### Analytical 3D Facial Relief (Front Hemisphere, `cos_t > 0.15`)
Adjust landmark `v` values to match the grid measured in Step 2:
- **Brow Ridge (`v ≈ 0.685`, `du ≈ 0.135`):** `+0.052 * head_ry` forward.
- **Orbital Eye Sockets (`v ≈ 0.595`, `du ≈ 0.140`):** `-0.072 * head_ry` recess, plus `+0.026 * head_ry` subtle convex eyeball/lid mound inside the socket.
- **Zygomatic Cheekbones (`v ≈ 0.495`, `du ≈ 0.215`):** `+0.048 * head_ry` forward; subtle `-0.024 * head_ry` lower cheek hollow at `v ≈ 0.355`.
- **3D Nose (`v` from `0.60` down to tip `0.44`, nostrils `0.428`):** Ramps up to `+0.175 * head_ry` at nasal tip, drops crisply at `v = 0.39..0.44` into philtrum; nostril alae `+0.056 * head_ry` at `du = 0.050`.
- **Mouth Muzzle, Lips & Chin:** Muzzle `+0.042`, upper lip (`v = 0.335`) `+0.036`, lip parting groove (`v = 0.315`) `-0.022`, lower lip (`v = 0.290`) `+0.038`, mentolabial cleft (`v = 0.238`) `-0.028`, chin (`v = 0.185`) `+0.062`.

---

## 3. Hair Ear-Cutout, Temple Clearance & UV Repeat Rules

To avoid either burying the 3D ears inside hair, leaving bald temples under caps, or smearing hair horizontally:
```python
temple_sb  = _gauss(abs_a, 1.08, 0.24)          # neat temple sideburns in front of ears
ear_cutout = _gauss(abs_a, 1.50, 0.17)          # narrow arch directly over the ear
behind_ear = _smoothstep(1.65, 2.05, abs_a)     # full drop to nape right behind ear
z_bot = (
    0.60 * (fw ** 1.35)
    - 0.22 * temple_sb
    + 0.16 * ear_cutout * (1.0 - behind_ear)
    - 0.70 * behind_ear
)
# CRITICAL: Head skull widens to rx_m ~= 1.08 at temples, so keep hair shell vol_x >= 1.11
# (and any peaked cap band >= 1.13) so skull skin NEVER clips through the sideburns!
```
- **Always set `tex.extension = "REPEAT"` on hair materials** when lofting with `uv_scale=(2.0, 0.94)` (and keep `v` inside `[0.02, 0.96]`). Leaving `EXTEND` clamps `u > 1.0` to the single rightmost pixel column and causes horizontal striping around bobs and napes.
- **Root-tuck bangs & face-framing locks:** Start lock scale inside the main hair shell at `u = 0` (`sc = 1.01 + 0.07 * _smoothstep(0.0, 0.30, u)`) so roots emerge seamlessly instead of poking up above the crown.

---

## 4. Blender 5.3 & Godot 4 Critical Gotchas

1. **Dual-Material Torso (`Front` + `Back`):**
   Never call `bm.to_mesh(mesh)` and append the second material afterwards — Blender clamps
   `material_index` to existing material slots. Always append BOTH `mat_front` and `mat_back`
   to `mesh.materials` and assign `poly.material_index = 1 if is_back else 0` on `mesh.polygons`.
2. **Smooth Shoulder Slope (Zero Football Pads):**
   Start the arm root slightly inward and lower (`shoulder_x - 0.008 * h`, `z_shoulder - 0.036 * h`),
   angle arms down ~60°, and taper the embedded root station (`t = -0.12 -> 0.58 * r_sh`,
   `t = -0.03 -> 0.82 * r_sh`).
3. **Vertex-Group Side Filtering & Sleeve Accessory Naming:**
   When isolating left/right arm or leg weights after `ARMATURE_AUTO`, always test:
   `is_left = o.name.endswith("_L") or "_L_" in o.name`
   **Never** use `"_L" in o.name` — names like `*_LegSkin_R` falsely match `"_L"` and lose all
   right-leg skinning! Also include `_Sleeve_` (with trailing underscore) in any skinned sleeve
   attachment name (`*_Sleeve_Armband_L`, `*_Sleeve_CuffJade_R`) so `is_arm` isolates its arm weights cleanly.
4. **Painted Inner-Collar UV Trimming:**
   If an upper-garment front texture draws a rounded inner back-collar at the very top (`v > 0.90`),
   clamp/scale torso `v` (`loop.uv.y = min(0.89, loop.uv.y * 0.93)`) so the V-neck/shirt collar
   meets the 3D neck cleanly without a painted crescent artifact.
5. **sRGB vs. Linear Color Parity:**
   PNG textures load as `sRGB`, while Blender `Principled BSDF` RGB tuples are **linear**.
   Convert any matching flat material colors via exact sRGB-to-linear transfer (`srgb(r, g, b)`).
6. **Blender 5.3 Removed `Scene.node_tree`:**
   Do not build Blender compositor graphs with `scene.node_tree` in Blender 5.3; apply any
   post-render color tweaks using system `python3` + Pillow instead.
7. **Godot 4 Import & Shading:**
   - Every newly added `.glb` must be registered once via `godot --headless --import --path ...`.
   - Prefix materials with `PSX3DS_` and keep `DIFFUSE_BURLEY` (zero `metallic` on cloth/skin,
     but preserve `metallic` on `Brass`/`Badge`/`Gold` accessories; never force `DIFFUSE_TOON` or
     heavy cartoon outlines on semi-realistic faces).
