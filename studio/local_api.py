"""Local browser entry point. No cloud database or containers required."""
import json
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
    short_seconds: int = Field(default=30, ge=2, le=180)
    loop_visual: bool = False
    theme: str = Field(default='', max_length=2000)
    music_brief: str = Field(default='', max_length=2000)
    quality: str = 'standard'

    @model_validator(mode='after')
    def valid_modes(self):
        if not self.outputs or len(set(self.outputs)) != len(self.outputs) or any(
                output not in ('music', 'short', 'long') for output in self.outputs):
            raise ValueError('Selecione música, short ou vídeo longo.')
        if self.audio_mode not in ('upload', 'generate'):
            raise ValueError('Escolha enviar um áudio ou gerar uma música.')
        if self.quality not in ('standard', 'high'):
            raise ValueError('Escolha a qualidade padrão ou alta.')
        if self.audio_mode == 'generate' and self.seconds < 10:
            raise ValueError('Música gerada precisa de pelo menos 10 segundos.')
        return self


class Create(JobSpec):
    request_id: uuid.UUID
    confirm_cost: bool = False
    quote_sha256: str = ''
    max_usd: float = Field(default=0, ge=0, le=1000)


@app.get('/')
def home():
    return RedirectResponse('/local/local.html')


@app.get('/api/local/health')
def health():
    return {'status': 'ok', 'ffmpeg': bool(shutil.which('ffmpeg')),
            'ffprobe': bool(shutil.which('ffprobe')),
            'key_configured': bool(settings()['key']), 'data_dir': str(ROOT),
            'containerized': bool(os.getenv('LOFI_HOST_OUTPUTS')),
            'host_outputs': os.getenv('LOFI_HOST_OUTPUTS', ''),
            'models': [{'id': key, 'name': value['name'], 'usd_per_track': value['price']}
                       for key, value in runtime.MODELS.items()]}


@app.post('/api/local/settings')
def update_settings(config: Config):
    current = settings()
    key = config.key.strip() or current['key']
    save_json(SETTINGS_FILE, {'key': key, 'model': config.model})
    return {'key_configured': bool(key), 'model': config.model}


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
