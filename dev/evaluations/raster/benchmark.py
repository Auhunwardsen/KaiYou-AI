"""Compare KaiYou's NumPy pixel selection with an isolated native rasterizer."""

import argparse
import ctypes
import itertools
import math
from pathlib import Path
import statistics
import sys
import time
import tracemalloc

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "kaiyou-app"))
from kaiyou import skins


WINNER = np.dtype([("tri", "<i4"), ("key", "<u4"), ("weights", "<f4", 3)], align=True)


def load_native(path):
    library = ctypes.CDLL(str(path.resolve()))
    native = library.raster_winners
    native.restype = None
    native.argtypes = (
        np.ctypeslib.ndpointer(dtype=np.int64, ndim=1, flags=("C_CONTIGUOUS", "ALIGNED")),
        ctypes.c_size_t,
        np.ctypeslib.ndpointer(dtype=np.float32, ndim=2, flags=("C_CONTIGUOUS", "ALIGNED")),
        np.ctypeslib.ndpointer(dtype=np.int64, ndim=2, flags=("C_CONTIGUOUS", "ALIGNED")),
        ctypes.c_size_t,
        ctypes.c_size_t,
        ctypes.c_size_t,
        np.ctypeslib.ndpointer(dtype=WINNER, ndim=1, flags=("C_CONTIGUOUS", "ALIGNED", "WRITEABLE")),
    )
    return native


def native_winners(native, geometry):
    indices, triangles, bounds, width, height = geometry
    count = len(triangles)
    if (triangles.shape != (count, 10) or bounds.shape != (count, 4)
            or count > np.iinfo(np.int32).max or indices.ndim != 1
            or width < 1 or height < 1 or width * height > sys.maxsize // WINNER.itemsize):
        raise ValueError("invalid raster buffer dimensions")
    if indices.size and (indices.min() < 0 or indices.max() >= count):
        raise ValueError("triangle index out of range")
    if (np.any(bounds[:, (0, 2)] < 0) or np.any(bounds[:, (1, 3)] >= (width, height))
            or np.any(bounds[:, (0, 2)] > bounds[:, (1, 3)])):
        raise ValueError("raster bounds exceed output dimensions")
    if not np.isfinite(triangles).all() or np.any(triangles[indices, -1] == 0):
        raise ValueError("invalid projected triangles")
    output = np.empty(width * height, dtype=WINNER)
    native(indices, len(indices), triangles, bounds, count, width, height, output)
    pixels = np.flatnonzero(output["tri"] >= 0)
    return pixels, output[pixels]


def numpy_winners(geometry):
    """Reference matching the CPU renderer's candidate and stable winner selection."""
    indices, triangles, bounds, width, _ = geometry
    x0, x1, x2, y0, y1, y2, z0, z1, z2, area = triangles.T
    xmin, xmax, ymin, ymax = bounds.T
    tri, px, py = skins._span_pixels(indices, x0, x1, x2, y0, y1, y2, xmin, xmax, ymin, ymax)
    fx, fy = px.astype(np.float32) + 0.5, py.astype(np.float32) + 0.5
    w0 = ((x1[tri] - fx) * (y2[tri] - fy) - (x2[tri] - fx) * (y1[tri] - fy)) / area[tri]
    w1 = ((x2[tri] - fx) * (y0[tri] - fy) - (x0[tri] - fx) * (y2[tri] - fy)) / area[tri]
    w2 = 1.0 - w0 - w1
    inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
    tri, px, py = tri[inside], px[inside], py[inside]
    w0, w1, w2 = w0[inside], w1[inside], w2[inside]
    if not tri.size:
        return np.empty(0, np.int64), np.empty(0, WINNER)
    depth = w0 * z0[tri] + w1 * z1[tri] + w2 * z2[tri]
    pixels = py * width + px
    zlo, zhi = float(depth.min()), float(depth.max())
    keys = ((depth - zlo) * (4_194_303.0 / max(zhi - zlo, 1e-9))).astype(np.int64)
    order = np.argsort((pixels << 22) | keys, kind="stable")
    sorted_pixels = pixels[order]
    keep = np.empty(order.size, dtype=bool)
    keep[0] = True
    np.not_equal(sorted_pixels[1:], sorted_pixels[:-1], out=keep[1:])
    win = order[keep]
    winners = np.empty(win.size, dtype=WINNER)
    winners["tri"] = tri[win]
    winners["key"] = keys[win]
    winners["weights"] = np.column_stack((w0[win], w1[win], w2[win]))
    return pixels[win], winners


def projected_geometry(mesh, width, height, yaw, pitch, cull):
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    rotation = np.array([[cy, 0, sy], [sp * sy, cp, -sp * cy], [-cp * sy, sp, cp * cy]], dtype=np.float32)
    projected = mesh["V"] @ rotation.T
    low, high = projected[:, :2].min(axis=0), projected[:, :2].max(axis=0)
    span = np.maximum(high - low, 1e-6)
    scale = 0.9 * min(width / span[0], height / span[1])
    center = (low + high) / 2
    x = (projected[:, 0] - center[0]) * scale + width / 2
    y = -(projected[:, 1] - center[1]) * scale + height / 2
    z = -projected[:, 2]
    faces = mesh["F"]
    x0, x1, x2 = x[faces].T
    y0, y1, y2 = y[faces].T
    area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    visible = (np.abs(area) > 1e-9) & ((area < 0) if cull else True)
    triangles = np.column_stack((x[faces], y[faces], z[faces], area))[visible]
    xmin = np.clip(np.floor(triangles[:, :3].min(axis=1)), 0, width - 1)
    xmax = np.clip(np.ceil(triangles[:, :3].max(axis=1)), 0, width - 1)
    ymin = np.clip(np.floor(triangles[:, 3:6].min(axis=1)), 0, height - 1)
    ymax = np.clip(np.ceil(triangles[:, 3:6].max(axis=1)), 0, height - 1)
    bounds = np.column_stack((xmin, xmax, ymin, ymax)).astype(np.int64)
    return np.arange(len(triangles), dtype=np.int64), triangles, bounds, width, height


def grid(subdivisions, layers):
    points = np.linspace(-1, 1, subdivisions + 1)
    verts, faces = [], []
    for layer in range(layers):
        start = len(verts)
        for y in points:
            for x in points:
                verts.append((x, y * 0.62, 0.07 * np.cos(3 * x) * np.sin(4 * y) - 0.045 * layer))
        for row in range(subdivisions):
            for col in range(subdivisions):
                a = start + row * (subdivisions + 1) + col
                b = a + 1
                c = a + subdivisions + 1
                d = c + 1
                faces.extend([(a, b, c, -1, -1, -1), (b, d, c, -1, -1, -1)])
    return skins.prepare_mesh3d({"v": verts, "vt": [], "tris": faces})


def flat_and_thin_mesh():
    rng = np.random.default_rng(726)
    verts, faces = [], []
    for face in range(90):
        x, y, z = rng.uniform(-1.0, 1.0, 3)
        dx, dy = rng.uniform(-0.5, 0.5, 2)
        if face % 3 == 0:
            corners = [(x, y, z), (x + dx, y, z), (x + 0.75 * dx, y + dy, z)]
        elif face % 3 == 1:
            corners = [(x, y, z), (x + dx, y + dy, z + 0.1), (x + 2 * dx + 0.001, y + 2 * dy, z + 0.2)]
        else:
            corners = [(x, y, z), (x + dx * 0.01, y + dy * 0.01, z), (x - dx * 0.01, y + dy * 0.01, z)]
        index = len(verts)
        verts.extend(corners)
        faces.append((index, index + 1, index + 2, -1, -1, -1))
    return skins.prepare_mesh3d({"v": verts, "vt": [], "tris": faces})


def depth_ties():
    verts, faces = [], []
    for z in (0.0, 3e-8, -3e-8, -0.3):
        a, b, c, d = range(len(verts), len(verts) + 4)
        verts.extend([(-1, -1, z), (1, -1, z), (-1, 1, z), (1, 1, z)])
        faces.extend([(a, b, c, -1, -1, -1), (b, d, c, -1, -1, -1)])
    return skins.prepare_mesh3d({"v": verts, "vt": [], "tris": faces})


def peak_mib(run, geometry):
    tracemalloc.start()
    try:
        run(geometry)
        return tracemalloc.get_traced_memory()[1] / (1024 ** 2)
    finally:
        tracemalloc.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dll", type=Path, help="path to the compiled Rust pilot DLL")
    parser.add_argument("--check-only", action="store_true", help="verify exact parity without timing")
    args = parser.parse_args()
    if sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8:
        parser.error("this pilot requires 64-bit Windows")
    native = load_native(args.dll)

    def run_native(geometry):
        return native_winners(native, geometry)

    fixtures = [
        ("400x300, 288 faces", grid(12, 1), 400, 300),
        ("400x300, 3,200 faces", grid(40, 1), 400, 300),
        ("600x450, 4,608 overlapping faces", grid(24, 4), 600, 450),
        ("160x120, flat and thin faces", flat_and_thin_mesh(), 160, 120),
        ("180x140, depth ties", depth_ties(), 180, 140),
    ]
    count = 0
    for name, mesh, width, height in fixtures:
        for (yaw, pitch), cull in itertools.product(((0.0, 0.0), (0.6, 0.3), (2.8, -0.1)), (False, True)):
            geometry = projected_geometry(mesh, width, height, yaw, pitch, cull)
            pixels, winners = numpy_winners(geometry)
            native_pixels, native_result = run_native(geometry)
            np.testing.assert_array_equal(native_pixels, pixels, err_msg=name)
            np.testing.assert_array_equal(native_result["tri"], winners["tri"], err_msg=name)
            np.testing.assert_array_equal(native_result["key"], winners["key"], err_msg=name)
            np.testing.assert_array_equal(native_result["weights"].view(np.uint32), winners["weights"].view(np.uint32),
                                          err_msg=name)
            count += 1
    print(f"PASS: exact pixels, face indices, quantized depth, and weight bits across {count} configurations.")
    if args.check_only:
        return
    paths = (numpy_winners, run_native)
    for name, mesh, width, height in fixtures[:3]:
        geometry = projected_geometry(mesh, width, height, 0.6, 0.3, False)
        samples = [[], []]
        for iteration in range(15):
            for index in ((0, 1) if iteration % 2 else (1, 0)):
                start = time.perf_counter_ns()
                paths[index](geometry)
                samples[index].append((time.perf_counter_ns() - start) / 1e6)
        py_ms, rs_ms = map(statistics.median, samples)
        py_peak, rs_peak = (peak_mib(path, geometry) for path in paths)
        print(f"{name}: NumPy {py_ms:.2f} ms / {py_peak:.2f} MiB, "
              f"Rust {rs_ms:.2f} ms / {rs_peak:.2f} MiB ({py_ms / rs_ms:.2f}x).")


if __name__ == "__main__":
    main()
