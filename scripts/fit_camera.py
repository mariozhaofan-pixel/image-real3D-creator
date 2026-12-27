"""Fit a centered pinhole Blender camera from 3D landmarks and image pixels."""
import argparse
import json
import math
from pathlib import Path
import sys

import cv2
import numpy as np
from scipy.optimize import least_squares


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def read_inputs(data):
    if not isinstance(data, dict):
        raise ValueError("需要 JSON 物件")
    w, h = data.get("width"), data.get("height")
    if any(type(v) is not int or v < 2 for v in (w, h)):
        raise ValueError("width 和 height 必須是影像像素尺寸")
    lens = data.get("lens_mm")
    if lens is not None and (not number(lens) or lens < 1):
        raise ValueError("lens_mm 應為水平片寬 36 mm 的等效焦距，未知時省略")
    if data.get("sensor_width_mm", 36) != 36:
        raise ValueError("請先換算成水平片寬 36 mm 的等效焦距")
    points = data.get("points")
    if not isinstance(points, list) or not points:
        raise ValueError("points 需要一組 3D→2D 對應點")
    ids = set()
    for p in points:
        if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not p["id"].strip() or p["id"] in ids:
            raise ValueError("每個點需要唯一的 id 字串")
        ids.add(p["id"])
        for key, n in (("xyz", 3), ("uv", 2)):
            a = p.get(key)
            if not isinstance(a, list) or len(a) != n or not all(map(number, a)):
                raise ValueError(f'{p["id"]} 的 {key} 需要 {n} 個有限數值')
        if type(p.get("holdout", False)) is not bool:
            raise ValueError("holdout 只能是 true 或 false")
        u, v = p["uv"]
        if not 0 <= u <= w or not 0 <= v <= h:
            raise ValueError(f'{p["id"]} 超出圖面，請確認裁切和影像尺寸')
    xyz = np.array([p["xyz"] for p in points], dtype=float)
    uv = np.array([p["uv"] for p in points], dtype=float)
    fit = np.array([not p.get("holdout", False) for p in points])
    if len(np.unique(xyz, axis=0)) != len(points) or len(np.unique(uv, axis=0)) != len(points):
        raise ValueError("有重複的地標或圖像座標，請選獨立點")
    return w, h, lens, points, xyz, uv, fit


def spread(pts):
    s = np.linalg.svd(pts - pts.mean(axis=0), compute_uv=False)
    if s[0] < 1e-12 or s[1] < s[0] * 1e-4:
        raise ValueError("對應點接近共線，請加入不同方向的地標")
    return s[-1] / s[0]


def seeds(x, uv, w, h, known, planar, tol):
    # Search several focal lengths to avoid fitting a bad depth/focal tradeoff.
    for f in [known] if known else np.geomspace(8, 200, 17):
        fp = w * f / 36
        k = np.array([[fp, 0, w / 2], [0, fp, h / 2], [0, 0, 1.]])
        try:
            _, rs, ts, *_ = cv2.solvePnPGeneric(x, uv, k, None, flags=(
                cv2.SOLVEPNP_IPPE if planar else cv2.SOLVEPNP_SQPNP))
            for r, t in zip(rs, ts):
                yield np.r_[r.ravel(), t.ravel(), [] if known else [np.log(f)]]
        except cv2.error:
            pass
        if len(x) >= 6:
            try:
                ok, r, t, _ = cv2.solvePnPRansac(
                    x, uv, k, None, flags=cv2.SOLVEPNP_EPNP, iterationsCount=180,
                    reprojectionError=tol * (2 if known else 5), confidence=.999)
                if ok:
                    yield np.r_[r.ravel(), t.ravel(), [] if known else [np.log(f)]]
            except cv2.error:
                pass


def rms(errors):
    return float(np.sqrt(np.mean(errors ** 2))) if errors.size else None


def solve(data):
    w, h, known, points, xyz, uv, fit = read_inputs(data)
    minimum = 4 if known else 6
    if fit.sum() < minimum:
        raise ValueError(f"至少需要 {minimum} 個擬合點，不計保留點")
    shape = spread(xyz[fit])
    spread(uv[fit])
    if not known and shape < 1e-4:
        raise ValueError("共面地標不足以可靠估算焦距，請補不同深度的點或指定 lens_mm")
    # Center and normalize coordinates, especially for sets with a remote world origin.
    origin = xyz[fit].mean(axis=0)
    scale = np.linalg.norm(xyz[fit] - origin, axis=1).max()
    x = (xyz - origin) / scale
    tol = max(2., .003 * math.hypot(w, h))
    bounds = (-np.inf, np.inf) if known else (
        np.r_[np.full(6, -np.inf), np.log(8)], np.r_[np.full(6, np.inf), np.log(200)])

    def lens(q):
        return float(known or np.exp(q[6]))

    def project(q):
        camera = x @ cv2.Rodrigues(q[:3])[0].T + q[3:6]
        pixel = camera[:, :2] / camera[:, 2:3].clip(1e-9) * (lens(q) * w / 36) + [w / 2, h / 2]
        return pixel, camera[:, 2]

    def residual(q, mask):
        return (project(q)[0][mask] - uv[mask]).ravel()

    def classify(q):
        pixels, depths = project(q)
        errors = np.linalg.norm(pixels - uv, axis=1)
        return errors, fit & (errors <= tol) & (depths > 0)

    solutions = []
    for start in seeds(x[fit], uv[fit], w, h, known, shape < 1e-6, tol):
        if not np.isfinite(start).all() or (project(start)[1][fit] > 0).sum() < minimum:
            continue
        q = least_squares(residual, start, args=(fit,), bounds=bounds,
                          loss="cauchy", f_scale=tol, max_nfev=100).x
        for _ in range(4):
            _, mask = classify(q)
            if mask.sum() < max(minimum, .6 * fit.sum()):
                break
            opt = least_squares(residual, q, args=(mask,), bounds=bounds, max_nfev=100)
            q = opt.x
            err, new_mask = classify(q)
            if np.array_equal(mask, new_mask):
                if opt.success:
                    solutions.append((-int(mask.sum()), rms(err[mask]), opt))
                break
    if not solutions:
        raise ValueError("沒有足夠一致的前方地標，請核對點位、相機裁切或焦距")
    solutions.sort(key=lambda result: result[:2])
    count, train_rms, best = solutions[0]
    q = best.x
    pred, depths = project(q)
    err, mask = classify(q)
    shape = spread(xyz[mask])
    spread(uv[mask])
    if not known and shape < 1e-4:
        raise ValueError("排除異常點後地標共面，請補不同深度的點或指定 lens_mm")

    warnings = []
    if shape < .025:
        warnings.append("擬合點共面或接近共面，請用面外地標和側視圖檢查深度與姿態")
    if -count < (6 if known else 8):
        warnings.append("擬合點數較少，建議增加獨立地標")
    if np.any(np.ptp(uv[mask], axis=0) < np.array([w, h]) * .25):
        warnings.append("地標覆蓋範圍窄，請補畫面邊緣的點")
    if np.any(fit & ~mask):
        warnings.append("有異常點被排除，請檢查地標對應與模型比例")
    if np.any(depths <= 0):
        warnings.append("部分地標位於相機後方，請核對世界軸向")
    if (~fit).sum() < 2:
        warnings.append("獨立保留點不足兩個，擬合殘差不能代替驗證")
    if np.any(err[~fit & (depths > 0)] > tol):
        warnings.append("保留點偏差超過閾值，檢查地標、鏡頭畸變與遮擋")
    if train_rms > .6 * tol:
        warnings.append("整體擬合誤差偏大，請檢查模型和相機假設")
    if not known and (lens(q) <= 8.05 or lens(q) >= 199.95):
        warnings.append("焦距達到搜尋邊界，請核實水平視角或指定焦距")
    if np.linalg.cond(best.jac) > 1e6:
        warnings.append("解算對微小標註變化敏感，請增加不同景深的地標")
    rot = cv2.Rodrigues(q[:3])[0].T
    position = -rot @ q[3:6]
    for n, score, alt in solutions[1:]:
        if n != count or score > train_rms + .5:
            break
        other = cv2.Rodrigues(alt.x[:3])[0].T
        if (np.linalg.norm(rot - other) > .05 or np.linalg.norm(position + other @ alt.x[3:6]) > .1
                or abs(lens(q) / lens(alt.x) - 1) > .03):
            warnings.append("多組不同機位的擬合殘差相近，請核對機位方向和保留點")
            break

    matrix = np.eye(4)
    matrix[:3, :3] = rot @ np.diag([1., -1., -1.])  # OpenCV +Z forward → Blender -Z
    matrix[:3, 3] = position * scale + origin
    return {
        "status": "review" if warnings else "ok", "warnings": warnings, "width": w, "height": h,
        "camera": {"matrix_world": matrix.tolist(), "lens_mm": lens(q), "sensor_width_mm": 36},
        "intrinsics": {"sensor_fit": "HORIZONTAL", "principal_px": [w / 2, h / 2],
                       "focal_px": lens(q) * w / 36, "focal_source": "given" if known else "estimated"},
        "metrics": {"threshold_px": tol, "inliers": -count, "outliers": int((fit & ~mask).sum()),
                    "holdouts": int((~fit).sum()), "inlier_rms_px": train_rms,
                    "holdout_rms_px": None if np.any(depths[~fit] <= 0) else rms(err[~fit]),
                    "max_error_px": float(err[depths > 0].max())},
        "points": [
            {"id": p["id"], "role": "holdout" if not fit[i] else "inlier" if mask[i] else "outlier",
             "uv": p["uv"], "xyz": p["xyz"], "predicted_uv": pred[i].tolist() if depths[i] > 0 else None,
             "error_px": float(err[i]) if depths[i] > 0 else None, "depth_m": float(depths[i] * scale)}
            for i, p in enumerate(points)
        ]
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", type=Path)
    ap.add_argument("--out", type=Path, required=True, help="new output JSON path")
    args = ap.parse_args()
    try:
        result = solve(json.loads(args.input.read_text(encoding="utf-8-sig")))
        payload = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        with args.out.open("x", encoding="utf-8") as dst:
            dst.write(payload + "\n")
        print(json.dumps({"status": result["status"], **result["metrics"]}))
    except (OSError, ValueError, OverflowError, np.linalg.LinAlgError, cv2.error) as exc:
        print(f"fit_camera: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
