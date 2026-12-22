#![cfg_attr(minimal_crt, no_std)]

#[cfg(minimal_crt)]
#[panic_handler]
fn panic(_info: &core::panic::PanicInfo) -> ! {
    extern "C" {
        fn abort() -> !;
    }
    unsafe { abort() }
}

#[cfg(minimal_crt)]
#[no_mangle]
static _fltused: i32 = 0;

#[repr(C)]
#[derive(Clone, Copy)]
struct Winner {
    tri: i32,
    key: u32,
    weights: [f32; 3],
}

fn ceil_to_int(value: f64) -> i64 {
    let rounded = value as i64;
    rounded + i64::from(value > rounded as f64)
}

fn floor_to_int(value: f64) -> i64 {
    let rounded = value as i64;
    rounded - i64::from(value < rounded as f64)
}

fn fragments<F: FnMut(usize, usize, f32, [f32; 3])>(
    indices: &[i64],
    vertices: &[[f32; 10]],
    bounds: &[[i64; 4]],
    width: usize,
    mut consume: F,
) {
    for &id in indices {
        let tri = id as usize;
        let [x0, x1, x2, y0, y1, y2, z0, z1, z2, area] = vertices[tri];
        let [xmin, xmax, ymin, ymax] = bounds[tri];
        let extent =
            (x0.max(x1).max(x2) - x0.min(x1).min(x2)).max(y0.max(y1).max(y2) - y0.min(y1).min(y2));
        let margin = (0.3f32 + 2e-4f32 * extent) as f64;
        let edges =
            [(x0, y0, x1, y1), (x1, y1, x2, y2), (x2, y2, x0, y0)].map(|(xa, ya, xb, yb)| {
                let dy = yb - ya;
                let flat = dy > -1e-9 && dy < 1e-9;
                (
                    xa as f64,
                    ya as f64,
                    (xb - xa) as f64,
                    if flat { 1.0 } else { (1.0f32 / dy) as f64 },
                    flat,
                )
            });
        for py in ymin..=ymax {
            let bottom = py as f64 + (0.5 - margin);
            let top = py as f64 + (0.5 + margin);
            let mut low = f64::INFINITY;
            let mut high = f64::NEG_INFINITY;
            for &(xa, ya, dx, reciprocal, flat) in &edges {
                let (first, last) = if flat {
                    if !(ya >= bottom && ya <= top) {
                        continue;
                    }
                    (0.0, 1.0)
                } else {
                    let t0 = (bottom - ya) * reciprocal;
                    let t1 = (top - ya) * reciprocal;
                    let (first, last) = (t0.min(t1), t0.max(t1));
                    if last < 0.0 || first > 1.0 {
                        continue;
                    }
                    (first.clamp(0.0, 1.0), last.clamp(0.0, 1.0))
                };
                let first = xa + first * dx;
                let last = xa + last * dx;
                low = low.min(first.min(last));
                high = high.max(first.max(last));
            }
            if !(low.is_finite() && high.is_finite()) {
                continue;
            }
            let left = ceil_to_int(low - 0.5 - margin).max(xmin);
            let right = floor_to_int(high - 0.5 + margin).min(xmax);
            let fy = py as f32 + 0.5;
            for px in left..=right {
                let fx = px as f32 + 0.5;
                let w0 = ((x1 - fx) * (y2 - fy) - (x2 - fx) * (y1 - fy)) / area;
                let w1 = ((x2 - fx) * (y0 - fy) - (x0 - fx) * (y2 - fy)) / area;
                let w2 = 1.0 - w0 - w1;
                if w0 >= -1e-4 && w1 >= -1e-4 && w2 >= -1e-4 {
                    let depth = w0 * z0 + w1 * z1 + w2 * z2;
                    let pixel = py as usize * width + px as usize;
                    consume(tri, pixel, depth, [w0, w1, w2]);
                }
            }
        }
    }
}

#[no_mangle]
unsafe extern "C" fn raster_winners(
    indices: *const i64,
    index_count: usize,
    vertices: *const [f32; 10],
    bounds: *const [i64; 4],
    triangle_count: usize,
    width: usize,
    height: usize,
    output: *mut Winner,
) {
    // The standalone ctypes caller owns all storage and supplies the verified lengths.
    let indices = unsafe { core::slice::from_raw_parts(indices, index_count) };
    let vertices = unsafe { core::slice::from_raw_parts(vertices, triangle_count) };
    let bounds = unsafe { core::slice::from_raw_parts(bounds, triangle_count) };
    let output = unsafe { core::slice::from_raw_parts_mut(output, width * height) };
    output.fill(Winner {
        tri: -1,
        key: u32::MAX,
        weights: [0.0; 3],
    });
    let mut low = f32::INFINITY;
    let mut high = f32::NEG_INFINITY;
    fragments(indices, vertices, bounds, width, |_, _, depth, _| {
        low = low.min(depth);
        high = high.max(depth);
    });
    let scale = (4_194_303.0 / (high as f64 - low as f64).max(1e-9)) as f32;
    fragments(
        indices,
        vertices,
        bounds,
        width,
        |tri, pixel, depth, weights| {
            let key = ((depth - low) * scale) as u32;
            if key < output[pixel].key {
                output[pixel] = Winner {
                    tri: tri as i32,
                    key,
                    weights,
                };
            }
        },
    );
}
