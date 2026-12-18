# PhotoCraft changes (branch kaiyou-content, base c0686f6b8)

Apply with `git am 0001-*.patch` (or `git apply kaiyou.patch`).

## What changed
File > New gets a "Content Creation" tab after the standard ones:
Video Thumbnail 1280 x 720, Square Post 1080 x 1080, Portrait Post 1080 x 1350, Story or Short 1080 x 1920,
Album Cover 3000 x 3000, Profile Header 1500 x 500 (X header size), Channel Banner 2560 x 1440,
Game Texture 1024 / 2048 / 4096. Cover and textures keep their exact pixels whatever the print resolution.
(crates/ui-egui/src/dialogs/new_doc_ui.rs; test in new_doc_ui/tests.rs.)

## Already in PhotoCraft (no change needed)
- Your own presets: any card can be adjusted and saved on the Saved tab; Export As saves named export presets.
- TGA export exists (Export As > TGA, 24/32-bit). For CS2 skins: open a Game Texture card, then Export As > TGA
  and save that as an export preset, e.g. "Texture TGA 32-bit".
- Low-end PCs: Preferences > Performance rendering mode Auto / GPU / CPU and GPU backend choice; `--safe-gpu`
  start flag forces the CPU path; `WGPU_BACKEND` is honoured.
- Legibility: Preferences > Interface UI Scale and UI Font Size.

## Tests
- NOT compiled or run here: photocraft-ui-egui is too slow to build on this 2-core machine. Before shipping run
  `cargo test -p photocraft-ui-egui content_creation_cards_create_their_exact_pixels` and `cargo fmt --check`.
- Note: rust-toolchain.toml pins Rust 1.100.0; on machines without it, `RUSTUP_TOOLCHAIN=stable` (1.95+) works.

## Build on Windows
git clone https://github.com/storytold/photocraft && cd photocraft && git checkout c0686f6b8
git am <path>\craft-patches\photocraft\0001-*.patch
cargo build --release -p photocraft
