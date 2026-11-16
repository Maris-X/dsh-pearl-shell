# -*- coding: utf-8 -*-
"""Purple pearl scallop (Pectinidae) -- white-model v2, parametric rebuild.

Design notes (why this geometry, not the old one):
  * Each valve is a real BOWL: outer dome bulging out, inner concave surface,
    a thin rounded margin (lip) and radial ribs that are actual geometry.
  * The two valves share one closure plane (y=0) and the SAME margin curve, so
    at theta=0 the margins coincide exactly -> no gap, no black seam.
  * Back valve = mirror of front valve across y=0 (rigid, fixed).
  * Front valve rotates about a horizontal X axis at the bottom hinge.
  * Pearl is a fixed sphere inside the closed cavity (big: ~44% of shell width).

World: Z up, -Y towards camera (front view), hinge axis = X through (0,0,HINGE_Z).
Units: 1 BU = 100 mm  (shell height ~0.95 BU = 95 mm).

Run:  blender -b -P build_shell_v2.py
"""
import bpy
import bmesh
import math
import os
import json
from mathutils import Vector, Matrix

# --------------------------------------------------------------------- paths
PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders")
CHK = os.path.join(PROJ, "check")
os.makedirs(OUT, exist_ok=True)
os.makedirs(CHK, exist_ok=True)

# --------------------------------------------------------------------- spec
S = dict(
    # --- outline (right half, bottom -> top), 2D in the closure plane (x, z)
    C=(0.0, 0.48),          # bowl centre / pole of the radial map
    U=(0.0, 0.055),         # umbo: ribs & marginal scallops radiate from here
    # bowl
    D=0.215,                # bowl depth (apex offset from the closure plane)
    T_EDGE=0.005,           # shell thickness at the margin
    T_MAX=0.028,            # shell thickness at the centre
    LIP_AMP=0.016,          # raised lip bead on the outer face
    LIP_T=0.930,            # lip position (t = normalised radius)
    LIP_SIG=0.032,
    LIP_INSET=0.011,        # inner surface inset at the margin (lip width)
    # ribs / scallops
    N_RIB=13,               # radial ribs (odd -> one rib on the centre line)
    RIB_AMP=0.021,
    WAVE_AMP=0.017,         # margin scallop amplitude (2D, silhouette)
    N_PHI=288,
    N_T=40,
    # pearl
    PEARL_R=0.185,
    PEARL_C=(0.0, 0.0, 0.600),
    # hinge
    HINGE_Z=0.028,
    PIN_R=0.0125,
    PIN_LEN=0.130,
    TAB_R=0.026,
    TAB_LEN=0.028,
    # camera / render
    CAM_SCALE=1.52,
    CAM_Z=0.43,
    RES=768,
    SAMPLES=48,
    BACK_SCALE=1.0,         # 1.0 = anatomically equal valves
    # --- outline recipe (fan: hinge margin -> flank -> ventral margin arc)
    Z_BOT=0.045, Z_EAR=0.072, W_EAR=0.190,
    Z_FLANK=0.600, W_FLANK=0.400,
    Z_WIDE=0.660, W_MAX=0.435, Z_TOP=1.000,
)

# right-half outline control points (x, z), bottom (x=0) -> top (x=0)
# hinge margin (flat, with the auricles) -> fan flank -> broad ventral margin arc
CP_R = [
    (0.000, 0.045),
    (0.052, 0.045),
    (0.104, 0.050),
    (0.152, 0.058),
    (0.190, 0.072),      # auricle (ear) tip
    (0.208, 0.095),
    (0.222, 0.130),
    (0.245, 0.205),
    (0.275, 0.295),
    (0.308, 0.390),
    (0.342, 0.490),
    (0.375, 0.595),
    (0.400, 0.700),
    (0.415, 0.790),
    (0.417, 0.830),      # widest point
    (0.406, 0.876),
    (0.373, 0.921),
    (0.316, 0.958),
    (0.232, 0.983),
    (0.128, 0.997),
    (0.000, 1.000),
]


# --------------------------------------------------------------- math helpers
def smoothstep(a, b, x):
    if a == b:
        return 0.0 if x < a else 1.0
    u = (x - a) / (b - a)
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def cr_point(p0, p1, p2, p3, u):
    """Uniform Catmull-Rom."""
    u2, u3 = u * u, u * u * u
    return (
        0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * u
               + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * u2
               + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * u3),
        0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * u
               + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * u2
               + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * u3),
    )


def catmull_dense(cps, per_seg=24):
    """Open Catmull-Rom through cps; horizontal end tangents via reflected phantoms."""
    p = [(-cps[1][0], cps[1][1])] + list(cps) + [(-cps[-2][0], cps[-2][1])]
    out = []
    for i in range(1, len(p) - 2):
        for j in range(per_seg):
            out.append(cr_point(p[i - 1], p[i], p[i + 1], p[i + 2], j / per_seg))
    out.append(tuple(cps[-1]))
    return out


def resample_by_angle(pts, cx, cz, n):
    """pts: closed CCW loop; return n points at uniform angle around (cx,cz)."""
    ang = []
    prev = None
    for (x, z) in pts:
        a = math.atan2(x - cx, z - cz)
        if prev is not None:
            while a - prev > math.pi:
                a -= 2 * math.pi
            while a - prev < -math.pi:
                a += 2 * math.pi
        ang.append(a)
        prev = a
    # unwrap is monotone; total sweep ~ +/-2pi
    total = ang[-1] - ang[0]
    out = []
    j = 0
    m = len(pts)
    for i in range(n):
        target = ang[0] + total * i / n
        while j < m - 2 and ang[j + 1] < target:
            j += 1
        a0, a1 = ang[j], min(ang[j + 1], ang[0] + total)
        u = 0.0 if a1 == a0 else (target - a0) / (a1 - a0)
        u = max(0.0, min(1.0, u))
        p0, p1 = pts[j], pts[(j + 1) % m]
        out.append((p0[0] + (p1[0] - p0[0]) * u, p0[1] + (p1[1] - p0[1]) * u))
    return out


def angle_about(p, c):
    return math.atan2(p[0] - c[0], p[1] - c[1])


# --------------------------------------------------------------- outline build
def half_outline_dense(n=420):
    """Right half of the margin: hinge margin -> fan flank -> ventral margin arc.

    Silhouette recipe: flat/rising hinge margin with auricles, straight-ish fan
    flank, then a broad ventral margin arc that closes on the axis.  The widths
    are explicit so the outline stays a *fan*, not an egg.
    """
    z0, z_ear = S["Z_BOT"], S["Z_EAR"]
    w_ear = S["W_EAR"]
    z1, w1 = S["Z_FLANK"], S["W_FLANK"]
    zw, wm = S["Z_WIDE"], S["W_MAX"]
    ztop = S["Z_TOP"]
    pts = []
    # hinge margin: umbo centre -> auricle tip (smooth rise, no cusp)
    for i in range(14):
        s = i / 13.0
        x = w_ear * s
        z = z0 + (z_ear - z0) * (1.0 - math.cos(0.5 * math.pi * s)) / (1.0 - math.cos(0.5 * math.pi))
        pts.append((x, z))
    # fan flank then ventral margin arc
    for i in range(1, n + 1):
        z = z_ear + (ztop - z_ear) * i / n
        if z <= z1:
            s = (z - z_ear) / (z1 - z_ear)
            w = w_ear + (w1 - w_ear) * s + 0.010 * math.sin(math.pi * s)
        elif z <= zw:
            s = (z - z1) / (zw - z1)
            w = w1 + (wm - w1) * (s * s * (3.0 - 2.0 * s))
        else:
            u = (z - zw) / (ztop - zw)
            w = wm * (math.cos(0.5 * math.pi * u)) ** 0.70
        pts.append((w, z))
    pts[-1] = (0.0, ztop)
    return pts


def build_outline(nphi=None):
    """Return (list of (x,z) around the loop, phi_u_max). Perfectly symmetric."""
    nphi = nphi or S["N_PHI"]
    n_half = nphi // 2
    cx, cz = S["C"]
    ux, uz = S["U"]
    nrib = S["N_RIB"]

    half = half_outline_dense()          # right half, bottom centre -> top centre
    mirrored = [(-x, z) for (x, z) in half]
    pmax = max(abs(angle_about(p, (ux, uz))) for p in half + mirrored)
    pmax = min(pmax, math.radians(88.0))

    # scallop the margin: radial wave about C, phase-locked to the ribs
    half_w = []
    for (x, z) in half:
        phi = angle_about((x, z), (ux, uz))
        r = math.hypot(x - cx, z - cz)
        crest = 0.5 * (1.0 + math.cos(nrib * math.pi * phi / pmax))
        window = 1.0 - smoothstep(0.50, 0.82, abs(phi) / pmax)
        wave = S["WAVE_AMP"] * (crest - 0.45) * window
        k = (r + wave) / r
        half_w.append((cx + (x - cx) * k, cz + (z - cz) * k))

    # angles about C along the right half decrease from pi (bottom) to 0 (top)
    ang = [angle_about(p, (cx, cz)) for p in half_w]
    prev = ang[0]
    for i in range(1, len(ang)):
        a = ang[i]
        while a - prev > math.pi:
            a -= 2 * math.pi
        while a - prev < -math.pi:
            a += 2 * math.pi
        ang[i] = a
        prev = a

    right = []
    j = 0
    for k in range(n_half + 1):
        target = math.pi * (1.0 - k / float(n_half))
        while j < len(ang) - 2 and ang[j + 1] > target:
            j += 1
        a0, a1 = ang[j], ang[j + 1]
        u = 0.0 if a1 == a0 else (target - a0) / (a1 - a0)
        u = max(0.0, min(1.0, u))
        p0, p1 = half_w[j], half_w[j + 1]
        right.append((p0[0] + (p1[0] - p0[0]) * u,
                      p0[1] + (p1[1] - p0[1]) * u))
    right[0] = (0.0, right[0][1])          # force exact symmetry on the axis
    right[-1] = (0.0, right[-1][1])

    loop = right + [(-x, z) for (x, z) in reversed(right[1:-1])]
    return loop, pmax


def outline_normals(pts):
    """2D outward normals (oriented away from the bowl centre)."""
    n = len(pts)
    cx, cz = S["C"]
    nrm = []
    for i in range(n):
        x0, z0 = pts[(i - 1) % n]
        x1, z1 = pts[(i + 1) % n]
        dx, dz = x1 - x0, z1 - z0
        L = math.hypot(dx, dz) or 1.0
        nx, nz = dz / L, -dx / L
        if nx * (pts[i][0] - cx) + nz * (pts[i][1] - cz) < 0.0:
            nx, nz = -nx, -nz
        nrm.append((nx, nz))
    return nrm


# ------------------------------------------------------------------ materials
def clay_mat(name, color, rough=0.55, spec=0.35):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = spec
    return mat


def metal_mat(name, color, rough=0.34):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.85
    bsdf.inputs["Roughness"].default_value = rough
    return mat


def emit_mat(name, color, strength=2.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1.0)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


# --------------------------------------------------------------- valve mesh
def valve_geometry(name, side, outline, normals, pmax):
    """side=-1 -> front valve (bulges towards -Y), +1 -> back valve."""
    cx, cz = S["C"]
    ux, uz = S["U"]
    nphi, nt = S["N_PHI"], S["N_T"]
    D = S["D"]
    t_edge, t_max = S["T_EDGE"], S["T_MAX"]
    inset = S["LIP_INSET"]
    nrib = S["N_RIB"]
    rib_amp = S["RIB_AMP"]

    def depth(t):
        return D * (1.0 - t * t) ** 0.85

    def thick(t):
        return t_edge + (t_max - t_edge) * (1.0 - t * t) ** 0.9

    def lip(t):
        v = math.exp(-((t - S["LIP_T"]) / S["LIP_SIG"]) ** 2)
        return S["LIP_AMP"] * v * (1.0 - smoothstep(0.982, 1.0, t))

    def rib(x, z, t, fade_hi):
        phi = math.atan2(x - ux, z - uz)
        crest = (0.5 * (1.0 + math.cos(nrib * math.pi * phi / pmax))) ** 0.62
        ramp = smoothstep(0.08, 0.42, t) * (1.0 - smoothstep(fade_hi, 1.0, t))
        return rib_amp * crest * ramp

    verts, faces, flat = [], [], []
    # ---- outer surface
    verts.append((cx, side * -(depth(0.0) + lip(0.0)), cz))     # pole
    rings_out = []
    for j in range(1, nt + 1):
        t = j / nt
        ring = []
        for i in range(nphi):
            bx, bz = outline[i]
            x = cx + (bx - cx) * t
            z = cz + (bz - cz) * t
            y = -(depth(t) + lip(t) + rib(x, z, t, 0.93))
            ring.append(len(verts))
            verts.append((x, side * y, z))
        rings_out.append(ring)
    for i in range(nphi):
        faces.append((0, rings_out[0][(i + 1) % nphi], rings_out[0][i]))
    for j in range(len(rings_out) - 1):
        a, b = rings_out[j], rings_out[j + 1]
        for i in range(nphi):
            i2 = (i + 1) % nphi
            faces.append((a[i], a[i2], b[i2], b[i]))

    # ---- inner surface (inset boundary, same bowl shifted inwards)
    inner_out = [(outline[i][0] - normals[i][0] * inset,
                  outline[i][1] - normals[i][1] * inset) for i in range(nphi)]
    rings_in = []
    for j in range(nt, 0, -1):
        t = j / nt
        ring = []
        for i in range(nphi):
            bx, bz = inner_out[i]
            x = cx + (bx - cx) * t
            z = cz + (bz - cz) * t
            y = -(depth(t) + rib(x, z, t, 0.93)) + thick(t)
            ring.append(len(verts))
            verts.append((x, side * y, z))
        rings_in.append(ring)
    verts.append((cx, side * (-depth(0.0) + t_max), cz))         # inner pole
    pole_in = len(verts) - 1
    for i in range(nphi):                                        # margin band
        i2 = (i + 1) % nphi
        a = rings_out[-1][i], rings_out[-1][i2]
        b = rings_in[0][i2], rings_in[0][i]
        faces.append((a[0], a[1], b[0], b[1]))
        flat.append(len(faces) - 1)
    for j in range(len(rings_in) - 1):
        a, b = rings_in[j], rings_in[j + 1]
        for i in range(nphi):
            i2 = (i + 1) % nphi
            faces.append((a[i2], a[i], b[i], b[i2]))
    last = rings_in[-1]
    for i in range(nphi):
        faces.append((pole_in, last[i], last[(i + 1) % nphi]))

    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate(verbose=False)
    me.update()
    # outward normals
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for k, poly in enumerate(me.polygons):
        poly.use_smooth = (k not in flat)
    me.update()
    return me


def add_object(name, me, mat, origin=None):
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    if origin is not None:
        me.transform(Matrix.Translation(-Vector(origin)))
        obj.location = origin
    if mat:
        obj.data.materials.append(mat)
    return obj


# -------------------------------------------------------------------- scene
def clear_scene():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.materials,
                 bpy.data.lights, bpy.data.cameras):
        for item in list(coll):
            coll.remove(item, do_unlink=True)


def setup_world():
    sc = bpy.context.scene
    w = bpy.data.worlds.new("W")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.45, 0.47, 0.52, 1.0)
    bg.inputs[1].default_value = 0.24


def area_light(name, loc, target, energy, size, color):
    data = bpy.data.lights.new(name, 'AREA')
    data.energy = energy
    data.size = size
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    d = (Vector(target) - Vector(loc)).normalized()
    obj.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return obj


def setup_lights():
    t = (0.0, 0.0, 0.50)
    area_light("Key", (-2.6, -3.6, 3.0), t, 150, 2.6, (1.0, 0.96, 0.93))
    area_light("Fill", (3.0, -2.6, 0.35), t, 26, 3.4, (0.78, 0.86, 1.0))
    area_light("Rim", (0.8, 3.0, 2.2), t, 90, 2.0, (0.90, 0.88, 1.0))
    area_light("Kick", (0.0, -1.2, -1.6), t, 6, 2.0, (0.85, 0.88, 1.0))


def sun_light(name, direction, energy, angle_deg=2.0):
    """direction = direction the light travels."""
    data = bpy.data.lights.new(name, 'SUN')
    data.energy = energy
    data.angle = math.radians(angle_deg)
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.rotation_euler = Vector(direction).to_track_quat('-Z', 'Y').to_euler()
    return obj


def setup_camera():
    sc = bpy.context.scene
    cd = bpy.data.cameras.new("Cam")
    cd.type = 'ORTHO'
    cd.ortho_scale = S["CAM_SCALE"]
    cam = bpy.data.objects.new("Cam", cd)
    sc.collection.objects.link(cam)
    cam.location = (0.0, -6.0, S["CAM_Z"])
    cam.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    sc.camera = cam
    return cam


def setup_render():
    sc = bpy.context.scene
    for eng in ('BLENDER_EEVEE_NEXT', 'BLENDER_EEVEE'):
        try:
            sc.render.engine = eng
            break
        except Exception:
            continue
    sc.render.resolution_x = S["RES"]
    sc.render.resolution_y = S["RES"]
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.render.image_settings.color_depth = '8'
    try:
        sc.eevee.taa_render_samples = S["SAMPLES"]
    except Exception:
        pass
    for attr, val in (("use_shadows", True), ("use_raytracing", True),
                      ("use_gtao", True), ("gtao_distance", 0.25),
                      ("use_soft_shadows", True), ("shadow_ray_count", 2),
                      ("shadow_step_count", 6)):
        if hasattr(sc.eevee, attr):
            try:
                setattr(sc.eevee, attr, val)
            except Exception:
                pass
    try:
        sc.view_settings.view_transform = 'AgX'
        sc.view_settings.look = 'AgX - Medium High Contrast'
    except Exception:
        try:
            sc.view_settings.view_transform = 'Standard'
        except Exception:
            pass


def add_cylinder(name, radius, depth, loc, axis='X', verts=32, mat=None, smooth=True):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth,
                                        location=loc)
    obj = bpy.context.object
    obj.name = name
    if axis == 'X':
        obj.rotation_euler = (0.0, math.radians(90.0), 0.0)
    if mat:
        obj.data.materials.append(mat)
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj


# --------------------------------------------------------------------- build
def build():
    clear_scene()
    setup_render()
    setup_world()
    setup_lights()
    setup_camera()

    mat_shell = clay_mat("Clay_Shell", (0.60, 0.59, 0.62), 0.55, 0.30)
    mat_pearl = clay_mat("Clay_Pearl", (0.90, 0.87, 0.82), 0.16, 0.50)
    mat_metal = metal_mat("Metal_Hinge", (0.22, 0.21, 0.24), 0.32)

    outline, pmax = build_outline(S["N_PHI"])
    normals = outline_normals(outline)
    hinge = (0.0, 0.0, S["HINGE_Z"])

    # front valve (outer face towards the camera, -Y), pivots about the hinge X axis
    me_f = valve_geometry("FrontValveMesh", +1, outline, normals, pmax)
    front = add_object("FrontValve", me_f, mat_shell, origin=hinge)

    # back valve = mirror across y=0, concave face towards the camera, fixed
    me_b = valve_geometry("BackValveMesh", -1, outline, normals, pmax)
    back = add_object("BackValve", me_b, mat_shell)

    # pearl
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48,
                                         radius=S["PEARL_R"],
                                         location=S["PEARL_C"])
    pearl = bpy.context.object
    pearl.name = "Pearl"
    pearl.data.materials.append(mat_pearl)
    for p in pearl.data.polygons:
        p.use_smooth = True

    # hinge: pin + knuckles (front knuckle rides with front valve)
    pin = add_cylinder("HingePin", S["PIN_R"], S["PIN_LEN"],
                       (0.0, 0.0, S["HINGE_Z"]), mat=mat_metal)
    front_tab = add_cylinder("HingeTab_Front", S["TAB_R"], S["TAB_LEN"],
                             (0.0, 0.0, 0.0), axis='Z', mat=mat_shell, verts=40)
    front_tab.data.transform(Matrix.Rotation(math.radians(90.0), 4, 'Y'))
    front_tab.location = (0.0, 0.0, S["HINGE_Z"])
    backs = []
    for k, x in enumerate((-0.042, 0.042)):
        t = add_cylinder("HingeTab_Back%d" % k, S["TAB_R"], S["TAB_LEN"],
                         (x, 0.0, S["HINGE_Z"]), mat=mat_shell, verts=40)
        backs.append(t)

    return dict(front=front, back=back, pearl=pearl, pin=pin,
                front_tab=front_tab, backs=backs, cam=bpy.context.scene.camera,
                mat_shell=mat_shell, mat_pearl=mat_pearl)


def set_state(objs, deg):
    rad = math.radians(deg)
    objs["front"].rotation_euler[0] = rad
    objs["front_tab"].rotation_euler[0] = rad


def render(path, res=None):
    sc = bpy.context.scene
    if res:
        sc.render.resolution_x = res
        sc.render.resolution_y = res
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("RENDER", path)


def bbox_world(objs):
    lo = [1e9] * 3
    hi = [-1e9] * 3
    for o in objs:
        if o.type != 'MESH':
            continue
        mw = o.matrix_world
        for v in o.data.vertices:
            p = mw @ v.co
            for i in range(3):
                lo[i] = min(lo[i], p[i])
                hi[i] = max(hi[i], p[i])
    return lo, hi


def main():
    objs = build()
    sc = bpy.context.scene
    report = {"spec": {k: v for k, v in S.items()}, "states": {}}

    blend = os.path.join(PROJ, "white_shell_v2.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    print("BLEND", blend)

    # main deliverable renders
    main_objs = [objs["front"], objs["back"], objs["pearl"],
                 objs["pin"], objs["front_tab"]] + objs["backs"]
    for tag, deg in (("closed", 0.0), ("half", 45.0), ("open", 90.0)):
        set_state(objs, deg)
        bpy.context.view_layer.update()
        lo, hi = bbox_world(main_objs)
        report["states"][tag] = {"deg": deg, "bbox_lo": lo, "bbox_hi": hi,
                                 "size": [hi[i] - lo[i] for i in range(3)]}
        render(os.path.join(OUT, "white_%s_%03d.png" % (tag, int(deg))))

    # ---- diagnostics (not part of the deliverable sheet)
    sc.render.resolution_x = 560
    sc.render.resolution_y = 560
    cam = objs["cam"]
    old = (cam.location.copy(), cam.rotation_euler.copy())

    def aim(loc, target, scale):
        cam.location = loc
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        cam.data.ortho_scale = scale

    # side view: the two margins mating along the closure plane
    aim((4.5, 0.0, S["CAM_Z"]), (4.5, 0.0, S["CAM_Z"]), 1.15)
    cam.rotation_euler = (math.radians(90.0), 0.0, math.radians(90.0))
    set_state(objs, 0.0)
    render(os.path.join(CHK, "diag_side_closed.png"))
    # zoom on the top margin
    cam.location = (4.5, 0.0, 0.985)
    cam.data.ortho_scale = 0.24
    render(os.path.join(CHK, "diag_side_rim_zoom.png"))

    # hinge close-up (front)
    set_state(objs, 0.0)
    cam.location = (0.0, -6.0, 0.09)
    cam.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    cam.data.ortho_scale = 0.42
    render(os.path.join(CHK, "diag_hinge_zoom.png"))
    # 3/4 close-up of the margin: the two valves mating
    cam.data.ortho_scale = 0.62
    cam.location = (-1.6, -3.2, 1.9)
    cam.rotation_euler = (Vector((-0.30, 0.0, 0.86)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    render(os.path.join(CHK, "diag_bite_closeup.png"))

    # 3/4 views
    aim((-2.6, -4.6, 3.1), (0.0, 0.0, 0.50), 1.62)
    set_state(objs, 0.0)
    render(os.path.join(CHK, "diag_34_closed.png"))
    set_state(objs, 90.0)
    render(os.path.join(CHK, "diag_34_open.png"))

    # front valve alone, opened flat, seen from above with a raking sun:
    # is it a bowl or a plate?
    sun = sun_light("QCSun", (0.80, 0.45, -0.70), 1.7, 2.0)
    objs["back"].hide_render = True
    objs["pearl"].hide_render = True
    set_state(objs, 90.0)
    aim((-1.9, -3.0, 2.6), (0.0, -0.42, 0.02), 1.22)
    render(os.path.join(CHK, "diag_front_bowl.png"))
    objs["back"].hide_render = False
    objs["pearl"].hide_render = False

    # restore
    cam.location, cam.rotation_euler = old
    cam.data.ortho_scale = S["CAM_SCALE"]

    # ---- pearl poke-through check: 10 angles, pearl emissive + front-valve mask
    sc.render.film_transparent = True
    tmp_mat = emit_mat("PearlCheck", (1.0, 0.0, 1.0), 1.6)
    sc.view_settings.view_transform = 'Standard'
    saved = list(objs["pearl"].data.materials)
    objs["pearl"].data.materials.clear()
    objs["pearl"].data.materials.append(tmp_mat)
    sc.render.resolution_x = 360
    sc.render.resolution_y = 360
    chk = []
    for deg in (0, 10, 20, 30, 40, 50, 60, 70, 80, 90):
        set_state(objs, deg)
        render(os.path.join(CHK, "pearl_%02d.png" % deg))
        chk.append("pearl_%02d" % deg)
    objs["pearl"].data.materials.clear()
    for m in saved:
        objs["pearl"].data.materials.append(m)
    # front valve silhouette masks
    objs["front"].hide_render = False
    for o in (objs["back"], objs["pearl"], objs["pin"], objs["front_tab"]) + tuple(objs["backs"]):
        o.hide_render = True
    for deg in (0, 10, 20, 30, 40, 50, 60, 70, 80, 90):
        set_state(objs, deg)
        render(os.path.join(CHK, "front_%02d.png" % deg))
    sc.view_settings.view_transform = 'AgX'
    report["check_angles"] = chk
    report["render"] = {"res": S["RES"], "samples": S["SAMPLES"],
                        "engine": sc.render.engine,
                        "cam_scale": S["CAM_SCALE"], "cam_z": S["CAM_Z"]}
    # shell-only silhouette (closed) for area comparison
    for o in (objs["back"], objs["pearl"], objs["pin"], objs["front_tab"]) + tuple(objs["backs"]):
        o.hide_render = False
    set_state(objs, 0.0)
    render(os.path.join(CHK, "state_closed_check.png"))

    # ---- QC: hard raking sun renders (not for delivery)
    sc.render.resolution_x = 560
    sc.render.resolution_y = 560
    cam.location, cam.rotation_euler = old
    cam.data.ortho_scale = S["CAM_SCALE"]
    for tag, deg in (("closed", 0.0), ("open", 90.0)):
        set_state(objs, deg)
        render(os.path.join(CHK, "qc_sun_%s.png" % tag))
    if sun.name in bpy.data.objects:
        bpy.data.objects.remove(sun, do_unlink=True)

    with open(os.path.join(PROJ, "build_report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("DONE")


if __name__ == "__main__":
    main()










