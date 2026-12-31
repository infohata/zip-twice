#!/usr/bin/env python3
"""Render clip.mp4 from the recorded measurements using Pillow and FFmpeg."""
import json, math, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
D = json.loads((ROOT / "data.json").read_text())
R = D["datasets"]["books"]["results"]["zip"]
W, H, FPS, DURATION = 1280, 720, 30, 24
BG = "#111d1c"
INK = "#f3f3e9"
MUTED = "#a9bbb4"
GRID = "#304541"
TEAL = "#6bd6bd"
ORANGE = "#f1a075"
PURPLE = "#b5a4ff"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
cache = {}

def font(size, kind="regular"):
    key = size, kind
    if key not in cache:
        cache[key] = ImageFont.truetype({"regular": FONT, "bold": BOLD, "mono": MONO}[kind], size)
    return cache[key]

def clamp(x):
    return max(0.0, min(1.0, x))

def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)

def mix(a, b, t):
    aa = tuple(int(a[i:i+2], 16) for i in (1, 3, 5))
    bb = tuple(int(b[i:i+2], 16) for i in (1, 3, 5))
    return tuple(round(x + (y-x)*t) for x, y in zip(aa, bb))

def text(d, xy, s, size=24, fill=INK, kind="regular", anchor="la"):
    d.text(xy, s, font=font(size, kind), fill=fill, anchor=anchor)

def base(section):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    text(d, (64, 38), "WHY CAN'T YOU KEEP ZIPPING A ZIP?", 18, TEAL, "bold")
    text(d, (W-64, 38), section, 18, MUTED, anchor="ra")
    text(d, (64, 678), "Measured " + D["measured_at"][:10] + "  |  Five Project Gutenberg books  |  ZIP (Python zipfile, level 6)", 16, MUTED)
    return im, d

def sizes(t):
    im, d = base("1 / 3")
    text(d, (64, 82), "Compress the compressed file. Again.", 43, kind="bold")
    text(d, (64, 143), "Each round compresses the output of the previous round.", 24, MUTED)
    left, right, top, bottom = 112, 1216, 224, 562
    maxv = 8_000_000
    for v in range(0, 9, 2):
        y = bottom - (bottom-top) * v*1_000_000/maxv
        d.line((left, y, right, y), fill=GRID, width=1)
        text(d, (left-14, y), str(v), 17, MUTED, anchor="rm")
    text(d, (left-14, top-18), "MB", 16, MUTED, anchor="rs")
    gw = (right-left) / len(R)
    starts = [0.2, 1.7] + [3.6 + i*0.48 for i in range(7)]
    visible = 0
    for i, x in enumerate(R):
        p = ease((t-starts[i])/0.85)
        cx = left + gw*(i+.5)
        label = "Original" if i == 0 else f"Round {i}"
        text(d, (cx, bottom+17), label, 21, INK if p else MUTED, anchor="ma")
        if p <= 0:
            continue
        visible = i
        bw = 78
        y = bottom - (bottom-top)*x["size"]/maxv*p
        col = MUTED if i == 0 else TEAL if i == 1 else PURPLE
        d.rounded_rectangle((cx-bw/2, y, cx+bw/2, bottom), radius=5, fill=col)
        if p >= .98:
            text(d, (cx, y-12), f'{x["size"]/1e6:.3f}', 22, INK, "bold", "ms")
    if t < 3.6:
        caption = f'{R[0]["size"]:,} bytes of books' if visible == 0 else f'Round 1: {R[0]["size"]:,} → {R[1]["size"]:,} bytes'
    else:
        caption = f'Round 2: {R[2]["size"]:,} bytes (+{R[2]["delta"]:,}). Later rounds stay almost flat.'
    text(d, (W/2, 637), caption, 25, INK, anchor="ma")
    return im

F = [[v/R[r]["size"] for v in R[r]["histogram"]] for r in range(3)]

def histogram(t):
    im, d = base("2 / 3")
    text(d, (64, 82), "What happens to the patterns?", 43, kind="bold")
    if t < 11.0:
        a, b, p = 0, 0, 0
    elif t < 13.5:
        a, b, p = 0, 1, ease((t-11.0)/2.5)
    elif t < 16.7:
        a, b, p = 1, 1, 0
    elif t < 17.7:
        a, b, p = 1, 2, ease(t-16.7)
    else:
        a, b, p = 2, 2, 0
    transitioning = a != b and 0 < p < 1
    state = b if p > .5 else a
    vals = [x+(y-x)*p for x, y in zip(F[a], F[b])]
    label = ["Original text", "After ZIP round 1", "After ZIP round 2"][state]
    col = TEAL if state == 0 else PURPLE
    if transitioning:
        label = f"Compressing: round {b}"
        col = mix(TEAL if a == 0 else PURPLE, PURPLE, p)
    text(d, (112, 158), label, 29, col, "bold")
    if transitioning:
        entropy = f"Entropy: {R[a]['entropy']:.4f} → {R[b]['entropy']:.4f} bits/byte"
    else:
        entropy = f"Entropy: {R[state]['entropy']:.4f} / 8 bits per byte"
    text(d, (1216, 158), entropy, 25, INK, anchor="ra")
    left, right, top, bottom = 112, 1216, 222, 545
    zoom = ease((t-14.2)/1.3)
    maxf = .20 + (.006-.20)*zoom
    for j in range(5):
        v = maxf*j/4
        y = bottom-(bottom-top)*j/4
        d.line((left, y, right, y), fill=GRID, width=1)
        tick = f"{v*100:.0f}%" if zoom == 0 else f"{v*100:.2f}%"
        text(d, (left-12, y), tick, 16, MUTED, anchor="rm")
    bw = (right-left)/256
    for i, v in enumerate(vals):
        if v > 0:
            x = left+i*bw
            y = bottom-(bottom-top)*v/maxf
            d.rectangle((x, min(y, bottom-1), x+bw-1, bottom-1), fill=col)
    if zoom > 0:
        text(d, (1216, top+12), "Vertical axis zoomed in", 21, ORANGE, "bold", "ra")
    for i in [0, 64, 128, 192, 255]:
        text(d, (left+(i+.5)*bw, bottom+12), str(i), 17, MUTED, anchor="mt")
    text(d, ((left+right)/2, bottom+36), "Byte value (0–255)     •     Height = share of all bytes", 18, MUTED, anchor="ma")
    if state == 0:
        caption = "Text favors spaces and letters."
    elif state == 1:
        caption = "After one round, byte values are spread almost evenly."
    else:
        caption = "Round 2 looks much the same. All the information is still there."
    text(d, (W/2, 627), caption, 26, INK, anchor="ma")
    return im

def ending(t):
    im, d = base("3 / 3")
    text(d, (W/2, 132), "After round 1, it's already noise.", 58, TEAL, "bold", "ma")
    text(d, (W/2, 222), "Reversible noise: unzip it and you get every byte back.", 28, INK, anchor="ma")
    cards = [
        ("Original", f'{R[0]["size"]:,}', MUTED),
        ("ZIP round 1", f'{R[1]["size"]:,}', TEAL),
        ("ZIP round 8", f'{R[8]["size"]:,}', PURPLE),
    ]
    for i, (label, value, col) in enumerate(cards):
        x = 90+i*380
        d.rounded_rectangle((x, 320, x+340, 480), radius=16, fill="#1c2d2a", outline=GRID, width=1)
        text(d, (x+170, 340), label, 23, MUTED, anchor="ma")
        text(d, (x+170, 383), value, 43, col, "bold", "ma")
        text(d, (x+170, 440), "bytes", 19, MUTED, anchor="ma")
    text(d, (W/2, 535), "No lossless compressor can shrink every possible file.", 29, INK, anchor="ma")
    text(d, (W/2, 580), "There aren't enough shorter files to go around.", 29, INK, anchor="ma")
    return im

def scene(t):
    if t < 10:
        return sizes(t)
    if t < 19.5:
        return histogram(t)
    return ending(t)

def frame(t):
    im = scene(t)
    for boundary in (10, 19.5):
        if boundary-.3 <= t < boundary:
            # Transition into the first frame of the next scene.
            p = ease((t-(boundary-.3))/.3)
            im = Image.blend(im, scene(boundary), p)
    d = ImageDraw.Draw(im)
    d.rectangle((0, H-5, W*t/DURATION, H), fill=TEAL)
    return im

def main():
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264",
           "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           str(ROOT/"clip.mp4")]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(FPS*DURATION):
        p.stdin.write(frame(i/FPS).tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise SystemExit("FFmpeg failed")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(DURATION/2),
                    "-i", str(ROOT/"clip.mp4"), "-frames:v", "1", str(ROOT/"clip-mid.png")], check=True)

if __name__ == "__main__":
    main()
