# -*- coding: utf-8 -*-
"""Parametric scallop shell for Blender 5.2 (headless).

Geometry is a radial-ish fan grid:
  u in [-1,1] across the fan, v in [0,1] hinge -> rim
  narrow at the hinge, wide at the rounded rim, with radial ribs.
Back valve is fixed; front valve pivots on a horizontal X hinge.
Pearl sits inside the cavity and is revealed as the front valve opens.

Usage:
  blender --background --factory-startup --python build_shell.py -- <outdir>
"""
import math
import os
import sys

import bpy

# ---------------------------------------------------------------- parameters
H = 1.04              # shell height (hinge -> top)
W = 0.58              # half width at the widest point
FAN_RIDGES = 11
BULGE = 0.20
RIDGE_AMP = 0.014
SHELL_THICK = 0.011
PEARL_R = 0.160
OPEN_MAX_DEG = 82.0

OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "renders"
os.makedirs(OUT, exist_ok=True)


def clear_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def make_shell_mesh(name: str, side: int):
    """side=+1 back valve (normals +Y), side=-1 front valve (normals -Y)."""
    import bmesh

    na, nr = 128, 72
    bm = bmesh.new()
    grid = []
    uvs = []
    for i in range(na + 1):
        u = -1.0 + 2.0 * i / na
        row = []
        for j in range(nr + 1):
            v = 0.02 + (0.98 - 0.02) * j / nr
            # width grows from a narrow hinge to a wide, rounded rim
            widen = 0.30 + 0.70 * min(1.0, (v / 0.74) ** 0.78) * (0.90 + 0.10 * v) ** 1.0
            x = W * u * widen * (1.0 - 0.10 * v ** 4)
            # rounded top: sides droop a little
            z = H * v * (1.0 - 0.42 * (u * u) * v ** 2.2)
            # scalloped rim
            rim = v ** 9
            x += 0.006 * math.sin(FAN_RIDGES * math.pi * u) * rim
            z += 0.009 * math.cos(FAN_RIDGES * math.pi * u) * rim
            # bowl profile + radial ribs
            base = (4.0 * v * (1.0 - v)) ** 0.70
            base0 = (4.0 * 0.02 * 0.98) ** 0.70
            concave = BULGE * max(0.0, base - base0)
            ribs = RIDGE_AMP * (0.5 + 0.5 * math.cos(FAN_RIDGES * math.pi * u)) ** 1.0 * (v ** 1.05)
            groove = 0.016 * math.exp(-((u / 0.055) ** 2)) * (v ** 1.2)
            y = side * (concave + ribs - groove)
            row.append(bm.verts.new((x, y, z)))
            uvs.append((u, v))
        grid.append(row)
    bm.verts.ensure_lookup_table()
    for i in range(na):
        for j in range(nr):
            bm.faces.new((grid[i][j], grid[i + 1][j],
                          grid[i + 1][j + 1], grid[i][j + 1]))
    uv_layer = bm.loops.layers.uv.new("UVMap")
    for face in bm.faces:
        for loop in face.loops:
            co = loop.vert.co
            loop[uv_layer].uv = ((co.x + W) / (2.0 * W), co.z / H)
    bm.normal_update()
    avg_y = sum(f.normal.y for f in bm.faces) / max(1, len(bm.faces))
    want_y = 1.0 if side > 0 else -1.0
    if avg_y * want_y < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    if side < 0:
        # Basis = closed fan; "Open" = shallow tray (depth compressed).
        obj.shape_key_add(name="Basis")
        key = obj.shape_key_add(name="Open")
        for i, vert in enumerate(me.vertices):
            u, v = uvs[i]
            # Target: a real shallow bowl. Local +Z becomes depth after the
            # 90-degree hinge rotation; local +Y becomes world height.
            half = 0.20 + 0.80 * (v ** 0.55)
            x = W * 1.24 * u * half * (1.0 - 0.10 * v ** 4)
            depth = 0.34 * (v ** 1.12)
            height = 0.20 * (v ** 2) - 0.055 * math.sin(math.pi * v) * (1.0 - 0.35 * u * u)
            key.data[i].co = (x, height, depth)
    return obj


def outer_material() -> bpy.types.Material:
    """Purple outside of the valves, subtle nacre sheen at grazing angles."""
    mat = bpy.data.materials.new("ShellOuter")
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (760, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (420, 0)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    noise = nodes.new("ShaderNodeTexNoise")
    noise.location = (-640, 140)
    noise.inputs["Scale"].default_value = 6.5
    noise.inputs["Detail"].default_value = 5.0
    noise.inputs["Roughness"].default_value = 0.55
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (-420, 140)
    ramp.color_ramp.elements[0].position = 0.32
    ramp.color_ramp.elements[0].color = (0.12, 0.03, 0.25, 1)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.38, 0.16, 0.62, 1)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])

    facing = nodes.new("ShaderNodeLayerWeight")
    facing.location = (-640, -180)
    facing.inputs["Blend"].default_value = 0.4
    fr = nodes.new("ShaderNodeValToRGB")
    fr.location = (-420, -180)
    fr.color_ramp.elements[0].position = 0.0
    fr.color_ramp.elements[0].color = (0.26, 0.10, 0.44, 1)
    fr.color_ramp.elements[1].position = 1.0
    fr.color_ramp.elements[1].color = (0.58, 0.42, 0.84, 1)
    links.new(facing.outputs["Facing"], fr.inputs["Fac"])

    mix = nodes.new("ShaderNodeMixRGB")
    mix.location = (120, 40)
    mix.blend_type = 'MIX'
    mix.inputs["Fac"].default_value = 0.42
    links.new(ramp.outputs["Color"], mix.inputs["Color1"])
    links.new(fr.outputs["Color"], mix.inputs["Color2"])
    links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.20
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.55
        bsdf.inputs["Coat Roughness"].default_value = 0.04
    bsdf.inputs["IOR"].default_value = 1.47
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.18
        bsdf.inputs["Sheen Tint"].default_value = (0.85, 0.72, 1.0, 1)
    return mat


def nacre_material() -> bpy.types.Material:
    """Pale iridescent mother-of-pearl for the inside of both valves."""
    mat = bpy.data.materials.new("ShellNacre")
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (340, 0)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    noise = nodes.new("ShaderNodeTexNoise")
    noise.location = (-560, 120)
    noise.inputs["Scale"].default_value = 5.0
    noise.inputs["Detail"].default_value = 4.0
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (-340, 120)
    ramp.color_ramp.elements[0].position = 0.28
    ramp.color_ramp.elements[0].color = (0.42, 0.31, 0.64, 1)
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (0.78, 0.70, 0.94, 1)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])

    facing = nodes.new("ShaderNodeLayerWeight")
    facing.location = (-560, -160)
    facing.inputs["Blend"].default_value = 0.38
    fr = nodes.new("ShaderNodeValToRGB")
    fr.location = (-340, -160)
    fr.color_ramp.elements[0].position = 0.0
    fr.color_ramp.elements[0].color = (0.58, 0.46, 0.82, 1)
    fr.color_ramp.elements[1].position = 1.0
    fr.color_ramp.elements[1].color = (1.0, 0.98, 1.0, 1)
    links.new(facing.outputs["Facing"], fr.inputs["Fac"])

    mix = nodes.new("ShaderNodeMixRGB")
    mix.location = (120, 30)
    mix.blend_type = 'MIX'
    mix.inputs["Fac"].default_value = 0.6
    links.new(ramp.outputs["Color"], mix.inputs["Color1"])
    links.new(fr.outputs["Color"], mix.inputs["Color2"])
    links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.16
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.65
        bsdf.inputs["Coat Roughness"].default_value = 0.03
    bsdf.inputs["IOR"].default_value = 1.50
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.22
    return mat


def tex_image(name: str) -> bpy.types.Image:
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures", name)
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = 'sRGB'
    return img


def image_node(nt, image, loc):
    node = nt.nodes.new("ShaderNodeTexImage")
    node.image = image
    node.extension = 'EXTEND'
    node.interpolation = 'Linear'
    node.location = loc
    return node


def front_textured_material() -> bpy.types.Material:
    mat = bpy.data.materials.new("ShellFrontTex")
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial"); out.location = (700, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (400, 0)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    tex_out = image_node(nt, tex_image("front.png"), (-520, 160))
    tex_in = image_node(nt, tex_image("tray.png"), (-520, -180))
    geo = nodes.new("ShaderNodeNewGeometry"); geo.location = (-520, -420)
    mix = nodes.new("ShaderNodeMixRGB"); mix.location = (120, 0)
    mix.blend_type = 'MIX'
    links.new(geo.outputs["Backfacing"], mix.inputs["Fac"])
    links.new(tex_out.outputs["Color"], mix.inputs["Color1"])
    links.new(tex_in.outputs["Color"], mix.inputs["Color2"])
    links.new(mix.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.42
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.18
    return mat


def back_textured_material() -> bpy.types.Material:
    mat = bpy.data.materials.new("ShellBackTex")
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial"); out.location = (620, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (340, 0)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    tex = image_node(nt, tex_image("back.png"), (-300, 100))
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.42
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.18
    return mat


def tray_plane_material() -> bpy.types.Material:
    mat = bpy.data.materials.new("TrayPlane")
    mat.use_nodes = True
    mat.blend_method = 'HASHED'
    mat.surface_render_method = 'DITHERED'
    mat.show_transparent_back = False
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial"); out.location = (620, 0)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled"); bsdf.location = (340, 0)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    tex = image_node(nt, bpy.data.images.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures", "tray_alpha.png"), check_existing=True), (-320, 120))
    tex.image.colorspace_settings.name = 'sRGB'
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 0.45
    return mat


def pearl_material() -> bpy.types.Material:
    mat = bpy.data.materials.new("Pearl")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.97, 0.95, 0.92, 1)
    bsdf.inputs["Roughness"].default_value = 0.055
    bsdf.inputs["IOR"].default_value = 1.55
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.15
        bsdf.inputs["Subsurface Radius"].default_value = (0.30, 0.24, 0.20)
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.3
    rgb = nt.nodes.new("ShaderNodeRGB")
    rgb.name = "PearlRGB"
    rgb.outputs[0].default_value = (0.97, 0.95, 0.92, 1)
    nt.links.new(rgb.outputs[0], bsdf.inputs["Base Color"])
    return mat


def brass_material() -> bpy.types.Material:
    mat = bpy.data.materials.new("HingeBrass")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.78, 0.62, 0.30, 1)
    bsdf.inputs["Metallic"].default_value = 0.9
    bsdf.inputs["Roughness"].default_value = 0.24
    return mat


def add_solidify(obj, thickness, inner_offset=0):
    mod = obj.modifiers.new("Solidify", 'SOLIDIFY')
    mod.thickness = thickness
    mod.offset = 0.0
    mod.use_rim = True
    mod.use_rim_only = False
    mod.use_even_offset = True
    mod.material_offset = inner_offset
    mod.material_offset_rim = inner_offset


def setup_lighting():
    target = bpy.data.objects.new("LightTarget", None)
    bpy.context.scene.collection.objects.link(target)
    target.location = (0, 0, 0.55)

    def area(name, loc, energy, size, color=(1, 1, 1)):
        data = bpy.data.lights.new(name, 'AREA')
        data.energy = energy
        data.size = size
        data.color = color
        obj = bpy.data.objects.new(name, data)
        bpy.context.scene.collection.objects.link(obj)
        obj.location = loc
        track = obj.constraints.new('TRACK_TO')
        track.target = target
        track.track_axis = 'TRACK_NEGATIVE_Z'
        track.up_axis = 'UP_Y'
        return obj

    area("Key", (-2.2, -3.2, 2.8), 150, 2.6, (1.0, 0.94, 0.97))
    area("Fill", (2.6, -2.4, 0.7), 55, 3.0, (0.70, 0.80, 1.0))
    area("Rim", (0.8, 2.8, 2.0), 130, 2.2, (0.95, 0.82, 1.0))
    area("Bottom", (0, -1.4, -1.6), 30, 2.0, (0.62, 0.68, 1.0))
    area("PearlKey", (-1.4, -2.4, 1.8), 90, 0.55, (1.0, 0.98, 0.96))


def setup_camera():
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = 1.64
    cam = bpy.data.objects.new("Cam", cam_data)
    bpy.context.scene.collection.objects.link(cam)
    cam.location = (0.0, -6.0, 3.20)
    target = bpy.data.objects.new("CamTarget", None)
    bpy.context.scene.collection.objects.link(target)
    target.location = (0.0, 0.0, 0.36)
    tr = cam.constraints.new('TRACK_TO')
    tr.target = target
    tr.track_axis = 'TRACK_NEGATIVE_Z'
    tr.up_axis = 'UP_Y'
    bpy.context.scene.camera = cam
    return cam


def main():
    clear_scene()
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE'
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.image_settings.color_depth = '8'
    scene.render.fps = 24
    scene.eevee.taa_render_samples = 64
    try:
        scene.view_settings.view_transform = 'Standard'
        scene.view_settings.look = 'None'
    except Exception:
        pass

    # world: dim cool ambient
    world = bpy.data.worlds.new("W")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.08, 0.07, 0.12, 1)
    bg.inputs[1].default_value = 0.45

    setup_lighting()
    setup_camera()

    mat_front = front_textured_material()
    mat_back = back_textured_material()
    mat_pearl = pearl_material()
    mat_brass = brass_material()

    back = make_shell_mesh("BackValve", +1)
    back.data.materials.append(mat_back)
    add_solidify(back, SHELL_THICK)
    for poly in back.data.polygons:
        poly.use_smooth = True

    front = make_shell_mesh("FrontValve", -1)
    front.data.materials.append(mat_front)
    add_solidify(front, SHELL_THICK)
    for poly in front.data.polygons:
        poly.use_smooth = True
    pivot = bpy.data.objects.new("HingePivot", None)
    scene.collection.objects.link(pivot)
    pivot.location = (0, -0.025, 0.020)
    front.parent = pivot

    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.012, depth=0.24,
                                        location=(0, 0.0, 0.010),
                                        rotation=(0, math.pi / 2, 0))
    pin = bpy.context.object
    pin.name = "HingePin"
    pin.data.materials.append(mat_brass)
    bpy.ops.object.shade_smooth()

    # nacre sleeve hides the hinge seam; small, not a stand
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=0.026, depth=0.22,
                                        location=(0, -0.010, 0.005),
                                        rotation=(0, math.pi / 2, 0))
    sleeve = bpy.context.object
    sleeve.name = "HingeSleeve"
    sleeve.data.materials.append(mat_brass)
    bpy.ops.object.shade_smooth()

    # purple bridge covers the base seam at closed state
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1.0,
                                         location=(0, -0.020, 0.005))
    bridge = bpy.context.object
    bridge.name = "HingeBridge"
    bridge.scale = (0.18, 0.035, 0.028)
    mat_bridge = bpy.data.materials.new("HingeBridgeMat")
    mat_bridge.use_nodes = True
    bsdf = mat_bridge.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.48, 0.29, 0.70, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.35
    bridge.data.materials.append(mat_bridge)
    bpy.ops.object.shade_smooth()

    # (hinge boss removed: the two valve rims meet directly at the pin)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48,
                                         radius=PEARL_R,
                                         location=(0, -0.010, 0.180))
    pearl = bpy.context.object
    pearl.name = "Pearl"
    pearl.data.materials.append(mat_pearl)
    bpy.ops.object.shade_smooth()

    # (no 2D tray plane: the front valve itself is now a 3D bowl)

    blend_path = os.path.join(OUT, "shell_scene.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    for deg in (0.0, 22.5, 45.0, 75.0, 90.0):
        pivot.rotation_euler[0] = math.radians(deg)
        if front.data.shape_keys:
            front.data.shape_keys.key_blocks["Open"].value = max(0.0, min(1.0, deg / 90.0))
        pearl.hide_render = deg < 5.0
        pin.hide_render = deg < 10.0
        sleeve.hide_render = deg < 10.0
        bridge.hide_render = True
        scene.render.filepath = os.path.join(OUT, f"key_{int(deg):03d}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERED", scene.render.filepath)

    print("BLEND", blend_path)


if __name__ == "__main__":
    main()
