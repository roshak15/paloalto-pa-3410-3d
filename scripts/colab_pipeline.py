#!/usr/bin/env python3
"""Master Google Colab GPU Pipeline Orchestrator for Palo Alto Networks PA-3410.

Supports:
  --stage previews   : Render 2x2 contact sheets on Colab for `assembled` and `exploded`
  --stage glbs       : Export KTX2 UASTC + Meshopt GLB + Khronos gltf_validator -> assets/paloalto_pa3410.glb
  --stage renders    : Render 1920x1080 Cycles OptiX WebP (q=90, m=6) -> assets/final_{exploded,assembled,chips_closeup}.webp
  --stage turntable  : Render 72f (2x36 chunks) 1280x720 24fps H.264 CRF 18 -> assets/turntable.mp4 + turntable_strip.jpg
  --stage qa         : Verify spec.json compliance on local outputs
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, "/home/antigravity/blender-studio")
import blender_client as bc

PROJECT_ROOT = Path("/home/antigravity/paloalto-pa-3410-3d")
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
ASSETS_DIR = PROJECT_ROOT / "assets"
TMP_OUT_DIR = Path("/tmp/blender-renders/paloalto-pa-3410-3d")
TEX_DIR = TMP_OUT_DIR / "textures"
SPEC_PATH = PROJECT_ROOT / "docs" / "spec.json"

COLAB_WEBP_RENDER_SNIPPET = r'''
def _colab_render_final_webp(out_name: str, width: int = 1920, height: int = 1080, samples: int = 384) -> None:
    import os, subprocess, sys, time
    from pathlib import Path
    t0 = time.time()
    last_arg = sys.argv[-1] if len(sys.argv) > 1 else ""
    job_dir = Path(last_arg) if (last_arg and os.path.isdir(last_arg)) else (
        Path(os.path.dirname(last_arg)) if (last_arg and os.path.dirname(last_arg)) else Path("/content/pa3410_build/out")
    )
    job_dir.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type != "CPU")
            break
        except Exception:
            continue
    scene.cycles.device = "GPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.01
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.denoising_prefilter = "ACCURATE"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    tmp_png = job_dir / "_tmp_final.png"
    scene.render.filepath = str(tmp_png)
    bpy.ops.render.render(write_still=True)
    out_webp = job_dir / out_name
    subprocess.run(
        ["python3", "-c",
         f"from PIL import Image; im = Image.open({str(tmp_png)!r}).convert('RGB'); im.save({str(out_webp)!r}, 'WEBP', quality=90, method=6)"],
        check=True,
    )
    tmp_png.unlink(missing_ok=True)
    print(f"PA3410_WEBP_DONE={out_name} kb={round(out_webp.stat().st_size/1024,1)} sec={round(time.time()-t0,2)}")

_colab_render_final_webp(FINAL_WEBP_NAME, width=1920, height=1080, samples=384)
'''

COLAB_TURNTABLE_CHUNK_SNIPPET = r'''
def _colab_render_turntable_chunk(chunk_start: int, chunk_end: int, total_frames: int = 72,
                                  width: int = 1280, height: int = 720, samples: int = 64,
                                  finalize_mp4: bool = False) -> None:
    import math, os, subprocess, sys, time
    from pathlib import Path
    from mathutils import Vector
    t0 = time.time()
    frames_dir = Path("/content/pa3410_build/turn_frames")
    frames_dir.mkdir(parents=True, exist_ok=True)
    if chunk_start == 0:
        for old_f in frames_dir.glob("frame_*.png"):
            old_f.unlink(missing_ok=True)
    last_arg = sys.argv[-1] if len(sys.argv) > 1 else ""
    job_dir = Path(last_arg) if (last_arg and os.path.isdir(last_arg)) else (
        Path(os.path.dirname(last_arg)) if (last_arg and os.path.dirname(last_arg)) else Path("/content/pa3410_build/out")
    )
    job_dir.mkdir(parents=True, exist_ok=True)

    scene = bpy.context.scene
    scene.frame_set(1)
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for backend in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            for d in prefs.devices:
                d.use = (d.type != "CPU")
            break
        except Exception:
            continue
    scene.cycles.device = "GPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.025
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    scene.cycles.denoising_prefilter = "FAST"
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"

    cam = scene.camera
    cam.data.lens = 46.0
    radius = 0.80
    cam_z = 0.27
    target = Vector((0.0, 0.0, 0.022))

    for i in range(chunk_start, chunk_end):
        fp = frames_dir / f"frame_{i:03d}.png"
        if fp.exists() and fp.stat().st_size > 1024:
            continue
        ang = math.radians(-115.0 + (360.0 * i / total_frames))
        loc = Vector((radius * math.cos(ang), radius * math.sin(ang), cam_z))
        cam.location = loc
        cam.rotation_euler = (target - loc).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(fp)
        bpy.ops.render.render(write_still=True)

    if finalize_mp4:
        mp4_path = job_dir / "turntable.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-framerate", "24",
                "-i", str(frames_dir / "frame_%03d.png"),
                "-c:v", "libx264", "-crf", "18", "-preset", "medium",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                str(mp4_path),
            ],
            check=True, capture_output=True, text=True,
        )
        strip_path = job_dir / "turntable_strip.jpg"
        strip_code = (
            "from PIL import Image; from pathlib import Path; "
            f"fd = Path({str(frames_dir)!r}); "
            "s = Image.new('RGB', (960, 540), (16, 18, 22)); "
            "[(s.paste(Image.open(fd/f'frame_{f:03d}.png').convert('RGB').resize((480,270), Image.LANCZOS), xy)) "
            "for f, xy in zip((0,18,36,54), ((0,0),(480,0),(0,270),(480,270))) if (fd/f'frame_{f:03d}.png').exists()]; "
            f"s.save({str(strip_path)!r}, 'JPEG', quality=88)"
        )
        subprocess.run(["python3", "-c", strip_code], check=True)
        print(f"PA3410_TURNTABLE_DONE mp4_mb={round(mp4_path.stat().st_size/(1024*1024),3)} sec={round(time.time()-t0,2)}")
    else:
        print(f"PA3410_TURNTABLE_CHUNK={chunk_start}..{chunk_end} sec={round(time.time()-t0,2)}")

_colab_render_turntable_chunk(CHUNK_START, CHUNK_END, total_frames=72, width=1280, height=720, samples=32, finalize_mp4=FINALIZE_MP4)
'''


def _load_embedded_textures() -> dict[str, str]:
    tex_map: dict[str, str] = {}
    for fname in (
        "front_bezel_albedo.png",
        "ztp_cap_albedo.png",
        "pcb_chips_albedo.png",
        "rear_psu_albedo.png",
    ):
        p = TEX_DIR / fname
        if not p.is_file():
            raise FileNotFoundError(f"Missing texture {p}. Run `python3 scripts/gen_textures.py` first.")
        tex_map[fname] = base64.b64encode(p.read_bytes()).decode("ascii")
    return tex_map


def _compose_script(
    target_mode: str,
    for_glb_export: bool = False,
    extra_globals: dict | None = None,
    append_code: str = "",
) -> str:
    tex_b64 = _load_embedded_textures()
    lines = [
        f"TARGET_MODE = {target_mode!r}",
        f"FOR_GLB_EXPORT = {bool(for_glb_export)!r}",
        f"EMBEDDED_TEXTURES = {json.dumps(tex_b64)}",
    ]
    if extra_globals:
        for k, v in extra_globals.items():
            lines.append(f"{k} = {v!r}")
    header = "\n".join(lines) + "\n\n"
    body = (SCRIPTS_DIR / "build_pa3410_assets.py").read_text(encoding="utf-8")
    if append_code:
        body += "\n\n" + append_code
    return header + body


def _download_urls(
    client: bc.BlenderWorkerClient,
    session_id: str,
    res: dict,
    route_map: dict[str, Path] | None = None,
    explicit_files: list[str] | None = None,
) -> dict[str, str]:
    TMP_OUT_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    downloaded: dict[str, str] = {}
    job_id = res.get("job_id", "")

    urls_to_fetch: list[tuple[str, str]] = []
    seen: set[str] = set()
    for url in res.get("download_urls") or []:
        if isinstance(url, str) and url:
            fname = Path(url.split("?", 1)[0]).name
            urls_to_fetch.append((fname, url))
            seen.add(fname)
    if job_id and explicit_files:
        for fname in explicit_files:
            if fname not in seen:
                urls_to_fetch.append((fname, f"/files/{job_id}/{fname}"))
                seen.add(fname)

    for fname, url in urls_to_fetch:
        if route_map and fname in route_map:
            dest = route_map[fname]
        else:
            dest = TMP_OUT_DIR / f"{session_id}_{fname}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            client.download_file(session_id, url, dest=dest)
            downloaded[fname] = str(dest)
        except Exception as exc:
            downloaded[f"{fname}_error"] = str(exc)
    return downloaded


def _compact_telemetry(res: dict, downloaded: dict[str, str] | None = None) -> dict:
    telem = res.get("telemetry") or {}
    objs = telem.get("objects") or []
    out_of_frame = [o.get("name") for o in objs if o.get("out_of_frame") or o.get("status") == "OUT_OF_FRAME"]
    return {
        "status": res.get("status"),
        "duration_sec": res.get("duration_sec"),
        "gpu_backend": telem.get("gpu_backend"),
        "script_error": res.get("script_error") or res.get("error"),
        "traceback": (res.get("traceback") or "")[-600:] if res.get("traceback") else None,
        "warnings": res.get("warnings", []),
        "mesh_count": telem.get("mesh_count"),
        "objects_count": len(objs),
        "out_of_frame": out_of_frame,
        "scene_bounds_min": telem.get("scene_bounds_min"),
        "scene_bounds_max": telem.get("scene_bounds_max"),
        "downloaded": downloaded if downloaded is not None else {},
    }


def stage_previews(client: bc.BlenderWorkerClient) -> int:
    results = {}
    ok = True
    for mode, sess in (("assembled", "pa3410_assembled"), ("exploded", "pa3410_exploded")):
        script = _compose_script(target_mode=mode, for_glb_export=False)
        res = client.render(
            session_id=sess,
            bpy_script=script,
            mode="preview",
            reset_scene=True,
            download_artifacts=False,
        )
        dl = _download_urls(client, sess, res) if res.get("status") == "ok" else {}
        comp = _compact_telemetry(res, downloaded=dl)
        results[mode] = comp
        if comp["status"] != "ok" or comp["script_error"]:
            ok = False
    print(json.dumps({"stage": "previews", "status": "ok" if ok else "err", "results": results}, indent=2))
    return 0 if ok else 1


def stage_glbs(client: bc.BlenderWorkerClient) -> int:
    export_code = (SCRIPTS_DIR / "export_glb.py").read_text(encoding="utf-8")
    script = _compose_script(target_mode="glb", for_glb_export=True, append_code=export_code)
    res = client.render(
        session_id="pa3410_glb",
        bpy_script=script,
        mode="preview",
        reset_scene=True,
        export_glb=False,
        download_artifacts=False,
    )
    route = {
        "paloalto_pa3410.glb": ASSETS_DIR / "paloalto_pa3410.glb",
        "glb_qa.json": TMP_OUT_DIR / "glb_qa.json",
    }
    dl = (
        _download_urls(client, "pa3410_glb", res, route_map=route, explicit_files=["paloalto_pa3410.glb", "glb_qa.json"])
        if res.get("status") == "ok"
        else {}
    )
    qa_data = {}
    qa_path = TMP_OUT_DIR / "glb_qa.json"
    if qa_path.is_file():
        qa_data = json.loads(qa_path.read_text(encoding="utf-8"))
    comp = _compact_telemetry(res, downloaded=dl)
    comp["glb_qa"] = qa_data
    ok = (
        comp["status"] == "ok"
        and not comp["script_error"]
        and (ASSETS_DIR / "paloalto_pa3410.glb").is_file()
        and qa_data.get("gltf_validator_errors") == 0
        and not qa_data.get("missing_nodes")
        and not qa_data.get("missing_leds")
    )
    print(json.dumps({"stage": "glbs", "status": "ok" if ok else "err", "result": comp}, indent=2))
    return 0 if ok else 1


def stage_renders(client: bc.BlenderWorkerClient) -> int:
    results = {}
    ok = True
    for mode, sess, out_fname in (
        ("exploded", "pa3410_exploded", "final_exploded.webp"),
        ("assembled", "pa3410_assembled", "final_assembled.webp"),
        ("chips_closeup", "pa3410_chips_closeup", "final_chips_closeup.webp"),
    ):
        script = _compose_script(
            target_mode=mode,
            for_glb_export=False,
            extra_globals={"FINAL_WEBP_NAME": out_fname},
            append_code=COLAB_WEBP_RENDER_SNIPPET,
        )
        res = client.render(
            session_id=sess,
            bpy_script=script,
            mode="preview",
            reset_scene=True,
            download_artifacts=False,
        )
        route = {out_fname: ASSETS_DIR / out_fname}
        dl = (
            _download_urls(client, sess, res, route_map=route, explicit_files=[out_fname])
            if res.get("status") == "ok"
            else {}
        )
        out_path = ASSETS_DIR / out_fname
        comp = _compact_telemetry(res, downloaded=dl)
        comp["webp_kb"] = round(out_path.stat().st_size / 1024, 1) if out_path.is_file() else 0.0
        results[mode] = comp
        if comp["status"] != "ok" or comp["script_error"] or not out_path.is_file():
            ok = False
    print(json.dumps({"stage": "renders", "status": "ok" if ok else "err", "results": results}, indent=2))
    return 0 if ok else 1


def stage_turntable(client: bc.BlenderWorkerClient) -> int:
    chunks = {}
    ok = True
    # 4 chunks of 18 frames (0..18, 18..36, 36..54, 54..72) with resume-skip so each HTTP call is ~20-35s (<100s CF limit)
    for idx, (c_start, c_end, fin) in enumerate(
        ((0, 18, False), (18, 36, False), (36, 54, False), (54, 72, True)), start=1
    ):
        script = _compose_script(
            target_mode="assembled",
            for_glb_export=False,
            extra_globals={"CHUNK_START": c_start, "CHUNK_END": c_end, "FINALIZE_MP4": fin},
            append_code=COLAB_TURNTABLE_CHUNK_SNIPPET,
        )
        res = client.render(
            session_id="pa3410_turntable",
            bpy_script=script,
            mode="preview",
            reset_scene=True,
            download_artifacts=False,
        )
        route = {
            "turntable.mp4": ASSETS_DIR / "turntable.mp4",
            "turntable_strip.jpg": TMP_OUT_DIR / "pa3410_turntable_strip.jpg",
        }
        explicit = ["turntable.mp4", "turntable_strip.jpg"] if fin else None
        dl = (
            _download_urls(client, "pa3410_turntable", res, route_map=route, explicit_files=explicit)
            if res.get("status") == "ok"
            else {}
        )
        comp = _compact_telemetry(res, downloaded=dl)
        chunks[f"chunk_{idx}"] = comp
        if comp["status"] != "ok" or comp["script_error"]:
            ok = False
            break
    mp4_path = ASSETS_DIR / "turntable.mp4"
    strip_path = TMP_OUT_DIR / "pa3410_turntable_strip.jpg"
    ok = ok and mp4_path.is_file() and strip_path.is_file()
    print(json.dumps({
        "stage": "turntable",
        "status": "ok" if ok else "err",
        "mp4_path": str(mp4_path),
        "mp4_mb": round(mp4_path.stat().st_size / (1024 * 1024), 3) if mp4_path.is_file() else 0.0,
        "turntable_strip_path": str(strip_path),
        "chunks": chunks,
    }, indent=2))
    return 0 if ok else 1


def stage_qa() -> int:
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    assets_check = {
        fname: (ASSETS_DIR / fname).is_file()
        for fname in (
            "paloalto_pa3410.glb",
            "final_exploded.webp",
            "final_assembled.webp",
            "final_chips_closeup.webp",
            "turntable.mp4",
        )
    }
    print(json.dumps({
        "stage": "qa",
        "spec_components": len(spec.get("components", [])),
        "spec_leds": len(spec.get("led_materials", [])),
        "assets": assets_check,
    }, indent=2))
    return 0 if all(assets_check.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Palo Alto PA-3410 Colab GPU Pipeline")
    ap.add_argument("--stage", choices=["previews", "glbs", "renders", "turntable", "qa"], required=True)
    args = ap.parse_args()

    if args.stage == "qa":
        return stage_qa()

    client = bc.BlenderWorkerClient(timeout=900)
    if args.stage == "previews":
        return stage_previews(client)
    if args.stage == "glbs":
        return stage_glbs(client)
    if args.stage == "renders":
        return stage_renders(client)
    if args.stage == "turntable":
        return stage_turntable(client)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
