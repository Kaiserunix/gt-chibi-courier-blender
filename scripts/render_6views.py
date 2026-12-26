"""Neutral six-view proof. Run once per empty preview folder. No scene save."""
import bpy as b
import sys, json, argparse, hashlib, struct, zlib
from pathlib import Path
from mathutils import Vector, Matrix
import numpy as np

root=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(root/'scripts'))
from asset_hygiene import strip_png
assert b.app.background and b.app.version==(4,5,18)
assert not b.context.preferences.filepaths.use_scripts_auto_execute
parser=argparse.ArgumentParser()
parser.add_argument('--size',type=int,default=512,choices=[512])
parser.add_argument('--out',help='Default: work/preview_r04/six or work/preview_r04 for --hat-off')
parser.add_argument('--hat-off',action='store_true',help='One close-up only, in a fresh output directory')
parser.add_argument('--blend',default='gt_chibi_courier.blend')
args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
project=(root/args.blend).resolve()
assert root in project.parents and project.suffix=='.blend'
assert Path(b.data.filepath).resolve()==project
out=(root/(args.out or ('work/preview_r04' if args.hat_off else 'work/preview_r04/six'))).resolve()
assert root in out.parents
assert not out.exists() or (not any(out.iterdir()) if not args.hat_off else not (out/'hat_off_check.png').exists())
N=args.size
s=b.context.scene
s.frame_set(1)
dg=b.context.evaluated_depsgraph_get()
bounds=[]
for obj in s.objects:
    if obj.type not in {'MESH','CURVE'} or obj.hide_render: continue
    e=obj.evaluated_get(dg)
    # Curve control radii can greatly overstate the visible bevel extent.
    me=e.to_mesh()
    try:
        a=np.empty(len(me.vertices)*3,dtype='f')
        me.vertices.foreach_get('co',a)
        M=np.array(e.matrix_world)
        xyz=a.reshape(-1,3)@M[:3,:3].T+M[:3,3]
        bounds.extend((xyz.min(axis=0),xyz.max(axis=0)))
    finally: e.to_mesh_clear()
low,high=map(Vector,[np.min(bounds,axis=0),np.max(bounds,axis=0)])
center=(low+high)*.5
span=max(high-low)*1.145
assert 1.0<span<1.6
r=s.render
r.engine='CYCLES'
s.cycles.device='CPU'
s.cycles.samples=4
s.cycles.max_bounces=3
s.cycles.use_denoising=True
s.cycles.denoiser='OPENIMAGEDENOISE'
s.cycles.denoising_use_gpu=False
print('STILLS',r.engine,s.cycles.device,s.cycles.samples,'samples',N,'hat_off',args.hat_off,flush=True)
r.resolution_x=r.resolution_y=N
r.resolution_percentage=100
r.image_settings.file_format='PNG'
r.image_settings.color_mode='RGBA'
r.image_settings.color_depth='8'
r.film_transparent=True
r.use_stamp=False
r.use_compositing=False
s.world.use_nodes=True
bg=s.world.node_tree.nodes.get('Background')
bg.inputs[0].default_value=(.72,.82,1,1)
bg.inputs[1].default_value=.56
def link(data,loc):
    o=b.data.objects.new(data.name,data)
    s.collection.objects.link(o)
    o.location=loc
    return o
def area(name,loc,power,size,tint):
    d=b.data.lights.new(name,'AREA')
    d.energy,d.shape,d.size,d.color=power,'DISK',size,tint
    light=link(d,loc)
    light.rotation_euler=(center-light.location).to_track_quat('-Z','Y').to_euler()
area('Apricot key',(-1.35,-1.85,2.15),100,1.55,(1,.85,.73))
area('Skylight',(1.6,-1.34,1.27),61,1.75,(.72,.86,1))
area('Halo',(1.14,1.32,2.06),108,1.2,(1,.87,.66))
area('Port',(-1.1,1.63,1.02),49,1.66,(.76,.9,1))
area('Bounce',(0,-.6,-1.12),21,1.44,(1,.83,.72))
cam=link(b.data.cameras.new('Inspection'),center)
s.camera=cam
cam.data.type='ORTHO'
cam.data.ortho_scale=span
views=[('front',(0,-1,0)),('right',(1,0,0)),('back',(0,1,0)),
       ('left',(-1,0,0)),('top',(0,0,1)),('bottom',(0,0,-1))]
def digest(f): return hashlib.sha256(f.read_bytes()).hexdigest()
meta=dict(blend=project.name,sha256=digest(project),version=b.app.version_string,
          engine=r.engine,device=s.cycles.device,samples=s.cycles.samples,frame=1,
          projection='ORTHO',center=list(center),scale=span,size=N,views=[])
# Read saved pixels as display-encoded RGBA, keeping the source PNGs unchanged.
def rgba(path,w,h):
    im=b.data.images.load(str(path),check_existing=False)
    im.colorspace_settings.name='Non-Color'
    assert tuple(im.size)==(w,h)
    pixels=np.empty(w*h*4,dtype='f')
    im.pixels.foreach_get(pixels)
    b.data.images.remove(im)
    return pixels.reshape(h,w,4)[::-1]
def write_rgb(path,array):
    def chunk(tag,data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
    h,w=array.shape[:2]
    data=b''.join(bytes([0])+line.tobytes() for line in array)
    path.write_bytes(bytes.fromhex('89504e470d0a1a0a')+
        chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+
        chunk(b'IDAT',zlib.compress(data,7))+chunk(b'IEND',b''))
# Hand-drawn monospaced registration labels for the contact sheet only.
glyph={
 'F':[31,16,16,30,16,16,16], 'R':[30,17,17,30,20,18,17], 'O':[14,17,17,17,17,17,14],
 'N':[17,25,25,21,19,19,17], 'T':[31,4,4,4,4,4,4], 'I':[14,4,4,4,4,4,14],
 'G':[15,16,16,23,17,17,15], 'H':[17,17,17,31,17,17,17], 'B':[30,17,17,30,17,17,30],
 'A':[14,17,17,31,17,17,17], 'C':[15,16,16,16,16,16,15], 'K':[17,18,20,24,20,18,17],
 'L':[16,16,16,16,16,16,31], 'E':[31,16,16,30,16,16,31], 'P':[30,17,17,30,16,16,16],
 'M':[17,27,21,21,17,17,17]}
def panel(im,name,i):
    y,x=np.mgrid[:N,:N]
    w=np.clip(((x-256)/345)**2+((y-215)/435)**2,0,1)[:,:,None]
    paper=[250,250,245]*(1-w)+[215,228,236]*w
    alpha=im[:,:,3:4]
    flat=np.clip(im[:,:,:3]*255*alpha+paper*(1-alpha),0,255).astype('uint8')
    flat[:2]=flat[:,:2]=flat[-2:]=flat[:,-2:]=[255,255,255]
    flat[22:36,20:25]=[244,112,44]
    for k,ch in enumerate(name.upper()):
        for row,mask in enumerate(glyph[ch]):
            for col in range(5):
                if mask&(16>>col):
                    yy,xx=22+row*2,34+14*k+2*col
                    flat[yy:yy+2,xx:xx+2]=[27,54,83]
    for k in range(6):
        xx=N-72+k*9
        flat[27:32,xx:xx+5]=[25,85,104] if k==i else [175,198,210]
    return flat
out.mkdir(parents=True,exist_ok=True)
if args.hat_off:
    cap=b.data.collections['Station cap']
    cap.hide_viewport=cap.hide_render=True
    b.context.view_layer.update()
    assert not any(o.visible_get() for o in cap.all_objects)
    focus=Vector((0,0,.835))
    offset=Vector((.45,-1,.28)).normalized()*3
    cam.location=focus+offset
    cam.rotation_euler=(-offset).to_track_quat('-Z','Y').to_euler()
    cam.data.ortho_scale=.56
    path=out/'hat_off_check.png'
    r.filepath=str(path)
    assert 'FINISHED' in b.ops.render.render(write_still=True)
    strip_png(path)
    pixels=rgba(path,N,N)
    assert pixels[:,:,3].max()>.9 and pixels[:3,:,3].max()<.01
    assert digest(project)==meta['sha256']
    print('HAT_OFF',path.name,digest(path),'unchanged source',digest(project))
    sys.exit(0)
sheet=np.empty((2*N,3*N,3),np.uint8)
for i,(name,axis) in enumerate(views):
    z=Vector(axis)
    y=Vector((0,0,1)) if not axis[2] else Vector((0,axis[2],0))
    x=y.cross(z)
    mat=Matrix([x,y,z]).transposed().to_4x4()
    mat.translation=center+z*3
    cam.matrix_world=mat
    path=out/(name+'.png')
    r.filepath=str(path)
    assert 'FINISHED' in b.ops.render.render(write_still=True)
    # Blender's PNG writer can add tEXt/eXIf/pHYs/oFFs chunks containing
    # machine-specific information. Keep only the image-bearing chunks.
    strip_png(path)
    im=rgba(path,N,N)
    mask=im[:,:,3]>.01
    ys,xs=np.nonzero(mask)
    assert len(xs)>0 and np.std(im[mask,:3])>.025,name
    box=[int(v) for v in (xs.min(),ys.min(),xs.max(),ys.max())]
    margin=min(box[0],box[1],N-1-box[2],N-1-box[3])
    assert margin>1,name
    meta['views'].append(dict(view=name,axis=axis,up=list(y),file=path.name,
        matrix_world=[list(row) for row in mat],alpha_pixels=len(xs),bbox_xyxy=box,
        margin_px=margin,sha256=digest(path)))
    print('PROOF',name,N,N,'alpha_pixels',len(xs),'bbox',box,'margin_px',margin,flush=True)
    xx,yy=i%3*N,i//3*N
    sheet[yy:yy+N,xx:xx+N]=panel(im,name,i)
assert len({v['sha256'] for v in meta['views']})==6
proof=out/'six_view_audit.png'
write_rgb(proof,sheet)
assert rgba(proof,3*N,2*N).std()>.025
meta['sheet']=dict(file=proof.name,sha256=digest(proof),size=[N*3,N*2])
(out/'views.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf8')
assert digest(project)==meta['sha256']
print('PASS 6 distinct proofs and sheet',N*3,N*2,'unchanged source',digest(project))
