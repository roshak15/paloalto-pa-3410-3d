#!/usr/bin/env python3
"""Render 360-degree MP4 turntable + 4-angle contact strip on Google Colab GPU via blender_client.py."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, "/home/antigravity/blender-studio")
import blender_client as bc


def main() -> int:
    ap = argparse.ArgumentParser(description="PA-3410 360° Turntable Renderer (Colab GPU)")
    ap.add_argument("--session-id", default="pa3410_assembled")
    ap.add_argument("--frames", type=int, default=72)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    args = ap.parse_args()

    client = bc.BlenderWorkerClient(timeout=900)
    res = client.render(
        session_id=args.session_id,
        mode="turntable",
        reset_scene=False,
        frames=args.frames,
        fps=args.fps,
        width=args.width,
        height=args.height,
        download_artifacts=True,
    )
    summary = {
        "status": res.get("status"),
        "duration_sec": res.get("duration_sec"),
        "downloaded": res.get("downloaded", {}),
        "warnings": res.get("warnings", []),
        "script_error": res.get("script_error"),
    }
    print(json.dumps(summary, indent=2))
    return 0 if res.get("status") == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
