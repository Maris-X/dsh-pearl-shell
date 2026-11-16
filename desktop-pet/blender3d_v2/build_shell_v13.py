# -*- coding: utf-8 -*-
"""Purple pearl scallop (Pectinidae) -- white model v13.

v13 fixes from review:
  * Bottom (hinge margin) widened again: W_EAR 0.222 -> 0.245, nubs out to +-0.175.
  * Shell is THICKER: wall T_MAX 0.030 -> 0.044, margin T_EDGE 0.005 -> 0.013,
    bigger rolled lip (LIP_AMP 0.024) -- the shell no longer looks flimsy.
  * Bowl a touch deeper (0.235 -> 0.262), both valves identical (symmetric).
  * Pearl a bit bigger again: r 0.215 -> 0.232 (32% -> 35% of shell width).
  * v13 note:
  * BOTH valves are now IDENTICAL (equivalve, symmetric across y=0).  The pearl
    is sized to the shared bowl depth so it still hides inside when closed.
  * PEARL a bit bigger (r 0.200 -> 0.215).
  * Bottom widened + two symmetric little auricle "feet" (小啾啾).
  * Camera: 18 degree downward tilt (the view the user picked).
  Inherited from v13: wide fan (W/H ~ 1.40), no mechanical hinge (natural
  commissure, rotation axis through the bottom margin), pearl rides the tray.

World: Z up, -Y towards camera, rotation axis = X through (0, 0, HINGE_Z).
1 BU = 100 mm.
"""
import bpy
import bmesh
import math
import os
import json
from mathutils import Vector, Matrix

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"
OUT = os.path.join(PROJ, "renders")
CHK = os.path.join(PROJ, "check_v13")
os.makedirs(OUT, exist_ok=True)
os.makedirs(CHK, exist_ok=True)

# --------------------------------------------------------------------- spec
S = dict(
    # --- outline recipe: hinge margin -> fan flank -> broad ventral margin
    Z_BOT=0.045, Z_EAR=0.082, W_EAR=0.245,
    Z_FLANK=0.500, W_FLANK=0.640,
    Z_WIDE=0.660, W_MAX=0.668, Z_TOP=1.000,
    C=(0.0, 0.450),          # bowl centre (deepest point) = centre of the tray
    U=(0.0, 0.060),          # umbo: ribs and marginal scallops radiate from here
    # symmetric little auricle feet on the hinge margin (both sides, mirrored)
    NUB_X=0.175, NUB_AMP=0.020, NUB_SIG=0.050,
    # bowls / shell -- EQUIVALVE: both valves identical
    D_FRONT=0.345,
    D_BACK=0.345,
    T_EDGE=0.032,
    T_MAX=0.066,
    LIP_AMP=0.030,
    LIP_T=0.912,
    LIP_SIG=0.040,
    LIP_INSET=0.013,
    RIM_BULGE=0.016,
    N_RIB=11,
    RIB_AMP=0.025,
    WAVE_AMP=0.020,
    N_PHI=320,
    N_T=44,
    # pearl: rides with the front valve, resting in the bottom of its bowl
    PEARL_R=0.278,
    # rotation axis (bottom margin of the shell)
    HINGE_Z=0.045,
    # camera / render  (18 deg downward tilt, per review)
    CAM_SCALE=1.62,
    CAM_Z=0.47,
    CAM_TILT=25.0,
    RES=768,
    SAMPLES=256,
)

PEARL_LOCAL = (0.0,
               -S["D_FRONT"] + S["T_MAX"] + S["PEARL_R"] - 0.015,
               S["C"][1])


# --------------------------------------------------------------- math helpers
def smoothstep(a, b, x):
    if a == b:
        return 0.0 if x < a else 1.0
    u = (x - a) / (b - a)
    u = max(0.0, min(1.0, u))
    return u * u * (3.0 - 2.0 * u)


def angle_about(p, c):
    return math.atan2(p[0] - c[0], p[1] - c[1])


# --------------------------------------------------------------- outline build
def half_outline_dense(n=520):
    """Right half of the margin: hinge margin -> wide fan flank -> ventral arc."""
    z0, z_ear = S["Z_BOT"], S["Z_EAR"]
    w_ear = S["W_EAR"]
    z1, w1 = S["Z_FLANK"], S["W_FLANK"]
    zw, wm = S["Z_WIDE"], S["W_MAX"]
    ztop = S["Z_TOP"]
    pts = []
    # hinge margin: umbo centre -> auricle tip, with one symmetric little
    # auricle "foot" (小啾啾) per side at +-NUB_X (mirrored -> symmetric)
    for i in range(34):
        s = i / 33.0
        x = w_ear * s
        z = z0 + (z_ear - z0) * (1.0 - math.cos(0.5 * math.pi * s)) / (1.0 - math.cos(0.5 * math.pi))
        z -= S["NUB_AMP"] * math.exp(-((x - S["NUB_X"]) / S["NUB_SIG"]) ** 2)
        pts.append((x, z))
    # fan flank (straight-ish, big opening angle) then ventral margin arc
    for i in range(1, n + 1):
        z = z_ear + (ztop - z_ear) * i / n
        if z <= z1:
            s = (z - z_ear) / (z1 - z_ear)
            w = w_ear + (w1 - w_ear) * s + 0.012 * math.sin(math.pi * s)
        elif z <= zw:
            s = (z - z1) / (zw - z1)
            w = w1 + (wm - w1) * (s * s * (3.0 - 2.0 * s))
        else:
            u = (z - zw) / (ztop - zw)
            w = wm * (math.cos(0.5 * math.pi * u)) ** 0.62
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

    half = half_outline_dense()
    mirrored = [(-x, z) for (x, z) in half]
    pmax = max(abs(angle_about(p, (ux, uz))) for p in half + mirrored)
    pmax = min(pmax, math.radians(90.0))

    # scallop the margin: radial wave about the bowl centre, phase-locked to ribs
    half_w = []
    for (x, z) in half:
        phi = angle_about((x, z), (ux, uz))
        r = math.hypot(x - cx, z - cz)
        crest = 0.5 * (1.0 + math.cos(nrib * math.pi * phi / pmax))
        window = 1.0 - smoothstep(0.52, 0.84, abs(phi) / pmax)
        wave = S["WAVE_AMP"] * (crest - 0.45) * window
        k = (r + wave) / r
        half_w.append((cx + (x - cx) * k, cz + (z - cz) * k))

    # angles about the bowl centre decrease from pi (bottom) to 0 (top)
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
    right[0] = (0.0, right[0][1])
    right[-1] = (0.0, right[-1][1])
    loop = right + [(-x, z) for (x, z) in reversed(right[1:-1])]
    return loop, pmax


def outline_normals(pts):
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
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = spec
    return mat


def srgb(hexstr):
    """sRGB hex -> linear RGB tuple (Blender base colours are linear)."""
    h = hexstr.lstrip("#")
    ch = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]

    def f(u):
        return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4
    return tuple(f(u) for u in ch)


def _mix_node(nodes, loc):
    """ShaderNodeMix(RGBA) with a tolerant socket lookup."""
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = 'RGBA'
    mix.blend_type = 'MIX'
    mix.location = loc
    try:
        return mix, mix.inputs["Factor"], mix.inputs["A"], mix.inputs["B"], mix.outputs["Result"]
    except KeyError:
        return mix, mix.inputs[0], mix.inputs[6], mix.inputs[7], mix.outputs[2]


def add_micro_relief(nt, bsdf, waves=9.0, wave_amp=0.55, noise_scale=5.0,
                     noise_amp=0.45, strength=0.25, distance=0.004, fine=0.0,
                     center_fade=(0.22, 0.46)):
    """Procedural shell micro-relief -> Bump.

    Coarse concentric growth lines driven by the "nacre" attribute (normalised
    shell radius, so the rings follow the shell's own contours) + one
    low-frequency noise for the irregular hand-made surface.  Deliberately LOW
    frequency: at 96 px this must read as texture, not as noise.
    """
    nodes, links = nt.nodes, nt.links
    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "nacre"
    attr.location = (-1100, -420)
    sep = nodes.new("ShaderNodeSeparateColor")
    sep.location = (-920, -420)
    links.new(attr.outputs["Color"], sep.inputs["Color"])
    m1 = nodes.new("ShaderNodeMath")
    m1.operation = 'MULTIPLY'
    m1.inputs[1].default_value = waves * 2.0 * math.pi
    m1.location = (-760, -360)
    links.new(sep.outputs["Red"], m1.inputs[0])
    s1 = nodes.new("ShaderNodeMath")
    s1.operation = 'SINE'
    s1.location = (-600, -360)
    links.new(m1.outputs[0], s1.inputs[0])
    a1 = nodes.new("ShaderNodeMath")
    a1.operation = 'MULTIPLY'
    a1.inputs[1].default_value = wave_amp
    a1.location = (-440, -360)
    links.new(s1.outputs[0], a1.inputs[0])
    nz = nodes.new("ShaderNodeTexNoise")
    nz.location = (-920, -600)
    nz.inputs["Scale"].default_value = noise_scale
    nz.inputs["Detail"].default_value = 2.0
    nz.inputs["Roughness"].default_value = 0.45
    a2 = nodes.new("ShaderNodeMath")
    a2.operation = 'MULTIPLY'
    a2.inputs[1].default_value = noise_amp
    a2.location = (-760, -620)
    links.new(nz.outputs["Fac"], a2.inputs[0])
    add = nodes.new("ShaderNodeMath")
    add.operation = 'ADD'
    add.location = (-280, -480)
    wave_out = a1.outputs[0]
    if center_fade:
        # rings crowd together near the umbo (t -> 0), so fade them out there
        mr = nodes.new("ShaderNodeMapRange")
        mr.location = (-760, -200)
        mr.inputs["From Min"].default_value = center_fade[0]
        mr.inputs["From Max"].default_value = center_fade[1]
        mr.inputs["To Min"].default_value = 0.0
        mr.inputs["To Max"].default_value = 1.0
        links.new(sep.outputs["Red"], mr.inputs["Value"])
        mf = nodes.new("ShaderNodeMath")
        mf.operation = 'MULTIPLY'
        mf.location = (-440, -220)
        links.new(a1.outputs[0], mf.inputs[0])
        links.new(mr.outputs["Result"], mf.inputs[1])
        wave_out = mf.outputs[0]
    links.new(wave_out, add.inputs[0])
    links.new(a2.outputs[0], add.inputs[1])
    bump = nodes.new("ShaderNodeBump")
    bump.location = (-100, -520)
    bump.inputs["Strength"].default_value = strength
    bump.inputs["Distance"].default_value = distance
    links.new(add.outputs[0], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return bump


def add_grain(nt, bsdf, prev_bump=None, scale=150.0, detail=1.5,
              bump_strength=0.22, bump_distance=0.0010,
              rough_lo=0.52, rough_hi=0.88):
    """Frosted-sand grain.

    One high-frequency noise drives BOTH a fine bump and a roughness breakup --
    that combination is what reads as a matte, slightly sandy shell instead of
    polished plastic.  Chained after the growth-ring bump when `prev_bump` is
    given.  Frequency is high on purpose here: at 96 px it averages into a
    slightly rougher surface (no dirty noise), at 768 px it is visible grain.
    """
    nodes, links = nt.nodes, nt.links
    nz = nodes.new("ShaderNodeTexNoise")
    nz.location = (-620, -860)
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = detail
    nz.inputs["Roughness"].default_value = 0.52
    mr = nodes.new("ShaderNodeMapRange")
    mr.location = (-380, -700)
    mr.inputs["From Min"].default_value = 0.0
    mr.inputs["From Max"].default_value = 1.0
    mr.inputs["To Min"].default_value = rough_lo
    mr.inputs["To Max"].default_value = rough_hi
    links.new(nz.outputs["Fac"], mr.inputs["Value"])
    links.new(mr.outputs["Result"], bsdf.inputs["Roughness"])
    b2 = nodes.new("ShaderNodeBump")
    b2.location = (-100, -900)
    b2.inputs["Strength"].default_value = bump_strength
    b2.inputs["Distance"].default_value = bump_distance
    links.new(nz.outputs["Fac"], b2.inputs["Height"])
    if prev_bump is not None:
        links.new(prev_bump.outputs["Normal"], b2.inputs["Normal"])
    links.new(b2.outputs["Normal"], bsdf.inputs["Normal"])
    return b2


def nacre_mat(name, stops, rough, metallic=0.0, coat=0.10, sss=0.15,
              film=400.0, film_ior=1.40, spec=0.32,
              sss_radius=(0.42, 0.22, 0.55), sss_scale=0.05,
              sheen_hex="#F6EFFF", sheen_amount=0.55, sheen_blend=0.35,
              relief=None, grain=None, mottle=None):
    """Violet nacre.

    `stops` = [(t, hex), ...] along the normalised shell radius (the "nacre"
    colour attribute: 0 = bowl centre, 1 = margin), so the centre gradient and
    the margin tint ride with the mesh and survive any rotation.
    `relief` = dict of add_micro_relief kwargs (or None for a glassy surface).
    """
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["IOR"].default_value = 1.46
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = spec
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.12
    if "Thin Film Thickness" in bsdf.inputs:
        bsdf.inputs["Thin Film Thickness"].default_value = film
        bsdf.inputs["Thin Film IOR"].default_value = film_ior
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = sss
        bsdf.inputs["Subsurface Radius"].default_value = sss_radius
        if "Subsurface Scale" in bsdf.inputs:
            bsdf.inputs["Subsurface Scale"].default_value = sss_scale

    attr = nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "nacre"
    attr.location = (-900, 160)
    sep = nodes.new("ShaderNodeSeparateColor")
    sep.location = (-700, 160)
    links.new(attr.outputs["Color"], sep.inputs["Color"])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (-500, 160)
    cr = ramp.color_ramp
    while len(cr.elements) > 2:
        cr.elements.remove(cr.elements[-1])
    cr.elements[0].position = stops[0][0]
    cr.elements[0].color = (*srgb(stops[0][1]), 1.0)
    cr.elements[1].position = stops[-1][0]
    cr.elements[1].color = (*srgb(stops[-1][1]), 1.0)
    for pos, hx in stops[1:-1]:
        el = cr.elements.new(pos)
        el.color = (*srgb(hx), 1.0)
    links.new(sep.outputs["Red"], ramp.inputs["Fac"])

    lw = nodes.new("ShaderNodeLayerWeight")
    lw.location = (-900, -220)
    lw.inputs["Blend"].default_value = sheen_blend
    mul = nodes.new("ShaderNodeMath")
    mul.operation = 'MULTIPLY'
    mul.location = (-700, -220)
    mul.inputs[1].default_value = sheen_amount
    links.new(lw.outputs["Facing"], mul.inputs[0])

    mix, fac, ia, ib, res = _mix_node(nodes, (-220, 40))
    links.new(mul.outputs[0], fac)
    links.new(ramp.outputs["Color"], ia)
    ib.default_value = (*srgb(sheen_hex), 1.0)
    base_out = res
    if mottle:
        m_scale, m_amount, m_hex = mottle
        mnz = nodes.new("ShaderNodeTexNoise")
        mnz.location = (-900, 520)
        mnz.inputs["Scale"].default_value = m_scale
        mnz.inputs["Detail"].default_value = 3.0
        mnz.inputs["Roughness"].default_value = 0.55
        mmul = nodes.new("ShaderNodeMath")
        mmul.operation = 'MULTIPLY'
        mmul.location = (-700, 520)
        mmul.inputs[1].default_value = m_amount
        links.new(mnz.outputs["Fac"], mmul.inputs[0])
        mix2, fac2, ia2, ib2, res2 = _mix_node(nodes, (-60, 260))
        links.new(mmul.outputs[0], fac2)
        links.new(res, ia2)
        ib2.default_value = (*srgb(m_hex), 1.0)
        base_out = res2
    links.new(base_out, bsdf.inputs["Base Color"])
    bump = add_micro_relief(nt, bsdf, **relief) if relief else None
    if grain:
        add_grain(nt, bsdf, prev_bump=bump, **grain)
    return mat


def pearl_mat():
    """Neutral-cool pearl: one tight soft highlight, no mirror, gentle SSS."""
    mat = bpy.data.materials.new("PearlNacre")
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get("Principled BSDF")
    base = srgb("#DEDBE6")        # neutral white, a hair cool (kills the egg look)
    rim = srgb("#F3F0FC")         # cool iridescent sheen
    bsdf.inputs["Base Color"].default_value = (*base, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.26
    bsdf.inputs["IOR"].default_value = 1.52
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.50
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.12
        bsdf.inputs["Coat Roughness"].default_value = 0.18
    if "Thin Film Thickness" in bsdf.inputs:
        bsdf.inputs["Thin Film Thickness"].default_value = 0.0
        bsdf.inputs["Thin Film IOR"].default_value = 1.06
    if "Subsurface Weight" in bsdf.inputs:
        bsdf.inputs["Subsurface Weight"].default_value = 0.30
        bsdf.inputs["Subsurface Radius"].default_value = (0.95, 0.98, 1.10)
        if "Subsurface Scale" in bsdf.inputs:
            bsdf.inputs["Subsurface Scale"].default_value = 0.07
    lw = nodes.new("ShaderNodeLayerWeight")
    lw.location = (-640, -160)
    lw.inputs["Blend"].default_value = 0.28
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (-420, -160)
    e0, e1 = ramp.color_ramp.elements[0], ramp.color_ramp.elements[1]
    e0.position, e0.color = 0.15, (*base, 1.0)
    e1.position, e1.color = 0.96, (*rim, 1.0)
    links.new(lw.outputs["Facing"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def emit_mat(name, color, strength=1.0):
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
def valve_geometry(name, side, bowl_depth, outline, normals, pmax, mats=None):
    """side=+1 -> front valve (outer face towards camera), -1 -> back valve."""
    cx, cz = S["C"]
    ux, uz = S["U"]
    nphi, nt = S["N_PHI"], S["N_T"]
    D = bowl_depth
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
        dist_u = math.hypot(x - ux, z - uz)
        crest = (0.5 * (1.0 + math.cos(nrib * math.pi * phi / pmax))) ** 0.62
        ramp = (smoothstep(0.08, 0.42, t) * (1.0 - smoothstep(fade_hi, 1.0, t))
                * smoothstep(0.14, 0.40, dist_u))
        return rib_amp * crest * ramp

    verts, faces, flat = [], [], []
    verts.append((cx, side * -(depth(0.0) + lip(0.0)), cz))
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
    verts.append((cx, side * (-depth(0.0) + t_max), cz))
    pole_in = len(verts) - 1
    # ---- rolled margin: interpolate sub-rings along a quarter-round profile so
    # the edge reads as a thick shell lip (not a flat chamfer / paper edge).
    K = 4
    bulge = S["RIM_BULGE"]
    rim_rings = [rings_out[-1]]
    for k in range(1, K):
        u = k / float(K)
        ang = u * math.pi * 0.5
        s_in = inset * (1.0 - math.cos(ang)) - bulge * math.sin(math.pi * u)
        y_off = t_edge * math.sin(ang)
        ring = []
        for i in range(nphi):
            bx, bz = outline[i]
            nx, nz = normals[i]
            x = bx - nx * s_in
            z = bz - nz * s_in
            ring.append(len(verts))
            verts.append((x, side * y_off, z))
        rim_rings.append(ring)
    rim_rings.append(rings_in[0])
    for r0, r1 in zip(rim_rings[:-1], rim_rings[1:]):
        for i in range(nphi):
            i2 = (i + 1) % nphi
            faces.append((r0[i], r0[i2], r1[i2], r1[i]))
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
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for k, poly in enumerate(me.polygons):
        poly.use_smooth = (k not in flat)
    # material slots: 0 = outer face, 1 = inner (nacre) face, 2 = margin lip
    for poly in me.polygons:
        if not poly.use_smooth:
            poly.material_index = 2
        elif poly.normal.y * side < 0.0:
            poly.material_index = 0
        else:
            poly.material_index = 1
    # "nacre" colour attribute: normalised shell radius t (0 = bowl centre,
    # 1 = margin).  Computed from the final coordinates (immune to any vertex
    # reordering) and stored in the mesh so the gradient rides with the valve.
    n_out = len(outline)
    rim_r = [math.hypot(bx - cx, bz - cz) for (bx, bz) in outline]
    ca = me.color_attributes.new(name="nacre", type='FLOAT_COLOR', domain='POINT')
    two_pi = 2.0 * math.pi
    for i, mv in enumerate(me.vertices):
        px, pz = mv.co.x, mv.co.z
        phi = math.atan2(px - cx, pz - cz)
        idx = int(round((math.pi - phi) / two_pi * n_out)) % n_out
        rr = rim_r[idx] if rim_r[idx] > 1e-6 else 1.0
        t = min(1.0, max(0.0, math.hypot(px - cx, pz - cz) / rr))
        ca.data[i].color = (t, 0.0, 0.0, 1.0)
    me.update()
    return me


def add_object(name, me, mat, origin=None):
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    if origin is not None:
        me.transform(Matrix.Translation(-Vector(origin)))
        obj.location = origin
    if mat:
        if isinstance(mat, (list, tuple)):
            for m in mat:
                obj.data.materials.append(m)
        else:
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
    bg.inputs[1].default_value = 0.06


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


def point_light(name, loc, energy, radius, color):
    data = bpy.data.lights.new(name, 'POINT')
    data.energy = energy
    data.shadow_soft_size = radius
    data.color = color
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    return obj


def receiver_light(name, loc, target, energy, size, color, receivers):
    """Area light linked so it ONLY illuminates `receivers`.

    This is the whole trick for the inverted contrast: the tray + pearl can be
    flooded with light while the big vertical fan in the background simply does
    not receive it, so it stays a deep violet instead of going pale and flat.
    Pure lighting control -- no material or geometry is touched.
    """
    obj = area_light(name, loc, target, energy, size, color)
    try:
        obj.light_linking.receiver_collection = receivers
    except Exception as exc:
        print("LIGHTLINK failed on", name, exc)
    return obj


def setup_lights(objs=None):
    t = (0.0, 0.0, 0.50)
    # ---- v13b lighting, matched against the reference image -----------------
    # The reference is BRIGHT and even: pale violet nacre, the fan going from a
    # slightly deeper violet at the top to a light one at the base, the bowl
    # glowing, and a soft luminous roll around the margin.
    # So: keep everything bright (do NOT crush the fan), just push the bowl a
    # notch above the fan and give it a top-light / bottom-light gradient.
    front_recv = bpy.data.collections.get("RecvFront")
    back_recv = bpy.data.collections.get("RecvBack")
    pearl_recv = bpy.data.collections.get("RecvPearl")

    def L(name, loc, target, energy, size, color, recv=None):
        if recv is not None:
            receiver_light(name, loc, target, energy, size, color, recv)
        else:
            area_light(name, loc, target, energy, size, color)

    def Lpt(name, loc, energy, radius, color, recv=None):
        """Point light (no aim point needed) with optional light linking."""
        obj = point_light(name, loc, energy, radius, color)
        if recv is not None:
            try:
                obj.light_linking.receiver_collection = recv
            except Exception as exc:
                print("LIGHTLINK failed on", name, exc)
        return obj

    # ---- TRAY + PEARL ---------------------------------------------------
    # Key: upper-LEFT, in front, SMALL and strong -> the tray's near-left wall
    # is lit and the far-right falls off, which is the readable direction the
    # reference has.  (A bowl is concave too, but its mouth faces UP, so the
    # upper-left key does light its left side -- opposite of the vertical fan.)
    L("Key", (-3.30, -2.55, 3.35), (0.0, -0.28, 0.22), 470, 1.6,
      (1.0, 0.975, 0.96), front_recv)
    # the tray's interior also needs light from above or it stays a black pit
    L("BowlTop", (0.05, -1.20, 2.70), (0.0, -0.30, 0.14), 150, 3.4,
      (1.0, 0.97, 1.0), front_recv)
    # Pearl: gets its own separate rig -- the tray key leaves its shadow side
    # almost black, and the reference pearl is luminous all over.
    #   PearlBody : broad soft wrap light  -> even, glowing body
    #   PearlEye  : small lamp, upper-left -> the concentrated highlight point
    # NOTE: in the OPEN state the pearl sits at world (0, -0.405, 0.029) -- the
    # lamps below are AIMED at that point (an earlier version aimed at z=0.46
    # and the highlight landed off the sphere, which is why it looked matte).
    PW = (0.0, -0.405, 0.029)
    # Specular placement.  A big area lamp at 900 W lit the WHOLE pearl through
    # its 0.30 sub-surface scattering, so there was no peak left to see -- the
    # ball just went uniformly bright.  The fix is a TINY point light brought
    # close: steep 1/r^2 falloff keeps the hot spot small and stops it from
    # flooding the body.
    #   V = pearl->camera = (0,-0.906,0.423)
    #   desired surface normal (visible, upper-left on screen): (-0.45,-0.30,0.84)
    #   L = 2(N.V)N - V ~ (-0.56,-0.53,0.63) -> lamp up-left and in front
    Lpt("PearlEye", (-0.26, -0.65, 0.32), 11.0, 0.012, (1.0, 1.0, 1.0),
        pearl_recv)
    # body wrap kept deliberately weak (it only shapes the shadow side)
    L("PearlBody", (-0.60, -2.55, 1.30), PW, 26, 2.2,
      (1.0, 0.985, 0.97), pearl_recv)
    L("PearlRim", (1.30, -1.90, 0.65), PW, 26, 1.9,
      (0.96, 0.94, 1.0), pearl_recv)
    # light through the shell from below = "lit from within"
    L("Under", (0.0, -1.50, -1.15), (0.0, -0.28, 0.05), 130, 3.0,
      (0.96, 0.91, 1.0), front_recv)

    # ---- FAN ------------------------------------------------------------
    # IMPORTANT geometry fact: the fan is a CONCAVE bowl facing the camera.
    # On a concave surface the FAR wall lights up, so a lamp on the upper-left
    # actually brightens the fan's lower-RIGHT inner wall.  To READ as
    # "upper-left bright, lower-right dark" (what the reference shows) the
    # fan's key has to come from the lower-right.  Allowed to be unphysical
    # per the brief -- only the result matters.
    L("FanKey", (2.55, -2.35, 0.15), (0.0, 0.0, 0.52), 300, 2.0,
      (1.0, 0.975, 0.95), back_recv)
    # weak fill from the opposite side keeps the dark corner from dying
    L("FanFill", (-2.60, -1.90, 1.15), (0.0, 0.0, 0.50), 26, 4.4,
      (0.88, 0.91, 1.0), back_recv)
    # translucency from behind, low, so the base keeps a soft glow
    L("BackGlow", (0.05, 1.20, 1.10), (0.0, 0.0, 0.40), 40, 3.2,
      (1.0, 0.95, 1.0), back_recv)

    # ---- rim light: keeps the margin luminous without repainting it
    L("Rim", (0.55, 3.05, 2.40), t, 55, 1.7, (1.0, 0.96, 0.95))


def sun_light(name, direction, energy, angle_deg=2.0):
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
    t = math.radians(S["CAM_TILT"])           # downward tilt of the view
    cam.rotation_euler = (math.radians(90.0) - t, 0.0, 0.0)
    cam.location = (0.0, -6.0 * math.cos(t), S["CAM_Z"] + 6.0 * math.sin(t))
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
        sc.render.dither_intensity = 0.0
    except Exception:
        pass
    try:
        sc.eevee.taa_render_samples = S["SAMPLES"]
    except Exception:
        pass
    for attr, val in (("use_shadows", True), ("use_raytracing", False),
                      ("use_gtao", True), ("gtao_distance", 0.25),
                      ("use_soft_shadows", True)):
        if hasattr(sc.eevee, attr):
            try:
                setattr(sc.eevee, attr, val)
            except Exception:
                pass
    # colour management: keep the violet saturated but never clip --
    # Khronos PBR Neutral is the best compromise here, AgX as fallback.
    cm = "Khronos PBR Neutral"
    for vt in ("Khronos PBR Neutral", "AgX", "Standard"):
        try:
            sc.view_settings.view_transform = vt
            cm = vt
            break
        except Exception:
            continue
    try:
        sc.view_settings.look = 'None'
        sc.view_settings.exposure = 0.0
        sc.view_settings.gamma = 1.0
    except Exception:
        pass
    print("COLORMGMT", cm)
    if os.environ.get("DSH_ENGINE") == "cycles":
        sc.render.engine = 'CYCLES'
        sc.cycles.device = 'CPU'
        sc.cycles.samples = int(os.environ.get("DSH_CY_SAMPLES", "64"))
        sc.cycles.use_denoising = os.environ.get("DSH_DENOISE", "1") == "1"
        sc.cycles.use_adaptive_sampling = True
        sc.cycles.max_bounces = 6
        sc.cycles.diffuse_bounces = 3
        sc.cycles.glossy_bounces = 3
        sc.cycles.transmission_bounces = 4
        try:
            sc.cycles.denoiser = 'OPENIMAGEDENOISE'
        except Exception:
            pass
        print("ENGINE CYCLES", sc.cycles.samples)


# --------------------------------------------------------------------- build
def build():
    clear_scene()
    setup_render()
    setup_world()
    setup_camera()

    # VIOLET NACRE ------------------------------------------------------------
    # outer: clean violet, matte-with-gloss + procedural growth-ring relief.
    # No pale ring at the margin -- the margin actually goes a touch deeper so
    # the silhouette reads as shell, not as a printed white outline.
    mat_outer = nacre_mat(
        "Shell_Outer",
        [(0.00, "#836CB4"), (0.55, "#7E67B0"), (0.92, "#76609E"), (1.00, "#9B84C4")],
        rough=0.68, metallic=0.0, coat=0.05, sss=0.08,
        film=380.0, spec=0.22, sheen_hex="#DBCFF1", sheen_amount=0.20,
        relief=dict(waves=19.0, wave_amp=0.55, noise_scale=4.4, noise_amp=0.55,
                    strength=0.24, distance=0.0030),
        grain=dict(scale=120.0, detail=1.6, bump_strength=0.48,
                   bump_distance=0.0032, rough_lo=0.45, rough_hi=0.93),
        mottle=(60.0, 0.32, "#63508F"))
    # inner: light violet nacre, bright centre fading softly outward
    mat_inner = nacre_mat(
        "Shell_InnerNacre",
        [(0.00, "#E2CFFF"), (0.40, "#CDB3EF"), (0.80, "#BC9FE2"), (1.00, "#B294DC")],
        rough=0.60, metallic=0.0, coat=0.04, sss=0.12,
        film=430.0, spec=0.24, sheen_hex="#ECE3FA", sheen_amount=0.32,
        sss_radius=(0.45, 0.24, 0.62),
        relief=dict(waves=19.0, wave_amp=0.40, noise_scale=4.4, noise_amp=0.34,
                    strength=0.30, distance=0.0038),
        grain=dict(scale=125.0, detail=1.7, bump_strength=0.55,
                   bump_distance=0.0036, rough_lo=0.34, rough_hi=0.88),
        mottle=(62.0, 0.36, "#9C7DC6"))
    # margin band: pale VIOLET-white and translucent (it is thin now: T_EDGE 0.005)
    mat_lip = nacre_mat(
        "Shell_Lip",
        [(0.00, "#B9A5DF"), (0.55, "#CBB8EC"), (1.00, "#DCCFF4")],
        rough=0.46, metallic=0.0, coat=0.04, sss=0.34,
        film=0.0, spec=0.20, sheen_hex="#E2D8F5", sheen_amount=0.22,
        sss_radius=(0.58, 0.44, 0.82), sss_scale=0.04)
    shell_mats = (mat_outer, mat_inner, mat_lip)
    mat_pearl = pearl_mat()

    outline, pmax = build_outline(S["N_PHI"])
    normals = outline_normals(outline)
    hinge = (0.0, 0.0, S["HINGE_Z"])

    me_f = valve_geometry("FrontValveMesh", +1, S["D_FRONT"], outline, normals, pmax, mats=shell_mats)
    front = add_object("FrontValve", me_f, shell_mats, origin=hinge)

    me_b = valve_geometry("BackValveMesh", -1, S["D_BACK"], outline, normals, pmax, mats=shell_mats)
    back = add_object("BackValve", me_b, shell_mats)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=112, ring_count=56,
                                         radius=S["PEARL_R"], location=(0, 0, 0))
    pearl = bpy.context.object
    pearl.name = "Pearl"
    pearl.data.materials.append(mat_pearl)
    for p in pearl.data.polygons:
        p.use_smooth = True
    pearl.location = PEARL_LOCAL

    # Light-linking receiver collections: the tray (+ pearl) can be flooded
    # while the background fan keeps a dim source of its own.  Needs a depsgraph
    # update so Cycles sees the memberships on the very first render.
    front_recv = bpy.data.collections.new("RecvFront")
    back_recv = bpy.data.collections.new("RecvBack")
    pearl_recv = bpy.data.collections.new("RecvPearl")
    sc = bpy.context.scene
    for coll in (front_recv, back_recv, pearl_recv):
        sc.collection.children.link(coll)
    scene_coll = sc.collection
    for ob in (front, pearl):
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        front_recv.objects.link(ob)
    for c in list(pearl.users_collection):
        c.objects.unlink(pearl)
    pearl_recv.objects.link(pearl)
    for c in list(back.users_collection):
        c.objects.unlink(back)
    back_recv.objects.link(back)
    # keep them reachable from the scene root too (light linking only needs the
    # collection, but this keeps the outliner sane)
    bpy.context.view_layer.update()
    setup_lights()

    return dict(front=front, back=back, pearl=pearl,
                cam=bpy.context.scene.camera,
                mat_shell=shell_mats[0], mat_pearl=mat_pearl)


def set_state(objs, deg):
    rad = math.radians(deg)
    objs["front"].rotation_euler[0] = rad
    R = Matrix.Rotation(rad, 4, 'X')
    hz = Vector((0.0, 0.0, S["HINGE_Z"]))
    objs["pearl"].location = R @ (Vector(PEARL_LOCAL) - hz) + hz
    objs["pearl"].rotation_euler[0] = rad


def render(path, res=None):
    sc = bpy.context.scene
    if res:
        sc.render.resolution_x = res
        sc.render.resolution_y = res
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("RENDER", path)


def auto_frame(objs, margin=0.06, samples=13):
    """Fit the ortho camera to ALL animation states (fixed camera, nothing clipped)."""
    t = math.radians(S["CAM_TILT"])
    up = Vector((0.0, math.sin(t), math.cos(t)))
    lo, hi, xmax = 1e9, -1e9, 0.0
    for k in range(samples):
        set_state(objs, 90.0 * k / (samples - 1.0))
        bpy.context.view_layer.update()
        for key in ("front", "back", "pearl"):
            o = objs[key]
            mw = o.matrix_world
            n = len(o.data.vertices)
            for i in range(0, n, 7):
                p = mw @ o.data.vertices[i].co
                u = p.dot(up)
                lo = min(lo, u)
                hi = max(hi, u)
                xmax = max(xmax, abs(p.x))
    height, width = hi - lo, 2.0 * xmax
    scale = max(height, width) / (1.0 - 2.0 * margin)
    cam_z = 0.5 * (lo + hi) / math.cos(t)
    cam = objs["cam"]
    cam.data.ortho_scale = scale
    cam.location = (0.0, -6.0 * math.cos(t), cam_z + 6.0 * math.sin(t))
    return {"ortho_scale": scale, "cam_z": cam_z, "u_lo": lo, "u_hi": hi,
            "width": width, "height": height, "margin": margin}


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
    report = {"spec": {k: v for k, v in S.items()},
              "pearl_local": list(PEARL_LOCAL), "states": {}}
    blend = os.path.join(PROJ, "white_shell_v13.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    print("BLEND", blend)

    all_objs = [objs["front"], objs["back"], objs["pearl"]]
    # symmetry evidence: valves are exact mirrors of each other about y=0
    set_state(objs, 0.0)
    bpy.context.view_layer.update()
    mwf = objs["front"].matrix_world.copy()
    mwb = objs["back"].matrix_world.copy()
    vf = objs["front"].data.vertices
    vb = objs["back"].data.vertices
    dev = 0.0
    for i in range(min(len(vf), len(vb))):
        a = mwf @ vf[i].co
        b = mwb @ vb[i].co
        dev = max(dev, abs(a.x - b.x), abs(a.y + b.y), abs(a.z - b.z))
    report["symmetry"] = {"front_verts": len(vf), "back_verts": len(vb),
                          "max_mirror_deviation": dev}
    print("SYMMETRY", report["symmetry"])
    report["frame"] = auto_frame(objs)
    print("FRAME", report["frame"])
    only = [s.strip() for s in os.environ.get("DSH_STATES", "").split(",") if s.strip()]
    all_states = [("closed", 0.0), ("half", 45.0), ("open", 90.0)]
    states = [s for s in all_states if (not only or s[0] in only)]
    for tag, deg in states:
        set_state(objs, deg)
        bpy.context.view_layer.update()
        lo, hi = bbox_world(all_objs)
        report["states"][tag] = {"deg": deg, "bbox_lo": lo, "bbox_hi": hi,
                                 "size": [hi[i] - lo[i] for i in range(3)]}
        render(os.path.join(OUT, "v13_white_%s_%03d.png" % (tag, int(deg))))

    if os.environ.get("DSH_FAST"):
        # quick material look-dev: only the three states
        with open(os.path.join(PROJ, "build_report_v13.json"), "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
        print("FAST DONE")
        return

    # ---------------- reference only: strict front camera (no tilt)
    cam0 = objs["cam"]
    keep = (cam0.location.copy(), cam0.rotation_euler.copy(), cam0.data.ortho_scale)
    cam0.location = (0.0, -6.0, S["CAM_Z"])
    cam0.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    for tag, deg in (("closed", 0.0), ("half", 45.0), ("open", 90.0)):
        set_state(objs, deg)
        render(os.path.join(CHK, "frontview_%s_%03d.png" % (tag, int(deg))))
    cam0.location = keep[0]
    cam0.rotation_euler = keep[1]
    cam0.data.ortho_scale = keep[2]

    # ---------------- diagnostics
    sc.render.resolution_x = 600
    sc.render.resolution_y = 600
    cam = objs["cam"]
    old = (cam.location.copy(), cam.rotation_euler.copy(), cam.data.ortho_scale)

    def aim(loc, target, scale):
        cam.location = loc
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        cam.data.ortho_scale = scale

    # side view of the closed shell: the two valves mating along y=0
    set_state(objs, 0.0)
    cam.location = (4.6, 0.0, 0.50)
    cam.rotation_euler = (math.radians(90.0), 0.0, math.radians(90.0))
    cam.data.ortho_scale = 1.25
    render(os.path.join(CHK, "diag_side_closed.png"))
    # margin close-up
    cam.location = (4.6, 0.0, 0.985)
    cam.data.ortho_scale = 0.26
    render(os.path.join(CHK, "diag_side_rim_zoom.png"))

    # 3/4 views
    aim((-2.9, -4.8, 3.0), (0.0, 0.0, 0.48), 1.75)
    set_state(objs, 0.0)
    render(os.path.join(CHK, "diag_34_closed.png"))
    set_state(objs, 90.0)
    render(os.path.join(CHK, "diag_34_open.png"))

    # pearl seat close-up (open): pearl resting in the bottom of the tray
    aim((1.6, -2.8, 1.35), (0.0, -0.40, 0.10), 0.85)
    render(os.path.join(CHK, "diag_pearl_seat.png"))

    # ---- material close-ups (nacre / pearl / lip)
    set_state(objs, 90.0)
    aim((0.0, -3.4, 2.6), (0.0, -0.40, 0.05), 1.10)
    render(os.path.join(CHK, "mat_inner.png"))
    aim((1.25, -3.0, 0.95), (0.0, -0.36, 0.14), 0.72)
    render(os.path.join(CHK, "mat_pearl.png"))
    set_state(objs, 0.0)
    aim((-1.5, -3.2, 1.35), (-0.18, 0.0, 0.80), 0.58)
    render(os.path.join(CHK, "mat_lip.png"))

    # front valve alone, opened flat, seen from above with a raking sun:
    # the concavity must be obvious (bowl, not plate)
    sun = sun_light("QCSun", (0.80, 0.45, -0.70), 1.7, 2.0)
    world_bg = bpy.context.scene.world.node_tree.nodes.get("Background")
    keep_world = world_bg.inputs[1].default_value
    objs["back"].hide_render = True
    objs["pearl"].hide_render = True
    set_state(objs, 90.0)
    world_bg.inputs[1].default_value = 0.05
    sun.data.energy = 2.6
    aim((-1.7, -3.4, 2.2), (0.0, -0.42, 0.03), 1.30)
    render(os.path.join(CHK, "diag_front_bowl.png"))
    world_bg.inputs[1].default_value = keep_world
    sun.data.energy = 1.7
    objs["back"].hide_render = False
    objs["pearl"].hide_render = False
    # raking sun on the closed shell (ribs / lip)
    aim((0.0, -6.0, S["CAM_Z"]), (0.0, -6.0, S["CAM_Z"]), S["CAM_SCALE"])
    cam.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    set_state(objs, 0.0)
    render(os.path.join(CHK, "qc_sun_closed.png"))
    set_state(objs, 90.0)
    render(os.path.join(CHK, "qc_sun_open.png"))
    bpy.data.objects.remove(sun, do_unlink=True)

    # bottom close-up: the symmetric auricle "feet" (小啾啾)
    set_state(objs, 0.0)
    tt = math.radians(S["CAM_TILT"])
    cam.location = (0.0, -6.0 * math.cos(tt), 0.065 + 6.0 * math.sin(tt))
    cam.rotation_euler = (math.radians(90.0) - tt, 0.0, 0.0)
    cam.data.ortho_scale = 0.56
    render(os.path.join(CHK, "diag_bottom_zoom.png"))

    # ---------------- opening sequence (9 samples) + two-tone parts split
    sc.render.resolution_x = 420
    sc.render.resolution_y = 420
    cam.location, cam.rotation_euler = old[0], old[1]
    cam.data.ortho_scale = S["CAM_SCALE"]
    for k in range(9):
        deg = 90.0 * k / 8.0
        set_state(objs, deg)
        render(os.path.join(CHK, "anim_%02d.png" % k))
    # two-tone: front valve darker so the mechanism is unmistakable
    mat_alt = clay_mat("Clay_ShellFront", (0.40, 0.39, 0.43), 0.55, 0.30)
    old_mats = list(objs["front"].data.materials)
    objs["front"].data.materials.clear()
    objs["front"].data.materials.append(mat_alt)
    for tag, deg in (("closed", 0.0), ("half", 45.0), ("open", 90.0)):
        set_state(objs, deg)
        render(os.path.join(CHK, "parts_%s_%03d.png" % (tag, int(deg))))
    objs["front"].data.materials.clear()
    for m in old_mats:
        objs["front"].data.materials.append(m)

    # ---------------- pearl poke-through check (strict FRONT camera: the red line
    # "珍珠不能从正面穿出壳外" is defined in the front view)
    cam.location = (0.0, -6.0, S["CAM_Z"])
    cam.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    cam.data.ortho_scale = S["CAM_SCALE"]
    sc.view_settings.view_transform = 'Standard'
    tmp_mat = emit_mat("PearlCheck", (1.0, 0.0, 1.0), 1.0)
    saved = list(objs["pearl"].data.materials)
    objs["pearl"].data.materials.clear()
    objs["pearl"].data.materials.append(tmp_mat)
    sc.render.resolution_x = 380
    sc.render.resolution_y = 380
    for deg in (0, 10, 20, 30, 40, 50, 60, 70, 80, 90):
        set_state(objs, deg)
        render(os.path.join(CHK, "pearl_%02d.png" % deg))
    objs["pearl"].data.materials.clear()
    for m in saved:
        objs["pearl"].data.materials.append(m)
    # front-valve silhouette masks
    objs["back"].hide_render = True
    objs["pearl"].hide_render = True
    for deg in (0, 10, 20, 30, 40, 50, 60, 70, 80, 90):
        set_state(objs, deg)
        render(os.path.join(CHK, "front_%02d.png" % deg))
    objs["back"].hide_render = False
    objs["pearl"].hide_render = False
    sc.view_settings.view_transform = 'AgX'
    set_state(objs, 0.0)
    render(os.path.join(CHK, "state_closed_check.png"))

    report["render"] = {"res": S["RES"], "samples": S["SAMPLES"],
                        "engine": sc.render.engine,
                        "cam_scale": S["CAM_SCALE"], "cam_z": S["CAM_Z"]}
    with open(os.path.join(PROJ, "build_report_v13.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print("DONE")


if __name__ == "__main__":
    main()




























































