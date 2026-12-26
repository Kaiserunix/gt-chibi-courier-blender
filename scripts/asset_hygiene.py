"""Offline asset checks. Diagnostics report categories and offsets, never private strings."""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import zlib
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]
PNG = bytes.fromhex('89504e470d0a1a0a')
ZSTD = bytes.fromhex('28b52ffd')
CORE = {b'IHDR', b'PLTE', b'IDAT', b'IEND', b'tRNS'}
VIDEO = 'courier_motion.mp4'
RECORD = 'courier_motion.ffprobe.json'
# A drive tag on its own occurs frequently among floating point vertex data.
# The AVC encoder signature contains a public HTTP URL. Its scheme's last
# letter is not a drive name. Continue checking the rest of the SEI text.
DRIVE = re.compile(rb'(?!(?<=htt)p[:]//|(?<=http)s[:]//)[A-Za-z]:[\\/]+(?=[ .@~()#-]*(?:\w|[\xc2-\xf4][\x80-\xbf]))',re.I)
HOST = re.compile(rb'(?i)(?:file:/{2,}|\\\\[\w.-]{2,}\\[\w$.-]+|(?:^|[\x00\s"=])/(?:users|home|private|opt|tmp|var|volumes|mnt|root|windows|usr|media|data|appdata)/)')
WIDE = re.compile(rb'(?:[\x20-\x7e]\x00){4,}')
def find_paths(data):
    found = []
    accounts = {Path.home().name, os.environ.get('USERNAME',''), os.environ.get('USER','')}
    patterns = [('drive', DRIVE), ('absolute', HOST)]
    for user in accounts:
        if len(user) >= 3:
            patterns.append(('account', re.compile(rb'(?<![a-zA-Z0-9])'+re.escape(user.encode())+
                                                    rb'(?![a-zA-Z0-9])', re.I)))
    for name, pattern in patterns:
        for match in pattern.finditer(data):
            found.append((name,match.start()))
    for seq in WIDE.finditer(data):
        for name, pattern in patterns:
            if pattern.search(seq.group()[::2]):
                found.append(('wide-'+name,seq.start()))
    return found

def blend_data(raw):
    if raw.startswith(ZSTD):
        import zstandard
        with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw),read_across_frames=True) as stream:
            raw=stream.read()
    elif raw[:2]==b'\x1f\x8b':
        raw=gzip.decompress(raw)
    if not raw.startswith(b'BLENDER-v405') or raw[-24:-20]!=b'ENDB':
        raise ValueError('Unsupported or truncated blend')
    return raw

def ui_dirs(data):
    """Read the file's own SDNA. Refuse unexpected layouts before touching padding."""
    pos=12
    blocks=[]
    while pos<len(data):
        code,size,_,index,count=struct.unpack_from('<4sIQII',data,pos)
        pos+=24
        if code==b'DATA' and count==1: blocks.append((index,pos,size))
        if code==b'DNA1': dna=data[pos:pos+size]
        pos+=size
    assert pos==len(data) and code==b'ENDB' and dna.startswith(b'SDNANAME')
    def strings(marker):
        off=dna.index(marker)+4
        return dna[off+4:].split(b'\0',struct.unpack_from('<I',dna,off)[0])[:-1]
    names,types=strings(b'NAME'),strings(b'TYPE')
    i=dna.index(b'STRC')+4
    count,=struct.unpack_from('<I',dna,i)
    i+=4
    for index in range(count):
        ty,n=struct.unpack_from('<HH',dna,i)
        i+=4
        if types[ty]==b'FileSelectParams':
            fields=[(types[t],names[k]) for t,k in struct.iter_unpack('<HH',dna[i:i+4*n])]
            assert fields[:2]==[(b'char',b'title[96]'),(b'char',b'dir[1090]')]
            for idx,offset,length in blocks:
                if idx==index:
                    assert length>=1186
                    yield offset+96,offset+1186
            return
        i+=4*n
    raise ValueError('Missing FileSelectParams definition')

def clean_ui(path):
    # Blender may retain bytes after a shorter RNA string. Clear only this char array.
    raw=path.read_bytes()
    assert raw.startswith(b'BLENDER-v405')
    buf=bytearray(raw)
    dirs=list(ui_dirs(raw))
    for start,end in dirs:
        buf[start:end]=b'//'.ljust(end-start,b'\0')
    assert len(buf)==len(raw)
    if buf!=raw:
        path.write_bytes(buf)
    print('FileSelectParams.dir cleared',len(dirs))
    assert not audit(path), 'Candidate failed privacy check'

def png_chunks(raw):
    if not raw.startswith(PNG): raise ValueError('Invalid PNG')
    p=8
    while p<len(raw):
        length,tag=struct.unpack_from('>I4s',raw,p)
        end=p+length+12
        if end>len(raw) or zlib.crc32(raw[p+4:end-4])!=struct.unpack_from('>I',raw,end-4)[0]:
            raise ValueError('PNG length or CRC')
        yield tag,raw[p+8:end-4],raw[p:end]
        p=end
        if tag==b'IEND' and p!=len(raw): raise ValueError('Trailing PNG data')
    if tag!=b'IEND': raise ValueError('Missing PNG end')

def strip_png(path):
    chunks=list(png_chunks(path.read_bytes()))
    assert chunks[0][0]==b'IHDR' and any(tag==b'IDAT' for tag,_,_ in chunks)
    path.write_bytes(PNG+b''.join(block for tag,_,block in chunks if tag in CORE))
    print('PNG',path.name,'removed',sum(t not in CORE for t,_,_ in chunks))
    assert not audit(path)

def mp4_metadata(raw):
    """Non-fragmented faststart MP4, one length-prefixed AVC track."""
    pos = 0
    boxes = []
    while pos < len(raw):
        size, tag = struct.unpack_from('>I4s', raw, pos)
        header = 8
        if size == 1:
            size, = struct.unpack_from('>Q', raw, pos + 8)
            header = 16
        elif size == 0:
            size = len(raw) - pos
        if size < header or pos + size > len(raw):
            raise ValueError('Invalid MP4 box')
        if tag in (b'ftyp',b'moov',b'mdat') and size == header:
            raise ValueError('Empty required MP4 box: '+repr(tag))
        if tag == b'mdat':
            if b'moov' not in boxes:
                raise ValueError('MP4 requires faststart (moov before mdat)')
            # Inspect SEI, parameter sets and other non-picture NALs. Do not
            # mistake entropy-coded slices for strings resembling user paths.
            off,end=pos+header,pos+size
            while off<end:
                if off+4>end: raise ValueError('Truncated AVC length')
                length,=struct.unpack_from('>I',raw,off)
                off+=4
                if not length or off+length>end: raise ValueError('Invalid AVC length')
                if raw[off]&31 not in (1,5):
                    yield raw[off:off+length].replace(b'\0\0\x03',b'\0\0')
                off+=length
        else:
            yield raw[pos:pos + size]
        boxes.append(tag)
        pos += size
    if boxes[:1]!=[b'ftyp'] or any(boxes.count(t)!=1 for t in (b'ftyp',b'moov',b'mdat')):
        raise ValueError('Missing or duplicate required MP4 box')

def audit(path):
    raw=path.read_bytes()
    findings=[]
    if path.suffix.lower()=='.blend' or raw.startswith(b'BLENDER-v'):
        data=blend_data(raw)
        dirs=list(ui_dirs(data))
        for a,b in dirs:
            if data[a:b].rstrip(b'\0') not in (b'',b'//'):
                findings.append(('FileSelectParams.dir',a))
        print('BINARY',path.name,'bytes',len(raw),'expanded',len(data),'ui_fields',len(dirs))
        findings+=find_paths(data)
    elif path.suffix.lower()=='.mp4':
        for box in mp4_metadata(raw):
            findings.extend(find_paths(box))
    elif raw.startswith(PNG) or path.suffix.lower()=='.png':
        for tag,part,_ in png_chunks(raw):
            if tag in CORE: continue
            label=tag.decode('ascii')
            findings.append(('metadata-'+label,0))
            if tag==b'zTXt':
                part=zlib.decompress(part.split(b'\0',1)[1][1:])
            elif tag==b'iTXt':
                fields=part.split(b'\0',1)[1]
                text=fields[2:].split(b'\0',2)[-1]
                part=zlib.decompress(text) if fields[0] else text
            findings.extend((label+'-'+k,p) for k,p in find_paths(part))
    else:
        findings+=find_paths(raw)
    if findings: print('REJECT',path.name,findings[:16])
    return findings

def media_tools(render=False):
    tools={}
    for name in (('ffmpeg','ffprobe') if render else ('ffprobe',)):
        exe=shutil.which(name)
        if not exe: raise RuntimeError(name+' must be on PATH')
        tools[name]=exe
    return tools

def probe_video(video):
    """Decode and count frames. Never trust metadata supplied alongside the file."""
    assert video.name==VIDEO and video.is_file() and not video.is_symlink()
    assert not audit(video),'MP4 privacy failure'
    cmd=[media_tools()['ffprobe'],'-v','error','-protocol_whitelist','file','-f','mov',
         '-count_frames','-show_streams','-show_format','-of','json',video.name]
    result=subprocess.run(cmd,cwd=video.parent,capture_output=True,check=True,timeout=120)
    assert not result.stderr.strip(),'ffprobe reported decoding errors'
    assert not find_paths(result.stdout),'ffprobe privacy failure'
    data=json.loads(result.stdout)
    fmt=data['format']
    assert len(data['streams'])==fmt['nb_streams']==1,'require a single video stream'
    st=data['streams'][0]
    assert (st['codec_type'],st['codec_name'],st['pix_fmt'])==('video','h264','yuv420p')
    assert (st['width'],st['height'])==(1920,1080) and int(st['nal_length_size'])==4
    assert st['avg_frame_rate']==st['r_frame_rate']=='24/1'
    assert int(st['nb_frames'])==int(st['nb_read_frames'])==144
    assert fmt['filename']==video.name and int(fmt['size'])==video.stat().st_size
    for item in (st,fmt):
        assert Decimal(item['duration'])==Decimal('6.000')
        assert not (set(item.get('tags',{}))-{
            'major_brand','minor_version','compatible_brands','encoder',
            'language','handler_name','vendor_id','creation_time','timecode'})
    print('ffprobe',st['codec_name'],st['pix_fmt'],st['width'],st['height'],st['avg_frame_rate'],
          st['nb_read_frames'],'frames',fmt['duration'],'s single_stream faststart')
    return data

def motion_record(project,video):
    data=probe_video(video)
    data['source_sha256']=hashlib.sha256(project.read_bytes()).hexdigest()
    data['video_sha256']=hashlib.sha256(video.read_bytes()).hexdigest()
    return data

def check_motion(project,preview,allow_pending_mp4=False):
    video,meta=preview/VIDEO,preview/RECORD
    assert not video.is_symlink() and not meta.is_symlink()
    if allow_pending_mp4 and not video.exists() and not meta.exists():
        print('DRAFT both motion files pending')
        return
    assert video.is_file() and meta.is_file(),'MP4 and ffprobe JSON are both required'
    actual=motion_record(project,video)
    assert not audit(meta),'ffprobe JSON privacy failure'
    saved=json.loads(meta.read_text(encoding='utf8'))
    # Verify both hashes, required canonical video/format fields, and every
    # key shared between the saved ffprobe record and the live ffprobe build
    # so verification remains strict yet portable across FFmpeg/ffprobe versions.
    assert saved.get('source_sha256')==actual['source_sha256'], 'source_sha256 mismatch'
    assert saved.get('video_sha256')==actual['video_sha256'], 'video_sha256 mismatch'
    assert len(saved.get('streams',[]))==1 and len(actual['streams'])==1, 'ffprobe stream count mismatch'
    s_st, a_st = saved['streams'][0], actual['streams'][0]
    s_fmt, a_fmt = saved.get('format',{}), actual['format']
    req_stream = ('codec_type','codec_name','profile','width','height','pix_fmt',
                  'r_frame_rate','avg_frame_rate','nb_frames','nb_read_frames','duration','nal_length_size')
    req_format = ('filename','nb_streams','duration','size','bit_rate')
    for k in req_stream:
        assert k in s_st and s_st[k]==a_st[k], f'ffprobe stream.{k} mismatch'
    for k in req_format:
        assert k in s_fmt and s_fmt[k]==a_fmt[k], f'ffprobe format.{k} mismatch'
    for sec_name, s_sec, a_sec in (('stream', s_st, a_st), ('format', s_fmt, a_fmt)):
        for k in set(s_sec) & set(a_sec):
            if isinstance(s_sec[k], dict) and isinstance(a_sec[k], dict):
                for tk in set(s_sec[k]) & set(a_sec[k]):
                    assert s_sec[k][tk]==a_sec[k][tk], f'ffprobe {sec_name}.{k}.{tk} mismatch'
            else:
                assert s_sec[k]==a_sec[k], f'ffprobe {sec_name}.{k} mismatch'
    print('MOTION matched probe, source and video',actual['video_sha256'])

def check_manifest(project, preview, allow_pending_mp4=False):
    assert preview.is_dir() and not preview.is_symlink() and not (preview/'views.json').is_symlink()
    manifest = json.loads((preview/'views.json').read_text(encoding='utf8'))
    assert manifest['sha256'] == hashlib.sha256(project.read_bytes()).hexdigest()
    assert manifest['blend'] == project.name
    assert manifest['frame'] == 1 and manifest['projection'] == 'ORTHO'
    names = ['front', 'right', 'back', 'left', 'top', 'bottom']
    entries = manifest['views']
    assert [entry['view'] for entry in entries] == names
    assert all(entry['margin_px'] > 1 for entry in entries)
    files = entries + [manifest['sheet']]
    assert len({entry['sha256'] for entry in files}) == len(files)
    for name, entry in zip(names + ['six_view_audit'], files):
        assert entry['file'] == name + '.png'
        path = preview/entry['file']
        assert not path.is_symlink()
        raw = path.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == entry['sha256'], name
        chunks = list(png_chunks(raw))
        assert {tag for tag, _, _ in chunks} == {b'IHDR', b'IDAT', b'IEND'}
        dims = struct.unpack('>II', chunks[0][1][:8])
        assert dims == ((1536, 1024) if name == 'six_view_audit' else (512, 512))
    print('PREVIEWS source_sha256',manifest['sha256'],'matched_png 7 ancillary_chunks 0')
    check_motion(project,preview,allow_pending_mp4)

def snapshot_stills(folder):
    """Only replace an unchanged directory containing the eight static proofs."""
    expected={'views.json','six_view_audit.png','front.png','right.png','back.png',
              'left.png','top.png','bottom.png'}
    assert folder.is_dir() and not folder.is_symlink()
    assert {p.name for p in folder.iterdir()}==expected,'expected only static proofs'
    assert all(p.is_file() and not p.is_symlink() for p in folder.iterdir())
    return {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}

def recover_stills(project,public,stage):
    # If interrupted between directory renames, restore the unmodified stills
    # on the next attempt. Never overwrite a pre-existing directory or pair.
    if not public.exists():
        candidates=[d for d in stage.glob('motion_*/previous') if (d.parent/'ready').is_dir()]
        assert len(candidates)==1 and not public.is_symlink(),'missing or ambiguous static backup'
        previous=candidates[0]
        snapshot_stills(previous)
        check_manifest(project,previous,allow_pending_mp4=True)
        previous.rename(public)
        print('Restored interrupted preview directory')
    return snapshot_stills(public)

def publish_motion(project,public,ready,snapshot):
    """Commit both files with a single same-volume rename of the verified tree."""
    assert ready.is_dir() and not ready.is_symlink()
    assert {p.name for p in ready.iterdir()}==set(snapshot)|{VIDEO,RECORD}
    assert not any(p.is_symlink() or audit(p) for p in ready.iterdir()),'preview privacy failure'
    check_manifest(project,ready)
    assert snapshot_stills(public)==snapshot,'static files changed during render'
    previous=ready.parent/'previous'
    assert not previous.exists() and not previous.is_symlink()
    public.rename(previous)
    try:
        assert snapshot_stills(previous)==snapshot
        ready.rename(public)
    except BaseException:
        if not public.exists(): previous.rename(public)
        raise
    print('Published complete preview directory, previous stills retained')

def scan_tree(project,preview=None,allow_pending_mp4=False):
    files={project.resolve()}
    # Do not descend into private operating records or local configuration.
    for item in ROOT.iterdir():
        if item.name in {'.git','work','state','drafts','node_modules','.codex','.agents',
                         'HANDOFF.md','AGENTS.md'} or item.name.startswith('.env'): continue
        assert not item.is_symlink()
        for p in (item.rglob('*') if item.is_dir() else [item]):
            assert not p.is_symlink()
            if '__pycache__' in p.parts or p.suffix=='.pyc': continue
            if p.is_file() and p != ROOT/'gt_chibi_courier.blend':
                files.add(p.resolve())
    if preview is None: preview=ROOT/'previews'
    if project==ROOT/'gt_chibi_courier.blend' and not allow_pending_mp4:
        assert preview==ROOT/'previews','Final verification requires the published preview directory'
    check_manifest(project,preview,allow_pending_mp4)
    files.update(p.resolve() for p in preview.rglob('*') if p.is_file())
    rejects=0
    paths=accounts=metadata=0
    for p in sorted(files):
        assert ROOT in p.parents
        issues=audit(p)+find_paths(p.relative_to(ROOT).as_posix().encode('utf8'))
        rejects+=bool(issues)
        accounts+=sum(k.endswith('account') for k,_ in issues)
        metadata+=sum(k.startswith('metadata-') for k,_ in issues)
        paths+=sum(k.endswith(('drive','absolute','FileSelectParams.dir')) for k,_ in issues)
    print('PRIVACY absolute_paths',paths,'local_accounts',accounts,'png_metadata',metadata,
          'scripts',sum(p.suffix=='.py' for p in files),'markdown',sum(p.suffix=='.md' for p in files))
    print('SCAN',len(files),'files',sum(p.suffix.lower()=='.png' for p in files),'png','rejected',rejects)
    return rejects
