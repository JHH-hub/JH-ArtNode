"""
Image validation, alpha-safe preprocessing, pixel palette extraction,
value (grayscale) distribution analysis, and SSRF-hardened URL fetching.
"""
from __future__ import annotations

import io
import ipaddress
import math
import socket
from urllib.parse import urljoin, urlparse

import httpx
from PIL import Image, UnidentifiedImageError

MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB
Image.MAX_IMAGE_PIXELS = 40_000_000  # Guard against decompression bombs

_ALLOWED_PIL_FORMATS = {"PNG", "JPEG", "WEBP", "BMP", "GIF"}
_FORMAT_TO_MIME = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
    "BMP": "image/bmp",
    "GIF": "image/gif",
}


def _has_alpha(img: Image.Image) -> bool:
    return img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)


def validate_and_preprocess_image(image_bytes: bytes, max_edge: int = 1536) -> tuple[bytes, str, int, int]:
    """
    Validate raw image bytes, composite any transparent background over neutral gray (#808080)
    so sprites/cutouts don't turn pitch-black, resize down to max_edge, and encode as JPEG.
    Returns: (processed_bytes, mime_type, orig_width, orig_height)
    """
    if not image_bytes:
        raise ValueError("Empty image payload")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds 10MB limit")

    try:
        img = Image.open(io.BytesIO(image_bytes))
        fmt = (img.format or "").upper()
        if fmt not in _ALLOWED_PIL_FORMATS:
            raise ValueError(f"Unsupported image format: {fmt or 'unknown'}")
        img.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as e:
        raise ValueError(f"Invalid or corrupted image: {e}") from e

    orig_w, orig_h = img.size

    if _has_alpha(img):
        rgba = img.convert("RGBA")
        neutral_bg = Image.new("RGBA", rgba.size, (128, 128, 128, 255))
        rgb = Image.alpha_composite(neutral_bg, rgba).convert("RGB")
    elif img.mode != "RGB":
        rgb = img.convert("RGB")
    else:
        rgb = img

    if max(rgb.size) > max_edge:
        rgb.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=88, optimize=True)
    return buf.getvalue(), "image/jpeg", orig_w, orig_h


def _opaque_rgb_sample(image_bytes: bytes, sample_size: int = 160) -> tuple[Image.Image, list[tuple[int, int, int]]]:
    """Return thumbnail image and list of opaque RGB tuples (ignoring alpha < 128)."""
    img = Image.open(io.BytesIO(image_bytes))
    img.load()
    img.thumbnail((sample_size, sample_size), Image.Resampling.LANCZOS)

    if _has_alpha(img):
        rgba = img.convert("RGBA")
        raw_px = rgba.get_flattened_data() if hasattr(rgba, "get_flattened_data") else rgba.getdata()
        opaque_pixels = [(r, g, b) for (r, g, b, a) in raw_px if a >= 128]
        if not opaque_pixels:
            return rgba.convert("RGB"), []
        side = max(1, int(math.ceil(math.sqrt(len(opaque_pixels)))))
        padded = opaque_pixels + [opaque_pixels[-1]] * (side * side - len(opaque_pixels))
        sample_img = Image.new("RGB", (side, side))
        sample_img.putdata(padded)
        return sample_img, opaque_pixels

    rgb = img.convert("RGB")
    raw_px = rgb.get_flattened_data() if hasattr(rgb, "get_flattened_data") else rgb.getdata()
    return rgb, list(raw_px)


def extract_palette(image_bytes: bytes, num_colors: int = 6) -> list[dict]:
    """
    Extract top dominant colors from opaque pixels using MEDIANCUT quantization.
    Returns list of {"hex": "#RRGGBB", "ratio": float, "rgb": [r, g, b]}.
    """
    try:
        sample_img, opaque_pixels = _opaque_rgb_sample(image_bytes)
        if not opaque_pixels:
            return []
        quantized = sample_img.quantize(colors=num_colors, method=Image.Quantize.MEDIANCUT)
        raw_palette = quantized.getpalette() or []
        counts = quantized.getcolors(maxcolors=num_colors + 4) or []
        total = sum(c for c, _ in counts) or 1

        results = []
        for count, idx in sorted(counts, key=lambda x: x[0], reverse=True):
            base = idx * 3
            if base + 2 >= len(raw_palette):
                continue
            r, g, b = raw_palette[base], raw_palette[base + 1], raw_palette[base + 2]
            results.append(
                {
                    "hex": f"#{r:02X}{g:02X}{b:02X}",
                    "ratio": round(count / total, 3),
                    "rgb": [r, g, b],
                }
            )
            if len(results) >= num_colors:
                break
        return results
    except Exception:
        return []


def compute_value_stats(image_bytes: bytes) -> dict:
    """
    Compute grayscale luminance distribution (shadow/midtone/highlight) for artist Value Check.
    """
    try:
        _, opaque_pixels = _opaque_rgb_sample(image_bytes)
        if not opaque_pixels:
            return {
                "shadow_ratio": 0.0,
                "midtone_ratio": 0.0,
                "highlight_ratio": 0.0,
                "mean": 0.0,
                "std": 0.0,
                "key_label": "未知",
            }
        lums = [0.299 * r + 0.587 * g + 0.114 * b for (r, g, b) in opaque_pixels]
        n = len(lums)
        shadows = sum(1 for v in lums if v < 85)
        highlights = sum(1 for v in lums if v > 170)
        midtones = n - shadows - highlights
        mean = sum(lums) / n
        variance = sum((v - mean) ** 2 for v in lums) / n
        std = math.sqrt(variance)

        if mean < 90:
            key_label = "低调暗画面 (Low-Key)"
        elif mean > 165:
            key_label = "高调明亮 (High-Key)"
        else:
            key_label = "中调均衡 (Mid-Key)"

        return {
            "shadow_ratio": round(shadows / n, 3),
            "midtone_ratio": round(midtones / n, 3),
            "highlight_ratio": round(highlights / n, 3),
            "mean": round(mean, 1),
            "std": round(std, 1),
            "key_label": key_label,
        }
    except Exception:
        return {
            "shadow_ratio": 0.0,
            "midtone_ratio": 0.0,
            "highlight_ratio": 0.0,
            "mean": 0.0,
            "std": 0.0,
            "key_label": "未知",
        }


def is_safe_public_url(url: str) -> str:
    """
    Validate URL scheme (http/https only) and ensure resolved IPs are public
    (blocking loopback, private LAN, link-local, metadata, multicast, reserved).
    """
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme or 'none'}")
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("URL missing hostname")

    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)

    # Check literal IP directly first
    try:
        ip_obj = ipaddress.ip_address(hostname)
        ips = [ip_obj]
    except ValueError:
        try:
            infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        except socket.gaierror as e:
            raise ValueError(f"DNS resolution failed for {hostname}: {e}") from e
        ips = []
        for info in infos:
            addr_str = info[4][0].split("%")[0]
            ips.append(ipaddress.ip_address(addr_str))

    if not ips:
        raise ValueError("No IP addresses resolved")

    for ip in ips:
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            raise ValueError(f"Blocked non-public target address: {ip}")

    return url.strip()


async def safe_fetch_image(url: str, max_bytes: int = MAX_IMAGE_BYTES, timeout: float = 15.0) -> tuple[bytes, str]:
    """
    Safely download a public image URL with SSRF redirect checks, streaming size cap,
    and Pillow magic-bytes verification.
    """
    current_url = is_safe_public_url(url)
    max_redirects = 3

    async with httpx.AsyncClient(follow_redirects=False, timeout=timeout) as client:
        for _ in range(max_redirects + 1):
            is_safe_public_url(current_url)
            async with client.stream(
                "GET",
                current_url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ArtNode/2.0"},
            ) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    loc = resp.headers.get("location")
                    if not loc:
                        raise ValueError("Redirect response missing Location header")
                    current_url = urljoin(current_url, loc)
                    continue

                if resp.status_code >= 400:
                    raise ValueError(f"Remote server returned HTTP {resp.status_code}")

                content_len = resp.headers.get("content-length")
                if content_len and content_len.isdigit() and int(content_len) > max_bytes:
                    raise ValueError("Remote image exceeds 10MB limit")

                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes(65536):
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("Remote image exceeds 10MB limit")
                    chunks.append(chunk)

                data = b"".join(chunks)
                try:
                    img = Image.open(io.BytesIO(data))
                    fmt = (img.format or "").upper()
                    img.verify()
                except Exception as e:
                    raise ValueError(f"Downloaded content is not a valid image: {e}") from e

                if fmt not in _ALLOWED_PIL_FORMATS:
                    raise ValueError(f"Unsupported remote image format: {fmt or 'unknown'}")

                return data, _FORMAT_TO_MIME[fmt]

    raise ValueError("Too many redirects")
