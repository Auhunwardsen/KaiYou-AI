from hashlib import sha256
from pathlib import Path

import pytest

from kaiyou import finish_library, skins


pytest.importorskip("PIL")


def test_all_finishes_are_distinct_and_seeded():
    presets = {**finish_library.MATERIALS, **finish_library.PATTERNS}
    hashes = set()
    for preset in presets:
        image = finish_library.render_finish(preset, 192, seed=41)
        assert image.mode == "RGB" and image.size == (192, 192)
        assert len(image.getcolors(maxcolors=192**2)) > 12
        assert max(high - low for low, high in image.getextrema()) >= 20
        pixels = image.tobytes()
        assert pixels == finish_library.render_finish(preset, 192, seed=41).tobytes()
        assert pixels != finish_library.render_finish(preset, 192, seed=42).tobytes()
        hashes.add(sha256(pixels).digest())
    assert len(hashes) == len(presets)


@pytest.mark.parametrize("preset,style,maps", [
    ("brushed-titanium", "gunsmith", {"basecolor", "material_mask", "roughness"}),
    ("ceramic-graphite", "gunsmith", {"basecolor", "material_mask", "roughness"}),
    ("aurora-fold", "custom", {"basecolor"}),
    ("prism-shards", "hydrographic", {"pattern"}),
])
def test_applied_finish_survives_save_and_exports_exact_render(tmp_path, preset, style, maps):
    doc = skins.new_doc("Studio Test", size=1024, style=style)
    former_layer = doc["layers"][0]
    added = finish_library.apply_preset(doc, tmp_path, preset, seed=203)
    assert doc["style"] == style and doc["layers"] == [*added, former_layer]
    assert added[0]["type"] == "image" and all(not layer["locked"] for layer in added)
    image_path = tmp_path / added[0]["params"]["path"]
    assert image_path.parent == tmp_path / "layers"
    skins.save_project(doc, tmp_path)
    saved, _ = skins.load_project(str(tmp_path))
    textures, _, flat = skins.build_maps(saved, folder=tmp_path)
    assert set(textures) == maps

    # Check the full artwork and the actual export pixels, including all edges.
    with skins.Image.open(image_path) as art:
        assert flat.tobytes() == art.tobytes()
        assert not art.text
    result = skins.export(saved, tmp_path, settings={})
    assert len(result["files"]) == len(maps)
    for file, texture in zip(result["files"], textures.values()):
        assert Path(file).suffix == ".tga"
        with skins.Image.open(file) as exported:
            assert exported.mode == texture.mode and exported.size == (1024, 1024)
            assert exported.tobytes() == texture.tobytes()
    if "material_mask" in maps:
        expected_metal = 255 if preset == "brushed-titanium" else 0
        assert textures["material_mask"].getpixel((32, 32)) == (expected_metal,) * 3


def test_unknown_preset_does_not_change_the_project(tmp_path):
    doc = skins.new_doc("Studio Test", size=1024)
    original = doc["layers"].copy()
    with pytest.raises(ValueError, match="Unknown finish preset"):
        finish_library.apply_preset(doc, tmp_path, "missing")
    assert doc["layers"] == original
    assert list(tmp_path.iterdir()) == []


def test_field_runs_the_formula_once_over_the_grid_and_matches_the_per_pixel_loop(monkeypatch):
    import random
    from kaiyou import skins
    if skins.np is None:
        import pytest
        pytest.skip("numpy not installed")
    calls = []

    def formula(x, y, n, m):
        calls.append(1)
        return .5 + .45 * m.sin(20 * x + 7 * y + 4 * n)

    fast = finish_library._field(256, 3, formula)
    assert len(calls) == 1  # the fast path really ran: one call for all 65 536 pixels
    calls.clear()
    monkeypatch.setattr(skins, "np", None)
    slow = finish_library._field(256, 3, formula)
    assert len(calls) == 256 * 256  # the old per-pixel loop
    assert fast.tobytes() == slow.tobytes()
    monkeypatch.undo()
    for preset in ("aurora-fold", "copper-fault", "glacier-contours", "thermal-bloom", "verdigris-tide"):
        a = finish_library._pattern(preset, 192, 9, random.Random(1))
        monkeypatch.setattr(skins, "np", None)
        b = finish_library._pattern(preset, 192, 9, random.Random(1))
        monkeypatch.undo()
        assert a.tobytes() == b.tobytes(), preset


def test_field_falls_back_when_the_formula_cannot_take_arrays():
    import math

    def scalar_only(x, y, n, m):
        return .5 + .4 * math.sin(10 * x + 3 * n)  # math.sin refuses arrays

    img = finish_library._field(64, 1, scalar_only)
    assert img.size == (64, 64) and img.getextrema()[0] != img.getextrema()[1]
