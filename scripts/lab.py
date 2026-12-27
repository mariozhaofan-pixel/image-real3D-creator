"""Pass a frozen Blender shot through the original COS Backplate Lab v1.1 tools."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from scene import base, blender, check, digest, name, need, page, read, TILES, write


def locate(override):
    places = [override] if override else [
        os.getenv("COS_LAB_HOME"),
        Path(__file__).resolve().parents[2] / 'cosplay-BLender-UE5-Skill',
        Path(__file__).resolve().parents[2] / 'cos-backplate-lab',
        Path.home() / '.codex/skills/cos-backplate-lab',
        Path(__file__).resolve().parents[2] / '場景復用機器_工具' / 'cos-backplate-lab'
    ]
    for folder in places:
        if folder and all((Path(folder)/'scripts'/f).is_file() for f in
                          ['blind.py','gpu_render.py','detail_gate.py','audit_scene.py']):
            return Path(folder).resolve()
    raise FileNotFoundError('Set COS_LAB_HOME or --lab to a trusted COS Backplate Lab installation')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('doctor','audit','regions','check','render'))
    p.add_argument('project',type=Path,nargs='?')
    p.add_argument('shot',nargs='?')
    p.add_argument('--lab',type=Path)
    p.add_argument('--blender',type=Path)
    p.add_argument('--format',choices=['png','exr','multilayer'],default='png')
    a=p.parse_args()
    lab=locate(a.lab)
    print('COS Backplate Lab',lab,flush=True)
    def call(script,*args):
        subprocess.run([sys.executable,'-B','-X','utf8',lab/'scripts'/script,*args],cwd=lab,check=True)
    if a.action=='doctor':
        call('blind.py','doctor')
        return
    if a.project is None or a.shot is None:
        p.error('Expected project and shot id')
    root=a.project.resolve()
    key=name(a.shot)
    sha=base(root)[0]
    # Keep a fixed path for the whole review cycle even if a preview is added later.
    d=root/'stages'/key
    if not d.exists():
        d=root/'shots'/key
    record=check(d)
    need(record['master']==sha and 'shot.blend' in record['files'],'Stage this shot first')
    shot=d/'shot.blend'
    frame=str(read(d/'result.json')['frame'])
    evidence=root/'evidence'/key
    evidence.mkdir(parents=True,exist_ok=True)
    regions=evidence/'regions'
    if a.action=='audit':
        subprocess.run([blender(a.blender),'-b','--factory-startup','--disable-autoexec',shot,
                        '--python-exit-code','19','--python',lab/'scripts/audit_scene.py','--',
                        evidence/'audit.json'],cwd=lab,check=True)
    elif a.action=='check':
        call('detail_gate.py','check',regions,'--scene',shot,'--frame',frame)
    else:
        folder=regions if a.action=='regions' else evidence/('final-'+a.format)
        need(not folder.exists(),f'Already exists: {folder}. Use a new shot id for changes.')
        task=['--task','tiles'] if a.action=='regions' else ['--detail',regions,'--format',a.format]
        call('gpu_render.py','render',folder,'--scene',shot,'--frame',frame,
             '--blender',blender(a.blender),*task)
        selected=read(folder/'gpu.json')['selected']
        output=folder/selected['output']
        need(output.resolve().is_relative_to(folder.resolve()) and digest(output)==selected['sha256'],
             'Render output mismatch')
        if a.action=='regions':
            data=read(output)
            need(data['source_sha256']==digest(shot) and [i['id'] for i in data['rows']]==TILES,
                 'Incomplete regional capture or different shot')
            print('Open',output.parent/'detail.html')
            page(root,verify=True)
        elif a.format=='png':
            check(d)
            need(base(root)[0]==sha and digest(shot)==record['files']['shot.blend'],'Changed shot')
            write(folder/'binding.json',dict(master=sha,shot=digest(shot),output=digest(output)))
            page(root,verify=True)
    check(d)


if __name__=='__main__':
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode or 1)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print(f'lab: {exc}',file=sys.stderr)
        sys.exit(1)
