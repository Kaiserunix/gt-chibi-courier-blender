"""Orbital Post | Non-destructive 1080p motion proof. Dry run unless --render is given."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import bpy
from mathutils import Vector
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / 'scripts'))
from asset_hygiene import (VIDEO, RECORD, media_tools, motion_record, publish_motion,
                           recover_stills, scan_tree)

SOURCE = ROOT / 'gt_chibi_courier.blend'
WIDTH, HEIGHT, RATE = 1920, 1080, 24
FIRST, LAST = 2, 145
COUNT = LAST - FIRST + 1
SCENE = bpy.context.scene
R = SCENE.render


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def pose(frame):
    SCENE.frame_set(frame)
    deps = bpy.context.evaluated_depsgraph_get()
    rig = SCENE.objects['Courier'].evaluated_get(deps)
    return np.array([np.array(bone.matrix) for bone in rig.pose.bones])


def schedule():
    """Reuse 24 unique jog frames per stride, then play the salute at source speed."""
    rig = SCENE.objects['Courier']
    tracks = rig.animation_data.nla_tracks
    jog, wave = [tracks[n].strips[0] for n in ('Chibi_Jog', 'Salute_Wave')]
    assert (jog.frame_start, jog.frame_end, wave.frame_start, wave.frame_end) == (2, 26, 32, 80)
    original = {f: pose(f) for f in [1, *range(2, 27), *range(32, 81)]}
    # All strip edits are confined to this background process.
    wave.frame_start_ui = 86
    jog.repeat = 3.0
    assert (jog.frame_end, wave.frame_start, wave.frame_end) == (74, 86, 134)
    SCENE.frame_start, SCENE.frame_end, SCENE.frame_step = FIRST, LAST, 1
    worst = 0.0
    for frame in range(FIRST, LAST + 1):
        source = 1
        if frame <= 74:
            source = 2 + (frame - 2) % 24
        elif 86 <= frame <= 134:
            source = frame - 54
        worst = max(worst, float(np.abs(pose(frame) - original[source]).max()))
    print('NLA jog 2..74 salute 86..134, all bone matrices vs source, max error', worst)
    assert worst < 0.0001


def link(data, location):
    obj = bpy.data.objects.new(data.name, data)
    SCENE.collection.objects.link(obj)
    obj.location = location
    return obj


def studio():
    target = Vector((0.0, 0.0, 0.53))
    SCENE.world.use_nodes = True
    bg = SCENE.world.node_tree.nodes['Background']
    bg.inputs[0].default_value = (0.72, 0.82, 1, 1)
    bg.inputs[1].default_value = 0.56
    for name, position, watts, size, tint in [
        ('Key', (-1.35, -1.85, 2.15), 100, 1.55, (1, .85, .73)),
        ('Fill', (1.6, -1.34, 1.27), 61, 1.75, (.72, .86, 1)),
        ('Rim', (1.14, 1.32, 2.06), 108, 1.2, (1, .87, .66)),
        ('Port', (-1.1, 1.63, 1.02), 49, 1.66, (.76, .9, 1)),
    ]:
        data = bpy.data.lights.new(name, 'AREA')
        data.energy, data.shape, data.size, data.color = watts, 'DISK', size, tint
        obj = link(data, position)
        obj.rotation_euler = (target - obj.location).to_track_quat('-Z', 'Y').to_euler()
    # A seamless, gently curved sweep catches the boots' contact shadows.
    rows = [(-5, 0), (.75, 0)]
    for i in range(1, 33):
        angle = math.pi * i / 64
        rows.append((.75 + math.sin(angle), 1 - math.cos(angle)))
    rows.append((1.75, 6))
    mesh = bpy.data.meshes.new('Sweep')
    mesh.from_pydata([(x, y, z) for y, z in rows for x in (-8, 8)], [],
                     [(i, i+1, i+3, i+2) for i in range(0, 2*len(rows)-2, 2)])
    mesh.update()
    for face in mesh.polygons:
        face.use_smooth = True
    link(mesh, (0, 0, -.001))
    paper = bpy.data.materials.new('Studio paper')
    paper.use_nodes = True
    shader = paper.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value = (.58, .74, .83, 1)
    shader.inputs['Roughness'].default_value = .91
    mesh.materials.append(paper)

    camera = link(bpy.data.cameras.new('Motion'), (0, 0, 0))
    SCENE.camera = camera
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = 2.24
    camera.data.clip_start, camera.data.clip_end = .05, 20
    # Ease through a three-quarter view, settle just off front for the raised hand.
    for frame, azimuth, tilt in [(FIRST, -33, 7), (74, -8, 5), (93, 3, 4), (LAST, 3, 4)]:
        yaw, pitch = map(math.radians, (azimuth, tilt))
        offset = Vector((math.sin(yaw), -math.cos(yaw), math.tan(pitch))).normalized() * 4
        camera.location = target + offset
        camera.rotation_euler = (-offset).to_track_quat('-Z', 'Y').to_euler()
        camera.keyframe_insert('location', frame=frame)
        camera.keyframe_insert('rotation_euler', frame=frame)


def settings():
    assert bpy.app.build_options.codec_ffmpeg
    R.engine = 'BLENDER_EEVEE_NEXT'
    SCENE.eevee.taa_render_samples = 32
    R.resolution_x, R.resolution_y, R.resolution_percentage = WIDTH, HEIGHT, 100
    R.pixel_aspect_x = R.pixel_aspect_y = 1
    R.fps, R.fps_base = RATE, 1
    R.film_transparent = R.use_stamp = R.use_compositing = R.use_sequencer = False
    R.use_border = R.use_motion_blur = False
    R.image_settings.file_format = 'FFMPEG'
    R.image_settings.color_mode = 'RGB'
    R.ffmpeg.format = 'MPEG4'
    R.ffmpeg.codec = 'H264'
    R.ffmpeg.constant_rate_factor = 'PERC_LOSSLESS'
    R.ffmpeg.ffmpeg_preset = 'GOOD'
    R.ffmpeg.gopsize = RATE
    R.ffmpeg.audio_codec = 'NONE'
    R.ffmpeg.use_autosplit = False
    R.use_file_extension = True
    print('PLAN', R.engine, SCENE.eevee.taa_render_samples, R.ffmpeg.format, R.ffmpeg.codec,
          R.ffmpeg.audio_codec, R.resolution_x, R.resolution_y, R.fps, COUNT, 'frames', COUNT/RATE, 's')


def framing(objects):
    """Project the evaluated character, excluding the studio. No GPU work."""
    margin = np.array([1., 1.])
    for frame in range(FIRST, LAST+1):
        SCENE.frame_set(frame)
        deps = bpy.context.evaluated_depsgraph_get()
        camera = SCENE.camera.evaluated_get(deps)
        view = camera.matrix_world.inverted()
        limits = np.abs(np.array(camera.data.view_frame(scene=SCENE))[:, :2]).max(axis=0)
        furthest = np.zeros(2)
        for obj in objects:
            o = obj.evaluated_get(deps)
            mesh = o.to_mesh()
            try:
                coords = np.empty(3 * len(mesh.vertices), dtype=np.float32)
                mesh.vertices.foreach_get('co', coords)
                m = np.array(view @ o.matrix_world)
                points = coords.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]
                assert np.isfinite(points).all()
                assert np.all(-points[:, 2] > camera.data.clip_start)
                assert np.all(-points[:, 2] < camera.data.clip_end)
                furthest = np.maximum(furthest, np.abs(points[:, :2]).max(axis=0))
            finally:
                o.to_mesh_clear()
        margin = np.minimum(margin, .5 * (1 - furthest / limits))
    print('FRAMING', COUNT, 'frames', len(objects), 'objects, minimum XY margin_px',
          np.floor(margin * [WIDTH, HEIGHT]).astype(int).tolist())
    assert np.all(margin > .035), 'Crop risk'
    SCENE.frame_set(FIRST)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true')
    mode.add_argument('--render', action='store_true')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    assert bpy.app.background and bpy.app.version == (4, 5, 18)
    assert not bpy.context.preferences.filepaths.use_scripts_auto_execute
    assert Path(bpy.data.filepath).resolve() == SOURCE
    before = digest(SOURCE)
    tools = media_tools(render=args.render)
    for exe in tools.values():
        print(subprocess.check_output([exe, '-version'], text=True).splitlines()[0])
    if args.render:
        public = ROOT / 'previews'
        stage = ROOT / 'work' / 'runtime_r04'
        stage.mkdir(parents=True, exist_ok=True)
        snapshot = recover_stills(SOURCE, public, stage)
        assert not scan_tree(SOURCE, public, allow_pending_mp4=True)
    objects = [o for o in SCENE.objects if o.type in {'CURVE', 'MESH'} and not o.hide_render]
    assert not SCENE.camera
    assert not SCENE.sequence_editor or not len(SCENE.sequence_editor.strips)
    schedule()
    settings()
    studio()
    framing(objects)
    if args.render:
        folder = Path(tempfile.mkdtemp(dir=stage, prefix='motion_'))
        ready = folder / 'ready'
        R.filepath = str(folder / 'courier_motion_')
        assert 'FINISHED' in bpy.ops.render.render(animation=True)
        raw, = folder.glob('*.mp4')
        # Keep the raw encode and all staging files on any error. A fresh
        # attempt gets a new private directory, never a half-written public pair.
        assert digest(SOURCE) == before
        shutil.copytree(public, ready)
        video = ready / VIDEO
        subprocess.run([
            tools['ffmpeg'], '-nostdin', '-n', '-v', 'error', '-i', str(raw),
            '-map', '0', '-c', 'copy', '-map_metadata', '-1', '-map_chapters', '-1',
            '-movflags', '+faststart', str(video)
        ], check=True)
        record = motion_record(SOURCE, video)
        with (ready / RECORD).open('x', encoding='utf8') as output:
            json.dump(record, output, indent=2)
            output.write('\n')
        assert digest(SOURCE) == before == record['source_sha256']
        # The stills were checked before rendering. Enforce the full pair in
        # staging, then recheck the published tree before removing the raw film.
        publish_motion(SOURCE, public, ready, snapshot)
        assert not scan_tree(SOURCE)
        assert digest(SOURCE) == before and digest(public / VIDEO) == record['video_sha256']
        raw.unlink()
    else:
        print('DRY RUN complete, render not invoked, no video written')
    assert digest(SOURCE) == before
    print('UNCHANGED', before)


if __name__ == '__main__':
    main()
