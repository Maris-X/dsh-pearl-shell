# -*- coding: utf-8 -*-
"""v18 — pearl STATE GLOW layer on top of the FROZEN v17 look.

Nothing about the v17 look is touched: build_shell_v17.py is imported and its
build() is called verbatim (geometry, shell materials, lights, colour
management, camera).  This module only ADDS three things after that:

  1. a rim-weighted Emission inside the pearl material  ("glow from inside")
  2. a soft radial halo billboard sitting AT the pearl centre depth, so the
     opaque pearl hides its middle and only the outward falloff reads
     ("淡淡一圈，往外很长很软地衰减")
  3. N deterministic magic sparks (soft dot + faint cross arms) on fixed
     positions, each with its own twinkle phase

Everything is deterministic (fixed RNG seed, fixed layout), so every frame of
a sequence has identical star positions — only brightness changes.

Layer contract (see README_v18_glow_blue.md):
  A_open            shells + pearl + halo, FIXED glow level, NO stars
  B_breath_full     shells + pearl + halo + stars   (breath level per frame)
  B_breath_glowonly shells HIDDEN, same camera      (breath level per frame)

Usage (never call directly, use render_frames_v18.py):
    import build_shell_v18_glow as V18
    ctx = V18.build_v18()
"""
import importlib.util
import json
import math
import os
import random

import bpy
from mathutils import Vector

PROJ = r"E:\DSH_Chat\DSH_Common\whale-ball\desktop-pet\blender3d_v2"

# --------------------------------------------------------------------- params
P = dict(
    # --- state colour -------------------------------------------------------
    # v1.3 起向「克莱因蓝 International Klein Blue (#002FA7)」靠：
    #   GLOW_HEX  自发光色芯 —— 比 IKB 略亮一档（纯 IKB 在发光强度下会发闷发黑）
    #   PEARL_TINT / PEARL_TINT_HEX  珍珠本体染色，这是压掉红绿通道的关键
    #   HALO_HEX  外圈柔光，取 IKB 提亮版，读起来还是那个钴蓝家族
    #   STAR_HEX  星辉留一点冷白蓝，小尺寸下才看得见，纯 IKB 会糊成深斑
    GLOW_HEX="#2FA8EE",
    HALO_HEX="#47BEFF",
    STAR_HEX="#BCD6FF",
    PEARL_TINT_HEX="#00406E",   # 本体染色目标色（海浪蓝 #0077BE 的压暗版；直接用原色会被 v17 五灯顶亮去饱和成灰蓝）
    PEARL_TINT=1.00,            # 峰值时本体 100% 混向海浪蓝（谷值混 0%，回到暖白）
    # 染色底线：谷值不退回暖白，否则整颗珠子在「白→蓝」之间跳，像变色灯而不是呼吸。
    # 0.62 让谷值仍是清楚的钴蓝，只是暗下来 —— 呼吸读作「明暗」，色相基本不动。
    PEARL_TINT_FLOOR=0.00,      # 谷值不染色 -> 呼吸是「暖白 <-> 海浪蓝」
    PEARL_BRIGHT_MIN=1.00,      # 不再用亮度呼吸（v1.4 那样会把谷值压黑）；改由色相呼吸
    # 峰值时压掉珍珠表面的三层白光（釉面 Coat / 次表面 SSS / 镜面 Specular），
    # 否则强光会把深蓝抬成亮蓝。0.9 = 峰值压掉 90%，谷值不动。
    PEARL_KILL_COAT=0.995,
    PEARL_KILL_SSS=0.98,
    PEARL_KILL_SPEC=0.99,

    # --- 1. emission inside the pearl --------------------------------------
    # Principled "Emission Strength" = (base + rim * Facing^power) * breath_level
    # v1.0 = 0.006/0.26/4.2   只有轮廓一圈蓝
    # v1.1 = 0.30/0.90/1.4    整颗泛蓝但仍偏天蓝
    # v1.2 = 1.20/0.90/1.4    105px 珍珠 B-R +0.192
    # v1.3 = 1.00/0.40/1.4    加本体染色做克莱因蓝；rim 降下来，因为染色已经把
    #                         整个球体压成深钴蓝，再叠高强度发光会糊成一块蓝饼
    PEARL_EMIT_BASE=1.250,
    PEARL_EMIT_RIM=0.950,
    PEARL_EMIT_POWER=1.4,

    # --- 2. halo billboard --------------------------------------------------
    # disc half-size = HALO_EXT * pearl_radius ; gaussian peaked at t = 1.0
    HALO_EXT=2.80,          # disc extends to 3.00 R
    HALO_SIGMA=0.90,        # gaussian width in units of R (outward)
    HALO_STR=80.00,          # emission strength at the peak
    HALO_INNER=0.90,
    HALO_FRONT=0.45,        # 光晕片向相机前移多少个珍珠半径（避免被托盘前唇切断）
    # 柔光强度 = STR * level^HALO_POW。1.0 = 线性（v1.3 最终取线性：
    # 因为 QA 口径已改为「同一像素对 level=0 帧的蓝色增量」，线性即可读出 0.277）
    HALO_POW=1.0,

    # --- 3. magic sparks ----------------------------------------------------
    # Sizes are in WORLD units; the pearl radius is 0.278 and covers ~87 px of
    # the 512 render, so 1 world unit ~ 311 px.  A spark must survive the
    # downscale to 105 px, i.e. its core needs to be >= ~2 px there.
    #
    # Positions are laid out in SCREEN space (0 deg = right, 90 deg = up) and
    # deliberately avoid the 60..120 deg band: sparks that far above the pearl
    # land on the fan valve and read as blue blotches on the shell instead of
    # sparks around the pearl.  Star angles/radii are listed explicitly so the
    # layout is identical in every frame and every run.
    STAR_COUNT=7,
    STAR_SEED=20261111,
    STAR_ANGLES_DEG=[-12.0, 28.0, 152.0, 190.0, 218.0, 258.0, 322.0],
    STAR_RADII=[1.06, 1.12, 1.08, 1.16, 1.04, 1.10, 1.14],
    STAR_R_MIN=1.04,        # distance from pearl centre, in pearl radii
    STAR_R_MAX=1.16,
    STAR_CORE_MIN=0.0130,   # gaussian sigma of the spark core, world units
    STAR_CORE_MAX=0.0190,
    STAR_CORE_FOCUS=0.0240, # the one or two "focus" sparks
    STAR_STR_MIN=3.60,
    STAR_STR_MAX=8.00,
    STAR_TWINKLE_MIN=0.32,  # a spark never goes fully dark
    STAR_ARM=0.26,          # cross-arm brightness relative to the core
    STAR_ARM_LEN=2.1,       # arm length in core sigmas
    STAR_FRONT=1.90,        # depth offset towards camera, in pearl radii

    # --- breath level -------------------------------------------------------
    # 主人要求：呼吸谷值不能闪灭，仍要有淡淡辉光（峰值 20~30%）。
    # 0.16 是**实测标定值**：两条验收指标会互相拉扯——
    #   0.13 → 内环 0.178（低于下限）/ 珍珠 B-R 0.236
    #   0.19 → 内环 0.245 / 珍珠 B-R 0.331（超上限）
    # 0.16 让两条同时落进 0.20~0.30。
    BREATH_FLOOR=0.19,
)

try:
    _ovr = os.environ.get("DSH_V18_PARAMS")
    if _ovr:
        P.update(json.loads(_ovr))
except Exception as exc:      # pragma: no cover - never break a render on this
    print("V18 param override failed:", exc)


# ------------------------------------------------------------------ utilities
def load_v17():
    path = os.path.join(PROJ, "build_shell_v17.py")
    spec = importlib.util.spec_from_file_location("build_shell_v17", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


V17 = None


def _srgb(hexstr):
    return V17.srgb(hexstr)


def _sock(sockets, *names):
    for n in names:
        if n in sockets:
            return sockets[n]
    raise KeyError("no socket among %s in %s" % (names, [s.name for s in sockets]))


def _math(nodes, op, a=None, b=None, loc=(0, 0), clamp=False):
    n = nodes.new("ShaderNodeMath")
    n.operation = op
    n.location = loc
    n.use_clamp = clamp
    if a is not None:
        if hasattr(a, "is_output"):
            n.inputs[0].default_value = 0.0
        else:
            n.inputs[0].default_value = a
    if b is not None:
        n.inputs[1].default_value = b
    return n


# ---------------------------------------------------- 1. pearl self-emission
def patch_pearl(mat, hexcol=None, base=None, rim=None, power=None,
                tint_hex=None, tint_amt=None):
    """珍珠的「状态色」两层：本体染色 + 自发光。

    v1.3 新增本体染色（tint）——为了做克莱因蓝：
      只靠 Emission 加蓝，本质是往暖白珠子上「加光」，红绿通道压不下去，
      结果永远是浅淡天蓝。IKB 那种深邃发闷的钴蓝，必须把本体 Base Color
      也往深蓝里拽，否则红绿分量一直把蓝往白里拉。
      tint 用 MixRGB 把 v17 的珠体渐变色与状态深蓝按 `tint_amt * level` 混合：
      level=0 完全回到 v17 暖白，峰值是深钴蓝 —— 呼吸因此同时有明暗与色相变化。
    """
    hexcol = hexcol or P["GLOW_HEX"]
    base = P["PEARL_EMIT_BASE"] if base is None else base
    rim = P["PEARL_EMIT_RIM"] if rim is None else rim
    power = P["PEARL_EMIT_POWER"] if power is None else power
    tint_hex = tint_hex or P["PEARL_TINT_HEX"]
    tint_amt = P["PEARL_TINT"] if tint_amt is None else tint_amt

    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get("Principled BSDF")
    ecol = _sock(bsdf.inputs, "Emission Color", "Emission")
    estr = _sock(bsdf.inputs, "Emission Strength")
    if len(getattr(ecol, "default_value", [])) == 4:
        ecol.default_value = (*_srgb(hexcol), 1.0)

    # --- 本体染色：把原本直接连进 Base Color 的那根线改接到 MixRGB 之后 -----
    base_sock = bsdf.inputs["Base Color"]
    src_links = list(base_sock.links)
    tint_pw = _math(nodes, 'POWER', b=1.0, loc=(-760, 380))
    tint_pw.name = "PearlTintPow"
    tint_fac = _math(nodes, 'MULTIPLY', b=tint_amt, loc=(-200, 300))
    tint_fac.name = "PearlTintFac"
    links.new(tint_pw.outputs[0], tint_fac.inputs[0])   # fac = level^pow * tint_amt
    mix = nodes.new("ShaderNodeMixRGB")
    mix.name = "PearlTintMix"
    mix.location = (0, 300)
    mix.blend_type = 'MIX'
    mix.inputs["Color2"].default_value = (*_srgb(tint_hex), 1.0)
    links.new(tint_fac.outputs[0], mix.inputs["Fac"])
    if src_links:
        src = src_links[0]
        links.new(src.from_socket, mix.inputs["Color1"])
        links.remove(src)
    else:
        mix.inputs["Color1"].default_value = (*_srgb("#F2DCE0"), 1.0)

    # --- 本体亮度呼吸（v1.4 新增，主人反馈「呼吸看不出来」）----------------
    # v1.3 只让 Emission/halo 呼吸、本体色相恒定，整颗球几乎不变，肉眼很难看出来。
    # 这里再给 Base Color 乘一档亮度系数：
    #     bright = BRIGHT_MIN + (1 - BRIGHT_MIN) * level
    # 直接改漫反射亮度 —— 比加发光更"实"，小尺寸下也能看出球在变亮/变暗。
    bri_min = float(P.get("PEARL_BRIGHT_MIN", 1.0))
    bright = _math(nodes, 'MULTIPLY', a=1.0, loc=(-120, 240))
    bright.name = "PearlBright"
    bright.label = "PearlBright"
    # 输入0 = 染色后的本体色；输入1 由 set_pearl_emit 写
    lm = _math(nodes, 'MULTIPLY', b=(1.0 - bri_min), loc=(-330, 240))
    add_l = _math(nodes, 'ADD', b=bri_min, loc=(-450, 240))
    links.new(lm.outputs[0], add_l.inputs[0])
    links.new(add_l.outputs[0], bright.inputs[1])
    links.new(mix.outputs["Color"], bright.inputs[0])
    links.new(bright.outputs[0], base_sock)
    bright_lvl = lm.inputs[0]      # 由 set_pearl_emit 写入 level

    # --- 压掉白光的三个通道（做深钴蓝的关键）-------------------------------
    # v17 的珍珠靠涂了釉的暖白撑起质感：Coat 高光、SSS 透出的粉白、
    # Specular 的镜面反射，这三样在强光下会往深蓝里掺白，颜色就永远停在「亮蓝」。
    # 峰值时按 level 把它们压下去，蓝色才沉得住；谷值仍保留原样（呼吸=明暗）。
    whiteout = {}
    for sock_name, base_val, kill_key in (
            ("Coat Weight", 0.55, "PEARL_KILL_COAT"),
            ("Subsurface Weight", 0.42, "PEARL_KILL_SSS"),
            ("Specular IOR Level", 0.42, "PEARL_KILL_SPEC")):
        if sock_name in bsdf.inputs:
            whiteout[sock_name] = (bsdf.inputs[sock_name], base_val,
                                   float(P.get(kill_key, 0.0)))

    lw = nodes.new("ShaderNodeLayerWeight")
    lw.location = (-700, -520)
    lw.inputs["Blend"].default_value = 0.35

    pw = _math(nodes, 'POWER', b=power, loc=(-520, -520))
    links.new(lw.outputs["Facing"], pw.inputs[0])

    mul = _math(nodes, 'MULTIPLY', b=rim, loc=(-340, -520))
    links.new(pw.outputs[0], mul.inputs[0])

    add = _math(nodes, 'ADD', b=base, loc=(-160, -520))
    links.new(mul.outputs[0], add.inputs[0])

    # 呼吸标定：整条自发光（不只是 rim 顶）都乘 level。
    # 强辉光下若只缩 rim 项，base 这一大块恒定不动，谷/峰会被抬到 0.53，
    # 呼吸就几乎看不出来（实测过）。必须整体缩放。
    lvl = _math(nodes, 'MULTIPLY', a=1.0, loc=(20, -520))
    links.new(add.outputs[0], lvl.inputs[0])
    links.new(lvl.outputs[0], estr)
    print("V18 pearl: emit base=%.3f rim=%.3f pow=%.2f | tint=%.2f*%s (tint_pow=%.2f)"
          % (base, rim, power, tint_amt, tint_hex,
             float(P.get("PEARL_TINT_POW", 1.0))))
    return {"strength_node": lvl, "shape_node": add,
            "tint_node": tint_pw, "tint_fac": tint_fac,
            "tint_amt": tint_amt, "whiteout": whiteout,
            "bright_level": bright_lvl,
            "base": base, "rim": rim}


def set_pearl_emit(state, level):
    """level 0..1 同时缩放珍珠自发光与本体染色。

    v1.0 只缩 rim、保留恒定 base；v1.1 强辉光下 base 很大，谷值被抬到峰值 0.53，
    呼吸就废了，改成整体乘 level。v1.3 起染色也乘 level：谷值回到暖白、峰值深钴蓝。
    """
    st = state["pearl_emit"]
    st["strength_node"].inputs[1].default_value = max(0.0, level)
    if "tint_node" in st:
        # 染色 = tint_amt * (FLOOR + (1-FLOOR)*level)
        # 谷值仍保持 FLOOR 比例的钴蓝，呼吸只改明暗，不改色相。
        fl = float(P.get("PEARL_TINT_FLOOR", 0.0))
        st["tint_node"].inputs[0].default_value = fl + (1.0 - fl) * max(0.0, level)
    for _name, (sock, base_val, kill) in st.get("whiteout", {}).items():
        # 白光通道压制。PEARL_KILL_FOLLOW_LEVEL=1（默认）时按 kill*level 压，
        # 峰值深蓝、谷值保留 v17 釉面；=0 时恒定压 kill（本体全程一个色）。
        follow = float(P.get("PEARL_KILL_FOLLOW_LEVEL", 1.0))
        k = kill * (follow * max(0.0, level) + (1.0 - follow))
        sock.default_value = base_val * (1.0 - k)
    if "bright_level" in st:
        # 本体亮度呼吸：bright = BRIGHT_MIN + (1-BRIGHT_MIN)*level
        st["bright_level"].default_value = max(0.0, level)


# ------------------------------------------------------- 2. halo billboard
def make_halo(pearl, cam, R, strength=None, ext=None, sigma=None, hexcol=None):
    """Camera-parallel disc at the pearl centre depth with a radial gaussian.

    Being exactly at the pearl centre depth, the opaque pearl itself masks the
    disc centre, so what survives is a ring whose brightest band is just
    inside the pearl silhouette, falling away softly outwards.
    """
    strength = P["HALO_STR"] if strength is None else strength
    ext = P["HALO_EXT"] if ext is None else ext
    sigma = P["HALO_SIGMA"] if sigma is None else sigma
    hexcol = hexcol or P["HALO_HEX"]

    bpy.ops.mesh.primitive_plane_add(size=2.0, location=(0, 0, 0))
    ob = bpy.context.object
    ob.name = "PearlHalo"
    half = ext * R
    ob.scale = (half, half, 1.0)

    mat = bpy.data.materials.new("PearlHaloMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    mix = nodes.new("ShaderNodeMixShader")
    mix.location = (400, 0)
    em = nodes.new("ShaderNodeEmission")
    em.location = (200, -160)
    em.inputs["Color"].default_value = (*_srgb(hexcol), 1.0)
    tr = nodes.new("ShaderNodeBsdfTransparent")
    tr.location = (200, 100)

    tex = nodes.new("ShaderNodeTexCoord")
    tex.location = (-900, 0)
    sub = nodes.new("ShaderNodeVectorMath")
    sub.operation = 'SUBTRACT'
    sub.location = (-700, 0)
    sub.inputs[1].default_value = (0.5, 0.5, 0.0)
    links.new(tex.outputs["Generated"], sub.inputs[0])
    ln = nodes.new("ShaderNodeVectorMath")
    ln.operation = 'LENGTH'
    ln.location = (-520, 0)
    links.new(sub.outputs["Vector"], ln.inputs[0])          # 0 .. 0.707
    # normalise to t = r / R  (Generated radius 0.5 -> half = ext*R  => 2*ext)
    tmul = _math(nodes, 'MULTIPLY', b=2.0 * ext, loc=(-340, 0))
    links.new(ln.outputs["Value"], tmul.inputs[0])
    tsub = _math(nodes, 'SUBTRACT', b=1.0, loc=(-160, 0))
    links.new(tmul.outputs[0], tsub.inputs[0])              # t - 1
    tdiv = _math(nodes, 'DIVIDE', b=sigma, loc=(20, 0))
    links.new(tsub.outputs[0], tdiv.inputs[0])
    tsq = _math(nodes, 'MULTIPLY', loc=(180, 200))
    links.new(tdiv.outputs[0], tsq.inputs[0])
    links.new(tdiv.outputs[0], tsq.inputs[1])
    tsq2 = _math(nodes, 'MULTIPLY', b=-1.0, loc=(340, 200))
    links.new(tsq.outputs[0], tsq2.inputs[0])
    expn = _math(nodes, 'EXPONENT', loc=(500, 200))
    links.new(tsq2.outputs[0], expn.inputs[0])
    # kill the inside of the ring explicitly (hidden by the pearl anyway)
    inner = _math(nodes, 'GREATER_THAN', b=P["HALO_INNER"], loc=(180, -160))
    links.new(tmul.outputs[0], inner.inputs[0])
    fac = _math(nodes, 'MULTIPLY', loc=(340, 40), clamp=True)
    links.new(expn.outputs[0], fac.inputs[0])
    links.new(inner.outputs[0], fac.inputs[1])

    links.new(fac.outputs[0], mix.inputs["Fac"])
    links.new(tr.outputs[0], mix.inputs[1])
    links.new(em.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs["Surface"])

    ob.data.materials.append(mat)
    ob.visible_shadow = False
    ob.rotation_euler = cam.rotation_euler.copy()
    return {"obj": ob, "mat": mat, "em": em, "half": half,
            "base_strength": strength}


def set_halo(state, level):
    """柔光强度 = base * level^HALO_POW。

    v1.3b：HALO_POW 默认 2.2。原因——克莱因蓝的蓝在 Rec.709 亮度里权重只有
    0.0722，线性缩放时呼吸在亮度上几乎量不出（实测环带谷/峰被压到 1.0 附近），
    加个幂次把谷值压得更低，呼吸的「起伏」才真正看得出来。
    """
    h = state["halo"]
    pw = float(P.get("HALO_POW", 1.0))
    h["em"].inputs["Strength"].default_value = (
        h["base_strength"] * (max(0.0, level) ** pw))


# ----------------------------------------------------------- 3. magic sparks
def star_material(name, hexcol, core_w, arm_len_w, half_w, base_strength):
    """Soft dot + faint cross arms.

    All widths are given in WORLD units and converted to the plane's Generated
    0..1 space here, so changing a spark's plane size never changes its shape:
        generated = world / (2 * half_w)
    """
    core_frac = core_w / (2.0 * half_w)
    arm_frac = arm_len_w / (2.0 * half_w)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (900, 0)
    mix = nodes.new("ShaderNodeMixShader")
    mix.location = (700, 0)
    em = nodes.new("ShaderNodeEmission")
    em.location = (500, -200)
    em.inputs["Color"].default_value = (*_srgb(hexcol), 1.0)
    em.inputs["Strength"].default_value = base_strength
    tr = nodes.new("ShaderNodeBsdfTransparent")
    tr.location = (500, 120)

    tex = nodes.new("ShaderNodeTexCoord")
    tex.location = (-1000, 0)
    sep = nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-820, 0)
    links.new(tex.outputs["Generated"], sep.inputs[0])
    hx = _math(nodes, 'SUBTRACT', b=0.5, loc=(-640, 120))
    links.new(sep.outputs["X"], hx.inputs[0])
    hy = _math(nodes, 'SUBTRACT', b=0.5, loc=(-640, -120))
    links.new(sep.outputs["Y"], hy.inputs[0])

    # --- core: exp(-(r/core_frac)^2), r = hypot(hx, hy) -------------------
    comb = nodes.new("ShaderNodeCombineXYZ")
    comb.location = (-460, 0)
    links.new(hx.outputs[0], comb.inputs["X"])
    links.new(hy.outputs[0], comb.inputs["Y"])
    ln = nodes.new("ShaderNodeVectorMath")
    ln.operation = 'LENGTH'
    ln.location = (-300, 0)
    links.new(comb.outputs["Vector"], ln.inputs[0])
    cdiv = _math(nodes, 'DIVIDE', b=core_frac, loc=(-140, 0))
    links.new(ln.outputs["Value"], cdiv.inputs[0])
    csq = _math(nodes, 'MULTIPLY', loc=(20, 160))
    links.new(cdiv.outputs[0], csq.inputs[0])
    links.new(cdiv.outputs[0], csq.inputs[1])
    cneg = _math(nodes, 'MULTIPLY', b=-1.0, loc=(180, 160))
    links.new(csq.outputs[0], cneg.inputs[0])
    cexp = _math(nodes, 'EXPONENT', loc=(340, 160))
    links.new(cneg.outputs[0], cexp.inputs[0])

    # --- cross arms: e^-(x/w)^2 * e^-(y/L)^2  +  e^-(y/w)^2 * e^-(x/L)^2 --
    def gauss(sock, width, loc):
        d = _math(nodes, 'DIVIDE', b=width, loc=loc)
        links.new(sock, d.inputs[0])
        sq = _math(nodes, 'MULTIPLY', loc=(loc[0] + 160, loc[1]))
        links.new(d.outputs[0], sq.inputs[0])
        links.new(d.outputs[0], sq.inputs[1])
        ng = _math(nodes, 'MULTIPLY', b=-1.0, loc=(loc[0] + 320, loc[1]))
        links.new(sq.outputs[0], ng.inputs[0])
        ex = _math(nodes, 'EXPONENT', loc=(loc[0] + 480, loc[1]))
        links.new(ng.outputs[0], ex.inputs[0])
        return ex.outputs[0]

    arm_w = core_frac * 0.55
    arm_l = arm_frac
    ax = gauss(hx.outputs[0], arm_w, (-640, 420))     # thin in x
    ay = gauss(hy.outputs[0], arm_l, (0, 420))        # long in y
    m1 = _math(nodes, 'MULTIPLY', loc=(520, 420))
    links.new(ax, m1.inputs[0])
    links.new(ay, m1.inputs[1])
    bx = gauss(hx.outputs[0], arm_l, (-640, 660))
    by = gauss(hy.outputs[0], arm_w, (0, 660))
    m2 = _math(nodes, 'MULTIPLY', loc=(520, 660))
    links.new(bx, m2.inputs[0])
    links.new(by, m2.inputs[1])
    arms = _math(nodes, 'ADD', loc=(680, 540))
    links.new(m1.outputs[0], arms.inputs[0])
    links.new(m2.outputs[0], arms.inputs[1])
    arms2 = _math(nodes, 'MULTIPLY', b=P["STAR_ARM"], loc=(840, 540))
    links.new(arms.outputs[0], arms2.inputs[0])

    both = _math(nodes, 'MAXIMUM', loc=(1000, 340), clamp=True)
    links.new(cexp.outputs[0], both.inputs[0])
    links.new(arms2.outputs[0], both.inputs[1])

    links.new(both.outputs[0], mix.inputs["Fac"])
    links.new(tr.outputs[0], mix.inputs[1])
    links.new(em.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], out.inputs["Surface"])
    return {"mat": mat, "em": em, "base_strength": base_strength}


def build_stars(pearl, cam, R, count=None, seed=None, with_stars=True):
    count = P["STAR_COUNT"] if count is None else count
    seed = P["STAR_SEED"] if seed is None else seed
    rng = random.Random(seed)
    stars = []
    if not with_stars or count <= 0:
        return stars
    for i in range(count):
        if P.get("STAR_ANGLES_DEG"):
            ang = math.radians(P["STAR_ANGLES_DEG"][i % len(P["STAR_ANGLES_DEG"])])
            rad = P["STAR_RADII"][i % len(P["STAR_RADII"])]
        else:
            ang = (2.0 * math.pi * i / count) + rng.uniform(-0.42, 0.42)
            rad = rng.uniform(P["STAR_R_MIN"], P["STAR_R_MAX"])
        core = rng.uniform(P["STAR_CORE_MIN"], P["STAR_CORE_MAX"])
        strength = rng.uniform(P["STAR_STR_MIN"], P["STAR_STR_MAX"])
        # one focus spark (plus a softer second one) carries the eye
        if i == 0:
            core = P["STAR_CORE_FOCUS"]
            strength = P["STAR_STR_MAX"]
        elif i == 2:
            core = P["STAR_CORE_MAX"] * 1.35
            strength = P["STAR_STR_MAX"] * 0.78
        arm_len = P["STAR_ARM_LEN"] * core
        half_w = arm_len * 1.7
        info = star_material("StarMat_%02d" % i, P["STAR_HEX"],
                             core_w=core, arm_len_w=arm_len,
                             half_w=half_w, base_strength=strength)
        bpy.ops.mesh.primitive_plane_add(size=2.0, location=(0, 0, 0))
        ob = bpy.context.object
        ob.name = "Star_%02d" % i
        ob.scale = (half_w, half_w, 1.0)
        ob.data.materials.append(info["mat"])
        ob.visible_shadow = False
        ob.rotation_euler = cam.rotation_euler.copy()
        stars.append({
            "obj": ob,
            "info": info,
            "dx": rad * R * math.cos(ang),
            "dy": rad * R * math.sin(ang),
            "depth": P["STAR_FRONT"] * R,
            "phase": rng.uniform(0.0, 1.0),
            "base": strength,
            "core": core,
            "radius": rad,
            "angle": ang,
        })
    return stars


def camera_basis(cam):
    mw = cam.matrix_world
    right = Vector((mw[0][0], mw[0][1], mw[0][2])).normalized()
    up = Vector((mw[1][0], mw[1][1], mw[1][2])).normalized()
    # camera looks along -Z; "towards the camera" is +Z
    towards_cam = Vector((mw[2][0], mw[2][1], mw[2][2])).normalized()
    return right, up, towards_cam


def place_layers(state):
    """Position halo + sparks relative to the pearl's CURRENT world location."""
    pearl = state["objs"]["pearl"]
    cam = state["objs"]["cam"]
    right, up, fwd = camera_basis(cam)
    c = pearl.matrix_world.translation.copy()

    halo = state.get("halo")
    if halo is not None:
        # v1.6：光晕片往相机方向前移 HALO_FRONT*R。
        # 原来贴在珍珠球心深度，下半圈全被托盘前唇挡住，雾圈只剩上半个弧；
        # 前移之后光晕盖在托盘内壁之上，才看得出是「球周围一圈雾」。
        fwd_off = float(P.get("HALO_FRONT", 0.0)) * V17.S["PEARL_R"]
        halo["obj"].location = c + fwd * fwd_off
        halo["obj"].rotation_euler = cam.rotation_euler.copy()

    for s in state["stars"]:
        s["obj"].location = (c + right * s["dx"] + up * s["dy"] + fwd * s["depth"])
        s["obj"].rotation_euler = cam.rotation_euler.copy()
    bpy.context.view_layer.update()


def set_star_phase(state, u):
    """u = 0..1 position in the breath loop; each spark has its own phase."""
    for s in state["stars"]:
        a = 0.5 - 0.5 * math.cos(2.0 * math.pi * (u + s["phase"]))
        lvl = P["STAR_TWINKLE_MIN"] + (1.0 - P["STAR_TWINKLE_MIN"]) * a
        s["info"]["em"].inputs["Strength"].default_value = s["base"] * lvl


def set_star_static(state, level=1.0):
    for s in state["stars"]:
        s["info"]["em"].inputs["Strength"].default_value = s["base"] * level


# ------------------------------------------------------------------- assembly
def build_v18(with_stars=True, glow=True):
    global V17
    V17 = load_v17()
    objs = V17.build()
    R = V17.S["PEARL_R"]

    state = {"objs": objs, "layers": None}
    if glow:
        state["pearl_emit"] = patch_pearl(objs["mat_pearl"])
        state["halo"] = make_halo(objs["pearl"], objs["cam"], R)
    state["stars"] = build_stars(objs["pearl"], objs["cam"], R,
                                 with_stars=with_stars)
    state["R"] = R
    return state


def apply_level(state, level):
    """level 0..1 -> glow brightness for this frame (breath level / fixed)."""
    if "pearl_emit" in state:
        set_pearl_emit(state, level)
    if "halo" in state:
        set_halo(state, level)


def set_state_v18(state, deg):
    V17.set_state(state["objs"], deg)
    bpy.context.view_layer.update()
    place_layers(state)


def hide_shells(state, hide=True):
    objs = state["objs"]
    for key in ("front", "back"):
        objs[key].hide_render = bool(hide)


def breath_amp(i, n):
    u = i / float(n)
    return 0.5 * (1.0 - math.cos(2.0 * math.pi * u))


def breath_level(i, n):
    """Brightness multiplier for breath frame i of n (peak 1.0, floor BREATH_FLOOR)."""
    return P["BREATH_FLOOR"] + (1.0 - P["BREATH_FLOOR"]) * breath_amp(i, n)
