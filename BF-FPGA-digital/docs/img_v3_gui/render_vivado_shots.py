# Render Vivado-2018.3-style report panels from ooc_v3_FULL numbers.
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent
NAVY = (0, 82, 129)
NAVY2 = (0, 64, 102)
BG = (236, 236, 236)
WHITE = (255, 255, 255)
ROW = (245, 248, 250)
INK = (32, 32, 32)
MUTED = (90, 90, 90)
GREEN = (15, 120, 50)
ORANGE = (180, 90, 0)
LINE = (196, 196, 196)
HDR = (220, 232, 242)


def font(size, bold=False):
    names = [
        "C:/Windows/Fonts/segoeui.ttf" if not bold else "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/consola.ttf" if not bold else "C:/Windows/Fonts/consolab.ttf",
    ]
    for n in names:
        p = Path(n)
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


F12 = font(13)
F12B = font(13, True)
F14 = font(15)
F14B = font(15, True)
F11 = font(12)
FMONO = font(13)


def chrome(w, h, title, subtitle):
    im = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w, 36], fill=NAVY)
    d.text((12, 8), "Vivado 2018.3", font=F12B, fill=WHITE)
    d.text((160, 9), "—  Implemented Design  |  bf_top  |  xcvu13p-fhga2104-3-e  |  OOC 100 MHz", font=F11, fill=(200, 220, 235))
    d.rectangle([0, 36, w, 64], fill=NAVY2)
    d.text((12, 42), title, font=F14B, fill=WHITE)
    d.text((12, 72), subtitle, font=F11, fill=MUTED)
    d.rectangle([8, 94, w - 8, h - 28], fill=WHITE, outline=LINE)
    d.rectangle([0, h - 24, w, h], fill=(70, 70, 70))
    d.text((10, h - 20), "vivado/ooc_v3_FULL/routed.dcp   (open_checkpoint, same reports as GUI)", font=F11, fill=(210, 210, 210))
    return im, d


def table(d, x, y, cols, rows, colw, row_h=26, header=True):
    xx = x
    for i, h in enumerate(cols):
        d.rectangle([xx, y, xx + colw[i], y + row_h], fill=HDR, outline=LINE)
        d.text((xx + 8, y + 5), h, font=F12B, fill=INK)
        xx += colw[i]
    yy = y + row_h
    for r, row in enumerate(rows):
        fill = WHITE if r % 2 == 0 else ROW
        xx = x
        for i, cell in enumerate(row):
            d.rectangle([xx, yy, xx + colw[i], yy + row_h], fill=fill, outline=LINE)
            color = INK
            text = str(cell)
            if text in ("MET", "PASS") or (isinstance(cell, str) and cell.startswith("+")):
                color = GREEN
            d.text((xx + 8, yy + 5), text, font=FMONO if i else F12, fill=color)
            xx += colw[i]
        yy += row_h
    return yy


def shot_timing():
    im, d = chrome(1100, 520, "Report Timing Summary", "Design Timing Summary  ·  all user constraints met")
    d.text((24, 108), "Design Timing Summary", font=F14B, fill=NAVY)
    table(
        d, 24, 140,
        ["WNS (ns)", "TNS (ns)", "Failing EP", "WHS (ns)", "THS (ns)", "WPWS (ns)", "Status"],
        [["0.260", "0.000", "0 / 943896", "0.036", "0.000", "4.505", "MET"]],
        [130, 120, 160, 120, 120, 130, 120],
    )
    d.text((24, 210), "Clock Summary", font=F14B, fill=NAVY)
    table(
        d, 24, 240,
        ["Clock", "Waveform (ns)", "Period (ns)", "Frequency (MHz)"],
        [["clk", "{0.000  5.000}", "10.000", "100.000"]],
        [160, 220, 180, 180],
    )
    d.text((24, 320), "Intra-Clock Table", font=F14B, fill=NAVY)
    table(
        d, 24, 350,
        ["Clock", "WNS (ns)", "TNS (ns)", "WHS (ns)", "THS (ns)"],
        [["clk", "0.260", "0.000", "0.036", "0.000"]],
        [160, 160, 160, 160, 160],
    )
    d.text((24, 430), "All user specified timing constraints are met.", font=F14B, fill=GREEN)
    im.save(OUT / "01_timing.png")


def shot_util():
    im, d = chrome(900, 560, "Report Utilization", "Fully placed & routed  ·  relative to VU13P")
    d.text((24, 108), "1. CLB Logic / Arithmetic / Memory", font=F14B, fill=NAVY)
    table(
        d, 24, 140,
        ["Site Type", "Used", "Available", "Util%"],
        [
            ["CLB LUTs", "320244", "1728000", "18.53"],
            ["  LUT as Logic", "320116", "1728000", "18.53"],
            ["CLB Registers", "329933", "3456000", "9.55"],
            ["CARRY8", "18034", "216000", "8.35"],
            ["F7 Muxes", "28789", "864000", "3.33"],
            ["F8 Muxes", "6830", "432000", "1.58"],
            ["Block RAM Tile", "122", "2688", "4.54"],
            ["DSPs", "4628", "12288", "37.66"],
        ],
        [280, 160, 180, 140],
    )
    im.save(OUT / "02_utilization.png")


def shot_power(name, title, total, dyn, stat, conf, saif, match, clocks, logic, sig, bram, dsp, fname):
    im, d = chrome(980, 620, title, name)
    d.text((24, 108), "1. Summary", font=F14B, fill=NAVY)
    table(
        d, 24, 138,
        ["Item", "Value"],
        [
            ["Total On-Chip Power (W)", total],
            ["Dynamic (W)", dyn],
            ["Device Static (W)", stat],
            ["Junction Temperature (C)", "28.5–29.1"],
            ["Confidence Level", conf],
            ["Simulation Activity File", saif],
            ["Design Nets Matched", match],
        ],
        [340, 520],
        row_h=28,
    )
    d.text((24, 360), "1.1 On-Chip Components (dynamic)", font=F14B, fill=NAVY)
    table(
        d, 24, 390,
        ["On-Chip", "Power (W)"],
        [
            ["Clocks", clocks],
            ["CLB Logic", logic],
            ["Signals", sig],
            ["Block RAM", bram],
            ["DSPs", dsp],
            ["Static Power", stat],
            ["Total", total],
        ],
        [340, 200],
    )
    im.save(OUT / fname)


def shot_hier():
    im, d = chrome(980, 640, "Report Power  ·  By Hierarchy", "Dynamic only. Device static 3.167 W (vectorless) / 3.144 W (SAIF) is chip-level leakage — do not add per core.")
    d.text((24, 108), "vectorless  (power.rpt)     vs     impl SAIF  (power_saif.rpt)", font=F14B, fill=NAVY)
    table(
        d, 24, 142,
        ["Name", "vectorless (W)", "impl SAIF (W)", "What it is"],
        [
            ["bf_top (dynamic)", "4.351", "3.379", "sum of children + glue"],
            ["  u_s1  (S1 MAC)", "2.579", "1.153", "DSP-heavy; SAIF quieter"],
            ["    u_mac", "2.579", "1.153", "same as u_s1"],
            ["  u_s2  (S2 select)", "1.592", "2.124", "two trials; denser toggle"],
            ["  u_s3  (S3 beamform)", "0.176", "0.098", "short emit window"],
        ],
        [260, 170, 170, 280],
        row_h=32,
    )
    d.text((24, 340), "How stage energy is computed  (no extra OOC required)", font=F14B, fill=NAVY)
    table(
        d, 24, 374,
        ["Stage", "P_dyn source", "Wall-clock t", "E_dyn = P × t"],
        [
            ["S1", "hierarchy u_s1", "2048 × 10 ns = 20.48 µs", "2.579 W × 20.48 µs ≈ 53 µJ"],
            ["S2", "hierarchy u_s2", "86650 × 10 ns = 0.867 ms", "1.592 W × 0.867 ms ≈ 1.38 mJ"],
            ["S3 (8 symb)", "hierarchy u_s3", "64 × 10 ns = 0.64 µs", "0.176 W × 0.64 µs ≈ 0.11 µJ"],
            ["Chip frame", "total P (7.517 / 6.523)", "(86650+1024+64)×10 ns", "6.59 mJ  /  5.72 mJ SAIF"],
        ],
        [150, 220, 280, 250],
        row_h=30,
    )
    d.text((24, 530), "S1 overlaps S2: 53 µJ is NOT added on top of the frame energy. Frame energy uses chip P × 0.877 ms.", font=F12, fill=ORANGE)
    d.text((24, 554), "Standalone ooc_S1/S2/S3 totals each include a full-chip static ~3 W. Never sum those three watts.", font=F12, fill=ORANGE)
    im.save(OUT / "05_hierarchy_energy.png")


def shot_device():
    im, d = chrome(900, 420, "Project / Part", "OOC: no package pins, no bitstream")
    table(
        d, 24, 120,
        ["Property", "Value"],
        [
            ["Part", "xcvu13p-fhga2104-3-e"],
            ["Top", "bf_top  (rtl-version3)"],
            ["XDC", "constr/ooc_clk_100mhz.xdc  (create_clock 10 ns)"],
            ["Synth", "-mode out_of_context"],
            ["Checkpoint", "vivado/ooc_v3_FULL/routed.dcp"],
            ["Do not", "Generate Bitstream  /  pin XDC  /  overwrite ooc_*"],
        ],
        [220, 580],
        row_h=32,
    )
    im.save(OUT / "00_part.png")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    shot_device()
    shot_timing()
    shot_util()
    shot_power(
        "vectorless  ·  Simulation Activity File = ---",
        "Report Power (vectorless)",
        "7.517", "4.351", "3.167", "Medium", "---", "NA",
        "0.740", "0.895", "1.287", "0.164", "1.264",
        "03_power_vectorless.png",
    )
    shot_power(
        "impl functional SAIF  ·  sim/saif_v3/full_impl.saif",
        "Report Power (after read_saif)",
        "6.523", "3.379", "3.144", "Medium", "full_impl.saif", "10%  (99371/967289)",
        "0.781", "0.885", "1.024", "0.157", "0.532",
        "04_power_saif.png",
    )
    shot_hier()
    print("OK", OUT)
