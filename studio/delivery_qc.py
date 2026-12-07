"""Local YouTube delivery checks. Every verdict is tied to the bytes measured."""
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path
from datetime import datetime, timezone

RULES_PATH = Path(__file__).resolve().parent.parent / 'rules' / 'youtube-2026.1.json'


def rulepack():
    return json.loads(RULES_PATH.read_text())


def _run(args, timeout=600):
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as exc:
        raise RuntimeError(f'{args[0]} não está instalado. No Mac: brew install ffmpeg.') from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError('A verificação excedeu 10 minutos. Tente um arquivo menor.') from exc


def _number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def invalidate_if_changed(report, path):
    current = file_hash(path)
    if report.get('sha256') != current:
        return report | {'verdict':'INDETERMINATE','stale':True,'current_sha256':current,
                         'message':'O arquivo mudou depois da verificação. Verifique novamente antes de usar.'}
    return report | {'stale':False}


def probe(path):
    pack = rulepack()
    settings = pack['probe']
    path = Path(path)
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError('Escolha um arquivo de vídeo que exista e não esteja vazio.')
    proc = _run(['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path)], 60)
    if proc.returncode:
        raise ValueError('Não consegui ler este arquivo. Exporte novamente como vídeo válido e tente de novo.')
    info = json.loads(proc.stdout)
    video = next((s for s in info.get('streams', []) if s.get('codec_type') == 'video'), None)
    audio = next((s for s in info.get('streams', []) if s.get('codec_type') == 'audio'), None)
    if not video:
        raise ValueError('O arquivo não tem uma faixa de vídeo.')
    digest = file_hash(path)
    format_info = info.get('format', {})
    video_duration = _number(video.get('duration') or format_info.get('duration'))
    audio_duration = _number(audio.get('duration')) if audio else None
    fps_parts = (video.get('avg_frame_rate') or '0/1').split('/')
    fps = _number(fps_parts[0]) / (_number(fps_parts[1]) or 1) if len(fps_parts) == 2 else None
    measurements = {
        'sha256': digest, 'bytes': path.stat().st_size,
        'container': format_info.get('format_name'), 'duration_s': video_duration,
        'video': {'codec': video.get('codec_name'), 'profile': video.get('profile'),
                  'width': video.get('width'), 'height': video.get('height'), 'fps': fps,
                  'bitrate_bps': _number(video.get('bit_rate'))},
        'audio': {'codec': audio.get('codec_name') if audio else None,
                  'profile': audio.get('profile') if audio else None,
                  'sample_rate_hz': int(audio['sample_rate']) if audio and audio.get('sample_rate','').isdigit() else None,
                  'channels': audio.get('channels') if audio else None,
                  'bitrate_bps': _number(audio.get('bit_rate')) if audio else None,
                  'duration_s': audio_duration, 'integrated_lufs': None,
                  'lra_lu': None, 'true_peak_dbtp': None},
    }
    loud = _run(['ffmpeg', '-nostdin', '-hide_banner', '-i', str(path), '-map', '0:a:0',
                 '-af', 'ebur128=peak=true', '-f', 'null', '-']) if audio else None
    if loud and loud.returncode == 0:
        summary = loud.stderr.rsplit('Summary:', 1)[-1]
        for key, pattern in [('integrated_lufs', r'Integrated loudness:\s*I:\s*(-?[\d.]+) LUFS'),
                              ('lra_lu', r'Loudness range:\s*LRA:\s*([\d.]+) LU'),
                              ('true_peak_dbtp', r'True peak:\s*Peak:\s*(-?[\d.]+) dBFS')]:
            match = re.search(pattern, summary)
            if match: measurements['audio'][key] = float(match.group(1))
    black_filter = f"blackdetect=d={settings['blackdetect_min_duration_s']}:pix_th={settings['blackdetect_pixel_threshold']}"
    silence_filter = f"silencedetect=n={settings['silencedetect_noise_db']}dB:d={settings['silencedetect_min_duration_s']}"
    black = _run(['ffmpeg', '-nostdin', '-hide_banner', '-i', str(path), '-vf', black_filter,
                  '-an', '-f', 'null', '-'])
    silence = _run(['ffmpeg', '-nostdin', '-hide_banner', '-i', str(path), '-af', silence_filter,
                    '-vn', '-f', 'null', '-']) if audio else None
    measurements['black_spans_s'] = _spans(black.stderr if black else '', 'black_start', 'black_end')
    measurements['silence_spans_s'] = _spans(silence.stderr if silence else '', 'silence_start', 'silence_end')
    measurements['av_drift_s'] = abs(video_duration - audio_duration) if video_duration is not None and audio_duration is not None else None
    decode = _run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', str(path), '-f', 'null', '-'])
    measurements['full_decode_pass'] = decode.returncode == 0
    return measurements


def probe_thumbnail(path):
    path=Path(path)
    proc=_run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height','-of','json',str(path)],60)
    stream=(json.loads(proc.stdout).get('streams') or [{}])[0] if proc.returncode==0 else {}
    return {'sha256':file_hash(path),'bytes':path.stat().st_size,'width':stream.get('width'),'height':stream.get('height')}


def _spans(log, start_key, end_key):
    starts = [float(v) for v in re.findall(start_key + r':([\d.]+)', log)]
    ends = [float(v) for v in re.findall(end_key + r':([\d.]+)', log)]
    return [{'start_s': start, 'end_s': end, 'duration_s': max(0, end-start)}
            for start, end in zip(starts, ends)]


def assess(measurements, kind, title='', description='', tags=None, decisions=None):
    pack = rulepack()
    rules = {r['id']: r for r in pack['rules']}
    v, a = measurements.get('video') or {}, measurements.get('audio') or {}
    results = []

    def add(rule_id, value, passed=None, note=''):
        rule = rules[rule_id]
        if passed is None:
            status = 'INDETERMINATE'
        else:
            status = 'APPROVED' if passed else ('INDETERMINATE' if rule['severity'] == 'review' else 'REJECTED')
        target = next((rule[k] for k in ('target','limit_s','target_hz','target_bps','target_lufs','target_dbtp','target_chars_max') if k in rule), None)
        distance = abs(value-target) if isinstance(value,(int,float)) and isinstance(target,(int,float)) else None
        results.append({'id': rule_id, 'layer':rule['layer'],'severity':rule['severity'],'gate':rule['gate'],
                        'source':pack['sources'][rule['source']], 'measured': value, 'target': target, 'distance': distance,
                        'tolerance': next((rule[k] for k in ('tolerance_s','tolerance_hz','tolerance_lu','tolerance_dbtp','tolerance_ratio','tolerance') if k in rule), 0),
                        'status': status, 'why': note, 'fix': rule['fix'], 'command':_command(rule_id, rule, pack),
                        'measurement': rule.get('measure'), 'measurement_command': rule['measurement_command']})

    add('video.container', 'mp4' if 'mp4' in str(measurements.get('container','')).lower() else measurements.get('container'),
        'mp4' in str(measurements.get('container','')).lower())
    add('video.codec', {'codec':v.get('codec'),'profile':v.get('profile')},
        str(v.get('codec','')).lower() == 'h264' and str(v.get('profile','')).lower() == 'high')
    add('audio.codec', {'codec':a.get('codec'),'profile':a.get('profile')},
        str(a.get('codec','')).lower() == 'aac' and 'lc' in str(a.get('profile','')).lower())
    add('audio.sample_rate', a.get('sample_rate_hz'), a.get('sample_rate_hz') == rules['audio.sample_rate']['target_hz'])
    add('audio.channels', a.get('channels'), a.get('channels') == rules['audio.channels']['target_channels'])
    add('audio.bitrate', a.get('bitrate_bps'), None if a.get('bitrate_bps') is None else a['bitrate_bps'] >= rules['audio.bitrate']['target_bps'])
    base = rules['video.bitrate_1080_sdr']['base_1080p_sdr']
    base_bitrate = base['fps_le_30_bps'] if (v.get('fps') or 0) <= 30 else base['fps_gt_30_bps']
    pixels = (v.get('width') or 0) * (v.get('height') or 0)
    target_bitrate = base_bitrate * pixels / (pack['probe']['reference_width_px'] * pack['probe']['reference_height_px']) if pixels else None
    measured_bitrate = v.get('bitrate_bps')
    rule=rules['video.bitrate_1080_sdr']
    results.append({'id':'video.bitrate_1080_sdr','layer':rule['layer'],'severity':rule['severity'],'gate':rule['gate'],
                    'source':pack['sources'][rule['source']],'measured':measured_bitrate,'target':target_bitrate,
                    'distance':abs(measured_bitrate-target_bitrate) if measured_bitrate is not None and target_bitrate else None,
                    'tolerance':rules['video.bitrate_1080_sdr']['tolerance_ratio'],'status':
                    'INDETERMINATE' if measured_bitrate is None or target_bitrate is None else
                    'APPROVED' if measured_bitrate >= target_bitrate * (1-rules['video.bitrate_1080_sdr']['tolerance_ratio']) else 'REJECTED',
                    'why':'Bitrate calculado pelo tamanho do quadro e fps medidos.','fix':rules['video.bitrate_1080_sdr']['fix'],
                    'command':_command('video.bitrate_1080_sdr',rules['video.bitrate_1080_sdr'],pack,target_bitrate),
                    'measurement':rules['video.bitrate_1080_sdr']['measure'],
                    'measurement_command':rules['video.bitrate_1080_sdr']['measurement_command']})
    add('video.decode', measurements.get('full_decode_pass'), measurements.get('full_decode_pass') is True)
    duration = measurements.get('duration_s')
    if kind == 'short':
        add('short.duration', duration, None if duration is None else duration <= rules['short.duration']['limit_s'])
        add('short.aspect', [v.get('width'),v.get('height')], None if not v.get('width') or not v.get('height') else v['width'] <= v['height'])
    lufs, tp = a.get('integrated_lufs'), a.get('true_peak_dbtp')
    add('audio.loudness', lufs, None if lufs is None else abs(lufs-rules['audio.loudness']['target_lufs']) <= rules['audio.loudness']['tolerance_lu'])
    add('audio.true_peak', tp, None if tp is None else tp <= rules['audio.true_peak']['target_dbtp'])
    add('video.black_frames', measurements.get('black_spans_s'), None if 'black_spans_s' not in measurements else not any(x['duration_s'] > rules['video.black_frames']['tolerance_s'] for x in measurements['black_spans_s']))
    add('audio.silence', measurements.get('silence_spans_s'), None if 'silence_spans_s' not in measurements else not any(x['duration_s'] > rules['audio.silence']['tolerance_s'] for x in measurements['silence_spans_s']))
    drift = measurements.get('av_drift_s')
    add('av.drift', drift, None if drift is None else drift <= rules['av.drift']['tolerance_s'])
    add('metadata.title', len(title), len(title) <= rules['metadata.title']['target_chars_max'])
    add('metadata.description', len(description), len(description) <= rules['metadata.description']['target_chars_max'])
    tags = tags or []
    tag_length = sum(len(t) + (2 if ' ' in t else 0) for t in tags) + max(0, len(tags)-1)
    add('metadata.tags', tag_length, tag_length <= rules['metadata.tags']['target_chars_max'])
    decisions = decisions or {}
    for rule_id in ('rights.human','content_id.human','editorial.human'):
        decision = decisions.get(rule_id) or {}
        note = str(decision.get('evidence') or '').strip()
        state = decision.get('decision')
        if state in ('approved','rejected') and len(note) >= pack['probe']['human_evidence_min_chars']:
            rule=rules[rule_id]
            results.append({'id':rule_id,'layer':rule['layer'],'severity':rule['severity'],'gate':rule['gate'],
                            'source':pack['sources'][rule['source']],'measured':state,'target':rule['target'],'tolerance':0,
                            'status':'APPROVED' if state == 'approved' else 'REJECTED',
                            'why':note,'fix':rules[rule_id]['fix'],'command':'Revisão humana registrada no relatório local.',
                            'measurement':'human decision','measurement_command':'Revisão humana registrada no relatório local.',
                            'reviewer':'local_operator','resolved_at':datetime.now(timezone.utc).isoformat()})
        else:
            add(rule_id, None, None, 'Não há uma decisão humana registrada para este arquivo.')
    thumbnail=measurements.get('thumbnail')
    if thumbnail is not None:
        thumb_rules={item['id']:item for item in pack['rules'] if item['id'].startswith('thumbnail.')}
        size=thumbnail.get('bytes');width=thumbnail.get('width');height=thumbnail.get('height')
        ratio_text=thumb_rules['thumbnail.aspect']['target'].split(':')
        target_ratio=float(ratio_text[0])/float(ratio_text[1])
        for rule_id,value,passed in (
            ('thumbnail.size',size,None if size is None else size < thumb_rules['thumbnail.size']['target_bytes_exclusive']),
            ('thumbnail.project_size',size,None if size is None else size < thumb_rules['thumbnail.project_size']['target_bytes_exclusive']),
            ('thumbnail.width',width,None if width is None else width >= thumb_rules['thumbnail.width']['target_px']),
            ('thumbnail.aspect',width/height if width and height else None,None if not width or not height else abs(width/height-target_ratio)<=thumb_rules['thumbnail.aspect']['tolerance_ratio'])):
            rule=thumb_rules[rule_id]
            status='INDETERMINATE' if passed is None else 'APPROVED' if passed else ('INDETERMINATE' if rule['severity']=='review' else 'REJECTED')
            target=next((rule[k] for k in ('target','target_bytes_exclusive','target_px') if k in rule),None)
            results.append({'id':rule_id,'layer':rule['layer'],'severity':rule['severity'],'gate':rule['gate'],
                'source':pack['sources'][rule['source']],'measured':value,'target':target,
                'distance':abs(value-target) if isinstance(value,(int,float)) and isinstance(target,(int,float)) else None,
                'tolerance':next((rule[k] for k in ('tolerance_s','tolerance_ratio','tolerance') if k in rule),0),
                'status':status,'why':'A dimensão ou o tamanho não foi medido.' if passed is None else '',
                'fix':rule['fix'],'command':_command(rule_id,rule,pack),'measurement':rule.get('measure'),
                'measurement_command':rule['measurement_command']})
    states = {row['status'] for row in results if rules[row['id']]['gate']}
    verdict = 'REJECTED' if 'REJECTED' in states else 'INDETERMINATE' if 'INDETERMINATE' in states else 'APPROVED'
    inputs={'title':title,'description':description,'tags':tags}
    metadata_sha256=hashlib.sha256(json.dumps(inputs,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return {'version':pack['version'],'sha256':measurements.get('sha256'),'metadata_sha256':metadata_sha256,'kind':kind,
            'verdict':verdict,'measurements':measurements,'rules':results}


def _command(rule_id, rule, pack, measured_target=None):
    input_file, output_file = 'ARQUIVO.mp4', 'ARQUIVO_corrigido.mp4'
    if rule_id == 'short.duration':
        return f'ffmpeg -i "{input_file}" -t {rule["limit_s"]} -c copy "{output_file}"'
    if rule_id in ('audio.loudness','audio.true_peak'):
        by_id={item['id']:item for item in pack['rules']}
        return f'ffmpeg -i "{input_file}" -af "loudnorm=I={by_id["audio.loudness"]["target_lufs"]}:TP={by_id["audio.true_peak"]["target_dbtp"]}" -c:v copy "{output_file}"'
    if rule_id in ('video.bitrate_1080_sdr','video.container','video.codec','audio.codec','audio.sample_rate','audio.channels'):
        audio_bitrate=next(r['target_bps'] for r in pack['rules'] if r['id']=='audio.bitrate')
        base=rule['base_1080p_sdr'] if rule_id=='video.bitrate_1080_sdr' else next(r['base_1080p_sdr'] for r in pack['rules'] if r['id']=='video.bitrate_1080_sdr')
        bitrate=f'{round(measured_target/1000)}k' if measured_target else f'{base["fps_le_30_bps"]//1000}k'
        audio=next(r for r in pack['rules'] if r['id']=='audio.sample_rate')
        channels=next(r for r in pack['rules'] if r['id']=='audio.channels')
        return (f'ffmpeg -i "{input_file}" -c:v libx264 -profile:v high -b:v {bitrate} '
                f'-c:a aac -profile:a aac_low -b:a {audio_bitrate//1000}k -ar {audio["target_hz"]} '
                f'-ac {channels["target_channels"]} "{output_file}"')
    if rule_id.startswith('thumbnail.'):
        return f'ffprobe -v error -show_streams "MINIATURA.jpg"'
    return f'ffprobe -v error -show_format -show_streams "{input_file}"'


def check(path, kind, title='', description='', tags=None, decisions=None, thumbnail_path=None, require_thumbnail=False):
    measurements=probe(path)
    if thumbnail_path:
        measurements['thumbnail']=probe_thumbnail(thumbnail_path)
    elif require_thumbnail:
        measurements['thumbnail']={'sha256':None,'bytes':None,'width':None,'height':None}
    return assess(measurements, kind, title, description, tags, decisions)


class DeliveryBlocked(ValueError):
    def __init__(self, report):
        self.report = report
        unresolved = [row['id'] for row in report['rules'] if row['gate'] and row['status'] != 'APPROVED']
        super().__init__('Envio bloqueado pela verificação de entrega: ' + ', '.join(unresolved))


def require_approved(report, expected_sha256=None):
    if expected_sha256 and report.get('sha256') != expected_sha256:
        raise DeliveryBlocked(report | {'verdict':'INDETERMINATE','stale':True,
            'message':'O arquivo mudou depois da aprovação. Faça nova medição antes de enviar.'})
    if report.get('verdict') != 'APPROVED':
        raise DeliveryBlocked(report)
    return report
