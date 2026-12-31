#!/usr/bin/env python3
"""Generate crisp, high-contrast Pillow UV textures (<= 2048px) for Palo Alto Networks PA-3410.

Outputs to /tmp/blender-renders/paloalto-pa-3410-3d/textures/:
  - front_bezel_albedo.png (2048x256): PA-3410 silver-white brushed faceplate, Palo Alto orange logo,
      hex intake vent, port labels 1/2..25/26, green SFP+ triangles, HSCI, 1-A/1-B, MGT, CONSOLE,
      USB, Micro-USB, precision non-overlapping 8x status LED labels & socket rings, and SSD markings.
  - ztp_cap_albedo.png (512x512): bright yellow ZTP WAN PORT label for Port 1 cap.
  - pcb_chips_albedo.png (2048x2048): enterprise FR-4 PCB copper/ENIG traces + UV islands for
      PAN-SP3-3410 12-CORE NGFW SoC, PAN-SW26X 25G/10G SWITCH ASIC, and 480GB ENTERPRISE SSD.
  - rear_psu_albedo.png (2048x512): rear hex vent pattern, ASSEMBLY NUMBER REV, SERIAL NUMBER,
      CLAIM KEY, earth ground icon, and 450W AC 80+ PLATINUM labels for PS2 / PS1.
"""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT_DIR = Path("/tmp/blender-renders/paloalto-pa-3410-3d/textures")

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

# Exact physical span of PA_Front_Bezel_Graphic in mm (must match build_pa3410_assets.py)
GFX_X_MIN_MM = -216.45
GFX_X_MAX_MM = 216.45
GFX_Z_MIN_MM = 2.5
GFX_Z_MAX_MM = 42.7


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def _brushed_metal_bg(w: int, h: int, base_rgb: tuple[int, int, int], streak: int = 8) -> Image.Image:
    rng = random.Random(3410)
    img = Image.new("RGB", (w, h), base_rgb)
    px = img.load()
    br, bg, bb = base_rgb
    for y in range(h):
        row_delta = rng.randint(-streak, streak)
        r = max(0, min(255, br + row_delta))
        g = max(0, min(255, bg + row_delta))
        b = max(0, min(255, bb + row_delta))
        for x in range(w):
            px[x, y] = (r, g, b)
    return img


def _draw_hex_grid(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    radius: float,
    fill: tuple[int, int, int],
    outline: tuple[int, int, int] | None = None,
) -> None:
    dx = radius * 1.85
    dy = radius * 1.60
    row = 0
    cy = y0 + radius
    while cy < y1 - radius:
        cx = x0 + radius + (dx * 0.5 if row % 2 else 0.0)
        while cx < x1 - radius:
            pts = [
                (
                    cx + radius * 0.86 * math.cos(math.radians(60 * k + 30)),
                    cy + radius * 0.86 * math.sin(math.radians(60 * k + 30)),
                )
                for k in range(6)
            ]
            draw.polygon(pts, fill=fill, outline=outline)
            cx += dx
        cy += dy
        row += 1


def _x_mm_to_px(x_mm: float, width_px: int = 2048) -> int:
    u = (x_mm - GFX_X_MIN_MM) / (GFX_X_MAX_MM - GFX_X_MIN_MM)
    return int(round(u * width_px))


def _z_mm_to_px(z_mm: float, height_px: int = 256) -> int:
    v = (z_mm - GFX_Z_MIN_MM) / (GFX_Z_MAX_MM - GFX_Z_MIN_MM)
    return int(round((1.0 - v) * height_px))


def gen_front_bezel() -> Path:
    W, H = 2048, 256
    # Authentic PA-3400 brushed silver-white faceplate
    img = _brushed_metal_bg(W, H, (226, 230, 235), streak=5)
    draw = ImageDraw.Draw(img)

    # Top and bottom subtle chamfer bands
    draw.rectangle([0, 0, W, 8], fill=(205, 210, 216))
    draw.rectangle([0, H - 8, W, H], fill=(176, 182, 190))

    # Subtle recessed border frame around main port bay
    bay_x0 = _x_mm_to_px(-156.5)
    bay_x1 = _x_mm_to_px(137.5)
    draw.rounded_rectangle(
        [bay_x0, 14, bay_x1, H - 14], radius=7, fill=(216, 221, 227), outline=(145, 152, 162), width=2
    )

    # Far-left branding zone: X = -214..-160 mm
    lx = _x_mm_to_px(-209.0)
    ly = 42
    orange = (250, 88, 45)
    for ox, oy, h_bar in [(0, 10, 34), (14, 0, 54), (28, 10, 34)]:
        poly = [
            (lx + ox + 10, ly + oy),
            (lx + ox + 20, ly + oy),
            (lx + ox + 10, ly + oy + h_bar),
            (lx + ox, ly + oy + h_bar),
        ]
        draw.polygon(poly, fill=orange)

    f_brand = _font(FONT_BOLD, 28)
    f_sub = _font(FONT_BOLD, 12)
    f_model = _font(FONT_BOLD, 24)
    f_lbl_sm = _font(FONT_BOLD, 14)
    f_lbl_xs = _font(FONT_BOLD, 12)
    f_lbl_tiny = _font(FONT_BOLD, 10)
    f_led = _font(FONT_BOLD, 13)

    draw.text((lx + 48, ly + 4), "paloalto", fill=(28, 32, 38), font=f_brand)
    draw.text((lx + 50, ly + 35), "NETWORKS", fill=(85, 92, 102), font=f_sub)

    badge_x0 = _x_mm_to_px(-209.0)
    badge_x1 = _x_mm_to_px(-162.0)
    draw.rounded_rectangle([badge_x0, 114, badge_x1, 156], radius=5, fill=(36, 42, 50))
    draw.text((badge_x0 + 18, 121), "PA-3410", fill=(245, 248, 252), font=f_model)
    _draw_hex_grid(draw, badge_x0, 166, badge_x1, 236, radius=6.5, fill=(42, 46, 52), outline=(170, 176, 184))

    # Port labels placed strictly in top strip (Z > 35.5 mm -> y < 44) & bottom strip (Z < 8.2 mm -> y > 218)
    # so they sit cleanly ABOVE and BELOW the real 3D bezel cutouts!
    y_top_lbl = 22
    y_bot_lbl = 224

    # Ports 1-8 (4 cols)
    for xm, lbl in zip([-146.5, -131.0, -115.5, -100.0], ["1/2", "3/4", "5/6", "7/8"]):
        px = _x_mm_to_px(xm)
        draw.text((px, y_top_lbl), lbl, fill=(32, 38, 46), font=f_lbl_sm, anchor="mm")
        if lbl == "1/2":
            draw.rectangle([px - 20, y_bot_lbl - 8, px + 20, y_bot_lbl + 8], fill=(245, 198, 20))
            draw.text((px, y_bot_lbl), "ZTP", fill=(22, 22, 22), font=f_lbl_tiny, anchor="mm")

    # Ports 9-12 (2 cols)
    for xm, lbl in zip([-78.5, -63.0], ["9/10", "11/12"]):
        px = _x_mm_to_px(xm)
        draw.text((px, y_top_lbl), lbl, fill=(32, 38, 46), font=f_lbl_sm, anchor="mm")
    draw.text((_x_mm_to_px(-96.0), y_bot_lbl), "10M/100M/1G/2.5G/5G/10G", fill=(65, 72, 82), font=f_lbl_tiny, anchor="mm")

    # Ports 13-22: 10x SFP/SFP+ (5 cols)
    green_sfp = (26, 158, 72)
    for xm, lbl in zip([-42.0, -27.5, -13.0, 1.5, 16.0], ["13/14", "15/16", "17/18", "19/20", "21/22"]):
        px = _x_mm_to_px(xm)
        draw.text((px, y_top_lbl), lbl, fill=(32, 38, 46), font=f_lbl_xs, anchor="mm")
        draw.polygon([(px - 11, y_bot_lbl + 5), (px - 6, y_bot_lbl - 5), (px - 1, y_bot_lbl + 5)], fill=green_sfp)
        draw.polygon([(px + 1, y_bot_lbl - 5), (px + 11, y_bot_lbl - 5), (px + 6, y_bot_lbl + 5)], fill=green_sfp)

    # Ports 23-26: 4x SFP28 25G (2 cols)
    teal_25g = (0, 145, 165)
    for xm, lbl in zip([35.5, 50.0], ["23/24", "25/26"]):
        px = _x_mm_to_px(xm)
        draw.text((px, y_top_lbl), lbl, fill=(0, 110, 128), font=f_lbl_xs, anchor="mm")
        draw.polygon([(px - 10, y_bot_lbl + 5), (px - 5, y_bot_lbl - 5), (px, y_bot_lbl + 5)], fill=teal_25g)
        draw.polygon([(px + 2, y_bot_lbl - 5), (px + 12, y_bot_lbl - 5), (px + 7, y_bot_lbl + 5)], fill=teal_25g)

    # HSCI (X = +68.5 mm)
    px_hsci = _x_mm_to_px(68.5)
    draw.text((px_hsci, y_top_lbl), "HSCI", fill=(32, 38, 46), font=f_lbl_xs, anchor="mm")
    draw.rectangle([px_hsci - 16, y_bot_lbl - 7, px_hsci + 16, y_bot_lbl + 7], fill=(45, 52, 62))
    draw.text((px_hsci, y_bot_lbl), "HA2", fill=(235, 240, 245), font=f_lbl_tiny, anchor="mm")

    # HA1-A / 1-B (X = +88.5 mm)
    px_ha = _x_mm_to_px(88.5)
    draw.text((px_ha, y_top_lbl), "1-A/1-B", fill=(32, 38, 46), font=f_lbl_xs, anchor="mm")
    draw.text((px_ha, y_bot_lbl), "HA1", fill=(65, 72, 82), font=f_lbl_tiny, anchor="mm")

    # MGT / CONSOLE (X = +108.5 mm)
    px_mgt = _x_mm_to_px(108.5)
    draw.text((px_mgt, y_top_lbl), "MGT", fill=(32, 38, 46), font=f_lbl_xs, anchor="mm")
    draw.rectangle([px_mgt - 24, y_bot_lbl - 7, px_mgt + 24, y_bot_lbl + 7], fill=(0, 122, 184))
    draw.text((px_mgt, y_bot_lbl), "CONSOLE", fill=(255, 255, 255), font=f_lbl_tiny, anchor="mm")

    # USB / Micro-USB (X = +128.0 mm)
    px_usb = _x_mm_to_px(128.0)
    draw.text((px_usb, y_top_lbl), "USB", fill=(32, 38, 46), font=f_lbl_xs, anchor="mm")
    draw.text((px_usb, y_bot_lbl), "uUSB", fill=(0, 110, 168), font=f_lbl_tiny, anchor="mm")

    # Precision 8x Status LEDs Cluster (X = 139.0 .. 172.5 mm)
    # Every label is right-aligned cleanly to the LEFT of its circular LED bezel ring (ZERO overlap!)
    led_x0 = _x_mm_to_px(139.0)
    led_x1 = _x_mm_to_px(172.5)
    draw.rounded_rectangle(
        [led_x0, 18, led_x1, H - 18], radius=6, fill=(36, 42, 50), outline=(120, 128, 138), width=2
    )
    # Exact mm coordinates shared with build_pa3410_assets.py:
    # Left col LED X = 152.2 mm, Right col LED X = 168.7 mm; Row Zs = 35.0, 27.0, 19.0, 11.0 mm
    z_rows_mm = [35.0, 27.0, 19.0, 11.0]
    led_left_labels = ["SVC", "PWR", "STAT", "HA"]
    led_right_labels = ["TEMP", "ALM", "FAN", "PS1/2"]
    for z_mm, ll, lr in zip(z_rows_mm, led_left_labels, led_right_labels):
        py = _z_mm_to_px(z_mm)
        for col_x_mm, lbl in ((152.2, ll), (168.7, lr)):
            px_c = _x_mm_to_px(col_x_mm)
            # Crisp dark metallic socket bezel ring around LED center
            draw.ellipse([px_c - 8, py - 8, px_c + 8, py + 8], fill=(18, 22, 26), outline=(140, 148, 158), width=2)
            # Text label strictly to the LEFT of the LED ring
            draw.text((px_c - 12, py), lbl, fill=(230, 236, 242), font=f_led, anchor="rm")

    # Subtle frame border around System Drive Bay opening (cutout X = 174.5..213.5, Z = 5.2..39.8 mm)
    ssd_x0 = _x_mm_to_px(174.0)
    ssd_x1 = _x_mm_to_px(214.0)
    draw.rectangle([ssd_x0, 14, ssd_x1, H - 14], outline=(115, 122, 132), width=3)

    out_path = OUT_DIR / "front_bezel_albedo.png"
    img.save(out_path, "PNG")
    return out_path


def gen_ztp_cap() -> Path:
    W, H = 512, 512
    img = Image.new("RGB", (W, H), (248, 206, 22))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([16, 16, W - 16, H - 16], radius=26, fill=(252, 212, 24), outline=(32, 32, 32), width=12)
    draw.rectangle([38, 120, W - 38, 132], fill=(28, 28, 28))
    draw.rectangle([38, H - 132, W - 38, H - 120], fill=(28, 28, 28))

    f_big = _font(FONT_BOLD, 96)
    f_med = _font(FONT_BOLD, 56)
    f_sm = _font(FONT_BOLD, 34)

    draw.text((152, 28), "ZTP", fill=(20, 20, 20), font=f_big)
    draw.text((78, 168), "WAN PORT", fill=(20, 20, 20), font=f_med)
    draw.text((116, 250), "PORT 1", fill=(35, 35, 35), font=f_med)
    draw.text((72, 412), "REMOVE BEFORE USE", fill=(25, 25, 25), font=f_sm)

    out_path = OUT_DIR / "ztp_cap_albedo.png"
    img.save(out_path, "PNG")
    return out_path


def gen_pcb_chips() -> Path:
    """2048x2048 enterprise NGFW motherboard + chip IHS atlas:
    - y in [716..2048]: PA-3410 Mainboard FR-4 PCB mapped to X=[-0.213..+0.189], Y=[-0.151..+0.135]
    - Top 3 UV islands (y in [40..655]): PAN-SP3-3410 SoC IHS, PAN-SW26X Switch ASIC, 480GB SSD
    """
    W, H = 2048, 2048
    # Deep server-grade dark-emerald soldermask
    img = Image.new("RGB", (W, H), (10, 48, 30))
    draw = ImageDraw.Draw(img)

    def _pcb_px(x_m: float, y_m: float) -> tuple[int, int]:
        u = (x_m - (-0.213)) / 0.402
        v = (y_m - (-0.151)) / 0.286
        px = int(round(max(0.0, min(1.0, u)) * W))
        py = int(round(2048 - max(0.0, min(1.0, v)) * (2048 - 716)))
        return px, py

    rng = random.Random(341026)

    # 1) Copper-pour ground plane polygons with crisp dark soldermask clearances
    pour_c = (14, 62, 39)
    clear_c = (8, 36, 22)
    pours = [
        (-0.206, -0.144, -0.020, 0.128),
        (-0.014, -0.144, 0.056, 0.128),
        (0.062, -0.144, 0.182, 0.008),
        (0.062, 0.014, 0.182, 0.128),
    ]
    for x0, y0, x1, y1 in pours:
        p0 = _pcb_px(x0, y1)
        p1 = _pcb_px(x1, y0)
        draw.rounded_rectangle([p0[0], p0[1], p1[0], p1[1]], radius=14, fill=pour_c, outline=clear_c, width=4)

    # Subtle woven FR-4 fiberglass micro-texture
    for yy in range(720, H, 12):
        draw.line([(0, yy), (W, yy)], fill=(12, 54, 34), width=1)

    trace_c = (28, 98, 58)
    trace_hi = (36, 118, 70)
    gold_c = (218, 178, 68)
    gold_ring = (238, 206, 108)
    silk_c = (224, 232, 226)

    def _draw_45_bus(x0: float, y0: float, x1: float, y1: float, lanes: int = 4, pitch_px: int = 6, color=trace_c) -> None:
        sx, sy = _pcb_px(x0, y0)
        ex, ey = _pcb_px(x1, y1)
        dx = ex - sx
        dy = ey - sy
        for k in range(lanes):
            off = (k - (lanes - 1) * 0.5) * pitch_px
            if abs(dy) >= abs(dx):
                mid_y = sy + int(dy * 0.45)
                diag = min(abs(dx), int(abs(dy) * 0.25))
                s_dx = 1 if dx >= 0 else -1
                s_dy = 1 if dy >= 0 else -1
                pts = [
                    (sx + off, sy),
                    (sx + off, mid_y),
                    (sx + off + s_dx * diag, mid_y + s_dy * diag),
                    (ex + off, mid_y + s_dy * diag),
                    (ex + off, ey),
                ]
            else:
                mid_x = sx + int(dx * 0.45)
                diag = min(abs(dy), int(abs(dx) * 0.25))
                s_dx = 1 if dx >= 0 else -1
                s_dy = 1 if dy >= 0 else -1
                pts = [
                    (sx, sy + off),
                    (mid_x, sy + off),
                    (mid_x + s_dx * diag, sy + off + s_dy * diag),
                    (mid_x + s_dx * diag, ey + off),
                    (ex, ey + off),
                ]
            draw.line(pts, fill=color, width=2)

    def _draw_serpentine(x0: float, y0: float, x1: float, y1: float, lanes: int = 6) -> None:
        sx, sy = _pcb_px(x0, y0)
        ex, ey = _pcb_px(x1, y1)
        for k in range(lanes):
            yy = sy + int((ey - sy) * (k / max(1, lanes - 1)))
            pts = [(sx, yy)]
            steps = 7
            step_x = (ex - sx) / steps
            amp = 7 if k % 2 == 0 else -7
            for s in range(1, steps):
                cx = int(sx + s * step_x)
                pts.append((cx - 4, yy))
                pts.append((cx - 2, yy + amp))
                pts.append((cx + 2, yy + amp))
                pts.append((cx + 4, yy))
            pts.append((ex, yy))
            draw.line(pts, fill=trace_hi, width=2)

    # 2) Realistic Signal Routing Buses:
    # Front RJ-45 -> Magnetics -> Multi-Gig PHYs -> Switch ASIC (U2)
    for xm in (-0.146, -0.131, -0.115, -0.100, -0.078, -0.063):
        _draw_45_bus(xm, -0.148, xm * 0.92, -0.112, lanes=4, pitch_px=5, color=trace_c)
    for xm in (-0.130, -0.102, -0.074):
        _draw_45_bus(xm, -0.106, -0.055 + (xm + 0.102) * 0.45, -0.082, lanes=6, pitch_px=5, color=trace_hi)

    # Front SFP+/SFP28 -> Retimers -> Switch ASIC (U2)
    for xm in (-0.032, -0.006, 0.020, 0.046):
        _draw_45_bus(xm, -0.148, xm, -0.112, lanes=4, pitch_px=5, color=trace_c)
        _draw_45_bus(xm, -0.108, -0.040 + (xm + 0.01) * 0.25, -0.078, lanes=5, pitch_px=5, color=trace_hi)

    # Switch ASIC (U2) <-> Security SoC (U1) high-speed Interlaken / PCIe Gen4 bus
    _draw_45_bus(-0.070, -0.056, -0.065, -0.006, lanes=8, pitch_px=6, color=trace_hi)
    _draw_45_bus(-0.040, -0.056, -0.028, -0.006, lanes=8, pitch_px=6, color=trace_hi)

    # Security SoC (U1) <-> 4x DDR4 ECC DIMMs serpentine length-matched buses
    _draw_serpentine(-0.096, 0.000, -0.074, 0.044, lanes=8)
    _draw_serpentine(-0.016, 0.000, 0.008, 0.044, lanes=8)

    # SoC <-> BMC / Management / M.2 / SSD buses
    _draw_45_bus(-0.015, 0.015, 0.075, -0.025, lanes=5, pitch_px=6, color=trace_c)
    _draw_45_bus(0.085, -0.045, 0.148, -0.082, lanes=4, pitch_px=6, color=trace_c)
    _draw_45_bus(-0.155, 0.095, -0.045, 0.050, lanes=6, pitch_px=8, color=(24, 86, 52))

    # 3) Dense ENIG Gold Micro-Via Stitching Rows along high-speed buses & BGA perimeters
    def _via_row(x0: float, y0: float, x1: float, y1: float, n: int) -> None:
        for i in range(n):
            t = i / max(1, n - 1)
            vx, vy = _pcb_px(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
            draw.ellipse([vx - 3, vy - 3, vx + 3, vy + 3], fill=gold_c)
            draw.ellipse([vx - 1, vy - 1, vx + 1, vy + 1], fill=(12, 32, 20))

    # Perimeter via stitching around SoC (U1) & Switch ASIC (U2) & ground plane edges
    _via_row(-0.082, -0.012, -0.008, -0.012, 16)
    _via_row(-0.082, 0.056, -0.008, 0.056, 16)
    _via_row(-0.084, -0.104, -0.026, -0.104, 14)
    _via_row(-0.084, -0.052, -0.026, -0.052, 14)
    _via_row(-0.195, -0.142, 0.165, -0.142, 36)
    _via_row(-0.195, 0.126, 0.165, 0.126, 36)
    _via_row(0.058, -0.132, 0.058, 0.118, 28)

    # Scatter subtle ENIG thermal/ground vias across pours
    for _ in range(340):
        vx = rng.randint(48, W - 48)
        vy = rng.randint(740, H - 36)
        draw.ellipse([vx - 2, vy - 2, vx + 2, vy + 2], fill=gold_c)

    # 4) 8x Gold ENIG Mounting Holes (matching exact 3D Phillips screws in build_pa3410_assets.py)
    mount_holes = [
        (-0.198, 0.120), (-0.012, 0.122), (0.174, 0.120),
        (-0.198, -0.136), (-0.012, -0.136), (0.174, -0.136),
        (-0.198, 0.000), (0.048, -0.004),
    ]
    for mx, my in mount_holes:
        px, py = _pcb_px(mx, my)
        draw.ellipse([px - 22, py - 22, px + 22, py + 22], fill=gold_c, outline=gold_ring, width=3)
        for k in range(8):
            ang = k * math.pi / 4.0
            sx = px + int(16 * math.cos(ang))
            sy = py + int(16 * math.sin(ang))
            draw.ellipse([sx - 2, sy - 2, sx + 2, sy + 2], fill=(16, 40, 26))
        draw.ellipse([px - 10, py - 10, px + 10, py + 10], fill=(16, 20, 24))

    # 5) Authentic Micro-Silkscreen Engineering Markings & Fiducials (NO cartoonish zone boxes!)
    f_silk_sm = _font(FONT_MONO, 17)
    f_silk_xs = _font(FONT_MONO, 13)
    f_lbl_hdr = _font(FONT_BOLD, 16)

    silk_marks = [
        (-0.076, 0.056, "U1 PAN-SP3-3410"),
        (-0.082, -0.050, "U2 PAN-SW26X"),
        (-0.136, -0.096, "U3 PHY"), (-0.108, -0.096, "U4 PHY"), (-0.080, -0.096, "U5 PHY"),
        (-0.036, -0.098, "U6"), (-0.010, -0.098, "U7"), (0.016, -0.098, "U8"),
        (-0.155, 0.114, "VRM_SOC  L1-L12  C1-C28"),
        (-0.188, -0.020, "VRM_SW  L13-L18"),
        (-0.166, 0.130, "J_FAN1"), (-0.096, 0.130, "J_FAN2"), (-0.026, 0.130, "J_FAN3"),
        (0.086, 0.032, "J_PSU2"), (0.150, 0.032, "J_PSU1"),
        (0.076, -0.020, "BT1 CR2032"),
        (0.068, -0.072, "U10 BMC"), (0.110, -0.072, "U11 CPLD"),
        (0.056, -0.048, "Y1 25MHz"), (0.096, -0.098, "Y2 156.25MHz"),
        (0.138, -0.068, "J_M2 BOOT"), (0.154, -0.132, "J_SSD"),
        (0.032, 0.112, "JTAG1"),
        (-0.194, 0.074, "PCA-910-003410 REV 4.2"),
        (-0.194, 0.060, "UL E248192  94V-0  RoHS Pb-FREE"),
    ]
    for xm, ym, txt in silk_marks:
        px, py = _pcb_px(xm, ym)
        draw.text((px, py), txt, fill=silk_c, font=f_silk_xs)

    # Fiducial crosshairs
    for fx, fy in [(-0.192, -0.110), (0.172, 0.096)]:
        px, py = _pcb_px(fx, fy)
        draw.ellipse([px - 10, py - 10, px + 10, py + 10], outline=silk_c, width=2)
        draw.ellipse([px - 4, py - 4, px + 4, py + 4], fill=gold_c)

    # Realistic white PCA barcode serial label sticker on right-front edge
    st0 = _pcb_px(0.072, -0.116)
    st1 = _pcb_px(0.140, -0.138)
    draw.rounded_rectangle([st0[0], st0[1], st1[0], st1[1]], radius=5, fill=(242, 244, 246), outline=(140, 146, 154), width=2)
    draw.text((st0[0] + 10, st0[1] + 6), "PALO ALTO PCA-3410-B", fill=(24, 28, 34), font=f_lbl_hdr)
    for b in range(42):
        bw = 2 if (b * 7) % 3 else 4
        draw.rectangle([st0[0] + 10 + b * 7, st0[1] + 28, st0[0] + 10 + b * 7 + bw, st1[1] - 24], fill=(20, 24, 28))
    draw.text((st0[0] + 10, st1[1] - 20), "S/N: 023401008492-MB42", fill=(45, 50, 58), font=f_silk_sm)

    # --- Top 3 UV Islands (exact unchanged coordinates for SoC, Switch ASIC, 480GB SSD) ---
    soc_box = [40, 40, 980, 655]
    draw.rounded_rectangle(soc_box, radius=24, fill=(178, 184, 192), outline=(110, 116, 124), width=8)
    draw.rounded_rectangle([68, 68, 952, 627], radius=16, fill=(192, 198, 206), outline=(140, 146, 154), width=4)
    draw.polygon([(88, 595), (140, 595), (88, 543)], fill=(250, 88, 45))
    f_chip_xl = _font(FONT_BOLD, 56)
    f_chip_lg = _font(FONT_BOLD, 38)
    f_chip_md = _font(FONT_MONO, 30)
    draw.text((110, 112), "paloalto NETWORKS", fill=(45, 50, 58), font=f_chip_lg)
    draw.text((110, 188), "PAN-SP3-3410", fill=(22, 26, 32), font=f_chip_xl)
    draw.text((110, 276), "12-CORE NGFW SoC", fill=(32, 38, 46), font=f_chip_lg)
    draw.text((110, 344), "3x MP  +  9x DP  |  ML-ENGINE", fill=(54, 60, 68), font=f_chip_md)
    draw.text((110, 404), "APP-ID / CONTENT-ID / IPSec HW", fill=(54, 60, 68), font=f_chip_md)
    draw.text((110, 488), "LOT: 2634-A1   7nm FinFET   TAIWAN", fill=(72, 78, 86), font=f_chip_md)
    dm_x, dm_y = 780, 450
    draw.rectangle([dm_x, dm_y, dm_x + 120, dm_y + 120], fill=(35, 40, 46))
    for r in range(8):
        for c in range(8):
            if (r + c * 3 + r * c) % 2 == 0:
                draw.rectangle([dm_x + 8 + c * 13, dm_y + 8 + r * 13, dm_x + 18 + c * 13, dm_y + 18 + r * 13], fill=(205, 210, 216))

    sw_box = [1024, 40, 1596, 655]
    draw.rounded_rectangle(sw_box, radius=22, fill=(52, 58, 66), outline=(145, 152, 162), width=8)
    draw.rounded_rectangle([1048, 64, 1572, 631], radius=14, fill=(64, 70, 80), outline=(100, 108, 118), width=3)
    draw.polygon([(1068, 605), (1114, 605), (1068, 559)], fill=(0, 198, 214))
    f_sw_xl = _font(FONT_BOLD, 48)
    f_sw_lg = _font(FONT_BOLD, 32)
    f_sw_sm = _font(FONT_MONO, 26)
    draw.text((1076, 112), "PALO ALTO", fill=(195, 204, 214), font=f_sw_lg)
    draw.text((1076, 182), "PAN-SW26X", fill=(242, 246, 250), font=f_sw_xl)
    draw.text((1076, 264), "25G/10G SWITCH", fill=(120, 224, 236), font=f_sw_lg)
    draw.text((1076, 314), "PACKET ASIC", fill=(224, 232, 240), font=f_sw_lg)
    draw.text((1076, 396), "26-PORT NON-BLOCKING", fill=(182, 190, 200), font=f_sw_sm)
    draw.text((1076, 442), "SERDES + RS-FEC", fill=(182, 190, 200), font=f_sw_sm)
    draw.text((1076, 514), "REV B2  2631-TW", fill=(145, 154, 165), font=f_sw_sm)

    ssd_box = [1638, 40, 2008, 655]
    draw.rounded_rectangle(ssd_box, radius=18, fill=(235, 238, 242), outline=(45, 50, 58), width=6)
    draw.rectangle([1638, 40, 2008, 136], fill=(250, 88, 45))
    f_ssd_xl = _font(FONT_BOLD, 44)
    f_ssd_md = _font(FONT_BOLD, 28)
    f_ssd_sm = _font(FONT_MONO, 22)
    draw.text((1664, 68), "paloalto", fill=(255, 255, 255), font=f_ssd_xl)
    draw.text((1664, 174), "480GB", fill=(24, 28, 34), font=f_ssd_xl)
    draw.text((1664, 236), "ENTERPRISE", fill=(36, 42, 50), font=f_ssd_md)
    draw.text((1664, 274), "SYSTEM SSD", fill=(36, 42, 50), font=f_ssd_md)
    draw.line([(1664, 330), (1980, 330)], fill=(150, 158, 168), width=3)
    draw.text((1664, 356), "PAN-SSD-480G-3400", fill=(55, 62, 70), font=f_ssd_sm)
    draw.text((1664, 396), "SATA / NVMe 6Gb/s", fill=(75, 82, 92), font=f_ssd_sm)
    draw.text((1664, 436), "PLP + AES-256", fill=(75, 82, 92), font=f_ssd_sm)
    for b in range(44):
        bw = 2 if (b * 7) % 3 else 4
        draw.rectangle([1664 + b * 7, 510, 1664 + b * 7 + bw, 595], fill=(24, 28, 34))

    out_path = OUT_DIR / "pcb_chips_albedo.png"
    img.save(out_path, "PNG")
    return out_path


def gen_rear_psu() -> Path:
    W, H = 2048, 512
    img = _brushed_metal_bg(W, H, (172, 178, 186), streak=6)
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([24, 34, 836, H - 34], radius=10, fill=(154, 160, 168), outline=(96, 102, 110), width=4)
    _draw_hex_grid(draw, 44, 54, 816, H - 54, radius=13.0, fill=(24, 28, 32), outline=(120, 126, 134))

    draw.rounded_rectangle([860, 44, 1246, 360], radius=8, fill=(244, 246, 248), outline=(64, 70, 78), width=3)
    f_hdr = _font(FONT_BOLD, 20)
    f_lbl = _font(FONT_MONO, 17)
    f_val = _font(FONT_BOLD, 22)

    draw.text((882, 60), "PALO ALTO NETWORKS PA-3410", fill=(25, 30, 36), font=f_hdr)
    draw.line([(882, 92), (1224, 92)], fill=(180, 186, 194), width=2)

    draw.text((882, 106), "ASSEMBLY NUMBER REV", fill=(85, 92, 102), font=f_lbl)
    draw.text((882, 130), "910-003410-00B  REV B", fill=(20, 24, 28), font=f_val)

    draw.text((882, 174), "SERIAL NUMBER", fill=(85, 92, 102), font=f_lbl)
    draw.text((882, 198), "023401008492", fill=(20, 24, 28), font=f_val)

    draw.text((882, 242), "CLAIM KEY", fill=(85, 92, 102), font=f_lbl)
    draw.text((882, 266), "PA34-8K9M-2Q7X", fill=(20, 24, 28), font=f_val)

    for b in range(52):
        bw = 2 if (b * 5) % 3 else 4
        draw.rectangle([882 + b * 6, 304, 882 + b * 6 + bw, 344], fill=(20, 24, 28))

    gx, gy = 1052, 434
    draw.ellipse([gx - 38, gy - 38, gx + 38, gy + 38], outline=(30, 34, 40), width=5)
    draw.line([(gx, gy - 24), (gx, gy + 2)], fill=(30, 34, 40), width=5)
    draw.line([(gx - 22, gy + 2), (gx + 22, gy + 2)], fill=(30, 34, 40), width=5)
    draw.line([(gx - 14, gy + 12), (gx + 14, gy + 12)], fill=(30, 34, 40), width=5)
    draw.line([(gx - 7, gy + 22), (gx + 7, gy + 22)], fill=(30, 34, 40), width=5)
    draw.text((gx + 52, gy - 12), "GND", fill=(28, 32, 38), font=f_val)

    f_psu_big = _font(FONT_BOLD, 44)
    f_psu_med = _font(FONT_BOLD, 28)
    f_psu_sm = _font(FONT_MONO, 20)
    for px0, px1, name in [(1310, 1658, "PS2"), (1682, 2030, "PS1")]:
        draw.rounded_rectangle([px0, 34, px1, H - 34], radius=12, fill=(38, 44, 52), outline=(195, 202, 210), width=4)
        draw.rectangle([px0 + 14, 50, px1 - 14, 124], fill=(250, 88, 45))
        draw.text((px0 + 28, 62), f"{name}  450W AC", fill=(255, 255, 255), font=f_psu_big)
        draw.rounded_rectangle([px0 + 24, 150, px1 - 24, 216], radius=8, fill=(228, 232, 238))
        draw.text((px0 + 40, 168), "80+ PLATINUM", fill=(26, 32, 40), font=f_psu_med)
        draw.text((px0 + 28, 246), "INPUT: 100-240V~ 50/60Hz", fill=(215, 222, 230), font=f_psu_sm)
        draw.text((px0 + 28, 280), "OUTPUT: +12V === 37.5A", fill=(215, 222, 230), font=f_psu_sm)
        draw.text((px0 + 28, 314), "HOT-SWAP 1+1 REDUNDANT", fill=(130, 220, 160), font=f_psu_sm)
        draw.text((px0 + 28, 382), "PWR-450W-AC-PA3400", fill=(170, 178, 188), font=f_psu_sm)
        draw.text((px0 + 28, 418), "CAUTION: HIGH VOLTAGE", fill=(248, 206, 22), font=f_psu_sm)

    out_path = OUT_DIR / "rear_psu_albedo.png"
    img.save(out_path, "PNG")
    return out_path


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    generated = {
        "front_bezel_albedo.png": str(gen_front_bezel()),
        "ztp_cap_albedo.png": str(gen_ztp_cap()),
        "pcb_chips_albedo.png": str(gen_pcb_chips()),
        "rear_psu_albedo.png": str(gen_rear_psu()),
    }
    summary = {}
    for name, p in generated.items():
        path = Path(p)
        with Image.open(path) as im:
            summary[name] = {"path": p, "size": list(im.size), "kb": round(path.stat().st_size / 1024, 1)}
    print(json.dumps({"status": "ok", "textures": summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
