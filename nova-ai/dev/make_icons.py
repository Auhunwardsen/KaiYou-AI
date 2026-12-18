"""Draws KaiYou's icon set (original line icons on a 24-unit grid) with cairo and packs them as alpha masks.

Output: icons.bin  = b"KYIC" + u32 header length + JSON header + zlib(alpha bytes)
Header: {"sizes": [...], "icons": {name: {size: [offset, length]}}}
The apps tint a mask with any foreground over any background at runtime (no Pillow, no cairo needed there).
Also writes app logos (.ico + .png) and a preview sheet.
"""
import json
import math
import struct
import sys
import zlib

import cairocffi as cairo

SIZES = [16, 20, 24, 28, 32, 40, 48]
W = 1.75  # stroke width in grid units


def rrect(c, x, y, w, h, r):
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    c.close_path()


def line(c, *pts):
    c.move_to(*pts[0])
    for p in pts[1:]:
        c.line_to(*p)


def circle(c, x, y, r):
    c.new_sub_path()
    c.arc(x, y, r, 0, 2 * math.pi)


# ---- icon drawings: each strokes/fills on a 24x24 grid -------------------------------------------------
def i_chat(c):
    rrect(c, 3.5, 4.5, 17, 12, 3)
    c.stroke()
    line(c, (8, 16.5), (7.5, 20), (12, 16.5))
    c.stroke()


def i_dashboard(c):
    line(c, (4, 20), (20, 20)); c.stroke()
    for x, h in [(6.5, 6), (11, 11), (15.5, 8)]:
        rrect(c, x - 1.6, 17.5 - h, 3.2, h, 0.8); c.stroke()


def i_editor(c):
    rrect(c, 3.5, 5, 17, 14, 2.5); c.stroke()
    line(c, (10.2, 9), (15, 12), (10.2, 15)); c.close_path(); c.fill()


def i_music(c):
    line(c, (9, 17), (9, 5.5), (19, 4), (19, 15.5)); c.stroke()
    line(c, (9, 9), (19, 7.5)); c.stroke()
    for x, y in [(6.6, 17.2), (16.6, 15.7)]:
        c.save(); c.translate(x, y); c.scale(1.25, 1); circle(c, 0, 0, 2.1); c.restore(); c.fill()


def i_craft(c):  # stacked layers
    line(c, (12, 4), (21, 8.5), (12, 13), (3, 8.5)); c.close_path(); c.stroke()
    line(c, (3, 12.5), (12, 17), (21, 12.5)); c.stroke()
    line(c, (3, 16.5), (12, 21), (21, 16.5)); c.stroke()


def i_skins(c):  # texture swatch with a stripe pattern
    rrect(c, 4, 4, 16, 16, 3); c.stroke()
    c.save(); rrect(c, 4, 4, 16, 16, 3); c.clip()
    for k in (-6, 0, 6):
        line(c, (4 + k, 20), (20 + k, 4)); c.stroke()
    c.restore()


def i_create(c):  # four-point spark
    def spark(x, y, r):
        c.move_to(x, y - r)
        c.curve_to(x + r * .15, y - r * .15, x + r * .15, y - r * .15, x + r, y)
        c.curve_to(x + r * .15, y + r * .15, x + r * .15, y + r * .15, x, y + r)
        c.curve_to(x - r * .15, y + r * .15, x - r * .15, y + r * .15, x - r, y)
        c.curve_to(x - r * .15, y - r * .15, x - r * .15, y - r * .15, x, y - r)
        c.close_path()
    spark(10.5, 13.5, 7.5); c.stroke()
    spark(18.5, 5.5, 2.6); c.fill()


def i_cube(c):  # 3D model
    line(c, (12, 3.5), (20, 8), (20, 16.5), (12, 21), (4, 16.5), (4, 8)); c.close_path(); c.stroke()
    line(c, (4, 8), (12, 12.5), (20, 8)); c.stroke()
    line(c, (12, 12.5), (12, 21)); c.stroke()


def i_doctor(c):  # pulse line
    rrect(c, 3.5, 4.5, 17, 15, 3); c.stroke()
    line(c, (6, 12.5), (9, 12.5), (10.5, 9), (13, 16), (14.5, 12.5), (18, 12.5)); c.stroke()


def i_optimize(c):  # gauge
    c.arc(12, 14, 8, math.pi * 0.85, math.pi * 2.15); c.stroke()
    line(c, (12, 14), (16, 9)); c.stroke()
    circle(c, 12, 14, 1.6); c.fill()


def i_clean(c):  # broom
    line(c, (17.5, 3.5), (12.5, 11)); c.stroke()
    line(c, (9, 10), (16, 13.5), (13.5, 20.5), (5, 16.5)); c.close_path(); c.stroke()
    line(c, (9.2, 18.2), (11, 14.5)); c.stroke()


def i_sort(c):  # folder + down arrow
    line(c, (3.5, 7), (3.5, 18.5), (20.5, 18.5), (20.5, 8.5), (11.5, 8.5), (9.5, 5.5), (3.5, 5.5)); c.close_path(); c.stroke()
    line(c, (12, 10.5), (12, 16)); c.stroke()
    line(c, (9.5, 13.5), (12, 16), (14.5, 13.5)); c.stroke()


def i_absorb(c):  # black hole: ring, orbit, core
    c.save(); c.translate(12, 12); c.rotate(-0.45); c.scale(1, 0.38); circle(c, 0, 0, 10); c.restore(); c.stroke()
    circle(c, 12, 12, 4.6); c.fill()


def i_research(c):
    circle(c, 10.5, 10.5, 6); c.stroke()
    line(c, (15, 15), (20, 20)); c.stroke()


def i_undo(c):
    c.arc_negative(12.5, 13, 6.5, math.pi * 0.5, math.pi * 1.25) if False else None
    c.move_to(8, 8.5); c.line_to(14, 8.5)
    c.curve_to(18.5, 8.5, 20, 11.5, 20, 13.5); c.curve_to(20, 16.5, 17.5, 19, 14, 19); c.line_to(9, 19); c.stroke()
    line(c, (11, 5), (7.5, 8.5), (11, 12)); c.stroke()


def i_settings(c):  # sliders
    for y, x in [(6.5, 15), (12, 8.5), (17.5, 13)]:
        line(c, (4, y), (20, y)); c.stroke()
        circle(c, x, y, 2.4)
        c.save(); c.set_operator(cairo.OPERATOR_CLEAR); c.fill_preserve(); c.restore(); c.stroke()


def i_menu(c):
    for y in (7, 12, 17):
        line(c, (4.5, y), (19.5, y)); c.stroke()


def i_attach(c):  # document with plus
    line(c, (13.5, 3.5), (6, 3.5), (6, 20.5), (18, 20.5), (18, 8)); c.stroke()
    line(c, (13.5, 3.5), (13.5, 8), (18, 8)); c.close_path(); c.stroke()
    line(c, (12, 11), (12, 17)); c.stroke(); line(c, (9, 14), (15, 14)); c.stroke()


def i_send(c):
    line(c, (4, 4.5), (20.5, 12), (4, 19.5), (7, 12)); c.close_path(); c.stroke()
    line(c, (7, 12), (13, 12)); c.stroke()


def i_stop(c):
    rrect(c, 6, 6, 12, 12, 2.5); c.fill()


def i_up(c):
    line(c, (6, 14.5), (12, 8.5), (18, 14.5)); c.stroke()


def i_down(c):
    line(c, (6, 9.5), (12, 15.5), (18, 9.5)); c.stroke()


def i_save(c):  # bookmark
    line(c, (6.5, 4), (17.5, 4), (17.5, 20.5), (12, 16.5), (6.5, 20.5)); c.close_path(); c.stroke()


def i_alert(c):
    line(c, (12, 4), (21, 19.5), (3, 19.5)); c.close_path(); c.stroke()
    line(c, (12, 9.5), (12, 14)); c.stroke(); circle(c, 12, 16.8, 1.1); c.fill()


def i_timer(c):
    circle(c, 12, 13.5, 7.5); c.stroke()
    line(c, (10, 3.5), (14, 3.5)); c.stroke()
    line(c, (12, 13.5), (12, 9.5)); c.stroke()


def i_check(c):
    line(c, (5, 12.5), (10, 17.5), (19.5, 7)); c.stroke()


def i_box(c):
    rrect(c, 4.5, 4.5, 15, 15, 3); c.stroke()


def i_boxcheck(c):
    rrect(c, 4.5, 4.5, 15, 15, 3); c.fill()
    c.save(); c.set_operator(cairo.OPERATOR_CLEAR)
    line(c, (8, 12.2), (11, 15.2), (16.5, 9)); c.stroke(); c.restore()


def i_eye(c):
    c.move_to(2.5, 12); c.curve_to(6, 5.5, 18, 5.5, 21.5, 12); c.curve_to(18, 18.5, 6, 18.5, 2.5, 12); c.close_path(); c.stroke()
    circle(c, 12, 12, 2.8); c.fill()


def i_lock(c):
    rrect(c, 5, 10.5, 14, 10, 2.5); c.stroke()
    c.arc(12, 10.5, 4, math.pi, 2 * math.pi); c.stroke()


def i_copy(c):
    rrect(c, 8.5, 8.5, 11.5, 11.5, 2.2); c.stroke()
    line(c, (15.5, 5.5), (15.5, 5), (5.5, 5) , (5, 5.5), (5, 15.5), (5.5, 15.5)); c.stroke()


def i_trash(c):
    line(c, (4, 7), (20, 7)); c.stroke()
    line(c, (9.5, 7), (9.5, 4.5), (14.5, 4.5), (14.5, 7)); c.stroke()
    line(c, (6, 7), (7.2, 20), (16.8, 20), (18, 7)); c.stroke()
    line(c, (10.2, 10.5), (10.5, 16.5)); c.stroke(); line(c, (13.8, 10.5), (13.5, 16.5)); c.stroke()


def i_play(c):
    line(c, (8, 5), (19, 12), (8, 19)); c.close_path(); c.fill()


def i_pause(c):
    rrect(c, 6.5, 5, 3.8, 14, 1); c.fill(); rrect(c, 13.7, 5, 3.8, 14, 1); c.fill()


def i_cut(c):
    circle(c, 7, 17, 2.8); c.stroke(); circle(c, 17, 17, 2.8); c.stroke()
    line(c, (9, 15), (17, 4)); c.stroke(); line(c, (15, 15), (7, 4)); c.stroke()


def i_export(c):
    line(c, (12, 15), (12, 4)); c.stroke(); line(c, (8, 8), (12, 4), (16, 8)); c.stroke()
    line(c, (5, 13), (5, 19.5), (19, 19.5), (19, 13)); c.stroke()


def i_open(c):  # arrow out of a box
    line(c, (13, 4), (20, 4), (20, 11)); c.stroke(); line(c, (20, 4), (11, 13)); c.stroke()
    line(c, (17, 14), (17, 20), (4, 20), (4, 7), (10, 7)); c.stroke()


def i_image(c):
    rrect(c, 3.5, 5, 17, 14, 2.5); c.stroke()
    line(c, (5, 17.5), (10, 12), (13.5, 15.5), (15.5, 13.5), (19, 17)); c.stroke()
    circle(c, 15.5, 9, 1.6); c.fill()


def i_audio(c):
    for x, h in [(5, 4), (8.5, 10), (12, 14), (15.5, 8), (19, 5)]:
        line(c, (x, 12 - h / 2), (x, 12 + h / 2)); c.stroke()


def i_web(c):
    circle(c, 12, 12, 8.5); c.stroke()
    c.save(); c.translate(12, 12); c.scale(0.45, 1); circle(c, 0, 0, 8.5); c.restore(); c.stroke()
    line(c, (3.5, 12), (20.5, 12)); c.stroke()


def i_target(c):
    circle(c, 12, 12, 8.5); c.stroke(); circle(c, 12, 12, 4.5); c.stroke(); circle(c, 12, 12, 1.4); c.fill()


def i_plus(c):
    line(c, (12, 5), (12, 19)); c.stroke(); line(c, (5, 12), (19, 12)); c.stroke()


def i_close(c):
    line(c, (6, 6), (18, 18)); c.stroke(); line(c, (18, 6), (6, 18)); c.stroke()


def i_info(c):
    circle(c, 12, 12, 8.5); c.stroke(); line(c, (12, 11), (12, 16.5)); c.stroke(); circle(c, 12, 7.8, 1.1); c.fill()


def i_cpu(c):
    rrect(c, 6, 6, 12, 12, 2); c.stroke(); rrect(c, 9.5, 9.5, 5, 5, 1); c.fill()
    for k in (9, 12, 15):
        for a, b in [((k, 3), (k, 6)), ((k, 18), (k, 21)), ((3, k), (6, k)), ((18, k), (21, k))]:
            line(c, a, b); c.stroke()


ICONS = {k[2:]: v for k, v in globals().items() if k.startswith("i_") and callable(v)}


def render_mask(fn, px):
    s = cairo.ImageSurface(cairo.FORMAT_A8, px, px)
    c = cairo.Context(s)
    c.scale(px / 24, px / 24)
    w = W if px >= 20 else W * 1.12  # a touch heavier at small sizes so lines stay legible
    c.set_line_width(w)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_source_rgba(0, 0, 0, 1)
    fn(c)
    s.flush()
    stride = s.get_stride()
    data = bytes(s.get_data())
    return b"".join(data[y * stride:y * stride + px] for y in range(px))


def pack(path):
    header = {"sizes": SIZES, "icons": {}}
    blob = bytearray()
    for name, fn in sorted(ICONS.items()):
        header["icons"][name] = {}
        for px in SIZES:
            m = render_mask(fn, px)
            header["icons"][name][str(px)] = [len(blob), len(m)]
            blob += m
    hj = json.dumps(header, separators=(",", ":")).encode()
    with open(path, "wb") as f:
        f.write(b"KYIC" + struct.pack("<I", len(hj)) + hj + zlib.compress(bytes(blob), 9))
    return len(ICONS)


# ---- app logos ---------------------------------------------------------------------------------------
def logo(kind, px):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, px, px)
    c = cairo.Context(s)
    c.scale(px / 64, px / 64)
    rrect(c, 2, 2, 60, 60, 15)
    g = cairo.LinearGradient(0, 2, 0, 62)
    if kind == "kaiyou":
        g.add_color_stop_rgb(0, 0.15, 0.16, 0.19); g.add_color_stop_rgb(1, 0.07, 0.07, 0.09)
    else:
        g.add_color_stop_rgb(0, 1.0, 0.60, 0.20); g.add_color_stop_rgb(1, 0.93, 0.42, 0.06)
    c.set_source(g); c.fill()
    c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND)
    if kind == "kaiyou":
        # a "K" whose arms open into an orbit: KaiYou
        c.set_source_rgb(1.0, 0.54, 0.12)
        c.set_line_width(6.5)
        line(c, (22, 16), (22, 48)); c.stroke()
        line(c, (42, 16), (24, 33), (43, 48)); c.stroke()
        c.set_source_rgb(0.93, 0.93, 0.95)
        circle(c, 45.5, 16.5, 4.2); c.fill()
    else:
        c.set_source_rgb(0.10, 0.07, 0.03)
        c.set_line_width(5.2)
        for x, h in [(15, 12), (24, 26), (33, 36), (42, 20), (51, 10)]:
            line(c, (x - 1, 32 - h / 2), (x - 1, 32 + h / 2)); c.stroke()
    s.flush()
    return s


def write_ico(kind, path):
    import io
    pngs = []
    for px in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        b = io.BytesIO(); logo(kind, px).write_to_png(b); pngs.append((px, b.getvalue()))
    out = struct.pack("<HHH", 0, 1, len(pngs))
    off = 6 + 16 * len(pngs)
    body = b""
    for px, data in pngs:
        out += struct.pack("<BBBBHHII", px % 256, px % 256, 0, 0, 1, 32, len(data), off + len(body))
        body += data
    open(path, "wb").write(out + body)


if __name__ == "__main__":
    out = sys.argv[1]
    n = pack(f"{out}/icons.bin")
    for k in ("kaiyou", "flcompanion"):
        write_ico(k, f"{out}/{k}.ico")
        logo(k, 256).write_to_png(f"{out}/{k}.png")
    # preview sheet at 24 and 48 px, light-on-dark
    names = sorted(ICONS)
    cols = 10
    rows = (len(names) + cols - 1) // cols
    sheet = cairo.ImageSurface(cairo.FORMAT_RGB24, cols * 96, rows * 96)
    c = cairo.Context(sheet)
    c.set_source_rgb(0.063, 0.067, 0.078); c.paint()
    for i, name in enumerate(names):
        x, y = (i % cols) * 96, (i // cols) * 96
        for px, ox in ((24, 14), (48, 42)):
            m = cairo.ImageSurface.create_for_data(bytearray(render_mask(ICONS[name], px)), cairo.FORMAT_A8, px, px, px) \
                if px % 4 == 0 else None
            if m is None:
                continue
            c.set_source_rgb(0.925, 0.925, 0.945)
            c.mask_surface(m, x + ox, y + 14)
        c.set_source_rgb(0.54, 0.55, 0.60); c.select_font_face("DejaVu Sans"); c.set_font_size(10)
        c.move_to(x + 8, y + 84); c.show_text(name)
    sheet.write_to_png(f"{out}/preview.png")
    print(n, "icons")
