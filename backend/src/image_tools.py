import os
import uuid
import zipfile
from typing import List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

PLATFORM_PRESETS = {
    "instagram_post": (1080, 1080),
    "instagram_story": (1080, 1920),
    "linkedin_post": (1200, 627),
    "x_post": (1200, 675),
    "youtube_thumbnail": (1280, 720),
}

# Search common Windows font locations
FONT_SEARCH_PATHS = [
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/calibrib.ttf",
    "C:/Windows/Fonts/calibri.ttf",
    "C:/Windows/Fonts/verdanab.ttf",
    "C:/Windows/Fonts/verdana.ttf",
]


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Tries to load a real TrueType font, falls back gracefully."""
    candidates = FONT_SEARCH_PATHS if bold else FONT_SEARCH_PATHS[1::2]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except IOError:
                continue
    # Last resort: pillow's bundled default font (tiny but always works)
    return ImageFont.load_default(size=size)


def create_platform_pack(image_path: str, presets: List[str]) -> Tuple[List[str], str]:
    """
    Creates resized versions of the image using center-crop cover logic.
    Returns (generated_image_paths, zip_archive_path).
    """
    if not os.path.exists(image_path):
        raise FileNotFoundError("Source image not found.")

    img = Image.open(image_path)
    base_dir = os.path.dirname(image_path)
    session_id = uuid.uuid4().hex[:8]
    pack_dir = os.path.join(base_dir, f"pack_{session_id}")
    os.makedirs(pack_dir, exist_ok=True)

    generated_files = []

    for preset in presets:
        if preset not in PLATFORM_PRESETS:
            continue

        target_w, target_h = PLATFORM_PRESETS[preset]
        img_ratio = img.width / img.height
        target_ratio = target_w / target_h

        crop_box: tuple[float, float, float, float]
        if img_ratio > target_ratio:
            # Image is wider — crop sides
            new_width = int(target_ratio * img.height)
            offset = (img.width - new_width) / 2
            crop_box = (offset, 0, img.width - offset, img.height)
        else:
            # Image is taller — crop top/bottom
            new_height = int(img.width / target_ratio)
            offset = (img.height - new_height) / 2
            crop_box = (0, offset, img.width, img.height - offset)

        cropped = img.crop(crop_box)
        resized = cropped.resize((target_w, target_h), Image.Resampling.LANCZOS)

        out_path = os.path.join(pack_dir, f"{preset}.png")
        resized.save(out_path)
        generated_files.append(out_path)

    # Create ZIP
    zip_path = os.path.join(base_dir, f"platform_pack_{session_id}.zip")
    with zipfile.ZipFile(zip_path, "w") as zf:
        for f in generated_files:
            zf.write(f, os.path.basename(f))

    return generated_files, zip_path


def add_text_overlay(
    image_path: str,
    heading: str,
    subheading: Optional[str] = None,
    position: str = "bottom",  # "top" | "center" | "bottom"
    font_size: int = 80,
    text_color: str = "#FFFFFF",
    add_backplate: bool = True,
    backplate_opacity: int = 170,  # 0-255
    text_shadow: bool = True,
) -> str:
    """Adds a clean, professional text overlay to the image and saves a new version."""
    if not os.path.exists(image_path):
        raise FileNotFoundError("Source image not found.")

    img = Image.open(image_path).convert("RGBA")
    W, H = img.size

    # Auto-scale font size relative to image width (default 80 is tuned for 1024px)
    scale = W / 1024
    scaled_main_size = max(30, int(font_size * scale))
    scaled_sub_size = max(20, int(scaled_main_size * 0.5))

    font_main = _load_font(scaled_main_size, bold=True)
    font_sub = _load_font(scaled_sub_size, bold=False)

    # Fit exact copy before measuring its centered layout.
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    for text, size, bold in ((heading, scaled_main_size, True), (subheading, scaled_sub_size, False)):
        if not text:
            continue
        fitted = _load_font(size, bold=bold)
        while size > 8 and probe.textlength(text.replace("\n", " "), font=fitted) > W * 0.88:
            size = max(8, int(size * 0.85))
            fitted = _load_font(size, bold=bold)
        if bold:
            scaled_main_size, font_main = size, fitted
        else:
            font_sub = fitted
    bbox_main = probe.textbbox((0, 0), heading, font=font_main)
    w_main: float = bbox_main[2] - bbox_main[0]
    h_main: float = bbox_main[3] - bbox_main[1]

    w_sub: float = 0
    h_sub: float = 0
    if subheading:
        bbox_sub = probe.textbbox((0, 0), subheading, font=font_sub)
        w_sub = bbox_sub[2] - bbox_sub[0]
        h_sub = bbox_sub[3] - bbox_sub[1]

    gap = int(scaled_main_size * 0.35)
    total_text_w = max(w_main, w_sub)
    total_text_h = h_main + (gap + h_sub if subheading else 0)

    # --- Determine Y position ---
    pad = int(H * 0.07)  # 7% of image height as margin from edge
    block_y: float
    if position == "top":
        block_y = pad
    elif position == "center":
        block_y = (H - total_text_h) // 2
    else:  # bottom (default)
        block_y = H - total_text_h - pad

    block_x = (W - total_text_w) // 2

    # --- Draw backplate on a separate layer ---
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d_overlay = ImageDraw.Draw(overlay)

    if add_backplate:
        bp_pad_x = int(scaled_main_size * 0.8)
        bp_pad_y = int(scaled_main_size * 0.4)
        rx0 = block_x - bp_pad_x
        ry0 = block_y - bp_pad_y
        rx1 = block_x + total_text_w + bp_pad_x
        ry1 = block_y + total_text_h + bp_pad_y
        radius = int(scaled_main_size * 0.3)

        # Rounded rectangle backplate
        d_overlay.rounded_rectangle([rx0, ry0, rx1, ry1], radius=radius, fill=(0, 0, 0, backplate_opacity))

    img = Image.alpha_composite(img, overlay)

    # --- Draw text layer ---
    txt_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(txt_layer)

    # Text shadow for extra legibility
    shadow_offset = max(2, int(scaled_main_size * 0.03))
    if text_shadow:
        d.text(
            (block_x + (total_text_w - w_main) // 2 + shadow_offset, block_y + shadow_offset),
            heading,
            font=font_main,
            fill=(0, 0, 0, 180),
        )

    # Main heading
    d.text((block_x + (total_text_w - w_main) // 2, block_y), heading, font=font_main, fill=text_color)

    # Subheading
    if subheading:
        sub_y = block_y + h_main + gap
        if text_shadow:
            d.text(
                (block_x + (total_text_w - w_sub) // 2 + shadow_offset, sub_y + shadow_offset),
                subheading,
                font=font_sub,
                fill=(0, 0, 0, 180),
            )
        d.text((block_x + (total_text_w - w_sub) // 2, sub_y), subheading, font=font_sub, fill=text_color)

    out = Image.alpha_composite(img, txt_layer).convert("RGB")
    out_path = image_path.replace(".png", f"_text_{uuid.uuid4().hex[:6]}.png")
    out.save(out_path, quality=95)

    return out_path


def remove_image_background(image_path: str) -> str:
    """Removes the background from an image using rembg."""
    if not os.path.exists(image_path):
        raise FileNotFoundError("Source image not found.")

    try:
        from rembg import remove
    except ImportError:
        raise ImportError("rembg package is not installed.")

    img = Image.open(image_path)
    output_img = remove(img)

    out_path = image_path.replace(".png", f"_nobg_{uuid.uuid4().hex[:6]}.png")
    output_img.save(out_path, format="PNG")

    return out_path
