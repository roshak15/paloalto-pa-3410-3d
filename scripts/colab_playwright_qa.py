#!/usr/bin/env python3
"""Multi-Device Playwright E2E QA runner executing exclusively on Google Colab.

Runs in fast chunked Colab calls (sync site -> desktop batch -> mobile batch) to stay
well under Cloudflare's 100s HTTP proxy timeout while verifying:
- Desktop 1440x900 (DPR=2) & 1280x800 (DPR=1)
- iPhone 13 390x844 (DPR=2) & Pixel 7 412x915 (DPR=2)
"""

from __future__ import annotations

import base64
import io
import json
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, "/home/antigravity/blender-studio")
import blender_client as bc

PROJECT_ROOT = Path("/home/antigravity/paloalto-pa-3410-3d")
SCRATCH_DIR = Path("/tmp/blender-renders/paloalto-pa-3410-3d")
QA_SHOTS_DIR = SCRATCH_DIR / "qa_screenshots"
QA_SHOTS_DIR.mkdir(parents=True, exist_ok=True)


def build_site_tar_b64() -> str:
    buf = io.BytesIO()
    include_paths = [
        "index.html",
        "styles.css",
        "app.js",
        "hardware_data.js",
        "docs/spec.json",
    ]
    for sub in ("src", "assets"):
        p = PROJECT_ROOT / sub
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file():
                    include_paths.append(str(f.relative_to(PROJECT_ROOT)))
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for rel in include_paths:
            full = PROJECT_ROOT / rel
            if full.is_file():
                tf.add(full, arcname=rel)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def sync_site(client: bc.BlenderWorkerClient) -> None:
    tar_b64 = build_site_tar_b64()
    script = f"""
import base64, io, shutil, subprocess, tarfile
from pathlib import Path
subprocess.run(["pkill", "-9", "-f", "chrome-headless-shell|chromium|http.server"], check=False)
site_dir = Path("/content/pa3410_qa_site")
shutil.rmtree(site_dir, ignore_errors=True)
site_dir.mkdir(parents=True, exist_ok=True)
with tarfile.open(fileobj=io.BytesIO(base64.b64decode("{tar_b64}")), mode="r:gz") as tf:
    tf.extractall(site_dir)
"""
    sp = SCRATCH_DIR / "qa_sync_site.py"
    sp.write_text(script, encoding="utf-8")
    res = client.render(
        session_id="pa3410_qa",
        script_file=sp,
        mode="final",
        reset_scene=False,
        width=32,
        height=32,
        samples=1,
        download_artifacts=False,
    )
    if res.get("status") != "ok" or res.get("script_error"):
        raise RuntimeError(f"QA site sync failed: {res}")


def run_device_batch(client: bc.BlenderWorkerClient, batch_name: str, devices: list[dict], expected_shots: list[str]) -> dict:
    dev_json = json.dumps(devices)
    script = f"""
import json, os, socket, subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

_job_dir = Path(os.path.dirname(sys.argv[-1]))
site_dir = Path("/content/pa3410_qa_site")

with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]

srv_proc = subprocess.Popen(
    ["python3", "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", str(site_dir)],
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
time.sleep(0.5)
url = f"http://127.0.0.1:{{port}}/index.html"

import urllib.request as _ur
for _ in range(15):
    try:
        with _ur.urlopen(url, timeout=2) as _r:
            if _r.status == 200:
                break
    except Exception:
        time.sleep(0.2)

DEVICES = json.loads({dev_json!r})
out = {{"status": "ok", "devices": {{}}, "errors": []}}

try:
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--enable-webgl",
                "--ignore-gpu-blocklist",
                "--no-sandbox",
                "--disable-dev-shm-usage",
            ],
        )
        for dev in DEVICES:
            key = dev["key"]
            ctx = browser.new_context(
                viewport=dev["viewport"],
                device_scale_factor=dev["dpr"],
                is_mobile=dev["mobile"],
                has_touch=dev["mobile"],
            )
            page = ctx.new_page()
            console_errors, page_errors, http_errors = [], [], []
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("response", lambda r: http_errors.append(f"{{r.status}} {{r.url}}") if r.status >= 400 else None)

            page.goto(url, wait_until="commit", timeout=20000)
            wait_err = None
            try:
                page.wait_for_function(
                    "() => window.__PA3410_QA__ && Array.isArray(window.__PA3410_QA__.loadedNodes) && window.__PA3410_QA__.loadedNodes.length >= 12",
                    timeout=25000,
                )
            except Exception as _we:
                wait_err = str(_we)
                console_errors.append(f"WAIT_TIMEOUT: {{wait_err}}")
            page.wait_for_timeout(600)

            state = page.evaluate('''() => (window.__PA3410_QA__ ? {{
                dpr: window.__PA3410_QA__.dpr,
                maxAnisotropy: window.__PA3410_QA__.maxAnisotropy,
                viewOffsetActive: window.__PA3410_QA__.viewOffsetActive,
                loadedNodesCount: Array.isArray(window.__PA3410_QA__.loadedNodes) ? window.__PA3410_QA__.loadedNodes.length : -1,
                selectedPartId: window.__PA3410_QA__.selectedPartId,
                explodePct: window.__PA3410_QA__.explodePct,
                scenario: window.__PA3410_QA__.scenario,
                quality: window.__PA3410_QA__.quality,
                audioMuted: window.__PA3410_QA__.audioMuted,
                sidebarOpen: window.__PA3410_QA__.sidebarOpen,
            }} : {{missing_hook: true, readyState: document.readyState, title: document.title}})''')
            overflow_x = page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")
            dock_clipped = page.evaluate('''() => {{
                const dock = document.querySelector('.dock');
                if (!dock) return true;
                const r = dock.getBoundingClientRect();
                return r.left < -1 || r.right > window.innerWidth + 1 || r.bottom > window.innerHeight + 1;
            }}''')

            cdp = ctx.new_cdp_session(page)
            def snap(fname):
                shot = cdp.send("Page.captureScreenshot", {{"format": "jpeg", "quality": 88, "fromSurface": True}})
                import base64 as _b64
                (_job_dir / fname).write_bytes(_b64.b64decode(shot["data"]))

            def fast_click(sel):
                page.evaluate("s => {{ const el = document.querySelector(s); if (el) el.click(); }}", sel)

            snap(f"qa_{{key}}_main.jpg")

            interactive = {{}}
            if key == "desktop_1440":
                page.evaluate("() => window.__PA3410_QA__.selectPart('PA_Security_SoC_CPU')")
                page.wait_for_timeout(350)
                page.evaluate("() => window.__PA3410_QA__.selectPart('PA_Switch_Packet_ASIC')")
                page.wait_for_timeout(350)
                interactive["selected_chip"] = page.evaluate("() => window.__PA3410_QA__.selectedPartId")
                snap("qa_desktop_1440_chips.jpg")

                page.evaluate("() => window.__PA3410_QA__.setScenario('psu2_failover')")
                page.wait_for_timeout(250)
                interactive["failover_scenario"] = page.evaluate("() => window.__PA3410_QA__.scenario")

                fast_click("#btn-gallery")
                page.wait_for_timeout(450)
                interactive["gallery"] = page.evaluate('''() => {{
                    const hdr = document.querySelector('#gallery-modal .modal-header');
                    const imgs = Array.from(document.querySelectorAll('#gallery-modal img'));
                    return {{
                        headerHeight: hdr ? Math.round(hdr.getBoundingClientRect().height) : 0,
                        webpCount: imgs.filter(i => i.getAttribute('src')?.endsWith('.webp')).length,
                        loadedCount: imgs.filter(i => i.complete && i.naturalWidth > 0).length
                    }};
                }}''')
                snap("qa_desktop_1440_gallery.jpg")
                fast_click("#btn-gallery-close")
                page.wait_for_timeout(150)

                fast_click("#btn-sp3")
                page.wait_for_timeout(250)
                interactive["arch_svg_count"] = page.evaluate("() => document.querySelectorAll('#sp3-modal svg').length")
                fast_click("#btn-sp3-close")
                page.wait_for_timeout(150)

                fast_click("#btn-sidebar-toggle")
                page.wait_for_timeout(200)
                interactive["viewOffset_after_sidebar_close"] = page.evaluate("() => window.__PA3410_QA__.viewOffsetActive")

            if key == "iphone13":
                fast_click("#btn-gallery")
                page.wait_for_timeout(350)
                interactive["mobile_gallery_header_h"] = page.evaluate("() => Math.round(document.querySelector('#gallery-modal .modal-header').getBoundingClientRect().height)")
                snap("qa_iphone13_gallery.jpg")
                fast_click("#btn-gallery-close")
                page.wait_for_timeout(150)

            out["devices"][key] = {{
                "state": state,
                "overflow_x": overflow_x,
                "dock_clipped": dock_clipped,
                "console_errors": console_errors,
                "page_errors": page_errors,
                "http_errors": http_errors,
                "interactive": interactive,
            }}
            if console_errors or page_errors or http_errors or overflow_x > 0:
                out["status"] = "fail"
                out["errors"].append({{"device": key, "console": console_errors, "page": page_errors, "http": http_errors, "overflow_x": overflow_x}})
            ctx.close()
        browser.close()
finally:
    srv_proc.terminate()
    try:
        srv_proc.wait(timeout=5)
    except Exception:
        srv_proc.kill()

(_job_dir / "batch_results.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
"""
    sp = SCRATCH_DIR / f"qa_batch_{batch_name}.py"
    sp.write_text(script, encoding="utf-8")
    res = client.render(
        session_id="pa3410_qa",
        script_file=sp,
        mode="final",
        reset_scene=False,
        width=32,
        height=32,
        samples=1,
        download_artifacts=False,
    )
    if res.get("status") != "ok" or res.get("script_error"):
        raise RuntimeError(f"QA batch {batch_name} failed: {res}")

    job_id = res["job_id"]
    batch_json = QA_SHOTS_DIR / f"batch_{batch_name}.json"
    client.download_file("pa3410_qa", f"/files/{job_id}/batch_results.json", dest=batch_json)
    downloaded = []
    for sn in expected_shots:
        dl = client.download_file("pa3410_qa", f"/files/{job_id}/{sn}", dest=QA_SHOTS_DIR / sn)
        downloaded.append(str(dl))
    data = json.loads(batch_json.read_text(encoding="utf-8"))
    data["downloaded"] = downloaded
    return data


def main() -> int:
    client = bc.BlenderWorkerClient(timeout=300)
    sync_site(client)

    plan = [
        (
            "desktop_1440",
            [{"key": "desktop_1440", "viewport": {"width": 1440, "height": 900}, "dpr": 1, "mobile": False}],
            ["qa_desktop_1440_main.jpg", "qa_desktop_1440_chips.jpg", "qa_desktop_1440_gallery.jpg"],
        ),
        (
            "desktop_1280",
            [{"key": "desktop_1280", "viewport": {"width": 1280, "height": 800}, "dpr": 1, "mobile": False}],
            ["qa_desktop_1280_main.jpg"],
        ),
        (
            "iphone13",
            [{"key": "iphone13", "viewport": {"width": 390, "height": 844}, "dpr": 2, "mobile": True}],
            ["qa_iphone13_main.jpg", "qa_iphone13_gallery.jpg"],
        ),
        (
            "pixel7",
            [{"key": "pixel7", "viewport": {"width": 412, "height": 915}, "dpr": 2, "mobile": True}],
            ["qa_pixel7_main.jpg"],
        ),
    ]

    all_devices: dict = {}
    all_errors: list = []
    all_shots: list = []
    all_ok = True
    for name, devs, shots in plan:
        r = run_device_batch(client, name, devs, shots)
        all_devices.update(r["devices"])
        all_errors.extend(r["errors"])
        all_shots.extend(r["downloaded"])
        if r["status"] != "ok":
            all_ok = False

    combined = {
        "status": "ok" if all_ok else "fail",
        "devices": all_devices,
        "errors": all_errors,
        "downloaded_screenshots": all_shots,
    }
    (QA_SHOTS_DIR / "qa_results.json").write_text(json.dumps(combined, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(combined, indent=2, ensure_ascii=False))
    return 0 if combined["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
