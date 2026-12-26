"""Read-only checks for the Orbital Post character. Never writes the scene."""
from pathlib import Path
import argparse
import sys
import math
from collections import Counter
import bpy as b
import bmesh
import numpy as np
from mathutils import Vector, Quaternion
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from asset_hygiene import ROOT,scan_tree
F=Path(b.data.filepath).resolve() if b.data.filepath else ROOT/'gt_chibi_courier.blend'
assert ROOT in F.parents and F.suffix=='.blend'
assert b.app.background and b.app.version==(4,5,18)
assert not b.context.preferences.filepaths.use_scripts_auto_execute
if not b.data.filepath:
    assert 'FINISHED' in b.ops.wm.open_mainfile(filepath=str(F),load_ui=False,use_scripts=False)
assert Path(b.data.filepath).resolve()==F
s=b.context.scene
s.frame_set(1)
O=s.objects
rig=O['Courier']
P=rig.pose.bones
head=O['Head']
keys=head.data.shape_keys.key_blocks
names=('Smile_Squint','Blink','Surprise','Cheek_Puff','Cheer_Open','Pout')
cols=('01_Chibi_Body_Face','02_Stylized_Hair','03_Outfit_Boots','04_Courier_Props')
sides=('.L','.R')
motions={'Chibi_Jog':(2,26),'Salute_Wave':(32,80)}
hand=('Palm.L','Thumb.L',*(f'Finger{i}.L' for i in range(4)))
parcel=('Satchel','Flap','Bellows','Letter')
crests=('Crest','Crest twin')
def update():
    b.context.view_layer.update()
def evaluated(o):
    return o.evaluated_get(b.context.evaluated_depsgraph_get())
def points(name):
    e=evaluated(O[name])
    me=e.to_mesh()
    try:
        a=np.empty(len(me.vertices)*3,dtype='f')
        me.vertices.foreach_get('co',a)
        M=np.array(e.matrix_world)
        return (a.reshape((-1,3))@M[:3,:3].T+M[:3,3])*1000
    finally: e.to_mesh_clear()
def delta(x,y):
    return float(np.linalg.norm(x-y,axis=1).max())
def frame_pose():
    pr=evaluated(rig).pose.bones
    return {n:np.array(pr[n].tail)*1000 for n in
        ['Hand.L','Hand.R','Foot.L','Foot.R','Head','Crest','Cape2.R']}

class Surface:
    """One evaluated, triangulated surface in world millimetres."""
    def __init__(self,name):
        e=evaluated(O[name])
        me=e.to_mesh()
        try:
            xyz=np.empty((len(me.vertices),3),dtype='f')
            me.vertices.foreach_get('co',xyz.ravel())
            mat=np.array(e.matrix_world)
            self.v=(xyz@mat[:3,:3].T+mat[:3,3])*1000
            assert np.isfinite(self.v).all() and len(me.polygons),name
            self.lo,self.hi=self.v.min(0),self.v.max(0)
            me.calc_loop_triangles()
            tri=np.empty((len(me.loop_triangles),3),dtype=np.int32)
            me.loop_triangles.foreach_get('vertices',tri.ravel())
            self.tree=BVHTree.FromPolygons(self.v.tolist(),tri.tolist(),all_triangles=True)
        finally:
            e.to_mesh_clear()

    def depth(self,point):
        # Closed, outward-facing shells. A fully enclosed finger has NO intersecting
        # triangles. Classify its vertices against the closest oriented surface.
        pt=Vector(point)
        near,normal,_,dist=self.tree.find_nearest(pt)
        assert near is not None and normal.length>.9
        return dist if (pt-near).dot(normal)<0 else -dist

    def enclosed(self,other):
        v=other.v
        candidates=v[np.all((v>=self.lo)&(v<=self.hi),axis=1)]
        # In each direction the first hit from inside a closed shell is an exit.
        # A majority avoids grazing rays at the bevels and shared triangle edges.
        directions=[Vector(q) for q in ((1,.07,.13),(.17,1,.09),(.11,.23,1))]
        def exits(point,d):
            _,normal,_,_=self.tree.ray_cast(point,d)
            return normal is not None and normal.dot(d)>0
        return sum(sum(exits(pt,d) for d in directions)>=2 for pt in candidates)

    def separation(self,other):
        # Disjoint intervals certify a lower bound for ALL triangle points.
        # For overlapping boxes also try the centre and nearest-surface axes.
        gap=np.linalg.norm(np.maximum(0,np.maximum(self.lo-other.hi,other.lo-self.hi)))
        if gap>.1: return float(gap)
        a,b=self.v.mean(0),other.v.mean(0)
        for axis in (a-b,a-np.array(other.tree.find_nearest(a)[0]),np.array(self.tree.find_nearest(b)[0])-b):
            axis=np.asarray(axis)
            length=np.linalg.norm(axis)
            if length>1e-6:
                gap=max(gap,((self.v@axis).min()-(other.v@axis).max())/length)
        return float(gap)

def hand_clearance(label,start,end):
    worst=(math.inf,)
    failures=[]
    pairs=inside=intersections=0
    for frame in range(start,end+1):
        s.frame_set(frame)
        meshes={name:Surface(name) for name in hand+parcel}
        for name in hand:
            for target in parcel:
                a,b=meshes[name],meshes[target]
                pairs+=1
                hits=len(a.tree.overlap(b.tree))
                gap=a.separation(b)
                worst=min(worst,(gap,frame,name,target))
                if hits or gap<=.1:
                    count,reverse=b.enclosed(a),a.enclosed(b)
                    inside+=count+reverse
                    intersections+=hits
                    failures.append((frame,name,target,hits,count,len(a.v),reverse))
    print('CLEARANCE',label,'frames',end-start+1,'BVH_pairs',pairs,'triangle_hits',intersections,
          'inside_vertices',inside,'gap_lower_bound_mm',round(worst[0],4),'at',*worst[1:])
    if failures:
        # Include full containment as well as a surface crossing in diagnostics.
        examples=[failures[0],max(failures,key=lambda x:x[4]),max(failures,key=lambda x:x[3])]
        for obj in parcel:
            group=[item for item in failures if item[2]==obj]
            if group: examples.append(max(group,key=lambda x:x[4]))
        for item in dict.fromkeys(examples):
            print('COLLISION frame %d %s vs %s triangle_hits %d inside %d/%d reverse %d'%item)
        require(False,f'{label}: {len(failures)} hand/parcel pairs intersect or lack proven clearance')
    s.frame_set(1)

def integrity():
    paths=b.utils.blend_paths(absolute=True,packed=False)
    missing=[p for p in paths if not Path(p).is_file()]
    libraries=[lib.name for lib in b.data.libraries]
    images=[im for im in b.data.images if im.source in {'FILE','TILED','SEQUENCE','MOVIE'}]
    print('missing_files',len(missing),'external_libraries',len(libraries),'unpacked_paths',len(paths),'file_images',len(images))
    assert not (missing or paths or libraries)
    assert all(im.packed_file for im in images)
    for o in O:
        if o.type not in ('MESH','CURVE'): continue
        assert o.visible_get() and not o.hide_render and len(o.data.materials),o.name
        for m in o.data.materials:
            assert m and m.use_nodes and any(n.type=='OUTPUT_MATERIAL' and n.is_active_output
                and n.inputs['Surface'].is_linked for n in m.node_tree.nodes),o.name
    for name in ('Station cap','Hoodie','Dungarees','Flight cape','Moon boots','Satchel',
                 'Crossbody sling','Beacon','Letters'):
        assert len(b.data.collections[name].objects)>0,name
    for n in ['Station cap','Hoodie','Shorts','Cape','Boot.L','Boot.R','Satchel',
              'Sling 00','Letter','Luminous core','Head','Eye.L','Eye.R','Smile','Crest']:
        assert len(points(n))>0,n
    lamp=O['Luminous core'].active_material.node_tree.nodes.get('Principled BSDF')
    assert lamp.inputs['Emission Strength'].default_value>0
    ad=rig.animation_data
    assert ad.use_nla and not ad.action
    hand_clearance('neutral',1,1)
    for name,(start,end) in motions.items():
        tr=ad.nla_tracks[name]
        st=tr.strips[0]
        assert not tr.mute and not st.mute and st.action==b.data.actions[name]
        assert (st.frame_start,st.frame_end)==(start,end)
        assert st.action.fcurves and all(rig.path_resolve(fc.data_path) is not None for fc in st.action.fcurves)
        hand_clearance(name,start,end)
        frames=[]
        soles=[]
        for frame in range(start,end+1):
            s.frame_set(frame)
            frames.append(frame_pose())
            if name=='Chibi_Jog':
                soles.append([points('Outsole'+d)[:,2].min() for d in sides])
        ranges={n:round(max(np.linalg.norm(p[n]-frames[0][n]) for p in frames),3) for n in frames[0]}
        assert np.isfinite(list(ranges.values())).all()
        print(name,'NLA',start,end,'samples',len(frames),'tail_excursion_mm',ranges)
        assert ranges['Hand.L']>30
        if name=='Chibi_Jog':
            assert all(ranges[x]>30 for x in ('Hand.R','Foot.L','Foot.R'))
            gap=max(np.linalg.norm(frames[-1][k]-frames[0][k]) for k in frames[0])
            print('loop_gap_mm',round(gap,5),'outsole_min_max_mm',np.round([np.min(soles,axis=0),np.max(soles,axis=0)],3).tolist())
            assert gap<.1
            check_contact(start,end)
        else:
            assert frames[len(frames)//2]['Hand.L'][2]>frames[0]['Hand.L'][2]+200
    s.frame_set(1)

issues=[]
def require(ok,message):
    if not ok:
        print('REJECT',message)
        issues.append(message)

def check_contact(start,end):
    # Measure the same evaluated vertices at integers, control keys AND midpoints.
    # The last key repeats frame 2. Include the seam in stance displacement.
    feet={}
    for side in sides:
        pads=sorted(o.name for o in O if o.name.startswith('Tread'+side))
        assert len(pads)==12
        feet[side]=pads+['Outsole'+side]
    series={d:[] for d in sides}
    rate=8
    for i in range((end-start)*rate+1):
        s.frame_set(start+i//rate,subframe=(i%rate)/rate)
        for d in sides:
            series[d].append(np.vstack([points(n) for n in feet[d]]))
    contacts={}
    for d,steps in series.items():
        seq=np.stack(steps)
        assert np.isfinite(seq).all()
        heights=seq[:,:,2].min(axis=1)
        z=heights[::rate]
        hit=np.abs(z)<1
        contact=np.flatnonzero(hit)
        contacts[d]=hit[:-1]
        indices=[i for i in contact if i+1<len(z) and hit[i+1]]
        stride=[delta(seq[i*rate],seq[(i+1)*rate]) for i in indices]
        # Compare with the first planted sample, including a stance spanning the loop.
        first=None
        drift=0.
        for i in range(2*(len(z)-1)):
            k=i%(len(z)-1)
            if not hit[k]:
                first=None
            else:
                if first is None: first=seq[k*rate]
                drift=max(drift,delta(first,seq[k*rate]))
                if hit[k+1]:
                    for step in seq[rate*k+1:rate*(k+1)+1]: drift=max(drift,delta(first,step))
        worst=max(stride,default=0.)
        print('CONTACT',d,'integer_min_max_mm',np.round([z.min(),z.max()],5).tolist(),
              'frames_1mm',(contact+start).tolist(),'step_mm',round(worst,5),
              'stance_drift_mm',round(drift,5),'eighth_min_mm',round(heights.min(),5),
              'at',start+int(heights.argmin())/rate)
        require(heights.min()>=-.1,d+' penetration > 0.10 mm')
        require(worst<=.5 and drift<=.5,d+' slip > 0.50 mm')
        require(len(indices)>=6 and z.max()>20,d+' insufficient loaded contact or clearance')
        require(delta(seq[0],seq[-1])<.1,d+' outsole loop seam')
    require(np.count_nonzero(contacts['.L'] | contacts['.R'])>=16,'insufficient stance coverage')
    s.frame_set(1)

def editability():
    base=b.data.collections['Base • quad shells']
    assert {'Torso','Head','Leg.L','Leg.R','Arm.R','Arm.L'}.issubset(base.objects.keys())
    total=0
    for o in base.objects:
        assert o.type=='MESH'
        bm=bmesh.new()
        bm.from_mesh(o.data)
        try:
            assert all(len(f.verts)==4 and f.calc_area()>1e-12 for f in bm.faces),o.name
            assert all(e.is_manifold and e.is_contiguous for e in bm.edges),o.name
            assert all(v.is_manifold for v in bm.verts),o.name
            assert bm.calc_volume(signed=True)>0,o.name
            assert not bmesh.ops.find_doubles(bm,verts=list(bm.verts),dist=1.e-7)['targetmap'],o.name
            total+=len(bm.faces)
        finally: bm.free()
    print('raw_base_shells',len(base.objects),'quads',total,'nonquads 0 nonmanifold 0 duplicates 0 inconsistent_edges 0')
    curves=[o for o in b.data.collections[cols[1]].objects if o.type=='CURVE']
    controls=sum(len(s.bezier_points) for o in curves for s in o.data.splines)
    print('hair_curves',len(curves),'bezier_controls',controls)
    assert curves and controls>=3*len(curves)
    mods=Counter(m.type for o in O for m in o.modifiers if m.show_render and m.show_viewport)
    print('live_modifiers',dict(mods))
    assert {'ARMATURE','SUBSURF','SOLIDIFY','MIRROR'}<=mods.keys()
    for name,typ in [('Cape','MIRROR'),('Head','SUBSURF'),('Hoodie','SOLIDIFY')]:
        o=O[name]
        md=next(m for m in o.modifiers if m.type==typ)
        full=len(points(name))
        md.show_viewport=False
        update()
        reduced=len(points(name))
        md.show_viewport=True
        update()
        print(typ,'evaluated_vertices_on_off',full,reduced)
        assert full>reduced
    assert len(P)>=40
    used=set()
    for pb in P:
        if pb.parent: used.add(pb.parent.name)
        if pb.name.endswith(('.L','.R')):
            assert pb.name[:-1]+('R' if pb.name[-1]=='L' else 'L') in P
    ik=[c for pb in P for c in pb.constraints if c.type=='IK']
    for c in ik:
        assert c.target==c.pole_target==rig and c.chain_count==2
        assert c.subtarget in P and c.pole_subtarget in P
        used.update((c.subtarget,c.pole_subtarget))
    assert len(ik)>=4
    count=0
    for o in O:
        if o.type=='ARMATURE': continue
        if o.parent_type=='BONE':
            assert o.parent==rig and o.parent_bone in P,o.name
            used.add(o.parent_bone)
            continue
        assert o.type=='MESH' and any(m.type=='ARMATURE' and m.object==rig for m in o.modifiers),o.name
        for v in o.data.vertices:
            wt=[(o.vertex_groups[e.group].name,e.weight) for e in v.groups]
            assert wt and abs(sum(w for n,w in wt)-1)<1e-5 and len(wt)<=4,(o.name,v.index)
            for n,w in wt:
                assert n in P and P[n].bone.use_deform and w>0
                used.add(n)
            count+=1
    # The right cape chain receives weights from Mirror before Armature.
    for o in O:
        if not any(m.type=='MIRROR' and m.show_viewport for m in o.modifiers): continue
        e=evaluated(o)
        reflected=Counter()
        for v in e.data.vertices:
            if v.co.x>=-.001: continue
            wt=[(e.vertex_groups[g.group].name,g.weight) for g in v.groups if g.weight>1e-6]
            assert wt and abs(sum(w for n,w in wt)-1)<1e-4,o.name
            reflected.update(n for n,w in wt if n.endswith('.R'))
        print('evaluated_mirror',o.name,dict(reflected))
        used.update(reflected)
    unused=set(P.keys())-used
    print('bones',len(P),'IK',len(ik),'unreferenced',sorted(unused),'skin_vertices',count,'unweighted 0')
    assert not unused
    assert all(n in keys and keys[n].value==0 for n in names)
    print('face_keys',list(keys.keys()))
def complexity():
    assert set(s.collection.children.keys())==set(cols)
    for n in cols:
        objects=b.data.collections[n].all_objects
        polys=sum(len(o.data.polygons) for o in objects if o.type=='MESH')
        print(n,'objects',len(objects),'raw_mesh_faces',polys)
        assert len(objects) and polys
    mats={o.active_material for o in O if o.type in ('MESH','CURVE')}
    colors={tuple(m.diffuse_color) for m in mats}
    assert len(colors)>=8 and all(any(n.type=='BSDF_PRINCIPLED' for n in m.node_tree.nodes) for m in mats)
    print('used_PBR',len(mats),'swatches',len(colors),'total_objects',len(O))
    for n in motions: print(n,'action_frames',list(b.data.actions[n].frame_range))
    z=points('Head')[:,2]
    floor=min(points(o.name)[:,2].min() for o in O if o.name.startswith('Tread'))
    height=z.max()-floor
    print('neutral_mm sole',round(floor,3),'head',round(np.ptp(z),3),'height_no_hat_hair',round(height,3),
          'heads',round(height/np.ptp(z),4))
    assert abs(height-960)<1 and abs(np.ptp(z)-320)<1

def check_crests():
    cap=b.data.collections['Station cap']
    saved=(cap.hide_viewport,cap.hide_render)
    control=P['Crest']
    initial=control.rotation_quaternion.copy()
    cap.hide_viewport=cap.hide_render=True
    update()
    try:
        assert not any(o.visible_get() for o in cap.all_objects)
        assert O['Nape'].visible_get() and not O['Nape'].hide_render
        assert Surface('Head').tree.overlap(Surface('Nape').tree),'detached hair mass'
        def roots():
            crown=Surface('Nape')
            depths=[]
            for name in crests:
                o=O[name]
                assert o.visible_get() and not o.hide_render and o.type=='CURVE',name
                assert o.parent==rig and o.parent_type=='BONE' and o.parent_bone=='Crest',name
                e=evaluated(o)
                spline,=e.data.splines
                assert spline.type=='BEZIER' and spline.bezier_points[0].radius>0
                root=(e.matrix_world@spline.bezier_points[0].co)*1000
                tip=(e.matrix_world@spline.bezier_points[-1].co)*1000
                depth=crown.depth(root)
                hits=len(crown.tree.overlap(Surface(name).tree))
                require(depth>1 and hits>0 and crown.depth(tip)<-1,
                        f'{name} frame {s.frame_current} root_depth_mm {depth:.3f} Nape hits {hits}')
                depths.append(depth)
            return depths
        previous=len(issues)
        before={name:points(name) for name in crests}
        print('HAT_OFF neutral root_depth_mm',np.round(roots(),3).tolist())
        for angle in (.23,-.23):
            control.rotation_quaternion=Quaternion((1,0,0),angle)
            update()
            depths=roots()
            distances=[delta(before[n],points(n)) for n in crests]
            control.rotation_quaternion=initial
            update()
            resets=[delta(before[n],points(n)) for n in crests]
            print('HAT_OFF Crest / Crest twin rad',angle,'root_depth_mm',np.round(depths,3).tolist(),
                  'delta_mm',np.round(distances,3).tolist(),'reset_mm',np.round(resets,5).tolist())
            assert min(distances)>1 and max(resets)<.1,'Crest pair motion/reset'
        if len(issues)==previous:
            for label,(start,end) in motions.items():
                samples=[]
                for frame in range(start,end+1):
                    s.frame_set(frame)
                    samples.append(roots())
                print('HAT_OFF',label,'frames',len(samples),'min_root_depth_mm',
                      np.round(np.min(samples,axis=0),3).tolist())
    finally:
        s.frame_set(1)
        control.rotation_quaternion=initial
        cap.hide_viewport,cap.hide_render=saved
        update()

def check_face():
    layers=[part+d for d in sides for part in ('Velvet lash','Eye','Iris line','Iris','Pupil',
            'Reflex','Catch','Glint','Flick','Brow','Rouge')]
    layers.extend('Freckle'+d+str(i) for d in sides for i in range(3))
    layers.extend(('Smile','Tongue','Button nose'))
    master=head.data.shape_keys
    drivers=[fc for k in b.data.shape_keys if k.animation_data for fc in k.animation_data.drivers]
    muted=sum(fc.mute for fc in drivers)
    print('native_face_drivers',len(drivers),'muted',muted,'layers',len(layers))
    assert len(drivers)==186 and muted==0,'expected 186 unmuted face drivers'
    assert len({O[n].data.shape_keys for n in layers})==31
    paths={keys[n].path_from_id('value') for n in names}
    for n in layers:
        target=O[n].data.shape_keys
        fcurves=target.animation_data.drivers
        assert len(fcurves)==6 and {fc.data_path for fc in fcurves}==paths,n
        for fc in fcurves:
            drv=fc.driver
            assert not fc.mute and fc.is_valid and drv.is_valid and drv.type=='AVERAGE',n
            assert fc.array_index==0 and len(drv.variables)==1,n
            var,=drv.variables
            assert var.type=='SINGLE_PROP' and len(var.targets)==1,n
            source,=var.targets
            assert source.id_type=='KEY' and source.id==master and source.data_path==fc.data_path,n
            assert master.path_resolve(source.data_path)==target.path_resolve(fc.data_path)==0,n
        assert all(not target.key_blocks[k].mute for k in names),n
    assert all(not keys[n].mute and keys[n].value==0 for n in names)
    u=points('Head')
    base={n:points(n) for n in layers}
    cases=[
        ('Eye',(74,761)),('Eye',(74,761)),('Iris',(76,760)),
        ('Rouge',(105,711)),('Smile',(0,686)),('Brow',(0,701))]
    for name,(feature,(cx,cz)) in zip(names,cases,strict=True):
        keys[name].value=1
        update()
        try:
            v=points('Head')
            movement={n:delta(a,points(n)) for n,a in base.items()}
            for n in layers:
                block=O[n].data.shape_keys.key_blocks
                assert all(block[k].value==float(k==name) for k in names),(n,name)
            probes=[feature+d for d in sides] if feature!='Smile' else ['Smile','Tongue']
            region=[]
            for sign in (1,-1):
                area=(abs(u[:,0]-sign*cx)<42)&(abs(u[:,2]-cz)<33)&(u[:,1]<-60)
                region.append(delta(v[area],u[area]))
            values=[movement[n] for n in probes]
            assert min(region)>.5 and min(values)>1,(name,region,values)
            # Blink intentionally leaves the mouth relaxed.
            if name!='Blink': assert min(movement[n] for n in ('Smile','Tongue'))>1,name
        finally:
            keys[name].value=0
            update()
        reset=max(delta(u,points('Head')),*(delta(a,points(n)) for n,a in base.items()))
        assert all(O[n].data.shape_keys.key_blocks[k].value==0 for n in layers for k in names)
        print('FACE',name,'region_mm',np.round(region,3).tolist(),*probes,'feature_mm',
              np.round(values,3).tolist(),'all_reset_mm',round(reset,5))
        assert reset<.1,name

def pose():
    s.frame_set(1)
    for d in sides:
        for part,low,mesh in [('Arm','Forearm','Palm'),('Leg','Shin','Foot')]:
            n=mesh+d
            bn=low+d
            ik=P['IK_'+part+d]
            con=P[bn].constraints[0]
            start=points(n)
            con.influence=1
            update()
            neutral=points(n)
            ik.location=(.006,0,.025)
            update()
            err=(evaluated(rig).pose.bones[bn].tail-evaluated(rig).pose.bones[ik.name].head).length*1000
            dist=delta(neutral,points(n))
            assert con.is_valid
            ik.location=(0,0,0)
            con.influence=0
            P[bn].rotation_quaternion=Quaternion((1,0,0),.23)
            update()
            fk=delta(start,points(n))
            P[bn].rotation_quaternion=Quaternion()
            update()
            reset=delta(start,points(n))
            print('POSE',bn,'switch_mm %.3f IK_mm %.3f target_error_mm %.4f FK_mm %.3f reset_mm %.5f'%(
                delta(start,neutral),dist,err,fk,reset))
            require(delta(start,neutral)<.1,bn+' neutral IK switch >= 0.10 mm')
            assert dist>4 and fk>4 and err<1 and reset<.1
    check_crests()
    for bone,obj in [('Cape2.L','Cape'),('Cape2.R','Cape'),('HeadScale','Head')]:
        u=points(obj)
        if bone=='HeadScale': P[bone].scale=(1.05,)*3
        else: P[bone].rotation_quaternion=Quaternion((1,0,0),.23)
        update()
        moved=points(obj)
        dist=delta(u,moved)
        if obj=='Cape':
            side=1 if bone.endswith('.L') else -1
            assert delta(u[u[:,0]*side>50],moved[u[:,0]*side>50])>1
            assert delta(u[u[:,0]*side<-50],moved[u[:,0]*side<-50])<.1
        print('POSE',bone,'delta_mm',round(dist,3))
        assert dist>1
        P[bone].matrix_basis.identity()
        P[bone].rotation_quaternion=Quaternion()
        P[bone].scale=(1,)*3
        update()
        assert delta(u,points(obj))<.1
    check_face()

def privacy():
    preview=(ROOT/preview_arg).resolve() if preview_arg else None
    if preview: assert ROOT in preview.parents and preview.is_dir()
    media = [im for im in b.data.images if im.source not in {'VIEWER', 'GENERATED'} or im.packed_file]
    others = sum(len(getattr(b.data, key)) for key in
                 ('texts','sounds','movieclips','volumes','cache_files','libraries','pointclouds'))
    external = b.utils.blend_paths(absolute=True, packed=True)
    print('SOURCES armatures',len(b.data.armatures),'media',len(media),
          'other_assets',others,'resource_paths',len(external))
    assert len(b.data.armatures)==1 and rig.data==b.data.armatures[0]
    assert not media and not others and not external
    require(not scan_tree(F,preview,pending),'asset hygiene')
tests={'--check-integrity':integrity,'--check-editability':editability,
       '--check-complexity':complexity,'--pose-test':pose,'--check-privacy':privacy}
parser=argparse.ArgumentParser()
for arg in tests: parser.add_argument(arg,action='store_true')
parser.add_argument('--preview-dir')
parser.add_argument('--allow-pending-mp4',action='store_true',
                    help='Draft only. Allow both motion files to be absent, never a partial or invalid pair.')
flags=vars(parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []))
preview_arg=flags.pop('preview_dir')
pending=flags.pop('allow_pending_mp4')
print('CHECK',F.name,b.app.version_string,'python',sys.version.split()[0],'autoexec',b.context.preferences.filepaths.use_scripts_auto_execute)
for arg,test in tests.items():
    if not any(flags.values()) or flags[arg[2:].replace('-','_')]:
        before=len(issues)
        test()
        print('PASS' if len(issues)==before else 'FAILED',arg)
if issues: raise AssertionError(issues)
