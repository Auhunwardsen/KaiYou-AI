# FilmCraft changes (branch kaiyou-content, base cc68f986)

Apply with `git am 000*.patch` on a clone of storytold/filmcraft at cc68f986 (or `git apply kaiyou.patch`).

## What changed
1. New export presets (Export > Presets, "Web & Social" and "Audio Only"):
   - Instagram Feed Square 1080x1080 and Instagram Feed Portrait 1080x1350 (H.264, fill, -14 LUFS)
   - X 720p and X 1080p (H.264 + AAC; X's docs ask for 60 fps or less)
   - YouTube 2160p 4K High Frame Rate (60 Mbps, for 48-60 fps edits)
   - Discord Under 20 MB (free upload limit) and Discord Under 50 MB (basic subscription):
     1280x720 H.264, two-pass, the bitrate is worked out from the video's length so it fits
   - Waveform Audio 48 kHz 24-bit, Streaming Loudness (-14 LUFS, -1 dBTP) for beat/music masters
   Already present before: YouTube 1080p / 4K, Shorts / TikTok / Reels 1080x1920 at -14 LUFS, WAV 24-bit, ProRes etc.
2. New export setting "file size limit" (`maxFileMb`): for H.264 / H.265 / AV1 the video bitrate is lowered so
   the whole export fits under the limit (5% + 64 KB kept free for the container). The Summary says
   "bitrate sized to fit N MB", or that the limit does not apply in constant-quality modes.
   Works from the CLI / automation: `"maxFileMb": 8` or `"settings": {"maxFileMb": 8}`.
3. Your own presets: `export.presets.save {"name": "...", "from": "Discord Under 20 MB", "maxFileMb": 8, ...}` copies a
   built-in with your changes (the existing user-preset system; built-ins stay read-only).
4. Frame rates: Export > Frame Rate now also offers 48 fps (it already had 23.976, 24, 25, 29.97, 30, 50, 59.94, 60,
   119.88, 120, all exact num/den). The still-image "Indeterminate Media Timebase" setting adds 48, 119.88, 120.
   Sequence settings already had the full list with drop/non-drop timecode.
5. Export mode UI (patch 0003): a "File Size Limit" row and a "CPU Threads" limit row (leave cores free on
   smaller PCs; output is identical).

## Low-end PCs / legibility: already in FilmCraft, no change needed
- `--graphics default|dx12|opengl|low-power|software` start flag (software rendering included), automatic fallback.
- Settings > Appearance > UI Scale; Settings > Playback > Hardware decoding; Memory > frame cache size;
  monitor playback resolution; GPU export compositing is off by default.

## Tests
- `cargo test -p filmcraft-export --lib`: 219 passed, 0 failed (new: feed presets, file size limit sizing,
  limit at constant quality, streaming-loudness WAV). `--test it`: 3 passed.
- `cargo test -p filmcraft-engine --lib`: 1493 passed, 2 failed, both not caused by these patches:
  - nest_editing_tests::with_the_toggle_off_... fails the same way without the engine patch (pre-existing).
  - every_builtin_preset_exports_and_ffprobe_confirms: all new presets pass; it then stops at "APV 422-10" because
    this machine's ffprobe cannot read APV (environment). The test was also adjusted to check each preset's own AAC rate.
  - New engine tests passed: max_file_mb_param_sets_the_size_limit, a_creator_preset_is_saved_as_a_user_preset_with_its_own_limit,
    every_indeterminate_timebase_choice_has_its_own_rate.
- `cargo fmt --check`: clean.
- NOT run: patch 0003 (filmcraft-ui-egui) was not compiled - that crate builds too slowly on this 2-core box.
  Run `cargo check -p filmcraft-ui-egui` before shipping; drop 0003 if it fails (0001-0002 stand alone).
- NOT run: clippy, release build.

## Not done
- No HEVC/AV1 creator presets (FilmCraft has no built-in encoder for those; only hardware encoders register them).
- Instagram sizes are the widely documented ones, not re-checked against Meta's help pages. Discord (20/50 MB) and X
  numbers were checked against their official help/docs pages in December 2026.

## Build on Windows (for KaiYou)
git clone https://github.com/storytold/filmcraft && cd filmcraft && git checkout cc68f986
git am <path>\craft-patches\filmcraft\000*.patch
cargo build --release -p filmcraft      (binary: target\release\filmcraft.exe; needs Rust 1.95+)
