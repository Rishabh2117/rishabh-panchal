"""
Build a realistic, continuous-mesh rigged Spider-Man in Blender 5.3.1
with twist-free 2-bone hinge IK, Dual-Quaternion volume preservation,
Grip finger bones, pixel-smooth shader suit paneling, and Shrinkwrapped webbing:

  1. HangDown (Front): Upside-down hang with diamond-flared knees, red boots
     pressed together pinching the silver web thread, and fists gripping the web.
  2. WallCrawlUp (Dorsal/Back 3/4, 24 frames): Asymmetric wall climb facing
     into the wall — red back spider emblem, high-reaching arm with clavicle shrug
     and 5 splayed fingers planted on the wall plane, opposite knee driven high.

Run headless:
  blender --background --python build_spiderman.py
"""

import os
import math
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler, kdtree

SCRIPT_DIR = (
    os.path.dirname(os.path.abspath(__file__))
    if "__file__" in globals()
    else (os.path.dirname(bpy.data.filepath) if bpy.data.filepath else r"c:\xampp\htdocs\rishabh-panchal\blender")
)
RENDERS_DIR = os.path.join(SCRIPT_DIR, "renders")
os.makedirs(RENDERS_DIR, exist_ok=True)
BLEND_PATH = os.path.join(SCRIPT_DIR, "spider-scrollbar.blend")


# ---------------------------------------------------------------------------
# Scene & Shader Helpers
# ---------------------------------------------------------------------------

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def get_or_create_collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if not col:
        col = bpy.data.collections.new(name)
        target = parent if parent else bpy.context.scene.collection
        target.children.link(col)
    return col


def link_exclusively(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def set_bsdf(bsdf, key, val):
    sock = bsdf.inputs.get(key)
    if sock is not None:
        sock.default_value = val


def make_material(name, color, roughness=0.34, metallic=0.0, coat=0.0,
                  coat_rough=0.18, specular=0.55, emission=None, emission_strength=0.0):
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name)
    if hasattr(mat, "use_nodes") and not mat.node_tree:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (450, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    set_bsdf(bsdf, "Base Color", color)
    set_bsdf(bsdf, "Roughness", roughness)
    set_bsdf(bsdf, "Metallic", metallic)
    set_bsdf(bsdf, "Specular IOR Level", specular)
    set_bsdf(bsdf, "Coat Weight", coat)
    set_bsdf(bsdf, "Coat Roughness", coat_rough)
    if emission is not None and emission_strength > 0:
        set_bsdf(bsdf, "Emission Color", emission)
        set_bsdf(bsdf, "Emission Strength", emission_strength)
    return mat


def make_spider_suit_material():
    """
    Unified tailored Spider-Man suit shader driven by Subsurf-smoothed `suit_red` attribute.
    Produces razor-sharp curved suit seams with black border piping & subtle fabric texture.
    """
    mat = bpy.data.materials.new("SpiderSuit_Unified")
    if hasattr(mat, "use_nodes") and not mat.node_tree:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (780, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (440, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "suit_red"
    attr.location = (-460, 120)

    ramp_col = nt.nodes.new("ShaderNodeValToRGB")
    ramp_col.location = (-100, 220)
    cr = ramp_col.color_ramp
    cr.interpolation = 'LINEAR'
    cr.elements[0].position = 0.45
    cr.elements[0].color = (0.060, 0.215, 0.815, 1.0)
    cr.elements[1].position = 0.485
    cr.elements[1].color = (0.020, 0.020, 0.026, 1.0)
    e2 = cr.elements.new(0.515)
    e2.color = (0.020, 0.020, 0.026, 1.0)
    e3 = cr.elements.new(0.55)
    e3.color = (0.52, 0.020, 0.024, 1.0)
    nt.links.new(attr.outputs["Fac"], ramp_col.inputs["Fac"])
    nt.links.new(ramp_col.outputs["Color"], bsdf.inputs["Base Color"])

    ramp_rough = nt.nodes.new("ShaderNodeValToRGB")
    ramp_rough.location = (-100, -10)
    rr = ramp_rough.color_ramp
    rr.elements[0].position = 0.42
    rr.elements[0].color = (0.36, 0.36, 0.36, 1.0)
    rr.elements[1].position = 0.58
    rr.elements[1].color = (0.28, 0.28, 0.28, 1.0)
    nt.links.new(attr.outputs["Fac"], ramp_rough.inputs["Fac"])
    nt.links.new(ramp_rough.outputs["Color"], bsdf.inputs["Roughness"])

    set_bsdf(bsdf, "Specular IOR Level", 0.62)
    set_bsdf(bsdf, "Coat Weight", 0.32)
    set_bsdf(bsdf, "Coat Roughness", 0.16)

    attr_pos = nt.nodes.new("ShaderNodeAttribute")
    attr_pos.attribute_name = "rest_pos"
    attr_pos.location = (-680, -240)

    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.location = (-440, -240)
    vor.feature = 'DISTANCE_TO_EDGE'
    vor.inputs["Scale"].default_value = 95.0
    vor.inputs["Randomness"].default_value = 0.05
    nt.links.new(attr_pos.outputs["Vector"], vor.inputs["Vector"])

    ramp_seam = nt.nodes.new("ShaderNodeValToRGB")
    ramp_seam.location = (-420, -40)
    rs = ramp_seam.color_ramp
    rs.elements[0].position = 0.44
    rs.elements[0].color = (1.0, 1.0, 1.0, 1.0)
    rs.elements[1].position = 0.50
    rs.elements[1].color = (0.0, 0.0, 0.0, 1.0)
    rs2 = rs.elements.new(0.56)
    rs2.color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(attr.outputs["Fac"], ramp_seam.inputs["Fac"])

    math_mix = nt.nodes.new("ShaderNodeMath")
    math_mix.operation = 'MULTIPLY_ADD'
    math_mix.location = (-160, -180)
    math_mix.inputs[1].default_value = 0.25
    nt.links.new(vor.outputs["Distance"], math_mix.inputs[0])
    nt.links.new(ramp_seam.outputs["Color"], math_mix.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (120, -180)
    bump.inputs["Strength"].default_value = 0.14
    bump.inputs["Distance"].default_value = 0.0025
    nt.links.new(math_mix.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def setup_studio(col_studio):
    scene = bpy.context.scene
    available = [e.identifier for e in scene.render.bl_rna.properties['engine'].enum_items]
    for pref in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT'):
        if pref in available:
            scene.render.engine = pref
            break

    scene.render.resolution_x = 288
    scene.render.resolution_y = 384
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 24

    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.look = 'None'

    world = bpy.data.worlds.new("StudioWorld")
    if hasattr(world, "use_nodes") and not world.node_tree:
        world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.04, 0.05, 0.08, 1.0)
        bg.inputs["Strength"].default_value = 0.42
    scene.world = world

    cam_data = bpy.data.cameras.new("ScrollbarCam")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = 2.02
    cam_obj = bpy.data.objects.new("ScrollbarCam", cam_data)
    cam_obj.location = (0.0, -5.5, 0.90)
    cam_obj.rotation_euler = (math.pi / 2, 0.0, 0.0)
    link_exclusively(cam_obj, col_studio)
    scene.camera = cam_obj

    def aim_at(obj, target):
        direction = Vector(target) - obj.location
        obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()

    def add_area_light(name, loc, target, energy, size, color):
        ld = bpy.data.lights.new(name=name, type='AREA')
        ld.energy = energy
        ld.size = size
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        lo.location = Vector(loc)
        aim_at(lo, target)
        link_exclusively(lo, col_studio)
        return lo

    add_area_light("KeyLight", (-2.8, -3.7, 2.5), (0.0, 0.0, 0.95), 255, 2.2, (1.0, 0.96, 0.92))
    add_area_light("FillLight", (3.2, -3.0, 1.3), (0.0, 0.0, 0.92), 140, 2.8, (0.78, 0.87, 1.0))
    add_area_light("RimLight_R", (2.1, 2.6, 2.4), (0.0, 0.0, 1.0), 420, 1.8, (1.0, 1.0, 1.0))
    add_area_light("RimLight_L", (-2.1, 2.5, 1.9), (0.0, 0.0, 0.95), 290, 1.8, (0.90, 0.95, 1.0))
    add_area_light("BounceLight", (0.0, -2.6, -0.7), (0.0, 0.0, 0.95), 75, 2.5, (0.88, 0.92, 1.0))
    return cam_obj


# ---------------------------------------------------------------------------
# Parametric Athletic Anatomy Surface Helpers
# ---------------------------------------------------------------------------

def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def head_surface_point(theta, phi, offset=0.0):
    cx, cy, cz = 0.0, -0.008, 1.665
    rx, ry, rz = 0.114, 0.128, 0.150

    cp, sp = math.cos(phi), math.sin(phi)
    st, ct = math.sin(theta), math.cos(theta)

    jaw_taper = 1.0
    if sp < 0.08:
        t = min(1.0, (0.08 - sp) / 1.08)
        jaw_taper = 1.0 - 0.28 * (t ** 1.25)
        if ct > 0.0:
            ry += 0.015 * (t ** 1.15) * (1.0 - t * 0.45) * (ct ** 1.35)

    cheek = 1.0 + 0.05 * math.exp(-((sp + 0.10) / 0.26) ** 2) * (abs(st) ** 1.4)
    cranium = 1.0 + 0.06 * max(0.0, sp) * (1.0 - 0.28 * max(0.0, ct))

    x = (rx * jaw_taper * cheek * cranium + offset) * cp * st
    y = -(ry * cranium + offset) * cp * ct
    z = (rz + offset) * sp
    if sp < -0.22 and ct > 0.2:
        z -= 0.014 * ((-sp - 0.22) / 0.78) * (ct ** 1.4)
    return Vector((cx + x, cy + y, cz + z))


def torso_profile_at(z):
    pts = [
        (0.840, 0.154, 0.112,  0.006),
        (0.905, 0.156, 0.115,  0.006),
        (0.960, 0.144, 0.106,  0.003),
        (1.015, 0.134, 0.098,  0.001),
        (1.085, 0.138, 0.100, -0.001),
        (1.155, 0.156, 0.112, -0.005),
        (1.225, 0.184, 0.126, -0.010),
        (1.295, 0.206, 0.132, -0.011),
        (1.365, 0.212, 0.124, -0.008),
        (1.425, 0.174, 0.102,  0.000),
        (1.470, 0.072, 0.072,  0.002),
        (1.525, 0.062, 0.064, -0.001),
        (1.565, 0.060, 0.062, -0.004),
    ]
    if z <= pts[0][0]:
        return pts[0][1:]
    if z >= pts[-1][0]:
        return pts[-1][1:]
    for i in range(len(pts) - 1):
        z0, rx0, ry0, yo0 = pts[i]
        z1, rx1, ry1, yo1 = pts[i + 1]
        if z0 <= z <= z1:
            t = smoothstep((z - z0) / (z1 - z0))
            return (rx0 + (rx1 - rx0) * t, ry0 + (ry1 - ry0) * t, yo0 + (yo1 - yo0) * t)
    return pts[-1][1:]


def torso_point(angle, z, offset=0.0):
    rx, ry, yo = torso_profile_at(z)
    sx, cy = math.sin(angle), math.cos(angle)

    pec = 0.0
    if 1.19 <= z <= 1.39 and cy > 0.15:
        zh = math.sin((z - 1.19) / 0.20 * math.pi)
        pec = 0.014 * zh * (cy ** 1.5) * (0.65 + 0.35 * abs(math.sin(angle * 2.0)))

    back = 0.0
    if 0.84 <= z <= 0.96 and cy < -0.1:
        zh = math.sin((z - 0.84) / 0.12 * math.pi)
        back += 0.018 * zh * ((-cy) ** 1.5) * (0.55 + 0.45 * abs(math.sin(angle * 2.0)))
    if 1.15 <= z <= 1.39 and cy < -0.15:
        zh = math.sin((z - 1.15) / 0.24 * math.pi)
        back += 0.013 * zh * ((-cy) ** 1.3) * (0.65 + 0.35 * abs(math.sin(angle * 2.0)))

    return Vector(((rx + offset) * sx, -(ry + offset + pec + back) * cy + yo, z))


def suit_red_mask_value(p: Vector) -> float:
    x, y, z = p.x, p.y, p.z
    ax = abs(x)

    def band(val, thresh, width=0.018):
        return smoothstep((val - (thresh - width * 0.5)) / width)

    red = 0.0
    red = max(red, band(z, 1.44, 0.020))

    if 0.84 <= z <= 1.04 and ax < 0.22:
        front_dip = 0.022 * max(0.0, -y / 0.11) ** 1.5
        belt = min(band(z, 0.915 - front_dip, 0.016), 1.0 - band(z, 1.002 - front_dip * 0.4, 0.016))
        red = max(red, belt)

    if y < 0.05 and ax < 0.24 and 0.96 <= z <= 1.46:
        t_z = smoothstep((z - 1.00) / 0.38)
        half_w = 0.044 + 0.165 * (t_z ** 0.85)
        front_zone = 1.0 - band(y, 0.018, 0.026)
        width_zone = 1.0 - band(ax, half_w, 0.020)
        z_zone = band(z, 0.99, 0.018)
        red = max(red, front_zone * width_zone * z_zone)

    if y >= -0.02 and ax < 0.24 and z >= 1.24:
        arch_z = 1.300 + 0.048 * math.cos(min(math.pi * 0.5, ax * 6.8))
        red = max(red, band(z, arch_z, 0.020))

    if ax > 0.18 and 1.18 <= z <= 1.50:
        cuff_x = 0.525 - 0.018 * abs((z - 1.372) / 0.055)
        glove = band(ax, cuff_x, 0.018)
        stripe_z = 1.382 - 0.028 * max(0.0, 0.28 - ax) / 0.10
        stripe = band(z, stripe_z, 0.018)
        red = max(red, glove, stripe)

    if z < 0.47:
        cuff_z = 0.420 - 0.018 * max(0.0, y / 0.07)
        boot = 1.0 - band(z, cuff_z, 0.018)
        red = max(red, boot)

    return max(0.0, min(1.0, red))


# ---------------------------------------------------------------------------
# Continuous Manifold Quad Spider-Man Mesh Builder
# ---------------------------------------------------------------------------

def build_continuous_body(col_char, suit_mat):
    bm = bmesh.new()
    N_TORSO = 24
    torso_angles = [(i + 0.5) * (2.0 * math.pi / N_TORSO) for i in range(N_TORSO)]

    z_levels = [
        0.855, 0.905, 0.960, 1.015, 1.085, 1.155,
        1.225, 1.295, 1.365, 1.425, 1.470, 1.525, 1.565,
    ]
    torso_rings = [[bm.verts.new(torso_point(ang, z)) for ang in torso_angles] for z in z_levels]

    head_phis = [-0.72, -0.52, -0.28, -0.04, 0.22, 0.50, 0.80, 1.12, 1.38]
    head_rings = []
    for r_idx, phi in enumerate(head_phis):
        ring = []
        for ang in torso_angles:
            p = head_surface_point(ang, phi)
            if r_idx == 0:
                p = torso_point(ang, 1.595) * 0.35 + p * 0.65
            ring.append(bm.verts.new(p))
        head_rings.append(ring)
    top_pole = bm.verts.new(head_surface_point(0.0, math.pi / 2 - 0.01))

    arm_l_spans = {3, 4, 5, 6, 7}
    arm_r_spans = {15, 16, 17, 18, 19}

    for r in range(len(torso_rings) - 1):
        r0, r1 = torso_rings[r], torso_rings[r + 1]
        for i in range(N_TORSO):
            ni = (i + 1) % N_TORSO
            if 6 <= r <= 8 and (i in arm_l_spans or i in arm_r_spans):
                continue
            bm.faces.new((r0[i], r0[ni], r1[ni], r1[i])).smooth = True

    all_head_rings = [torso_rings[-1]] + head_rings
    for r in range(len(all_head_rings) - 1):
        r0, r1 = all_head_rings[r], all_head_rings[r + 1]
        for i in range(N_TORSO):
            ni = (i + 1) % N_TORSO
            bm.faces.new((r0[i], r0[ni], r1[ni], r1[i])).smooth = True
    last_hr = head_rings[-1]
    for i in range(N_TORSO):
        ni = (i + 1) % N_TORSO
        bm.faces.new((last_hr[i], last_hr[ni], top_pole)).smooth = True

    hip = torso_rings[0]
    c1_l = bm.verts.new(Vector((0.030, -0.026, 0.824)))
    c1_r = bm.verts.new(Vector((-0.030, -0.026, 0.824)))
    c2_l = bm.verts.new(Vector((0.030,  0.030, 0.824)))
    c2_r = bm.verts.new(Vector((-0.030,  0.030, 0.824)))
    for q in ((hip[23], hip[0], c1_l, c1_r), (c1_r, c1_l, c2_l, c2_r), (c2_r, c2_l, hip[11], hip[12])):
        bm.faces.new(q).smooth = True

    leg_l_start = [hip[i] for i in range(0, 12)] + [c2_l, c1_l]
    leg_r_start = [hip[i] for i in range(12, 24)] + [c1_r, c2_r]

    def build_leg_branch(start_ring, side):
        hip_center = Vector((side * 0.106, 0.004, 0.835))
        leg_stations = [
            (0.785,  0.002, side * 0.105, 0.084, 0.090),
            (0.710, -0.002, side * 0.104, 0.087, 0.094),
            (0.610, -0.006, side * 0.103, 0.077, 0.082),
            (0.515, -0.012, side * 0.102, 0.060, 0.063),
            (0.475, -0.008, side * 0.102, 0.058, 0.060),
            (0.410,  0.004, side * 0.102, 0.065, 0.069),
            (0.330,  0.014, side * 0.102, 0.066, 0.071),
            (0.220,  0.008, side * 0.102, 0.049, 0.052),
            (0.115,  0.004, side * 0.102, 0.042, 0.045),
        ]
        base_angles = [math.atan2(v.co.y - hip_center.y, v.co.x - hip_center.x) for v in start_ring]

        prev_ring = start_ring
        for st_idx, (zc, yc, xc, rx, ry) in enumerate(leg_stations):
            new_ring = []
            for k, ang in enumerate(base_angles):
                px, py = xc + rx * math.cos(ang), yc + ry * math.sin(ang)
                p = prev_ring[k].co * 0.30 + Vector((px, py, zc)) * 0.70 if st_idx == 0 else Vector((px, py, zc))
                new_ring.append(bm.verts.new(p))
            for k in range(len(prev_ring)):
                nk = (k + 1) % len(prev_ring)
                bm.faces.new((new_ring[k], new_ring[nk], prev_ring[nk], prev_ring[k])).smooth = True
            prev_ring = new_ring

        foot_specs = [
            (-0.015, 0.068, 0.043, 0.047, -28),
            (-0.065, 0.042, 0.045, 0.035, -62),
            (-0.130, 0.030, 0.047, 0.027, -82),
            (-0.195, 0.022, 0.037, 0.019, -88),
            (-0.228, 0.017, 0.019, 0.012, -90),
        ]
        for fy, fz, frx, frz, rot_deg in foot_specs:
            rot_m = Matrix.Rotation(math.radians(rot_deg), 3, 'X')
            new_ring = []
            for ang in base_angles:
                wp = Vector((side * 0.102, fy, fz)) + rot_m @ Vector((frx * math.cos(ang), frz * math.sin(ang), 0.0))
                wp.z = max(0.004, wp.z)
                new_ring.append(bm.verts.new(wp))
            for k in range(len(prev_ring)):
                nk = (k + 1) % len(prev_ring)
                bm.faces.new((new_ring[k], new_ring[nk], prev_ring[nk], prev_ring[k])).smooth = True
            prev_ring = new_ring

        toe_pole = bm.verts.new(Vector((side * 0.102, -0.240, 0.016)))
        for k in range(len(prev_ring)):
            nk = (k + 1) % len(prev_ring)
            bm.faces.new((toe_pole, prev_ring[nk], prev_ring[k])).smooth = True

    build_leg_branch(leg_l_start, +1)
    build_leg_branch(leg_r_start, -1)

    arm_l_socket = [
        torso_rings[6][3], torso_rings[6][4], torso_rings[6][5], torso_rings[6][6], torso_rings[6][7], torso_rings[6][8],
        torso_rings[7][8], torso_rings[8][8], torso_rings[9][8],
        torso_rings[9][7], torso_rings[9][6], torso_rings[9][5], torso_rings[9][4], torso_rings[9][3],
        torso_rings[8][3], torso_rings[7][3],
    ]
    arm_r_socket = [
        torso_rings[6][15], torso_rings[6][16], torso_rings[6][17], torso_rings[6][18], torso_rings[6][19], torso_rings[6][20],
        torso_rings[7][20], torso_rings[8][20], torso_rings[9][20],
        torso_rings[9][19], torso_rings[9][18], torso_rings[9][17], torso_rings[9][16], torso_rings[9][15],
        torso_rings[8][15], torso_rings[7][15],
    ]

    def build_arm_branch(socket_ring, side):
        sx_center = Vector((side * 0.215, 0.002, 1.335))
        socket_angles = [math.atan2(v.co.z - sx_center.z, v.co.y - sx_center.y) for v in socket_ring]
        arm_stations = [
            (side * 0.245, -0.002, 1.355, 0.076, 0.080),
            (side * 0.320,  0.000, 1.368, 0.065, 0.068),
            (side * 0.420,  0.002, 1.372, 0.060, 0.063),
            (side * 0.500,  0.004, 1.372, 0.051, 0.052),
            (side * 0.555,  0.002, 1.372, 0.055, 0.057),
            (side * 0.655,  0.000, 1.372, 0.049, 0.050),
            (side * 0.745, -0.001, 1.372, 0.038, 0.035),
        ]

        prev_ring = socket_ring
        for st_idx, (xx, yy, zz, ry, rz) in enumerate(arm_stations):
            new_ring = []
            for k, ang in enumerate(socket_angles):
                p = Vector((xx, yy + ry * math.cos(ang), zz + rz * math.sin(ang)))
                if st_idx == 0:
                    p = prev_ring[k].co * 0.30 + p * 0.70
                new_ring.append(bm.verts.new(p))
            for k in range(len(prev_ring)):
                nk = (k + 1) % len(prev_ring)
                if side > 0:
                    bm.faces.new((prev_ring[k], prev_ring[nk], new_ring[nk], new_ring[k])).smooth = True
                else:
                    bm.faces.new((new_ring[k], new_ring[nk], prev_ring[nk], prev_ring[k])).smooth = True
            prev_ring = new_ring

        bot_indices = [15, 0, 1, 2, 3, 4, 5, 6]
        top_indices = [7, 8, 9, 10, 11, 12, 13, 14]
        palm_y_bot = [-0.034, -0.024, -0.014, -0.004,  0.006,  0.016,  0.026,  0.035]
        palm_y_top = [ 0.035,  0.026,  0.016,  0.006, -0.004, -0.014, -0.024, -0.034]

        mid_palm_ring, knuckle_ring = [None] * 16, [None] * 16
        for j in range(8):
            k_b, k_t = bot_indices[j], top_indices[j]
            yb, yt = palm_y_bot[j], palm_y_top[j]
            arch_b = -0.013 - 0.003 * (1.0 - (yb / 0.036) ** 2)
            arch_t =  0.012 + 0.004 * (1.0 - (yt / 0.036) ** 2)
            mid_palm_ring[k_b] = bm.verts.new(prev_ring[k_b].co * 0.42 + Vector((side * 0.790, yb * 0.96, 1.372 + arch_b * 1.10)) * 0.58)
            mid_palm_ring[k_t] = bm.verts.new(prev_ring[k_t].co * 0.42 + Vector((side * 0.790, yt * 0.96, 1.372 + arch_t * 1.10)) * 0.58)
            knuckle_ring[k_b] = bm.verts.new(Vector((side * 0.835, yb, 1.370 + arch_b)))
            knuckle_ring[k_t] = bm.verts.new(Vector((side * 0.835, yt, 1.370 + arch_t)))

        for k in range(16):
            nk = (k + 1) % 16
            if side > 0:
                bm.faces.new((prev_ring[k], prev_ring[nk], mid_palm_ring[nk], mid_palm_ring[k])).smooth = True
            else:
                bm.faces.new((mid_palm_ring[k], mid_palm_ring[nk], prev_ring[nk], prev_ring[k])).smooth = True

        thumb_quad = None
        for k in range(16):
            nk = (k + 1) % 16
            if k == 14:
                thumb_quad = ([mid_palm_ring[14], mid_palm_ring[15], knuckle_ring[15], knuckle_ring[14]] if side > 0
                              else [knuckle_ring[14], knuckle_ring[15], mid_palm_ring[15], mid_palm_ring[14]])
                continue
            if side > 0:
                bm.faces.new((mid_palm_ring[k], mid_palm_ring[nk], knuckle_ring[nk], knuckle_ring[k])).smooth = True
            else:
                bm.faces.new((knuckle_ring[k], knuckle_ring[nk], mid_palm_ring[nk], mid_palm_ring[k])).smooth = True

        t = [knuckle_ring[top_indices[7 - j]] for j in range(8)]
        b = [knuckle_ring[bot_indices[j]] for j in range(8)]
        for gap_j in (1, 3, 5):
            q = (b[gap_j], b[gap_j + 1], t[gap_j + 1], t[gap_j]) if side > 0 else (t[gap_j], t[gap_j + 1], b[gap_j + 1], b[gap_j])
            bm.faces.new(q).smooth = True

        def extrude_finger(loop4, dir_vec, length, r_tip=0.62, curl_deg=20):
            d0 = dir_vec.normalized()
            curl_axis = Vector((0.0, 1.0, 0.0))
            d1 = (Matrix.Rotation(math.radians(side * curl_deg * 0.45), 3, curl_axis) @ d0).normalized()
            d2 = (Matrix.Rotation(math.radians(side * curl_deg), 3, curl_axis) @ d0).normalized()
            c0 = sum((v.co for v in loop4), Vector((0, 0, 0))) / 4.0
            offsets0 = [v.co - c0 for v in loop4]
            p_prev, cur_c, last_f = loop4, c0, 0.0
            for frac, d_seg, rscale in ((0.38, d0, 0.94), (0.72, d1, 0.80), (1.00, d2, r_tip)):
                cur_c = cur_c + d_seg * (length * (frac - last_f))
                last_f = frac
                rot_seg = d0.rotation_difference(d_seg).to_matrix()
                p_next = [bm.verts.new(cur_c + (rot_seg @ off) * rscale) for off in offsets0]
                for i in range(4):
                    ni = (i + 1) % 4
                    bm.faces.new((p_prev[i], p_prev[ni], p_next[ni], p_next[i])).smooth = True
                p_prev = p_next
            tip_c = bm.verts.new(cur_c + d2 * (length * 0.09))
            for i in range(4):
                bm.faces.new((p_prev[i], p_prev[(i + 1) % 4], tip_c)).smooth = True

        for f_j, fdir, flen, fcurl in [
            (0, Vector((side * 1.0, -0.34, -0.06)), 0.072, 16),
            (2, Vector((side * 1.0, -0.09, -0.09)), 0.080, 18),
            (4, Vector((side * 1.0,  0.14, -0.11)), 0.074, 20),
            (6, Vector((side * 1.0,  0.38, -0.13)), 0.060, 22),
        ]:
            loop = [b[f_j], b[f_j + 1], t[f_j + 1], t[f_j]] if side > 0 else [t[f_j], t[f_j + 1], b[f_j + 1], b[f_j]]
            extrude_finger(loop, fdir, flen, r_tip=0.62, curl_deg=fcurl)
        extrude_finger(thumb_quad, Vector((side * 0.56, -0.82, -0.14)), 0.066, r_tip=0.65, curl_deg=10)

    build_arm_branch(arm_l_socket, +1)
    build_arm_branch(arm_r_socket, -1)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new("SpiderBody")
    bm.to_mesh(mesh)
    bm.free()

    attr_red = mesh.attributes.new(name="suit_red", type='FLOAT', domain='POINT')
    attr_pos = mesh.attributes.new(name="rest_pos", type='FLOAT_VECTOR', domain='POINT')
    attr_red.data.foreach_set("value", [suit_red_mask_value(v.co) for v in mesh.vertices])
    flat_pos = []
    for v in mesh.vertices:
        flat_pos.extend((v.co.x, v.co.y, v.co.z))
    attr_pos.data.foreach_set("vector", flat_pos)

    body_obj = bpy.data.objects.new("SpiderBody", mesh)
    link_exclusively(body_obj, col_char)
    body_obj.data.materials.append(suit_mat)
    return body_obj


# ---------------------------------------------------------------------------
# Eyes, Shrinkwrapped Webbing & Emblems
# ---------------------------------------------------------------------------

def create_mesh_obj(name, verts, faces, col, mat=None, smooth=True):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    link_exclusively(obj, col)
    if mat:
        obj.data.materials.append(mat)
    return obj


def curve_to_mesh_obj(name, polylines, col, mat, bevel=0.0012, res_u=3):
    curve_data = bpy.data.curves.new(name + "_Curve", type='CURVE')
    curve_data.dimensions = '3D'
    curve_data.bevel_depth = bevel
    curve_data.bevel_resolution = 1
    curve_data.resolution_u = res_u
    curve_data.use_fill_caps = True

    for pts in polylines:
        if len(pts) < 2:
            continue
        spline = curve_data.splines.new('POLY')
        spline.points.add(len(pts) - 1)
        for i, p in enumerate(pts):
            spline.points[i].co = (p.x, p.y, p.z, 1.0)

    tmp_obj = bpy.data.objects.new(name, curve_data)
    link_exclusively(tmp_obj, col)
    tmp_obj.data.materials.append(mat)
    bpy.context.view_layer.objects.active = tmp_obj
    tmp_obj.select_set(True)
    bpy.ops.object.convert(target='MESH')
    tmp_obj.select_set(False)
    return tmp_obj


def build_eyes(col_char, mats):
    objs = []
    for side in (1, -1):
        outer_loop = [
            (0.11, -0.09), (0.29, -0.17), (0.54, -0.12), (0.73, 0.04),
            (0.81, 0.29), (0.61, 0.28), (0.37, 0.15), (0.18, 0.03),
        ]
        dense = []
        n = len(outer_loop)
        for i in range(n):
            p0, p1, p2, p3 = outer_loop[(i - 1) % n], outer_loop[i], outer_loop[(i + 1) % n], outer_loop[(i + 2) % n]
            for s in range(4):
                t = s / 4.0
                t2, t3 = t * t, t * t * t
                th = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                            (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                            (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
                ph = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                            (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                            (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
                dense.append((th, ph))

        ct = sum(p[0] for p in dense) / len(dense)
        cp = sum(p[1] for p in dense) / len(dense)

        def make_shell(name, scale_in, off_base, off_front, thick, mat):
            m = len(dense)
            verts, faces = [], []
            for th, ph in dense:
                verts.append(head_surface_point(side * (ct + (th - ct) * scale_in), cp + (ph - cp) * scale_in, offset=off_base))
            for th, ph in dense:
                verts.append(head_surface_point(side * (ct + (th - ct) * scale_in), cp + (ph - cp) * scale_in, offset=off_front))
            c_idx = len(verts)
            verts.append(head_surface_point(side * ct, cp, offset=off_front + thick))
            for i in range(m):
                ni = (i + 1) % m
                if side > 0:
                    faces.append((i, ni, m + ni, m + i))
                    faces.append((m + i, m + ni, c_idx))
                else:
                    faces.append((ni, i, m + i, m + ni))
                    faces.append((m + ni, m + i, c_idx))
            return create_mesh_obj(name, verts, faces, col_char, mat, smooth=True)

        tag = "L" if side > 0 else "R"
        objs.append(make_shell(f"EyeRim_{tag}", 1.12, -0.002, 0.0075, 0.002, mats["black_gloss"]))
        objs.append(make_shell(f"EyeLens_{tag}", 0.78, 0.002, 0.0115, 0.0045, mats["eye_white"]))
    return objs


def build_webbing_and_emblems(col_char, mats):
    objs = []

    # 1. Head Webbing (unbroken smooth offset = 0.0014)
    center_phi = -0.05
    rot_tilt = Matrix.Rotation(-center_phi, 3, 'X')
    head_lines = []
    for k in range(12):
        ang = 2.0 * math.pi * k / 12.0
        pts = []
        for i in range(1, 20):
            alpha = (i / 19.0) * 1.72
            p_dir = rot_tilt @ Vector((math.sin(alpha) * math.sin(ang), -math.cos(alpha), math.sin(alpha) * math.cos(ang)))
            phi = math.asin(max(-0.999, min(0.999, p_dir.z)))
            theta = math.atan2(p_dir.x, -p_dir.y)
            pts.append(head_surface_point(theta, phi, offset=0.0012))
        head_lines.append(pts)
    for r_alpha in (0.32, 0.64, 0.98, 1.34, 1.68):
        pts = []
        for i in range(49):
            ang = 2.0 * math.pi * i / 48.0
            scallop = 1.0 - 0.05 * (1.0 - abs(math.cos(6.0 * ang)))
            alpha = r_alpha * scallop
            p_dir = rot_tilt @ Vector((math.sin(alpha) * math.sin(ang), -math.cos(alpha), math.sin(alpha) * math.cos(ang)))
            phi = math.asin(max(-0.999, min(0.999, p_dir.z)))
            theta = math.atan2(p_dir.x, -p_dir.y)
            pts.append(head_surface_point(theta, phi, offset=0.0012))
        head_lines.append(pts)

    for back_th in (-0.82, -0.42, 0.0, 0.42, 0.82):
        head_lines.append([head_surface_point(math.pi + back_th, -0.68 + 1.42 * (s / 10.0), offset=0.0012) for s in range(11)])
    for back_phi in (-0.40, -0.08, 0.26, 0.60):
        head_lines.append([head_surface_point(math.pi + (-1.00 + 2.00 * (s / 14.0)), back_phi, offset=0.0012) for s in range(15)])
    objs.append(curve_to_mesh_obj("Head_Webbing", head_lines, col_char, mats["black"], bevel=0.0013, res_u=2))

    # 2. Torso & Back Yoke Webbing
    torso_lines = []
    for u in (-0.62, -0.32, 0.0, 0.32, 0.62):
        pts = []
        for s in range(13):
            z = 1.015 + 0.400 * (s / 12.0)
            t_z = smoothstep((z - 1.00) / 0.38)
            half_w = 0.038 + 0.142 * (t_z ** 0.85)
            rx, _, _ = torso_profile_at(z)
            ang = math.asin(max(-0.95, min(0.95, (u * half_w) / max(0.05, rx))))
            pts.append(torso_point(ang, z, offset=0.0012))
        torso_lines.append(pts)
    for z in (1.06, 1.13, 1.20, 1.27, 1.34, 1.40):
        t_z = smoothstep((z - 1.00) / 0.38)
        half_w = 0.038 + 0.142 * (t_z ** 0.85)
        rx, _, _ = torso_profile_at(z)
        max_ang = math.asin(max(-0.95, min(0.95, half_w / max(0.05, rx))))
        torso_lines.append([torso_point((u / 10.0 - 0.5) * 2.0 * max_ang, z, offset=0.0012) for u in range(11)])

    # Swept anatomical back shoulder yoke webbing (Reference 1!)
    for u in (-0.70, -0.38, 0.0, 0.38, 0.70):
        pts = []
        for s in range(7):
            frac = s / 6.0
            x_val = u * (0.14 + 0.045 * (1.0 - frac))
            z_bot = 1.312 + 0.045 * math.cos(min(math.pi * 0.5, abs(x_val) * 6.8))
            z = z_bot + (1.422 - z_bot) * frac
            rx, _, _ = torso_profile_at(z)
            ang = math.pi - math.asin(max(-0.95, min(0.95, x_val / max(0.05, rx))))
            pts.append(torso_point(ang, z, offset=0.0012))
        torso_lines.append(pts)
    for z in (1.36, 1.40):
        torso_lines.append([torso_point(math.pi + (u / 10.0 - 0.5) * 1.18, z, offset=0.0012) for u in range(11)])

    # Belt webbing
    torso_lines.append([torso_point(2.0 * math.pi * k / 32.0, 0.955, offset=0.0012) for k in range(33)])
    for k in range(14):
        ang = 2.0 * math.pi * k / 14.0
        front_dip = 0.022 * max(0.0, math.cos(ang)) ** 1.5
        torso_lines.append([torso_point(ang, (0.922 - front_dip) + 0.075 * (t / 4.0), offset=0.0012) for t in range(5)])

    objs.append(curve_to_mesh_obj("Torso_Webbing", torso_lines, col_char, mats["black"], bevel=0.0012, res_u=2))

    # 3. Chest Black Spider + Back Classic Red Spider
    def build_emblem(name, center_angle, center_z, scale_w, scale_h, mat, fat_classic=False):
        em_objs = []
        def pt(dx, dz, extra=0.0):
            return torso_point(center_angle + dx * scale_w, center_z + dz * scale_h, offset=0.0028 + extra)

        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=1.0)
        for v in bm.verts:
            dx = v.co.x * (0.44 if fat_classic else 0.24)
            dz = v.co.z * (0.58 if fat_classic else 0.55)
            if dz < 0.0:
                dx *= 1.15
            v.co = pt(dx, dz, extra=v.co.y * (0.006 if fat_classic else 0.004))
        mesh = bpy.data.meshes.new(f"{name}_Body")
        bm.to_mesh(mesh)
        bm.free()
        for p in mesh.polygons:
            p.use_smooth = True
        b_obj = bpy.data.objects.new(f"{name}_Body", mesh)
        link_exclusively(b_obj, col_char)
        b_obj.data.materials.append(mat)
        em_objs.append(b_obj)

        if fat_classic:
            leg_defs = [
                [(0.32, 0.28), (0.68, 0.56), (0.86, 0.94)],
                [(0.40, 0.10), (0.88, 0.22), (1.06, 0.62)],
                [(0.40, -0.08), (0.88, -0.24), (1.02, -0.68)],
                [(0.32, -0.28), (0.66, -0.62), (0.76, -1.04)],
            ]
            bev = 0.0095
        else:
            leg_defs = [
                [(0.18, 0.25), (0.62, 0.62), (0.88, 1.08)],
                [(0.22, 0.10), (0.82, 0.29), (1.06, 0.74)],
                [(0.22, -0.05), (0.85, -0.25), (1.02, -0.80)],
                [(0.16, -0.22), (0.58, -0.62), (0.76, -1.14)],
            ]
            bev = 0.0040

        polylines = [[pt(side * lx, lz, extra=0.0005) for lx, lz in leg] for side in (-1.0, 1.0) for leg in leg_defs]
        em_objs.append(curve_to_mesh_obj(f"{name}_Legs", polylines, col_char, mat, bevel=bev, res_u=3))
        return em_objs

    objs.extend(build_emblem("Chest_Spider", 0.0, 1.295, 0.42, 0.072, mats["black_gloss"], fat_classic=False))
    objs.extend(build_emblem("Back_Spider", math.pi, 1.185, 0.58, 0.115, mats["red_web"], fat_classic=True))

    # 4. Glove & Boot Webbing (Shrinkwrap ABOVE_SURFACE keeps every ring unbroken!)
    for side, tag in ((1, "L"), (-1, "R")):
        g_lines = []
        for xx, r in ((0.57, 0.054), (0.64, 0.050), (0.71, 0.042)):
            g_lines.append([Vector((side * xx, 0.001 + r * math.cos(2 * math.pi * i / 24),
                                    1.372 + r * math.sin(2 * math.pi * i / 24))) for i in range(25)])
        objs.append(curve_to_mesh_obj(f"GloveWeb_{tag}", g_lines, col_char, mats["black"], bevel=0.0010, res_u=2))

        b_lines = []
        for zz, yc, rx, ry in ((0.380, 0.009, 0.066, 0.070), (0.300, 0.012, 0.062, 0.067),
                               (0.210, 0.007, 0.049, 0.052), (0.135, 0.005, 0.042, 0.045)):
            b_lines.append([Vector((side * 0.102 + rx * math.cos(2 * math.pi * i / 24),
                                    yc + ry * math.sin(2 * math.pi * i / 24), zz)) for i in range(25)])
        objs.append(curve_to_mesh_obj(f"BootWeb_{tag}", b_lines, col_char, mats["black"], bevel=0.0010, res_u=2))

    return objs


# ---------------------------------------------------------------------------
# Armature Rig (with Clavicles & Finger Grip Bones!) + Dual-Quaternion Skinning
# ---------------------------------------------------------------------------

def create_bone(edit_bones, name, head, tail, parent=None, connect=False, roll=0.0):
    eb = edit_bones.new(name)
    eb.head = Vector(head)
    eb.tail = Vector(tail)
    eb.roll = roll
    if parent:
        eb.parent = edit_bones[parent]
        eb.use_connect = connect
    return eb


def build_armature(col_char):
    arm_data = bpy.data.armatures.new("SpiderRig")
    arm_obj = bpy.data.objects.new("SpiderRig", arm_data)
    link_exclusively(arm_obj, col_char)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm_data.edit_bones

    create_bone(eb, "Root", (0.0, 0.0, 0.0), (0.0, 0.0, 0.25))
    create_bone(eb, "Pelvis", (0.0, 0.0, 0.855), (0.0, 0.0, 0.990), parent="Root")
    create_bone(eb, "Abdomen", (0.0, 0.0, 0.990), (0.0, 0.0, 1.155), parent="Pelvis", connect=True)
    create_bone(eb, "Chest", (0.0, 0.0, 1.155), (0.0, 0.0, 1.425), parent="Abdomen", connect=True)
    create_bone(eb, "Neck", (0.0, 0.0, 1.425), (0.0, 0.0, 1.545), parent="Chest", connect=True)
    create_bone(eb, "Head", (0.0, 0.0, 1.545), (0.0, -0.008, 1.815), parent="Neck", connect=True)

    for side, tag in ((1, "L"), (-1, "R")):
        create_bone(eb, f"Shoulder_{tag}", (side * 0.055, -0.015, 1.365), (side * 0.215, 0.002, 1.355), parent="Chest")
        create_bone(eb, f"UpperArm_{tag}", (side * 0.215, 0.002, 1.355), (side * 0.500, 0.002, 1.372), parent=f"Shoulder_{tag}", connect=True)
        create_bone(eb, f"Forearm_{tag}", (side * 0.500, 0.002, 1.372), (side * 0.745, -0.001, 1.372), parent=f"UpperArm_{tag}", connect=True)
        create_bone(eb, f"Hand_{tag}", (side * 0.745, -0.001, 1.372), (side * 0.835, -0.001, 1.370), parent=f"Forearm_{tag}", connect=True)
        # Dedicated Fingers Grip bone lets hands clench into web-holding fists in HangDown & splay open in WallCrawlUp!
        create_bone(eb, f"Fingers_{tag}", (side * 0.835, -0.001, 1.370), (side * 0.915, -0.001, 1.362), parent=f"Hand_{tag}", connect=True)

    for side, tag in ((1, "L"), (-1, "R")):
        create_bone(eb, f"Thigh_{tag}", (side * 0.106, 0.004, 0.840), (side * 0.102, -0.010, 0.495), parent="Pelvis")
        create_bone(eb, f"Shin_{tag}", (side * 0.102, -0.010, 0.495), (side * 0.102, 0.004, 0.115), parent=f"Thigh_{tag}", connect=True)
        create_bone(eb, f"Foot_{tag}", (side * 0.102, 0.004, 0.115), (side * 0.102, -0.210, 0.018), parent=f"Shin_{tag}", connect=True)

    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = 'XYZ'
    arm_obj.show_in_front = False
    return arm_obj


def closest_point_on_segment(p, a, b):
    ab = b - a
    len_sq = ab.length_squared
    if len_sq < 1e-8:
        return a, 0.0
    t = max(0.0, min(1.0, (p - a).dot(ab) / len_sq))
    return a + ab * t, t


def assign_smooth_body_weights(body_obj, arm_obj):
    bones = {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm_obj.data.bones if b.name != "Root"}
    for bname in bones:
        if bname not in body_obj.vertex_groups:
            body_obj.vertex_groups.new(name=bname)

    for v in body_obj.data.vertices:
        p = v.co
        weights = {}
        if p.z > 1.545:
            t_neck = smoothstep((1.595 - p.z) / 0.060)
            weights["Head"] = 1.0 - t_neck * 0.45
            if t_neck > 0.01:
                weights["Neck"] = t_neck * 0.45
        elif abs(p.x) > 0.215 and 1.18 <= p.z <= 1.50:
            tag = "L" if p.x > 0 else "R"
            ax = abs(p.x)
            if ax > 0.835:
                # Fingers past knuckle line bend cleanly with Fingers_{tag}
                t_f = smoothstep((ax - 0.832) / 0.020)
                weights[f"Fingers_{tag}"] = t_f
                weights[f"Hand_{tag}"] = 1.0 - t_f
            else:
                if ax < 0.27:
                    weights["Chest"] = smoothstep((0.265 - ax) / 0.065) * 0.55
                for bn in (f"Shoulder_{tag}", f"UpperArm_{tag}", f"Forearm_{tag}", f"Hand_{tag}"):
                    a, b = bones[bn]
                    cp, _ = closest_point_on_segment(p, a, b)
                    d = (p - cp).length
                    sigma = 0.042 if "Hand" in bn else 0.056
                    weights[bn] = math.exp(-(d * d) / (2.0 * sigma * sigma))
        elif p.z < 0.855:
            tag = "L" if p.x >= 0 else "R"
            for bn in (f"Thigh_{tag}", f"Shin_{tag}", f"Foot_{tag}"):
                a, b = bones[bn]
                cp, _ = closest_point_on_segment(p, a, b)
                d = (p - cp).length
                weights[bn] = math.exp(-(d * d) / (2.0 * 0.060 * 0.060))
            if p.z > 0.76:
                weights["Pelvis"] = smoothstep((p.z - 0.76) / 0.105) * 0.88
        else:
            for bn in ("Pelvis", "Abdomen", "Chest", "Neck"):
                a, b = bones[bn]
                cp, _ = closest_point_on_segment(p, a, b)
                d = (p - cp).length
                sigma = 0.075 if bn != "Neck" else 0.045
                weights[bn] = math.exp(-(d * d) / (2.0 * sigma * sigma))
            if p.z >= 1.24 and abs(p.x) > 0.145:
                tag = "L" if p.x > 0 else "R"
                weights[f"Shoulder_{tag}"] = smoothstep((abs(p.x) - 0.145) / 0.075) * 0.70

        total = sum(weights.values())
        if total < 1e-6:
            weights["Chest"] = 1.0
            total = 1.0
        for bn, w in weights.items():
            nw = w / total
            if nw > 0.002:
                body_obj.vertex_groups[bn].add([v.index], nw, 'REPLACE')

    mod = body_obj.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm_obj
    # Preserve Volume (Dual Quaternion!) stops joint pinching cleanly across every bend!
    mod.use_deform_preserve_volume = True
    sub = body_obj.modifiers.new("Subsurf", 'SUBSURF')
    sub.levels = 2
    sub.render_levels = 2
    body_obj.parent = arm_obj


def bind_detail_object(detail_obj, source_body_obj, arm_obj, rigid_bone=None, shrinkwrap_offset=None):
    for vg in source_body_obj.vertex_groups:
        if vg.name not in detail_obj.vertex_groups:
            detail_obj.vertex_groups.new(name=vg.name)

    if rigid_bone:
        if rigid_bone not in detail_obj.vertex_groups:
            detail_obj.vertex_groups.new(name=rigid_bone)
        detail_obj.vertex_groups[rigid_bone].add([v.index for v in detail_obj.data.vertices], 1.0, 'REPLACE')
    else:
        src_verts = source_body_obj.data.vertices
        kd = kdtree.KDTree(len(src_verts))
        for i, v in enumerate(src_verts):
            kd.insert(v.co, i)
        kd.balance()
        src_group_names = {vg.index: vg.name for vg in source_body_obj.vertex_groups}
        for v in detail_obj.data.vertices:
            _, idx, _ = kd.find(v.co)
            for g in src_verts[idx].groups:
                detail_obj.vertex_groups[src_group_names[g.group]].add([v.index], g.weight, 'REPLACE')

    mod = detail_obj.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm_obj
    mod.use_deform_preserve_volume = True
    if shrinkwrap_offset is not None:
        sw = detail_obj.modifiers.new("Shrinkwrap", 'SHRINKWRAP')
        sw.target = source_body_obj
        sw.wrap_method = 'NEAREST_SURFACEPOINT'
        sw.wrap_mode = 'ABOVE_SURFACE'
        sw.offset = shrinkwrap_offset
    detail_obj.parent = arm_obj


# ---------------------------------------------------------------------------
# Twist-Free 2-Bone Hinge IK Solver
# ---------------------------------------------------------------------------

def set_active_action(arm_obj, action):
    if not arm_obj.animation_data:
        arm_obj.animation_data_create()
    arm_obj.animation_data.action = action
    if hasattr(action, "slots") and len(action.slots) > 0:
        try:
            arm_obj.animation_data.action_slot = action.slots[0]
        except Exception:
            pass


def reset_pose(arm_obj):
    for pb in arm_obj.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)


def apply_world_rot_deg(arm_obj, bone_name, rx_deg, ry_deg, rz_deg):
    pb = arm_obj.pose.bones[bone_name]
    bone_rest_rot = pb.bone.matrix_local.to_3x3()
    rot_world = Euler((math.radians(rx_deg), math.radians(ry_deg), math.radians(rz_deg)), 'XYZ').to_matrix()
    rot_local = bone_rest_rot.inverted() @ rot_world @ bone_rest_rot
    pb.rotation_euler = rot_local.to_euler('XYZ')


def set_bone_world_rot(pb, arm_mat, new_world_rot):
    parent_world = (arm_mat @ pb.parent.matrix).to_3x3() if pb.parent else arm_mat.to_3x3()
    rest_local = pb.bone.matrix_local.to_3x3()
    rest_parent = pb.parent.bone.matrix_local.to_3x3() if pb.parent else Matrix.Identity(3)
    rel_rest = rest_parent.inverted() @ rest_local
    pb_local_rot = (parent_world @ rel_rest).inverted() @ new_world_rot
    pb.rotation_euler = pb_local_rot.to_euler('XYZ')


def solve_two_bone_ik(arm_obj, upper_name, lower_name, end_name,
                      target_world, pole_world, end_forward_world=None, end_up_world=None,
                      grip_name=None, grip_curl_deg=0.0):
    """
    Twist-free analytical 2-bone IK!
    Both upper and lower limb orient cleanly in the SAME bend plane without any axial twist
    flip between upper and lower bones — eliminating knee/elbow candy-wrapper pinching!
    """
    bpy.context.view_layer.update()
    pb_up = arm_obj.pose.bones[upper_name]
    pb_lo = arm_obj.pose.bones[lower_name]
    pb_end = arm_obj.pose.bones[end_name]
    arm_mat = arm_obj.matrix_world

    A = arm_mat @ pb_up.head
    B0 = arm_mat @ pb_lo.head
    C0 = arm_mat @ pb_lo.tail
    l1 = (B0 - A).length
    l2 = (C0 - B0).length

    T = Vector(target_world)
    to_T = T - A
    d = max(abs(l1 - l2) + 0.025, min(l1 + l2 - 0.004, to_T.length))
    dir_AT = to_T.normalized()

    pole_vec = Vector(pole_world) - A
    bend_dir = pole_vec - dir_AT * pole_vec.dot(dir_AT)
    if bend_dir.length < 1e-5:
        bend_dir = Vector((0.0, 1.0, 0.0))
    bend_dir.normalize()

    cos_a = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d)))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))
    B = A + dir_AT * (l1 * cos_a) + bend_dir * (l1 * sin_a)
    C = A + dir_AT * d

    dir_up = (B - A).normalized()
    dir_lo = (C - B).normalized()

    # 1. Orient Upper Bone cleanly along `dir_up` via minimal shortest-arc rotation (ZERO unwanted axial spin!)
    cur_up_mat = (arm_mat @ pb_up.matrix).to_3x3()
    cur_up_y = (cur_up_mat @ Vector((0, 1, 0))).normalized()
    q_up = cur_up_y.rotation_difference(dir_up)
    new_up_rot = q_up.to_matrix() @ cur_up_mat

    # Gently twist Upper Bone only by smallest angle (<90°) so its anatomical bend hinge matches `bend_dir`
    # Note: for legs (`Thigh`), front/knee bend direction aligns with local `-Z` or `+Z`?
    # Better: check if we align Upper Bone's hinge axis (`cur_x`) to `hinge_normal = dir_up.cross(dir_lo)`!
    hinge_normal = dir_up.cross(dir_lo)
    if hinge_normal.length > 1e-4:
        hinge_normal.normalize()
        up_x = (new_up_rot @ Vector((1, 0, 0))).normalized()
        up_x_proj = up_x - dir_up * up_x.dot(dir_up)
        if up_x_proj.length > 1e-4:
            up_x_proj.normalize()
            # Choose sign of hinge_normal closest to current `up_x_proj` so it NEVER flips 180°!
            target_h = hinge_normal if up_x_proj.dot(hinge_normal) >= 0 else -hinge_normal
            twist_q = up_x_proj.rotation_difference(target_h)
            new_up_rot = twist_q.to_matrix() @ new_up_rot

    set_bone_world_rot(pb_up, arm_mat, new_up_rot)
    bpy.context.view_layer.update()

    # 2. Orient Lower Bone STRICTLY as pure hinge bend `(dir_up -> dir_lo)` from its parent!
    # Zero axial twist between Upper and Lower bones = ZERO knee/elbow candy-wrapper pinch!
    cur_lo_mat = (arm_mat @ pb_lo.matrix).to_3x3()
    cur_lo_y = (cur_lo_mat @ Vector((0, 1, 0))).normalized()
    q_lo = cur_lo_y.rotation_difference(dir_lo)
    new_lo_rot = q_lo.to_matrix() @ cur_lo_mat
    set_bone_world_rot(pb_lo, arm_mat, new_lo_rot)
    bpy.context.view_layer.update()

    # 3. Orient End Bone (Hand / Foot) smoothly toward target forward direction
    if end_forward_world is not None:
        cur_end_mat = (arm_mat @ pb_end.matrix).to_3x3()
        cur_end_y = (cur_end_mat @ Vector((0, 1, 0))).normalized()
        aim = Vector(end_forward_world).normalized()
        q_end = cur_end_y.rotation_difference(aim)
        new_end_rot = q_end.to_matrix() @ cur_end_mat
        if end_up_world is not None:
            hz = Vector(end_up_world) - aim * Vector(end_up_world).dot(aim)
            if hz.length > 1e-4:
                hz.normalize()
                # Check Hand/Foot local +Z direction (dorsal palm / top of foot)
                cur_z = (new_end_rot @ Vector((0, 0, 1))).normalized()
                cur_z_proj = (cur_z - aim * cur_z.dot(aim))
                if cur_z_proj.length > 1e-4:
                    cur_z_proj.normalize()
                    new_end_rot = cur_z_proj.rotation_difference(hz).to_matrix() @ new_end_rot
        set_bone_world_rot(pb_end, arm_mat, new_end_rot)

    # 4. Curl Fingers (positive curls fingertips inward into palm around local X!)
    if grip_name and abs(grip_curl_deg) > 0.1:
        pb_g = arm_obj.pose.bones.get(grip_name)
        if pb_g:
            side_sign = 1.0 if grip_name.endswith("_L") else -1.0
            pb_g.rotation_euler = Euler((math.radians(grip_curl_deg), 0.0, math.radians(side_sign * 8.0)), 'XYZ')


def apply_spine_pose(arm_obj, bone_rots_deg, root_world_loc=(0, 0, 0), root_world_rot=(0, 0, 0)):
    reset_pose(arm_obj)
    root_pb = arm_obj.pose.bones["Root"]
    root_rest_inv = root_pb.bone.matrix_local.to_3x3().inverted()
    root_pb.location = root_rest_inv @ Vector(root_world_loc)
    apply_world_rot_deg(arm_obj, "Root", *root_world_rot)
    for bname, degs in bone_rots_deg.items():
        apply_world_rot_deg(arm_obj, bname, *degs)


def keyframe_all_pose(arm_obj, frame):
    for pb in arm_obj.pose.bones:
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)
        if pb.name == "Root":
            pb.keyframe_insert(data_path="location", frame=frame)


# ---------------------------------------------------------------------------
# Realistic IK-Solved Actions (Matched to Reference 1 & Reference 2)
# ---------------------------------------------------------------------------

def create_hang_down_action(arm_obj):
    """
    Pose 1 (Scrolling Down) — Matched directly to Reference 2:
    - Hanging UPSIDE DOWN facing the camera
    - Knees flared outward into an athletic diamond, BOTH RED BOOTS pressed TOGETHER
      at top center (X≈±0.044, Z≈1.55) pinching the silver web thread!
    - Elbows bent softly in front of chest, BOTH FISTS lightly gripping the vertical
      silver web strand right in front of his torso (stacked slightly)!
    """
    act = bpy.data.actions.new("HangDown")
    set_active_action(arm_obj, act)

    apply_spine_pose(
        arm_obj,
        {
            "Pelvis": (10, 0, -4),
            "Abdomen": (12, 0, 3),
            "Chest": (14, 0, 3),
            "Neck": (-6, 0, 0),
            "Head": (-14, -3, -4),
            "Shoulder_L": (16, 10, -16),
            "Shoulder_R": (16, -10, 16),
        },
        root_world_loc=(0.0, 0.0, 1.88),
        root_world_rot=(0.0, 180.0, 0.0),
    )

    # Hands stacked cleanly one above the other gripping the vertical web thread (Reference 2!)
    solve_two_bone_ik(
        arm_obj, "UpperArm_L", "Forearm_L", "Hand_L",
        target_world=(-0.012, -0.175, 1.255),
        pole_world=(-0.28, -0.44, 0.90),
        end_forward_world=(0.24, -0.18, 0.95),
        end_up_world=(0.0, -1.0, 0.0),
        grip_name="Fingers_L",
        grip_curl_deg=92.0,
    )
    solve_two_bone_ik(
        arm_obj, "UpperArm_R", "Forearm_R", "Hand_R",
        target_world=(0.012, -0.170, 1.135),
        pole_world=(0.28, -0.44, 0.88),
        end_forward_world=(-0.24, -0.18, 0.95),
        end_up_world=(0.0, -1.0, 0.0),
        grip_name="Fingers_R",
        grip_curl_deg=92.0,
    )

    # Diamond legs: knees wide & slightly forward, boots meeting cleanly on the web thread!
    solve_two_bone_ik(
        arm_obj, "Thigh_L", "Shin_L", "Foot_L",
        target_world=(-0.044, -0.025, 1.52),
        pole_world=(-0.44, -0.22, 1.24),
        end_forward_world=(0.12, -0.12, 0.98),
        end_up_world=(0.0, -1.0, 0.0),
    )
    solve_two_bone_ik(
        arm_obj, "Thigh_R", "Shin_R", "Foot_R",
        target_world=(0.044, -0.025, 1.52),
        pole_world=(0.44, -0.22, 1.24),
        end_forward_world=(-0.12, -0.12, 0.98),
        end_up_world=(0.0, -1.0, 0.0),
    )

    keyframe_all_pose(arm_obj, 1)
    return act


def climb_limb_cycle(u):
    u = u % 1.0
    split = 0.58
    if u < split:
        p = u / split
        return 1.0 - p, 0.0
    else:
        q = (u - split) / (1.0 - split)
        return smoothstep(q), math.sin(math.pi * q)


def create_wall_crawl_action(arm_obj):
    """
    Pose 2 (Scrolling Up) — 24-frame DORSAL / BACK 3/4 climb cycle matched directly to Reference 1!
    """
    act = bpy.data.actions.new("WallCrawlUp")
    set_active_action(arm_obj, act)

    WALL_Y = 0.21

    for frame in range(1, 26):
        u_l = ((frame - 1) / 24.0) % 1.0
        u_r = (u_l + 0.5) % 1.0

        reach_l, arm_l_lift = climb_limb_cycle(u_l)
        reach_r, arm_r_lift = climb_limb_cycle(u_r)
        knee_l, leg_l_lift = climb_limb_cycle(u_r)
        knee_r, leg_r_lift = climb_limb_cycle(u_l)

        lat_shift = 0.040 * (reach_l - reach_r)
        twist_z = 10.0 * (reach_l - reach_r)
        side_tilt = 7.0 * (reach_r - reach_l)
        bob_z = 0.025 * math.sin(2.0 * math.pi * u_l * 2.0)

        apply_spine_pose(
            arm_obj,
            {
                "Pelvis": (6, side_tilt * 0.7, -twist_z * 0.8),
                "Abdomen": (-4, -side_tilt * 0.5, twist_z * 0.7),
                "Chest": (-6, -side_tilt * 0.6, twist_z * 1.1),
                "Neck": (-10, 0, -twist_z * 0.4),
                "Head": (-22, 0, -12.0 * (reach_l - reach_r)),
                "Shoulder_L": (4 * arm_l_lift, -22 * reach_l + 4 * (1 - reach_l), 8 * reach_l),
                "Shoulder_R": (4 * arm_r_lift, 22 * reach_r - 4 * (1 - reach_r), -8 * reach_r),
            },
            root_world_loc=(lat_shift, 0.0, 0.16 + bob_z),
            root_world_rot=(6.0, 0.0, 168.0),
        )

        # Left & Right Hand targets on Wall Plane (+Y)
        hand_l_target = (
            -0.21 - 0.15 * (1.0 - reach_l) + lat_shift * 0.5,
            WALL_Y - 0.11 * arm_l_lift,
            1.30 + 0.66 * reach_l,
        )
        hand_r_target = (
            0.21 + 0.15 * (1.0 - reach_r) + lat_shift * 0.5,
            WALL_Y - 0.11 * arm_r_lift,
            1.30 + 0.66 * reach_r,
        )

        # Elbows point outward & back toward viewer (-Y); wrist follows natural forearm->up arc!
        solve_two_bone_ik(
            arm_obj, "UpperArm_L", "Forearm_L", "Hand_L",
            target_world=hand_l_target,
            pole_world=(-0.54, -0.18, 1.38 + 0.15 * reach_l),
            end_forward_world=(-0.18 * (1.0 - reach_l), 0.18 * arm_l_lift, 0.95),
            end_up_world=(0.0, -1.0, 0.0),
            grip_name="Fingers_L",
            grip_curl_deg=18.0 * arm_l_lift,
        )
        solve_two_bone_ik(
            arm_obj, "UpperArm_R", "Forearm_R", "Hand_R",
            target_world=hand_r_target,
            pole_world=(0.54, -0.18, 1.38 + 0.15 * reach_r),
            end_forward_world=(0.18 * (1.0 - reach_r), 0.18 * arm_r_lift, 0.95),
            end_up_world=(0.0, -1.0, 0.0),
            grip_name="Fingers_R",
            grip_curl_deg=18.0 * arm_r_lift,
        )

        # Leg Targets on Wall Plane: wide athletic crouch + long push leg (Reference 1!)
        foot_l_target = (
            -0.23 - 0.07 * knee_l,
            WALL_Y - 0.12 * leg_l_lift,
            0.22 + 0.54 * knee_l,
        )
        foot_r_target = (
            0.23 + 0.07 * knee_r,
            WALL_Y - 0.12 * leg_r_lift,
            0.22 + 0.54 * knee_r,
        )
        # Note: pole_world sits OUTWARD & slightly toward wall so knees bend backward toward camera naturally!
        # Wait: knees bend FORWARD in anatomy (toward belly = +Y toward wall in dorsal view!).
        # Setting pole_world to (side * 0.45, +0.35, ...) bends knee naturally into wall/outward like Reference 1!
        solve_two_bone_ik(
            arm_obj, "Thigh_L", "Shin_L", "Foot_L",
            target_world=foot_l_target,
            pole_world=(-0.48, 0.36, 0.62 + 0.36 * knee_l),
            end_forward_world=(-0.22 * knee_l, 0.85, 0.45 * knee_l - 0.25 * (1 - knee_l)),
            end_up_world=(0.0, 0.2, 1.0),
        )
        solve_two_bone_ik(
            arm_obj, "Thigh_R", "Shin_R", "Foot_R",
            target_world=foot_r_target,
            pole_world=(0.48, 0.36, 0.62 + 0.36 * knee_r),
            end_forward_world=(0.22 * knee_r, 0.85, 0.45 * knee_r - 0.25 * (1 - knee_r)),
            end_up_world=(0.0, 0.2, 1.0),
        )

        keyframe_all_pose(arm_obj, frame)

    return act


def create_hero_stand_action(arm_obj):
    act = bpy.data.actions.new("HeroStand")
    set_active_action(arm_obj, act)
    apply_spine_pose(
        arm_obj,
        {
            "Pelvis": (4, 0, -10),
            "Abdomen": (4, 0, 5),
            "Chest": (-5, 0, 5),
            "Head": (4, 0, -8),
            "Shoulder_L": (0, 6, 0),
            "UpperArm_L": (6, 62, -10),
            "Forearm_L": (24, -14, -24),
            "Hand_L": (10, -8, -8),
            "Shoulder_R": (0, -6, 0),
            "UpperArm_R": (6, -62, 10),
            "Forearm_R": (24, 14, 24),
            "Hand_R": (10, 8, 8),
            "Thigh_L": (-6, -8, -8),
            "Shin_L": (10, 0, 0),
            "Foot_L": (-4, 0, 0),
            "Thigh_R": (6, 8, 10),
            "Shin_R": (8, 0, 0),
            "Foot_R": (-8, 0, 0),
        },
    )
    keyframe_all_pose(arm_obj, 1)
    return act


def add_preview_web_line(col_studio):
    pts = [Vector((0.0, -0.02, 1.05)), Vector((0.0, -0.02, 2.35))]
    web_mat = make_material(
        "Preview_Web", (0.92, 0.95, 1.0, 1.0),
        roughness=0.25, emission=(0.90, 0.94, 1.0, 1.0), emission_strength=0.65
    )
    return curve_to_mesh_obj("Preview_WebLine", [pts], col_studio, web_mat, bevel=0.0075, res_u=2)


# ---------------------------------------------------------------------------
# Rendering Helper
# ---------------------------------------------------------------------------

def render_to(filepath, res_x, res_y, cam_obj, loc=None, rot_deg=None, ortho_scale=None,
              frame=1, transparent=True, bg_color=(0.05, 0.06, 0.09, 1.0)):
    scene = bpy.context.scene
    scene.frame_set(frame)
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.film_transparent = transparent
    if scene.world and scene.world.node_tree:
        bg = scene.world.node_tree.nodes.get("Background")
        if bg:
            bg.inputs["Color"].default_value = bg_color
            bg.inputs["Strength"].default_value = 0.42 if transparent else 1.0

    orig_loc = cam_obj.location.copy()
    orig_rot = cam_obj.rotation_euler.copy()
    orig_scale = cam_obj.data.ortho_scale

    if loc is not None:
        cam_obj.location = Vector(loc)
    if rot_deg is not None:
        cam_obj.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), 'XYZ')
    if ortho_scale is not None:
        cam_obj.data.ortho_scale = ortho_scale

    scene.render.filepath = filepath
    bpy.ops.render.render(write_still=True)

    cam_obj.location = orig_loc
    cam_obj.rotation_euler = orig_rot
    cam_obj.data.ortho_scale = orig_scale


# ---------------------------------------------------------------------------
# Main Build
# ---------------------------------------------------------------------------

def main():
    clear_scene()
    col_char = get_or_create_collection("Character")
    col_studio = get_or_create_collection("Studio")

    cam_obj = setup_studio(col_studio)

    suit_mat = make_spider_suit_material()
    mats = {
        "red_web": make_material(
            "Suit_Red", (0.52, 0.020, 0.024, 1.0),
            roughness=0.28, specular=0.62, coat=0.34, coat_rough=0.16,
        ),
        "black": make_material(
            "Suit_Black", (0.020, 0.020, 0.026, 1.0),
            roughness=0.36, specular=0.55,
        ),
        "black_gloss": make_material(
            "Suit_BlackGloss", (0.015, 0.015, 0.020, 1.0),
            roughness=0.14, specular=0.75, coat=0.65, coat_rough=0.06,
        ),
        "eye_white": make_material(
            "Eyes_White", (0.98, 0.99, 1.0, 1.0),
            roughness=0.10, specular=0.70, coat=0.65, coat_rough=0.05,
            emission=(0.95, 0.97, 1.0, 1.0), emission_strength=0.38,
        ),
    }

    body_obj = build_continuous_body(col_char, suit_mat)
    eyes = build_eyes(col_char, mats)
    details = build_webbing_and_emblems(col_char, mats)
    arm_obj = build_armature(col_char)

    assign_smooth_body_weights(body_obj, arm_obj)
    for eo in eyes:
        bind_detail_object(eo, body_obj, arm_obj, rigid_bone="Head", shrinkwrap_offset=None)
    for dobj in details:
        if "Head_" in dobj.name:
            bind_detail_object(dobj, body_obj, arm_obj, rigid_bone="Head", shrinkwrap_offset=0.0011)
        elif "Spider_" in dobj.name:
            bind_detail_object(dobj, body_obj, arm_obj, rigid_bone=None, shrinkwrap_offset=0.0014)
        else:
            bind_detail_object(dobj, body_obj, arm_obj, rigid_bone=None, shrinkwrap_offset=0.0010)

    act_stand = create_hero_stand_action(arm_obj)
    act_down = create_hang_down_action(arm_obj)
    act_crawl = create_wall_crawl_action(arm_obj)

    for a in (act_stand, act_down, act_crawl):
        a.use_fake_user = True

    web_preview = add_preview_web_line(col_studio)
    web_preview.hide_viewport = True
    web_preview.hide_render = True

    # 1. Pose 1: IK-Solved HangDown (Reference 2!)
    set_active_action(arm_obj, act_down)
    web_preview.hide_render = False
    render_to(
        os.path.join(RENDERS_DIR, "preview_hang_down.png"),
        540, 720, cam_obj,
        loc=(0.0, -5.5, 0.94), rot_deg=(90, 0, 0), ortho_scale=1.95,
        frame=1, transparent=False,
    )
    web_preview.hide_render = True

    # 2. Pose 2: IK-Solved Dorsal WallCrawlUp (Reference 1!)
    set_active_action(arm_obj, act_crawl)
    for f in (1, 7, 13, 19):
        render_to(
            os.path.join(RENDERS_DIR, f"preview_crawl_{f:02d}.png"),
            450, 600, cam_obj,
            loc=(0.0, -5.5, 1.15), rot_deg=(90, 0, 0), ortho_scale=2.25,
            frame=f, transparent=False,
        )

    set_active_action(arm_obj, act_down)
    bpy.context.scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print(f"Saved twist-free realistic build: {BLEND_PATH}")


if __name__ == "__main__":
    main()
