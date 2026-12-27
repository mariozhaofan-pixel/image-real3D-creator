"""Apply explicit, ordered edits to a disposable Blender scene. No file I/O."""
import math

import bpy
from mathutils import Euler, Matrix, Vector


_POSE = {"location", "move", "rotation_deg", "dimensions_m"}
_PBR = {
    "rgb": "Base Color", "roughness": "Roughness", "metallic": "Metallic",
    "ior": "IOR", "transmission": "Transmission Weight", "coat_weight": "Coat Weight",
    "coat_roughness": "Coat Roughness", "emission_rgb": "Emission Color",
    "emission_strength": "Emission Strength",
}
_MULTIPLY = {"tint_rgb": "Base Color", "roughness_scale": "Roughness"}


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _fields(spec, allowed):
    _require(isinstance(spec, dict) and spec, "expected a non-empty object")
    unknown = set(spec) - allowed
    _require(not unknown, f"unsupported field(s): {sorted(unknown)}")


def _number(x, key, low=0, high=math.inf):
    _require(type(x) in (int, float) and math.isfinite(x) and low <= x <= high,
             f"{key} requires a finite number in [{low}, {high}]")
    return float(x)


def _xyz(values, key, low=-math.inf, high=math.inf):
    _require(isinstance(values, list) and len(values) == 3, f"{key} requires three numbers")
    return [_number(x, key, low, high) for x in values]


def _close(actual, expected, key):
    if isinstance(expected, list):
        for a, b in zip(actual, expected, strict=True):
            _close(a, b, key)
    else:
        _require(math.isfinite(actual) and math.isclose(actual, expected, rel_tol=2e-6, abs_tol=2e-6),
                 f"{key} did not take effect: requested {expected}, got {actual}")


def _rows(matrix):
    return [list(row) for row in matrix]


def _pose(obj):
    matrix = obj.matrix_world
    out = {"matrix_world": _rows(matrix), "location": list(matrix.translation)}
    if matrix.to_3x3().normalized().is_orthogonal and matrix.to_3x3().determinant() > 0:
        out["rotation_deg"] = [math.degrees(v) for v in matrix.to_euler("XYZ")]
    if obj.type == "MESH":
        out["dimensions_m"] = list(obj.dimensions)
    return out


def _transform(obj, edit, before, after):
    _require(not obj.animation_data and not obj.constraints and not obj.rigid_body,
             "bake animation, constraints or simulation before moving this object")
    _require(not obj.children, "transforming this parent would move other objects")
    _require(not obj.parent or obj.parent_type == "OBJECT", "unsupported parenting type")
    _require(not ("move" in edit and "location" in edit), "choose move or location")
    _require("pivot" not in edit or ("location" not in edit and
             ("rotation_deg" in edit or "dimensions_m" in edit)),
             "pivot requires rotation_deg or dimensions_m and cannot accompany location")
    before.update(_pose(obj))
    original = obj.matrix_world.copy()
    target = original.copy()
    if "rotation_deg" in edit:
        _require("rotation_deg" in before, "cannot set world rotation on a sheared or reflected basis")
        angles = _xyz(edit["rotation_deg"], "rotation_deg")
        rotation = Euler([math.radians(math.remainder(x, 360)) for x in angles], "XYZ")
        target = Matrix.LocRotScale(original.translation, rotation, original.to_scale())
    if "dimensions_m" in edit:
        _require(obj.type == "MESH", "dimensions_m requires a mesh")
        size = _xyz(edit["dimensions_m"], "dimensions_m", 0)
        current = before["dimensions_m"]
        _require(min(size) > 0 and min(current) > 0, "need three nonzero mesh dimensions")
        factors = [s / c for s, c in zip(size, current)]
        target = target @ Matrix.Diagonal((*factors, 1))
    if "pivot" in edit:
        pivot = Vector(_xyz(edit["pivot"], "pivot"))
        target.translation = pivot + target.to_3x3() @ original.to_3x3().inverted() @ (
            original.translation - pivot)
    if "move" in edit:
        target.translation += Vector(_xyz(edit["move"], "move"))
    if "location" in edit:
        target.translation = _xyz(edit["location"], "location")
    # Blender's location and rotation_euler are parent-relative. Assign and read
    # the world matrix instead. A parent can make some world poses impossible.
    obj.matrix_world = target
    bpy.context.view_layer.update()
    after.update(_pose(obj))
    _close(after["matrix_world"], _rows(target), "matrix_world")
    if "dimensions_m" in edit:
        _close(after["dimensions_m"], size, "dimensions_m")


def _surface(mat):
    nt = mat.node_tree
    _require(nt and not mat.animation_data and not nt.animation_data,
             f"{mat.name} needs a static material node tree")
    output = nt.get_output_node("CYCLES")
    links = output.inputs["Surface"].links if output and not output.mute else []
    shader = links[0].from_node if len(links) == 1 and not links[0].is_muted else None
    _require(shader and shader.type == "BSDF_PRINCIPLED" and not shader.mute,
             f"{mat.name} needs a Principled BSDF directly connected to the active Cycles Surface")
    return shader


def _multiply(nt, socket, name, value):
    color = name == "tint_rgb"
    node = nt.nodes.new("ShaderNodeMixRGB" if color else "ShaderNodeMath")
    node.label = "SRM " + name
    node.location = (socket.node.location.x - 230, socket.node.location.y - (0 if color else 250))
    if color:
        node.blend_type = "MULTIPLY"
        node.inputs[0].default_value = 1
        node.inputs[2].default_value = (*value, 1)
        incoming = node.inputs[1]
    else:
        node.operation = "MULTIPLY"
        node.use_clamp = True
        node.inputs[1].default_value = value
        incoming = node.inputs[0]
    nt.links.new(socket.links[0].from_socket, incoming)
    nt.links.new(node.outputs[0], socket)
    _require(socket.is_linked and socket.links[0].from_node == node, f"failed to connect {name}")
    return list(node.inputs[2].default_value[:3]) if color else node.inputs[1].default_value


def _adjust(mat, cfg, before, after):
    _fields(cfg, _PBR.keys() | _MULTIPLY.keys())
    _require(not ({"rgb", "tint_rgb"} <= cfg.keys() or {"roughness", "roughness_scale"} <= cfg.keys()),
             "choose either a constant or a multiplier per socket")
    shader = _surface(mat)
    for key, v in cfg.items():
        color = key.endswith("rgb")
        if color:
            value = _xyz(v, key, 0, 1)
        elif key in ("emission_strength", "roughness_scale", "ior"):
            value = _number(v, key, 1 if key == "ior" else 0)
        else:
            value = _number(v, key, 0, 1)
        if key in _MULTIPLY:
            socket = shader.inputs[_MULTIPLY[key]]
            _require(socket.is_linked and not socket.links[0].is_muted,
                     f"{key} requires a linked input. Set the constant directly.")
            link = socket.links[0]
            before[key] = {"node": link.from_node.name, "output": link.from_socket.identifier}
            after[key] = _multiply(mat.node_tree, socket, key, value)
        else:
            socket = shader.inputs[_PBR[key]]
            _require(not socket.is_linked, f"{key} has a linked input. Keep its texture or edit the graph.")
            before[key] = list(socket.default_value[:3]) if color else socket.default_value
            socket.default_value = (*value, socket.default_value[3]) if color else value
            after[key] = list(socket.default_value[:3]) if color else socket.default_value
        _close(after[key], value, key)


def _material(obj, edit, before, after):
    _require(obj.type == "MESH", "material edits require a mesh")
    _require("material" not in edit or "pbr" not in edit, "use separate material and pbr edits")
    slots = obj.material_slots
    _require(len(slots) <= 1 or "slot" in edit, "specify slot for a multi-material mesh")
    index = edit.get("slot", 0)
    _require(type(index) is int and 0 <= index < max(len(slots), 1), "invalid slot index")
    _require(any(p.material_index == index for p in obj.data.polygons), f"unused slot {index}")
    old = slots[index].material if slots else None
    before.update(slot=index, material=old.name if old else None)
    if "material" in edit:
        name = edit["material"]
        mat = bpy.data.materials.get(name) if isinstance(name, str) and name.strip() else None
        _require(mat and not mat.library, f"local material not found: {name!r}")
    else:
        _require(old and not old.library, "pbr requires an existing local material")
        mat = old.copy()
        try:
            _adjust(mat, edit["pbr"], before.setdefault("pbr", {}), after.setdefault("pbr", {}))
        except Exception:
            bpy.data.materials.remove(mat)
            raise
    if not slots:
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        obj.data.materials.append(mat)
    else:
        # The slot belongs to the object. Keep shared geometry and all sibling
        # slots intact even when two slots originally used the same material.
        slots[index].link = "OBJECT"
        slots[index].material = mat
    _require(obj.material_slots[index].material == mat, "material assignment failed")
    after.update(slot=index, material=mat.name)


def _light(obj, cfg, before, after):
    _require(obj.type == "LIGHT", "light requires a light object")
    data = obj.data
    _require(not data.animation_data, "bake light animation first")
    allowed = {"energy": "energy", "rgb": "color"}
    if data.type in ("POINT", "SPOT"):
        allowed["radius_m"] = "shadow_soft_size"
    if data.type == "AREA":
        allowed["size_m"] = "size"
        if data.shape in ("RECTANGLE", "ELLIPSE"):
            allowed["size_y_m"] = "size_y"
    if data.type == "SUN":
        allowed["angle_deg"] = "angle"
    if data.type == "SPOT":
        allowed.update(spot_size_deg="spot_size", spot_blend="spot_blend")
    _fields(cfg, allowed.keys())
    if data.users > 1:
        obj.data = data = data.copy()
    for key, v in cfg.items():
        attr = allowed[key]
        if key == "rgb":
            value = _xyz(v, key, 0, 1)
            read = list
        elif key.endswith("_deg"):
            value = math.radians(_number(v, key, 1 if key == "spot_size_deg" else 0, 180))
            read = math.degrees
        else:
            value = _number(v, key, 0, 1 if key == "spot_blend" else math.inf)
            _require(not key.startswith("size") or value > 0, f"{key} must be positive")
            read = float
        before[key] = read(getattr(data, attr))
        setattr(data, attr, value)
        after[key] = read(getattr(data, attr))
        _close(after[key], v, key)


def _one(scene, edit):
    _fields(edit, _POSE | {"object", "pivot", "slot", "material", "pbr", "light", "hide_render"})
    name = edit.get("object")
    obj = scene.objects.get(name) if isinstance(name, str) and name.strip() else None
    _require(obj and obj.name == name, f"object not found: {name!r}")
    _require(obj.type in ("MESH", "LIGHT"), "only meshes and lights are supported")
    _require(not obj.library and not obj.data.library and len(obj.users_scene) == 1,
             "make the object local to this scene first")
    _require(obj.mode == "OBJECT" and obj.name in bpy.context.view_layer.objects,
             "target must be in Object Mode and included in the active view layer")
    _require("slot" not in edit or "material" in edit or "pbr" in edit, "slot needs material or pbr")
    _require("pivot" not in edit or _POSE.intersection(edit), "pivot needs a transform")
    before, after = {}, {}
    if _POSE.intersection(edit):
        _transform(obj, edit, before, after)
    if "material" in edit or "pbr" in edit:
        _material(obj, edit, before, after)
    if "hide_render" in edit:
        _require(not obj.animation_data, "bake object animation before changing render visibility")
        _require(type(edit["hide_render"]) is bool, "hide_render requires true or false")
        before["hide_render"] = obj.hide_render
        obj.hide_render = edit["hide_render"]
        after["hide_render"] = obj.hide_render
    if "light" in edit:
        _require(not obj.hide_render, "light is disabled. Use native lighting or set hide_render to false.")
        _light(obj, edit["light"], before.setdefault("light", {}), after.setdefault("light", {}))
    _require(after, "no edit requested")
    bpy.context.view_layer.update()
    return {"object": name, "type": obj.type, "before": before, "after": after}


def apply_edits(scene, changes: list[dict]) -> list[dict]:
    """Stop on the first invalid change. Discard the worker scene on failure."""
    _require(isinstance(changes, list), "edits must be an array")
    if not changes:
        return []
    _require(scene == bpy.context.scene and math.isclose(scene.unit_settings.scale_length, 1, abs_tol=1e-6),
             "edits require the active metre-scale scene")
    bpy.context.view_layer.update()
    records = []
    for index, edit in enumerate(changes):
        try:
            records.append(_one(scene, edit))
        except (ValueError, TypeError, RuntimeError, KeyError, OverflowError) as exc:
            name = edit.get("object") if isinstance(edit, dict) else None
            raise ValueError(f"edits[{index}] {name!r}: {exc}") from exc
    return records
