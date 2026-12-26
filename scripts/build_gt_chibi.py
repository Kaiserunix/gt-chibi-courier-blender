"""Northwind • Orbital Post. Original construction in mm, stored in metres."""
import bpy as b
import sys, argparse
from pathlib import Path
from math import asin, sin, cos, pi, exp, atan2, sqrt, radians as rad
from mathutils import Vector as V, Matrix, Euler
from functools import partial

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'scripts'))
from asset_hygiene import clean_ui
parser=argparse.ArgumentParser()
parser.add_argument('--out',default='gt_chibi_courier.blend')
options=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
OUT=(ROOT/options.out).resolve()
assert ROOT in OUT.parents and OUT.suffix=='.blend'
OUT.parent.mkdir(parents=True,exist_ok=True)
assert b.app.version == (4,5,18) and b.app.background and not b.data.filepath
assert not b.context.preferences.filepaths.use_scripts_auto_execute
assert not OUT.exists(), 'Build in a clean directory to preserve the review copy'
ctx = b.context
s = ctx.scene
# The factory sequencer's empty Editing block can retain an image directory.
if s.sequence_editor:
    assert not len(s.sequence_editor.strips)
    s.sequence_editor_clear()
s.name = 'Northwind  |  ORBITAL POST  •  07'
s.unit_settings.system = 'METRIC'
s.render.fps = 24
s.render.filepath = '//previews/'
s.frame_start, s.frame_end = 1, 80
s.view_settings.view_transform = 'AgX'
s.view_settings.look = 'AgX - Medium High Contrast'
ctx.preferences.filepaths.save_version = 0
for obj in list(b.data.objects): b.data.objects.remove(obj, do_unlink=True)
for c in list(b.data.collections): b.data.collections.remove(c)
b.data.orphans_purge(do_recursive=True)

def group(name, parent=None):
    c = b.data.collections.new(name)
    (parent or s.collection).children.link(c)
    return c

body,hair,wear,post = [group(n) for n in ('01_Chibi_Body_Face','02_Stylized_Hair',
    '03_Outfit_Boots','04_Courier_Props')]
base,face = group('Base • quad shells',body),group('Expression • layered face',body)
hat,hood,bib,cape,boots = [group(n,wear) for n in ('Station cap','Hoodie','Dungarees','Flight cape','Moon boots')]
sat,strap,lamp,mail = [group(n,post) for n in ('Satchel','Crossbody sling','Beacon','Letters')]
def link(name,data,col):
    o=b.data.objects.new(name,data)
    col.objects.link(o)
    return o

def rgb(h):
    return tuple(((int(h[i:i+2],16)/255+.055)/1.055)**2.4 for i in (0,2,4))+(1,)
def paint(name,hex,r=.48,metal=0,glow=0,grain=0,gradient=None):
    m=b.data.materials.new(name)
    m.diffuse_color=rgb(hex)
    m.use_nodes=True
    nodes,L=m.node_tree.nodes,m.node_tree.links
    p=nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value=rgb(hex)
    p.inputs['Roughness'].default_value=r
    p.inputs['Metallic'].default_value=metal
    if glow:
        p.inputs['Emission Color'].default_value=rgb(hex)
        p.inputs['Emission Strength'].default_value=glow
    def new(typ,x,y):
        n=nodes.new('ShaderNode'+typ)
        n.location=(x,y)
        return n
    if grain:
        n=new('TexNoise',-770,-110)
        n.inputs['Scale'].default_value=grain
        n.inputs['Detail'].default_value=2
        bump=new('Bump',-405,-160)
        bump.inputs['Strength'].default_value=.19
        bump.inputs['Distance'].default_value=.00055
        L.new(n.outputs['Fac'],bump.inputs['Height'])
        L.new(bump.outputs[0],p.inputs['Normal'])
        p.inputs['Sheen Weight'].default_value=.09
    if gradient:
        tex=new('TexCoord',-1030,280)
        sep=new('SeparateXYZ',-800,290)
        ramp=new('ValToRGB',-535,300)
        L.new(tex.outputs['Generated'],sep.inputs[0])
        L.new(sep.outputs[2],ramp.inputs[0])
        for e,h,pos in zip(ramp.color_ramp.elements,[hex,gradient],[.12,.87]):
            e.color=rgb(h)
            e.position=pos
        L.new(ramp.outputs[0],p.inputs['Base Color'])
    return m

skin=paint('Apricot • skin','FFC19C',.55)
blush=paint('Rosewater • cheeks','F58473',.63)
white=paint('Porcelain • sclera','FFF5DF',.24)
ink=paint('Black cherry • lashes','30182A',.55)
iris=paint('Tidal iris','43E4CA',.2,gradient='113254')
pupil=paint('Midnight • pupil','11132A',.18)
spark=paint('Starlight','FFFEF0',.17,glow=.65)
lip=paint('Cranberry','5D1E30',.62)
tongue=paint('Peach soda','FF7772')
choc=paint('Maple curls','B75235',.4,gradient='492134')
dark=paint('Roasted chestnut','723127',.44,gradient='361B32')
streak=paint('Toffee','E48348')
navy=paint('Flight twill','18345B',.64,grain=110)
blue=paint('Blue denim','275287',.63,grain=125)
milk=paint('Oat fleece','FFF0CC',.67,grain=93)
orange=paint('Solar wind • cape','FF681F',.53,grain=140)
red=paint('Vermilion • lining','B12E21',.54)
tan=paint('Ochre • waxed canvas','E48B35',.62,grain=102)
leather=paint('Chestnut • leather','843820',.41,grain=73)
sole=paint('India ink • rubber','101932',.55)
patent=paint('Marine • patent','1C3859',.28)
gold=paint('Honey brass','FFB83C',.27,.64)
light=paint('Signal • adjust Emission Strength','44FFFA',.22,.13,3.0)
aqua=paint('Enamel • lagoon','0ABCBF',.28,.14)
paper=paint('Ivory mail','FFF7D9',.73)

sides=[(1,'.L'),(-1,'.R')]
D=b.data.armatures.new('Relay | FK • IK')
rig=link('Courier',D,body)
ctx.view_layer.objects.active=rig
rig.select_set(True)
D.display_type='BBONE'
b.ops.object.mode_set(mode='EDIT')
def bone(name,a,z,parent=None,control=False,pole=None):
    e=D.edit_bones.new(name)
    e.head=V(a)*.001
    e.tail=V(z)*.001
    if parent: e.parent=D.edit_bones[parent]
    if pole:
        axis=(e.tail-e.head).normalized()
        e.align_roll((V(pole)-V(a)).cross(axis))
    e.use_deform=not control
    e.bbone_x=e.bbone_z=.006 if control else .004
    return name

bone('Root',(0,0,0),(0,-130,0),control=True)
bone('Pelvis',(0,0,328),(0,0,404),'Root')
bone('Spine',(0,0,404),(0,0,495),'Pelvis')
bone('Chest',(0,0,495),(0,0,592),'Spine')
bone('Neck',(0,0,592),(0,0,654),'Chest')
bone('HeadScale',(0,0,654),(0,0,692),'Neck',True)
H=bone('Head',(0,0,692),(0,0,951),'HeadScale')
bone('Crest',(92,12,961),(128,5,1070),H)
bag_offset=V((-58,-39,0))
bone('Bag',V((155,-116,420))+bag_offset,V((155,-116,293))+bag_offset,'Spine')
bone('Beacon',(-260,-55,335),(-260,-55,196),None)
chains=[]
for j,t in sides:
    shoulder=(j*117,0,548)
    elbow=(j*197,10,452)
    wrist=(j*248,-45,356)
    hip=(j*69,0,347)
    knee=(j*77,-17,226)
    ankle=(j*84,0,104)
    bone('Clavicle'+t,(j*24,0,556),shoulder,'Chest')
    bone('Hand'+t,wrist,(j*262,-60,301))
    bone('Thumb'+t,(j*230,-68,337),(j*225,-86,310),'Hand'+t)
    bone('Grip'+t,(j*255,-66,325),(j*266,-81,298),'Hand'+t)
    bone('Foot'+t,ankle,(j*84,-71,49))
    bone('Toe'+t,(j*84,-71,49),(j*84,-138,46),'Foot'+t)
    bone('Temple'+t,(j*158,-58,870),(j*176,-63,682),H)
    bone('Brow'+t,(j*72,-149,815),(j*112,-149,819),H)
    for i in range(3):
        def tail(k): return (j*(72+30*k),67+43*k,590-85*k)
        bone('Cape%d'%i+t,tail(i),tail(i+1),'Chest' if not i else 'Cape%d'%(i-1)+t)
    for part,top,low,a,c,d,parent,pole,end in [
        ('Arm','UpperArm','Forearm',shoulder,elbow,wrist,'Clavicle'+t,(j*207,265,447),'Hand'),
        ('Leg','Thigh','Shin',hip,knee,ankle,'Pelvis',(j*76,-292,223),'Foot')]:
        # Put the pole in the actual plane of the three rest joints.
        bend=V(c)-V(a)
        pole=V(c)+255*(bend-bend.project(V(d)-V(a))).normalized()
        bone(top+t,a,c,parent,pole=pole)
        bone(low+t,c,d,top+t)
        D.edit_bones[low+t].use_connect=True
        D.edit_bones[end+t].parent=D.edit_bones[low+t]
        ik=bone('IK_'+part+t,d,V(d)+V((0,-60,0)),'Root',True)
        pt=bone('Pole_'+part+t,pole,pole+V((0,0,55)),'Root',True)
        chains.append((low+t,ik,pt))
D.edit_bones['Beacon'].parent=D.edit_bones['Hand.R']
b.ops.object.mode_set(mode='POSE')
P=rig.pose.bones
for pb in P:
    pb.rotation_mode='QUATERNION'
    pb.color.palette='THEME04' if pb.bone.use_deform else 'THEME03'
for low,ik,pt in chains:
    con=P[low].constraints.new('IK')
    con.name='FK  0  |  IK  1'
    con.target=con.pole_target=rig
    con.subtarget,con.pole_subtarget=ik,pt
    con.chain_count=2
    con.use_stretch=False
    con.influence=0
lim=P['HeadScale'].constraints.new('LIMIT_SCALE')
lim.owner_space='LOCAL'
for ax in 'xyz':
    for op,val in [('min',.90),('max',1.12)]:
        setattr(lim,'use_'+op+'_'+ax,True)
        setattr(lim,op+'_'+ax,val)
b.ops.object.mode_set(mode='OBJECT')
ctx.view_layer.update()

def attach(o,bn):
    if isinstance(bn,str):
        o.parent=rig
        o.parent_type='BONE'
        o.parent_bone=bn
        mat=D.bones[bn].matrix_local.copy()
        mat.translation=D.bones[bn].tail_local
        o.matrix_parent_inverse=mat.inverted()
    elif bn:
        groups={}
        for v in o.data.vertices:
            for name,w in bn(*(v.co*1000)).items():
                if w<1.e-7: continue
                if name not in groups: groups[name]=o.vertex_groups.new(name=name)
                groups[name].add([v.index],w,'REPLACE')
        mod=o.modifiers.new('Volume • Courier','ARMATURE')
        mod.object=rig
        mod.use_deform_preserve_volume=True
    return o

def rigid(n): return lambda *p:{n:1}
def mix(a,b,t):
    u=min(1,max(0,t))
    u=u*u*(3-2*u)
    return {a:1-u,b:u}
def mesh(c,name,m,verts,faces,bn,sub=0,thick=0,edge=0):
    d=b.data.meshes.new(name)
    d.from_pydata([V(v)*.001 for v in verts],[],faces)
    d.update()
    o=link(name,d,c)
    d.materials.append(m)
    for f in d.polygons: f.use_smooth=True
    attach(o,bn)
    if sub:
        md=o.modifiers.new('Soft form','SUBSURF')
        md.levels=md.render_levels=sub
    if thick:
        md=o.modifiers.new('Lining','SOLIDIFY')
        md.thickness=thick*.001
        md.offset=0
    if edge:
        md=o.modifiers.new('Rolled edges','BEVEL')
        md.width=edge*.001
        md.segments=3
        md.harden_normals=True
        o.modifiers.new('Panel normals','WEIGHTED_NORMAL')
    return o

def sp(a,p): return abs(a)**p*(1 if a>=0 else -1)
def loft(c,name,m,rows,bn,n=24,p=1,sub=1,closed=True,warp=None,thick=0):
    # Latitudes, with concentric square-to-disc grids closing both poles.
    vv,ff=[],[]
    def point(i,t,k=1):
        z,x,y,w,d=rows[i]
        xyz=(x+w*sp(k*cos(t),p), y+d*sp(k*sin(t),p), z)
        return warp(*xyz) if warp else xyz
    for i in range(len(rows)):
        for h in range(n):
            vv.append(point(i,2*pi*h/n))
            if i:
                a=(i-1)*n+h
                r=(i-1)*n+(h+1)%n
                ff.append((a,r,r+n,a+n))
    if closed:
        M=n//4
        assert n%8==0
        for i in (0,len(rows)-1):
            ids={}
            for u in range(M+1):
                for v in range(M+1):
                    x,y=2*u-M,2*v-M
                    l=max(abs(x),abs(y))
                    if not l: t=0
                    elif abs(x)>=abs(y): t=(pi if x<0 else 0)+pi*y/(4*x)
                    else: t=pi/2+(pi if y<0 else 0)-pi*x/(4*y)
                    if l==M: a=n*i+round(t*n/(2*pi))%n
                    else:
                        a=len(vv)
                        vv.append(point(i,t,l/M))
                    ids[u,v]=a
                    if u*v:
                        f=(ids[u-1,v-1],ids[u,v-1],a,ids[u-1,v])
                        ff.append(f if i else f[::-1])
    return mesh(c,name,m,vv,ff,bn,sub,thick)
def oval(c,name,m,pos,r,bn,sub=1,n=16,warp=None,p=1):
    x,y,z=pos
    a,d,h=r
    return loft(c,name,m,[(z+h*sin(t),x,y,a*cos(t),d*cos(t)) for t in
        [-pi/2+.12,-1.17,-.78,-.39,0,.39,.78,1.17,pi/2-.12]],bn,n,p,sub,warp=warp)
def box(c,name,m,pos,size,bn,edge=3,rot=(0,0,0)):
    mat=Euler(tuple(map(rad,rot))).to_matrix()
    vv=[V(pos)+mat@V((x*size[0]/2,y*size[1]/2,z*size[2]/2)) for z in (-1,1)
        for x,y in [(-1,-1),(1,-1),(1,1),(-1,1)]]
    return mesh(c,name,m,vv,[(3,2,1,0),(4,5,6,7)]+[(i,(i+1)%4,4+(i+1)%4,4+i) for i in range(4)],bn,edge=edge)
def cord(c,name,m,pts,w,bn,loop=False,poly=False):
    d=b.data.curves.new(name,'CURVE')
    d.dimensions='3D'
    d.resolution_u=9
    d.bevel_depth=w*.001
    d.bevel_resolution=4
    d.use_fill_caps=True
    a=d.splines.new('POLY' if poly else 'BEZIER')
    points=a.points if poly else a.bezier_points
    points.add(len(pts)-1)
    for h,pt in zip(points,pts):
        xyz=V(pt[:3])*.001
        h.co=(*xyz,1) if poly else xyz
        if not poly: h.handle_left_type=h.handle_right_type='AUTO'
        h.radius=pt[3] if len(pt)>3 else 1
    a.use_cyclic_u=loop
    d.materials.append(m)
    return attach(link(name,d,c),bn)
def ring(c,name,m,row,w,bn,p=1,warp=None):
    z,x,y,a,d=row
    pts=[]
    for i in range(32):
        t=i*pi/16
        pt=(x+a*sp(cos(t),p),y+d*sp(sin(t),p),z)
        pts.append(warp(*pt) if warp else pt)
    return cord(c,name,m,pts,w,bn,True)
def disc(c,name,m,x,y,z,r,d,bn):
    return oval(c,name,m,(x,y,z),(r,d,r),bn)
def star(c,name,m,x,y,z,w,h,bn):
    pts=[(x+w*rr*cos(i*pi/4),y+dy,z+h*rr*sin(i*pi/4)) for dy in (-2,2)
        for i,rr in enumerate([1,.4]*4)]
    return mesh(c,name,m,pts,[tuple(range(8)),tuple(reversed(range(8,16)))]+
        [(i,i+8,(i+1)%8+8,(i+1)%8) for i in range(8)],bn,edge=.65)

# Face fitted to a softened cranium. Front points toward -Y.
def g(x,z,a,h,w,d): return exp(-((abs(x)-a)/w)**2-((z-h)/d)**2)
def section(z):
    q=(z-800)/160
    k=max(0,1-abs(q)**2.26)**(1/2.26)
    return 185*k*(1+.038*q),158*k,5+9*q
def relief(x,z):
    return 4*g(x,z,76,759,46,36)-8*g(x,z,0,726,14,14)-5*g(x,z,101,714,47,26)-6*g(x,z,0,699,43,30)
def surface(x,z):
    w,d,y=section(z)
    return y-d*max(0,1-abs(x/max(.01,w))**2.38)**(1/2.38)+relief(x,z)
def form(x,y,z):
    return (x,y+(relief(x,z) if y<0 else 0),z)
headrows=[]
for i in range(57):
    z=800+160*sin((i-28)/28*1.536)
    w,d,y=section(z)
    headrows.append((z,0,y,w,d))
head=loft(base,'Head',skin,headrows,rigid(H),96,1/2.38*2,1,warp=form)
keys=['Smile_Squint','Blink','Surprise','Cheek_Puff','Cheer_Open','Pout']
def expression(idx,x,y,z,part):
    a=abs(x)
    sg=1 if x>0 else -1
    if y>-35 or z>866 or z<646: return (x,y,z)
    eye=g(x,z,75,765,48,32)
    lipmask=g(x,z,0,696,41,21)
    cheek=g(x,z,104,712,45,32)
    dx=dy=dz=0
    if idx==0: dz=6*cheek+4*eye+lipmask*(a*.28-2)
    if idx==1: dz=(756-z)*eye*.32
    if idx==2: dz=(z-757)*eye*.33-5*lipmask
    if idx==3: dx,dy,dz=sg*10*cheek,-13*cheek,4*cheek-2*lipmask
    if idx==4: dz=-12*g(x,z,0,680,48,22)
    if idx==5: dz=lipmask*(4-.35*a)-5*cheek-3*eye
    if part=='eye':
        u=(a-76)/45
        if idx in (0,1): dz=(764+11*(1-u*u) if idx==0 else 754+4*u*u)-z+(z-760)*.009
        if idx==2: dz=(z-758)*.135+1
        if idx==5: dz=-6*u-3
    if part=='brow': dz=[7,-3,14,-5,8,2-13*(a-76)/32][idx]
    if part=='mouth':
        dx=x*[.22,0,-.50,-.56,.26,-.23][idx]
        dz=[(z-697)*.32+6*(a/25)**2,0,(z-697)*1.23-2,701-z+(z-697)*.23,
            (z-697)*1.02-5,696-z+(z-697)*.25-10*(a/25)**2][idx]
    if part!='head':
        dy+=surface(x+dx,z+dz)-surface(x,z)
    return x+dx,y+dy,z+dz

def animate(o,part):
    o.shape_key_add(name='Basis')
    for idx,name in enumerate(keys):
        key=o.shape_key_add(name=name,from_mix=False)
        for v in key.data:
            v.co=V(expression(idx,*(v.co*1000),part))*.001
        if o!=head:
            drv=key.driver_add('value').driver
            drv.type='AVERAGE'
            target=drv.variables.new().targets[0]
            target.id_type='KEY'
            target.id=head.data.shape_keys
            target.data_path='key_blocks["%s"].value'%name
    return o
animate(head,'head')
def patch(name,m,x,z,w,h,depth,part,bn=H,slope=0,arch=0):
    def project(X,Y,Z):
        u=(X-x)/w
        Z+=slope*u+arch*(1-u*u)
        return X,Y+surface(X,Z)-depth,Z
    return animate(oval(face,name,m,(x,0,z),(w,min(1.3,depth*.52),h),bn,1,32,project),part)
for j,t in sides:
    oval(base,'Ear'+t,skin,(j*181,0,739),(31,22,39),rigid(H))
    oval(face,'Concha'+t,blush,(j*190,-15,737),(16,9,24),H)
    disc(face,'Polaris stud'+t,gold,j*187,-18,710,8,7,H)
    # Put the lash shell just in front of the sclera so the side profile
    # keeps a readable layered eye edge instead of merging into the white.
    patch('Velvet lash'+t,ink,j*76,761,46,46,5.2,'eye',slope=j*4)
    patch('Eye'+t,white,j*76,758,43,42,4.1,'eye',slope=j*3)
    for nm,m,off,z,w,h,d in [
        ('Iris line',ink,-3,759,33,42,6),('Iris',iris,-3,759,30,39,7.9),
        ('Pupil',pupil,-3,765,22,31,9.5),('Reflex',aqua,-1,733,12,4,11)]:
        patch(nm+t,m,j*(76+off),z,w,h,d,'eye')
    patch('Catch'+t,spark,j*73-11,780,9,10,13,'eye')
    patch('Glint'+t,spark,j*73+12,749,4.5,4.5,13,'eye')
    patch('Flick'+t,ink,j*115,789,14,4,3,'eye',slope=j*9)
    patch('Brow'+t,dark,j*76,817,30,5.7,3,'brow','Brow'+t,slope=-j*4,arch=6)
    patch('Rouge'+t,blush,j*111,707,24,9,1.7,'blush')
    for i in range(3):
        patch('Freckle'+t+str(i),milk,j*(99+i*8),707+i,1.8,2.6,3.2,'blush',slope=1.3)
patch('Smile',lip,0,700,26,11,2.8,'mouth',arch=-4)
patch('Tongue',tongue,0,691,16,4.8,4.6,'mouth',arch=1)
patch('Button nose',blush,0,726,6,2.6,1.7,'nose')

# Keep the nape silhouette and roll the upper rings forward into a full crown.
loft(hair,'Nape',dark,[(801+157*sin(t),0,72,199*cos(t),134*cos(t))
    for t in (-pi/2+.12,-1.17,-.78,-.39,0)]+[
    (850,0,28,203,166),(884,0,11,196,170),(931,0,12,157,142),
    (968,0,16,91,85),(981,0,17,22,19)],H,40,.88,2)
for i in range(13):
    t=(i-6)*.255
    x,y=sin(t),cos(t)
    cord(hair,'Marcel %02d'%i,choc if i%3 else dark,[
        (148*x,115*y+25,915,.62),(169*x,145*y+33,835,1.15),
        (172*x,153*y+28,752,1.08),(152*x+12,142*y+30,690+14*cos(3*t),.73),
        (159*x+23,140*y+23,675+13*cos(3*t),.04)],36,H)
for j,t in sides:
    cord(hair,'Temple'+t,choc,[(j*138,-69,903,.78),(j*164,-77,841,1.11),
        (j*166,-75,782,.88),(j*161,-79,735,.53),(j*169,-82,719,.04)],33,'Temple'+t)
    cord(hair,'Flip'+t,dark,[(j*180,44,799,.9),(j*189,46,734,.84),
        (j*196,36,687,.72),(j*224,21,698,.03)],32,'Temple'+t)
for i,path in enumerate([
    [(-46,-93,924,.6),(-112,-105,887,1.05),(-150,-102,846,.84),(-158,-107,799,.04)],
    [(14,-117,929,.7),(-40,-141,887,1.15),(-95,-143,858,.74),(-126,-143,827,.025)],
    [(76,-106,923,.75),(39,-146,887,1.09),(3,-161,850,.79),(-40,-162,829,.03)],
    [(63,-95,923,.65),(91,-134,891,1),(126,-134,853,.76),(143,-126,815,.02)],
    [(119,-73,922,.6),(147,-101,877,.9),(170,-96,849,.6),(183,-84,814,.03)]]):
    cord(hair,'Brioche fringe %d'%i,choc,path,36,H)
cord(hair,'Honey glissade',streak,[(51,-184,886,.04),(28,-191,867,.82),(2,-189,848,.05)],4,H)
cord(hair,'Crest',choc,[(75,22,910,1.08),(99,14,942,1.04),(111,11,963,.9),
    (156,8,1033,1),(189,0,1052,.68),(209,-5,1033,.38),(192,-9,1020,.02)],13,'Crest')
cord(hair,'Crest twin',dark,[(93,35,907,1.12),(110,25,948,1.08),
    (121,14,979,1),(175,17,1014,.8),(222,5,1004,.05)],9,'Crest')

# Tilted conductor's cap, bullion edge and winged envelope insignia.
def tilt(x,y,z): return (x,y+10,z-.078*x+.033*y)
def crown(n,m,L):
    return loft(hat,n,m,[(z,0,0,x,y) for z,x,y in L],H,48,.94,2,warp=tilt)
crown('Station cap',navy,[(886,172,164),(893,192,184),(933,234,208),(970,234,208),
    (994,212,190),(1013,159,149),(1021,83,77),(1022,15,15)])
crown('Cap band',orange,[(880,184,170),(883,197,183),(913,207,191),(918,204,188)])
for z,w,d in [(886,197,183),(914,207,191),(971,231,206)]:
    ring(hat,'Bullion',gold,(z,0,0,w,d),3.4,H,.94,tilt)
oval(hat,'Peak',patent,(0,-126,884),(177,105,15),H,2,40,tilt,p=.78)
cord(hat,'Peak braid',gold,[tilt(171*sin(i*pi/32),-125-103*sp(cos(i*pi/32),.78),885)
    for i in range(-15,16)],3,H)
oval(hat,'Top stud',gold,(0,10,1025),(21,21,9),H)
for i in range(6):
    v=i*pi/3
    cord(hat,'Crown seam',blue,[tilt(w*cos(v),d*sin(v),z) for z,w,d in
        [(1023,15,15),(1012,159,149),(994,212,190),(974,230,205)]],1.8,H)
for j,t in sides:
    oval(hat,'Rivet'+t,gold,tilt(202*j,-24,903),(7,14,13),H)
    for i in range(3):
        x=j*(65-i*5)
        box(hat,'Airfoil',gold,(x,-197,957-i*12),(57-10*i,9,9),H,4,(0,-j*15,0))
disc(hat,'Roundel',gold,0,-201,950,49,11,H)
disc(hat,'Enamel',navy,0,-210,950,41,7,H)
box(hat,'Airmail',milk,(0,-218,948),(56,6,36),H,2)
cord(hat,'Chevron',orange,[(-27,-222,964),(0,-223,945),(27,-222,964)],3,H,poly=True)
star(hat,'Seal',gold,0,-225,946,7,9,H)

def trunk(x,y,z):
    if z<466: return mix('Pelvis','Spine',(z-369)/97)
    if z<573: return mix('Spine','Chest',(z-466)/74)
    return mix('Chest','Neck',(z-583)/39)
def tube(c,n,m,rows,bn,**opts):
    return loft(c,n,m,[(z,0,0,w,d) for z,w,d in rows],bn,32,**opts)
tube(base,'Torso',navy,[(302,55,50),(315,98,67),(350,113,74),(407,95,69),
    (450,89,69),(503,97,72),(548,126,69),(568,105,59),(584,61,46)],trunk)
tube(base,'Neck',skin,[(562,31,30),(593,49,44),(637,47,46),(682,56,53)],trunk)
tube(hood,'Hoodie',milk,[(379,106,76),(393,116,82),(432,116,82),(453,108,81),
    (506,118,88),(551,149,87),(570,130,80),(598,76,59)],trunk,closed=False,thick=5)
oval(hood,'Hood',orange,(0,70,595),(167,109,64),'Chest',2,32)
tube(hood,'Storm collar',orange,[(552,101,89),(568,133,105),(595,157,116),(618,137,108),
    (629,72,64)],'Chest',sub=2)
ring(hood,'Collar piping',gold,(574,0,0,130,104),3,'Chest')
tube(bib,'Shorts',navy,[(305,86,63),(313,119,79),(370,141,94),(422,124,91),
    (438,119,87)],trunk,p=.88)
tube(bib,'Waist facing',blue,[(412,127,93),(417,128,94),(433,121,90),(437,119,88)],
     trunk,closed=False,thick=4)
ring(bib,'Waist welt',tan,(417,0,0,127,93),2.5,'Pelvis')
box(bib,'Bib',blue,(0,-86,461),(155,19,100),'Spine',9)
box(bib,'Patch pocket',navy,(0,-99,452),(101,9,55),'Spine',4)
cord(bib,'Topstitch',tan,[(-43,-105,469),(-41,-105,437),(0,-105,431),
    (41,-105,437),(43,-105,469)],1.6,'Spine',poly=True)
star(bib,'Badge',gold,-19,-109,451,12,15,'Spine')
disc(hood,'Scarf clasp',gold,0,-109,569,21,9,'Chest')
disc(hood,'Clasp cabochon',aqua,0,-116,569,14,7,'Chest')
for j,t in sides:
    def arm(x,y,z): return mix('Forearm'+t,'UpperArm'+t,(z-414)/77)
    def leg(x,y,z): return mix('Shin'+t,'Thigh'+t,(z-186)/78)
    def side(c,n,m,L,bn,**kw):
        return loft(c,n+t,m,[(z,x*j,y,w,d) for z,x,y,w,d in L],bn,**kw)
    side(base,'Arm',skin,[(332,253,-52,17,18),(361,245,-43,31,30),(395,227,-22,36,35),
        (428,211,-4,35,33),(452,197,10,36,36),(471,181,8,39,37),(526,136,1,47,46),
        (551,116,0,48,43),(577,111,0,23,19)],arm)
    side(hood,'Balloon sleeve',milk,[(379,237,-32,43,42),(392,230,-24,54,48),
        (420,217,-5,55,50),(441,204,7,49,47),(458,193,10,57,55),(481,176,9,56,52),
        (507,158,6,61,57),(540,134,2,63,57),(567,117,0,60,52),(579,106,0,40,39)],
        arm,closed=False,thick=4)
    side(hood,'Rib cuff',blue,[(349,249,-43,32,36),(354,249,-43,40,41),(372,244,-36,45,46),
        (387,235,-29,48,46),(392,234,-26,46,43)],'Forearm'+t)
    ring(hood,'Cuff stripe'+t,gold,(371,j*244,-36,44,46),3,'Forearm'+t)
    side(base,'Palm',skin,[(297,263,-61,18,15),(305,262,-62,35,31),(333,259,-56,41,37),
        (359,246,-44,28,27),(373,242,-40,22,23)],rigid('Hand'+t))
    for i in range(4):
        oval(base,'Finger%d'%i+t,skin,(j*(239+16*i),-74+3*i,309+abs(i-1)*3),
            (11,20,21-i),rigid('Grip'+t))
    oval(base,'Thumb'+t,skin,(j*228,-81,329),(18,21,23),rigid('Thumb'+t))
    side(base,'Leg',skin,[(68,85,0,33,34),(122,83,-3,45,46),(169,81,-8,45,47),
        (200,79,-12,43,42),(227,77,-17,45,46),(248,75,-14,46,45),
        (272,74,-10,50,50),(314,71,-4,57,57),(347,69,0,59,58),(375,68,0,39,37)],leg)
    oval(base,'Foot'+t,skin,(j*84,-28,73),(48,78,43),rigid('Foot'+t),n=24)
    side(bib,'Short leg',navy,[(259,76,-13,60,63),(274,76,-13,70,76),
        (300,74,-6,72,85),(345,68,0,74,88),(374,65,0,68,80)],leg)
    side(bib,'Turn up',blue,[(254,76,-13,62,67),(256,76,-13,68,71),(273,76,-11,70,75),
        (276,76,-10,69,74)],leg,closed=False,thick=5)
    ring(bib,'Rolled seam'+t,tan,(260,j*76,-13,69,73),2.1,'Thigh'+t)
    box(bib,'Brace'+t,navy,(j*70,-79,531),(27,17,95),'Chest',6,(0,j*13,0))
    disc(bib,'Brace stud'+t,gold,j*59,-100,494,13,6,'Spine')
    disc(bib,'Stud inset'+t,leather,j*59,-105,494,5,3,'Spine')
    cord(hood,'Drawcord'+t,milk,[(j*23,-100,569),(j*30,-105,544),(j*26,-106,520)],3.6,'Chest')
    box(hood,'Aglet'+t,gold,(j*26,-106,519),(9,10,16),'Chest',3)
    side(boots,'Sock',milk,[(123,83,-3,47,50),(166,81,-8,50,52),(199,79,-13,50,53),
        (205,79,-13,47,51)],leg,closed=False,thick=4)
    for z in (181,193): ring(boots,'Knit'+t,orange,(z,80*j,-12,51,54),3,'Shin'+t)
    ft='Foot'+t
    toe='Toe'+t
    def shoe(x,y,z): return mix(ft,toe,(-y-58)/68)
    side(boots,'Outsole',sole,[(6,84,-35,65,103),(7,84,-35,76,114),
        (27,84,-35,78,116),(33,84,-35,76,112)],shoe,p=.74)
    side(boots,'Foxing',tan,[(28,84,-35,76,113),(32,84,-35,78,116),
        (44,84,-35,77,115),(47,84,-35,73,112)],shoe,p=.74)
    side(boots,'Boot',patent,[(40,84,-35,74,110),(50,84,-35,78,113),(78,84,-37,77,112),
        (95,84,-29,73,103),(108,84,-8,61,71),(142,84,-3,60,61),(159,84,-3,57,58)],shoe,p=.81)
    side(boots,'Gaiter',leather,[(125,84,-4,62,64),(131,84,-4,68,70),
        (158,84,-4,67,69),(167,84,-4,60,62)],ft)
    ring(boots,'Boot trim'+t,gold,(157,j*84,-4,65,67),3,ft)
    for i in range(2):
        y,z=[(-93,102),(-73,119)][i]
        cord(boots,'Laces'+t,milk,[(j*84-34,y+12,z),(j*84,y-6,z+3),(j*84+34,y+12,z)],5,ft)
    box(boots,'Tongue tab'+t,orange,(j*84,-73,146),(39,10,35),ft,4)
    star(boots,'Shoe pin'+t,gold,j*84,-80,146,12,14,ft)
    for i in range(6):
        for k in [-1,1]:
            box(boots,'Tread'+t,sole,(j*84+30*k,-116+32*i,5),(51,21,10),toe if i<2 else ft,
                3,(0,0,13*k))
    box(boots,'Heel loop'+t,orange,(j*84,65,146),(24,14,60),ft,5)
    disc(boots,'Heel stud'+t,gold,j*84,74,142,6,4,ft)

# Centre seam at x=0. Mirrored weights use the opposite cape chains.
def drape(x,y,z):
    u=max(0,min(1.999,(568-z)/99))
    i=int(u)
    return mix('Cape%d.L'%i,'Cape%d.L'%(i+1),u-i)
def mantle(n,m,ts,offset,depth):
    vs,fs=[],[]
    for r,t in enumerate(ts):
        for k in range(17):
            u=k/16
            phi=u*1.36
            x=(150+91*t)*sin(phi)
            y=39+(87+83*t)*cos(phi)+t*11*cos(phi*10)+offset
            z=591-284*t+48*t*u*u+8*t*cos(10*phi)
            vs.append((x,y,z))
            a=17*r+k
            if r*k: fs.append((a-18,a-17,a,a-1))
    o=mesh(cape,n,m,vs,fs,drape,2,depth)
    for i in range(3): o.vertex_groups.new(name='Cape%d.R'%i)
    md=o.modifiers.new('Tailor • symmetry','MIRROR')
    o.modifiers.move(len(o.modifiers)-1,0)
    return o
mantle('Cape',orange,[0,.03,.21,.49,.72,.87,.97,1],0,6)
mantle('Sunset border',red,[.935,.943,.99,1],4,2)
mantle('Orbit piping',milk,[.892,.899,.909,.916],4.6,1.8)
# Embroidered ring and compass on back
orbit_pts=[(85*cos(i*pi/16),189+7*sin(-i*pi/16),
     449+27*sin(i*pi/16)+25*cos(i*pi/16)) for i in range(32)]
cord(cape,'Orbit',milk,orbit_pts,3.5,'Cape1.L',True)
cord(cape,'Orbit rim',gold,[(x,y-2.2,z) for x,y,z in orbit_pts],1.45,'Cape1.L',True)
star(cape,'Compass',milk,0,193,448,41,65,'Cape1.L')
star(cape,'Compass centre',gold,0,197,448,24,40,'Cape1.L')
disc(cape,'Satellite',gold,-72,195,441,10,6,'Cape1.L')
def embroidered(v):
    x,y,z=V(v[:3])*1000
    t=(592-z)/284
    phi=asin(min(.99,abs(x)/(150+91*t)))
    v[1]=.001*(39+(87+83*t)*cos(phi)+t*11*cos(phi*10)+9+(y-189)*.75)
for motif in list(cape.objects)[3:]:
    if motif.type=='CURVE':
        for q in motif.data.splines[0].bezier_points: embroidered(q.co)
    else:
        for q in motif.data.vertices: embroidered(q.co)

# Leather sling, letter with a wax seal, satchel and hanging cage lamp
path=[(-103,48,565),(-111,-37,580),(-89,-106,548),(-32,-119,502),
      (38,-127,450),(87,-149,394),(117,-153,374),(160,-103,369),(157,41,385),
      (82,105,439),(-20,102,514),(-103,48,565)]
for i in range(len(path)-1):
    a,z=map(V,path[i:i+2])
    d=z-a
    # broad strap with specular brass slider
    up=d.normalized()
    normal=V((0,1,0)) if abs(up.y)<.85 else V((1,0,0))
    across=up.cross(normal).normalized()
    depth=up.cross(across).normalized()
    vv=[pt+across*w+depth*h for pt in (a-up*2,z+up*2) for w,h in [(-14,-4),(14,-4),(14,4),(-14,4)]]
    mesh(strap,'Sling %02d'%i,leather,vv,[(3,2,1,0),(4,5,6,7)]+
        [(k,(k+1)%4,4+(k+1)%4,4+k) for k in range(4)],trunk,edge=2.3)
# A continuous contrasting seam makes the sling construction read across the
# segmented strap panels in the front and three-quarter views.
cord(strap,'Sling seam',milk,[(x,y-5.5,z) for x,y,z in path],1.15,'Chest',poly=True)
box(strap,'Slider',gold,(-55,-124,520),(20,13,37),'Chest',4,(0,35,0))
B='Bag'
box(sat,'Satchel',leather,(174,-120,314),(177,87,149),B,22)
box(sat,'Bellows',tan,(174,-150,314),(173,65,142),B,19)
box(sat,'Flap',tan,(174,-184,337),(180,20,81),B,9)
cord(sat,'Bound edge',leather,[(86,-194,364),(92,-195,310),(114,-195,300),
    (234,-195,300),(256,-195,310),(262,-194,364)],4,B)
for i in range(10):
    box(sat,'Stitch',milk,(111+14*i,-196,309),(7,3,2),B,.8)
box(sat,'Clasp',leather,(174,-199,310),(40,12,73),B,5)
disc(sat,'Buckle',gold,174,-208,314,19,7,B)
star(sat,'Postmark',navy,174,-216,314,10,13,B)
for j,t in sides:
    disc(sat,'Rivet'+t,gold,174+j*65,-196,350,6,4,B)
    box(sat,'Gusset'+t,tan,(174+j*89,-122,305),(9,43,77),B,4)
box(mail,'Letter',paper,(185,-154,390),(123,9,71),B,3,(0,-9,0))
cord(mail,'Fold',leather,[(125,-161,412),(182,-161,388),(250,-161,430)],1.6,B,poly=True)
disc(mail,'Wax',red,182,-165,392,12,4,B)
star(mail,'Seal',gold,182,-171,392,6,7,B)
# Move the whole assembly, including the piping, gussets and wax, with its pivot.
for part in (*sat.objects,*mail.objects):
    part.location+=bag_offset*.001
L='Beacon'
cord(lamp,'Handle',gold,[(-298,-63,253),(-299,-63,292),(-261,-63,322),
    (-223,-63,292),(-224,-63,253)],5,L)
def bezel(n,m,rows):
    return loft(lamp,n,m,[(z,-261,-63,r,r) for z,r in rows],L,24)
bezel('Beacon base',patent,[(130,19),(139,50),(148,56),(162,54),(168,43)])
bezel('Luminous core',light,[(155,21),(165,36),(190,41),(222,39),(233,30),(238,15)])
bezel('Lantern hood',patent,[(224,49),(231,57),(238,53),(251,31),(263,21),(267,14)])
for z,r in [(150,54),(163,49),(229,55),(249,34)]:
    ring(lamp,'Brass rim',gold,(z,-261,-63,r,r),3.5,L)
for i in range(4):
    u=(i+.5)*pi/2
    cord(lamp,'Guard',gold,[(-261+cos(u)*r,-63+sin(u)*r,z) for z,r in [(160,45),(193,52),(230,46)]],4,L)
star(lamp,'Beacon star',gold,-261,-106,195,17,23,L)

# FK keys derived in the actual rest bases, no scripted playback handlers.
from mathutils import Quaternion as Q
def spin(n,R,f):
    pb=P[n]
    q=pb.bone.matrix_local.to_quaternion()
    local=q.inverted()@R@q
    if local.dot(pb.rotation_quaternion)<0: local.negate()
    pb.rotation_quaternion=local
    pb.keyframe_insert('rotation_quaternion',frame=f,group=n)
def aim(n,direction):
    return (D.bones[n].tail_local-D.bones[n].head_local).rotation_difference(V(direction))
def rx(deg): return Q((1,0,0),rad(deg))
def ry(deg): return Q((0,1,0),rad(deg))
def rz(deg): return Q((0,0,1),rad(deg))
ad=rig.animation_data_create()
for act,start,span in [('Chibi_Jog',2,24),('Salute_Wave',32,48)]:
    jog=act=='Chibi_Jog'
    ad.action=b.data.actions.new(act)
    for tr in ad.nla_tracks: tr.mute=True
    ticks=4 if jog else 1
    for tick in range(span*ticks+1):
        f=1+tick/ticks
        a=2*pi*(f-1)/span
        h=max(0,min(1,(f-1)/16,(49-f)/13))
        h=h*h*(3-2*h)
        # Keep the pelvis at a fixed height for the planted-foot contact test.
        # The upper body still has chest/head motion, while the two foot arcs
        # below carry the visible jog without introducing vertical drift.
        lift=0.0
        P['Pelvis'].location=(0,lift*.001,0)
        P['Pelvis'].keyframe_insert('location',frame=f,group='Pelvis')
        if f.is_integer():
            spin('Chest',rz(5*cos(a))@rx(4) if jog else rz(-4*h),f)
            spin(H,ry(3*sin(a))@rx(-3) if jog else ry(-8*h)@rx(-5*h),f)
            spin('Crest',ry(13*sin(2*a-.6) if jog else 8*h),f)
            spin(B,rx(4*sin(a) if jog else 2*h),f)
        for j,t in sides:
            if jog:
                # In-place jog. Each foot has a flat support arc at both ends of
                # the loop, with a lifted fore/aft swing in between. The support
                # arcs use an exact constant target so the evaluated tread stays
                # planted at integer frames and at the 1/8-frame audit samples.
                phase=(f-1+(12 if j<0 else 0))%24
                planted=phase<=6 or phase>=18
                if planted:
                    y=-5.0
                    z=104.45
                    foot_roll=0.0
                else:
                    u=(phase-6)/12
                    swing=sin(pi*u)
                    y=-5+105*swing
                    z=104.45+92*swing
                    foot_roll=8*swing
                startPt=V((69*j,0,347+lift))
                endPt=V((84*j,y,z))
                u=endPt-startPt
                upper=D.bones['Thigh'+t].length*1000
                lower=D.bones['Shin'+t].length*1000
                along=(upper**2-lower**2+u.length_squared)/(2*u.length)
                assert abs(upper-lower)<u.length<upper+lower
                mid=startPt+u.normalized()*along
                pole=V((0,-1,0))
                depth=sqrt(upper**2-along**2)
                k=mid+(pole-pole.project(u)).normalized()*depth
                A=aim('Thigh'+t,k-startPt)
                C=aim('Shin'+t,endPt-k)
                spin('Thigh'+t,A,f)
                spin('Shin'+t,A.inverted()@C,f)
                spin('Foot'+t,C.inverted()@rx(foot_roll),f)
                if not f.is_integer(): continue
                swing=rx(-j*23*sin(a)-4)
                # Swing just outside the bag even as the chest counter-rotates.
                if j==1: swing=ry(-7-2*sin(a))@swing
                spin('UpperArm'+t,swing,f)
                spin('Forearm'+t,rx(-12+7*j*sin(a)),f)
                if j==-1: spin(L,rx(16-23*sin(a)+7*sin(a)),f)
            else:
                if j==1:
                    A=aim('UpperArm.L',(102,-46,62))
                    C=aim('Forearm.L',(-19,-80,105))
                    W=aim('Hand.L',(-26,-23,47))
                    spin('UpperArm.L',Q().slerp(A,h),f)
                    spin('Forearm.L',Q().slerp(A.inverted()@C,h),f)
                    spin('Hand.L',Q().slerp(C.inverted()@W,h)@ry(11*h*sin(3*a)),f)
                else:
                    spin('UpperArm.R',ry(5*h),f)
                    spin(L,ry(-5*h),f)
            for i in range(3):
                spin('Cape%d'%i+t,rx((6+3*sin(2*a-i*.6)) if jog else h*(i+1)),f)
    action=ad.action
    # Store matched target positions in the same Action. IK influence stays editable.
    for tick in range(span*ticks+1):
        f=1+tick/ticks
        s.frame_set(int(f),subframe=f-int(f))
        for low,ik,pt in chains:
            if 'Arm' in ik and not f.is_integer(): continue
            limb=P[low]
            joint,origin,end=limb.head.copy(),limb.parent.head.copy(),limb.tail.copy()
            offset=joint-origin
            pole=joint+.255*(offset-offset.project(end-origin)).normalized()
            for n,world in ((ik,end),(pt,pole)):
                control=P[n]
                control.location=control.bone.matrix_local.inverted()@world
                control.keyframe_insert('location',frame=f,group=n)
    for tr in ad.nla_tracks: tr.mute=False
    action.use_fake_user=True
    ad.action=None
    tr=ad.nla_tracks.new()
    tr.name=act
    st=tr.strips.new(act,start,action)
    st.extrapolation='NOTHING'
    s.timeline_markers.new(act,frame=start)
    for pb in P: pb.matrix_basis=Matrix.Identity(4)
s.timeline_markers.new('LOOK • neutral',frame=1)
s.frame_set(1)
rig['Guide']='Forearm / Shin > FK 0 | IK 1 influence. Use IK_Arm, IK_Leg and Pole controls.'
head['Guide']='Six independent face controls • use one at a time for the first pass.'
s['Size guide']='960 mm sole to unadorned crown. 320 mm head. Frame 1 neutral.'
s['Provenance']='Original geometry, rig, actions and procedural shaders built locally for 23449.'
s['Playback']='24 fps | 1 neutral • 2–26 jog • 32–80 salute'
rig.select_set(False)
ctx.view_layer.objects.active=head
head.select_set(True)
for area in ctx.screen.areas:
    if area.type=='VIEW_3D':
        spc=area.spaces.active
        spc.overlay.show_overlays=False
        spc.shading.color_type='MATERIAL'
        spc.shading.show_cavity=True
        spc.shading.cavity_type='WORLD'
        spc.region_3d.view_location=(0,0,.523)
        spc.region_3d.view_rotation=Q((1,0,0),pi/2)
        spc.region_3d.view_distance=1.66
        spc.region_3d.view_perspective='ORTHO'
for screen in b.data.screens:
    for area in screen.areas:
        for space in area.spaces:
            if space.type=='FILE_BROWSER' and space.params:
                space.params.directory=b'//'
                space.params.filename=''
b.ops.file.pack_all()
print('BUILT',len(s.objects),'objects',len(D.bones),'bones',len(b.data.materials),'materials')
assert 'FINISHED' in b.ops.wm.save_as_mainfile(filepath=str(OUT),compress=False,relative_remap=False)
clean_ui(OUT)
