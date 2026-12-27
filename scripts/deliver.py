"""Publish a local high-resolution comparison from verified production shots only."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
sys.dont_write_bytecode = True

import scene
from scene import need, name, read, digest, check


def deliver(root, native, hero, extras, required):
    # Refresh hashes, native landmarks, references and any 360 index.
    scene.page(root, verify=True)
    key, _, proj = scene.base(root)
    mother = read(root/'mother.json')['ref']
    template = (scene.ASSETS/'review.html').read_text(encoding='utf8')
    page = (root/'review.html').read_text(encoding='utf8')
    start, end = template.split('__PROJECT_JSON__')
    need(page.startswith(start) and page.endswith(end), 'Review template mismatch')
    data = json.loads(page[len(start):len(page)-len(end)])
    pool = {item['id']:item for item in data['items']}
    ids = [name(hero)] + ([] if hero == native else [name(native)]) + list(map(name,extras))
    need(len(set(ids))==len(ids), 'Use distinct extra shot IDs')
    need(required > 0, 'Specify a positive output size')
    spec, result, records = {}, {}, {}
    for k in ids:
        item = pool[k]
        need(item['kind']=='render' and item.get('quality')=='production'
             and not item.get('orbitFace') and item.get('decision')!='revise',
             f'{k} is not eligible for delivery')
        d = root/'shots'/k
        idx = check(d)
        spec[k], result[k] = s, r = idx['shot'], read(d/'result.json')
        need(idx['master']==key and 'shot.blend' in idx['files']
             and r.get('quality')==s['quality']=='production'
             and s['samples']==r['samples']>=256 and r['threshold']<=.01000001,
             f'{k} needs a saved production shot')
        need(r['blender'] and r.get('denoise')==s.get('denoise',True)
             and abs(s['threshold'] - r['threshold']) < 1e-6, f'Inconsistent render settings for {k}')
        file = 'shots/'+k+'/'+r['files']['full']
        need(item['image']==file and list(scene.dimensions(root/file))==s['size'],
             'Use a native local Cycles render for this delivery')
        with (root/file).open('rb') as stream:
            header = stream.read(26)
        need(header[:8]==b'\x89PNG\r\n\x1a\n' and header[12:16]==b'IHDR' and header[24:26]==bytes([16,2]),
             'Use the original RGB 16-bit PNG')
        records[k] = dict(index=digest(d/'index.json'),image=digest(root/file),size=s['size'])
    a, b = pool[native], pool[hero]
    need(a.get('pairId')==mother and a.get('metrics'), 'Run match and diagnose for the native-size mother view')
    need(max(spec[hero]['size'])>=required, 'Render the requested size in Cycles first')
    for k in {native,hero}:
        need(set(pool[k].get('tiles',{}))==set(scene.TILES), f'Missing independent exposures for {k}')
        records[k]['tiles']={c:digest(root/p) for c,p in pool[k]['tiles'].items()}
    if native != hero:
        w,h = spec[native]['size']
        x,y = spec[hero]['size']
        need(w*y==h*x and x>w, 'Keep the exact aspect and a larger frame')
        need(read(root/'shots'/hero/'index.json')['worker']==read(root/'shots'/native/'index.json')['worker'], 'Rendering worker changed')
        for field in ('camera','state','look','edits'):
            need(spec[native].get(field)==spec[hero].get(field), f'Different {field}')
        for field in ('lighting','changes','frame','view','exposure','blender'):
            need(result[native][field]==result[hero][field], f'Different actual {field}')
        for field in ('matrix_world','lens_mm','sensor_width_mm','sensor_fit','shift_x','shift_y'):
            need(result[native]['camera'][field]==result[hero]['camera'][field], f'Different camera {field}')
        need(b.get('pairId',mother)==mother, 'Conflicting reference')
        b.pop('unpaired',None)
        b.update(pairId=mother,pairLabel='母圖',alignment=f'同鏡頭高解析實渲 · 原寸地標與差異請選 {native}')
        b['label']=f'{max(x,y)/1000:.1f}K · '+b['label']
    refs = [i for i in data['items'] if i['kind']=='reference'
            and i['id'] in {pool[k].get('pairId') for k in ids}]
    data['items'] = [pool[k] for k in ids] + refs
    payload = json.dumps(data, ensure_ascii=False,allow_nan=False).replace('<',r'\u003c')
    out = root/'delivery.html'
    out.write_text(start+payload+end, encoding='utf8')
    manifest = dict(version=proj['version'],master=key,reference=digest(root/pool[mother]['image']),
                    mother=mother,native=native,hero=hero,shots=records,html=digest(out))
    (root/'delivery.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(out)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('project',type=Path)
    p.add_argument('native',help='Same-size, matched and diagnosed production shot')
    p.add_argument('hero',help='Same camera at final resolution, or repeat native when appropriate')
    p.add_argument('extras',nargs='*')
    p.add_argument('--min-edge',type=int,default=5000,help='Minimum long edge in pixels')
    args=p.parse_args()
    deliver(args.project.resolve(),args.native,args.hero,args.extras,args.min_edge)
