"""Draw the app icons (a white briefcase on cobalt) into frontend/public.

Run: python3 scripts/make_icons.py   (needs Pillow)
"""

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "frontend" / "public" / "icons"
BLUE, WHITE = (18, 64, 224, 255), (255, 255, 255, 255)


def draw(size: int, maskable: bool) -> Image.Image:
    s = size * 4  # draw large, then downscale for smooth edges
    img = Image.new("RGBA", (s, s), BLUE if maskable else (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if not maskable:
        d.rounded_rectangle([0, 0, s - 1, s - 1], radius=int(s * 0.22), fill=BLUE)
    # Maskable icons keep the art inside the central 80% safe zone.
    k = 0.62 if maskable else 0.72
    w, h = s * k, s * k * 0.66
    x0, y0 = (s - w) / 2, (s - h) / 2 + s * 0.05
    t = s * 0.045
    # Handle
    hw = w * 0.38
    d.rounded_rectangle(
        [s / 2 - hw / 2, y0 - h * 0.28, s / 2 + hw / 2, y0 + t], radius=int(t * 1.6),
        outline=WHITE, width=int(t),
    )
    # Body
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=int(s * 0.06), fill=WHITE)
    # Lid seam and clasp
    seam = y0 + h * 0.38
    d.rectangle([x0, seam - t * 0.35, x0 + w, seam + t * 0.35], fill=BLUE)
    d.rounded_rectangle(
        [s / 2 - t * 1.4, seam - t * 1.2, s / 2 + t * 1.4, seam + t * 1.2],
        radius=int(t * 0.5), fill=BLUE,
    )
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for size in (192, 512):
        draw(size, False).save(OUT / f"icon-{size}.png")
    draw(512, True).save(OUT / "icon-maskable-512.png")
    draw(180, True).convert("RGB").save(OUT / "apple-touch-icon.png")
    draw(32, False).save(OUT.parent / "favicon.png")


if __name__ == "__main__":
    main()
