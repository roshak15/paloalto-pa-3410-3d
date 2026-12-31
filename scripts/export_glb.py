#!/usr/bin/env python3
"""Colab-side GLB Export + KTX2 UASTC + Meshopt + Khronos gltf_validator for Palo Alto PA-3410.

Appended to build_pa3410_assets.py (with FOR_GLB_EXPORT=True) when running on Google Colab.
Produces:
  - /content/pa3410_build/paloalto_pa3410.glb (and copies to Colab job output if detected)
  - /content/pa3410_build/glb_qa.json
"""

import json
import os
import shutil
import stat
import struct
import subprocess
import tarfile
import time
import urllib.request
from pathlib import Path

import bpy
import bmesh

TOOLS_DIR = Path("/content/tools")
WORK_DIR = Path("/content/pa3410_build")
KTX_FALLBACK_URL = (
    "https://github.com/KhronosGroup/KTX-Software/releases/download/v4.4.0/"
    "KTX-Software-4.4.0-Linux-x86_64.tar.bz2"
)
GLTF_VALIDATOR_URL = (
    "https://github.com/KhronosGroup/glTF-Validator/releases/download/2.0.0-dev.3.10/"
    "gltf_validator-2.0.0-dev.3.10-linux64.tar.xz"
)

EXPECTED_NODES = [
    "PA_Front_Bezel_Faceplate",
    "PA_Front_IO_PortCages",
    "PA_System_SSD_Carrier",
    "PA_Top_Cover_Lid",
    "PA_Heatsinks_Thermal",
    "PA_Switch_Packet_ASIC",
    "PA_Security_SoC_CPU",
    "PA_Mainboard_PCB",
    "PA_Cooling_Fans_3x",
    "PA_PSU1_450W_Right",
    "PA_PSU2_450W_Left",
    "PA_Chassis_Base_RackEars",
]

EXPECTED_LEDS = [
    "PA_LED_Status_Green",
    "PA_LED_Alarm_Red",
    "PA_LED_Service_Blue",
    "PA_LED_RJ45_Link",
    "PA_LED_SFP_10G_Green",
    "PA_LED_SFP28_25G_Teal",
    "PA_LED_PSU1_Green",
    "PA_LED_PSU2_Green",
]


def _run(cmd: list[str], env: dict[str, str] | None = None, timeout: int = 300) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=timeout)
    if proc.returncode != 0:
        tail = "\n".join((proc.stdout + "\n" + proc.stderr).splitlines()[-30:])
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{tail}")
    return proc


def _ensure_ktx() -> tuple[str, dict[str, str]]:
    env = os.environ.copy()
    ktx_root = TOOLS_DIR / "ktx44"
    bins = [p for p in ktx_root.rglob("ktx") if p.is_file() and p.parent.name == "bin"] if ktx_root.exists() else []
    if not bins:
        ktx_root.mkdir(parents=True, exist_ok=True)
        arc = TOOLS_DIR / "ktx_software_44.tar.bz2"
        if not arc.exists():
            urllib.request.urlretrieve(KTX_FALLBACK_URL, str(arc))
        with tarfile.open(arc, "r:bz2") as tf:
            tf.extractall(ktx_root)
        bins = [p for p in ktx_root.rglob("ktx") if p.is_file() and p.parent.name == "bin"]
    if not bins:
        raise RuntimeError("ktx binary not found after extraction")
    bin_dir = bins[0].parent
    for tp in bin_dir.iterdir():
        if tp.is_file():
            tp.chmod(tp.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    lib_dirs = [str(p) for p in bin_dir.parent.glob("lib*") if p.is_dir()]
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
    if lib_dirs:
        env["LD_LIBRARY_PATH"] = f"{':'.join(lib_dirs)}:{env.get('LD_LIBRARY_PATH', '')}"
    return str(bins[0]), env


def _ensure_gltf_transform(env: dict[str, str]) -> str:
    gtf_dir = TOOLS_DIR / "gtf"
    cli = gtf_dir / "node_modules" / ".bin" / "gltf-transform"
    if not cli.exists():
        gtf_dir.mkdir(parents=True, exist_ok=True)
        pkg = gtf_dir / "package.json"
        if not pkg.exists():
            pkg.write_text('{"name":"pa3410-gtf","private":true}\n', encoding="utf-8")
        _run(["npm", "install", "--no-audit", "--no-fund", "--prefix", str(gtf_dir), "@gltf-transform/cli@4"], env=env)
    return str(cli)


def _ensure_gltf_validator() -> str:
    direct = TOOLS_DIR / "gltf_validator"
    if direct.is_file():
        direct.chmod(direct.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return str(direct)
    vdir = TOOLS_DIR / "gltf_validator_bin"
    bins = [p for p in vdir.rglob("gltf_validator") if p.is_file()] if vdir.exists() else []
    if not bins:
        vdir.mkdir(parents=True, exist_ok=True)
        arc = TOOLS_DIR / "gltf_validator.tar.xz"
        if not arc.exists():
            urllib.request.urlretrieve(GLTF_VALIDATOR_URL, str(arc))
        with tarfile.open(arc, "r:xz") as tf:
            tf.extractall(vdir)
        bins = [p for p in vdir.rglob("gltf_validator") if p.is_file()]
    bins[0].chmod(bins[0].stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return str(bins[0])


def _parse_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    magic, _, _ = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise RuntimeError(f"Invalid GLB magic: {magic!r}")
    off, gj, bc = 12, None, b""
    while off + 8 <= len(data):
        clen, ctype = struct.unpack_from("<I4s", data, off)
        off += 8
        chunk = data[off : off + clen]
        off += clen
        if ctype == b"JSON" and gj is None:
            gj = json.loads(chunk.decode("utf-8"))
        elif ctype == b"BIN\x00" and not bc:
            bc = chunk
    return gj or {}, bc


def run_pa3410_glb_export() -> dict:
    t0 = time.time()
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    # Remove non-product objects (lights, cameras, Studio_Floor) before export
    keep = set()
    for obj in bpy.data.objects:
        if obj.name in EXPECTED_NODES:
            keep.add(obj)
            for ch in obj.children_recursive:
                keep.add(ch)
    for obj in list(bpy.data.objects):
        if obj not in keep:
            bpy.data.objects.remove(obj, do_unlink=True)

    # Enforce zero Transmission Weight
    for mat in bpy.data.materials:
        if mat.use_nodes and mat.node_tree:
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf and "Transmission Weight" in bsdf.inputs:
                bsdf.inputs["Transmission Weight"].default_value = 0.0

    # Triangulate any >4-vert ngons & count triangles
    total_tris = 0
    for obj in bpy.data.objects:
        if obj.type == "MESH":
            if any(len(p.vertices) > 4 for p in obj.data.polygons):
                bm = bmesh.new()
                bm.from_mesh(obj.data)
                ngons = [f for f in bm.faces if len(f.verts) > 4]
                if ngons:
                    bmesh.ops.triangulate(bm, faces=ngons)
                    bm.to_mesh(obj.data)
                    obj.data.update()
                bm.free()
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = 60
    scene.frame_set(1)
    bpy.context.view_layer.update()

    raw_glb = WORK_DIR / "raw_pa3410.glb"
    uastc_glb = WORK_DIR / "uastc_pa3410.glb"
    final_glb = WORK_DIR / "paloalto_pa3410.glb"

    bpy.ops.export_scene.gltf(
        filepath=str(raw_glb),
        export_format="GLB",
        export_yup=True,
        export_apply=False,
        export_normals=True,
        export_tangents=True,
        export_animations=True,
        export_animation_mode="SCENE",
        export_frame_range=True,
        export_frame_step=1,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_cameras=False,
        export_lights=False,
        export_draco_mesh_compression_enable=False,
    )

    _, env = _ensure_ktx()
    gtf_bin = _ensure_gltf_transform(env)
    val_bin = _ensure_gltf_validator()

    max_glb_mb = 5.0
    used_rdo = 1.4
    for rdo in (1.4, 2.2, 3.2):
        used_rdo = rdo
        _run(
            [gtf_bin, "uastc", str(raw_glb), str(uastc_glb), "--level", "2", "--rdo", "--rdo-lambda", str(rdo), "--zstd", "18"],
            env=env,
            timeout=360,
        )
        _run([gtf_bin, "meshopt", str(uastc_glb), str(final_glb), "--level", "medium"], env=env, timeout=180)
        if final_glb.stat().st_size / (1024 * 1024) <= (max_glb_mb - 0.2):
            break

    val_proc = subprocess.run([val_bin, "-o", str(final_glb)], capture_output=True, text=True, timeout=120)
    val_json = json.loads(val_proc.stdout) if val_proc.stdout.strip().startswith("{") else {}
    issues = val_json.get("issues", {})

    gltf, _ = _parse_glb(final_glb)
    nodes_present = {n.get("name", "") for n in gltf.get("nodes", [])}
    mats_present = {m.get("name", "") for m in gltf.get("materials", [])}
    ext_used = gltf.get("extensionsUsed", [])

    report = {
        "status": "ok",
        "duration_sec": round(time.time() - t0, 2),
        "glb_path": str(final_glb),
        "glb_mb": round(final_glb.stat().st_size / (1024 * 1024), 3),
        "uastc_rdo_lambda": used_rdo,
        "total_tris": total_tris,
        "missing_nodes": [n for n in EXPECTED_NODES if n not in nodes_present],
        "missing_leds": [m for m in EXPECTED_LEDS if m not in mats_present],
        "extensions_used": ext_used,
        "gltf_validator_errors": int(issues.get("numErrors", -1)),
        "gltf_validator_warnings": int(issues.get("numWarnings", -1)),
    }
    qa_text = json.dumps(report, indent=2) + "\n"
    (WORK_DIR / "glb_qa.json").write_text(qa_text, encoding="utf-8")

    # Copy compressed GLB & QA JSON into Colab job_dir so download_urls serves them
    import sys as _sys
    last_arg = _sys.argv[-1] if len(_sys.argv) > 1 else ""
    job_dir = Path(last_arg) if (last_arg and os.path.isdir(last_arg)) else (
        Path(os.path.dirname(last_arg)) if (last_arg and os.path.dirname(last_arg)) else WORK_DIR
    )
    job_dir.mkdir(parents=True, exist_ok=True)
    if job_dir != WORK_DIR:
        shutil.copy2(final_glb, job_dir / "paloalto_pa3410.glb")
        (job_dir / "glb_qa.json").write_text(qa_text, encoding="utf-8")

    print("PA3410_GLB_QA=" + json.dumps(report))
    return report


if __name__ == "__main__" or True:
    run_pa3410_glb_export()
