"""Private worker. Run by scene.py in a disposable Blender process."""
import json
import math
from pathlib import Path
import runpy
import sys
sys.dont_write_bytecode = True
import bpy
from mathutils import Matrix, Vector
from bpy_extras.object_utils import world_to_camera_view

sys.path.insert(0, str(Path(__file__).resolve().parent))
job_path = Path(sys.argv[sys.argv.index('--') + 1]).resolve()
root = job_path.parent
job = json.loads(job_path.read_text(encoding='utf-8'))
plan = job['plan']


def check(ok, message):
    if not ok:
        raise ValueError(message)


def vec(values):
    check(len(values) == 3 and all(math.isfinite(x) for x in values), 'Expected XYZ')
    return Vector(values)


def camera(scene, spec, name):
    if isinstance(spec, str):
        spec = plan['cameras'][spec]
    if 'object' in spec:
        check(set(spec) == {'object'}, 'Use only object to select a native camera')
        obj = scene.objects[spec['object']]
        check(obj.type == 'CAMERA' and obj.data.type == 'PERSP', 'Need perspective camera')
    else:
        keys = {'lens_mm', 'sensor_width_mm', 'shift_x', 'shift_y', 'clip_start', 'clip_end'}
        if 'matrix_world' in spec:
            keys.add('matrix_world')
            m = Matrix(spec['matrix_world'])
            check(len(m) == len(m[0]) == 4 and all(math.isfinite(v) for row in m for v in row)
                  and m.to_3x3().is_orthogonal and all(abs(v-1) < 1e-4 for v in m.to_scale())
                  and abs(m.to_3x3().determinant()-1) < 1e-4
                  and (m[3]-Vector((0,0,0,1))).length < 1e-5, 'Invalid rigid camera matrix')
        else:
            keys.update({'location', 'target'})
            p = vec(spec['location'])
            direction = vec(spec['target']) - p
            check(direction.length > 1e-5, 'Camera and target coincide')
            m = direction.to_track_quat('-Z', 'Y').to_matrix().to_4x4()
            m.translation = p
        check(not set(spec)-keys, f'Unknown camera fields {set(spec)-keys}')
        data = bpy.data.cameras.new(name)
        data.sensor_fit = 'HORIZONTAL'
        data.sensor_width = spec.get('sensor_width_mm', 36)
        data.lens = spec['lens_mm']
        data.shift_x = spec.get('shift_x', 0)
        data.shift_y = spec.get('shift_y', 0)
        data.clip_start = spec.get('clip_start', .02)
        data.clip_end = spec.get('clip_end', 5000)
        check(data.clip_end > data.clip_start and abs(data.lens-spec['lens_mm']) < .001
              and abs(data.sensor_width-spec.get('sensor_width_mm',36)) < .001, 'Invalid camera parameters')
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.matrix_world = m
    scene.camera = obj
    bpy.context.view_layer.update()
    return obj


def traced(scene, trace):
    import bmesh
    mats = {}
    for item in trace['meshes']:
        key = item['material']
        if key not in mats:
            cfg = plan.get('materials', {}).get(key, {})
            mat = bpy.data.materials.new(key)
            mat.use_nodes = True
            shader = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
            shader.inputs['Base Color'].default_value = (*cfg.get('rgb', [.48,.48,.48]), 1)
            shader.inputs['Roughness'].default_value = cfg.get('roughness', .6)
            shader.inputs['Metallic'].default_value = cfg.get('metallic', 0)
            mat['wettable'] = cfg.get('wettable', False)
            mats[key] = mat
        mesh = bpy.data.meshes.new(item['name'])
        mesh.from_pydata(item['vertices'], [], item['faces'])
        check(not mesh.validate(), 'Invalid mesh '+item['name'])
        bm = bmesh.new()
        bm.from_mesh(mesh)
        check(bm.faces and all(e.is_manifold for e in bm.edges), 'Open profile '+item['name'])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        if bm.calc_volume(signed=True) < 0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        obj = bpy.data.objects.new(item['name'], mesh)
        scene.collection.objects.link(obj)
        obj.data.materials.append(mats[key])
        bevel = plan.get('materials', {}).get(key, {}).get('bevel_m', 0)
        if bevel:
            mod = obj.modifiers.new('Edge', 'BEVEL')
            mod.width, mod.segments = bevel, 3


def open_scene(path):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    return bpy.context.scene


def build():
    if 'blend' in job:
        scene = open_scene(job['blend'])
        check(abs(scene.unit_settings.scale_length-1)<1e-6, 'Normalize to metres first')
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    if 'trace' in job:
        traced(scene, job['trace'])
    if 'builder' in job:
        runpy.run_path(job['builder'])['build'](scene)
    changes = []
    if job.get('changes'):
        from edits import apply_edits
        changes = apply_edits(scene, job['changes'])
    check(scene == bpy.context.scene, 'Build into the supplied scene')
    scene.render.resolution_x, scene.render.resolution_y = plan['size']
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
    scene.render.use_border = False
    first_cam = None
    for key, spec in plan['cameras'].items():
        if job.get('revision') and 'object' not in spec:
            continue
        current = camera(scene, spec, 'SRM_'+key)
        if first_cam is None:
            first_cam = current
    if first_cam is not None:
        scene.camera = first_cam
    bpy.context.view_layer.update()
    counts = {}
    for obj in scene.objects:
        counts[obj.type] = counts.get(obj.type,0)+1
    check(any(counts.get(t) for t in ['MESH','CURVE','SURFACE','META','CURVES','VOLUME','POINTCLOUD']), 'No geometry')
    check(not bpy.data.libraries, 'Make linked libraries local on a working copy')
    bpy.ops.file.pack_all()
    external = list(bpy.utils.blend_paths(absolute=True, packed=False))
    check(not external, f'Unpacked dependencies: {external[:5]}')
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(root/'master.blend'), compress=True, check_existing=True)
    return {'objects':counts, 'frame':scene.frame_current, 'master_camera':scene.camera.name if scene.camera else None,
            'changes':changes}


def project(scene, cam):
    w, h = scene.render.resolution_x, scene.render.resolution_y
    dg = bpy.context.evaluated_depsgraph_get()
    cam = cam.evaluated_get(dg)
    rows = []
    for name, point in plan.get('anchors', {}).items():
        pos = vec(point)
        x,y,d = world_to_camera_view(scene, cam, pos)
        inside = cam.data.clip_start < d < cam.data.clip_end and 0 <= x <= 1 and 0 <= y <= 1
        row = {'id':name, 'xyz':point, 'uv':[round(x*w,3),round((1-y)*h,3)], 'in_frame':inside}
        if inside:
            ray = pos-cam.matrix_world.translation
            hit, loc, _, _, obj, _ = scene.ray_cast(dg, cam.matrix_world.translation, ray.normalized(),
                                                    distance=max(0.0,ray.length-.01))
            if hit:
                row['possible_occluder'] = obj.name
        rows.append(row)
    return {'matrix_world':[list(row) for row in cam.matrix_world], 'lens_mm':cam.data.lens,
            'sensor_width_mm':cam.data.sensor_width, 'sensor_fit':cam.data.sensor_fit,
            'shift_x':cam.data.shift_x, 'shift_y':cam.data.shift_y, 'anchors':rows}


def device(scene):
    mode = job['device']
    if mode != 'cpu':
        p = bpy.context.preferences.addons['cycles'].preferences
        for backend in ['OPTIX','METAL','HIP','ONEAPI','CUDA']:
            try:
                p.compute_device_type = backend
                p.refresh_devices()
                choices = [x for x in p.devices if x.type == backend]
                if choices:
                    for x in p.devices:
                        x.use = x.type == backend
                    scene.cycles.device = 'GPU'
                    return {'backend':backend, 'devices':[x.name for x in choices]}
            except (TypeError,RuntimeError):
                continue
    check(mode!='gpu', 'No GPU available')
    scene.cycles.device = 'CPU'
    return {'backend':'CPU'}


def image_format(r, layers=False):
    fmt = r.image_settings
    if hasattr(fmt,'media_type'):
        fmt.media_type = 'MULTI_LAYER_IMAGE' if layers else 'IMAGE'
    fmt.file_format = 'OPEN_EXR_MULTILAYER' if layers else 'PNG'
    if layers:
        fmt.color_depth, fmt.exr_codec = '32','ZIP'
    else:
        fmt.color_mode, fmt.color_depth = 'RGB','16'


def shoot():
    import atmosphere
    scene = open_scene(job['master'])
    spec = job['shot']
    r = scene.render
    r.engine = 'CYCLES'
    r.resolution_x, r.resolution_y = spec['size']
    r.resolution_percentage = 100
    r.pixel_aspect_x = r.pixel_aspect_y = 1
    r.use_compositing = r.use_sequencer = r.use_multiview = False
    r.use_stamp = r.film_transparent = False
    image_format(r)
    if spec.get('passes'):
        for layer in scene.view_layers:
            if layer.use:
                layer.use_pass_z = layer.use_pass_normal = True
                layer.use_pass_diffuse_color = layer.use_pass_glossy_color = True
                layer.use_pass_cryptomatte_object = layer.use_pass_cryptomatte_material = True
                layer.pass_cryptomatte_depth = 6
    scene.cycles.samples = spec['samples']
    scene.cycles.use_denoising = spec.get('denoise', True)
    scene.cycles.seed = spec.get('seed',0)
    scene.cycles.use_animated_seed = False
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = spec.get('threshold',.005)
    if spec.get('quality')=='production':
        scene.cycles.max_bounces = max(scene.cycles.max_bounces,12)
        scene.cycles.transparent_max_bounces = max(scene.cycles.transparent_max_bounces,16)
    r.use_persistent_data = bool(job.get('tiles'))
    scene.view_settings.exposure = spec.get('exposure',scene.view_settings.exposure)
    cam = camera(scene, spec['camera'], 'Shot_'+spec['id'])
    look = atmosphere.apply(scene, spec['look'])
    changes = []
    if spec.get('edits'):
        from edits import apply_edits
        changes = apply_edits(scene, spec['edits'])
    bpy.context.view_layer.update()
    check(scene.camera == cam, 'Unexpected camera change')
    measured = project(scene,cam)
    meta = dict(camera=measured, lighting=look, changes=changes, frame=scene.frame_current,
                view=scene.view_settings.view_transform, exposure=scene.view_settings.exposure,
                quality=spec.get('quality','proof'), samples=scene.cycles.samples,
                threshold=scene.cycles.adaptive_threshold, seed=scene.cycles.seed,
                denoise=scene.cycles.use_denoising)
    if job['action']=='stage':
        r.use_border = r.use_crop_to_border = False
        r.filepath = '//'+job['stem']+'.png'
        bpy.ops.wm.save_as_mainfile(filepath=str(root/'shot.blend'), compress=True, check_existing=True)
        return dict(meta,files={})
    selected = device(scene)
    files = {}
    for tile in (job.get('tiles') or ['full']):
        r.use_border = r.use_crop_to_border = tile != 'full'
        if r.use_border:
            col, row = int(tile[1])-1, ord(tile[0])-65
            pad_x, pad_y = min(.04,32/r.resolution_x), min(.04,32/r.resolution_y)
            r.border_min_x, r.border_max_x = max(0,col/4-pad_x), min(1,(col+1)/4+pad_x)
            r.border_min_y, r.border_max_y = max(0,(3-row)/4-pad_y), min(1,(4-row)/4+pad_y)
        filename = job['stem']+'.png' if tile == 'full' else tile+'.png'
        r.filepath = str(root/filename)
        result = bpy.ops.render.render(write_still=True)
        check('FINISHED' in result and Path(r.filepath).is_file(), 'Render failed')
        files[tile] = filename
        if tile == 'full' and spec.get('passes'):
            image_format(r,True)
            meta['multilayer'] = 'passes.exr'
            exr = root/meta['multilayer']
            bpy.data.images['Render Result'].save_render(str(exr),scene=scene)
            check(exr.is_file() and exr.stat().st_size>0, 'Missing multilayer pass file')
            image_format(r)
    if spec.get('save_blend',True) and 'full' in files:
        r.filepath = '//'+files['full']
        bpy.ops.wm.save_as_mainfile(filepath=str(root/'shot.blend'), compress=True, check_existing=True)
    return dict(meta,device=selected,files=files)


result = build() if job['action']=='build' else shoot()
result['blender'] = bpy.app.version_string
(root/'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
