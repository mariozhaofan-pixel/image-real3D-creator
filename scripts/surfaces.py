"""Local mesh and PBR helpers for Blender 5.x build(scene) scripts."""
import hashlib
import json
import math
from pathlib import Path

import bpy


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _file(value):
    path = Path(value).expanduser()
    _require(path.is_absolute(), f"Expected an absolute local path: {value}")
    path = path.resolve(strict=True)
    _require(path.is_file() and path.stat().st_size > 0, f"Empty or invalid file: {path}")
    return path


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def append_asset(scene, blend_path, object_name, *, name=None):
    """Append one independent static mesh from a trusted local .blend."""
    path = _file(blend_path)
    _require(path.suffix.lower() == ".blend", "Expected a local .blend")
    _require(name is None or (name.strip() and name not in scene.objects), "Invalid or taken object name")
    # Ordinary append leaves library_weak_reference paths in Blender 5.3.
    # Localize only this newly opened library, so the master has no such paths.
    previous = set(bpy.data.libraries)
    with bpy.data.libraries.load(str(path), link=True) as (src, dst):
        _require(object_name in src.objects, f"No object {object_name!r} in {path}")
        dst.objects = [object_name]
    obj = dst.objects[0]
    _require(obj and obj.type == "MESH" and obj.data.polygons
             and not obj.parent and not obj.constraints and not obj.animation_data
             and not any(m.type == "ARMATURE" for m in obj.modifiers),
             f"{object_name}: prepare an independent local static mesh first")
    lib = obj.library
    _require(lib and set(bpy.data.libraries) - previous == {lib},
             f"{object_name}: prepare a self-contained source without other linked libraries")
    scene.collection.objects.link(obj)
    obj = obj.make_local()
    for block in reversed(lib.users_id):
        if block.library == lib:
            block.make_local()
    _require(not lib.users_id and not obj.library and not obj.data.library,
             f"{object_name}: unresolved linked dependencies")
    bpy.data.libraries.remove(lib)
    if name:
        obj.name = name
    obj["srm_asset"] = json.dumps(dict(path=str(path), object=object_name, sha256=_digest(path)),
                                  ensure_ascii=False)
    return obj


def _transform(obj, slot):
    _require(obj.type == "MESH" and obj.mode == "OBJECT" and not obj.library and not obj.data.library,
             f"{obj.name}: use a local mesh in Object mode")
    _require(type(slot) is int and 0 <= slot < max(1, len(obj.material_slots))
             and any(p.material_index == slot for p in obj.data.polygons), f"{obj.name}: unused slot {slot}")
    _require(abs(bpy.context.scene.unit_settings.scale_length - 1) < 1e-6, "Use one Blender unit per metre")
    bpy.context.view_layer.update()
    matrix = obj.matrix_world.to_3x3()
    _require(abs(matrix.determinant()) > 0, f"{obj.name}: singular transform")
    return matrix


def _box(mesh, slot, layer, matrix, tile_m):
    # Use face-aligned orthogonal axes in metres, including unapplied object scale.
    normal_matrix = matrix.inverted().transposed()
    for face in mesh.polygons:
        if face.material_index != slot:
            continue
        normal = (normal_matrix @ face.normal).normalized()
        axis = max(range(3), key=lambda i: abs(face.normal[i]))
        tangent = matrix.col[1 if axis == 0 else 0].copy()
        if (axis == 0 and face.normal.x < 0) or (axis == 1 and face.normal.y > 0):
            tangent.negate()
        u = (tangent - normal * tangent.dot(normal)).normalized()
        v = normal.cross(u)
        for i in face.loop_indices:
            pos = matrix @ mesh.vertices[mesh.loops[i].vertex_index].co
            layer.uv[i].vector = (pos.dot(u) / tile_m[0], pos.dot(v) / tile_m[1])


def _measure(mesh, slot, layer, matrix):
    # Solve dP/dU and dP/dV on every triangle, rather than estimating by bounding box.
    lo, hi = [math.inf, math.inf], [0., 0.]
    count = mirrored = 0
    skew = 0.
    for tri in mesh.loop_triangles:
        if tri.material_index != slot:
            continue
        a, b, c = (mesh.vertices[i].co for i in tri.vertices)
        x, y = matrix @ (b-a), matrix @ (c-a)
        p, q, r = (layer.uv[i].vector for i in tri.loops)
        (s, t), (u, v) = q-p, r-p
        det = s*v - t*u
        _require(abs(det) > 0 and x.cross(y).length > 0,
                 f"{mesh.name}: collapsed UV or geometry at face {tri.polygon_index}")
        du, dv = (v*x - t*y)/det, (s*y - u*x)/det
        for i, length in enumerate((du.length, dv.length)):
            _require(0 < length < math.inf, f"{mesh.name}: invalid UV scale")
            lo[i], hi[i] = min(lo[i], length), max(hi[i], length)
        skew = max(skew, abs(du.normalized().dot(dv.normalized())))
        count += 1
        mirrored += det < 0
    _require(count, f"{mesh.name}: no surface triangles")
    return dict(triangles=count, mirrored_uv=mirrored, mirrored_object=matrix.determinant() < 0,
                tile_min_m=lo, tile_max_m=hi, max_abs_uv_cosine=skew)


def _image(path, space):
    digest = _digest(path)
    for image in bpy.data.images:
        if (image.get("srm_path") == str(path) and image.get("srm_sha256") == digest
                and image.colorspace_settings.name == space and image.packed_file and not image.is_dirty):
            return image
    image = bpy.data.images.load(str(path), check_existing=False)
    _require(min(image.size) > 0 and image.source == "FILE", f"Unreadable single image: {path}")
    image.colorspace_settings.name = space
    image.pack()
    _require(image.packed_file and image.packed_file.size > 0, f"Packing failed: {path}")
    image["srm_path"], image["srm_sha256"] = str(path), digest
    return image


def _graph(mat, images, cfg):
    tree = mat.node_tree
    tree.nodes.clear()
    link = tree.links.new

    def node(kind, x, y, label=""):
        n = tree.nodes.new("ShaderNode" + kind)
        n.location, n.label = (x, y), label
        return n

    def invert(value, y, label):
        n = node("Math", -755, y, label)
        n.operation = "SUBTRACT"
        n.inputs[0].default_value = 1.
        link(value, n.inputs[1])
        return n.outputs[0]

    output = node("OutputMaterial", 370, 380)
    bsdf = node("BsdfPrincipled", 0, 380)
    link(bsdf.outputs["BSDF"], output.inputs["Surface"])
    bsdf.inputs["Roughness"].default_value = cfg["roughness"]
    bsdf.inputs["Metallic"].default_value = cfg["metallic"]
    uv = node("UVMap", -1570, 330)
    uv.uv_map = cfg["uv"]
    channels = {}
    rows = {"basecolor": 700, "ao": 375, "arm": 300, "roughness": 50, "gloss": 50,
            "metallic": -275, "normal": -600, "height": -960}
    for key, image in images.items():
        tex = node("TexImage", -1310, rows[key], key)
        tex.image, tex["srm_role"] = image, key
        link(uv.outputs["UV"], tex.inputs["Vector"])
        channels[key] = tex.outputs["Color"]
    if "arm" in channels:
        split = node("SeparateColor", -965, 310, "AO / Roughness / Metallic")
        link(channels["arm"], split.inputs[0])
        for i, key in enumerate(("ao", "roughness", "metallic")):
            channels[key] = split.outputs[i]
    if "gloss" in channels:
        channels["roughness"] = invert(channels["gloss"], 65, "1 - gloss")
    for key in ("roughness", "metallic"):
        if key in channels:
            link(channels[key], bsdf.inputs[key.title()])
    color = channels["basecolor"]
    if "ao" in channels:
        mix = node("MixRGB", -450, 610, "Cavity weight")
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = cfg["ao_strength"]
        link(color, mix.inputs[1])
        link(channels["ao"], mix.inputs[2])
        color = mix.outputs[0]
    link(color, bsdf.inputs["Base Color"])
    normal = None
    if "normal" in channels:
        data = channels["normal"]
        if cfg["normal_y"] == "DX":
            split = node("SeparateColor", -985, -480)
            join = node("CombineColor", -550, -480, "DirectX to OpenGL")
            link(data, split.inputs[0])
            link(split.outputs[0], join.inputs[0])
            link(invert(split.outputs[1], -650, "1 - green"), join.inputs[1])
            link(split.outputs[2], join.inputs[2])
            data = join.outputs[0]
        n = node("NormalMap", -340, -480)
        n.space, n.uv_map = "TANGENT", cfg["uv"]
        n.inputs["Strength"].default_value = cfg["normal_strength"]
        link(data, n.inputs["Color"])
        normal = n.outputs["Normal"]
    if "height" in channels:
        bump = node("Bump", -310, -805, "Fine relief (m)")
        bump.inputs["Distance"].default_value = cfg["height_m"]
        link(channels["height"], bump.inputs["Height"])
        if normal is not None:
            link(normal, bump.inputs["Normal"])
        normal = bump.outputs["Normal"]
    if normal is not None:
        link(normal, bsdf.inputs["Normal"])


def apply_pbr(obj, name, maps, *, tile_m, uv="BOX", slot=0, source="", wettable=False,
              normal_y=None, normal_strength=1., height_m=None, ao_strength=.25,
              roughness=.55, metallic=0., color_space="sRGB"):
    """Replace one used slot. Named UV layers are measured but never rescaled."""
    matrix = _transform(obj, slot)
    allowed = {"basecolor", "normal", "roughness", "metallic", "height", "ao", "arm", "gloss"}
    _require(name.strip() and "basecolor" in maps and not set(maps)-allowed,
             f"Provide a material name and basecolor. Unknown channels: {set(maps)-allowed}")
    _require(not ("arm" in maps and {"roughness", "metallic", "ao", "gloss"}.intersection(maps))
             and not {"gloss", "roughness"}.issubset(maps), "Conflicting PBR channels")
    _require(len(tile_m) == 2 and all(0 < m < math.inf for m in tile_m), "Use positive tile_m=(U,V)")
    _require("normal" not in maps or normal_y in ("GL", "DX"), "Declare normal_y='GL' or 'DX'")
    _require("height" not in maps or (height_m is not None and 0 < height_m < math.inf),
             "Declare a positive height_m for the bump range")
    _require(all(0 <= n <= 1 for n in (roughness, metallic, ao_strength))
             and 0 <= normal_strength < math.inf, "Invalid shader weights")
    paths = {k: _file(v) for k, v in maps.items()}
    images = {k: _image(p, color_space if k == "basecolor" else "Non-Color") for k, p in paths.items()}
    mesh = obj.data
    if mesh.users > 1:
        mesh = obj.data = mesh.copy()
    if uv == "BOX":
        layer = mesh.uv_layers.new(name=f"SRM_box_{slot}", do_init=False)
        _require(layer is not None, "No free UV layer. Specify an existing UV map")
        _box(mesh, slot, layer, matrix, tile_m)
    else:
        layer = mesh.uv_layers.get(uv)
        _require(layer is not None, f"{obj.name}: missing UV layer {uv!r}")
    _measure(mesh, slot, layer, matrix)
    cfg = dict(uv=layer.name, tile_m=tile_m, source=str(source), normal_y=normal_y,
               normal_strength=normal_strength, height_m=height_m, ao_strength=ao_strength,
               roughness=roughness, metallic=metallic, maps=list(maps), color_space=color_space)
    mat = bpy.data.materials.new(name)
    _graph(mat, images, cfg)
    mat["wettable"] = bool(wettable)
    mat["srm_pbr"] = json.dumps(cfg, ensure_ascii=False, allow_nan=False)
    if obj.material_slots:
        obj.material_slots[slot].material = mat
    else:
        mesh.materials.append(mat)
    return mat


def audit_surface(obj, slot=0):
    """Return JSON-ready current base-mesh measures and packed map provenance."""
    matrix = _transform(obj, slot)
    mat = obj.material_slots[slot].material if obj.material_slots else None
    _require(mat and mat.get("srm_pbr"), f"{obj.name}: slot {slot} has no SRM surface")
    cfg = json.loads(mat["srm_pbr"])
    layer = obj.data.uv_layers.get(cfg["uv"])
    _require(layer, f"{obj.name}: missing UV layer {cfg['uv']}")
    result = _measure(obj.data, slot, layer, matrix)
    todo = [edge.from_node for n in mat.node_tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output
            for edge in n.inputs["Surface"].links if edge.is_valid]
    seen, maps = set(), {}
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        if n.type == "NORMAL_MAP":
            _require(n.space == "TANGENT" and n.uv_map == layer.name, f"{obj.name}: check tangent UV")
        todo.extend(edge.from_node for socket in n.inputs for edge in socket.links if edge.is_valid)
        role = n.get("srm_role")
        if role:
            im = n.image
            _require(any(edge.is_valid and edge.from_node.type == "UVMAP" and edge.from_node.uv_map == layer.name
                         for edge in n.inputs["Vector"].links), f"{obj.name}: check UV input for {role}")
            _require(im and im.packed_file and min(im.size) > 0 and im.get("srm_path"),
                     f"{obj.name}: missing packed {role}")
            _require(im.colorspace_settings.name == (cfg["color_space"] if role == "basecolor" else "Non-Color"),
                     f"{obj.name}: changed color space for {role}")
            maps[role] = dict(path=im["srm_path"], sha256=im["srm_sha256"], size=list(im.size),
                              space=im.colorspace_settings.name, depth=im.depth,
                              min_px_per_m=[px/m for px, m in zip(im.size, result["tile_max_m"])])
    _require(set(maps) == set(cfg["maps"]) and any(n.type == "BSDF_PRINCIPLED" for n in seen),
             f"{obj.name}: check UV and connected texture channels")
    result["max_scale_error"] = max(abs(m/target - 1) for key in ("tile_min_m", "tile_max_m")
                                    for m, target in zip(result[key], cfg["tile_m"]))
    result.update(object=obj.name, asset=json.loads(obj.get("srm_asset", "null")), slot=slot,
                  material=mat.name, settings=cfg, maps=maps)
    return result
