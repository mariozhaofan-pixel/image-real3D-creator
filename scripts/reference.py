"""Reference custody and same-camera evidence. No synthesis and no image manipulation."""
import math
import json
from scene import asset, check, digest, dimensions, name, need, read, write

ORIGINS = ('user','imagegen','photo')


def forbid_outputs(root, hashes):
    """Reject known project exposures, including byte-identical copies in another folder."""
    if not hashes:
        return
    for folder in ('shots','checks'):
        for path in (root/folder).glob('*/index.json'):
            need(hashes.isdisjoint(read(path)['files'].values()),'Rendered output cannot serve as an original')
    for path in (root/'evidence').glob('*/*/gpu.json'):
        selected=read(path).get('selected') or {}
        need(selected.get('sha256') not in hashes,'COS output cannot serve as an original')
    for path in (root/'evidence').glob('*/regions/**/capture.json'):
        need(all(row['sha256'] not in hashes for row in read(path)['rows']),'Tile cannot serve as an original')


def source_path(path):
    src=path.resolve(strict=True)
    for parent in src.parents:
        if (parent/'project.json').exists() and (parent/'base/index.json').exists():
            need(src.relative_to(parent).parts[0].lower() not in ('shots','checks','evidence','stages'),
                 'Use the actual original, not an earlier scene exposure')


def catalog(root, proj):
    refs = {f'ref-{i}':dict(r,path='refs/'+r['image']) for i,r in enumerate(proj['refs'],1)}
    for idx in sorted((root/'supplements').glob('*/index.json')):
        entry = read(idx)
        key = name(idx.parent.name)
        path = idx.parent/entry['image']
        need(key not in refs and path.parent==idx.parent and digest(path)==entry['sha256'],
             f'Changed reference or duplicate ID {key}')
        refs[key] = dict(entry,path=path.relative_to(root).as_posix())
    for key,ref in refs.items():
        need(list(dimensions(root/ref['path']))==[ref['width'],ref['height']],f'Bad image dimensions {key}')
    forbid_outputs(root,{r['sha256'] for r in refs.values()})
    decision = root/'mother.json'
    if not decision.exists():
        return refs,None
    info = read(decision)
    key = info['ref']
    need(info['sha256']==refs[key]['sha256'] and info['evidence'].strip(),'Mother image or decision changed')
    if (root/'base/mother.json').exists():
        need(digest(decision)==digest(root/'base/mother.json'),'Mother decision differs from frozen record')
    return refs,key


def add(root,proj,args):
    refs, mother = catalog(root,proj)
    if args.cmd=='confirm':
        need(not (root/'base').exists() and not mother,'Freeze a single source before building')
        ref = refs[args.ref]
        need(args.evidence.strip(),'Record the user instruction confirming reuse')
        write(root/'mother.json',dict(ref=args.ref,sha256=ref['sha256'],evidence=args.evidence.strip()))
        plan = read(root/'plan.json')
        plan['size']=[ref['width'],ref['height']]
        (root/'plan.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
        return
    key = name(args.id)
    need(not any((root/folder/key).exists() for folder in ('shots','checks','stages')), 'ID in use by a shot')
    source_path(args.file)
    sha=digest(args.file)
    forbid_outputs(root,{sha})
    need(key not in refs and all(r['sha256']!=sha for r in refs.values()),
         'Duplicate ID or image')
    need(mother or not (root/'base').exists(), 'Register source before building a reference-based master')
    need(args.note.strip(),'Record direction, overlap and disputed details')
    dimensions(args.file)
    d = root/'supplements'/key
    d.mkdir(parents=True)
    record = asset(args.file,d,'original')
    write(d/'index.json',dict(record,origin=args.origin,note=args.note,mother=mother))


def measure(marks, ref, item, result):
    """Use observed ref pixels and the camera actually measured in the Blender scene."""
    w,h=ref['width'],ref['height']
    need([marks['width'],marks['height']]==[w,h] and [item['width'],item['height']]==[w,h],
         'Same native pixel dimensions required. Re-render using the reference size')
    need((marks['view'],marks['state'])==(item['view'],item['state']),
         'Reference view or lighting/weather state differs')
    settings=result['lighting']['settings']
    need(all(marks.get(k)==settings[k] for k in ('lighting','weather')),
         'Reference lighting / weather must match actual settings. Declare lighting and weather in marks.json')
    anchors = {a['id']:a for a in result['camera']['anchors']}
    rows,seen = [],set()
    for point in marks['points']:
        key = point['id']
        need(key not in seen, 'Repeated landmark')
        seen.add(key)
        x,y = point['uv']
        need(0<=x<w and 0<=y<h, f'Invalid observed pixel {key}')
        actual = anchors[key]
        need(actual['in_frame'],f'Landmark outside this view {key}')
        if 'xyz' in point:
            need(math.dist(point['xyz'],actual['xyz'])<1e-5, f'World landmark changed {key}')
        rows.append(dict(id=key,uv=[x,y],projected=actual['uv'],px=round(math.dist(actual['uv'],[x,y]),3),
                         holdout=bool(point.get('holdout')),occluder=actual.get('possible_occluder')))
    need(len(rows)>=4 and len(set(tuple(r['uv']) for r in rows))==len(rows),
         'Mark four or more distinct, distributed landmarks')
    xy=[(a['uv'][0]/w,a['uv'][1]/h) for a in rows if not a['occluder']]
    need(len(xy)>=4,'Measure four clear surface landmarks. Check projected rays and foreground occlusion')
    mx,my = (sum(c)/len(c) for c in zip(*xy))
    xx,yy,xycov=(sum(col)/len(xy) for col in zip(*[((x-mx)**2,(y-my)**2,(x-mx)*(y-my)) for x,y in xy]))
    need(xx*yy-xycov**2>1e-6,'Use dispersed non-collinear landmarks')
    rms=math.sqrt(sum(r['px']**2 for r in rows)/len(rows))
    peak=max(r['px'] for r in rows)
    diag=math.hypot(w,h)
    need(rms<.03*diag and peak<.06*diag, f'Check pose first. RMS {rms:.1f}px, max {peak:.1f}px')
    test=[r['px'] for r in rows if r['holdout'] and not r['occluder']]
    summary=f'地標 {len(rows)} 個 · RMS {rms:.1f} px · 最大 {peak:.1f} px'
    summary+=f' · 保留點最大 {max(test):.1f} px' if test else ' · 無保留點'
    suspects=[r['id'] for r in rows if r['occluder']]
    if suspects:
        summary+=' · 疑遮擋 '+str(len(suspects))+' 處'
    return dict(summary=summary,landmarks=rows)


def binding(root,refkey,refs,item,result,idx,marks):
    ref=refs[refkey]
    need(item['id']!=refkey, 'Use different shot and reference IDs')
    image_sha=digest(root/item['image'])
    need(image_sha!=ref['sha256'], 'A duplicate of the reference is not a comparison')
    report=measure(marks,ref,item,result)
    return dict(ref=refkey,reference_sha256=ref['sha256'],render_sha256=image_sha,
                master=idx['master'],index_sha256=digest(root/item['settings']),
                marks=marks,**report)


def pair_item(root, refs, mother, item, result, idx, action=None):
    key=item['id']
    folder=root/'reviews'/key
    if item['image'].startswith('evidence/'):
        folder=folder/'cos'
    pairfile=folder/'pair.json'
    target=action and getattr(action,'shot',None)==key
    if target and action.cmd=='match':
        need(mother, 'Select the mother image before matching')
        info=binding(root,action.ref,refs,item,result,idx,read(action.marks))
        for other in (root/'reviews').rglob('pair.json'):
            prior=read(other)
            if prior['ref']==action.ref:
                need(all(prior['marks'][k]==info['marks'][k] for k in ('view','state','lighting','weather')),
                     'A reference cannot be assigned to two views or states')
        folder.mkdir(exist_ok=True,parents=True)
        write(pairfile,info)
        print(info['summary'])
    if pairfile.is_file():
        proof=read(pairfile)
        ref=proof['ref']
        need(mother and proof==binding(root,ref,refs,item,result,idx,proof['marks']),f'Changed pair {key}')
        item.update(pairId=ref,pairLabel='母圖' if ref==mother else '補充參考',alignment=proof['summary'])
    else:
        item['unpaired']='無母圖，僅可單看實渲' if not mother else '此機位或狀態尚無核對過的同位參考'
    metrics=folder/'metrics.json'
    if target and action.cmd=='diagnose':
        need(item.get('pairId'),'Match a reference first')
        from fidelity import compare
        report=compare(root/refs[item['pairId']]['path'],root/item['image'])
        report['reference']['path']=refs[item['pairId']]['path']
        report['render']['path']=item['image']
        write(metrics,report)
        print('Inspect',report['focus'])
    if metrics.is_file():
        report=read(metrics)
        need(item.get('pairId') and report['reference']['sha256']==proof['reference_sha256'] and
             report['render']['sha256']==proof['render_sha256'], 'Stale comparison metrics')
        item['metrics']=metrics.relative_to(root).as_posix()
    record=dict(master=idx['master'],index=digest(root/item['settings']),image=digest(root/item['image']),
                pair=digest(pairfile) if pairfile.exists() else None)
    entries=sorted(folder.glob('note-*.json'))
    if target and action.cmd=='review':
        need(action.note.strip(),'Describe the defects or actual user feedback')
        if action.status=='accepted':
            need(action.evidence and action.evidence.strip() and item.get('pairId') and
                 idx['shot'].get('quality')=='production' and 'shot.blend' in idx['files'],
                 'User acceptance requires explicit evidence and a saved, paired production render')
        folder.mkdir(exist_ok=True,parents=True)
        path=folder/f'note-{len(entries)+1:06}.json'
        write(path,dict(record,status=action.status,note=action.note,evidence=action.evidence))
        entries.append(path)
    label='試拍' if idx['shot'].get('quality')!='production' else '精渲候選'
    item['review']=label+' · 未驗收'
    item['quality']=idx['shot'].get('quality','proof')
    if entries:
        prev=read(entries[-1])
        if all(prev.get(k)==v for k,v in record.items()):
            status={'revise':'需返修','candidate':'待用戶確認','accepted':'用戶已確認此鏡'}[prev['status']]
            item['review']=label+' · '+status+' · '+prev['note']
            item['decision']=prev['status']
        else:
            item['review']=label+' · 檔案或對照已變，須複驗'


def coverage_text(root,sha,verify):
    path=root/'coverage.json'
    if not path.exists():
        return '尚未盤點全向視野'
    report=read(path)
    need(sha and report['project_master_sha256']==sha,'Coverage belongs to a different master')
    if verify:
        for uid, row in report['verified'].items():
            d=root/'shots'/name(uid)
            need(digest(d/'result.json')==row['result_sha256'] and
                 digest(d/read(d/'result.json')['files']['full'])==row['image_sha256'],f'Changed coverage {uid}')
    return (f"全向實渲 {len(report['verified'])}/{report['planned_count']} 鏡 · "
            f"{len(report['complete_stations'])} 站齊備 · 接縫、遮擋與背面仍須目視")
