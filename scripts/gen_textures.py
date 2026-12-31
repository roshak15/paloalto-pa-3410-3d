#!/usr/bin/env python3
"""Generate crisp, high-contrast Pillow UV textures (<= 2048px) for Palo Alto Networks PA-3410.

Outputs to /tmp/blender-renders/paloalto-pa-3410-3d/textures/:
  - front_bezel_albedo.png (2048x256): PA-3410 silver-white brushed faceplate, Palo Alto orange logo,
      hex intake vent, port labels 1/2..25/26, green SFP+ triangles, HSCI, 1-A/1-B, MGT, CONSOLE,
      USB, Micro-USB, 8 status LED icons, and System Drive Cover markings.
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


def _x_mm_to_px(x_mm: float, width_px: int = 2048, chassis_w_mm: float = 434.9) -> int:
    u = (x_mm + chassis_w_mm * 0.5) / chassis_w_mm
    return int(round(u * width_px))


def gen_front_bezel() -> Path:
    W, H = 2048, 256
    # Authentic PA-3400 brushed silver-white faceplate
    img = _brushed_metal_bg(W, H, (226, 230, 235), streak=5)
    draw = ImageDraw.Draw(img)

    # Top and bottom subtle chamfer lines
    draw.rectangle([0, 0, W, 8], fill=(205, 210, 216))
    draw.rectangle([0, H - 8, W, H], fill=(176, 182, 190))

    # Subtle recessed dark-slate trim around the main port bay
    bay_x0 = _x_mm_to_px(-157.0)
    bay_x1 = _x_mm_to_px(138.0)
    draw.rounded_rectangle([bay_x0, 24, bay_x1, H - 24], radius=8, fill=(214, 219, 225), outline=(145, 152, 162), width=2)

    # Far-left branding zone: X = -214..-162 mm
    # Palo Alto Networks iconic orange double-chevron / diamond emblem
    lx = _x_mm_to_px(-209.0)
    ly = 56
    orange = (250, 88, 45)
    # 3 slanted orange bars forming the Palo Alto Networks glyph
    for idx, (ox, oy, h_bar) in enumerate([(0, 10, 34), (14, 0, 54), (28, 10, 34)]):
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

    draw.text((lx + 48, ly + 4), "paloalto", fill=(28, 32, 38), font=f_brand)
    draw.text((lx + 50, ly + 35), "NETWORKS", fill=(85, 92, 102), font=f_sub)

    # PA-3410 badge
    badge_x0 = _x_mm_to_px(-209.0)
    badge_x1 = _x_mm_to_px(-165.0)
    draw.rounded_rectangle([badge_x0, 128, badge_x1, 168], radius=5, fill=(36, 42, 50))
    draw.text((badge_x0 + 16, 134), "PA-3410", fill=(245, 248, 252), font=f_model)

    # Small hex intake vent below badge
    _draw_hex_grid(draw, badge_x0, 178, badge_x1, 234, radius=6.5, fill=(42, 46, 52), outline=(170, 176, 184))

    # Port labels along top and bottom of port bay
    # Ports 1-8 (4 cols: X = -146.5, -131.0, -115.5, -100.0 mm)
    rj45_a_xs = [-146.5, -131.0, -115.5, -100.0]
    rj45_a_lbls = ["1/2", "3/4", "5/6", "7/8"]
    for xm, lbl in zip(rj45_a_xs, rj45_a_lbls):
        px = _x_mm_to_px(xm)
        draw.text((px - 14, 30), lbl, fill=(32, 38, 46), font=f_lbl_sm)
        # Small yellow dot indicator above Port 1
        if lbl == "1/2":
            draw.rectangle([px - 22, 214, px + 22, 230], fill=(245, 198, 20))
            draw.text((px - 14, 216), "ZTP", fill=(25, 25, 25), font=f_lbl_tiny)

    # Ports 9-12 (2 cols: X = -78.5, -63.0 mm)
    for xm, lbl in zip([-78.5, -63.0], ["9/10", "11/12"]):
        px = _x_mm_to_px(xm)
        draw.text((px - 18, 30), lbl, fill=(32, 38, 46), font=f_lbl_sm)

    # Label under RJ-45 group
    draw.text((_x_mm_to_px(-125.0), 215), "10M/100M/1G/2.5G/5G/10G", fill=(65, 72, 82), font=f_lbl_tiny)

    # Ports 13-22: 10x SFP/SFP+ (5 cols: X = -42.0, -27.5, -13.0, +1.5, +16.0 mm)
    sfp_xs = [-42.0, -27.5, -13.0, 1.5, 16.0]
    sfp_lbls = ["13/14", "15/16", "17/18", "19/20", "21/22"]
    green_sfp = (26, 158, 72)
    for xm, lbl in zip(sfp_xs, sfp_lbls):
        px = _x_mm_to_px(xm)
        draw.text((px - 20, 30), lbl, fill=(32, 38, 46), font=f_lbl_xs)
        # Green SFP+ up/down triangles
        draw.polygon([(px - 12, 218), (px - 6, 208), (px, 218)], fill=green_sfp)
        draw.polygon([(px + 2, 208), (px + 14, 208), (px + 8, 218)], fill=green_sfp)
    draw.text((_x_mm_to_px(-20.0), 222), "SFP / SFP+ 10G", fill=(20, 125, 58), font=f_lbl_tiny)

    # Ports 23-26: 4x SFP28 25G (2 cols: X = +35.5, +50.0 mm)
    teal_25g = (0, 145, 165)
    for xm, lbl in zip([35.5, 50.0], ["23/24", "25/26"]):
        px = _x_mm_to_px(xm)
        draw.text((px - 20, 30), lbl, fill=(0, 110, 128), font=f_lbl_xs)
        draw.polygon([(px - 10, 218), (px - 4, 208), (px + 2, 218)], fill=teal_25g)
        draw.polygon([(px + 4, 208), (px + 16, 208), (px + 10, 218)], fill=teal_25g)
    draw.text((_x_mm_to_px(31.0), 222), "SFP28 25G", fill=(0, 110, 128), font=f_lbl_tiny)

    # HSCI (X = +68.5 mm)
    px_hsci = _x_mm_to_px(68.5)
    draw.text((px_hsci - 16, 30), "HSCI", fill=(32, 38, 46), font=f_lbl_xs)
    draw.rectangle([px_hsci - 16, 212, px_hsci + 16, 226], fill=(45, 52, 62))
    draw.text((px_hsci - 13, 214), "HA2", fill=(235, 240, 245), font=f_lbl_tiny)

    # HA1-A / 1-B (X = +88.5 mm)
    px_ha = _x_mm_to_px(88.5)
    draw.text((px_ha - 24, 30), "1-A / 1-B", fill=(32, 38, 46), font=f_lbl_xs)
    draw.text((px_ha - 12, 214), "HA1", fill=(65, 72, 82), font=f_lbl_tiny)

    # MGT / CONSOLE (X = +108.5 mm)
    px_mgt = _x_mm_to_px(108.5)
    draw.text((px_mgt - 16, 30), "MGT", fill=(32, 38, 46), font=f_lbl_xs)
    draw.rectangle([px_mgt - 24, 212, px_mgt + 24, 228], fill=(0, 122, 184))
    draw.text((px_mgt - 21, 214), "CONSOLE", fill=(255, 255, 255), font=f_lbl_tiny)

    # USB / Micro-USB (X = +128.0 mm)
    px_usb = _x_mm_to_px(128.0)
    draw.text((px_usb - 14, 30), "USB", fill=(32, 38, 46), font=f_lbl_xs)
    draw.text((px_usb - 18, 214), "uUSB", fill=(0, 110, 168), font=f_lbl_tiny)

    # 8x Status LEDs cluster labels (X = +143..+169 mm)
    led_x0 = _x_mm_to_px(142.0)
    led_x1 = _x_mm_to_px(170.0)
    draw.rounded_rectangle([led_x0, 26, led_x1, H - 26], radius=6, fill=(44, 50, 58), outline=(120, 128, 138), width=2)
    led_left = ["SVC", "PWR", "STAT", "HA"]
    led_right = ["TEMP", "ALM", "FAN", "PS1/2"]
    for i, (ll, lr) in enumerate(zip(led_left, led_right)):
        yy = 48 + i * 44
        draw.text((led_x0 + 8, yy), ll, fill=(225, 232, 238), font=f_lbl_tiny)
        draw.text((led_x0 + 72, yy), lr, fill=(225, 232, 238), font=f_lbl_tiny)

    # System Drive Cover (480GB SSD) (X = +174..+214 mm)
    ssd_x0 = _x_mm_to_px(174.0)
    ssd_x1 = _x_mm_to_px(214.0)
    draw.rounded_rectangle([ssd_x0, 26, ssd_x1, H - 26], radius=6, fill=(208, 214, 222), outline=(115, 122, 132), width=3)
    draw.text((ssd_x0 + 14, 42), "SYSTEM DRIVE", fill=(36, 42, 50), font=f_lbl_sm)
    draw.text((ssd_x0 + 14, 62), "480GB ENTERPRISE SSD", fill=(78, 86, 96), font=f_lbl_tiny)
    _draw_hex_grid(draw, ssd_x0 + 14, 88, ssd_x1 - 14, 178, radius=6.0, fill=(52, 58, 66), outline=(165, 172, 180))
    draw.text((ssd_x0 + 16, 192), "LOCK / RELEASE", fill=(52, 58, 66), font=f_lbl_tiny)

    out_path = OUT_DIR / "front_bezel_albedo.png"
    img.save(out_path, "PNG")
    return out_path


def gen_ztp_cap() -> Path:
    W, H = 512, 512
    img = Image.new("RGB", (W, H), (248, 206, 22))
    draw = ImageDraw.Draw(img)

    # Border & warning stripe feel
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
    """2048x2048 atlas:
    - Left/Main PCB region: u in [0.0, 1.0], v in [0.0, 0.65] (image y: 716..2048) -> mainboard FR-4 PCB
    - Top-left UV island:   u in [0.02, 0.48], v in [0.68, 0.98] (image y: 40..655) -> PAN-SP3-3410 12-CORE NGFW SoC
    - Top-mid UV island:    u in [0.50, 0.78], v in [0.68, 0.98] (image y: 40..655) -> PAN-SW26X 25G/10G SWITCH ASIC
    - Top-right UV island:  u in [0.80, 0.98], v in [0.68, 0.98] (image y: 40..655) -> 480GB ENTERPRISE SSD label
    """
    W, H = 2048, 2048
    img = Image.new("RGB", (W, H), (14, 58, 38))
    draw = ImageDraw.Draw(img)

    # --- 1. Mainboard FR-4 PCB (y = 700..2048) ---
    rng = random.Random(423410)
    # Subtle PCB weave & copper traces
    for i in range(0, W, 16):
        draw.line([(i, 700), (i, H)], fill=(18, 70, 46), width=1)
    for j in range(700, H, 16):
        draw.line([(0, j), (W, j)], fill=(18, 70, 46), width=1)

    # High-speed differential SerDes trace buses (copper-green lighter tint)
    trace_c = (38, 122, 76)
    gold_c = (212, 175, 72)
    silk_c = (224, 232, 226)
    for bus in range(18):
        x_start = 120 + bus * 92
        y_start = 1920
        y_mid = 1480 + (bus % 4) * 35
        x_end = x_start + rng.randint(-120, 120)
        for lane in range(4):
            off = lane * 7
            draw.line(
                [(x_start + off, y_start), (x_start + off, y_mid), (x_end + off, y_mid - 160), (x_end + off, 920)],
                fill=trace_c,
                width=2,
            )

    # Horizontal DDR4 & PCIe buses
    for lane in range(28):
        yy = 960 + lane * 14
        draw.line([(160, yy), (1680, yy)], fill=(32, 108, 68), width=2)

    # ENIG gold test pads & via clusters
    for _ in range(420):
        vx = rng.randint(60, W - 60)
        vy = rng.randint(740, H - 60)
        r = rng.choice([3, 4, 5])
        draw.ellipse([vx - r, vy - r, vx + r, vy + r], fill=gold_c, outline=(18, 52, 34))

    # Mounting holes with gold ground rings
    for mx, my in [(110, 790), (1930, 790), (110, 1960), (1930, 1960), (1024, 790), (1024, 1960), (540, 1380), (1500, 1380)]:
        draw.ellipse([mx - 26, my - 26, mx + 26, my + 26], fill=gold_c, outline=(235, 205, 110), width=3)
        draw.ellipse([mx - 12, my - 12, mx + 12, my + 12], fill=(22, 26, 30))

    # PCB silkscreen annotations
    f_silk = _font(FONT_MONO, 24)
    f_silk_lg = _font(FONT_BOLD, 34)
    draw.text((120, 740), "PALO ALTO NETWORKS  PA-3410 MAINBOARD  REV 4.2  PCA-910-003410", fill=silk_c, font=f_silk_lg)
    draw.text((120, 1890), "U1: PAN-SP3-3410 (3MP+9DP)   |   U2: PAN-SW26X 25G/10G   |   J1-J26 FRONT I/O", fill=silk_c, font=f_silk)
    draw.rectangle([160, 860, 920, 1340], outline=silk_c, width=3)
    draw.text((180, 872), "SECURITY SoC ZONE (12-CORE NGFW + 4x DDR4)", fill=silk_c, font=f_silk)
    draw.rectangle([160, 1400, 920, 1820], outline=silk_c, width=3)
    draw.text((180, 1412), "SWITCH ASIC + MULTI-GIG PHY ZONE", fill=silk_c, font=f_silk)

    # --- 2. Top-Left Island: PAN-SP3-3410 12-CORE NGFW SoC (y: 40..655, x: 40..980) ---
    soc_box = [40, 40, 980, 655]
    draw.rounded_rectangle(soc_box, radius=24, fill=(178, 184, 192), outline=(110, 116, 124), width=8)
    draw.rounded_rectangle([68, 68, 952, 627], radius=16, fill=(192, 198, 206), outline=(140, 146, 154), width=4)
    # Pin-1 triangle
    draw.polygon([(88, 595), (140, 595), (88, 543)], fill=(250, 88, 45))
    # Laser-etched dark markings
    f_chip_xl = _font(FONT_BOLD, 56)
    f_chip_lg = _font(FONT_BOLD, 38)
    f_chip_md = _font(FONT_MONO, 30)
    draw.text((110, 112), "paloalto NETWORKS", fill=(45, 50, 58), font=f_chip_lg)
    draw.text((110, 188), "PAN-SP3-3410", fill=(22, 26, 32), font=f_chip_xl)
    draw.text((110, 276), "12-CORE NGFW SoC", fill=(32, 38, 46), font=f_chip_lg)
    draw.text((110, 344), "3x MP  +  9x DP  |  ML-ENGINE", fill=(54, 60, 68), font=f_chip_md)
    draw.text((110, 404), "APP-ID / CONTENT-ID / IPSec HW", fill=(54, 60, 68), font=f_chip_md)
    draw.text((110, 488), "LOT: 2634-A1   7nm FinFET   TAIWAN", fill=(72, 78, 86), font=f_chip_md)
    # 2D data-matrix square
    dm_x, dm_y = 780, 450
    draw.rectangle([dm_x, dm_y, dm_x + 120, dm_y + 120], fill=(35, 40, 46))
    for r in range(8):
        for c in range(8):
            if (r + c * 3 + r * c) % 2 == 0:
                draw.rectangle([dm_x + 8 + c * 13, dm_y + 8 + r * 13, dm_x + 18 + c * 13, dm_y + 18 + r * 13], fill=(205, 210, 216))

    # --- 3. Top-Mid Island: PAN-SW26X 25G/10G SWITCH ASIC (y: 40..655, x: 1024..1596) ---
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

    # --- 4. Top-Right Island: 480GB ENTERPRISE SSD (y: 40..655, x: 1638..2008) ---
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
    # Barcode lines
    for b in range(44):
        bw = 2 if (b * 7) % 3 else 4
        draw.rectangle([1664 + b * 7, 510, 1664 + b * 7 + bw, 595], fill=(24, 28, 34))

    out_path = OUT_DIR / "pcb_chips_albedo.png"
    img.save(out_path, "PNG")
    return out_path


def gen_rear_psu() -> Path:
    """2048x512 rear panel + PSU label atlas:
    - Left/Main rear panel (u in [0.0, 0.62]): honeycomb exhaust vent + ASSEMBLY/SERIAL/CLAIM KEY + ground icon
    - PSU2 label zone (u in [0.64, 0.81]): PS2 450W AC 80+ PLATINUM
    - PSU1 label zone (u in [0.82, 0.99]): PS1 450W AC 80+ PLATINUM
    """
    W, H = 2048, 512
    img = _brushed_metal_bg(W, H, (172, 178, 186), streak=6)
    draw = ImageDraw.Draw(img)

    # Rear honeycomb exhaust array (left half: x = 32..820)
    draw.rounded_rectangle([24, 34, 836, H - 34], radius=10, fill=(154, 160, 168), outline=(96, 102, 110), width=4)
    _draw_hex_grid(draw, 44, 54, 816, H - 54, radius=13.0, fill=(24, 28, 32), outline=(120, 126, 134))

    # Chassis regulatory / serial / claim-key label plate (x = 860..1240)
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

    # Barcode strip
    for b in range(52):
        bw = 2 if (b * 5) % 3 else 4
        draw.rectangle([882 + b * 6, 304, 882 + b * 6 + bw, 344], fill=(20, 24, 28))

    # Earth Ground Icon below label plate
    gx, gy = 1052, 434
    draw.ellipse([gx - 38, gy - 38, gx + 38, gy + 38], outline=(30, 34, 40), width=5)
    draw.line([(gx, gy - 24), (gx, gy + 2)], fill=(30, 34, 40), width=5)
    draw.line([(gx - 22, gy + 2), (gx + 22, gy + 2)], fill=(30, 34, 40), width=5)
    draw.line([(gx - 14, gy + 12), (gx + 14, gy + 12)], fill=(30, 34, 40), width=5)
    draw.line([(gx - 7, gy + 22), (gx + 7, gy + 22)], fill=(30, 34, 40), width=5)
    draw.text((gx + 52, gy - 12), "GND", fill=(28, 32, 38), font=f_val)

    # PSU2 and PSU1 labels (x = 1310..1658 and 1682..2030)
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
