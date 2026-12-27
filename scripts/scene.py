"""Persistent Blender sets. Each render reopens the same packed master in isolation."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from PIL import Image

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent/'assets'
TILES = [r+c for r in 'ABCD' for c in '1234']


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def name(v):
    need(isinstance(v, str) and re.fullmatch(r'[\w\-·（） ]{1,64}', v)
         and v == v.strip() and not re.fullmatch(r'(?i:con|prn|aux|nul|com\d|lpt\d)', v), f'Invalid name: {v!r}')
    return v


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def write(p, obj):
    content = obj if isinstance(obj,str) else json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)
    with Path(p).open('x', encoding='utf-8') as f:
        f.write(content+'\n')


def digest(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def hashes(d):
    return {f.name:digest(f) for f in d.iterdir() if f.is_file() and f.name not in ('index.json','job.json','blender.log')}


def check(d):
    index = read(d/'index.json')
    need('result.json' in index['files'],f'Missing result record: {d}')
    for item, sha in index['files'].items():
        need(Path(item).name==item and digest(d/item)==sha, f'Changed: {d/item}. Create another version.')
    return index


def dimensions(path):
    with Image.open(path) as im:
        need(im.format in ('PNG','JPEG','WEBP'), 'Use upright PNG/JPG/WebP')
        need(im.getexif().get(274,1)==1, 'Normalize EXIF orientation of a working copy first')
        im.load()
        return im.size


def size(v):
    need(len(v)==2 and all(type(x) is int and 4<=x<=65536 for x in v), 'Invalid [width,height]')
    return list(v)


def asset(source, d, stem):
    w,h = dimensions(source)
    ext = source.suffix.lower()
    need(ext in ('.jpg','.jpeg','.png','.webp'), 'Expected PNG/JPG/WebP file')
    path = d/(stem+ext)
    shutil.copyfile(source,path)
    return dict(image=path.name,width=w,height=h,sha256=digest(path))


def init(root, args):
    from reference import source_path
    title, version = name(args.name), name(args.version)
    need(not root.exists(), f'Directory exists: {root}')
    for p in args.ref:
        source_path(p)
        dimensions(p)
    root.mkdir(parents=True)
    for folder in ('refs','shots','checks','stages'):
        (root/folder).mkdir()
    refs = [dict(asset(p,root/'refs',f'ref{i:02}'),origin=args.origin) for i,p in enumerate(args.ref,1)]
    write(root/'project.json',dict(schema=2,name=title,version=version,refs=refs))
    plan = dict(description='',observed=[],inferred=[],unseen=[],anchors={},cameras={},materials={},
                size=[refs[0]['width'],refs[0]['height']] if refs else [3840,2160])
    write(root/'plan.json',plan)
    page(root)


def source_info(root):
    project = read(root/'project.json')
    name(project['name'])
    name(project['version'])
    for ref in project['refs']:
        f = ref['image']
        need(Path(f).name==f and digest(root/'refs'/f)==ref['sha256'], f'Changed reference {f}')
    return project


def blender(exe):
    if exe:
        return str(exe.resolve(strict=True))
    available = os.getenv('BLENDER_BIN') or shutil.which('blender')
    if available:
        return available
    for base in [Path(os.getenv('ProgramFiles','C:/Program Files'))/'Blender Foundation',
                 Path('D:/Steam/steamapps/common'),Path('C:/Program Files (x86)/Steam/steamapps/common')]:
        for p in sorted(base.glob('Blender*/blender.exe'),reverse=True):
            return str(p)
    raise FileNotFoundError('Set BLENDER_BIN or pass --blender /path/to/blender')


def run(d, job, exe):
    write(d/'job.json',job)
    cmd = [blender(exe), '-b','--factory-startup','--disable-autoexec','--python-exit-code','19',
           '--python', str(HERE/'blender_job.py'),'--',str(d/'job.json')]
    with (d/'blender.log').open('wb') as log:
        code = subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT).returncode
    if code or not (d/'result.json').is_file():
        tail = (d/'blender.log').read_text(encoding='utf-8',errors='replace')[-1750:]
        raise RuntimeError(f'Blender failed ({code})\n{tail}')
    (d/'job.json').unlink()
    return read(d/'result.json')


def build(root, args):
    from reference import catalog
    proj = source_info(root)
    refs,mother=catalog(root,proj)
    need(mother or (not refs and args.model and args.model.suffix.lower()=='.blend'),
         'Confirm the original to reuse before modeling, or supply an existing reference-free .blend')
    dst = root/'base'
    need(not dst.exists(), 'Existing master. Use a new version directory.')
    plan = read(root/'plan.json')
    need(plan['description'].strip(), 'Describe fixed layout in plan.json')
    size(plan['size'])
    if mother:
        ref=refs[mother]
        need(plan['size']==[ref['width'],ref['height']], 'Keep the original dimensions in the plan')
    need(isinstance(plan['cameras'],dict), 'Expected cameras map')
    job = dict(action='build',plan=plan)
    d = Path(tempfile.mkdtemp(dir=root,prefix='.building-'))
    try:
        if mother:
            shutil.copyfile(root/'mother.json',d/'mother.json')
        if getattr(args,'changes',None):
            job['changes']=read(args.changes)
            need(isinstance(job['changes'],list) and job['changes'],'Changes must be a nonempty array')
            write(d/'changes.json',job['changes'])
            job['revision']=True
        if args.model:
            ext = args.model.suffix.lower()
            need(ext in ('.blend','.py'), 'Pass a trusted builder.py or .blend')
            if ext=='.py':
                shutil.copyfile(args.model,d/'model.py')
                job['builder'] = str(args.model.resolve(strict=True))
            else:
                job['blend'] = str(args.model.resolve(strict=True))
                write(d/'source.json',dict(name=args.model.name,sha256=digest(args.model)))
        if args.solve:
            report = read(args.solve)
            write(d/'solve.json',report)
            need('source' not in plan['cameras'], 'Camera source is reserved for --solve')
            need(report['width']*plan['size'][1]==report['height']*plan['size'][0], 'Match the calibrated aspect ratio')
            plan['cameras']={'source':report['camera'],**plan['cameras']}
            for point in report.get('points',[])+report.get('checks',[])+report.get('picks',[]):
                if point.get('role')!='outlier':
                    plan.setdefault('anchors',{}).setdefault(point['id'],point['xyz'])
            if report.get('meshes'):
                job['trace']=dict(meshes=report['meshes'])
            for warning in report.get('warnings',[]):
                print('Calibration:',warning)
        need(args.model or 'trace' in job, 'Supply --model or a solved profile mesh with --solve')
        write(d/'plan.json',plan)
        result = run(d,job,args.blender)
        need((d/'master.blend').stat().st_size>0,'No master')
        write(d/'index.json',dict(project=proj,files=hashes(d)))
        d.rename(dst)
    except Exception:
        print('Build diagnostics:',d,file=sys.stderr)
        raise
    print(dst/'master.blend',result)
    page(root)


def base(root):
    b = check(root/'base')
    need('plan.json' in b['files'],'Missing archived plan')
    need(source_info(root)==b['project'],'Project metadata changed')
    if 'mother.json' in b['files']:
        need(digest(root/'mother.json')==b['files']['mother.json'],'Changed mother selection')
    return b['files']['master.blend'],read(root/'base/plan.json'),b['project']


def revise(root,args):
    sha,plan,project=base(root)
    dest=args.dest.resolve()
    version=name(args.version)
    need(not dest.exists() and not dest.is_relative_to(root) and version!=project['version'],
         'Use a fresh, separate directory and version')
    if args.changes:
        need(read(args.changes),'No changes')
    if args.plan:
        plan=read(args.plan)
    dest.mkdir(parents=True)
    for folder in ('refs','supplements'):
        if (root/folder).exists():
            shutil.copytree(root/folder,dest/folder)
    for folder in ('shots','checks','stages'):
        (dest/folder).mkdir()
    if (root/'mother.json').exists():
        shutil.copyfile(root/'mother.json',dest/'mother.json')
    write(dest/'project.json',dict(project,version=version,parent_master=sha))
    write(dest/'plan.json',plan)
    if args.changes:
        args.model=root/'base/master.blend'
    args.solve=None
    build(dest,args)


def prepare(plan, spec):
    need(not set(spec)-{'id','camera','look','state','view','size','samples','exposure','save_blend',
                        'purpose','note','parent','quality','threshold','passes','seed','denoise','edits'}, f'Unknown shot fields: {list(spec)}')
    for k in ('id','state','view'):
        name(spec[k])
    if isinstance(spec['camera'], str):
        key = spec['camera']
        spec['camera'] = plan['cameras'][key]
        if key=='source':
            a,b = spec.get('size',plan['size'])
            w,h = plan['size']
            need(w*b==h*a, 'Keep the reference camera aspect ratio or explicitly reframe')
    need(isinstance(spec['camera'],dict) and isinstance(spec['look'],dict),'Expected camera and look')
    if spec['look'].get('weather','clear')!='clear' and 'bounds' not in spec['look'] and 'bounds' in plan:
        spec['look']['bounds']=plan['bounds']
        if 'zones' in plan:
            spec['look'].setdefault('zones',plan['zones'])
    spec['size']=size(spec.get('size',plan['size']))
    quality = spec.setdefault('quality','proof' if spec.get('samples',512)<256 else 'production')
    need(quality in ('production','proof'),'Use production or proof')
    n = spec.setdefault('samples',512 if quality=='production' else 32)
    need(type(n) is int and 1<=n<=65536, 'Invalid samples')
    threshold = spec.setdefault('threshold',.005 if quality=='production' else .03)
    need(0<threshold<=1 and (quality=='proof' or (n>=256 and threshold<=.01)),
         'Use proof for low settings or increase production sampling and reduce noise threshold')
    need(type(spec.get('seed',0)) is int and 0<=spec.get('seed',0)<2**31, 'Invalid seed')
    need(all(type(spec.get(k,False)) is bool for k in ['passes','denoise','save_blend']), 'Expected boolean flags')
    need(isinstance(spec.get('edits',[]),list),'Expected edits array')
    if 'parent' in spec:
        name(spec['parent'])
    return spec


def previous(root,key,sha):
    for folder in ('stages','shots'):
        d = root/folder/name(key)
        if d.is_dir():
            rec = check(d)
            need(rec['master']==sha, 'Stale parent shot')
            return rec['shot']
    raise ValueError(f'Missing shot or stage: {key}')


def derive(root,args):
    sha,plan,_ = base(root)
    s=previous(root,args.source,sha)
    old_view,old_cam=s['view'],s['camera']
    old_state=s['state']
    old_size=s['size']
    def conditions(shot):
        return shot['look'].get('lighting','day'),shot['look'].get('weather','clear')
    old_look=conditions(s)
    patch=read(args.change)
    need(isinstance(patch,dict) and patch.get('id') and patch['id']!=args.source, 'Specify a new id')
    need('parent' not in patch,'Parent is set by derive')
    s.pop('purpose',None)
    s.pop('note',None)
    if 'look' in patch:
        delta=patch['look']
        need(isinstance(delta,dict),'Expected look object')
        if delta.get('lighting',s['look'].get('lighting','day')) != s['look'].get('lighting','day'):
            for k in list(s['look']):
                if k.startswith(('sun_','sky_')) or k=='practical_scale':
                    del s['look'][k]
        if delta.get('weather',s['look'].get('weather','clear')) != s['look'].get('weather','clear'):
            for k in ('wetness','fog_density','precipitation_per_m3','wind_xy'):
                s['look'].pop(k,None)
        for k,v in patch.pop('look').items():
            if v is None:
                s['look'].pop(k,None)
            else:
                s['look'][k]=v
    if 'quality' in patch and patch['quality']!=s.get('quality'):
        for k in ('samples','threshold','size'):
            s.pop(k,None)
    s.update(patch,parent=args.source)
    prepare(plan,s)
    need(old_look==conditions(s) or old_state!=s['state'],'New lighting or weather needs a new state name')
    need(old_cam==s['camera'] or old_view!=s['view'],'A changed camera needs a new view name')
    if old_cam==s['camera'] and old_view==s['view']:
        need(old_size[0]*s['size'][1]==old_size[1]*s['size'][0],
             'Preserve the original aspect for the same view. Name a new view when reframing.')
    write(args.out,s)
    print(args.out)


def shoot(root, args, raw, tiles):
    sha, plan, proj = base(root)
    spec = prepare(plan,raw)
    key = spec['id']
    need(not key.startswith('ref-') and not (root/'supplements'/key).exists(),'Reserved reference ID')
    parent = spec.get('parent')
    if parent:
        need(parent!=key, 'Shot cannot depend on itself')
        previous(root,parent,sha)
    stage = args.cmd=='stage'
    folder = 'stages' if stage else 'checks' if tiles else 'shots'
    dst = root/folder/key
    dst.parent.mkdir(exist_ok=True)
    need(not dst.exists(), f'Existing shot {dst}. Use a fresh id.')
    if stage:
        need(not (root/'evidence'/key).exists(), 'Review already started. Use a fresh id.')
    stem = '_'.join(['场景',proj['name'],spec['state'],spec['view'],proj['version']])
    job = dict(action='stage' if stage else 'shoot',master=str(root/'base/master.blend'),plan=plan,shot=spec,
               device=args.device,stem=stem,tiles=tiles)
    implementation = {f:digest(HERE/f) for f in ('blender_job.py','atmosphere.py','edits.py') if (HERE/f).is_file()}
    for other in ('stages','checks','shots'):
        sibling=root/other/key
        if sibling.exists():
            proof=check(sibling)
            need(proof['master']==sha and proof['shot']==spec and proof['worker']==implementation,
                 'Parameters or renderer changed. Use a fresh id.')
    d = Path(tempfile.mkdtemp(dir=root,prefix='.exposing-'))
    try:
        try:
            result = run(d,job,args.blender)
        except RuntimeError:
            log = (d/'blender.log').read_text(encoding='utf-8',errors='ignore')
            if args.device!='auto' or not re.search('out of memory|cuda error|optix error|device lost|hip error|metal error',log,re.I):
                raise
            print('GPU error. Retrying on CPU at the same size and samples.')
            d = Path(tempfile.mkdtemp(dir=root,prefix='.cpu-'))
            job['device']='cpu'
            result = run(d,job,args.blender)
        need(digest(root/'base/master.blend')==sha, 'Master changed during render')
        need(set(result['files'])==set([] if stage else tiles or ['full']), 'Incomplete exposures')
        if spec.get('passes') and not stage and not tiles:
            need(result.get('multilayer')=='passes.exr' and (d/'passes.exr').is_file(), 'Missing EXR')
        if stage or (not tiles and spec.get('save_blend',True)):
            need((d/'shot.blend').stat().st_size>0,'Shot was not saved')
        for part,f in result['files'].items():
            dims = dimensions(d/f)
            if part=='full':
                need(list(dims)==spec['size'], 'Render size mismatch')
            else:
                need(all(0<a<b for a,b in zip(dims,spec['size'])), 'Expected cropped tile')
        index = dict(master=sha,shot=spec,worker=implementation,files=hashes(d))
        write(d/'index.json', index)
        d.rename(dst)
    except Exception:
        print('Render diagnostics:',d,file=sys.stderr)
        raise
    print(dst,result.get('device','STAGED'),result['lighting'].get('warnings',[]),flush=True)
    page(root)


def regions(root,key,verify):
    """Resolve original, separate exposures. Never treat the files as approval."""
    folder=root/'evidence'/key/'regions'
    if not (folder/'gpu.json').exists():
        return None
    report=read(folder/'gpu.json')
    if report.get('status')!='ok':
        return None
    capture=folder/report['selected']['output']
    need(capture.resolve().is_relative_to(folder.resolve()),'Invalid regional output')
    bundle=read(capture)
    src=root/'stages'/key
    if not src.exists():
        src=root/'shots'/key
    if verify:
        need(digest(capture)==report['selected']['sha256'] and
             digest(src/'shot.blend')==bundle['source_sha256'], 'Changed regional source')
    need([i['id'] for i in bundle['rows']]==TILES, 'Missing independent regions')
    links={}
    for row in bundle['rows']:
        p=capture.parent/row['file']
        need(p.resolve().is_relative_to(capture.parent.resolve()),'Invalid exposure path')
        if verify:
            need(digest(p)==row['sha256'],f'Changed exposure {p}')
        links[row['id']]=p.relative_to(root).as_posix()
    info=capture.parent/'detail.html'
    need(info.is_file(),'Missing detail.html')
    return links,info.relative_to(root).as_posix()


def page(root, verify=False, action=None):
    from reference import catalog, coverage_text, pair_item
    proj = source_info(root)
    refs,mother=catalog(root,proj)
    exists = (root/'base').is_dir()
    plan = read(root/('base/plan.json' if exists else 'plan.json'))
    sha = (base(root)[0] if verify else read(root/'base/index.json')['files']['master.blend']) if exists else None
    items = []
    def record(d):
        rec = check(d) if verify else read(d/'index.json')
        if verify and 'master' in rec:
            need(rec['master']==sha, f'Stale shot {d}')
        return rec
    for folder in ('shots','checks','stages'):
        for d in sorted((root/folder).glob('*')):
            if not d.is_dir():
                continue
            idx = record(d)
            s = idx['shot']
            res = read(d/'result.json')
            need(s['id']==d.name,'Shot id differs from folder')
            if verify:
                for file in res['files'].values():
                    need(file in idx['files'],f'Untracked exposure {file}')
                if s.get('parent'):
                    previous(root,s['parent'],sha)
                if folder=='stages':
                    need('shot.blend' in idx['files'],'Missing stage')
                    if not (root/'shots'/d.name).is_dir():
                        regions(root,d.name,True)
            if folder=='checks':
                continue
            final=root/'evidence'/d.name/'final-png'
            has_final=(final/'binding.json').is_file()
            stage=(root/'stages'/d.name).is_dir()
            if folder=='stages' and not has_final or folder=='shots' and stage and has_final:
                continue
            if has_final:
                bind=read(final/'binding.json')
                sel=read(final/'gpu.json')['selected']
                image=final/sel['output']
                need(image.resolve().is_relative_to(final.resolve()) and bind==dict(
                     master=sha,shot=idx['files']['shot.blend'],output=sel['sha256']) and
                     digest(image)==sel['sha256'],'Changed COS Lab final output')
            else:
                image = d/res['files']['full']
            cam = res['camera']
            if verify:
                need(list(dimensions(image))==s['size'], 'Size mismatch')
            label = s['view']+' · '+s['state']
            note = s.get('note','') or s.get('purpose','')
            if not note:
                note = '已渲染，待目視核對'
            path = image.relative_to(root)
            item = dict(id=d.name,label=label,image=path.as_posix(),settings=(d/'index.json').relative_to(root).as_posix(),
                        width=s['size'][0],height=s['size'][1],kind='render',lens_mm=cam['lens_mm'],
                        state=s['state'],view=s['view'],note=note,anchors=[a for a in cam['anchors'] if a['in_frame'] and 'possible_occluder' not in a])
            if res.get('multilayer') in idx['files'] and not has_final:
                item['exr']=(d/res['multilayer']).relative_to(root).as_posix()
            if 'shot.blend' in idx['files']:
                item['blend']=(d/'shot.blend').relative_to(root).as_posix()
            tile_dir = root/'checks'/d.name
            if tile_dir.is_dir():
                test = record(tile_dir)
                need(all(test[k]==idx[k] for k in ('master','shot','worker')), 'Mismatched tile proof')
                item['tiles']={k:'checks/'+d.name+'/'+p for k,p in read(tile_dir/'result.json')['files'].items()}
            lab=regions(root,d.name,verify)
            if lab:
                item['tiles'],item['detail']=lab
            pair_item(root,refs,mother,item,res,idx,action)
            items.append(item)
    if action:
        need(any(it['id']==action.shot for it in items),'No actual render for this shot')
    def priority(it):
        if not it.get('pairId'):
            return (2,)
        return (0 if it['pairId']==mother else 1,
                {'accepted':0,'candidate':1,'revise':3}.get(it.get('decision'),2),
                0 if it['quality']=='production' else 1, -(root/it['image']).stat().st_mtime_ns)
    items.sort(key=priority)
    for key,r in refs.items():
        label='母圖' if key==mother else '補充參考' if mother else '候選原圖'
        items.append(dict(id=key,label=label+' · '+key,image=r['path'],width=r['width'],height=r['height'],
                          kind='reference',note=r.get('origin','原始參考')+' '+r.get('note','')))
    tour=None
    if (root/'orbit-index.json').is_file() and (root/'orbit.html').is_file() and (root/'coverage.json').is_file():
        bundle=read(root/'orbit-index.json')
        if bundle['master']==sha and bundle['report']==digest(root/'coverage.json') and bundle['viewer']==digest(root/'orbit.html'):
            tour='orbit.html'
            for item in items:
                if item['kind']=='render' and item['id'] in bundle['faces'] and not item.get('pairId'):
                    item['orbitFace']=True
    if items:
        data = dict(name=proj['name'],version=proj['version'],description=plan['description'],
                    master='base/master.blend' if exists else '',items=items,
                    masterStatus=('已確認復用母圖 '+mother if mother else '母圖待確認' if refs else '無母圖 · 僅供單鏡檢視'),
                    coverage=coverage_text(root,sha,verify),
                    tour=tour)
        html = (ASSETS/'review.html').read_text(encoding='utf-8')
        safe = json.dumps(data,ensure_ascii=False,allow_nan=False).replace('<',r'\u003c')
        need(html.count('__PROJECT_JSON__')==1, 'Missing page template marker')
        (root/'review.html').write_text(html.replace('__PROJECT_JSON__',safe),encoding='utf-8')
        print(root/'review.html')
    if verify:
        print('File integrity OK. Visual review separate.',len(items),'images')


def compare(root,args):
    sha=base(root)[0]
    need(len(set(args.shots))>=2,'Select at least two different shot IDs')
    shots={}
    for key in args.shots:
        d=root/'shots'/name(key)
        if not (d/'shot.blend').is_file():
            d=root/'stages'/key
        rec=check(d)
        need(rec['master']==sha and 'shot.blend' in rec['files'], 'Need a saved shot of this master')
        shots[key]=(d/'shot.blend').relative_to(root).as_posix()
    with tempfile.TemporaryDirectory() as work:
        inp=Path(work)/'shots.json'
        write(inp,dict(root=str(root),shots=shots))
        cmd=[blender(args.blender),'-b','--factory-startup','--disable-autoexec','--python-exit-code','19',
             '--python',str(HERE/'compare_blends.py'),'--',str(inp)]
        need(subprocess.run(cmd).returncode==0,'Comparison failed')
        result=read(inp.parent/'comparison.json')
    result['master_sha256']=sha
    if args.out:
        write(args.out,result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    need(result['base_meshes_stable'],'Baseline geometry changed')
    need(not args.lock_camera or result['camera_equal'],'Camera changed')


def main():
    from reference import add, ORIGINS
    p=argparse.ArgumentParser(description=__doc__)
    cmds=p.add_subparsers(dest='cmd',required=True)
    for command in ['init','build','derive','stage','shoot','tiles','verify','compare','page','confirm','add-ref','match','diagnose','review','revise']:
        q=cmds.add_parser(command)
        q.add_argument('project',type=Path)
        if command=='init':
            q.add_argument('--name',required=True)
            q.add_argument('--version',default='v01')
            q.add_argument('--ref',type=Path,action='append',default=[])
        if command in ('init','add-ref'):
            q.add_argument('--origin',choices=ORIGINS,default='user')
        if command=='add-ref':
            q.add_argument('file',type=Path)
            q.add_argument('--id',required=True)
            q.add_argument('--note',required=True)
        if command=='confirm':
            q.add_argument('ref')
            q.add_argument('--evidence',required=True)
        if command in ('match','diagnose','review'):
            q.add_argument('shot')
        if command=='match':
            q.add_argument('ref')
            q.add_argument('marks',type=Path)
        if command=='review':
            q.add_argument('--status',choices=('revise','candidate','accepted'),required=True)
            q.add_argument('--note',required=True)
            q.add_argument('--evidence')
        if command=='revise':
            q.add_argument('dest',type=Path)
            q.add_argument('--version',required=True)
            q.add_argument('--plan',type=Path)
            group=q.add_mutually_exclusive_group(required=True)
            group.add_argument('--changes',type=Path)
            group.add_argument('--model',type=Path)
        if command=='derive':
            q.add_argument('source')
            q.add_argument('change',type=Path)
            q.add_argument('--out',type=Path,required=True)
        if command=='compare':
            q.add_argument('shots',nargs='+')
            q.add_argument('--lock-camera',action='store_true')
            q.add_argument('--out',type=Path)
        if command in ('build','shoot','stage','tiles','revise','compare'):
            q.add_argument('--blender',type=Path)
        if command=='build':
            q.add_argument('--model',type=Path)
            q.add_argument('--solve',type=Path)
        if command in ('shoot','tiles','stage'):
            q.add_argument('spec',type=Path,nargs='+')
        if command in ('shoot','tiles','stage'):
            q.add_argument('--device',choices=['auto','cpu','gpu'],default='auto')
        if command=='tiles':
            q.add_argument('--cells',default='all')
    args=p.parse_args()
    root=args.project.resolve()
    if args.cmd in ('confirm','add-ref'):
        add(root,source_info(root),args)
        page(root)
    elif args.cmd in ('match','diagnose','review'):
        page(root,verify=True,action=args)
    elif args.cmd=='revise':
        revise(root,args)
    elif args.cmd=='init':
        init(root,args)
    elif args.cmd=='build':
        build(root,args)
    elif args.cmd=='derive':
        derive(root,args)
    elif args.cmd=='compare':
        compare(root,args)
    elif args.cmd in ('shoot','tiles','stage'):
        tiles=[]
        if args.cmd=='tiles':
            tiles=TILES if args.cells=='all' else args.cells.upper().split(',')
            need(set(tiles)<=set(TILES) and len(set(tiles))==len(tiles),'Use A1,B2,... or all')
        for path in args.spec:
            raw=read(path)
            for shot in (raw if isinstance(raw,list) else [raw]):
                shoot(root,args,shot,tiles)
    else:
        page(root,verify=args.cmd=='verify')


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,RuntimeError,KeyError,TypeError,IndexError) as exc:
        print(f'scene: {exc}', file=sys.stderr)
        sys.exit(2)
