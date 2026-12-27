"""Reopen shots in Blender, check evaluated mesh positions and camera calibration."""
from array import array
import hashlib
import json
import sys
from pathlib import Path

import bpy


def shape(obj):
    data=obj.data
    h=hashlib.sha256()
    for seq,field,fmt,count in [(data.vertices,'co','f',3),
                                (data.loops,'vertex_index','i',1),
                                (data.polygons,'loop_total','i',1)]:
        buf=array(fmt,[0])*(len(seq)*count)
        seq.foreach_get(field,buf)
        h.update(len(buf).to_bytes(8,'little'))
        h.update(buf)
    return dict(mesh=h.hexdigest(),matrix=[list(row) for row in obj.matrix_world],
                slots=[slot.material.name if slot.material else '' for slot in obj.material_slots],
                hidden=obj.hide_render)


def inspect(path,keep=None):
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    scene=bpy.context.scene
    graph=bpy.context.evaluated_depsgraph_get()
    cam=scene.camera.evaluated_get(graph) if scene.camera else None
    optics=None
    if cam:
        r=scene.render
        c=cam.data
        optics={'pose':[list(row) for row in cam.matrix_world],'lens':c.lens,
                'sensor':[c.sensor_width,c.sensor_height,c.sensor_fit],
                'shift':[c.shift_x,c.shift_y],'clip':[c.clip_start,c.clip_end],
                'aspect':r.resolution_x*r.pixel_aspect_x/(r.resolution_y*r.pixel_aspect_y),
                'type':c.type}
    objects={}
    other=[]
    extra=[]
    for obj in scene.objects:
        if obj.type=='MESH':
            if keep is not None and obj.name not in keep:
                extra.append(obj.name)
            else:
                objects[obj.name]=shape(obj.evaluated_get(graph))
        elif obj.type not in ('LIGHT','CAMERA','EMPTY'):
            other.append(obj.name)
    return objects,optics,sorted(extra),sorted(other)


def main(inp):
    job=json.loads(inp.read_text(encoding='utf8'))
    root=Path(job['root'])
    ref,_,_,other=inspect(root/'base/master.blend')
    if not ref:
        raise ValueError('No baseline mesh objects for comparison')
    findings={}
    same=True
    cameras=[]
    for key,rel in job['shots'].items():
        objects,cam,extra,_=inspect(root/rel,ref)
        cameras.append(cam)
        changed={n:[k for k,v in vals.items() if objects[n][k]!=v] if n in objects else ['missing']
                 for n,vals in ref.items() if vals!=objects.get(n)}
        findings[key]=dict(changed=changed,additional_meshes=extra,camera=cam)
        same &= not changed
    camera_same=all(c is not None and c==cameras[0] for c in cameras)
    result=dict(blender=bpy.app.version_string,base_meshes=len(ref),base_meshes_stable=same,
                camera_equal=camera_same,unmeasured_nonmesh=other,shots=findings)
    (inp.parent/'comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')


main(Path(sys.argv[sys.argv.index('--')+1]))
