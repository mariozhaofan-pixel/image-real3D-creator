"""同母版多站點全向檢查。輸出 scene.py 鏡單，或盤點已渲染的有效鏡位。"""
from __future__ import annotations

import argparse
import hashlib
from itertools import combinations
import json
import math
from pathlib import Path
import re
import struct
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def name(s):
    require(isinstance(s, str) and re.fullmatch(r'[\w\-·（） ]{1,64}', s) and s == s.strip()
            and not re.fullmatch(r'(?i:con|prn|aux|nul|com\d|lpt\d)', s), f'無效名稱 {s!r}')
    return s


def matrix(location, yaw_deg, pitch_deg):
    """Blender 局部 +X 向右、+Y 向上、-Z 向前。兩極仍保留指定橫軸。"""
    a, p = math.radians(yaw_deg), math.radians(pitch_deg)
    s, c, sp, cp = math.sin(a), math.cos(a), math.sin(p), math.cos(p)
    return [[c, -s*sp, -s*cp, location[0]],
            [-s, -c*sp, -c*cp, location[1]],
            [0, cp, -sp, location[2]],
            [0, 0, 0, 1]]


def grid(size, lens, overlap):
    """在最近方位的豎直平面內排俯仰角。視野縮邊後仍須蓋到下一環或極面。"""
    h = 2 * math.atan(18 / lens)
    v = 2 * math.atan(18 * size[1] / (lens * size[0]))
    n = max(4, math.ceil(math.tau / (h * (1-overlap))))
    b = v * (1-overlap) / 2
    cap = min(h, v) * (1-overlap) / 2
    # 四方位與兩極的片門軸對齊。更密的方位用極面內切圓保守估算。
    edge = math.pi/2 - cap if n == 4 else math.atan2(math.cos(cap), math.sin(cap)*math.cos(math.pi/n))
    last = max(0, edge - b)
    levels = math.ceil(last / (2*b))
    step = max(math.pi/2 / (levels+1), last/levels) if levels else 0
    return dict(horizontal_fov_deg=math.degrees(h), vertical_fov_deg=math.degrees(v),
                overlap=overlap, columns=n, yaw_step_deg=360/n, levels_each_side=levels,
                pitch_step_deg=math.degrees(step), shots_per_station=n*(2*levels+1)+2)


def plan_views(plan):
    cfg = plan.get('orbit', plan)
    keys = {'prefix','stations','size','lens_mm','yaw_deg','overlap','state','look','samples',
            'save_blend','exposure','regions'}
    require(isinstance(cfg, dict) and not set(cfg)-keys, '請檢查 orbit 欄位，完整場景計畫需內嵌 orbit')
    stations = cfg['stations']
    require(isinstance(stations, list) and stations, 'stations 至少需要一個站點')
    prefix = name(cfg.get('prefix', 'O1'))
    size, lens = cfg.get('size', [512,512]), cfg.get('lens_mm', 15)
    overlap = cfg.get('overlap', .1)
    require(isinstance(size, list) and len(size)==2 and all(type(x) is int and 4<=x<=65536 for x in size),
            'size 必須是 [寬,高]，各 4 至 65536 像素')
    require(number(lens) and 1<=lens<=5000, 'lens_mm 需在 1 至 5000 之間')
    require(number(overlap) and .02<=overlap<=.8, 'overlap 為 0.02 至 0.8 的視角比例')
    layout = grid(size, lens, overlap)
    require(layout['shots_per_station']*len(stations)<=10000, '計畫超過一萬鏡，請放寬視角或分批規劃')
    common = dict(state=name(cfg.get('state','全向檢查')), look=cfg.get('look',{'lighting':'day'}),
                  quality='proof', threshold=.03,
                  size=size, samples=cfg.get('samples',16), save_blend=cfg.get('save_blend',True))
    require(isinstance(common['look'],dict) and type(common['save_blend']) is bool, '檢查 look 與 save_blend')
    require(type(common['samples']) is int and 1<=common['samples']<=65536, '無效 samples')
    if 'exposure' in cfg:
        require(number(cfg['exposure']), '無效 exposure')
        common['exposure'] = cfg['exposure']
    n, levels = layout['columns'], layout['levels_each_side']
    shots, groups = [], {}
    for station in stations:
        require(isinstance(station,dict) and not set(station)-{'id','location','yaw_deg'}, '檢查站點欄位')
        key, pos = name(station['id']), station['location']
        require(key.casefold() not in {s.casefold() for s in groups}, f'重複的站名 {key}')
        require(isinstance(pos,list) and len(pos)==3 and all(map(number,pos)), f'{key} 缺少有效 XYZ')
        require(all(math.dist(pos,g['location'])>=.01 for g in groups.values()), '站點間距需至少 1 cm')
        yaw = station.get('yaw_deg',cfg.get('yaw_deg',0))
        require(number(yaw), f'{key} 的 yaw_deg 無效')
        yaw %= 360
        poses, seams, rings = {}, [], {}

        def add(tag, az, pitch):
            uid = name(f'{prefix}_{key}_{tag}')
            cam = dict(matrix_world=matrix(pos,az,pitch), lens_mm=lens, sensor_width_mm=36)
            shots.append(dict(id=uid, view=f'{key}_{tag}', camera=cam, **common))
            poses[uid] = dict(yaw_deg=az, pitch_deg=pitch)
            return uid

        for level in [0]+[k*sign for k in range(1,levels+1) for sign in (1,-1)]:
            tag = 'H' if not level else ('U' if level>0 else 'D')+f'{abs(level):02}_'
            row = [add(tag+f'{i:02}', (yaw+i*360/n)%360, level*layout['pitch_step_deg']) for i in range(n)]
            rings[level] = row
            seams.extend(zip(row,row[1:]+row[:1]))
            if level:
                seams.extend(zip(rings[level-(1 if level>0 else -1)], row))
        for direction, sign in [('UP',1),('DOWN',-1)]:
            pole = add(direction,yaw,90*sign)
            seams.extend((uid,pole) for uid in rings[sign*levels])
        groups[key] = dict(location=pos, yaw_deg=yaw, planned=poses, seam_pairs=seams)
    regions = cfg.get('regions', [])
    require(isinstance(regions,list), 'regions 需為陣列')
    for r in regions:
        require(isinstance(r,dict) and not set(r)-{'id','anchors','stations','inspect'}, '檢查 regions 欄位')
        name(r['id'])
        for k in ('anchors','stations'):
            values = r[k]
            require(isinstance(values,list) and values and all(isinstance(i,str) and i.strip() for i in values)
                    and len(set(values))==len(values), f'{r["id"]} 的 {k} 需列出不重複的名稱')
        require(set(r['stations'])<=set(groups), f'{r["id"]} 指向未規劃的站點')
        require(isinstance(r.get('inspect',''),str), 'inspect 需為文字')
    require(len({r['id'] for r in regions})==len(regions), '重複的區域名稱')
    return shots, layout, groups, regions


def verified(folder, required):
    record = read(folder/'index.json')
    files = record['files']
    require(isinstance(files,dict) and set(required)<=files.keys(), f'{folder.name} 缺少封存紀錄')
    for item, sha in files.items():
        path = folder/item
        require(Path(item).name==item and path.resolve().parent==folder.resolve()
                and path.is_file() and path.stat().st_size>0, f'檔案不存在或路徑有誤 {item}')
        with path.open('rb') as f:
            require(hashlib.file_digest(f,'sha256').hexdigest()==sha, f'指紋不符 {item}')
    return record


def camera_measurement(c, expected):
    m = c['matrix_world']
    require(isinstance(m,list) and len(m)==4 and all(isinstance(row,list) and len(row)==4
            and all(map(number,row)) for row in m), '無效的實測相機矩陣')
    for row, ref in zip(m,expected['matrix_world']):
        require(all(abs(x-y)<=2e-5 for x,y in zip(row[:3],ref[:3])) and abs(row[3]-ref[3])<=1e-4,
                '實測位置、朝向或翻滾角不符')
    require(c['sensor_fit']=='HORIZONTAL' and number(c['lens_mm']) and number(c['sensor_width_mm'])
            and abs(c['lens_mm']-expected['lens_mm'])<=.001 and abs(c['sensor_width_mm']-36)<=.001
            and all(number(c[k]) and abs(c[k])<=1e-6 for k in ('shift_x','shift_y')), '實測鏡頭、片門或移軸不符')
    return dict(location=[row[3] for row in m[:3]], matrix_world=m,
                lens_mm=c['lens_mm'], sensor_width_mm=c['sensor_width_mm'],
                yaw_deg=math.degrees(math.atan2(-m[1][0],m[0][0]))%360,
                pitch_deg=math.degrees(math.atan2(-m[2][2],math.hypot(m[0][2],m[1][2]))))


def exposure(folder, spec, master, plan, frame):
    idx = verified(folder, ['result.json']+(['shot.blend'] if spec['save_blend'] else []))
    require(idx['master']==master, '所用母版不符')
    # scene.prepare 會把母版室外體積加入沒有自行指定 bounds 的天氣鏡。
    look = dict(spec['look'])
    if look.get('weather','clear')!='clear' and 'bounds' not in look and 'bounds' in plan:
        look['bounds'] = plan['bounds']
        if 'zones' in plan:
            look.setdefault('zones',plan['zones'])
    require(idx['shot']==dict(spec,look=look), '封存鏡頭規格與此計畫不符')
    result = read(folder/'result.json')
    require(result['frame']==frame and set(result['files'])=={'full'}, '非母版同幀整幅實渲')
    require(result['quality']==spec['quality'] and result['samples']==spec['samples']
            and number(result['threshold']) and abs(result['threshold']-spec['threshold'])<1e-6
            and not result.get('changes'), '採樣設定不符或該鏡另有場景改動')
    image = result['files']['full']
    require(image in idx['files'] and image.lower().endswith('.png'), '整幅 PNG 未封存')
    with (folder/image).open('rb') as f:
        header = f.read(26)
        f.seek(-12,2)
        require(f.read()==b'\0\0\0\0IEND\xaeB\x60\x82','PNG 未完整寫入')
    require(len(header)==26 and header[:16]==b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
            and list(struct.unpack('>II',header[16:24]))==spec['size'] and header[24:]==b'\x10\x02',
            '整幅實渲的像素尺寸或 16-bit RGB 格式不符')
    cam = result['camera']
    measured = camera_measurement(cam,spec['camera'])
    measured.update(image=(Path('shots')/spec['id']/image).as_posix(), size=spec['size'],
                    image_sha256=idx['files'][image], result_sha256=idx['files']['result.json'])
    require(number(result['exposure']) and abs(result['exposure']-spec.get('exposure',result['exposure']))<1e-4,
            '曝光設定不符')
    settings = result['lighting']['settings']
    require(all(settings[k]==look.get(k,default) for k,default in [('lighting','day'),('weather','clear')]),
            '燈光或天氣不符')
    capture = (idx['worker'], result['view'], result['exposure'], settings)
    return measured, cam['anchors'], capture


def seam_uv(a,b):
    """兩個透視視錐取交集。把重疊區內的一條世界射線投回左右兩鏡。"""
    def dot(p,q):
        return sum(x*y for x,y in zip(p,q))

    def axes(c):
        r,u,z,_ = zip(*c['matrix_world'][:3])
        tx = c['sensor_width_mm']/(2*c['lens_mm'])
        return r,u,tuple(-x for x in z),tx,tx*c['size'][1]/c['size'][0]

    r,u,f,tx,ty = axes(a)
    polygon = [[z+i*tx*x+j*ty*y for x,y,z in zip(r,u,f)] for i,j in [(-1,-1),(1,-1),(1,1),(-1,1)]]
    r,u,f,tx,ty = axes(b)
    for axis,t in [(r,tx),(r,-tx),(u,ty),(u,-ty)]:
        normal = [abs(t)*z+math.copysign(1,t)*x for z,x in zip(f,axis)]
        clipped = []
        for p,q in zip(polygon,polygon[1:]+polygon[:1]):
            dp,dq = dot(p,normal),dot(q,normal)
            if dp>=0:
                clipped.append(p)
            if dp*dq<0:
                clipped.append([(x*dq-y*dp)/(dq-dp) for x,y in zip(p,q)])
        polygon = clipped
    if len(polygon)<3:
        return None
    ray = [sum(i) for i in zip(*polygon)]
    pixels = []
    for c in (a,b):
        r,u,f,tx,ty = axes(c)
        w,h = c['size']
        z = dot(f,ray)
        if z<=0:
            return None
        pixels.append([round(.5*w*(1+dot(r,ray)/(z*tx)),3), round(.5*h*(1-dot(u,ray)/(z*ty)),3)])
    return pixels


def region_report(region, groups, anchors, observations):
    """只列出可供目視的像素和基線。射線打到玻璃、枝葉或自身都可能誤報。"""
    points = {}
    for key in region['anchors']:
        if key not in anchors:
            points[key] = dict(two_station_rays=False, issue='母版未登記地標')
            continue
        target = anchors[key]
        sightings, clear = [], {}
        for station in region['stations']:
            for uid in groups[station]['planned']:
                for row in observations.get(uid,[]):
                    if row['id']!=key or row['xyz']!=target or not row['in_frame']:
                        continue
                    sightings.append(dict(station=station, shot=uid, uv=row['uv'],
                                          possible_occluder=row.get('possible_occluder')))
                    if 'possible_occluder' not in row:
                        clear[station] = groups[station]['location']
        angles = []
        for a,b in combinations(clear,2):
            p,q = clear[a],clear[b]
            d,e,base = math.dist(p,target),math.dist(q,target),math.dist(p,q)
            if min(d,e)>0:
                cos = (d*d+e*e-base*base)/(2*d*e)
                angles.append(dict(stations=[a,b], baseline_m=base,
                                   parallax_deg=math.degrees(math.acos(max(-1,min(1,cos))))))
        points[key] = dict(xyz=target,sightings=sightings,station_pairs=angles,
                           no_clear_ray_at=[s for s in region['stations'] if s not in clear],
                           two_station_rays=bool(angles))
    return dict(region,anchors=points)


def audit(root, shots, layout, groups, regions):
    base = verified(root/'base',['master.blend','plan.json','result.json'])
    require(base['project']==read(root/'project.json'), '專案身分與封存資料不符')
    master = base['files']['master.blend']
    plan = read(root/'base/plan.json')
    frame = read(root/'base/result.json')['frame']
    valid, missing, invalid, observations, captures, images = {}, [], {}, {}, {}, {}
    for spec in shots:
        uid = spec['id']
        folder = root/'shots'/uid
        if not folder.is_dir():
            missing.append(uid)
            continue
        try:
            row, rays, capture = exposure(folder,spec,master,plan,frame)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError) as exc:
            invalid[uid] = str(exc)
            continue
        valid[uid], observations[uid], captures[uid] = row, rays, capture
        images.setdefault(row['image_sha256'],[]).append(uid)
    duplicates = [ids for ids in images.values() if len(ids)>1]
    repeated = {uid for ids in duplicates for uid in ids}
    for uid in repeated:
        observations.pop(uid)
    complete = []
    for station, g in groups.items():
        g['unverified'] = [i for i in g['planned'] if i not in observations]
        g['seam_uv'] = [seam_uv(valid[a],valid[b]) if a in observations and b in observations else None
                        for a,b in g['seam_pairs']]
        g['image_coverage_complete'] = not g['unverified'] and None not in g['seam_uv']
        if g['image_coverage_complete']:
            complete.append(station)
    first = next(iter(captures.values()),None)
    mixed = any(c!=first for c in captures.values())
    return dict(project_master_sha256=master, frame=frame, layout=layout, stations=groups,
                planned_count=len(shots), verified_count=len(valid), verified=valid,
                missing=missing, invalid=invalid, duplicate_images=duplicates, mixed_capture_settings=mixed,
                complete_stations=complete, multi_station=len(complete)>=2,
                image_coverage_complete=len(complete)==len(groups),
                regions=[region_report(r,groups,plan.get('anchors',{}),observations) for r in regions],
                geometry_confirmed=False, seams_confirmed=False,
                review='只核對同母版整幅紀錄與相機視野。另查重複畫面、接縫、遮擋、視差、斷面和未見區。')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',type=Path)
    parser.add_argument('--project',type=Path,help='只讀盤點此場景母版及 shots 的實渲紀錄')
    parser.add_argument('--require-complete',action='store_true',help='未拍齊計畫視野時，寫出盤點後回傳 3')
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    if args.require_complete and not args.project:
        parser.error('--require-complete 需要 --project')
    shots, layout, groups, regions = plan_views(read(args.plan))
    if args.project:
        output = audit(args.project.resolve(), shots, layout, groups, regions)
    else:
        output = shots
    data = json.dumps(output, ensure_ascii=False, allow_nan=False, indent=2)
    with args.out.open('x',encoding='utf-8') as f:
        f.write(data+'\n')
    print(f'{len(groups)} 站，每站 {layout["shots_per_station"]} 鏡，共 {len(shots)} 鏡。{args.out}')
    if args.project:
        print(f'吻合 {output["verified_count"]} 鏡，完整站點 {len(output["complete_stations"])}。幾何與接縫待另查。')
        if args.require_complete and not output['image_coverage_complete']:
            sys.exit(3)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        sys.exit(f'orbit: {exc}')
