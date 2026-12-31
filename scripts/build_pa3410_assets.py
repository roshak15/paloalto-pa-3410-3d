#!/usr/bin/env python3
"""Blender 4.5 LTS procedural 3D hardware builder for Palo Alto Networks PA-3410.

Follows /home/antigravity/paloalto-pa-3410-3d/docs/spec.json as Single Source of Truth:
  - Chassis: 434.9 x 361.4 x 43.2 mm (with rack ears: 482.6 mm wide), bottom at Z=0.0
  - Front: -Y, Rear: +Y, Up: +Z, Left (from front): -X, Right: +X
  - 12 exact GLB root nodes + 8 exact LED materials + Frame 1..60 @ 24fps explode animation
  - Real cut-out front bezel, true hollow 3D recessed port cavities (8 gold pins per RJ-45,
    hollow SFP+/SFP28/HSCI cages with guide rails & gold edge tongues, hollow USB-A/Micro-USB),
    animated PA_Pluggable_Modules (ZTP cap, 2x Cat6A RJ-45 plugs, 2x SFP+ SR, 1x SFP+ 10GBASE-T,
    1x SFP28 25G, 1x HSCI DAC, 1x USB bootstrap drive), and precision micro-lens status LEDs.
  - Strictly Blender 4.5 Principled BSDF string sockets, zero Transmission Weight.
"""

import base64
import math
import os
from pathlib import Path

import bpy
import bmesh
from mathutils import Matrix, Vector

# Injected by colab_pipeline.py (defaults allow standalone execution)
TARGET_MODE = globals().get("TARGET_MODE", "assembled")  # assembled | exploded | chips_closeup | glb
FOR_GLB_EXPORT = bool(globals().get("FOR_GLB_EXPORT", False))
EMBEDDED_TEXTURES = globals().get("EMBEDDED_TEXTURES", {})

TEX_DIR = Path("/tmp/pa3410_tex")

# Exact metric dimensions from docs/spec.json
W = 0.4349
W_EARS = 0.4826
D = 0.3614
H = 0.0432

FRONT_Y = -D * 0.5  # -0.1807
REAR_Y = D * 0.5    # +0.1807

# Exact Front Bezel Graphic span (meters) matching gen_textures.py
GFX_X_MIN = -0.21645
GFX_X_MAX = 0.21645
GFX_Z_MIN = 0.0025
GFX_Z_MAX = 0.0427

# Exact rectangular cutout openings in front bezel: (x0, x1, z0, z1) in meters
BEZEL_CUTOUTS = [
    (-0.1540, -0.0925, 0.0085, 0.0349),  # RJ-45 Ports 1-8 (2x4)
    (-0.0860, -0.0555, 0.0085, 0.0349),  # RJ-45 Ports 9-12 (2x2)
    (-0.0493,  0.0233, 0.0088, 0.0346),  # SFP+ Ports 13-22 (2x5)
    ( 0.0282,  0.0573, 0.0088, 0.0346),  # SFP28 Ports 23-26 (2x2)
    ( 0.0612,  0.0758, 0.0152, 0.0282),  # HSCI 10G SFP+
    ( 0.0810,  0.0960, 0.0085, 0.0349),  # HA1-A / 1-B
    ( 0.1010,  0.1160, 0.0085, 0.0349),  # MGT / CONSOLE
    ( 0.1210,  0.1350, 0.0247, 0.0317),  # USB-A
    ( 0.1235,  0.1325, 0.0133, 0.0177),  # Micro-USB
    ( 0.1745,  0.2135, 0.0052, 0.0398),  # System Drive Bay (480GB SSD)
]

# Exact explode offsets (meters) from docs/spec.json
EXPLODE_OFFSETS = {
    "PA_Front_Bezel_Faceplate": (0.0, -0.095, 0.0),
    "PA_Front_IO_PortCages": (0.0, -0.032, 0.008),
    "PA_System_SSD_Carrier": (0.028, -0.125, 0.012),
    "PA_Top_Cover_Lid": (0.0, 0.0, 0.158),
    "PA_Heatsinks_Thermal": (0.0, -0.008, 0.092),
    "PA_Switch_Packet_ASIC": (0.0, -0.012, 0.034),
    "PA_Security_SoC_CPU": (0.0, 0.004, 0.038),
    "PA_Mainboard_PCB": (0.0, 0.0, 0.0),
    "PA_Cooling_Fans_3x": (-0.018, 0.052, 0.062),
    "PA_PSU1_450W_Right": (0.018, 0.118, 0.0),
    "PA_PSU2_450W_Left": (0.004, 0.098, 0.0),
    "PA_Chassis_Base_RackEars": (0.0, 0.0, -0.048),
}

# Frame 22 intermediate service pose
SERVICE_OFFSETS = {
    "PA_Top_Cover_Lid": (0.0, 0.0, 0.082),
    "PA_System_SSD_Carrier": (0.0, -0.055, 0.0),
    "PA_PSU1_450W_Right": (0.0, 0.065, 0.0),
    "PA_PSU2_450W_Left": (0.0, 0.045, 0.0),
}


def unpack_textures() -> dict[str, bpy.types.Image]:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    loaded: dict[str, bpy.types.Image] = {}
    if isinstance(EMBEDDED_TEXTURES, dict):
        for fname, b64 in EMBEDDED_TEXTURES.items():
            p = TEX_DIR / fname
            p.write_bytes(base64.b64decode(b64))
    for fname in (
        "front_bezel_albedo.png",
        "ztp_cap_albedo.png",
        "pcb_chips_albedo.png",
        "rear_psu_albedo.png",
    ):
        p = TEX_DIR / fname
        if p.exists():
            img = bpy.data.images.load(str(p), check_existing=True)
            img.colorspace_settings.name = "sRGB"
            try:
                img.pack()
            except Exception:
                pass
            loaded[fname] = img
    return loaded


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_pbr_mat(
    name: str,
    base_color: tuple[float, float, float, float],
    metallic: float = 0.0,
    roughness: float = 0.4,
    coat_weight: float = 0.0,
    emission_color: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
    image: bpy.types.Image | None = None,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Coat Weight"].default_value = coat_weight
    bsdf.inputs["Transmission Weight"].default_value = 0.0
    if emission_color is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = emission_color
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if image is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image
        tex.interpolation = "Linear"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def create_materials(imgs: dict[str, bpy.types.Image]) -> dict[str, bpy.types.Material]:
    m: dict[str, bpy.types.Material] = {}
    # Authentic PA-3410 dark charcoal matte steel enclosure + silver-white bezel
    m["chassis_steel"] = make_pbr_mat("PA_Chassis_Steel", (0.11, 0.125, 0.145, 1.0), metallic=0.78, roughness=0.38)
    m["chassis_dark"] = make_pbr_mat("PA_Chassis_DarkSteel", (0.14, 0.16, 0.18, 1.0), metallic=0.75, roughness=0.42)
    m["bezel_silver"] = make_pbr_mat("PA_Bezel_Silver", (0.82, 0.84, 0.87, 1.0), metallic=0.65, roughness=0.28, coat_weight=0.15)
    m["rack_ear"] = make_pbr_mat("PA_RackEar_Steel", (0.66, 0.68, 0.71, 1.0), metallic=0.88, roughness=0.30)
    m["port_cage"] = make_pbr_mat("PA_Port_Cage_Chrome", (0.78, 0.80, 0.83, 1.0), metallic=0.92, roughness=0.22)
    m["port_void"] = make_pbr_mat("PA_Port_Void_Black", (0.015, 0.018, 0.022, 1.0), metallic=0.0, roughness=0.88)
    m["plastic_black"] = make_pbr_mat("PA_Plastic_Black", (0.055, 0.06, 0.068, 1.0), metallic=0.0, roughness=0.45)
    m["rubber_foot"] = make_pbr_mat("PA_Rubber_Foot", (0.03, 0.032, 0.036, 1.0), metallic=0.0, roughness=0.88)
    m["gold_pins"] = make_pbr_mat("PA_Gold_Contacts", (0.92, 0.72, 0.18, 1.0), metallic=0.96, roughness=0.20)
    m["copper"] = make_pbr_mat("PA_Copper_Heatpipe", (0.84, 0.44, 0.26, 1.0), metallic=0.96, roughness=0.24)
    m["brass"] = make_pbr_mat("PA_Brass_GroundStud", (0.82, 0.66, 0.22, 1.0), metallic=0.94, roughness=0.26)
    m["heatsink_alu"] = make_pbr_mat("PA_Heatsink_Aluminum", (0.76, 0.78, 0.81, 1.0), metallic=0.92, roughness=0.26)
    m["heatsink_black"] = make_pbr_mat("PA_Heatsink_BlackAnod", (0.09, 0.10, 0.12, 1.0), metallic=0.84, roughness=0.34)
    m["psu_steel"] = make_pbr_mat("PA_PSU_GalvSteel", (0.62, 0.64, 0.67, 1.0), metallic=0.85, roughness=0.36)
    m["psu_latch_green"] = make_pbr_mat("PA_PSU_Latch_Green", (0.10, 0.64, 0.26, 1.0), metallic=0.0, roughness=0.38)
    m["sfp_bail_blue"] = make_pbr_mat("PA_SFP_Bail_Blue", (0.06, 0.46, 0.90, 1.0), metallic=0.15, roughness=0.32)
    m["sfp28_bail_teal"] = make_pbr_mat("PA_SFP28_Bail_Teal", (0.04, 0.72, 0.78, 1.0), metallic=0.15, roughness=0.32)
    m["sfp_bail_amber"] = make_pbr_mat("PA_SFP_Bail_Amber", (0.92, 0.62, 0.08, 1.0), metallic=0.22, roughness=0.30)
    m["ceramic_white"] = make_pbr_mat("PA_LC_Ceramic_White", (0.94, 0.95, 0.96, 1.0), metallic=0.0, roughness=0.18, coat_weight=0.25)
    m["dac_shell"] = make_pbr_mat("PA_DAC_DarkSilver", (0.36, 0.39, 0.43, 1.0), metallic=0.88, roughness=0.32)
    m["cat6_boot_blue"] = make_pbr_mat("PA_Cat6_Boot_Blue", (0.07, 0.36, 0.84, 1.0), metallic=0.0, roughness=0.42)
    m["cat6_boot_orange"] = make_pbr_mat("PA_Cat6_Boot_Orange", (0.94, 0.34, 0.08, 1.0), metallic=0.0, roughness=0.42)
    m["ztp_yellow"] = make_pbr_mat("PA_ZTP_Yellow_Plastic", (0.96, 0.80, 0.06, 1.0), metallic=0.0, roughness=0.36)
    m["palo_orange"] = make_pbr_mat("PA_Orange_Accent", (0.96, 0.28, 0.10, 1.0), metallic=0.05, roughness=0.36)
    m["pcb_base"] = make_pbr_mat("PA_PCB_FR4_Edge", (0.025, 0.14, 0.08, 1.0), metallic=0.06, roughness=0.34, coat_weight=0.22)
    m["ic_pkg"] = make_pbr_mat("PA_IC_Epoxy", (0.055, 0.060, 0.068, 1.0), metallic=0.05, roughness=0.36)
    m["ic_ihs"] = make_pbr_mat("PA_IC_Nickel_IHS", (0.72, 0.74, 0.77, 1.0), metallic=0.90, roughness=0.25)
    m["ddr_pcb"] = make_pbr_mat("PA_DDR4_PCB", (0.03, 0.11, 0.065, 1.0), metallic=0.06, roughness=0.38, coat_weight=0.18)
    m["thermal_pad"] = make_pbr_mat("PA_Thermal_Pad_Blue", (0.24, 0.56, 0.82, 1.0), metallic=0.0, roughness=0.68)
    m["mlcc_tan"] = make_pbr_mat("PA_SMD_MLCC_Tan", (0.62, 0.44, 0.24, 1.0), metallic=0.12, roughness=0.36)
    m["cap_blue"] = make_pbr_mat("PA_Cap_Stripe_Blue", (0.10, 0.36, 0.86, 1.0), metallic=0.08, roughness=0.30)
    m["cap_violet"] = make_pbr_mat("PA_Cap_Stripe_Violet", (0.44, 0.16, 0.72, 1.0), metallic=0.08, roughness=0.30)
    m["hdr_white"] = make_pbr_mat("PA_Header_WhitePlastic", (0.90, 0.91, 0.92, 1.0), metallic=0.0, roughness=0.38)

    # Textured UV materials
    m["front_bezel_tex"] = make_pbr_mat(
        "PA_Front_Bezel_UV", (1.0, 1.0, 1.0, 1.0), metallic=0.38, roughness=0.30, coat_weight=0.12,
        image=imgs.get("front_bezel_albedo.png"),
    )
    m["ztp_cap_tex"] = make_pbr_mat(
        "PA_ZTP_Cap_Yellow_UV", (1.0, 1.0, 1.0, 1.0), metallic=0.0, roughness=0.36,
        image=imgs.get("ztp_cap_albedo.png"),
    )
    m["pcb_chips_tex"] = make_pbr_mat(
        "PA_PCB_Chips_UV", (1.0, 1.0, 1.0, 1.0), metallic=0.14, roughness=0.34, coat_weight=0.22,
        image=imgs.get("pcb_chips_albedo.png"),
    )
    m["chip_ihs_tex"] = make_pbr_mat(
        "PA_Chip_IHS_UV", (1.0, 1.0, 1.0, 1.0), metallic=0.72, roughness=0.26,
        image=imgs.get("pcb_chips_albedo.png"),
    )
    m["rear_psu_tex"] = make_pbr_mat(
        "PA_Rear_PSU_UV", (1.0, 1.0, 1.0, 1.0), metallic=0.32, roughness=0.38,
        image=imgs.get("rear_psu_albedo.png"),
    )

    # Exact 8 LED materials required by docs/spec.json
    m["PA_LED_Status_Green"] = make_pbr_mat(
        "PA_LED_Status_Green", (0.08, 0.92, 0.24, 1.0), roughness=0.14, coat_weight=0.4,
        emission_color=(0.10, 0.98, 0.28, 1.0), emission_strength=4.5,
    )
    m["PA_LED_Alarm_Red"] = make_pbr_mat(
        "PA_LED_Alarm_Red", (0.95, 0.10, 0.08, 1.0), roughness=0.14, coat_weight=0.4,
        emission_color=(1.0, 0.10, 0.06, 1.0), emission_strength=2.2,
    )
    m["PA_LED_Service_Blue"] = make_pbr_mat(
        "PA_LED_Service_Blue", (0.08, 0.45, 0.98, 1.0), roughness=0.14, coat_weight=0.4,
        emission_color=(0.10, 0.50, 1.0, 1.0), emission_strength=3.6,
    )
    m["PA_LED_RJ45_Link"] = make_pbr_mat(
        "PA_LED_RJ45_Link", (0.14, 0.94, 0.26, 1.0), roughness=0.16,
        emission_color=(0.16, 0.98, 0.30, 1.0), emission_strength=4.0,
    )
    m["PA_LED_SFP_10G_Green"] = make_pbr_mat(
        "PA_LED_SFP_10G_Green", (0.08, 0.98, 0.34, 1.0), roughness=0.16,
        emission_color=(0.10, 1.0, 0.38, 1.0), emission_strength=4.2,
    )
    m["PA_LED_SFP28_25G_Teal"] = make_pbr_mat(
        "PA_LED_SFP28_25G_Teal", (0.04, 0.90, 0.96, 1.0), roughness=0.16,
        emission_color=(0.05, 0.95, 1.0, 1.0), emission_strength=4.5,
    )
    m["PA_LED_PSU1_Green"] = make_pbr_mat(
        "PA_LED_PSU1_Green", (0.08, 0.95, 0.28, 1.0), roughness=0.14, coat_weight=0.4,
        emission_color=(0.10, 0.98, 0.32, 1.0), emission_strength=4.2,
    )
    m["PA_LED_PSU2_Green"] = make_pbr_mat(
        "PA_LED_PSU2_Green", (0.08, 0.95, 0.28, 1.0), roughness=0.14, coat_weight=0.4,
        emission_color=(0.10, 0.98, 0.32, 1.0), emission_strength=4.2,
    )
    return m


# --- Clean BMesh geometry helpers (all quads/tris + valid UVs for MikkTSpace tangents) ---

def _link_obj(obj: bpy.types.Object, parent: bpy.types.Object | None = None) -> bpy.types.Object:
    bpy.context.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def make_root(name: str, parent: bpy.types.Object | None = None) -> bpy.types.Object:
    emp = bpy.data.objects.new(name, None)
    emp.empty_display_type = "PLAIN_AXES"
    emp.empty_display_size = 0.02
    emp.location = (0.0, 0.0, 0.0)
    return _link_obj(emp, parent)


def _add_box_to_bm(
    bm: bmesh.types.BMesh,
    center: tuple[float, float, float],
    size: tuple[float, float, float],
    mat_idx: int = 0,
    bevel: float = 0.0,
) -> list[bmesh.types.BMFace]:
    sx, sy, sz = size
    cx, cy, cz = center
    mat = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = ret["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
    if bevel > 0.0:
        edges = list({e for f in faces for e in f.edges})
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    return faces


def _add_cyl_to_bm(
    bm: bmesh.types.BMesh,
    center: tuple[float, float, float],
    radius: float,
    depth: float,
    axis: str = "Z",
    segments: int = 16,
    mat_idx: int = 0,
) -> None:
    rot = Matrix.Identity(4)
    if axis == "X":
        rot = Matrix.Rotation(math.radians(90.0), 4, "Y")
    elif axis == "Y":
        rot = Matrix.Rotation(math.radians(90.0), 4, "X")
    xf = Matrix.Translation(center) @ rot
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=True,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=depth,
        matrix=xf,
    )
    verts = ret["verts"]
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = mat_idx


def _add_dome_to_bm(
    bm: bmesh.types.BMesh,
    center: tuple[float, float, float],
    radius: float,
    mat_idx: int = 0,
) -> None:
    xf = Matrix.Translation(center) @ Matrix.Diagonal((radius, radius * 0.65, radius, 1.0))
    ret = bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=6, radius=1.0, matrix=xf)
    for f in {f for v in ret["verts"] for f in v.link_faces}:
        f.material_index = mat_idx


def _finalize_bm_mesh(
    name: str,
    bm: bmesh.types.BMesh,
    materials: list[bpy.types.Material],
    parent: bpy.types.Object,
) -> bpy.types.Object:
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        has_uv = any(l[uv_layer].uv.length_squared > 1e-10 for l in f.loops)
        if not has_uv:
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for l in f.loops:
                co = l.vert.co
                if az >= ax and az >= ay:
                    l[uv_layer].uv = (co.x * 2.5 + 0.5, co.y * 2.5 + 0.5)
                elif ay >= ax:
                    l[uv_layer].uv = (co.x * 2.5 + 0.5, co.z * 2.5 + 0.5)
                else:
                    l[uv_layer].uv = (co.y * 2.5 + 0.5, co.z * 2.5 + 0.5)
    ngons = [f for f in bm.faces if len(f.verts) > 4]
    if ngons:
        bmesh.ops.triangulate(bm, faces=ngons)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for mat in materials:
        mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    return _link_obj(obj, parent)


def add_uv_quad(
    name: str,
    parent: bpy.types.Object,
    center: tuple[float, float, float],
    width: float,
    height: float,
    facing: str,
    mat: bpy.types.Material,
    uv_rect: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0),
) -> bpy.types.Object:
    bm = bmesh.new()
    cx, cy, cz = center
    hw, hh = width * 0.5, height * 0.5
    u0, v0, u1, v1 = uv_rect
    if facing == "-Y":
        pts = [
            (cx - hw, cy, cz - hh),
            (cx + hw, cy, cz - hh),
            (cx + hw, cy, cz + hh),
            (cx - hw, cy, cz + hh),
        ]
    elif facing == "+Y":
        pts = [
            (cx + hw, cy, cz - hh),
            (cx - hw, cy, cz - hh),
            (cx - hw, cy, cz + hh),
            (cx + hw, cy, cz + hh),
        ]
    else:
        pts = [
            (cx - hw, cy - hh, cz),
            (cx + hw, cy - hh, cz),
            (cx + hw, cy + hh, cz),
            (cx - hw, cy + hh, cz),
        ]
    verts = [bm.verts.new(p) for p in pts]
    face = bm.faces.new(verts)
    uv_layer = bm.loops.layers.uv.verify()
    for loop, uv in zip(face.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
        loop[uv_layer].uv = uv
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    return _link_obj(obj, parent)


def _in_any_cutout(xc: float, zc: float) -> bool:
    for x0, x1, z0, z1 in BEZEL_CUTOUTS:
        if x0 < xc < x1 and z0 < zc < z1:
            return True
    return False


# --- Component Builders (12 exact root assemblies from docs/spec.json) ---

def build_chassis_base(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    bm = bmesh.new()
    mlist = [mats["chassis_steel"], mats["rack_ear"], mats["rubber_foot"], mats["brass"], mats["chassis_dark"]]

    _add_box_to_bm(bm, (0.0, 0.0, 0.0035), (W, D, 0.003), mat_idx=0, bevel=0.0005)
    wall_t = 0.0024
    _add_box_to_bm(bm, (-W * 0.5 + wall_t * 0.5, 0.003, 0.0225), (wall_t, D - 0.006, 0.035), mat_idx=0)
    _add_box_to_bm(bm, (W * 0.5 - wall_t * 0.5, 0.003, 0.0225), (wall_t, D - 0.006, 0.035), mat_idx=0)
    _add_box_to_bm(bm, (0.048, 0.090, 0.0215), (0.0022, 0.178, 0.034), mat_idx=4)
    rear_w = 0.2695
    rear_cx = -W * 0.5 + rear_w * 0.5
    _add_box_to_bm(bm, (rear_cx, REAR_Y - 0.0015, 0.0225), (rear_w, 0.003, 0.035), mat_idx=0)
    _add_box_to_bm(bm, (0.133, REAR_Y - 0.0015, 0.0392), (0.168, 0.003, 0.0025), mat_idx=0)

    ear_protrude = (W_EARS - W) * 0.5
    for side in (-1.0, 1.0):
        fx = side * (W * 0.5 + 0.0015)
        _add_box_to_bm(bm, (fx, FRONT_Y + 0.026, 0.0216), (0.003, 0.046, 0.039), mat_idx=1, bevel=0.0005)
        ex = side * (W * 0.5 + ear_protrude * 0.5)
        _add_box_to_bm(bm, (ex, FRONT_Y + 0.0035, 0.0216), (ear_protrude, 0.0035, 0.0422), mat_idx=1, bevel=0.0006)
        for sz in (0.011, 0.032):
            _add_box_to_bm(bm, (ex + side * 0.002, FRONT_Y + 0.0016, sz), (0.010, 0.0012, 0.0065), mat_idx=4)
        for sy in (FRONT_Y + 0.014, FRONT_Y + 0.028, FRONT_Y + 0.042):
            _add_cyl_to_bm(bm, (fx + side * 0.0018, sy, 0.0216), 0.0022, 0.0015, axis="X", segments=10, mat_idx=4)

    for fx in (-0.185, 0.185):
        for fy in (-0.145, 0.145):
            _add_cyl_to_bm(bm, (fx, fy, 0.0011), 0.010, 0.0022, axis="Z", segments=16, mat_idx=2)

    _add_cyl_to_bm(bm, (0.036, REAR_Y + 0.004, 0.013), 0.0032, 0.009, axis="Y", segments=12, mat_idx=3)
    _add_cyl_to_bm(bm, (0.036, REAR_Y + 0.006, 0.013), 0.0052, 0.003, axis="Y", segments=6, mat_idx=3)

    _finalize_bm_mesh("PA_Chassis_Base_Mesh", bm, mlist, root)

    add_uv_quad(
        "PA_Rear_Panel_Decal",
        root,
        center=(-0.083, REAR_Y + 0.0005, 0.0225),
        width=0.256,
        height=0.033,
        facing="+Y",
        mat=mats["rear_psu_tex"],
        uv_rect=(0.0, 0.0, 0.62, 1.0),
    )


def build_top_cover(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    bm = bmesh.new()
    mlist = [mats["chassis_steel"], mats["chassis_dark"]]
    _add_box_to_bm(bm, (0.0, 0.003, 0.0417), (W, D - 0.006, 0.0030), mat_idx=0, bevel=0.0007)
    for side in (-1.0, 1.0):
        _add_box_to_bm(bm, (side * (W * 0.5 - 0.0012), 0.003, 0.0385), (0.0024, D - 0.008, 0.005), mat_idx=0)
    for rx in (-0.12, 0.0, 0.12):
        _add_box_to_bm(bm, (rx, 0.010, 0.0430), (0.036, 0.240, 0.0006), mat_idx=0)
    for sx in (-0.195, 0.0, 0.195):
        for sy in (-0.145, 0.155):
            _add_cyl_to_bm(bm, (sx, sy, 0.0431), 0.0026, 0.0008, axis="Z", segments=10, mat_idx=1)
    _finalize_bm_mesh("PA_Top_Cover_Mesh", bm, mlist, root)


def build_front_bezel(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    """Real cut-out front bezel (both 3D aluminum body AND UV-mapped graphic) + precision micro-lens LEDs."""
    # 1) 3D Perforated Aluminum Bezel Body using exact grid subdivision (zero booleans)
    xs_body = sorted({-W * 0.5, W * 0.5} | {x for c in BEZEL_CUTOUTS for x in (c[0], c[1])})
    zs_body = sorted({0.0020, 0.0432} | {z for c in BEZEL_CUTOUTS for z in (c[2], c[3])})

    bm = bmesh.new()
    mlist = [mats["bezel_silver"], mats["palo_orange"], mats["chassis_dark"]]
    for i in range(len(xs_body) - 1):
        x0, x1 = xs_body[i], xs_body[i + 1]
        if x1 - x0 < 1e-5:
            continue
        xc = 0.5 * (x0 + x1)
        for j in range(len(zs_body) - 1):
            z0, z1 = zs_body[j], zs_body[j + 1]
            if z1 - z0 < 1e-5:
                continue
            zc = 0.5 * (z0 + z1)
            if _in_any_cutout(xc, zc):
                continue
            _add_box_to_bm(bm, (xc, FRONT_Y + 0.0031, zc), (x1 - x0, 0.0056, z1 - z0), mat_idx=0)
    # Far-left signature Palo Alto orange accent edge bar
    _add_box_to_bm(bm, (-W * 0.5 + 0.0018, FRONT_Y + 0.0012, 0.0226), (0.0032, 0.0032, 0.038), mat_idx=1)

    # Tiny dark metallic collar rings around all 8 status LEDs (exact 0.1mm match with gen_textures.py)
    z_rows = [0.0350, 0.0270, 0.0190, 0.0110]
    for lz in z_rows:
        for lx in (0.1522, 0.1687):
            _add_cyl_to_bm(bm, (lx, FRONT_Y - 0.00015, lz), 0.00155, 0.0010, axis="Y", segments=12, mat_idx=2)

    _finalize_bm_mesh("PA_Front_Bezel_Body", bm, mlist, root)

    # 2) Real Cut-Out UV-Mapped Front Graphic Quad Strips (exact linear UVs matching front_bezel_albedo.png)
    xs_gfx = sorted({GFX_X_MIN, GFX_X_MAX} | {max(GFX_X_MIN, min(GFX_X_MAX, x)) for c in BEZEL_CUTOUTS for x in (c[0], c[1])})
    zs_gfx = sorted({GFX_Z_MIN, GFX_Z_MAX} | {max(GFX_Z_MIN, min(GFX_Z_MAX, z)) for c in BEZEL_CUTOUTS for z in (c[2], c[3])})

    gbm = bmesh.new()
    uv_layer = gbm.loops.layers.uv.verify()
    y_gfx = FRONT_Y + 0.00015
    gx_span = GFX_X_MAX - GFX_X_MIN
    gz_span = GFX_Z_MAX - GFX_Z_MIN
    for i in range(len(xs_gfx) - 1):
        x0, x1 = xs_gfx[i], xs_gfx[i + 1]
        if x1 - x0 < 1e-5:
            continue
        xc = 0.5 * (x0 + x1)
        u0 = (x0 - GFX_X_MIN) / gx_span
        u1 = (x1 - GFX_X_MIN) / gx_span
        for j in range(len(zs_gfx) - 1):
            z0, z1 = zs_gfx[j], zs_gfx[j + 1]
            if z1 - z0 < 1e-5:
                continue
            zc = 0.5 * (z0 + z1)
            if _in_any_cutout(xc, zc):
                continue
            v0 = (z0 - GFX_Z_MIN) / gz_span
            v1 = (z1 - GFX_Z_MIN) / gz_span
            vs = [
                gbm.verts.new((x0, y_gfx, z0)),
                gbm.verts.new((x1, y_gfx, z0)),
                gbm.verts.new((x1, y_gfx, z1)),
                gbm.verts.new((x0, y_gfx, z1)),
            ]
            face = gbm.faces.new(vs)
            for loop, uv in zip(face.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                loop[uv_layer].uv = uv
    gmesh = bpy.data.meshes.new("PA_Front_Bezel_Graphic")
    gbm.to_mesh(gmesh)
    gbm.free()
    gmesh.materials.append(mats["front_bezel_tex"])
    _link_obj(bpy.data.objects.new("PA_Front_Bezel_Graphic", gmesh), root)

    # 3) 8x Precision Recessed Micro-Lens Status LEDs (radius 1.1 mm, domed lens flush at FRONT_Y - 0.00015)
    led_specs = [
        ("PA_LED_SVC",  0.1522, 0.0350, mats["PA_LED_Service_Blue"]),
        ("PA_LED_PWR",  0.1522, 0.0270, mats["PA_LED_Status_Green"]),
        ("PA_LED_STAT", 0.1522, 0.0190, mats["PA_LED_Status_Green"]),
        ("PA_LED_HA",   0.1522, 0.0110, mats["PA_LED_Status_Green"]),
        ("PA_LED_TEMP", 0.1687, 0.0350, mats["PA_LED_Status_Green"]),
        ("PA_LED_ALM",  0.1687, 0.0270, mats["PA_LED_Alarm_Red"]),
        ("PA_LED_FAN",  0.1687, 0.0190, mats["PA_LED_Status_Green"]),
        ("PA_LED_PS12", 0.1687, 0.0110, mats["PA_LED_PSU1_Green"]),
    ]
    for lname, lx, lz, lmat in led_specs:
        lbm = bmesh.new()
        _add_dome_to_bm(lbm, (lx, FRONT_Y - 0.00015, lz), radius=0.0011, mat_idx=0)
        _finalize_bm_mesh(lname, lbm, [lmat], root)


def build_front_io_ports(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """True hollow 3D recessed port cavities + animated PA_Pluggable_Modules child Empty."""
    bm = bmesh.new()
    mlist = [
        mats["port_cage"],              # 0: brushed EMI steel
        mats["port_void"],              # 1: matte dark interior cavity
        mats["gold_pins"],              # 2: 8x gold contact pins / edge tongue
        mats["plastic_black"],          # 3: guide rails / internal housing
        mats["sfp_bail_blue"],          # 4: USB 3.0 blue tongue
        mats["PA_LED_RJ45_Link"],       # 5: flush RJ-45 micro-SMD LED
        mats["PA_LED_SFP_10G_Green"],   # 6: flush SFP+ micro-SMD LED
        mats["PA_LED_SFP28_25G_Teal"],  # 7: flush SFP28 micro-SMD LED
    ]

    z_top = 0.0282
    z_bot = 0.0152
    fy = FRONT_Y + 0.0004  # recessed cleanly behind front graphic plane

    def _add_hollow_rj45(cx: float, cz: float, add_led: bool = True) -> None:
        # 4-sided thin EMI shielding rim (open front!) extending 42 mm back
        w_out, h_out, d_cage = 0.0144, 0.0128, 0.042
        wt = 0.0011
        cy_cage = fy + d_cage * 0.5
        # Top, bottom, left, right EMI rim walls
        _add_box_to_bm(bm, (cx, cy_cage, cz + h_out * 0.5 - wt * 0.5), (w_out, d_cage, wt), mat_idx=0)
        _add_box_to_bm(bm, (cx, cy_cage, cz - h_out * 0.5 + wt * 0.5), (w_out, d_cage, wt), mat_idx=0)
        _add_box_to_bm(bm, (cx - w_out * 0.5 + wt * 0.5, cy_cage, cz), (wt, d_cage, h_out - 2 * wt), mat_idx=0)
        _add_box_to_bm(bm, (cx + w_out * 0.5 - wt * 0.5, cy_cage, cz), (wt, d_cage, h_out - 2 * wt), mat_idx=0)

        # Hollow dark interior cavity walls (depth 16 mm, OPEN FRONT!)
        cav_d = 0.016
        cy_cav = fy + cav_d * 0.5 + 0.0005
        # Left/right inner dark walls + top stepped keystone cheeks leaving central latch slot
        _add_box_to_bm(bm, (cx - 0.0056, cy_cav, cz), (0.0008, cav_d, 0.0098), mat_idx=1)
        _add_box_to_bm(bm, (cx + 0.0056, cy_cav, cz), (0.0008, cav_d, 0.0098), mat_idx=1)
        _add_box_to_bm(bm, (cx - 0.0038, cy_cav, cz + 0.0044), (0.0032, cav_d, 0.0018), mat_idx=1)
        _add_box_to_bm(bm, (cx + 0.0038, cy_cav, cz + 0.0044), (0.0032, cav_d, 0.0018), mat_idx=1)
        # Bottom floor & back wall of hollow cavity
        _add_box_to_bm(bm, (cx, cy_cav, cz - 0.0047), (0.0112, cav_d, 0.0008), mat_idx=1)
        _add_box_to_bm(bm, (cx, fy + cav_d + 0.0005, cz), (0.0114, 0.0012, 0.0102), mat_idx=1)

        # 8 individual gold contact pins visible inside the lower back of the jack!
        for p in range(8):
            px = cx - 0.0035 + p * 0.0010
            _add_box_to_bm(bm, (px, fy + 0.0115, cz - 0.0030), (0.00045, 0.0055, 0.0007), mat_idx=2)

        # Flush rectangular micro-SMD Link LED (1.4 x 1.0 mm) embedded in upper-left rim
        if add_led:
            _add_box_to_bm(bm, (cx - 0.0050, fy - 0.0001, cz + 0.0052), (0.0014, 0.0008, 0.0010), mat_idx=5)

    def _add_hollow_sfp(cx: float, cz: float, is_25g: bool = False) -> None:
        w_out, h_out, d_cage = 0.0140, 0.0124, 0.050
        wt = 0.0008
        cy_cage = fy + d_cage * 0.5
        # 4-sided thin stainless EMI cage walls (OPEN FRONT!)
        _add_box_to_bm(bm, (cx, cy_cage, cz + h_out * 0.5 - wt * 0.5), (w_out, d_cage, wt), mat_idx=0)
        _add_box_to_bm(bm, (cx, cy_cage, cz - h_out * 0.5 + wt * 0.5), (w_out, d_cage, wt), mat_idx=0)
        _add_box_to_bm(bm, (cx - w_out * 0.5 + wt * 0.5, cy_cage, cz), (wt, d_cage, h_out - 2 * wt), mat_idx=0)
        _add_box_to_bm(bm, (cx + w_out * 0.5 - wt * 0.5, cy_cage, cz), (wt, d_cage, h_out - 2 * wt), mat_idx=0)
        # Internal black guide rails along left & right sides
        _add_box_to_bm(bm, (cx - 0.0058, fy + 0.014, cz), (0.0009, 0.026, 0.0022), mat_idx=3)
        _add_box_to_bm(bm, (cx + 0.0058, fy + 0.014, cz), (0.0009, 0.026, 0.0022), mat_idx=3)
        # Back wall & recessed gold-finger PCB connector tongue deep inside slot
        _add_box_to_bm(bm, (cx, fy + 0.028, cz), (0.0124, 0.0014, 0.0108), mat_idx=1)
        _add_box_to_bm(bm, (cx, fy + 0.023, cz - 0.0015), (0.0092, 0.0075, 0.0012), mat_idx=2)
        # Flush micro-SMD SFP/SFP28 LED (1.4 x 1.0 mm)
        led_idx = 7 if is_25g else 6
        _add_box_to_bm(bm, (cx + 0.0048, fy - 0.0001, cz + 0.0052), (0.0014, 0.0008, 0.0010), mat_idx=led_idx)

    # All 12x RJ-45 hollow jacks (Ports 1-8 + 9-12)
    for cx in (-0.1465, -0.1310, -0.1155, -0.1000, -0.0785, -0.0630):
        _add_hollow_rj45(cx, z_top)
        _add_hollow_rj45(cx, z_bot)

    # All 10x SFP+ hollow cages (Ports 13-22)
    for cx in (-0.0420, -0.0275, -0.0130, 0.0015, 0.0160):
        _add_hollow_sfp(cx, z_top, is_25g=False)
        _add_hollow_sfp(cx, z_bot, is_25g=False)

    # All 4x SFP28 25G hollow cages (Ports 23-26)
    for cx in (0.0355, 0.0500):
        _add_hollow_sfp(cx, z_top, is_25g=True)
        _add_hollow_sfp(cx, z_bot, is_25g=True)

    # HSCI 10G SFP+ hollow cage
    _add_hollow_sfp(0.0685, 0.0217, is_25g=False)

    # HA1-A/1-B and MGT/CONSOLE hollow RJ-45 jacks
    for cx in (0.0885, 0.1085):
        _add_hollow_rj45(cx, z_top)
        _add_hollow_rj45(cx, z_bot)

    # Hollow USB-A (top) & Micro-USB (bottom) at X = +0.1280
    ux = 0.1280
    # USB-A 4-sided shell (13.4 x 6.4 mm, open front!) + recessed blue USB 3.0 tongue
    _add_box_to_bm(bm, (ux, fy + 0.012, 0.0312), (0.0136, 0.024, 0.0008), mat_idx=0)
    _add_box_to_bm(bm, (ux, fy + 0.012, 0.0252), (0.0136, 0.024, 0.0008), mat_idx=0)
    _add_box_to_bm(bm, (ux - 0.0064, fy + 0.012, 0.0282), (0.0008, 0.024, 0.0056), mat_idx=0)
    _add_box_to_bm(bm, (ux + 0.0064, fy + 0.012, 0.0282), (0.0008, 0.024, 0.0056), mat_idx=0)
    _add_box_to_bm(bm, (ux, fy + 0.016, 0.0282), (0.0120, 0.0012, 0.0052), mat_idx=1)
    _add_box_to_bm(bm, (ux, fy + 0.0085, 0.0294), (0.0106, 0.011, 0.0016), mat_idx=4)

    # Micro-USB 4-sided shell (8.2 x 3.8 mm, open front!)
    _add_box_to_bm(bm, (ux, fy + 0.007, 0.0172), (0.0084, 0.014, 0.0006), mat_idx=0)
    _add_box_to_bm(bm, (ux, fy + 0.007, 0.0138), (0.0084, 0.014, 0.0006), mat_idx=0)
    _add_box_to_bm(bm, (ux - 0.0039, fy + 0.007, 0.0155), (0.0006, 0.014, 0.0032), mat_idx=0)
    _add_box_to_bm(bm, (ux + 0.0039, fy + 0.007, 0.0155), (0.0006, 0.014, 0.0032), mat_idx=0)
    _add_box_to_bm(bm, (ux, fy + 0.010, 0.0155), (0.0072, 0.0010, 0.0028), mat_idx=1)

    _finalize_bm_mesh("PA_Front_IO_Cages_Mesh", bm, mlist, root)

    # --- Child Empty PA_Pluggable_Modules (animated slide-out Frame 1 -> 22 -> 60) ---
    plugs_root = make_root("PA_Pluggable_Modules", parent=root)
    pbm = bmesh.new()
    pmlist = [
        mats["port_cage"],         # 0: machined nickel transceiver / metallic shield
        mats["port_void"],         # 1: optical bore / hollow cavity
        mats["ceramic_white"],     # 2: white ceramic LC ferrules
        mats["gold_pins"],         # 3: gold PCB edge fingers / RJ-45 contacts
        mats["sfp_bail_blue"],     # 4: 10G-SR blue bail latch
        mats["sfp28_bail_teal"],   # 5: 25G-SR teal bail latch
        mats["sfp_bail_amber"],    # 6: 10GBASE-T amber/gold bail latch
        mats["dac_shell"],         # 7: HSCI DAC dark silver shell
        mats["plastic_black"],     # 8: cable stub / strain relief / USB body
        mats["cat6_boot_blue"],    # 9: Cat6A blue boot (Port 3)
        mats["cat6_boot_orange"],  # 10: Cat6A orange boot (Port 9)
        mats["ztp_yellow"],        # 11: ZTP yellow cap body
        mats["palo_orange"],       # 12: Palo Alto orange USB stripe
        mats["pcb_base"],          # 13: internal transceiver PCB tail
    ]

    # 1) Port 1: Bright yellow ZTP WAN PORT pull-out protective cap + rear plug insert
    _add_box_to_bm(pbm, (-0.1465, fy + 0.0055, z_top), (0.0104, 0.012, 0.0086), mat_idx=11)  # plug insert inside jack
    _add_box_to_bm(pbm, (-0.1465, fy - 0.0022, z_top), (0.0126, 0.0052, 0.0106), mat_idx=11, bevel=0.0005)
    _add_box_to_bm(pbm, (-0.1465, fy - 0.0046, z_top + 0.0038), (0.0096, 0.0018, 0.0014), mat_idx=11)  # grip ridge
    add_uv_quad(
        "PA_Port1_ZTP_Cap_Label",
        plugs_root,
        center=(-0.1465, fy - 0.0049, z_top),
        width=0.0114,
        height=0.0094,
        facing="-Y",
        mat=mats["ztp_cap_tex"],
        uv_rect=(0.0, 0.0, 1.0, 1.0),
    )

    # 2) Port 3 (Blue boot) & Port 9 (Orange boot): 2x Cat6A Shielded RJ-45 Plugs + curved cable stub
    for cx, boot_mat in ((-0.1310, 9), (-0.0785, 10)):
        # Shielded metallic RJ-45 plug head seated inside hollow jack
        _add_box_to_bm(pbm, (cx, fy + 0.0035, z_top), (0.0106, 0.018, 0.0084), mat_idx=0, bevel=0.0004)
        # Gold contact window on plug underside
        _add_box_to_bm(pbm, (cx, fy + 0.0080, z_top - 0.0041), (0.0078, 0.0055, 0.0008), mat_idx=3)
        # Top flexible keystone latch clip
        _add_box_to_bm(pbm, (cx, fy + 0.0015, z_top + 0.0048), (0.0044, 0.013, 0.0012), mat_idx=8)
        # Colored strain-relief boot (blue on Port 3, orange on Port 9)
        _add_box_to_bm(pbm, (cx, fy - 0.0115, z_top), (0.0094, 0.014, 0.0082), mat_idx=boot_mat, bevel=0.0012)
        # Short segmented curved Cat6A cable stub sweeping slightly downward
        _add_cyl_to_bm(pbm, (cx, fy - 0.023, z_top - 0.0008), 0.0030, 0.012, axis="Y", segments=10, mat_idx=8)
        _add_cyl_to_bm(pbm, (cx, fy - 0.032, z_top - 0.0032), 0.0029, 0.010, axis="Y", segments=10, mat_idx=8)

    # Helper for SFP+ / SFP28 optical transceivers (Port 13, 15, 23)
    def _add_optical_sfp(cx: float, cz: float, bail_mat: int) -> None:
        # Machined nickel shell (extending 34mm inside cage + 12mm protruding front)
        _add_box_to_bm(pbm, (cx, fy + 0.011, cz), (0.0122, 0.046, 0.0088), mat_idx=0, bevel=0.0004)
        # Rear gold-finger PCB edge card visible when slid out in Frame 22/60!
        _add_box_to_bm(pbm, (cx, fy + 0.037, cz - 0.0012), (0.0096, 0.0085, 0.0014), mat_idx=13)
        _add_box_to_bm(pbm, (cx, fy + 0.0385, cz - 0.0012), (0.0086, 0.0055, 0.0017), mat_idx=3)
        # Recessed dual LC optical bores + white ceramic ferrules
        for dx in (-0.0030, 0.0030):
            _add_box_to_bm(pbm, (cx + dx, fy - 0.0115, cz), (0.0040, 0.0040, 0.0046), mat_idx=1)
            _add_cyl_to_bm(pbm, (cx + dx, fy - 0.0108, cz), 0.0010, 0.0030, axis="Y", segments=8, mat_idx=2)
        # Colored bail pull-latch across front bottom
        _add_box_to_bm(pbm, (cx, fy - 0.0135, cz - 0.0036), (0.0118, 0.0022, 0.0022), mat_idx=bail_mat)
        _add_box_to_bm(pbm, (cx - 0.0056, fy - 0.0110, cz - 0.0018), (0.0012, 0.0052, 0.0044), mat_idx=bail_mat)
        _add_box_to_bm(pbm, (cx + 0.0056, fy - 0.0110, cz - 0.0018), (0.0012, 0.0052, 0.0044), mat_idx=bail_mat)

    # 3) Port 13 & Port 15: 2x SFP+ 10G-SR Optical Transceivers (Blue bail)
    _add_optical_sfp(-0.0420, z_top, bail_mat=4)
    _add_optical_sfp(-0.0275, z_top, bail_mat=4)

    # 4) Port 19: 1x SFP+ 10GBASE-T Copper Transceiver (extended RJ-45 nose + amber bail + hollow RJ-45 front!)
    cx19 = 0.0015
    _add_box_to_bm(pbm, (cx19, fy + 0.012, z_top), (0.0122, 0.044, 0.0088), mat_idx=0, bevel=0.0004)
    # Extended metallic RJ-45 nose protruding 18 mm
    _add_box_to_bm(pbm, (cx19, fy - 0.011, z_top + 0.0048), (0.0132, 0.014, 0.0012), mat_idx=0)
    _add_box_to_bm(pbm, (cx19, fy - 0.011, z_top - 0.0048), (0.0132, 0.014, 0.0012), mat_idx=0)
    _add_box_to_bm(pbm, (cx19 - 0.0060, fy - 0.011, z_top), (0.0012, 0.014, 0.0088), mat_idx=0)
    _add_box_to_bm(pbm, (cx19 + 0.0060, fy - 0.011, z_top), (0.0012, 0.014, 0.0088), mat_idx=0)
    _add_box_to_bm(pbm, (cx19, fy - 0.004, z_top), (0.0108, 0.0015, 0.0082), mat_idx=1)  # hollow cavity back
    for p in range(8):
        _add_box_to_bm(pbm, (cx19 - 0.0035 + p * 0.0010, fy - 0.0075, z_top - 0.0028), (0.0004, 0.0045, 0.0006), mat_idx=3)
    # Amber/gold bail latch & rear gold PCB fingers
    _add_box_to_bm(pbm, (cx19, fy - 0.0185, z_top - 0.0044), (0.0124, 0.0022, 0.0022), mat_idx=6)
    _add_box_to_bm(pbm, (cx19, fy + 0.0365, z_top - 0.0012), (0.0096, 0.0085, 0.0014), mat_idx=13)
    _add_box_to_bm(pbm, (cx19, fy + 0.0380, z_top - 0.0012), (0.0086, 0.0055, 0.0017), mat_idx=3)

    # 5) Port 23: 1x SFP28 25G-SR Optical Transceiver (Teal bail)
    _add_optical_sfp(0.0355, z_top, bail_mat=5)

    # 6) HSCI Port: 1x HSCI 10G Twinax DAC Module (dark silver shell + pull-tab + black strain-relief boot)
    cxh = 0.0685
    czh = 0.0217
    _add_box_to_bm(pbm, (cxh, fy + 0.010, czh), (0.0122, 0.044, 0.0088), mat_idx=7, bevel=0.0005)
    _add_box_to_bm(pbm, (cxh, fy + 0.035, czh - 0.0012), (0.0096, 0.0085, 0.0014), mat_idx=13)
    _add_box_to_bm(pbm, (cxh, fy + 0.0365, czh - 0.0012), (0.0086, 0.0055, 0.0017), mat_idx=3)
    _add_box_to_bm(pbm, (cxh, fy - 0.016, czh), (0.0082, 0.012, 0.0074), mat_idx=8, bevel=0.0010)  # strain-relief boot
    _add_cyl_to_bm(pbm, (cxh, fy - 0.028, czh - 0.001), 0.0028, 0.014, axis="Y", segments=10, mat_idx=8)  # Twinax stub
    _add_box_to_bm(pbm, (cxh, fy - 0.019, czh - 0.0046), (0.0068, 0.016, 0.0012), mat_idx=8)  # pull-tab ribbon

    # 7) USB-A Port: 1x Compact Palo Alto Bootstrap USB Flash Drive (charcoal + Palo Alto orange stripe)
    _add_box_to_bm(pbm, (ux, fy + 0.0055, 0.0282), (0.0114, 0.012, 0.0044), mat_idx=0)  # metallic USB-A plug
    _add_box_to_bm(pbm, (ux, fy - 0.0095, 0.0282), (0.0128, 0.019, 0.0062), mat_idx=8, bevel=0.0008)  # charcoal body
    _add_box_to_bm(pbm, (ux, fy - 0.0165, 0.0282), (0.0131, 0.0036, 0.0064), mat_idx=12)  # Palo Alto orange stripe

    _finalize_bm_mesh("PA_Pluggable_Modules_Mesh", pbm, pmlist, plugs_root)
    return plugs_root


def build_ssd_carrier(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    """Front-serviceable 480 GB Enterprise SSD Carrier seated cleanly inside the front bezel SSD cutout."""
    bm = bmesh.new()
    mlist = [mats["bezel_silver"], mats["chassis_dark"], mats["chassis_steel"], mats["palo_orange"]]
    # Flush aluminum cover door sitting cleanly inside bezel cutout (X=174.5..213.5, Z=5.2..39.8 mm)
    _add_box_to_bm(bm, (0.194, FRONT_Y + 0.0022, 0.0225), (0.0382, 0.0048, 0.0338), mat_idx=0, bevel=0.0006)
    # Recessed dark hex-vent accent panel on SSD door
    _add_box_to_bm(bm, (0.194, FRONT_Y - 0.0002, 0.0245), (0.028, 0.0008, 0.014), mat_idx=1)
    # Knurled thumbscrew & signature orange pull-release handle
    _add_cyl_to_bm(bm, (0.207, FRONT_Y - 0.0028, 0.0110), 0.0036, 0.0045, axis="Y", segments=14, mat_idx=2)
    _add_box_to_bm(bm, (0.181, FRONT_Y - 0.0022, 0.0225), (0.0032, 0.0032, 0.018), mat_idx=3)
    # Internal SSD sled & 2.5" enterprise drive body
    _add_box_to_bm(bm, (0.194, -0.132, 0.0216), (0.036, 0.088, 0.012), mat_idx=1, bevel=0.0006)
    _add_box_to_bm(bm, (0.194, -0.132, 0.0142), (0.038, 0.090, 0.0025), mat_idx=2)
    _finalize_bm_mesh("PA_System_SSD_Carrier_Mesh", bm, mlist, root)

    add_uv_quad(
        "PA_SSD_480GB_Label",
        root,
        center=(0.194, -0.132, 0.0278),
        width=0.032,
        height=0.076,
        facing="+Z",
        mat=mats["pcb_chips_tex"],
        uv_rect=(1638 / 2048, 1.0 - 655 / 2048, 2008 / 2048, 1.0 - 40 / 2048),
    )


def build_mainboard_pcb(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    """Dense enterprise NGFW motherboard populated with magnetics, PHYs, retimers, 18-phase VRMs,
    polymer caps, SMD MLCC arrays, BMC/CPLD, quartz crystals, CR2032 holder, PWM fan headers,
    dual copper PSU busbars, M.2 boot slot, JTAG header, and 8 Phillips mounting screws."""
    bm = bmesh.new()
    mlist = [
        mats["pcb_base"],        # 0: dark emerald FR-4 edge
        mats["ic_pkg"],          # 1: matte black IC epoxy / magnetics / DrMOS
        mats["heatsink_alu"],    # 2: brushed aluminum caps / crystals / pins / screws
        mats["chassis_dark"],    # 3: dark charcoal ferrite chokes / connector housings
        mats["gold_pins"],       # 4: gold contact pins / card-edge fingers
        mats["copper"],          # 5: solid +12V / GND copper power busbars
        mats["mlcc_tan"],        # 6: SMD ceramic MLCC decoupling capacitors
        mats["cap_blue"],        # 7: polymer cap blue polarity stripe
        mats["cap_violet"],      # 8: polymer cap violet polarity stripe
        mats["hdr_white"],       # 9: white 4-pin PWM fan headers
        mats["palo_orange"],     # 10: blade fuse / accent
    ]
    z_pcb = 0.0097  # top surface of mainboard PCB

    # Main FR-4 PCB slab (Z = 0.0066 to 0.0096)
    _add_box_to_bm(bm, (-0.012, -0.008, 0.0081), (0.404, 0.288, 0.0030), mat_idx=0, bevel=0.0004)

    def _add_poly_cap(cx: float, cy: float, r: float = 0.0034, h: float = 0.0072, stripe_idx: int = 7) -> None:
        _add_cyl_to_bm(bm, (cx, cy, z_pcb + h * 0.5), r, h, axis="Z", segments=12, mat_idx=2)
        # Colored polarity crescent cap on top
        _add_box_to_bm(bm, (cx, cy + r * 0.35, z_pcb + h + 0.0002), (r * 1.45, r * 0.65, 0.0004), mat_idx=stripe_idx)
        _add_box_to_bm(bm, (cx, cy, z_pcb + 0.0004), (r * 2.15, r * 2.15, 0.0008), mat_idx=3)

    def _add_mlcc_row(x0: float, y0: float, dx: float, dy: float, count: int) -> None:
        for i in range(count):
            cx = x0 + i * dx
            cy = y0 + i * dy
            _add_box_to_bm(bm, (cx, cy, z_pcb + 0.0006), (0.0022, 0.0012, 0.0010), mat_idx=6)

    # 1) 6x Dual-Port 10GBASE-T Magnetic Transformer Modules behind RJ-45 1-12
    for mx in (-0.146, -0.131, -0.115, -0.100, -0.078, -0.063):
        _add_box_to_bm(bm, (mx, -0.128, z_pcb + 0.0026), (0.0125, 0.0155, 0.0050), mat_idx=1, bevel=0.0003)
        # Silver gull-wing solder pads along both sides
        _add_box_to_bm(bm, (mx - 0.0066, -0.128, z_pcb + 0.0006), (0.0012, 0.0135, 0.0010), mat_idx=2)
        _add_box_to_bm(bm, (mx + 0.0066, -0.128, z_pcb + 0.0006), (0.0012, 0.0135, 0.0010), mat_idx=2)

    # 2) 3x Quad 10G Multi-Gig PHY ICs + 4x 25G/10G SFP28/SFP+ Retimer ICs
    for px in (-0.130, -0.102, -0.074):
        _add_box_to_bm(bm, (px, -0.108, z_pcb + 0.0014), (0.0145, 0.0145, 0.0026), mat_idx=1, bevel=0.0003)
        _add_mlcc_row(px - 0.006, -0.098, 0.0032, 0.0, 5)
    for rx in (-0.032, -0.006, 0.020, 0.046):
        _add_box_to_bm(bm, (rx, -0.112, z_pcb + 0.0012), (0.0110, 0.0110, 0.0022), mat_idx=1, bevel=0.0002)
        _add_mlcc_row(rx - 0.004, -0.121, 0.0028, 0.0, 4)

    # 3) 12-Phase SoC VRM (chokes + DrMOS QFN + 14 aluminum solid polymer capacitors)
    for i in range(12):
        vx = -0.156 + i * 0.0118
        # Chamfered dark ferrite power choke
        _add_box_to_bm(bm, (vx, 0.086, z_pcb + 0.0028), (0.0082, 0.0082, 0.0054), mat_idx=3, bevel=0.0005)
        # DrMOS QFN MOSFET right beside each choke
        _add_box_to_bm(bm, (vx, 0.076, z_pcb + 0.0009), (0.0054, 0.0054, 0.0016), mat_idx=1)
        # Solid polymer capacitor behind choke
        _add_poly_cap(vx, 0.100, r=0.0032, h=0.0072, stripe_idx=(7 if i % 2 == 0 else 8))
    # Extra input filter polymer caps + dense MLCC decoupling along SoC power rail
    _add_poly_cap(-0.172, 0.090, r=0.0038, h=0.0080, stripe_idx=7)
    _add_poly_cap(-0.172, 0.102, r=0.0038, h=0.0080, stripe_idx=7)
    _add_mlcc_row(-0.148, 0.068, 0.0055, 0.0, 18)

    # 4) 6-Phase Switch ASIC VRM (chokes + DrMOS + 10 polymer caps along left-mid edge)
    for i in range(6):
        vy = -0.088 + i * 0.0128
        _add_box_to_bm(bm, (-0.156, vy, z_pcb + 0.0026), (0.0080, 0.0080, 0.0050), mat_idx=3, bevel=0.0005)
        _add_box_to_bm(bm, (-0.144, vy, z_pcb + 0.0009), (0.0052, 0.0052, 0.0016), mat_idx=1)
        _add_poly_cap(-0.172, vy, r=0.0032, h=0.0068, stripe_idx=8)
    for i in range(4):
        _add_poly_cap(-0.130 + i * 0.011, -0.044, r=0.0030, h=0.0064, stripe_idx=7)
    _add_mlcc_row(-0.132, -0.085, 0.0, 0.0052, 10)
    _add_mlcc_row(-0.085, -0.048, 0.0050, 0.0, 12)

    # 5) Board Management (BMC U10), Lattice CPLD (U11), 2x Quartz Crystals, 2x SOIC-8 Boot Flash
    for bx, by, bs in [(0.078, -0.082, 0.019), (0.116, -0.080, 0.016)]:
        _add_box_to_bm(bm, (bx, by, z_pcb + 0.0014), (bs, bs, 0.0026), mat_idx=1, bevel=0.0003)
        # Silver QFP gull-wing lead strips on all 4 sides
        _add_box_to_bm(bm, (bx, by + bs * 0.52, z_pcb + 0.0005), (bs * 0.85, 0.0012, 0.0008), mat_idx=2)
        _add_box_to_bm(bm, (bx, by - bs * 0.52, z_pcb + 0.0005), (bs * 0.85, 0.0012, 0.0008), mat_idx=2)
        _add_box_to_bm(bm, (bx - bs * 0.52, by, z_pcb + 0.0005), (0.0012, bs * 0.85, 0.0008), mat_idx=2)
        _add_box_to_bm(bm, (bx + bs * 0.52, by, z_pcb + 0.0005), (0.0012, bs * 0.85, 0.0008), mat_idx=2)
    # 2x Silver-can quartz crystal oscillators (25MHz & 156.25MHz)
    _add_box_to_bm(bm, (0.062, -0.056, z_pcb + 0.0012), (0.0068, 0.0044, 0.0022), mat_idx=2, bevel=0.0003)
    _add_box_to_bm(bm, (0.102, -0.104, z_pcb + 0.0012), (0.0068, 0.0044, 0.0022), mat_idx=2, bevel=0.0003)
    # 2x SOIC-8 SPI Boot Flash chips
    for fx, fy in [(0.056, -0.082), (0.056, -0.094)]:
        _add_box_to_bm(bm, (fx, fy, z_pcb + 0.0010), (0.0062, 0.0048, 0.0018), mat_idx=1)
        _add_box_to_bm(bm, (fx, fy + 0.0028, z_pcb + 0.0005), (0.0052, 0.0008, 0.0007), mat_idx=2)
        _add_box_to_bm(bm, (fx, fy - 0.0028, z_pcb + 0.0005), (0.0052, 0.0008, 0.0007), mat_idx=2)

    # 6) CR2032 CMOS Coin-Cell Battery seated inside black circular holder with metallic spring clip
    bx_bat, by_bat = 0.085, -0.035
    _add_cyl_to_bm(bm, (bx_bat, by_bat, z_pcb + 0.0024), 0.0124, 0.0046, axis="Z", segments=20, mat_idx=3)
    _add_cyl_to_bm(bm, (bx_bat, by_bat, z_pcb + 0.0038), 0.0102, 0.0032, axis="Z", segments=20, mat_idx=2)
    _add_box_to_bm(bm, (bx_bat + 0.007, by_bat, z_pcb + 0.0056), (0.011, 0.0032, 0.0008), mat_idx=2)  # retention clip
    _add_box_to_bm(bm, (bx_bat - 0.012, by_bat, z_pcb + 0.0028), (0.0035, 0.0070, 0.0052), mat_idx=3)  # tab catch

    # 7) 3x White 4-pin PWM Fan Headers along rear edge facing the 3 cooling fans
    for fx in (-0.158, -0.088, -0.018):
        _add_box_to_bm(bm, (fx, 0.122, z_pcb + 0.0034), (0.0125, 0.0068, 0.0066), mat_idx=9)
        _add_box_to_bm(bm, (fx, 0.1195, z_pcb + 0.0062), (0.0125, 0.0014, 0.0032), mat_idx=9)  # polarity key wall
        for p in range(4):
            _add_box_to_bm(bm, (fx - 0.00375 + p * 0.0025, 0.122, z_pcb + 0.0058), (0.0007, 0.0007, 0.0042), mat_idx=4)

    # 8) PSU Power Distribution Backplane: 2x card-edge connectors + dual copper +12V/GND busbars + blade fuse + bulk caps
    for px in (0.092, 0.162):
        _add_box_to_bm(bm, (px, 0.016, z_pcb + 0.0055), (0.054, 0.014, 0.011), mat_idx=3, bevel=0.0004)
        _add_box_to_bm(bm, (px, 0.023, z_pcb + 0.0055), (0.048, 0.0018, 0.0065), mat_idx=4)
    # 2x thick solid copper power busbars (+12V and GND) routing from PSU connectors into board
    _add_box_to_bm(bm, (0.115, 0.002, z_pcb + 0.0022), (0.118, 0.0045, 0.0036), mat_idx=5, bevel=0.0003)
    _add_box_to_bm(bm, (0.115, -0.006, z_pcb + 0.0022), (0.118, 0.0045, 0.0036), mat_idx=5, bevel=0.0003)
    # High-current blade fuse + 4x bulk input polymer capacitors
    _add_box_to_bm(bm, (0.155, -0.022, z_pcb + 0.0038), (0.016, 0.0058, 0.0072), mat_idx=10, bevel=0.0004)
    for cx in (0.118, 0.130, 0.142, 0.154):
        _add_poly_cap(cx, -0.036, r=0.0042, h=0.0088, stripe_idx=7)

    # 9) Internal M.2 Boot Storage Slot (2280 module) + Front SSD SATA/NVMe Header + 10-pin Gold JTAG Header
    _add_box_to_bm(bm, (0.148, -0.052, z_pcb + 0.0024), (0.023, 0.0065, 0.0046), mat_idx=3)  # M.2 connector
    _add_box_to_bm(bm, (0.148, -0.082, z_pcb + 0.0036), (0.022, 0.056, 0.0014), mat_idx=0)  # M.2 PCB
    _add_box_to_bm(bm, (0.148, -0.072, z_pcb + 0.0048), (0.014, 0.018, 0.0014), mat_idx=1)  # NAND package
    _add_box_to_bm(bm, (0.148, -0.094, z_pcb + 0.0048), (0.011, 0.011, 0.0014), mat_idx=1)  # controller
    _add_cyl_to_bm(bm, (0.148, -0.110, z_pcb + 0.0028), 0.0026, 0.0045, axis="Z", segments=10, mat_idx=2)  # standoff
    # Front SSD SATA/NVMe backplane header
    _add_box_to_bm(bm, (0.168, -0.122, z_pcb + 0.0034), (0.026, 0.008, 0.0066), mat_idx=3)
    _add_box_to_bm(bm, (0.168, -0.126, z_pcb + 0.0034), (0.022, 0.0015, 0.0035), mat_idx=4)
    # 10-pin (2x5) Gold JTAG/UART Header
    _add_box_to_bm(bm, (0.042, 0.096, z_pcb + 0.0020), (0.014, 0.0065, 0.0038), mat_idx=3)
    for row in (-0.0014, 0.0014):
        for col in range(5):
            _add_box_to_bm(bm, (0.037 + col * 0.0025, 0.096 + row, z_pcb + 0.0052), (0.0007, 0.0007, 0.0045), mat_idx=4)

    # 10) 8x Steel Phillips-Head Mounting Screws seated precisely on the 8 gold ENIG mounting holes
    mount_holes = [
        (-0.198, 0.120), (-0.012, 0.122), (0.174, 0.120),
        (-0.198, -0.136), (-0.012, -0.136), (0.174, -0.136),
        (-0.198, 0.000), (0.048, -0.004),
    ]
    for mx, my in mount_holes:
        _add_cyl_to_bm(bm, (mx, my, z_pcb + 0.0011), 0.0032, 0.0020, axis="Z", segments=12, mat_idx=2)
        # Tiny cross slot indentation visual accent on top of screw head
        _add_box_to_bm(bm, (mx, my, z_pcb + 0.00215), (0.0034, 0.0006, 0.0003), mat_idx=3)
        _add_box_to_bm(bm, (mx, my, z_pcb + 0.00215), (0.0006, 0.0034, 0.0003), mat_idx=3)

    _finalize_bm_mesh("PA_Mainboard_PCB_Mesh", bm, mlist, root)

    # High-res dark-emerald FR-4 PCB top surface (X=[-0.213..+0.189], Y=[-0.151..+0.135])
    add_uv_quad(
        "PA_Mainboard_PCB_Traces",
        root,
        center=(-0.012, -0.008, 0.00965),
        width=0.402,
        height=0.286,
        facing="+Z",
        mat=mats["pcb_chips_tex"],
        uv_rect=(0.0, 0.0, 1.0, 1.0 - 716 / 2048),
    )


def build_security_soc(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    """PAN-SP3-3410 12-Core NGFW SoC + 4x realistic DDR4 ECC RDIMMs (with white ejector latches,
    individual DRAM ICs, gold edge fingers, & slim anodized heatspreaders) + TPM 2.0."""
    bm = bmesh.new()
    mlist = [
        mats["pcb_base"],        # 0: BGA substrate
        mats["ic_ihs"],          # 1: nickel IHS
        mats["ddr_pcb"],         # 2: DDR4 dark green PCB
        mats["ic_pkg"],          # 3: black DRAM ICs / TPM
        mats["gold_pins"],       # 4: DDR4 gold edge fingers
        mats["chassis_dark"],    # 5: black DIMM sockets
        mats["hdr_white"],       # 6: white DIMM ejector latches
        mats["heatsink_black"],  # 7: slim dark-anodized DDR4 heatspreader strip
        mats["mlcc_tan"],        # 8: BGA decoupling MLCCs
    ]
    cx, cy = -0.045, 0.022

    # BGA package substrate + SMD MLCC decoupling ring + nickel-plated IHS heatspreader
    _add_box_to_bm(bm, (cx, cy, 0.0114), (0.062, 0.056, 0.0030), mat_idx=0, bevel=0.0004)
    _add_box_to_bm(bm, (cx, cy, 0.0148), (0.054, 0.048, 0.0040), mat_idx=1, bevel=0.0008)
    for k in range(6):
        _add_box_to_bm(bm, (cx - 0.020 + k * 0.008, cy + 0.0265, 0.0132), (0.0024, 0.0014, 0.0010), mat_idx=8)
        _add_box_to_bm(bm, (cx - 0.020 + k * 0.008, cy - 0.0265, 0.0132), (0.0024, 0.0014, 0.0010), mat_idx=8)

    # 4x Realistic DDR4 ECC RDIMM modules (2 left, 2 right)
    for dx in (-0.056, -0.046, 0.046, 0.056):
        sx = cx + dx
        # Black DIMM socket body
        _add_box_to_bm(bm, (sx, cy, 0.0124), (0.0056, 0.092, 0.0054), mat_idx=5)
        # White ejector latches at both ends of every DIMM socket
        for end_y in (-0.0475, 0.0475):
            _add_box_to_bm(bm, (sx, cy + end_y, 0.0168), (0.0050, 0.0036, 0.0096), mat_idx=6, bevel=0.0003)
        # DDR4 PCB stick + gold edge contact strip along bottom
        _add_box_to_bm(bm, (sx, cy, 0.0182), (0.0016, 0.086, 0.0108), mat_idx=2)
        _add_box_to_bm(bm, (sx, cy, 0.0134), (0.0020, 0.084, 0.0016), mat_idx=4)
        # Slim dark-anodized top heatspreader rail
        _add_box_to_bm(bm, (sx, cy, 0.0234), (0.0028, 0.085, 0.0020), mat_idx=7)
        # 8 individual black ECC DRAM IC chips on each side of stick
        for ky in (-0.036, -0.026, -0.016, -0.006, 0.006, 0.016, 0.026, 0.036):
            _add_box_to_bm(bm, (sx, cy + ky, 0.0184), (0.0032, 0.0074, 0.0068), mat_idx=3)

    # Dedicated TPM 2.0 Security Module + Crypto Co-processor
    _add_box_to_bm(bm, (cx + 0.072, cy - 0.028, 0.0118), (0.014, 0.014, 0.0034), mat_idx=3, bevel=0.0003)
    _add_box_to_bm(bm, (cx + 0.072, cy + 0.022, 0.0118), (0.018, 0.018, 0.0036), mat_idx=3, bevel=0.0003)

    _finalize_bm_mesh("PA_Security_SoC_Mesh", bm, mlist, root)

    add_uv_quad(
        "PA_Security_SoC_Label",
        root,
        center=(cx, cy, 0.01695),
        width=0.051,
        height=0.045,
        facing="+Z",
        mat=mats["chip_ihs_tex"],
        uv_rect=(40 / 2048, 1.0 - 655 / 2048, 980 / 2048, 1.0 - 40 / 2048),
    )


def build_switch_asic(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    bm = bmesh.new()
    mlist = [mats["pcb_base"], mats["ic_pkg"], mats["ic_ihs"], mats["gold_pins"]]
    cx, cy = -0.055, -0.078

    _add_box_to_bm(bm, (cx, cy, 0.0112), (0.048, 0.044, 0.0028), mat_idx=0, bevel=0.0004)
    _add_box_to_bm(bm, (cx, cy, 0.0142), (0.042, 0.038, 0.0036), mat_idx=1, bevel=0.0007)

    for px in (-0.115, -0.085, -0.055):
        _add_box_to_bm(bm, (px, cy - 0.034, 0.0116), (0.019, 0.019, 0.0034), mat_idx=1, bevel=0.0003)
    for px in (0.005, 0.028):
        _add_box_to_bm(bm, (px, cy - 0.026, 0.0115), (0.014, 0.014, 0.0032), mat_idx=1, bevel=0.0003)

    _finalize_bm_mesh("PA_Switch_ASIC_Mesh", bm, mlist, root)

    add_uv_quad(
        "PA_Switch_ASIC_Label",
        root,
        center=(cx, cy, 0.01615),
        width=0.040,
        height=0.036,
        facing="+Z",
        mat=mats["pcb_chips_tex"],
        uv_rect=(1024 / 2048, 1.0 - 655 / 2048, 1596 / 2048, 1.0 - 40 / 2048),
    )


def build_heatsinks(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    bm = bmesh.new()
    mlist = [mats["heatsink_alu"], mats["copper"], mats["heatsink_black"], mats["thermal_pad"], mats["chassis_dark"]]

    sx, sy = -0.045, 0.022
    _add_box_to_bm(bm, (sx, sy, 0.0185), (0.078, 0.074, 0.0036), mat_idx=0, bevel=0.0005)
    _add_box_to_bm(bm, (sx, sy, 0.0166), (0.050, 0.044, 0.0010), mat_idx=3)
    n_fins_soc = 15
    for i in range(n_fins_soc):
        fx = sx - 0.035 + i * (0.070 / (n_fins_soc - 1))
        _add_box_to_bm(bm, (fx, sy, 0.0285), (0.0018, 0.072, 0.0165), mat_idx=0)
    for hy in (-0.016, 0.016):
        _add_cyl_to_bm(bm, (sx, sy + hy, 0.0215), 0.0028, 0.082, axis="X", segments=12, mat_idx=1)
    for dx in (-0.034, 0.034):
        for dy in (-0.032, 0.032):
            _add_cyl_to_bm(bm, (sx + dx, sy + dy, 0.0260), 0.0030, 0.016, axis="Z", segments=10, mat_idx=4)

    ax, ay = -0.055, -0.078
    _add_box_to_bm(bm, (ax, ay, 0.0178), (0.068, 0.056, 0.0032), mat_idx=2, bevel=0.0005)
    _add_box_to_bm(bm, (ax, ay, 0.0161), (0.038, 0.034, 0.0010), mat_idx=3)
    n_fins_sw = 13
    for i in range(n_fins_sw):
        fx = ax - 0.030 + i * (0.060 / (n_fins_sw - 1))
        _add_box_to_bm(bm, (fx, ay, 0.0268), (0.0018, 0.054, 0.0150), mat_idx=2)
    for dx in (-0.029, 0.029):
        for dy in (-0.023, 0.023):
            _add_cyl_to_bm(bm, (ax + dx, ay + dy, 0.0245), 0.0026, 0.014, axis="Z", segments=10, mat_idx=4)

    _finalize_bm_mesh("PA_Heatsinks_Thermal_Mesh", bm, mlist, root)


def build_cooling_fans(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    bm = bmesh.new()
    mlist = [mats["plastic_black"], mats["chassis_steel"], mats["palo_orange"], mats["chassis_dark"]]
    cy = 0.134
    cz = 0.0225
    _add_box_to_bm(bm, (-0.088, cy, 0.0062), (0.214, 0.056, 0.0024), mat_idx=1)

    for fx in (-0.158, -0.088, -0.018):
        _add_box_to_bm(bm, (fx, cy, cz + 0.0165), (0.038, 0.050, 0.0030), mat_idx=0)
        _add_box_to_bm(bm, (fx, cy, cz - 0.0165), (0.038, 0.050, 0.0030), mat_idx=0)
        _add_box_to_bm(bm, (fx - 0.0175, cy, cz), (0.0030, 0.050, 0.036), mat_idx=0)
        _add_box_to_bm(bm, (fx + 0.0175, cy, cz), (0.0030, 0.050, 0.036), mat_idx=0)
        _add_cyl_to_bm(bm, (fx, cy, cz), 0.0085, 0.044, axis="Y", segments=16, mat_idx=3)
        for b in range(7):
            ang = b * (2.0 * math.pi / 7.0)
            bx = fx + math.cos(ang) * 0.0115
            bz = cz + math.sin(ang) * 0.0115
            _add_box_to_bm(bm, (bx, cy - 0.008, bz), (0.0065, 0.010, 0.0024), mat_idx=0)
        for dx in (-0.016, 0.016):
            for dz in (-0.015, 0.015):
                _add_cyl_to_bm(bm, (fx + dx, cy - 0.025, cz + dz), 0.0024, 0.003, axis="Y", segments=8, mat_idx=2)

    _finalize_bm_mesh("PA_Cooling_Fans_3x_Mesh", bm, mlist, root)


def build_psu_unit(
    root: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    cx: float,
    label_name: str,
    led_mat: bpy.types.Material,
    uv_rect: tuple[float, float, float, float],
) -> None:
    bm = bmesh.new()
    mlist = [
        mats["psu_steel"],       # 0
        mats["chassis_dark"],    # 1
        mats["port_void"],       # 2
        mats["psu_latch_green"], # 3
        mats["port_cage"],       # 4
        led_mat,                 # 5
        mats["gold_pins"],       # 6
    ]
    cy = 0.088
    cz = 0.0222
    _add_box_to_bm(bm, (cx, cy, cz), (0.074, 0.184, 0.0365), mat_idx=0, bevel=0.0008)
    _add_box_to_bm(bm, (cx, REAR_Y - 0.001, cz), (0.075, 0.004, 0.0375), mat_idx=1, bevel=0.0005)
    inlet_x = cx - 0.015
    _add_box_to_bm(bm, (inlet_x, REAR_Y + 0.0005, cz - 0.001), (0.026, 0.006, 0.019), mat_idx=2)
    for px, pz in [(-0.0065, -0.003), (0.0065, -0.003), (0.0, 0.004)]:
        _add_box_to_bm(bm, (inlet_x + px, REAR_Y + 0.001, cz + pz), (0.0022, 0.006, 0.0042), mat_idx=4)
    _add_box_to_bm(bm, (inlet_x, REAR_Y + 0.008, cz + 0.011), (0.028, 0.002, 0.002), mat_idx=4)
    _add_box_to_bm(bm, (cx + 0.028, REAR_Y + 0.006, cz), (0.008, 0.014, 0.022), mat_idx=3, bevel=0.0006)
    _add_box_to_bm(bm, (cx + 0.012, REAR_Y + 0.014, cz), (0.003, 0.003, 0.026), mat_idx=4)
    _add_box_to_bm(bm, (cx + 0.012, REAR_Y + 0.007, cz + 0.012), (0.003, 0.014, 0.003), mat_idx=4)
    _add_box_to_bm(bm, (cx + 0.012, REAR_Y + 0.007, cz - 0.012), (0.003, 0.014, 0.003), mat_idx=4)
    _add_cyl_to_bm(bm, (cx + 0.020, REAR_Y + 0.002, cz + 0.013), 0.0020, 0.003, axis="Y", segments=10, mat_idx=5)
    _add_box_to_bm(bm, (cx, cy - 0.094, cz - 0.006), (0.046, 0.008, 0.0025), mat_idx=6)

    _finalize_bm_mesh(f"{label_name}_Mesh", bm, mlist, root)

    add_uv_quad(
        f"{label_name}_TopLabel",
        root,
        center=(cx, cy - 0.005, cz + 0.0184),
        width=0.064,
        height=0.115,
        facing="+Z",
        mat=mats["rear_psu_tex"],
        uv_rect=uv_rect,
    )


def apply_explode_keyframes(roots: dict[str, bpy.types.Object], plugs_root: bpy.types.Object) -> None:
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 60

    def _smooth(obj: bpy.types.Object) -> None:
        if obj.animation_data and obj.animation_data.action:
            for fc in obj.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"
                    kp.handle_left_type = "AUTO_CLAMPED"
                    kp.handle_right_type = "AUTO_CLAMPED"

    for name, obj in roots.items():
        obj.location = (0.0, 0.0, 0.0)
        obj.keyframe_insert(data_path="location", frame=1)
        if name in SERVICE_OFFSETS:
            obj.location = SERVICE_OFFSETS[name]
            obj.keyframe_insert(data_path="location", frame=22)
        obj.location = EXPLODE_OFFSETS[name]
        obj.keyframe_insert(data_path="location", frame=60)
        _smooth(obj)

    # Pluggable modules slide-out animation (local Y inside PA_Front_IO_PortCages):
    # Frame 1: seated snugly inside hollow cavities (0.0)
    # Frame 22: slid halfway out showing gold edge connectors (-0.045)
    # Frame 60: slid cleanly out in front of cages (-0.075)
    plugs_root.location = (0.0, 0.0, 0.0)
    plugs_root.keyframe_insert(data_path="location", frame=1)
    plugs_root.location = (0.0, -0.045, 0.0)
    plugs_root.keyframe_insert(data_path="location", frame=22)
    plugs_root.location = (0.0, -0.075, 0.0)
    plugs_root.keyframe_insert(data_path="location", frame=60)
    _smooth(plugs_root)


def setup_studio_and_camera() -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.denoising_prefilter = "ACCURATE"

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Punchy"
    except Exception:
        pass
    scene.view_settings.exposure = 0.15

    world = bpy.data.worlds.new("PA_Studio_World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.065, 0.072, 0.085, 1.0)
        bg.inputs["Strength"].default_value = 0.85

    def _add_area(name: str, loc: tuple[float, float, float], target: tuple[float, float, float],
                  energy: float, size: float, color: tuple[float, float, float]) -> None:
        ldata = bpy.data.lights.new(name=name, type="AREA")
        ldata.energy = energy
        ldata.size = size
        ldata.color = color
        lobj = bpy.data.objects.new(name, ldata)
        bpy.context.collection.objects.link(lobj)
        lobj.location = loc
        direction = Vector(target) - Vector(loc)
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    _add_area("Key_Light", (-0.65, -0.85, 0.72), (0.0, 0.0, 0.03), energy=68.0, size=0.95, color=(1.0, 0.98, 0.95))
    _add_area("Fill_Light", (0.78, -0.58, 0.45), (0.0, 0.0, 0.03), energy=36.0, size=0.95, color=(0.86, 0.93, 1.0))
    _add_area("Rim_Light", (0.10, 0.88, 0.58), (0.0, 0.0, 0.04), energy=62.0, size=0.90, color=(0.94, 0.97, 1.0))

    if not FOR_GLB_EXPORT:
        floor_z = -0.050 if TARGET_MODE == "exploded" else 0.0
        bm = bmesh.new()
        _add_box_to_bm(bm, (0.0, 0.0, floor_z - 0.005), (4.5, 4.5, 0.010), mat_idx=0)
        floor_mat = make_pbr_mat("Studio_Floor_Mat", (0.045, 0.058, 0.078, 1.0), metallic=0.04, roughness=0.62)
        mesh = bpy.data.meshes.new("Studio_Floor")
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(floor_mat)
        fobj = bpy.data.objects.new("Studio_Floor", mesh)
        bpy.context.collection.objects.link(fobj)

    cam_data = bpy.data.cameras.new("Main_Camera")
    cam_obj = bpy.data.objects.new("Main_Camera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    if TARGET_MODE == "exploded":
        cam_loc = (-0.54, -0.90, 0.44)
        cam_tgt = (0.015, -0.01, 0.052)
        cam_data.lens = 42.0
    elif TARGET_MODE == "chips_closeup":
        cam_loc = (-0.18, -0.22, 0.21)
        cam_tgt = (-0.048, -0.025, 0.042)
        cam_data.lens = 65.0
    else:  # assembled or glb
        cam_loc = (-0.36, -0.74, 0.25)
        cam_tgt = (0.0, -0.01, 0.022)
        cam_data.lens = 46.0

    cam_obj.location = cam_loc
    cam_obj.rotation_euler = (Vector(cam_tgt) - Vector(cam_loc)).to_track_quat("-Z", "Y").to_euler()
    cam_data.clip_start = 0.005
    cam_data.clip_end = 25.0


def build_scene() -> None:
    clear_scene()
    imgs = unpack_textures()
    mats = create_materials(imgs)

    roots = {name: make_root(name) for name in EXPLODE_OFFSETS.keys()}

    build_chassis_base(roots["PA_Chassis_Base_RackEars"], mats)
    build_top_cover(roots["PA_Top_Cover_Lid"], mats)
    build_front_bezel(roots["PA_Front_Bezel_Faceplate"], mats)
    plugs_root = build_front_io_ports(roots["PA_Front_IO_PortCages"], mats)
    build_ssd_carrier(roots["PA_System_SSD_Carrier"], mats)
    build_mainboard_pcb(roots["PA_Mainboard_PCB"], mats)
    build_security_soc(roots["PA_Security_SoC_CPU"], mats)
    build_switch_asic(roots["PA_Switch_Packet_ASIC"], mats)
    build_heatsinks(roots["PA_Heatsinks_Thermal"], mats)
    build_cooling_fans(roots["PA_Cooling_Fans_3x"], mats)
    build_psu_unit(
        roots["PA_PSU1_450W_Right"], mats, cx=0.174, label_name="PA_PSU1_450W",
        led_mat=mats["PA_LED_PSU1_Green"], uv_rect=(1682 / 2048, 34 / 512, 2030 / 2048, 478 / 512),
    )
    build_psu_unit(
        roots["PA_PSU2_450W_Left"], mats, cx=0.092, label_name="PA_PSU2_450W",
        led_mat=mats["PA_LED_PSU2_Green"], uv_rect=(1310 / 2048, 34 / 512, 1658 / 2048, 478 / 512),
    )

    apply_explode_keyframes(roots, plugs_root)
    setup_studio_and_camera()

    scene = bpy.context.scene
    if TARGET_MODE in ("exploded", "chips_closeup") and not FOR_GLB_EXPORT:
        scene.frame_set(60)
    else:
        scene.frame_set(1)
    bpy.context.view_layer.update()


if __name__ == "__main__" or True:
    build_scene()
