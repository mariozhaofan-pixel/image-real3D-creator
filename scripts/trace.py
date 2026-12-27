"""由兩組消失線或現有相機反投影取點，將像素輪廓拉成立體網格。"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np


def numeric(value, shape, label):
    a = np.asarray(value)
    if (a.dtype.kind not in "iuf" or len(a.shape) != len(shape)
            or any(k is not None and n != k for n, k in zip(a.shape, shape))
            or not np.isfinite(a).all()):
        raise ValueError(f"{label} 應為維度 {shape} 的有限數值")
    return a.astype(float)


def scalar(value, label, positive=False):
    x = float(numeric(value, (), label))
    if positive and x <= 0:
        raise ValueError(f"{label} 必須為正數")
    return x


def unit(v):
    return v / np.linalg.norm(v)


def cross2(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def vanishing(lines):
    # Homogeneous intersection in a centred, normalized image. Parallel lines
    # remain usable for orientation when the lens is known.
    _, s, vt = np.linalg.svd(lines, full_matrices=len(lines) == 2)
    if s[1] < s[0] * 1e-6:
        raise ValueError("消失線重合或間距太小，請改取相距較遠的邊")
    return vt[-1]


def focal(a, b):
    if abs(a[2] * b[2]) < 1e-8:
        raise ValueError("消失點近無窮遠，請提供已知 lens_mm 或改用斜拍圖")
    square = -(a[:2] @ b[:2]) / (a[2] * b[2])
    if square <= 0:
        raise ValueError("兩組消失線無實數焦距解，檢查正交關係或裁切")
    return float(np.sqrt(square))


def solve_axes(data, size, tol, warnings):
    w = size[0]
    center = size / 2
    groups, vps, details = [], [], {}
    for axis in "xy":
        samples = numeric(data["lines"][axis], (None, 2, 2), f"lines.{axis}")
        if len(samples) < 2:
            raise ValueError(f"{axis} 軸至少需要兩條直線")
        if len(samples) == 2:
            warnings.append(f"{axis} 軸只有兩條線，請另取一條校驗")
        delta = samples[:, 1] - samples[:, 0]
        lengths = np.linalg.norm(delta, axis=1)
        if lengths.min() < 2:
            raise ValueError(f"{axis} 軸線段過短")
        if lengths.min() < w * .05:
            warnings.append(f"{axis} 軸含短線，盡量延長標線")
        mid = (samples.mean(axis=1) - center) / w
        # Longer measured segments constrain the angle more precisely.
        line = np.column_stack((-delta[:, 1], delta[:, 0], cross2(mid, delta)))
        vp = vanishing(line)
        toward = vp[:2] - vp[2] * mid
        miss = abs(cross2(unit_rows(toward), delta)) / 2
        if miss.max() > tol:
            warnings.append(f"{axis} 軸線段與共同消失點的端點偏差超標")
        groups.append(line)
        vps.append(vp)
        details[axis] = {"endpoint_errors_px": miss.tolist()}

    if "lens_mm" in data:
        f = scalar(data["lens_mm"], "lens_mm", True) / 36
    else:
        f = focal(*vps)
        if any(abs(v[2]) < .1 for v in vps):
            warnings.append("消失點過遠，焦距容易受端點誤差影響")
        for i, lines in enumerate(groups):
            if len(lines) < 3:
                continue
            try:
                trials = [focal(vanishing(np.delete(lines, j, axis=0)), vps[1-i])
                          for j in range(len(lines))]
                details["xy"[i]]["leave_one_out_mm"] = [t * 36 for t in trials]
                if max(abs(t / f - 1) for t in trials) > .05:
                    warnings.append(f"少一條 {'xy'[i]} 軸線就會改變焦距超過 5%，請核實")
            except ValueError:
                warnings.append(f"{'xy'[i]} 軸移去一條線會失去有效解，請增補直線")
    if not 8 <= f * 36 <= 200:
        warnings.append("焦距超出常用範圍，檢查線組、畸變和主點")

    # Blender camera coordinates have +Y up and -Z forward.
    a, b = [unit(np.array([u, -v, -f*q])) for u, v, q in vps]
    deviation = float(np.degrees(np.arcsin(np.clip(abs(a @ b), 0, 1))))
    if deviation > 10:
        raise ValueError("焦距與水平線組不符，兩軸偏離正交超過 10°")
    if deviation > 1:
        warnings.append("指定焦距下兩軸偏離正交超過 1°")
    u, _, vt = np.linalg.svd(np.column_stack((a, b)), full_matrices=False)
    x, y = (u @ vt).T
    sign = scalar(data.get("x_sign", 1), "x_sign")
    if sign not in (1, -1):
        raise ValueError("x_sign 必須是 1 或 -1")
    if x[0] * sign < 0:
        x = -x
    if np.cross(x, y)[1] < 0:
        y = -y
    rotation = np.stack((x, y, np.cross(x, y)))
    origin = numeric(data["origin"], (2,), "origin")
    dx, dy = (origin - center) / w
    direction = unit(rotation @ [dx, -dy, -f])
    if direction[2] >= -1e-6:
        raise ValueError("地面原點在地平線上或上方，請重取地面落點")
    if direction[2] > -.05:
        warnings.append("地面原點太靠近地平線，機距不穩")
    height = scalar(data.get("height_m", 1.6), "height_m", True)
    if "height_m" not in data or data.get("height_measured") is not True:
        warnings.append(f"相機高度按 {height:g} 米試算，世界尺寸待實測")
    matrix = np.eye(4)
    matrix[:3, :3] = rotation
    matrix[:3, 3] = direction * (height / direction[2])
    for axis, (x, y, z) in zip("xyz", rotation):
        details.setdefault(axis, {})["vp_px"] = (
            None if abs(z) < 1e-9 else (center + f*w*np.array([x, -y]) / -z).tolist())
    details.update(orthogonality_error_deg=deviation, height_m=height,
                   focal_source="given" if "lens_mm" in data else "estimated")
    return matrix, f*36, details


def unit_rows(v):
    lengths = np.linalg.norm(v, axis=1)
    if lengths.min() < 1e-10:
        raise ValueError("消失點與線段中點過近，請換一條邊")
    return v / lengths[:, None]


def validate_loop(points):
    """Reject collapsed edges, doubled-back vertices and non-adjacent crossings."""
    n = len(points)
    if n < 3:
        raise ValueError("輪廓至少要有三個頂點")
    edges = np.roll(points, -1, axis=0) - points
    if np.linalg.norm(edges, axis=1).min() < 1e-6:
        raise ValueError("輪廓包含重合點")
    for i, p in enumerate(points):
        a, b = edges[i-1], edges[i]
        if abs(cross2(a, b)) < 1e-8 and a @ b < 0:
            raise ValueError("輪廓邊折返重疊")
        for j in range(i+2, n):
            if i == 0 and j == n-1:
                continue
            q = points[j]
            c = edges[j]
            if np.any(np.maximum(p, p+b) < np.minimum(q, q+c)) or np.any(
                    np.maximum(q, q+c) < np.minimum(p, p+b)):
                continue
            if (cross2(b, q-p) * cross2(b, q+c-p) <= 0 and
                    cross2(c, p-q) * cross2(c, p+b-q) <= 0):
                raise ValueError("輪廓自交，請沿邊界依序取點，洞口分件處理")
    if abs(cross2(points, edges).sum()) < 1e-6:
        raise ValueError("輪廓面積過小")


def extruded(name, material, xyz, axis, depth):
    n = len(xyz)
    offset = np.eye(3)[axis] * depth
    normal = np.cross(xyz - xyz[0], np.roll(xyz, -1, axis=0) - xyz[0]).sum(axis=0)
    if abs(normal[axis]) < 1e-10 or abs(depth) < 1e-6:
        raise ValueError(f"{name} 厚度或底面面積過小")
    faces = [list(reversed(range(n))), list(range(n, 2*n))]
    for i in range(n):
        j = (i+1) % n
        faces.append([i, j, n+j, n+i])
    if normal @ offset < 0:
        faces = [face[::-1] for face in faces]
    return {"name": name, "material": material,
            "vertices": np.vstack((xyz, xyz+offset)).tolist(), "faces": faces}


def records(data, key, field="id"):
    seen = set()
    for record in data.get(key, []):
        name = record[field]
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError(f"{key} 的 {field} 必須是唯一非空字串")
        seen.add(name)
        yield name, record


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def trace(data, directory=Path(".")):
    warnings = []
    if sum(k in data for k in ("lines", "camera", "camera_file")) != 1:
        raise ValueError("lines、camera、camera_file 三選一")
    src = read(directory / data["camera_file"]) if "camera_file" in data else data
    size = numeric([data.get(k, src.get(k)) for k in ("width", "height")], (2,), "畫幅")
    if (size < 1).any() or (size % 1).any():
        raise ValueError("畫幅像素必須為正整數")
    w, h = map(int, size)
    center = size / 2
    tol = scalar(data.get("threshold_px", max(2, .002 * np.linalg.norm(size))), "threshold_px", True)
    if "lines" in data:
        matrix, lens, details = solve_axes(data, size, tol, warnings)
    else:
        if (src.get("width", w), src.get("height", h)) != (w, h):
            raise ValueError("camera_file 畫幅不一致，請先換算像素座標")
        camera = src["camera"]
        matrix = numeric(camera["matrix_world"], (4, 4), "matrix_world")
        r = matrix[:3, :3]
        if not (np.allclose(r.T @ r, np.eye(3), atol=1e-5) and np.linalg.det(r) > 0
                and np.allclose(matrix[3], [0, 0, 0, 1])):
            raise ValueError("相機矩陣需為右手正交的 Blender 世界矩陣")
        if (camera.get("sensor_width_mm", 36) != 36 or camera.get("shift_x")
                or camera.get("shift_y") or camera.get("sensor_fit", "HORIZONTAL") != "HORIZONTAL"):
            raise ValueError("相機僅支援中心主點、水平片寬 36 mm")
        lens = scalar(camera["lens_mm"], "lens_mm", True)
        details = {"focal_source": "camera"}
        if src.get("status", "ok") != "ok" or src.get("warnings"):
            warnings.append("來源相機尚有警示，請核對其解算記錄")
    f = lens * w / 36
    rot, eye = matrix[:3, :3], matrix[:3, 3]
    # The horizon is where the camera ray's world-space vertical component vanishes.
    x, y, z = rot[2]
    line = np.array([x, -y, y*center[1] - x*center[0] - z*f])
    length = np.hypot(x, y)
    details["horizon_line_px"] = (line/length).tolist() if length > 1e-9 else None
    details["optical_elevation_deg"] = float(np.degrees(np.arcsin(np.clip(-z, -1, 1))))
    fov = np.degrees(2*np.arctan(size/(2*f)))

    def unproject(record, uv, label):
        plane = record["plane"]
        if not isinstance(plane, dict) or len(plane) != 1 or next(iter(plane)) not in ("x", "y", "z"):
            raise ValueError(f"{label} 須指定一個 x、y 或 z 常數平面")
        key = next(iter(plane))
        axis = "xyz".index(key)
        value = scalar(plane[key], key)
        if (uv < 0).any() or (uv > size).any():
            warnings.append(f"{label} 有畫幅外推算點")
        rays = unit_rows(np.column_stack((uv-center, np.full(len(uv), f)))) * [1, -1, -1]
        rays = rays @ rot.T
        grazing = np.min(abs(rays[:, axis]))
        if grazing < 1e-8:
            raise ValueError(f"{label} 射線平行指定平面")
        if grazing < .035:
            warnings.append(f"{label} 有近乎平行平面的射線，深度誤差易放大")
        t = (value - eye[axis]) / rays[:, axis]
        if t.min() <= 0:
            raise ValueError(f"{label} 射線與指定平面的交點不在相機前方")
        result = eye + rays * t[:, None]
        result[:, axis] = value
        return axis, result

    checks, picks, meshes = [], [], []
    for label, p in records(data, "checks"):
        xyz = numeric(p["xyz"], (3,), label)
        uv = numeric(p["uv"], (2,), label)
        x, y, z = rot.T @ (xyz-eye)
        pred = center + f*np.array([x, -y]) / -z if z < -1e-8 else None
        err = float(np.linalg.norm(pred-uv)) if pred is not None else None
        if err is None or err > tol:
            warnings.append(f"保留點 {label} 在鏡後或偏差超過 {tol:.2f} px")
        checks.append({"id": label, "uv": uv.tolist(), "xyz": xyz.tolist(),
                       "predicted_uv": None if pred is None else pred.tolist(), "error_px": err})
    if len({tuple(p["xyz"]) for p in checks}) < 2:
        warnings.append("獨立保留點不足兩個，請跨深度驗證尺度與機位")
    for label, p in records(data, "picks"):
        uv = numeric(p["uv"], (2,), label)
        _, xyz = unproject(p, uv[None, :], label)
        picks.append({"id": label, "uv": uv.tolist(), "plane": p["plane"], "xyz": xyz[0].tolist()})
    for label, p in records(data, "profiles", "name"):
        uv = numeric(p["uv"], (None, 2), label)
        if len(uv) and np.linalg.norm(uv[0]-uv[-1]) < 1e-6:
            uv = uv[:-1]
        validate_loop(uv)
        axis, xyz = unproject(p, uv, label)
        if not isinstance(p["material"], str) or not p["material"].strip():
            raise ValueError(f"{label} 需指定材質名")
        meshes.append(extruded(label, p["material"], xyz, axis, scalar(p["extrude"], "extrude")))
    return {"width": w, "height": h, "status": "review" if warnings else "ok", "warnings": warnings,
            "camera": {"matrix_world": matrix.tolist(), "lens_mm": lens, "sensor_width_mm": 36},
            "intrinsics": {"sensor_fit": "HORIZONTAL", "principal_px": center.tolist(),
                           "focal_px": f, "hfov_deg": float(fov[0]), "vfov_deg": float(fov[1])},
            "calibration": details, "threshold_px": tol, "checks": checks, "picks": picks,
            "meshes": meshes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="新建的 JSON 檔")
    args = parser.parse_args()
    try:
        result = trace(read(args.input), args.input.parent)
        encoded = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)
        with args.out.open("x", encoding="utf-8") as file:
            file.write(encoded + "\n")
        print(json.dumps({"status": result["status"], "lens_mm": result["camera"]["lens_mm"],
                          "meshes": len(result["meshes"]), "warnings": len(result["warnings"])}))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, np.linalg.LinAlgError) as exc:
        print(f"trace: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
