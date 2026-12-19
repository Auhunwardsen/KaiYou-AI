"""Original pad controller for the /model3d run smoke check."""
import bpy


def finish(name, color, metal):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = 0.32
    return mat


def box(pos, dims, material, bevel):
    bpy.ops.mesh.primitive_cube_add(size=1, location=pos)
    obj = bpy.context.object
    obj.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    edge = obj.modifiers.new("Edge", "BEVEL")
    edge.width = bevel
    edge.segments = 5
    bpy.ops.object.modifier_apply(modifier=edge.name)


body = finish("Graphite", (.045, .055, .085), .65)
silver = finish("Titanium", (.48, .52, .59), .88)
amber = finish("Tangerine", (1, .18, .025), .1)
cyan = finish("Aqua", (.025, .64, .62), .1)
ivory = finish("Porcelain", (.8, .82, .76), .1)
box((0, 0, .22), (5.4, 4.15, .44), body, .17)
box((0, 0, .12), (5.36, 4.11, .12), silver, .05)
for i in range(4):
    for j in range(4):
        color = amber if i == j else cyan if i + j == 3 else ivory
        box((i * .92 - 1.94, j * .92 - 1.38, .515), (.81, .81, .22), color, .075)
for j in range(4):
    y = 1.38 - .92 * j
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=.33, depth=.39, location=(1.91, y, .62))
    bpy.context.object.data.materials.append(silver)
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=.30, depth=.03, location=(1.91, y, .825))
    bpy.context.object.data.materials.append(body)
    box((1.91, y + .15, .844), (.047, .23, .015), amber, .005)
