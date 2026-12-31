#!/usr/bin/env python3
"""Blender 4.5 LTS procedural 3D hardware builder for Palo Alto Networks PA-3410.

Follows /home/antigravity/paloalto-pa-3410-3d/docs/spec.json as Single Source of Truth:
  - Chassis: 434.9 x 361.4 x 43.2 mm (with rack ears: 482.6 mm wide), bottom at Z=0.0
  - Front: -Y, Rear: +Y, Up: +Z, Left (from front): -X, Right: +X
  - 12 exact GLB root nodes + 8 exact LED materials + Frame 1..60 @ 24fps explode animation
  - Strictly Blender 4.5 Principled BSDF string sockets, zero Transmission Weight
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

# Frame 22 intermediate service pose (top lid lifted, SSD & PSUs partially pulled)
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
    # Structural metals & plastics (authentic PA-3410 dark charcoal matte steel enclosure + silver-white bezel)
    m["chassis_steel"] = make_pbr_mat("PA_Chassis_Steel", (0.11, 0.125, 0.145, 1.0), metallic=0.78, roughness=0.38)
    m["chassis_dark"] = make_pbr_mat("PA_Chassis_DarkSteel", (0.14, 0.16, 0.18, 1.0), metallic=0.75, roughness=0.42)
    m["bezel_silver"] = make_pbr_mat("PA_Bezel_Silver", (0.82, 0.84, 0.87, 1.0), metallic=0.65, roughness=0.28, coat_weight=0.15)
    m["rack_ear"] = make_pbr_mat("PA_RackEar_Steel", (0.66, 0.68, 0.71, 1.0), metallic=0.88, roughness=0.30)
    m["port_cage"] = make_pbr_mat("PA_Port_Cage_Chrome", (0.76, 0.78, 0.80, 1.0), metallic=0.92, roughness=0.22)
    m["port_void"] = make_pbr_mat("PA_Port_Void_Black", (0.02, 0.022, 0.026, 1.0), metallic=0.0, roughness=0.85)
    m["plastic_black"] = make_pbr_mat("PA_Plastic_Black", (0.055, 0.06, 0.068, 1.0), metallic=0.0, roughness=0.45)
    m["rubber_foot"] = make_pbr_mat("PA_Rubber_Foot", (0.03, 0.032, 0.036, 1.0), metallic=0.0, roughness=0.88)
    m["gold_pins"] = make_pbr_mat("PA_Gold_Contacts", (0.88, 0.68, 0.18, 1.0), metallic=0.95, roughness=0.22)
    m["copper"] = make_pbr_mat("PA_Copper_Heatpipe", (0.84, 0.44, 0.26, 1.0), metallic=0.96, roughness=0.24)
    m["brass"] = make_pbr_mat("PA_Brass_GroundStud", (0.82, 0.66, 0.22, 1.0), metallic=0.94, roughness=0.26)
    m["heatsink_alu"] = make_pbr_mat("PA_Heatsink_Aluminum", (0.76, 0.78, 0.81, 1.0), metallic=0.92, roughness=0.26)
    m["heatsink_black"] = make_pbr_mat("PA_Heatsink_BlackAnod", (0.09, 0.10, 0.12, 1.0), metallic=0.84, roughness=0.34)
    m["psu_steel"] = make_pbr_mat("PA_PSU_GalvSteel", (0.62, 0.64, 0.67, 1.0), metallic=0.85, roughness=0.36)
    m["psu_latch_green"] = make_pbr_mat("PA_PSU_Latch_Green", (0.10, 0.64, 0.26, 1.0), metallic=0.0, roughness=0.38)
    m["sfp_bail_blue"] = make_pbr_mat("PA_SFP_Bail_Blue", (0.06, 0.46, 0.88, 1.0), metallic=0.15, roughness=0.35)
    m["sfp28_bail_teal"] = make_pbr_mat("PA_SFP28_Bail_Teal", (0.04, 0.70, 0.76, 1.0), metallic=0.15, roughness=0.35)
    m["palo_orange"] = make_pbr_mat("PA_Orange_Accent", (0.96, 0.28, 0.10, 1.0), metallic=0.05, roughness=0.36)
    m["pcb_base"] = make_pbr_mat("PA_PCB_FR4_Edge", (0.04, 0.20, 0.12, 1.0), metallic=0.08, roughness=0.42)
    m["ic_pkg"] = make_pbr_mat("PA_IC_Epoxy", (0.06, 0.065, 0.075, 1.0), metallic=0.05, roughness=0.38)
    m["ic_ihs"] = make_pbr_mat("PA_IC_Nickel_IHS", (0.72, 0.74, 0.77, 1.0), metallic=0.90, roughness=0.25)
    m["ddr_pcb"] = make_pbr_mat("PA_DDR4_PCB", (0.05, 0.16, 0.10, 1.0), metallic=0.05, roughness=0.44)
    m["thermal_pad"] = make_pbr_mat("PA_Thermal_Pad_Blue", (0.24, 0.56, 0.82, 1.0), metallic=0.0, roughness=0.68)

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
        "PA_PCB_Chips_UV", (1.0, 1.0, 1.0, 1.0), metallic=0.22, roughness=0.34,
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
        "PA_LED_Status_Green", (0.08, 0.92, 0.24, 1.0), roughness=0.18,
        emission_color=(0.10, 0.98, 0.28, 1.0), emission_strength=4.5,
    )
    m["PA_LED_Alarm_Red"] = make_pbr_mat(
        "PA_LED_Alarm_Red", (0.95, 0.10, 0.08, 1.0), roughness=0.18,
        emission_color=(1.0, 0.10, 0.06, 1.0), emission_strength=2.2,
    )
    m["PA_LED_Service_Blue"] = make_pbr_mat(
        "PA_LED_Service_Blue", (0.08, 0.45, 0.98, 1.0), roughness=0.18,
        emission_color=(0.10, 0.50, 1.0, 1.0), emission_strength=3.6,
    )
    m["PA_LED_RJ45_Link"] = make_pbr_mat(
        "PA_LED_RJ45_Link", (0.14, 0.94, 0.26, 1.0), roughness=0.18,
        emission_color=(0.16, 0.98, 0.30, 1.0), emission_strength=4.0,
    )
    m["PA_LED_SFP_10G_Green"] = make_pbr_mat(
        "PA_LED_SFP_10G_Green", (0.08, 0.98, 0.34, 1.0), roughness=0.18,
        emission_color=(0.10, 1.0, 0.38, 1.0), emission_strength=4.2,
    )
    m["PA_LED_SFP28_25G_Teal"] = make_pbr_mat(
        "PA_LED_SFP28_25G_Teal", (0.04, 0.90, 0.96, 1.0), roughness=0.18,
        emission_color=(0.05, 0.95, 1.0, 1.0), emission_strength=4.5,
    )
    m["PA_LED_PSU1_Green"] = make_pbr_mat(
        "PA_LED_PSU1_Green", (0.08, 0.95, 0.28, 1.0), roughness=0.18,
        emission_color=(0.10, 0.98, 0.32, 1.0), emission_strength=4.2,
    )
    m["PA_LED_PSU2_Green"] = make_pbr_mat(
        "PA_LED_PSU2_Green", (0.08, 0.95, 0.28, 1.0), roughness=0.18,
        emission_color=(0.10, 0.98, 0.32, 1.0), emission_strength=4.2,
    )
    return m


# --- Clean BMesh geometry helpers (all quads/tris + valid UVs for MikkTSpace tangents) ---

def _link_obj(obj: bpy.types.Object, parent: bpy.types.Object | None = None) -> bpy.types.Object:
    bpy.context.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


def make_root(name: str) -> bpy.types.Object:
    emp = bpy.data.objects.new(name, None)
    emp.empty_display_type = "PLAIN_AXES"
    emp.empty_display_size = 0.02
    emp.location = (0.0, 0.0, 0.0)
    return _link_obj(emp, None)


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
        cap_tris=True,  # ensures zero >4-vert ngons for MikkTSpace tangents
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=depth,
        matrix=xf,
    )
    verts = ret["verts"]
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = mat_idx


def _finalize_bm_mesh(
    name: str,
    bm: bmesh.types.BMesh,
    materials: list[bpy.types.Material],
    parent: bpy.types.Object,
) -> bpy.types.Object:
    # Ensure UV layer exists with clean box-projected UVs on any face that lacks explicit UVs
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
    # Triangulate any >4-vert ngons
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
    """Create a single-sided UV-mapped quad facing '-Y' (front), '+Y' (rear), or '+Z' (top)."""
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
        # Viewer looking from +Y toward -Y: +X is left, -X is right
        pts = [
            (cx + hw, cy, cz - hh),
            (cx - hw, cy, cz - hh),
            (cx - hw, cy, cz + hh),
            (cx + hw, cy, cz + hh),
        ]
    else:  # "+Z" top-facing: -X left, +X right, -Y bottom (front), +Y top (rear)
        pts = [
            (cx - hw, cy - hh, cz),
            (cx + hw, cy - hh, cz),
            (cx + hw, cy + hh, cz),
            (cx - hw, cy + hh, cz),
        ]
    verts = [bm.verts.new(p) for p in pts]
    face = bm.faces.new(verts)
    uv_layer = bm.loops.layers.uv.verify()
    uvs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    for loop, uv in zip(face.loops, uvs):
        loop[uv_layer].uv = uv
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    return _link_obj(obj, parent)


# --- Component Builders (12 exact root assemblies from docs/spec.json) ---

def build_chassis_base(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    bm = bmesh.new()
    mlist = [mats["chassis_steel"], mats["rack_ear"], mats["rubber_foot"], mats["brass"], mats["chassis_dark"]]

    # Bottom pan (Z = 0.002 to 0.005, rubber feet take Z = 0.0 to 0.002)
    _add_box_to_bm(bm, (0.0, 0.0, 0.0035), (W, D, 0.003), mat_idx=0, bevel=0.0005)
    # Left & Right sidewalls (Z = 0.005 to 0.040)
    wall_t = 0.0024
    _add_box_to_bm(bm, (-W * 0.5 + wall_t * 0.5, 0.003, 0.0225), (wall_t, D - 0.006, 0.035), mat_idx=0)
    _add_box_to_bm(bm, (W * 0.5 - wall_t * 0.5, 0.003, 0.0225), (wall_t, D - 0.006, 0.035), mat_idx=0)
    # Internal PSU bay divider wall (separating fan/PCB zone from PSU bays)
    _add_box_to_bm(bm, (0.048, 0.090, 0.0215), (0.0022, 0.178, 0.034), mat_idx=4)
    # Rear wall (left portion from X=-0.21745 to +0.052; right side is open for PSU2/PSU1 bays)
    rear_w = 0.2695
    rear_cx = -W * 0.5 + rear_w * 0.5
    _add_box_to_bm(bm, (rear_cx, REAR_Y - 0.0015, 0.0225), (rear_w, 0.003, 0.035), mat_idx=0)
    # Rear top bridge strip across PSU bays
    _add_box_to_bm(bm, (0.133, REAR_Y - 0.0015, 0.0392), (0.168, 0.003, 0.0025), mat_idx=0)

    # 19" Rack-Mount Ears (outer span = 0.4826 m -> each ear protrudes 23.85 mm beyond chassis)
    ear_protrude = (W_EARS - W) * 0.5  # 0.02385 m
    for side in (-1.0, 1.0):
        # Side mounting flange bolted to chassis side
        fx = side * (W * 0.5 + 0.0015)
        _add_box_to_bm(bm, (fx, FRONT_Y + 0.026, 0.0216), (0.003, 0.046, 0.039), mat_idx=1, bevel=0.0005)
        # Front 19" rack flange
        ex = side * (W * 0.5 + ear_protrude * 0.5)
        _add_box_to_bm(bm, (ex, FRONT_Y + 0.0035, 0.0216), (ear_protrude, 0.0035, 0.0422), mat_idx=1, bevel=0.0006)
        # Dark oval rack-slot accents (2 per ear)
        for sz in (0.011, 0.032):
            _add_box_to_bm(bm, (ex + side * 0.002, FRONT_Y + 0.0016, sz), (0.010, 0.0012, 0.0065), mat_idx=4)
        # 3 mounting screws on side flange
        for sy in (FRONT_Y + 0.014, FRONT_Y + 0.028, FRONT_Y + 0.042):
            _add_cyl_to_bm(bm, (fx + side * 0.0018, sy, 0.0216), 0.0022, 0.0015, axis="X", segments=10, mat_idx=4)

    # 4x Low-profile rubber feet resting strictly on Z = 0.0 (Z = 0.0 to 0.0022)
    for fx in (-0.185, 0.185):
        for fy in (-0.145, 0.145):
            _add_cyl_to_bm(bm, (fx, fy, 0.0011), 0.010, 0.0022, axis="Z", segments=16, mat_idx=2)

    # Rear single-post brass earth ground stud (X = +0.036, Y = REAR_Y + 0.005, Z = 0.013)
    _add_cyl_to_bm(bm, (0.036, REAR_Y + 0.004, 0.013), 0.0032, 0.009, axis="Y", segments=12, mat_idx=3)
    _add_cyl_to_bm(bm, (0.036, REAR_Y + 0.006, 0.013), 0.0052, 0.003, axis="Y", segments=6, mat_idx=3)

    _finalize_bm_mesh("PA_Chassis_Base_Mesh", bm, mlist, root)

    # Rear panel UV decal (exhaust honeycomb + ASSEMBLY/SERIAL/CLAIM KEY + ground icon)
    # Covers X = -0.212 to +0.046 (width 0.258m), Z = 0.006 to 0.039 (height 0.033m)
    # In rear_psu_albedo.png, left/rear panel occupies u in [0.0, 0.62], v in [0.0, 1.0]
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
    # Main brushed steel top lid (Z = 0.0402 to 0.0432 -> exact top at 43.2 mm!)
    _add_box_to_bm(bm, (0.0, 0.003, 0.0417), (W, D - 0.006, 0.0030), mat_idx=0, bevel=0.0007)
    # Folded side lips
    for side in (-1.0, 1.0):
        _add_box_to_bm(bm, (side * (W * 0.5 - 0.0012), 0.003, 0.0385), (0.0024, D - 0.008, 0.005), mat_idx=0)
    # Subtle embossed longitudinal stiffening channels
    for rx in (-0.12, 0.0, 0.12):
        _add_box_to_bm(bm, (rx, 0.010, 0.0430), (0.036, 0.240, 0.0006), mat_idx=0)
    # Countersunk top Torx screws (6x)
    for sx in (-0.195, 0.0, 0.195):
        for sy in (-0.145, 0.155):
            _add_cyl_to_bm(bm, (sx, sy, 0.0431), 0.0026, 0.0008, axis="Z", segments=10, mat_idx=1)
    _finalize_bm_mesh("PA_Top_Cover_Mesh", bm, mlist, root)


def build_front_bezel(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    bm = bmesh.new()
    mlist = [mats["bezel_silver"], mats["palo_orange"], mats["chassis_dark"]]
    # Main silver-white brushed aluminum faceplate backing (Y = -0.1807 to -0.1747, Z = 0.002 to 0.0432)
    _add_box_to_bm(bm, (0.0, FRONT_Y + 0.0032, 0.0226), (W, 0.0058, 0.0412), mat_idx=0, bevel=0.0010)
    # Subtle signature Palo Alto orange accent bar on far-left edge
    _add_box_to_bm(bm, (-W * 0.5 + 0.0018, FRONT_Y + 0.0012, 0.0226), (0.0032, 0.0032, 0.038), mat_idx=1)
    _finalize_bm_mesh("PA_Front_Bezel_Body", bm, mlist, root)

    # Full-width high-contrast UV faceplate graphic at Y = FRONT_Y + 0.0001
    add_uv_quad(
        "PA_Front_Bezel_Graphic",
        root,
        center=(0.0, FRONT_Y + 0.0001, 0.0226),
        width=W - 0.002,
        height=0.0402,
        facing="-Y",
        mat=mats["front_bezel_tex"],
        uv_rect=(0.0, 0.0, 1.0, 1.0),
    )

    # 8x Status LED light-pipes embedded in bezel LED window (X = +0.145 to +0.168)
    led_specs = [
        ("PA_LED_SVC", 0.146, 0.034, mats["PA_LED_Service_Blue"]),
        ("PA_LED_PWR", 0.146, 0.0265, mats["PA_LED_Status_Green"]),
        ("PA_LED_STAT", 0.146, 0.019, mats["PA_LED_Status_Green"]),
        ("PA_LED_HA", 0.146, 0.0115, mats["PA_LED_Status_Green"]),
        ("PA_LED_TEMP", 0.160, 0.034, mats["PA_LED_Status_Green"]),
        ("PA_LED_ALM", 0.160, 0.0265, mats["PA_LED_Alarm_Red"]),
        ("PA_LED_FAN", 0.160, 0.019, mats["PA_LED_Status_Green"]),
        ("PA_LED_PS12", 0.160, 0.0115, mats["PA_LED_PSU1_Green"]),
    ]
    for lname, lx, lz, lmat in led_specs:
        lbm = bmesh.new()
        _add_cyl_to_bm(lbm, (lx, FRONT_Y - 0.0006, lz), 0.0016, 0.0026, axis="Y", segments=10, mat_idx=0)
        _finalize_bm_mesh(lname, lbm, [lmat], root)


def build_front_io_ports(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    """Detailed front I/O cages:
    - Ports 1-12: 12x RJ-45 (2x4 + 2x2) with Port 1 yellow ZTP WAN PORT cap
    - Ports 13-22: 10x SFP+ (2x5) with 2 inserted optical transceivers
    - Ports 23-26: 4x SFP28 25G (2x2) with 1 inserted 25G transceiver
    - HSCI 10G SFP+, HA1-A/B, MGT/CONSOLE, USB-A, Micro-USB
    """
    bm = bmesh.new()
    mlist = [
        mats["port_cage"],       # 0
        mats["port_void"],       # 1
        mats["gold_pins"],       # 2
        mats["plastic_black"],   # 3
        mats["sfp_bail_blue"],   # 4
        mats["sfp28_bail_teal"], # 5
        mats["PA_LED_RJ45_Link"],       # 6
        mats["PA_LED_SFP_10G_Green"],   # 7
        mats["PA_LED_SFP28_25G_Teal"],  # 8
    ]

    cage_y = FRONT_Y + 0.024
    face_y = FRONT_Y - 0.0008
    z_top = 0.0282
    z_bot = 0.0152

    def _add_rj45_stack(cx: float, has_ztp_top: bool = False, link_led: bool = True) -> None:
        # Outer shielded metal cage
        _add_box_to_bm(bm, (cx, cage_y, 0.0217), (0.0142, 0.046, 0.0265), mat_idx=0, bevel=0.0004)
        for row_idx, cz in enumerate((z_top, z_bot)):
            if has_ztp_top and row_idx == 0:
                continue  # Yellow ZTP cap covers Port 1
            # Recessed RJ-45 cavity
            _add_box_to_bm(bm, (cx, face_y + 0.003, cz), (0.0114, 0.008, 0.0094), mat_idx=1)
            # Latch notch
            _add_box_to_bm(bm, (cx, face_y + 0.003, cz + 0.0052), (0.0052, 0.007, 0.0022), mat_idx=1)
            # Gold contact pins bar
            _add_box_to_bm(bm, (cx, face_y + 0.0055, cz - 0.0032), (0.0086, 0.003, 0.0012), mat_idx=2)
            # Tiny link/activity LEDs on corners
            if link_led:
                _add_box_to_bm(bm, (cx - 0.0048, face_y - 0.0002, cz + 0.0050), (0.0018, 0.0014, 0.0014), mat_idx=6)

    # Ports 1-8 (2x4 block)
    for idx, cx in enumerate((-0.1465, -0.1310, -0.1155, -0.1000)):
        _add_rj45_stack(cx, has_ztp_top=(idx == 0), link_led=True)
    # Ports 9-12 (2x2 block)
    for cx in (-0.0785, -0.0630):
        _add_rj45_stack(cx, has_ztp_top=False, link_led=True)

    # Port 1 bright yellow ZTP WAN PORT cap (separate UV-mapped mesh for crisp text)
    zbm = bmesh.new()
    _add_box_to_bm(zbm, (-0.1465, face_y - 0.0015, z_top), (0.0124, 0.0065, 0.0104), mat_idx=0, bevel=0.0006)
    _finalize_bm_mesh("PA_Port1_ZTP_Cap_Body", zbm, [mats["ztp_cap_tex"]], root)
    add_uv_quad(
        "PA_Port1_ZTP_Cap_Label",
        root,
        center=(-0.1465, face_y - 0.0049, z_top),
        width=0.0114,
        height=0.0094,
        facing="-Y",
        mat=mats["ztp_cap_tex"],
        uv_rect=(0.0, 0.0, 1.0, 1.0),
    )

    def _add_sfp_stack(cx: float, is_25g: bool, insert_top: bool = False) -> None:
        _add_box_to_bm(bm, (cx, cage_y + 0.004, 0.0217), (0.0138, 0.052, 0.0255), mat_idx=0, bevel=0.0004)
        led_mat = 8 if is_25g else 7
        for row_idx, cz in enumerate((z_top, z_bot)):
            if insert_top and row_idx == 0:
                # Inserted optical transceiver protruding 12 mm out front
                _add_box_to_bm(bm, (cx, face_y - 0.006, cz), (0.0132, 0.018, 0.0086), mat_idx=0, bevel=0.0004)
                # Dual LC optical bores
                _add_box_to_bm(bm, (cx - 0.0030, face_y - 0.0145, cz), (0.0038, 0.003, 0.0044), mat_idx=1)
                _add_box_to_bm(bm, (cx + 0.0030, face_y - 0.0145, cz), (0.0038, 0.003, 0.0044), mat_idx=1)
                # Colored bail pull-tab latch
                bail_mat = 5 if is_25g else 4
                _add_box_to_bm(bm, (cx, face_y - 0.0156, cz - 0.0036), (0.0124, 0.0022, 0.0024), mat_idx=bail_mat)
            else:
                _add_box_to_bm(bm, (cx, face_y + 0.003, cz), (0.0120, 0.008, 0.0086), mat_idx=1)
            # SFP status LED
            _add_box_to_bm(bm, (cx + 0.0046, face_y - 0.0003, cz + 0.0048), (0.0018, 0.0014, 0.0014), mat_idx=led_mat)

    # Ports 13-22: 10x SFP+ (2x5) with 2 inserted optical transceivers (ports 13 & 15)
    for idx, cx in enumerate((-0.0420, -0.0275, -0.0130, 0.0015, 0.0160)):
        _add_sfp_stack(cx, is_25g=False, insert_top=(idx in (0, 1)))

    # Ports 23-26: 4x SFP28 25G (2x2) with 1 inserted 25G transceiver (port 23)
    for idx, cx in enumerate((0.0355, 0.0500)):
        _add_sfp_stack(cx, is_25g=True, insert_top=(idx == 0))

    # HSCI 1x 10G SFP+ (X = +0.0685)
    _add_box_to_bm(bm, (0.0685, cage_y + 0.004, 0.0217), (0.0142, 0.052, 0.0130), mat_idx=0, bevel=0.0004)
    _add_box_to_bm(bm, (0.0685, face_y + 0.003, 0.0217), (0.0122, 0.008, 0.0088), mat_idx=1)
    _add_box_to_bm(bm, (0.0732, face_y - 0.0003, 0.0272), (0.0018, 0.0014, 0.0014), mat_idx=7)

    # HA1-A / HA1-B stacked RJ-45 (X = +0.0885)
    _add_rj45_stack(0.0885, has_ztp_top=False, link_led=True)
    # MGT / CONSOLE stacked RJ-45 (X = +0.1085)
    _add_rj45_stack(0.1085, has_ztp_top=False, link_led=True)

    # USB-A (top) & Micro-USB (bottom) at X = +0.1280
    _add_box_to_bm(bm, (0.1280, cage_y - 0.006, 0.0282), (0.0135, 0.028, 0.0066), mat_idx=0)
    _add_box_to_bm(bm, (0.1280, face_y + 0.002, 0.0282), (0.0115, 0.006, 0.0048), mat_idx=1)
    _add_box_to_bm(bm, (0.1280, face_y + 0.0015, 0.0290), (0.0102, 0.005, 0.0018), mat_idx=4)  # USB 3 blue tongue
    _add_box_to_bm(bm, (0.1280, cage_y - 0.010, 0.0155), (0.0085, 0.018, 0.0040), mat_idx=0)
    _add_box_to_bm(bm, (0.1280, face_y + 0.001, 0.0155), (0.0068, 0.004, 0.0024), mat_idx=1)

    _finalize_bm_mesh("PA_Front_IO_Cages_Mesh", bm, mlist, root)


def build_ssd_carrier(root: bpy.types.Object, mats: dict[str, bpy.types.Material]) -> None:
    """Front-serviceable 480 GB Enterprise SSD Carrier (center ~ [0.194, -0.134, 0.0216])."""
    bm = bmesh.new()
    mlist = [mats["bezel_silver"], mats["chassis_dark"], mats["chassis_steel"], mats["palo_orange"]]
    # Front cover door with knurled thumbscrew & pull tab
    _add_box_to_bm(bm, (0.194, FRONT_Y - 0.0012, 0.0226), (0.039, 0.004, 0.035), mat_idx=0, bevel=0.0006)
    _add_cyl_to_bm(bm, (0.207, FRONT_Y - 0.0048, 0.0115), 0.0038, 0.005, axis="Y", segments=14, mat_idx=2)
    _add_box_to_bm(bm, (0.184, FRONT_Y - 0.0042, 0.0226), (0.0035, 0.0035, 0.018), mat_idx=3)  # orange release grip
    # Metal SSD sled frame + 2.5" / M.2 carrier body extending inside
    _add_box_to_bm(bm, (0.194, -0.132, 0.0216), (0.036, 0.088, 0.012), mat_idx=1, bevel=0.0006)
    _add_box_to_bm(bm, (0.194, -0.132, 0.0142), (0.039, 0.090, 0.0025), mat_idx=2)
    _finalize_bm_mesh("PA_System_SSD_Carrier_Mesh", bm, mlist, root)

    # Top 480GB Enterprise SSD label UV island (x: 1638..2008, y: 40..655 on 2048x2048)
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
    """Enterprise FR-4 Mainboard PCB (center [-0.012, -0.008, 0.0085], size [0.404, 0.290, 0.004])."""
    bm = bmesh.new()
    mlist = [mats["pcb_base"], mats["ic_pkg"], mats["heatsink_alu"], mats["chassis_dark"], mats["gold_pins"]]
    # Main PCB slab (Z = 0.0065 to 0.0095)
    _add_box_to_bm(bm, (-0.012, -0.008, 0.0080), (0.404, 0.288, 0.0030), mat_idx=0, bevel=0.0004)

    # VRM power choke inductors & solid polymer capacitors along SoC & Switch rails
    for i in range(8):
        cx = -0.145 + i * 0.015
        _add_box_to_bm(bm, (cx, 0.078, 0.0122), (0.009, 0.009, 0.0055), mat_idx=3, bevel=0.0004)
        _add_cyl_to_bm(bm, (cx, 0.092, 0.0130), 0.0038, 0.0070, axis="Z", segments=12, mat_idx=2)

    # Secondary VRM rail near Switch ASIC
    for i in range(6):
        cx = -0.130 + i * 0.016
        _add_box_to_bm(bm, (cx, -0.122, 0.0120), (0.0085, 0.0085, 0.0050), mat_idx=3)
        _add_cyl_to_bm(bm, (cx + 0.004, -0.134, 0.0126), 0.0034, 0.0062, axis="Z", segments=10, mat_idx=2)

    # CMOS CR2032 coin-cell battery holder
    _add_cyl_to_bm(bm, (0.095, -0.055, 0.0118), 0.0105, 0.0045, axis="Z", segments=20, mat_idx=2)
    # Power distribution backplane edge connector for PS1/PS2
    _add_box_to_bm(bm, (0.132, 0.012, 0.0145), (0.115, 0.016, 0.010), mat_idx=3)
    _add_box_to_bm(bm, (0.132, 0.020, 0.0145), (0.105, 0.002, 0.006), mat_idx=4)
    # Auxiliary BMC / management controller & flash ICs
    for ix, iy, sx, sy in [(0.075, -0.095, 0.024, 0.024), (0.125, -0.092, 0.018, 0.018), (0.055, 0.068, 0.020, 0.020)]:
        _add_box_to_bm(bm, (ix, iy, 0.0112), (sx, sy, 0.0034), mat_idx=1, bevel=0.0003)

    _finalize_bm_mesh("PA_Mainboard_PCB_Mesh", bm, mlist, root)

    # High-res FR-4 copper/ENIG trace top surface (v in [0.0, 0.65] -> y = 716..2048)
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
    """PAN-SP3-3410 12-Core NGFW SoC + 4x DDR4 modules + TPM 2.0 (center [-0.045, 0.022, 0.015])."""
    bm = bmesh.new()
    mlist = [mats["pcb_base"], mats["ic_ihs"], mats["ddr_pcb"], mats["ic_pkg"], mats["gold_pins"], mats["chassis_dark"]]
    cx, cy = -0.045, 0.022

    # BGA green/teal package substrate
    _add_box_to_bm(bm, (cx, cy, 0.0114), (0.062, 0.056, 0.0030), mat_idx=0, bevel=0.0004)
    # Nickel-plated IHS heatspreader
    _add_box_to_bm(bm, (cx, cy, 0.0148), (0.054, 0.048, 0.0040), mat_idx=1, bevel=0.0008)

    # 4x DDR4 DIMM modules flanking the SoC (2 on left, 2 on right)
    for dx in (-0.056, -0.046, 0.046, 0.056):
        # DIMM socket slot
        _add_box_to_bm(bm, (cx + dx, cy, 0.0125), (0.0055, 0.088, 0.0055), mat_idx=5)
        # DDR4 PCB stick
        _add_box_to_bm(bm, (cx + dx, cy, 0.0175), (0.0022, 0.084, 0.0095), mat_idx=2)
        # DRAM packages on stick
        for ky in (-0.030, -0.015, 0.0, 0.015, 0.030):
            _add_box_to_bm(bm, (cx + dx, cy + ky, 0.0175), (0.0036, 0.011, 0.0072), mat_idx=3)

    # Dedicated TPM 2.0 Security Module + Crypto Co-processor
    _add_box_to_bm(bm, (cx + 0.072, cy - 0.028, 0.0118), (0.014, 0.014, 0.0034), mat_idx=3, bevel=0.0003)
    _add_box_to_bm(bm, (cx + 0.072, cy + 0.022, 0.0118), (0.018, 0.018, 0.0036), mat_idx=3, bevel=0.0003)

    _finalize_bm_mesh("PA_Security_SoC_Mesh", bm, mlist, root)

    # Crisp laser-etched IHS top decal: PAN-SP3-3410 12-CORE NGFW SoC
    # UV island: x = 40..980, y = 40..655 on 2048x2048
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
    """PAN-SW26X 25G/10G Switch Packet ASIC + Multi-Gig PHY bank (center [-0.055, -0.078, 0.0145])."""
    bm = bmesh.new()
    mlist = [mats["pcb_base"], mats["ic_pkg"], mats["ic_ihs"], mats["gold_pins"]]
    cx, cy = -0.055, -0.078

    # Switch ASIC BGA substrate + dark anodized IHS lid
    _add_box_to_bm(bm, (cx, cy, 0.0112), (0.048, 0.044, 0.0028), mat_idx=0, bevel=0.0004)
    _add_box_to_bm(bm, (cx, cy, 0.0142), (0.042, 0.038, 0.0036), mat_idx=1, bevel=0.0007)

    # 3x Quad Multi-Gig 10GBASE-T PHY chips arrayed in front of Switch ASIC
    for px in (-0.115, -0.085, -0.055):
        _add_box_to_bm(bm, (px, cy - 0.034, 0.0116), (0.019, 0.019, 0.0034), mat_idx=1, bevel=0.0003)
    # 2x 25G SerDes Retimer ICs toward SFP28 ports
    for px in (0.005, 0.028):
        _add_box_to_bm(bm, (px, cy - 0.026, 0.0115), (0.014, 0.014, 0.0032), mat_idx=1, bevel=0.0003)

    _finalize_bm_mesh("PA_Switch_ASIC_Mesh", bm, mlist, root)

    # Crisp laser-etched IHS top decal: PAN-SW26X 25G/10G SWITCH ASIC
    # UV island: x = 1024..1596, y = 40..655 on 2048x2048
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
    """Two detailed low-profile 1U heatsinks (lift +92 mm in exploded view to reveal BOTH chips)."""
    bm = bmesh.new()
    mlist = [mats["heatsink_alu"], mats["copper"], mats["heatsink_black"], mats["thermal_pad"], mats["chassis_dark"]]

    # 1) Primary Security SoC Heatsink (silver aluminum skived fins + twin copper heatpipes)
    sx, sy = -0.045, 0.022
    _add_box_to_bm(bm, (sx, sy, 0.0185), (0.078, 0.074, 0.0036), mat_idx=0, bevel=0.0005)  # baseplate
    _add_box_to_bm(bm, (sx, sy, 0.0166), (0.050, 0.044, 0.0010), mat_idx=3)  # blue thermal pad underside
    # 15 skived fins aligned front-to-back (along Y) for front-to-back airflow
    n_fins_soc = 15
    for i in range(n_fins_soc):
        fx = sx - 0.035 + i * (0.070 / (n_fins_soc - 1))
        _add_box_to_bm(bm, (fx, sy, 0.0285), (0.0018, 0.072, 0.0165), mat_idx=0)
    # Twin copper heatpipes
    for hy in (-0.016, 0.016):
        _add_cyl_to_bm(bm, (sx, sy + hy, 0.0215), 0.0028, 0.082, axis="X", segments=12, mat_idx=1)
    # 4 spring-loaded retention screws
    for dx in (-0.034, 0.034):
        for dy in (-0.032, 0.032):
            _add_cyl_to_bm(bm, (sx + dx, sy + dy, 0.0260), 0.0030, 0.016, axis="Z", segments=10, mat_idx=4)

    # 2) Switch Packet ASIC Heatsink (black anodized extruded fins)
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
    """3x 40mm high-static-pressure PWM fans in rear steel carrier (center [-0.088, 0.134, 0.022])."""
    bm = bmesh.new()
    mlist = [mats["plastic_black"], mats["chassis_steel"], mats["palo_orange"], mats["chassis_dark"]]
    cy = 0.134
    cz = 0.0225
    # Galvanized fan tray bracket
    _add_box_to_bm(bm, (-0.088, cy, 0.0062), (0.214, 0.056, 0.0024), mat_idx=1)

    for fx in (-0.158, -0.088, -0.018):
        # 40x52x36mm fan shroud (4 walls forming a hollow tunnel)
        _add_box_to_bm(bm, (fx, cy, cz + 0.0165), (0.038, 0.050, 0.0030), mat_idx=0)
        _add_box_to_bm(bm, (fx, cy, cz - 0.0165), (0.038, 0.050, 0.0030), mat_idx=0)
        _add_box_to_bm(bm, (fx - 0.0175, cy, cz), (0.0030, 0.050, 0.036), mat_idx=0)
        _add_box_to_bm(bm, (fx + 0.0175, cy, cz), (0.0030, 0.050, 0.036), mat_idx=0)
        # Central motor hub
        _add_cyl_to_bm(bm, (fx, cy, cz), 0.0085, 0.044, axis="Y", segments=16, mat_idx=3)
        # 7 angled impeller blades
        for b in range(7):
            ang = b * (2.0 * math.pi / 7.0)
            bx = fx + math.cos(ang) * 0.0115
            bz = cz + math.sin(ang) * 0.0115
            _add_box_to_bm(bm, (bx, cy - 0.008, bz), (0.0065, 0.010, 0.0024), mat_idx=0)
        # Orange anti-vibration corner grommets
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
    """Hot-swap 450W AC 80+ Platinum PSU (76 x 185 x 39 mm)."""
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
    # Main galvanized enclosure
    _add_box_to_bm(bm, (cx, cy, cz), (0.074, 0.184, 0.0365), mat_idx=0, bevel=0.0008)
    # Dark rear faceplate
    _add_box_to_bm(bm, (cx, REAR_Y - 0.001, cz), (0.075, 0.004, 0.0375), mat_idx=1, bevel=0.0005)
    # IEC C14 AC inlet recess + 3 brass/chrome prongs
    inlet_x = cx - 0.015
    _add_box_to_bm(bm, (inlet_x, REAR_Y + 0.0005, cz - 0.001), (0.026, 0.006, 0.019), mat_idx=2)
    for px, pz in [(-0.0065, -0.003), (0.0065, -0.003), (0.0, 0.004)]:
        _add_box_to_bm(bm, (inlet_x + px, REAR_Y + 0.001, cz + pz), (0.0022, 0.006, 0.0042), mat_idx=4)
    # Wire cord retainer clip around C14 inlet
    _add_box_to_bm(bm, (inlet_x, REAR_Y + 0.008, cz + 0.011), (0.028, 0.002, 0.002), mat_idx=4)
    # Green hot-swap release latch on side
    _add_box_to_bm(bm, (cx + 0.028, REAR_Y + 0.006, cz), (0.008, 0.014, 0.022), mat_idx=3, bevel=0.0006)
    # Metal D-ring extraction handle
    _add_box_to_bm(bm, (cx + 0.012, REAR_Y + 0.014, cz), (0.003, 0.003, 0.026), mat_idx=4)
    _add_box_to_bm(bm, (cx + 0.012, REAR_Y + 0.007, cz + 0.012), (0.003, 0.014, 0.003), mat_idx=4)
    _add_box_to_bm(bm, (cx + 0.012, REAR_Y + 0.007, cz - 0.012), (0.003, 0.014, 0.003), mat_idx=4)
    # PSU Status LED
    _add_cyl_to_bm(bm, (cx + 0.020, REAR_Y + 0.002, cz + 0.013), 0.0020, 0.003, axis="Y", segments=10, mat_idx=5)
    # Internal gold backplane card-edge finger
    _add_box_to_bm(bm, (cx, cy - 0.094, cz - 0.006), (0.046, 0.008, 0.0025), mat_idx=6)

    _finalize_bm_mesh(f"{label_name}_Mesh", bm, mlist, root)

    # Top PSU spec label ("PS1 / PS2 450W AC 80+ PLATINUM") from rear_psu_albedo.png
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


def apply_explode_keyframes(roots: dict[str, bpy.types.Object]) -> None:
    scene = bpy.context.scene
    scene.render.fps = 24
    scene.frame_start = 1
    scene.frame_end = 60

    for name, obj in roots.items():
        # Frame 1: Assembled resting pose (0, 0, 0)
        obj.location = (0.0, 0.0, 0.0)
        obj.keyframe_insert(data_path="location", frame=1)

        # Frame 22: Service pose
        if name in SERVICE_OFFSETS:
            obj.location = SERVICE_OFFSETS[name]
            obj.keyframe_insert(data_path="location", frame=22)

        # Frame 60: Full exploded pose
        obj.location = EXPLODE_OFFSETS[name]
        obj.keyframe_insert(data_path="location", frame=60)

        if obj.animation_data and obj.animation_data.action:
            for fc in obj.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"
                    kp.handle_left_type = "AUTO_CLAMPED"
                    kp.handle_right_type = "AUTO_CLAMPED"


def setup_studio_and_camera() -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.denoising_prefilter = "ACCURATE"

    # AgX Punchy color management
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Punchy"
    except Exception:
        pass
    scene.view_settings.exposure = 0.15

    # Clean dark-neutral studio world
    world = bpy.data.worlds.new("PA_Studio_World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.065, 0.072, 0.085, 1.0)
        bg.inputs["Strength"].default_value = 0.85

    # 3-point studio area lights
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

    # Studio floor (strictly excluded when FOR_GLB_EXPORT=True; 4.5x4.5m seamless dark matte slate)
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

    # Camera tailored to TARGET_MODE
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
        cam_loc = (-0.36, -0.74, 0.26)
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

    # Create all 12 exact GLB root nodes
    roots = {name: make_root(name) for name in EXPLODE_OFFSETS.keys()}

    build_chassis_base(roots["PA_Chassis_Base_RackEars"], mats)
    build_top_cover(roots["PA_Top_Cover_Lid"], mats)
    build_front_bezel(roots["PA_Front_Bezel_Faceplate"], mats)
    build_front_io_ports(roots["PA_Front_IO_PortCages"], mats)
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

    apply_explode_keyframes(roots)
    setup_studio_and_camera()

    # Set active frame for rendering
    scene = bpy.context.scene
    if TARGET_MODE in ("exploded", "chips_closeup") and not FOR_GLB_EXPORT:
        scene.frame_set(60)
    else:
        scene.frame_set(1)
    bpy.context.view_layer.update()


if __name__ == "__main__" or True:
    build_scene()
