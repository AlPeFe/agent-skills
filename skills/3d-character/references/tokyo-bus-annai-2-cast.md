# Tokyo Bus Annai 2 cast & crowd reference (3DS / point-5 canon)

Companion to `3d-character` skill. Use this when casting a Tokyo Bus Annai 2 reboot:
who rides/walks/drives, what they wear in 2005 Tokyo, how to vary them without cloning,
and how to spend triangles across hero NPCs, crowd cards and bus interior passengers.

> **Canon reminder:** all named/foreground humans follow the point-5 look: semi-chibi
> ~4.6–4.9 heads, sculpted realistic-semi-real anime face, continuous body with zero ball
> joints, hand-painted 512–1024 maps, `DIFFUSE_BURLEY` (no cel shading, no ink outlines).
> The old Pokémon-style cel-shaded characters (section 6 of the old README) are deprecated.

---

## 1. Roster for a Tokyo Bus Annai 2 slice

Casting rule: every route slice should have **6–10 hero archetypes** (full 3D, 2.5–5k tris)
plus **crowd variants** (low-LOD 3D or billboards). Mix gender, age, build, palette and
props. Never put two identical NPCs within 10 m on the same sidewalk.

| Archetype | Role / where | Silhouette & outfit (2005) | Palette | Props |
| :--- | :--- | :--- | :--- | :--- |
| **Toei bus driver (player / hero crew)** | Cockpit, terminal, driver's seat | Navy or blue-grey trousers + light-blue/white shirt (short or long sleeve), navy jacket/vest optional, peaked cap with badge, white gloves, name tag, black shoes | Navy `#1f2a44`, sky `#9fc0dc`, white, brass | Ticket machine, steering wheel, clipboard, cap |
| **Bus guide / announcer (salute)** | Terminal, stop, poster NPC | Tailored navy uniform with jade/teal piping, gold buttons, pillbox/peaked cap with centred gold emblem, white gloves, clipboard/timetable | Navy, jade `#2f6f66`, gold `#c9a23a`, white | Clipboard, timetable, armband, cap |
| **Salaryman (office worker)** | Station, avenida, bus stop | Charcoal/navy suit, white shirt, dark tie, leather shoes, briefcase or shoulder bag, short neat hair | Charcoal, navy, white, burgundy tie | Briefcase, folded newspaper, phone (2005 flip phone) |
| **Office lady (OL)** | Station, shopping street, bus | Camel/beige coat or cardigan over cream blouse, knee skirt/trousers, pumps, tote bag, bob hair | Camel, cream, black, muted pink | Tote bag, umbrella |
| **High-school student (kōkōsei)** | Station, streets, bus | Navy blazer with gold buttons/crest, striped tie, charcoal trousers, loafers, school bag | Navy, charcoal, white, gold | Satchel, umbrella |
| **Schoolgirl** | Station, shopping streets | Navy sailor blazer/skirt, red/blue ribbon, knee socks, loafers, school bag | Navy, white, red/blue ribbon | Bag, hair ribbon |
| **Housewife / shopper** | Shotengai, market, bus stop | Olive/beige cardigan, cream blouse, indigo trousers/skirt, flat shoes, tote or shopping basket | Olive, cream, indigo, warm grey | Tote/basket, umbrella, shopping bag |
| **Elderly man (ojīsan)** | Park, shitamachi, bus stop | Oatmeal tweed/knit jacket, teal polo, taupe trousers, flat cap or grey layered hair, walking stick optional | Oatmeal, teal, taupe, grey | Cane, hat, small bag |
| **Elderly woman (obāsan)** | Shotengai, temple, bus | Muted purple/rose cardigan, grey bob, skirt/trousers, comfortable shoes | Muted rose, lavender, grey, cream | Handbag, shopping trolley |
| **Child (elementary)** | Park, school gate, bus with parent | Yellow/red cap or backpack (randoseru), white shirt/polo, shorts/skirt, sneakers, bright backpack | Yellow, red, navy, white | Randoseru, cap |
| **Construction worker** | 工事中 site, alley | Navy work jacket, grey/blue cargo trousers, white helmet, reflective harness, boots | Navy, grey, safety yellow | Helmet, cone/flag |
| **Shop staff / konbini clerk** | Storefront, konbini | Uniform polo/vest with brand-like stripes (generic), apron, cap, name tag | Store palette + white | Apron, basket |
| **Taxi driver** | Crown Comfort taxi at rank | Dark trousers, white shirt, dark tie, cap optional | Navy, white | — |
| **Koban officer** | Koban corner | Navy uniform, cap, white gloves, baton/notebook | Navy, white, brass | Notebook |
| **Tourist** | Asakusa, Ueno, Omoide | Casual jacket, backpack, camera, map, shorts/jeans | Khaki, denim, bright accent | Camera, backpack, map |

> Period details: **2005**. Flip phones, foldable maps, paper timetables, umbrellas, school
> randoseru, no modern earbuds/smartphones, no oversized logo streetwear. Colours are
> grounded and slightly desaturated; bright colour only on props (school caps, safety
> vests, umbrellas) like the environment palette rule.

---

## 2. Variation system (anti-clone)

For each archetype define:

- **3 face variants** (face texture swap: eye/eyebrow spacing, jaw width, nose length).
- **3 hair silhouettes** (bob, short layers, bun/ponytail; grey/white for elders).
- **3 outfit colourways** (keeping archetype palette; e.g. salaryman navy/charcoal/grey).
- **2–3 props** (bag, umbrella, cap, newspaper, clipboard) that can be toggled.
- **2 body proportions** (smaller/larger within 4.6–4.9 heads; never chibi/chibi-toy).

Deterministic pick per `npc_id`. Rules:
- No two identical face+hair+outfit combinations on the same screen.
- Do not place two clones within 10 m of each other or side by side at a stop.
- Vary skin tones subtly; avoid plastic uniform skin.
- Prop-level silhouette difference matters more than tiny colour swaps (cap/no cap,
  bag/no bag, umbrella open/closed).
- Keep the same `PSX3DS_*` material setup (`DIFFUSE_BURLEY`, brass metallic, cloth/skin
  metallic 0) so Godot scene controllers do not overwrite them with toon shading.

---

## 3. LOD & crowd budget (learned from TBG decomp)

Tokyo Bus Guide used **low-res billboards** for all pedestrians and for interior bus
passengers (`MOV/FAA/FAB/FAC` texture sets). We keep hero 3D NPCs for gameplay/close-ups
but should imitate that budget ladder:

| Tier | Use | Geometry | Textures | Notes |
| :--- | :--- | :--- | :--- | :--- |
| **Hero** | Bus driver, guide, stop NPCs, story characters | 2.5–5k tris, rigged, idle/walk/salute | 512–1024 face/torso | `3d-character` full pipeline, 4-view QA |
| **Mid** | Walking pedestrians on the route corridor | 1.2–2.5k tris, simplified face/hands, 4–6 bone rig | 256–512 atlas | Can share walk loop; no close-up QA needed |
| **Crowd card** | Background sidewalks, crossing crowds, station | 2 tris billboard, 4–8 directional frames | 128–256 atlas | Alpha-tested, faces camera / snaps 8 directions; fade at distance |
| **Interior passenger** | Bus cabin seats | billboard or simple 200–400 tri torso/head | 128–256 | Seats = 31 slots in TBG; animate low-fps stop-motion during boarding; no face close-up |
| **Driver hands/wheel** | Cockpit view | simple gloved hands + steering wheel | 128 | Camera sits at bus position; wheel yaws with steering |

Other crowd rules:
- Route corridor: 6–15 pedestrians per 100 m of commercial street, 1–3 per 100 m in
  residential alleys. Use crowd cards beyond 25–30 m; hero/mid within 25 m.
- At a bus stop: 0–4 waiting passengers (active stop), with 1–2 hero/mid; idle stand loop
  and subtle variation, no robotic sync.
- Queues at crossings: keep 2–4 m spacing; avoid two cards overlapping in depth.
- Walk speed ~1.2–1.4 m/s; crossing starts only on green pedestrian phase.

---

## 4. Bus interior / scale facts for character placement

- Bus: 10.5 m long × 2.5 m wide × ~3.1 m high; door clear height ~1.85–1.9 m; aisle
  ~0.55–0.65 m; seat pitch ~0.75–0.85 m; seat width ~0.45 m.
- Hero character heights: child ~1.10–1.25 m, teen ~1.50–1.60 m, adult woman ~1.60–1.65 m,
  adult man ~1.70–1.78 m, elderly ~1.55–1.65 m. Point-5 heads: 4.6–4.9 tall.
- At stop, waiting passengers should face the road/left side (Japan drives on the left),
  stand behind the kerb line, and leave the door area clear when the bus arrives.
- Driver cockpit: seat on the **right** side of the bus (left-hand traffic), dashboard and
  ticket machine in front, mirrors visible; the driver's hands/seat must not block the
  view of the road in cockpit camera.

---

## 5. Animation set (minimum)

- `Idle_Stand` (breathing, subtle weight shift) — waiting at stop, shop fronts, queues.
- `Walk_Loop` (32 frames) — sidewalk/crossing; optional `Walk_Fast` for station rush.
- `Salute` / `Guide_Salute` — bus guide/driver greeting at terminal (existing
  `npc_bus_driver_salute` rig can be adapted to point-5 body).
- `Board_Step` / `Alight_Step` — optional, or fake with interior stop-motion.
- `Idle_Talk` / `Look_Around` — optional for stop NPCs.
- Driver `Drive_Loop` (steering sway, gear/handbrake) for cockpit view.

Keep bone names consistent across cast (`Armature`, `Head`, `Hip`, `Spine`, `Arm_L/R`,
`Leg_L/R`, `Ear_*`, `Hair*`) so Godot controllers and animation libraries can be shared.

---

## 6. Cast QA checklist

- [ ] Every hero reads as **one of the archetypes above** and as **2005 Tokyo**, not fantasy
      or modern streetwear.
- [ ] No cel shading, no outline hull, no `DIFFUSE_TOON`; materials prefixed `PSX3DS_`.
- [ ] Face is sculpted (sockets, nose relief, lips, jaw) from front, 3/4 and profile; no
      circle-face anime or sphere head.
- [ ] Zero ball joints, zero shoulder steps, zero wrist/ankle gaps, shoes flat on `Z=0`.
- [ ] No two identical NPCs within 10 m; ≥3 outfit colourways and ≥3 faces per archetype
      in the cast library.
- [ ] Toei driver/guide uniform has cap, badge/emblem, white gloves and name tag; colours
      read at 400×240 from the bus camera.
- [ ] Crowd cards use alpha-cutout with dilated RGB (no black halo), no more than 8
      directional frames; interior passengers use the low-fps stop-motion feel.
- [ ] Godot headless `--import` + `--quit-after 2` clean; character scale matches the stop,
      bus door and sidewalk props.
