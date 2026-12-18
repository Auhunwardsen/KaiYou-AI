"""Blender background benchmark using only an available NVIDIA GPU."""
from pathlib import Path
import sys
import runpy
import bpy

prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ("OPTIX", "CUDA"):
    prefs.compute_device_type = backend
    prefs.refresh_devices()
    for device in prefs.devices:
        device.use = device.type == backend
    selected = [d.name for d in prefs.devices if d.use]
    if selected:
        break
else:
    raise RuntimeError("No compatible NVIDIA GPU for this benchmark")
print("Selected", backend, selected, flush=True)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete()
runpy.run_path(str(Path(__file__).with_name("pad_controller.py")))
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "GPU"
scene.cycles.samples = 16
scene.cycles.use_denoising = True
scene.render.resolution_percentage = 100
scene.render.resolution_x, scene.render.resolution_y = 960, 720
bpy.ops.mesh.primitive_plane_add(size=80)
ground = bpy.data.materials.new("Slate")
ground.diffuse_color = (.022, .028, .055, 1)
bpy.context.object.data.materials.append(ground)
for pos, energy, color in [((-3,-4,7),920,(1,.92,.85)), ((4,3,5),820,(.45,.68,1)), ((-4,4,2),370,(1,.34,.13))]:
    bpy.ops.object.light_add(type="AREA", location=pos)
    light = bpy.context.object
    light.data.energy, light.data.size, light.data.color = energy, 4, color
    light.rotation_euler = (-light.location).to_track_quat("-Z", "Y").to_euler()
bpy.ops.object.camera_add(location=(4.6,-7,8.7))
scene.camera = cam = bpy.context.object
cam.rotation_euler = (-cam.location).to_track_quat("-Z", "Y").to_euler()
cam.data.lens = 53
scene.render.filepath = str(Path(sys.argv[-1]).resolve())
bpy.ops.render.render(write_still=True)
