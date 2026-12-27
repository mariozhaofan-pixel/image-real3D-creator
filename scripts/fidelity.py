"""Read-only, native-pixel measurements of two upright, same-camera stills."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


def _read(path, expected=None):
    path = Path(path).resolve(strict=True)
    with path.open('rb') as f:
        header = f.read(26)
        f.seek(0)
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    with Image.open(path, formats=('JPEG', 'PNG', 'WEBP')) as im:
        if min(im.size) < 4:
            raise ValueError(f'Need at least 4x4 pixels: {path}')
        if expected and im.size != expected:
            raise ValueError(f'Need matching native sizes, got {expected} and {im.size}')
        if getattr(im, 'n_frames', 1) != 1 or im.getexif().get(274, 1) != 1:
            raise ValueError(f'Use a single upright still (EXIF orientation 1): {path}')
        if im.mode == 'CMYK':
            raise ValueError('Use an RGB working copy with the intended display transform')
        bits = header[24] if im.format == 'PNG' else 8
        icc = im.info.get('icc_profile')
        info = dict(path=str(path), sha256=digest, format=im.format, mode=im.mode,
                    source_bits=bits, decoder='Pillow',
                    icc_sha256=hashlib.sha256(icc).hexdigest() if icc else None,
                    gamma=im.info.get('gamma'), srgb_intent=im.info.get('srgb'),
                    chromaticity=im.info.get('chromaticity'))
        # Pillow normally strips the low byte of multichannel 16-bit PNGs.
        native = bits == 16 and im.mode in ('RGB', 'RGBA')
        if native:
            try:
                import cv2
            except ImportError:
                native = False
        if not native:
            if bits == 16 and ('transparency' in im.info or im.mode == 'RGBA'):
                raise ValueError('Use opaque RGB16 PNG or install opencv-python for exact alpha checks')
            if 'transparency' in im.info or im.mode in ('RGBA', 'LA', 'PA'):
                pixels = np.asarray(im.convert('RGBA'))
            elif im.mode in ('RGB', 'L', 'I;16', 'I;16B'):
                pixels = np.asarray(im)
            else:
                pixels = np.asarray(im.convert('RGB'))
        size = im.size
    im.close()
    if native:
        # A byte mapping also works with Unicode Windows filenames.
        try:
            pixels = cv2.imdecode(np.memmap(path, dtype=np.uint8, mode='r'), cv2.IMREAD_UNCHANGED)
        except cv2.error as exc:
            raise ValueError(f'Could not read 16-bit PNG: {path}') from exc
        if pixels is None or pixels.dtype != np.uint16 or pixels.ndim != 3:
            raise ValueError(f'Expected 16-bit color PNG: {path}')
        info['decoder'] = 'OpenCV unchanged'
    if pixels.shape[:2] != size[::-1]:
        raise ValueError(f'Decoded dimensions changed: {path}')
    info['read_bits'] = pixels.dtype.itemsize * 8
    if pixels.ndim == 2:
        pixels = np.broadcast_to(pixels[..., None], (*pixels.shape, 3))
    if pixels.shape[2] == 4:
        if pixels[:, :, 3].min() != np.iinfo(pixels.dtype).max:
            raise ValueError(f'Use an opaque still, no implicit alpha compositing: {path}')
        pixels = pixels[:, :, :3]
    return (pixels[:, :, ::-1] if native else pixels), info


def _smooth(y, step):
    """Separable [1, 2, 1] / 4 at a given spacing, no subsampling."""
    k = 2 * step
    x = (y[:, :-k] + y[:, k:] + 2*y[:, step:-step]) * .25
    return (x[:-k] + x[k:] + 2*x[step:-step]) * .25


def _moments(image, x0, y0, x1, y1):
    # Halo 1+2+4+8+16. Reflect at the frame edges only, never at grid lines.
    h, w = image.shape[:2]
    l, t, r, b = max(0, x0-31), max(0, y0-31), min(w, x1+31), min(h, y1+31)
    rgb = image[t:b, l:r].astype(np.float32)
    rgb *= 255 / np.iinfo(image.dtype).max
    y = rgb[..., 0]*.2126 + rgb[..., 1]*.7152 + rgb[..., 2]*.0722
    core = rgb[y0-t:y1-t, x0-l:x1-l]
    channels = core.sum(axis=(0, 1), dtype=np.float64)
    chroma = (core.max(axis=2)-core.min(axis=2)).sum(dtype=np.float64)
    del core, rgb
    y = np.pad(y, ((31+t-y0, 31+y1-b), (31+l-x0, 31+x1-r)), mode='reflect')
    raw = y[31:-31, 31:-31]
    low = _smooth(y, 1)
    small = low[30:-30, 30:-30]
    low = _smooth(_smooth(low, 2), 4)
    medium = low[24:-24, 24:-24]
    large = _smooth(_smooth(low, 8), 16)

    def power(v):
        return np.square(v, dtype=np.float64).sum()

    sums = [raw.size, *channels, chroma, raw.sum(dtype=np.float64), power(raw),
            np.count_nonzero(raw <= 2.0001), np.count_nonzero(raw >= 252.9999),
            power(raw-small), power(small-medium), power(medium-large)]
    return np.array(sums), raw


def _stats(sums):
    _, r, g, b, chroma, y, y2, dark, bright, fine, mid, coarse = sums / sums[0]
    return dict(red=r, green=g, blue=b, chroma=chroma, luma=y,
                contrast=np.sqrt(max(0, y2-y*y)), dark_pct=100*dark, bright_pct=100*bright,
                fine_rms=np.sqrt(fine), mid_rms=np.sqrt(mid), coarse_rms=np.sqrt(coarse))


def _flags(a, d, mae):
    rgb = [d[k] for k in ('red', 'green', 'blue')]
    checks = {
        'color_shift': max(rgb)-min(rgb) >= 8,
        'darker': d['luma'] <= -10,
        'brighter': d['luma'] >= 10,
        'low_contrast': d['contrast'] <= -max(4, .25*a['contrast']),
        'high_contrast': d['contrast'] >= max(4, .33*a['contrast']),
        'flat': any(d[k] <= -max(1, .35*a[k]) for k in ('fine_rms', 'mid_rms')),
        'sharp': d['fine_rms'] >= max(1, .5*a['fine_rms']),
        'dark_tail': d['dark_pct'] >= 2,
        'bright_tail': d['bright_pct'] >= 2,
        'check_alignment': mae - abs(d['luma']) >= 20,
    }
    return [k for k, triggered in checks.items() if triggered]


def _region(key, rect, sums, abs_error):
    a, b = (_stats(v) for v in sums)
    delta = {k: b[k]-a[k] for k in a}
    mae = abs_error / sums[0, 0]
    def rounded(d):
        return {k: round(float(v), 5) for k, v in d.items()}
    return dict(id=key, rect=rect, reference=rounded(a), render=rounded(b), delta=rounded(delta),
                mean_abs_luma_error=round(float(mae), 5), flags=_flags(a, delta, mae))


def compare(reference, render):
    """Return a JSON-compatible report. Inputs are file paths. No files are written."""
    a, ref = _read(reference)
    h, w = a.shape[:2]
    b, shot = _read(render, (w, h))
    warnings = [
        'Confirm framing, exposure, display transform and white balance visually. '
        'No registration, resize, ICC conversion or linearization.',
        'Flags locate differences only. Grain, compression, defocus and changed content affect detail.',
    ]
    if any(ref[k] != shot[k] for k in ('icc_sha256', 'gamma', 'srgb_intent', 'chromaticity')):
        warnings.append('Color tags differ or are missing on one side. Check display spaces before judging color.')
    if ref['sha256'] == shot['sha256']:
        warnings.append('Identical input files. Confirm that an independent render was supplied.')
    for item in (ref, shot):
        if item['read_bits'] < item['source_bits']:
            warnings.append(f"Reduced precision for {item['path']}. Install opencv-python for 16-bit color PNG.")
    regions, focus = [], {}
    total = np.zeros((2, 12))
    total_error = 0.
    for j, letter in enumerate('ABCD'):
        for i in range(4):
            key = letter + str(i+1)
            left, top, right, bottom = i*w//4, j*h//4, (i+1)*w//4, (j+1)*h//4
            sums = np.zeros_like(total)
            abs_error = 0.
            # Keep floating-point working sets bounded even on 8K and larger plates.
            for y in range(top, bottom, 256):
                for x in range(left, right, 1024):
                    roi = (x, y, min(x+1024, right), min(y+256, bottom))
                    va, ya = _moments(a, *roi)
                    vb, yb = _moments(b, *roi)
                    sums[0] += va
                    sums[1] += vb
                    abs_error += np.abs(ya-yb).sum(dtype=np.float64)
            total += sums
            total_error += abs_error
            row = _region(key, [left, top, right, bottom], sums, abs_error)
            regions.append(row)
            for flag in row['flags']:
                focus.setdefault(flag, []).append(key)
    return dict(schema='scene-fidelity-1', size=[w, h], reference=ref, render=shot,
                units='Encoded RGB and Rec.709-weighted luma on 0..255. Tails in percent. Delta = render - reference.',
                warnings=warnings, focus=focus, whole=_region('whole', [0, 0, w, h], total, total_error),
                regions=regions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('render', type=Path)
    parser.add_argument('--out', type=Path, required=True, help='New JSON report path')
    args = parser.parse_args()
    if args.out.suffix.lower() != '.json' or args.out.exists():
        parser.error('Choose a new .json file. Existing files are preserved.')
    try:
        report = compare(args.reference, args.render)
        data = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open('x', encoding='utf8') as f:
            f.write(data+'\n')
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        parser.error(str(exc))
    print('16 native regions measured. Review flags:', json.dumps(report['focus']))


if __name__ == '__main__':
    main()
