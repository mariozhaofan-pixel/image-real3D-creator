"""Offline perspective viewer for the six rendered faces of each audited station."""
import argparse, base64, json, sys
from pathlib import Path
from scene import base, check, digest, dimensions, name, need, read

def generate(root):
    sha,plan,proj=base(root)
    report=read(root/'coverage.json')
    need(sha==report['project_master_sha256'] and report['image_coverage_complete'],'Run a complete orbit audit first')
    need(report['layout']['shots_per_station']==6 and not report['mixed_capture_settings'],'Use six consistent, square views per station')
    stations=[]
    for sid,st in report['stations'].items():
        faces=[]
        for uid in st['planned']:
            d=root/'shots'/name(uid)
            rec=check(d)
            result=read(d/'result.json')
            c=result['camera']
            img=d/result['files']['full']
            row=report['verified'][uid]
            need(rec['master']==sha and digest(d/'result.json')==row['result_sha256'] and
                 digest(img)==row['image_sha256'] and img.resolve().is_relative_to(d.resolve()),'Mismatched face '+uid)
            w,h=dimensions(img)
            need(w==h and w<=2048 and c['shift_x']==c['shift_y']==0 and c['sensor_fit']=='HORIZONTAL'
                 and c['lens_mm']*2<=c['sensor_width_mm'],'Use unshifted square 90°+ views up to 2048px')
            faces.append(dict(pose=c['matrix_world'],k=c['lens_mm']/c['sensor_width_mm'],
                              uri=base64.b64encode(img.read_bytes()).decode('ascii')))
        stations.append(dict(id=sid,yaw=st['yaw_deg'],xyz=st['location'],faces=faces))
    data=dict(title=proj['name'],version=proj['version'],master=sha,stations=stations)
    template=(Path(__file__).resolve().parents[1]/'assets'/'tour.html').read_text(encoding='utf8')
    html=template.replace('__CUBES__',json.dumps(data,ensure_ascii=False,allow_nan=False).replace('<',r'\u003c'))
    (root/'orbit.html').write_text(html,encoding='utf8')
    (root/'orbit-index.json').write_text(json.dumps(dict(master=sha,report=digest(root/'coverage.json'),
        viewer=digest(root/'orbit.html'),faces=list(report['verified'])),indent=2),encoding='utf8')
    print(root/'orbit.html')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project',type=Path)
    try:
        generate(parser.parse_args().project.resolve())
    except (ValueError,OSError,KeyError,TypeError) as e:
        sys.exit('tour: '+str(e))
