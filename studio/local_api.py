"""Local browser entry point. No cloud database or containers required."""
import json
import hashlib
import logging
import os
import shutil
import subprocess
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import runtime
from .local_jobs import LocalJobs, read_json, save_json

BASE = Path(__file__).resolve().parent.parent
ROOT = Path(os.environ.get('LOFI_LOCAL_DATA', str(BASE / 'local-data'))).resolve()
SETTINGS_FILE = ROOT / 'settings.json'
log = logging.getLogger('lofi.local')
ROOT.mkdir(parents=True, exist_ok=True)


def settings():
    value = read_json(SETTINGS_FILE) if SETTINGS_FILE.is_file() else {}
    return {'model': value.get('model', 'google/lyria-3-pro-preview'),
            'key': value.get('key') or os.getenv('OPENROUTER_API_KEY', '')}


jobs = LocalJobs(ROOT, settings)


@asynccontextmanager
async def lifespan(app):
    jobs.start()
    try:
        yield
    finally:
        jobs.close()


app = FastAPI(title='Lo-Fi Studio local', lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost', '127.0.0.1', 'testserver'])


@app.exception_handler(RequestValidationError)
async def human_validation_error(request, exc):
    fields = {'title': 'nome da produção', 'seconds': 'duração', 'short_seconds': 'duração do short',
              'short_start': 'início do short', 'audio_mode': 'origem da música',
              'audio_id': 'arquivo de áudio', 'visual_id': 'imagem ou vídeo',
              'outputs': 'tipo de produção', 'quality': 'qualidade'}
    error = exc.errors()[0]
    field = next((fields[item] for item in reversed(error.get('loc', ())) if item in fields), 'dados da produção')
    return JSONResponse({'detail': f'Revise {field}. Confira os campos e tente novamente.'}, status_code=422)


@app.middleware('http')
async def local_origin(request: Request, next_handler):
    if request.method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        origin = request.headers.get('origin')
        if origin and urlparse(origin).netloc != request.headers.get('host'):
            return __import__('fastapi').responses.JSONResponse(
                {'detail': 'Abra a interface no endereço local do estúdio.'}, status_code=403)
    return await next_handler(request)


class Config(BaseModel):
    key: str = Field(default='', max_length=500)
    model: str = 'google/lyria-3-pro-preview'

    @model_validator(mode='after')
    def check(self):
        if self.model not in runtime.MODELS:
            raise ValueError('Escolha um modelo Lyria disponível no estúdio.')
        return self


class JobSpec(BaseModel):
    title: str = Field(min_length=2, max_length=100)
    outputs: list[str] = Field(min_length=1, max_length=3)
    audio_mode: str
    audio_id: uuid.UUID | None = None
    visual_id: uuid.UUID | None = None
    seconds: int = Field(ge=2, le=28800)
    short_start: int = Field(default=0, ge=0)
    short_seconds: int = Field(default=30, ge=2)
    loop_visual: bool = False
    theme: str = Field(default='', max_length=2000)
    music_brief: str = Field(default='', max_length=2000)
    quality: str = 'standard'

    @model_validator(mode='after')
    def valid_modes(self):
        from .delivery_qc import rulepack
        short_limit=next(rule['limit_s'] for rule in rulepack()['rules'] if rule['id']=='short.duration')
        if not self.outputs or len(set(self.outputs)) != len(self.outputs) or any(
                output not in ('music', 'short', 'long') for output in self.outputs):
            raise ValueError('Selecione música, short ou vídeo longo.')
        if self.audio_mode not in ('upload', 'generate'):
            raise ValueError('Escolha enviar um áudio ou gerar uma música.')
        if self.quality not in ('standard', 'high'):
            raise ValueError('Escolha a qualidade padrão ou alta.')
        if self.short_seconds>short_limit:
            raise ValueError(f'O Short pode ter até {short_limit} segundos.')
        if self.audio_mode == 'generate' and self.seconds < 10:
            raise ValueError('Música gerada precisa de pelo menos 10 segundos.')
        return self


class Create(JobSpec):
    request_id: uuid.UUID
    confirm_cost: bool = False
    quote_sha256: str = ''
    max_usd: float = Field(default=0, ge=0, le=1000)


class DeliveryCheck(BaseModel):
    filename: str = Field(min_length=1, max_length=240)
    kind: str
    title: str = Field(default='', max_length=100)
    description: str = Field(default='', max_length=5000)
    tags: list[str] = Field(default_factory=list, max_length=100)
    decisions: dict = Field(default_factory=dict)


class DeliveryFix(BaseModel):
    filename: str = Field(min_length=1, max_length=240)
    rule_id: str
    decisions: dict = Field(default_factory=dict)


class EditorialFeedback(BaseModel):
    feedback: str = Field(min_length=8, max_length=1000)


@app.get('/')
def home():
    return RedirectResponse('/local/local.html')


@app.get('/api/local/health')
def health():
    from .delivery_qc import rulepack
    short_limit=next(rule['limit_s'] for rule in rulepack()['rules'] if rule['id']=='short.duration')
    config=settings()
    return {'status': 'ok', 'ffmpeg': bool(shutil.which('ffmpeg')),
            'ffprobe': bool(shutil.which('ffprobe')),
            'key_configured': bool(config['key']), 'model': config['model'], 'data_dir': str(ROOT),
            'containerized': bool(os.getenv('LOFI_HOST_OUTPUTS')),
            'host_outputs': os.getenv('LOFI_HOST_OUTPUTS', ''),
            'short_limit_seconds':short_limit,
            'models': [{'id': key, 'name': value['name'], 'usd_per_track': value['price']}
                       for key, value in runtime.MODELS.items()]}


@app.post('/api/local/settings')
def update_settings(config: Config):
    stored = read_json(SETTINGS_FILE) if SETTINGS_FILE.is_file() else {}
    key = config.key.strip() or stored.get('key', '')
    save_json(SETTINGS_FILE, {'key': key, 'model': config.model})
    return {'key_configured': bool(key or os.getenv('OPENROUTER_API_KEY', '')), 'model': config.model}


@app.post('/api/local/upload')
async def upload(file: UploadFile = File(...), kind: str = Form(...)):
    if kind not in ('audio', 'image', 'video'):
        raise HTTPException(422, 'Escolha áudio, imagem ou vídeo.')
    suffix = Path(file.filename or '').suffix.lower()
    allowed = {'audio': {'.mp3', '.wav', '.m4a', '.flac', '.aac', '.ogg'},
               'image': {'.png', '.jpg', '.jpeg', '.webp'},
               'video': {'.mp4', '.mov', '.mkv', '.webm'}}
    if suffix not in allowed[kind]:
        raise HTTPException(422, 'Formato não reconhecido para esse tipo. Envie MP3, WAV, PNG, JPG ou MP4.')
    file_id = str(uuid.uuid4())
    path = ROOT / 'inputs' / (file_id + suffix)
    size = 0
    try:
        with path.open('xb') as stream:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > 1024**3:
                    raise ValueError('Arquivo maior que 1 GB. Comprima o arquivo e tente novamente.')
                stream.write(chunk)
        if not size:
            raise ValueError('Arquivo vazio. Escolha um arquivo com conteúdo.')
        if kind == 'image':
            from PIL import Image
            with Image.open(path) as img:
                img.verify()
            duration, streams = None, ['image']
        else:
            result = json.loads(subprocess.check_output(
                ['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)],
                timeout=30))
            streams = [item['codec_type'] for item in result['streams']]
            if kind not in streams:
                raise ValueError('O arquivo não contém ' + ('áudio.' if kind == 'audio' else 'vídeo.'))
            duration = float(result['format']['duration'])
            if duration <= 0 or duration > 24 * 3600:
                raise ValueError('A duração da mídia está inválida.')
        meta = {'id': file_id, 'kind': kind, 'name': Path(file.filename or '').name[:180],
                'stored_name': path.name, 'bytes': size,
                'duration': duration, 'streams': streams}
        save_json(ROOT / 'inputs' / (file_id + '.json'), meta)
        return meta
    except (ValueError, subprocess.CalledProcessError, json.JSONDecodeError, KeyError, OSError) as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(422, str(exc) if isinstance(exc, ValueError) else
                            'Arquivo ilegível. Converta a mídia e envie novamente.') from exc
    finally:
        await file.close()


@app.get('/api/local/inputs')
def list_inputs():
    return {'inputs': [read_json(p) for p in (ROOT / 'inputs').glob('*.json')]}


def validated(spec):
    try:
        return jobs.quote(spec)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post('/api/local/quote')
def quote(spec: JobSpec):
    return validated(spec.model_dump(mode='json'))


@app.post('/api/local/jobs')
def create(spec: Create):
    body = spec.model_dump(mode='json', exclude={'request_id', 'confirm_cost', 'quote_sha256', 'max_usd'})
    try:
        return jobs.create(body, spec.request_id, spec.confirm_cost, spec.quote_sha256, spec.max_usd)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get('/api/local/jobs')
def list_jobs():
    return {'jobs': jobs.jobs()[:40]}


@app.get('/api/local/jobs/{job_id}')
def get_job(job_id: uuid.UUID):
    try:
        return jobs.get(job_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, 'Produção não encontrada.') from exc


@app.post('/api/local/jobs/{job_id}/feedback')
def save_editorial_feedback(job_id: uuid.UUID, body: EditorialFeedback):
    try:
        job = jobs.get(job_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, 'Produção não encontrada.') from exc
    if job['status'] != 'COMPLETED' or not any(output.get('kind') == 'music' for output in job['outputs']):
        raise HTTPException(409, 'O feedback de estilo fica disponível após uma produção com música terminar.')
    feedback = body.feedback.strip()
    if len(feedback) < 8:
        raise HTTPException(422, 'Descreva o ajuste musical em pelo menos 8 caracteres.')
    from .local_harness import save_local_learning
    try:
        item = save_local_learning(ROOT, job, feedback)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    jobs.update(job, editorial_feedback=item['feedback'])
    return {'saved': True, 'detail': 'Aprendizado salvo neste Mac e usado em futuras produções de tema relacionado.'}


@app.get('/api/local/delivery-rules')
def delivery_rules():
    from .delivery_qc import rulepack
    return rulepack()


def _delivery_file(job_id, filename):
    try:
        job = jobs.get(job_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, 'Produção não encontrada.') from exc
    item = next((entry for entry in job['outputs'] if entry['filename'] == filename and entry['kind'] in ('short','long')), None)
    if not item:
        raise HTTPException(404, 'Não encontrei este vídeo nas entregas da produção.')
    path = (ROOT / 'outputs' / job['folder'] / filename).resolve()
    if path.parent != (ROOT / 'outputs' / job['folder']).resolve() or not path.is_file():
        raise HTTPException(404, 'O arquivo de vídeo não está mais disponível.')
    return job, item, path


@app.get('/api/local/jobs/{job_id}/delivery-check/{filename}')
def saved_delivery_check(job_id: uuid.UUID, filename: str):
    job, item, path = _delivery_file(job_id, filename)
    report_path = path.parent / ('delivery-check-' + hashlib.sha256(filename.encode()).hexdigest()[:12] + '.json')
    if not report_path.is_file():
        raise HTTPException(404, 'Este vídeo ainda não foi verificado.')
    report = read_json(report_path)
    from .delivery_qc import invalidate_if_changed
    return invalidate_if_changed(report, path)


@app.post('/api/local/jobs/{job_id}/delivery-check')
def run_delivery_check(job_id: uuid.UUID, body: DeliveryCheck):
    job, item, path = _delivery_file(job_id, body.filename)
    if body.kind != item['kind']:
        raise HTTPException(422, 'O formato selecionado não corresponde ao arquivo produzido.')
    try:
        from .delivery_qc import check
        report = check(path, body.kind, body.title or job['title'], body.description, body.tags, body.decisions)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(503 if isinstance(exc, RuntimeError) else 422, str(exc)) from None
    report_path = path.parent / ('delivery-check-' + hashlib.sha256(body.filename.encode()).hexdigest()[:12] + '.json')
    save_json(report_path, report)
    return report | {'stale':False}


@app.post('/api/local/jobs/{job_id}/delivery-fix')
def fix_delivery(job_id: uuid.UUID, body: DeliveryFix):
    job, item, source = _delivery_file(job_id, body.filename)
    from .delivery_qc import check, rulepack
    if body.rule_id not in ('audio.loudness','short.duration'):
        raise HTTPException(422, 'Esta pendência exige edição manual; o arquivo original será preservado.')
    pack=rulepack(); by_id={rule['id']:rule for rule in pack['rules']}
    output=source.with_name('corrigido_'+source.name)
    if output.exists():
        output=source.with_name('corrigido_'+uuid.uuid4().hex[:8]+'_'+source.name)
    partial=output.with_name(output.stem+'.partial'+output.suffix)
    if body.rule_id=='audio.loudness':
        args=['ffmpeg','-nostdin','-v','error','-y','-i',str(source),'-af',
              f"loudnorm=I={by_id['audio.loudness']['target_lufs']}:TP={by_id['audio.true_peak']['target_dbtp']}",
              '-c:v','copy','-c:a','aac','-b:a',str(by_id['audio.bitrate']['target_bps']),'-ar',
              str(by_id['audio.sample_rate']['target_hz']),str(partial)]
    else:
        args=['ffmpeg','-nostdin','-v','error','-y','-i',str(source),'-t',
              str(by_id['short.duration']['limit_s']),'-c','copy',str(partial)]
    try:
        proc=subprocess.run(args,capture_output=True,text=True,timeout=600)
        if proc.returncode or not partial.is_file() or not partial.stat().st_size:
            raise RuntimeError('A correção automática falhou; o original foi preservado. Confira o log e tente editar o arquivo manualmente.')
        os.replace(partial,output)
        try:
            fixed=check(output,item['kind'],job['title'],decisions=body.decisions)
        except (RuntimeError,ValueError) as exc:
            output.unlink(missing_ok=True)
            raise RuntimeError('A nova medição falhou; o arquivo original foi preservado. '+str(exc)) from None
        jobs.add_output(job,output,item['kind'],body.filename)
        report_path=output.parent/('delivery-check-'+hashlib.sha256(output.name.encode()).hexdigest()[:12]+'.json')
        save_json(report_path,fixed)
        with (ROOT/'logs'/(str(job_id)+'.log')).open('a') as log:
            log.write(f"Correção {body.rule_id}; saída {output.name}; nova medição {fixed['verdict']}; SHA-256 {fixed['sha256']}\n")
        return fixed | {'stale':False,'output_filename':output.name}
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(503,'A correção excedeu 10 minutos. O original foi preservado.') from exc
    except FileNotFoundError as exc:
        raise HTTPException(503,'FFmpeg não está instalado. No Mac: brew install ffmpeg.') from exc
    except RuntimeError as exc:
        raise HTTPException(422,str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422,'O arquivo não pôde ser medido após a correção. O original foi preservado.') from exc
    finally:
        partial.unlink(missing_ok=True)


@app.post('/api/local/jobs/{job_id}/cancel')
def cancel(job_id: uuid.UUID):
    try:
        return jobs.cancel(job_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, 'Produção não encontrada.') from exc


@app.get('/api/local/jobs/{job_id}/files/{filename}')
def download(job_id: uuid.UUID, filename: str, preview: bool = False):
    try:
        job = jobs.get(job_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, 'Produção não encontrada.') from exc
    if filename not in {item['filename'] for item in job['outputs']}:
        raise HTTPException(404, 'Arquivo ainda não está pronto.')
    path = ROOT / 'outputs' / job['folder'] / filename
    return FileResponse(path, filename=filename, content_disposition_type='inline' if preview else 'attachment')


@app.get('/api/local/jobs/{job_id}/log')
def job_log(job_id: uuid.UUID):
    get_job(job_id)
    path = ROOT / 'logs' / (str(job_id) + '.log')
    if not path.is_file():
        raise HTTPException(404, 'O log ainda não foi criado.')
    return FileResponse(path, media_type='text/plain')


@app.post('/api/local/jobs/{job_id}/open-folder')
def open_folder(job_id: uuid.UUID):
    try:
        job = jobs.get(job_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, 'Produção não encontrada.') from exc
    folder = ROOT / 'outputs' / job['folder']
    if not folder.is_dir():
        raise HTTPException(404, 'Pasta da produção não encontrada. Confira local-data/outputs.')
    if not shutil.which('open'):
        raise HTTPException(503, 'Abra a pasta local-data/outputs no gerenciador de arquivos deste computador.')
    try:
        subprocess.run(['open', str(folder)], check=True, capture_output=True, timeout=10)
    except (subprocess.SubprocessError, OSError) as exc:
        raise HTTPException(503, 'Não consegui abrir o Finder. Abra a pasta ' + str(folder)) from exc
    return {'detail': 'Pasta aberta no Finder.'}


DIST = BASE / 'web' / 'app'
if DIST.is_dir():
    app.mount('/static/app', StaticFiles(directory=DIST), name='local-assets')
    app.mount('/local', StaticFiles(directory=DIST, html=True), name='local-app')
