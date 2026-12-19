# Skin Studio (CS2 weapon skins)

A lightweight native window for making Counter-Strike 2 weapon-finish textures. Open it with
`/skinstudio` (or `/skins`) or the rail button. Engine: `nova/skins.py`. Window: `nova/skinstudio.py`.
Requires Pillow (`pip install Pillow`). numpy is optional: it makes some patterns faster, improves normal maps
and turns on the 3D view.

## Workflow
1. Select **Weapon model**. Five original meshes work offline for concept previews. For the actual UVs choose **Download Workshop models** once per profile and select a Workshop weapon. [Valve provides the geometry](https://www.counter-strike.net/workshop/workshopresources). The tested archive has 35 OBJ files. To transfer a project, download the pack in the receiving profile too. You can also load your own UV-mapped OBJ. Choose a material and a seeded pattern to add editable layers. Undo reverses a preset in one step. Export includes a clean artwork PNG without branding or UV guides. The reference sheet is separate. Verify the final TGA in the Workshop editor.
2. Add layers: Solid Fill, Linear/Radial Gradient, Pattern (Woodland Camo, Digital Camo, Tiger Stripe, Hex Grid,
   Carbon Fiber, Noise, Marble, Paint Splatter - all procedural and seedable), Image (your own art, copied into
   the project), Text (any .ttf/.otf font).
   Each layer has opacity, blend mode (Normal, Multiply, Screen, Overlay, Add), transform (offset, scale,
   rotation; drag on the canvas to move), a mask (Rectangle, UV Islands, Outside UV Islands, with feather), and
   can be hidden, locked and reordered.
3. Each layer **Affects** one map: Base Color, Durability (Alpha), Material / Patina Mask, Roughness,
   Height (Normal Map) or Pearlescent Mask.
4. Pick the finish style and texture size (1024 / 2048 / 4096) and press **Export**.

## What gets exported
| Finish style | Files |
|---|---|
| Custom Paint Job | `basecolor` (32-bit with alpha = durability only when Durability layers exist) |
| Gunsmith | `basecolor` + `material_mask` (black = paint that wears off, white = metal / patina) |
| Patina | `basecolor` + `patina_mask` (white = your patina material) |
| Hydrographic, Spray-Paint | `pattern` |
| Anodized Multicolored / Airbrushed | `pattern` + `pbn_mask` (red = where the finish appears) |
| Any style, when layers use them | `roughness`, `pearlescent_mask`, `normal` (Sobel from Height layers) |

Plus a one-page PNG contact sheet with every map and five approximate wear levels.

* TGA, uncompressed, power-of-two, bottom-left origin (the classic layout every loader reads).
* UV padding (bleed) grows the island edge colors outward so mipmaps don't show seams.
* Pattern encoding (configurable): **RGB Channels** - black = color 1, red = color 2, green = color 3,
  blue = color 4 - or **Gray Levels** 0 / 85 / 170 / 255. Valve's CS2 page says the pattern stores three images
  in R, G and B but does not spell out the order; RGB follows the CS:GO-era convention. If Workshop Tools shows
  other colors, switch the encoding. You design with your 4 colors; export snaps each pixel to the nearest one.
* Normal map green is +Y (OpenGL style) by default; tick "Flip Green" for DirectX style.
* Exports never overwrite. The file naming pattern is set in Settings (tokens `{name} {style} {map} {ver} {size}`,
  default `{name}_{style}_v{ver}_{map}`); without `{ver}`, later exports get `_v002`, `_v003`, ...

## Getting it into CS2
Open CS2 -> Workshop Tools -> Workshop item tools (Workshop Item Editor), pick the weapon and finish style, click
the folder icon next to a texture slot (it opens `items/assets/paintkits/workshop`), copy the TGAs there and select
them. For UV-baked textures use texture scale 1, offsets 0, rotation 0 and tick "ignore weapon size scale".
Check every wear level and seed in Workshop Tools: the wear view in Skin Studio is approximate.
Valve requires that you own the rights to your art - original designs only, no copyrighted logos, brands or
characters.

## Settings (gear button; stored in `~/KaiYou/data/skinstudio.json`)
Default texture size, UV padding, autosave interval (or off), preview quality (Low 512 / Medium 768 / High 1024 -
use Low on older PCs), UI scale (90-150%), accent color, export folder (empty = the project's `export` folder) and
the file naming pattern.

## Performance
Layer rendering runs on a worker thread. While you drag a slider or a layer, a half-resolution draft renders;
when you let go (or pause for 400 ms) the full preview resolution renders. Full texture size is only used on
export (also on a worker thread). Rendered layers are cached, so opacity or blend tweaks are instant. The 3D view
renders only while you orbit (at most ~15 fps, smaller frames) and once when you let go. It caches the converted
texture and mesh face normals, ignores fully offscreen faces before pixel rasterization, and discards obsolete
orbit frames. Large imported meshes automatically use a smaller viewport frame; the face count is shown in the
preview. For high-detail modeling, use Blender rather than treating this fast texture-alignment preview as a
full 3D editor. KaiYou's `/model3d` and `/blender render` workflows use the mainstream Blender application
headlessly. To select a portable/custom Blender install, set `KAIYOU_BLENDER_PATH` to its `blender.exe` or the
folder containing it before launching KaiYou; normal PATH and installed-app discovery remain as fallbacks.

## Commands
`/skin new <name> [1024|2048|4096]`, `/skin camo <name> [seed]`, `/skin list`, `/skin export <name> [style]`,
`/skin help`. Projects live in `~/KaiYou/exports/skins/<name>/` (`project.json` + `layers/*.png`).

## Tests
`python3 -m pytest tests/test_skins.py` (engine). Window + screenshots:
`xvfb-run -a -s "-screen 0 1400x900x24" /usr/bin/python3.12 tests/test_skins.py` -> `tests/screens/skinstudio_*.png`.
