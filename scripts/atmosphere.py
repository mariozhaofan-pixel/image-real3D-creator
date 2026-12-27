"""Lighting and bounded weather for one disposable Blender shot, in metres."""
import math
import random

import bpy
from mathutils import Vector


# Azimuth, elevation, irradiance, angular size, key RGB, sky strength, sky RGB, practical scale.
_LIGHT = {
    "day":      (-42, 43, 4.1, .65, (1, .88, .70), .58, (.46, .68, 1), 0),
    "sunset":   (-28, 10, 3.1, 1.2, (1, .45, .17), .34, (.54, .58, .94), .45),
    "night":    (132, 34, .34, 2.0, (.34, .57, 1), .095, (.25, .43, .88), 1),
    "overcast": (-55, 52, .58, 24, (.82, .91, 1), .80, (.72, .83, 1), 0),
}
_KEYS = ("sun_azimuth_deg", "sun_elevation_deg", "sun_energy", "sun_angle_deg",
         "sun_rgb", "sky_strength", "sky_rgb", "practical_scale")
# Surface wetness, scattering density, visible particles per cubic metre.
_WEATHER = {"clear": (0, 0, 0), "rain": (.9, .006, 4), "snow": (0, .012, 3), "fog": (0, .057, 0)}


def _number(x, key, low=0, high=math.inf):
    if type(x) not in (float, int) or not math.isfinite(x) or not low <= x <= high:
        raise ValueError(f"look.{key}: expected finite number in [{low}, {high}]")
    return float(x)


def _vector(x, key, length=3, low=-math.inf, high=math.inf):
    if not isinstance(x, (tuple, list)) or len(x) != length:
        raise ValueError(f"look.{key}: expected {length} numbers")
    return [_number(t, key, low, high) for t in x]


def _settings(look):
    if not isinstance(look, dict):
        raise ValueError("look must be an object")
    extra = set(look).difference(_KEYS, {"lighting", "weather", "bounds", "zones", "seed",
                                        "wetness", "fog_density", "precipitation_per_m3", "wind_xy"})
    if extra:
        raise ValueError(f"unknown look option(s): {sorted(extra)}")
    light, weather = look.get("lighting", "day"), look.get("weather", "clear")
    if light not in (*_LIGHT, "native") or not isinstance(weather, str) or weather not in _WEATHER:
        raise ValueError(f"invalid lighting {light!r} or weather {weather!r}")
    p = dict(zip(_KEYS, _LIGHT.get(light, ())))
    if light == "native" and set(look).intersection(_KEYS[:-1]):
        raise ValueError("native preserves existing sun and sky. Choose a lighting preset to override them.")
    p.update(look)
    p.update(lighting=light, weather=weather)
    if light != "native":
        for name in ("sky_rgb", "sun_rgb"):
            p[name] = _vector(p[name], name, 3, 0, 1)
        for name in ("sun_energy", "sky_strength"):
            p[name] = _number(p[name], name)
        p["sun_azimuth_deg"] = _number(p["sun_azimuth_deg"], "sun_azimuth_deg", -math.inf) % 360
        p["sun_elevation_deg"] = _number(p["sun_elevation_deg"], "sun_elevation_deg", 0, 90)
        p["sun_angle_deg"] = _number(p["sun_angle_deg"], "sun_angle_deg", 0, 180)
    p["practical_scale"] = _number(p.get("practical_scale", 1), "practical_scale")
    p.setdefault("seed", 17)
    if type(p["seed"]) is not int:
        raise ValueError("look.seed must be an integer")
    wet, fog, particles = _WEATHER[weather]
    p["wetness"] = _number(p.get("wetness", wet), "wetness", 0, 1)
    p["fog_density"] = _number(p.get("fog_density", fog), "fog_density")
    p["precipitation_per_m3"] = _number(p.get("precipitation_per_m3", particles), "precipitation_per_m3")
    p["wind_xy"] = _vector(p.get("wind_xy", [.2, .05]), "wind_xy", 2)
    if not particles and p["precipitation_per_m3"]:
        raise ValueError("precipitation_per_m3 requires rain or snow")
    if not isinstance(p.get("zones", []), list):
        raise ValueError("look.zones must be a list of additional boxes")
    if "bounds" not in p and (weather != "clear" or p["fog_density"] or p.get("zones")):
        raise ValueError("supply outdoor look.bounds [[xmin,ymin,zmin],[xmax,ymax,zmax]] in metres")
    boxes, count = [], 0
    for box in ([p["bounds"]] if "bounds" in p else []) + p.get("zones", []):
        if not isinstance(box, (tuple, list)) or len(box) != 2:
            raise ValueError("each weather box needs two corners")
        lo, hi = (_vector(v, "bounds") for v in box)
        sizes = [b - a for a, b in zip(lo, hi)]
        if min(sizes) <= 0:
            raise ValueError("weather box requires min < max on all axes")
        for a, b in boxes:
            if all(max(i, j) < min(k, l) for i, j, k, l in zip(a, lo, b, hi)):
                raise ValueError("weather boxes must not overlap")
        boxes.append((lo, hi))
        count += round(math.prod(sizes) * p["precipitation_per_m3"])
    if count > 100_000:
        raise ValueError(f"{count} particles. Reduce outdoor bounds or precipitation_per_m3 to <=100000 particles.")
    if p["precipitation_per_m3"] and count == 0:
        raise ValueError("no particles fit this volume and density")
    return p, boxes


def _nodes(block):
    if bpy.app.version < (5, 0, 0):
        block.use_nodes = True
    return block.node_tree


def _lighting(scene, collection, p):
    practical = []
    for obj in list(scene.objects):
        if obj.type != "LIGHT":
            continue
        if obj.get("practical"):
            practical.append(obj.name)
            if p["practical_scale"] != 1:
                obj.data = obj.data.copy()
                obj.data.energy *= p["practical_scale"]
        elif p["lighting"] != "native":
            obj.hide_render = True
    if p["lighting"] == "native":
        return practical
    scene.world = world = bpy.data.worlds.new("Shot sky")
    nt = _nodes(world)
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    bg.inputs["Strength"].default_value = p["sky_strength"]
    coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeMapRange")
    ramp.inputs[1].default_value, ramp.inputs[2].default_value = -.08, .62
    ramp.clamp = True
    mix = nt.nodes.new("ShaderNodeMixRGB")
    horizon = (1.6, .95, .64) if p["lighting"] == "sunset" else (1.45, 1.25, 1.06)
    mix.inputs[1].default_value = [a * b for a, b in zip(p["sky_rgb"], horizon)] + [1]
    mix.inputs[2].default_value = [a * .83 for a in p["sky_rgb"]] + [1]
    for i, node in enumerate((coord, sep, ramp, mix)):
        node.location = (-1100 + 220 * i, 220)
    links = nt.links
    links.new(coord.outputs["Generated"], sep.inputs[0])
    links.new(sep.outputs["Z"], ramp.inputs[0])
    links.new(ramp.outputs[0], mix.inputs[0])
    links.new(mix.outputs[0], bg.inputs["Color"])
    az, el = map(math.radians, (p["sun_azimuth_deg"], p["sun_elevation_deg"]))
    direct = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    key = bpy.data.lights.new("Shot key", "SUN")
    key.energy, key.color, key.angle = p["sun_energy"], p["sun_rgb"], math.radians(p["sun_angle_deg"])
    obj = bpy.data.objects.new("Shot key", key)
    obj.location = direct * 10
    obj.rotation_euler = (-direct).to_track_quat("-Z", "Y").to_euler()
    collection.objects.link(obj)
    return practical


def _lerp(nt, socket, weight, target, is_color=False):
    # Preserve the underlying texture, including linked procedural values.
    node = nt.nodes.new("ShaderNodeMixRGB")
    node.blend_type = "MULTIPLY" if is_color else "MIX"
    slot = {"Base Color": 0, "Roughness": 1, "Coat Weight": 2, "Coat Roughness": 3}[socket.name]
    node.location = (socket.node.location.x - 240, socket.node.location.y - 215 * slot)
    node.inputs[0].default_value = weight
    if socket.is_linked:
        nt.links.new(socket.links[0].from_socket, node.inputs[1])
    else:
        x = socket.default_value
        node.inputs[1].default_value = x if is_color else (x, x, x, 1)
    node.inputs[2].default_value = (target, target, target, 1)
    nt.links.new(node.outputs[0], socket)


def _materials(scene, p):
    wet, scale = p["wetness"], p["practical_scale"]
    mats = {s.material for o in scene.objects for s in o.material_slots if s.material}
    changed = {"wet_materials": [], "emissive_materials": [], "warnings": []}
    for mat in sorted(mats, key=lambda m: m.name):
        damp = wet and mat.get("wettable")
        lamp = scale != 1 and mat.get("practical")
        if not (damp or lamp):
            continue
        if mat.library:
            raise ValueError(f"{mat.name}: make linked material local before applying shot overrides")
        nt = mat.node_tree
        nodes = list(nt.nodes) if nt else []
        bsdfs = [n for n in nodes if n.type == "BSDF_PRINCIPLED"]
        emitters = [n for n in nodes if n.type in ("EMISSION", "BSDF_PRINCIPLED")]
        if damp and bsdfs:
            changed["wet_materials"].append(mat.name)
            for n in bsdfs:
                _lerp(nt, n.inputs["Base Color"], wet, .63, True)
                _lerp(nt, n.inputs["Roughness"], wet, .09)
                _lerp(nt, n.inputs["Coat Weight"], wet, .85)
                _lerp(nt, n.inputs["Coat Roughness"], wet, .08)
        elif damp:
            changed["warnings"].append(f"{mat.name}: wettable requires top-level Principled BSDF")
        if lamp and emitters:
            changed["emissive_materials"].append(mat.name)
            for n in emitters:
                socket = n.inputs["Strength" if n.type == "EMISSION" else "Emission Strength"]
                if socket.is_linked:
                    mult = nt.nodes.new("ShaderNodeMath")
                    mult.operation = "MULTIPLY"
                    mult.location = (n.location.x - 240, n.location.y - 780)
                    mult.inputs[1].default_value = scale
                    nt.links.new(socket.links[0].from_socket, mult.inputs[0])
                    nt.links.new(mult.outputs[0], socket)
                else:
                    socket.default_value *= scale
        elif lamp:
            changed["warnings"].append(f"{mat.name}: practical requires top-level Principled BSDF or Emission")
    if wet and not changed["wet_materials"]:
        changed["warnings"].append("No wettable material found. Surfaces unchanged.")
    return changed


def _mesh(collection, name, verts, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    mat = bpy.data.materials.new(name)
    mesh.materials.append(mat)
    return obj, _nodes(mat)


def _mist(collection, lo, hi, density):
    verts = [(x, y, z) for z in (lo[2], hi[2]) for y in (lo[1], hi[1]) for x in (lo[0], hi[0])]
    faces = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (1, 3, 7, 5), (3, 2, 6, 7), (2, 0, 4, 6)]
    obj, nt = _mesh(collection, "Mist", verts, faces)
    obj.display_type = "WIRE"
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    fog = nt.nodes.new("ShaderNodeVolumeScatter")
    fog.location = (-250, 0)
    fog.inputs["Density"].default_value = density
    fog.inputs["Color"].default_value = (.89, .94, 1, 1)
    fog.inputs["Anisotropy"].default_value = .28
    nt.links.new(fog.outputs[0], out.inputs["Volume"])


def _precipitation(collection, lo, hi, p, rng):
    # A single mesh of small octahedra. Rain length approximates exposure streaks.
    rain = p["weather"] == "rain"
    drop = Vector((*p["wind_xy"], -1)).normalized()
    side = drop.orthogonal().normalized()
    up = drop.cross(side)
    sizes = [b - a for a, b in zip(lo, hi)]
    count = round(math.prod(sizes) * p["precipitation_per_m3"])
    verts, faces = [], []
    for _ in range(count):
        radius = rng.uniform(.0012, .003) if rain else rng.uniform(.004, .015)
        length = rng.uniform(.04, .115) if rain else radius * rng.uniform(.8, 1.9)
        inset = [max(abs(u) * length, radius) for u in drop]
        factor = min(1, *(s / (2 * d) for s, d in zip(sizes, inset)))
        c = Vector([rng.uniform(a + d * factor, b - d * factor) for a, b, d in zip(lo, hi, inset)])
        base = len(verts)
        for v in (side * radius, up * radius, -side * radius, -up * radius, drop * length, -drop * length):
            verts.append(c + v * factor)
        for i in range(4):
            a, b = base + i, base + (i + 1) % 4
            faces.extend(((a, b, base + 4), (b, a, base + 5)))
    if count:
        obj, nt = _mesh(collection, "Rain" if rain else "Snow", verts, faces)
        obj.visible_shadow = False
        n = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        n.inputs["Base Color"].default_value = (.39, .55, .72, 1) if rain else (.88, .93, .99, 1)
        n.inputs["Roughness"].default_value = .16 if rain else .74
        n.inputs["Emission Color"].default_value = (.65, .82, 1, 1)
        n.inputs["Emission Strength"].default_value = .11 if rain else .045
        # A particle directly at the lens otherwise fills the frame with a polygon.
        cam = nt.nodes.new("ShaderNodeCameraData")
        fade = nt.nodes.new("ShaderNodeMapRange")
        cam.location, fade.location = (-660, -60), (-425, -60)
        fade.inputs[1].default_value, fade.inputs[2].default_value = .42, 1.48
        fade.inputs[4].default_value = .56 if rain else 1
        fade.clamp = True
        nt.links.new(cam.outputs["View Distance"], fade.inputs[0])
        nt.links.new(fade.outputs[0], n.inputs["Alpha"])
        if not rain:
            obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    return count


def apply(scene, look):
    """Apply once to a freshly opened scene. Save only as a separate shot if needed."""
    p, boxes = _settings(look)
    extras = bpy.data.collections.new("Shot weather and light")
    scene.collection.children.link(extras)
    report = _materials(scene, p)
    report["practicals"] = _lighting(scene, extras, p)
    report.update(particles=0, settings=p)
    rng = random.Random(p["seed"])
    for lo, hi in boxes:
        if p["fog_density"]:
            _mist(extras, lo, hi, p["fog_density"])
        if p["precipitation_per_m3"]:
            report["particles"] += _precipitation(extras, lo, hi, p, rng)
    return report
