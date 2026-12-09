"""Local file workflow. One durable queue, one worker, existing media engines."""
import json
import logging
import math
import os
import re
import shutil
import subprocess
import threading
import time
import unicodedata
import uuid
from pathlib import Path

from . import provider, runtime
from .audio_mix import mix, estimated_tracks, coverage
from .music_direction import composition_request
from .timeline_compositor import file_hash, measure
from .visual_workshop import digest

log = logging.getLogger("lofi.local")
ACTIVE = {"QUEUED", "RUNNING"}


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("x", encoding="utf-8") as stream:
            os.chmod(temp, 0o600)
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def read_json(path):
    return json.loads(Path(path).read_text())


def slug(value):
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:60] or "producao"


def run_media(args, log_path, cancelled, seconds):
    """Record diagnostics and bound/cancel every local encoder process."""
    if cancelled():
        raise InterruptedError("Produção cancelada.")
    with Path(log_path).open("a") as stream:
        process = subprocess.Popen(
            ["ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y", *args],
            stdout=subprocess.DEVNULL, stderr=stream,
        )
        started = time.monotonic()
        try:
            while process.poll() is None:
                if cancelled():
                    raise InterruptedError("Produção cancelada.")
                if time.monotonic() - started > max(600, seconds * 30):
                    raise TimeoutError("Renderização excedeu o prazo. Consulte o log e reduza a duração.")
                time.sleep(0.15)
            if process.returncode:
                raise ValueError("FFmpeg falhou ao processar a mídia. Abra o log desta produção.")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


class LocalJobs:
    def __init__(self, root, settings):
        self.root = Path(root)
        self.settings = settings
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.thread = None
        self.cancelled = set()
        for name in ("inputs", "jobs", "outputs", "logs"):
            (self.root / name).mkdir(parents=True, exist_ok=True)

    def jobs(self):
        rows = []
        for path in (self.root / "jobs").glob("*.json"):
            try:
                rows.append(read_json(path))
            except (OSError, ValueError):
                log.error("Registro ilegível: %s", path.name)
        return sorted(rows, key=lambda j: j["created_at"], reverse=True)

    def get(self, job_id):
        return read_json(self.root / "jobs" / (str(uuid.UUID(str(job_id))) + ".json"))

    def update(self, job, **values):
        with self.lock:
            job.update(values, updated_at=time.time())
            save_json(self.root / "jobs" / (job["id"] + ".json"), job)

    def start(self):
        for job in self.jobs():
            if job["status"] in ACTIVE or job.get("request_pending"):
                values = {"request_pending": False}
                if job["status"] in ACTIVE:
                    values.update(status="INTERRUPTED",
                                  detail="O estúdio foi encerrado. As composições concluídas foram preservadas.")
                if job.get("request_pending") and job.get("current_generation"):
                    failed = job["current_generation"] | {"uncertain_cost": True}
                    values["failed_generation"] = failed
                    values["failed_generations"] = [*job.get("failed_generations", []), failed]
                self.update(job, **values)
        self.thread = threading.Thread(target=self.work, name="local-media-worker", daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        self.wake.set()
        if self.thread:
            self.thread.join(timeout=5)

    def input(self, asset_id):
        uid = str(uuid.UUID(str(asset_id)))
        meta = read_json(self.root / "inputs" / (uid + ".json"))
        path = self.root / "inputs" / meta["stored_name"]
        if not path.is_file():
            raise ValueError("Arquivo de entrada ausente. Envie o arquivo novamente.")
        return path, meta

    def validate(self, spec):
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            raise ValueError("FFmpeg ausente. No Mac, execute brew install ffmpeg e reinicie o estúdio.")
        audio, visual = None, None
        if spec.get("audio_id"):
            audio = self.input(spec["audio_id"])[1]
            if "audio" not in audio["streams"]:
                raise ValueError("Escolha um arquivo que contenha áudio.")
        if spec.get("visual_id"):
            visual = self.input(spec["visual_id"])[1]
            if visual["kind"] not in ("image", "video"):
                raise ValueError("Escolha uma imagem ou um vídeo para o visual.")
        seconds = spec["seconds"]
        outputs = spec["outputs"]
        if "short" in outputs and spec["short_start"] + spec["short_seconds"] > seconds + .01:
            raise ValueError("O início e a duração do short precisam caber na produção.")
        if outputs == ["short"] and seconds > 180:
            raise ValueError("Um short isolado pode ter até 180 segundos.")
        if any(kind in outputs for kind in ("short", "long")):
            if not visual:
                raise ValueError("Envie uma imagem ou um vídeo para produzir o vídeo.")
            visual_required = (spec["short_start"] + spec["short_seconds"]
                               if outputs == ["short"] else seconds)
            if visual["kind"] == "video" and visual["duration"] + .05 < visual_required and not spec["loop_visual"]:
                raise ValueError("O vídeo é mais curto que a produção. Ative repetir visual ou reduza a duração.")
        if spec["audio_mode"] == "generate":
            if len(spec["music_brief"].strip()) < 5:
                raise ValueError("Descreva o estilo, os instrumentos e o clima da música.")
            if not self.settings()["key"]:
                raise ValueError("Configure sua chave OpenRouter em Ajustes.")
        else:
            source_audio = audio or visual
            if not source_audio or "audio" not in source_audio["streams"]:
                raise ValueError("Envie um áudio ou um vídeo com trilha sonora.")
            if source_audio["duration"] + .05 < seconds:
                raise ValueError("O áudio não cobre a duração escolhida. Reduza a duração ou envie uma trilha maior.")
        estimate_bytes = seconds * (48000 * 8 + 1800000) + 256 * 1024**2
        if shutil.disk_usage(self.root).free < estimate_bytes:
            raise ValueError("Espaço insuficiente no disco. Libere espaço ou reduza a duração.")
        return spec

    def quote(self, spec):
        self.validate(spec)
        config = self.settings()
        typical = runtime.MODELS[config["model"]]["seconds"] or 120
        count = estimated_tracks(spec["seconds"], 1.5, typical) if spec["audio_mode"] == "generate" else 0
        price = float(runtime.MODELS[config["model"]]["price"])
        return {"tracks": count, "estimated_usd": round(count * price, 4),
                "model": config["model"], "spec_sha256": digest({'spec': spec, 'model': config["model"]}),
                "price_note": "Estimativa do catálogo do projeto. O provedor pode variar a duração e o custo."}

    def create(self, spec, request_id, confirmed, quoted_sha, max_usd):
        with self.lock:
            request_id = str(uuid.UUID(str(request_id)))
            path = self.root / "jobs" / (request_id + ".json")
            if path.exists():
                job = self.get(request_id)
                if job["spec"] != spec:
                    raise ValueError("Este pedido já foi usado para outra produção. Atualize a página.")
                return job
            quote = self.quote(spec)
            if quote["tracks"] and (not confirmed or quoted_sha != quote["spec_sha256"] or
                                   max_usd < quote["estimated_usd"]):
                raise ValueError("Confira a estimativa e confirme o custo antes de gerar.")
            if any(j["status"] in ACTIVE for j in self.jobs()):
                raise ValueError("Já há uma produção em andamento. Aguarde ou cancele antes de iniciar outra.")
            stamp = time.strftime("%Y-%m-%d")
            folder = f"{stamp}_{slug(spec['title'])}_{request_id[:8]}"
            job = {"id": request_id, "title": spec["title"], "spec": spec, "quote": quote,
                   "folder": folder, "status": "QUEUED", "detail": "Produção na fila.",
                   "created_at": time.time(), "outputs": [], "generations": [],
                   "reserved_usd": quote["estimated_usd"], "reported_usd": 0,
                   "authorized_attempts": quote["tracks"], "request_pending": False,
                   "resume_request_ids": []}
            (self.root / "outputs" / folder).mkdir()
            self.update(job)
            self.wake.set()
            return job

    def resume_quote(self, job_id):
        job = self.get(job_id)
        if job["status"] not in ("FAILED", "INTERRUPTED"):
            raise ValueError("Esta produção não está disponível para retomada segura.")
        if job["spec"]["audio_mode"] == "upload":
            source_id = job["spec"].get("audio_id") or job["spec"].get("visual_id")
            self.input(source_id)
            snapshot = {"job_id": job["id"], "source_id": source_id, "additional_calls": 0,
                        "additional_usd": 0, "authorized_attempts": job.get("authorized_attempts", 0)}
            return snapshot | {"quote_sha256": digest(snapshot), "preserved_tracks": 0,
                               "needed_calls": 0, "uncertain_attempt": False, "attempts": []}
        folder = self.root / "outputs" / job["folder"]
        generations = sorted(job.get("generations", []), key=lambda item: item["sequence"])
        usable = []
        for item in generations:
            filename = item.get("filename", "")
            path = folder / filename
            if not filename or Path(filename).name != filename or not path.is_file() or file_hash(path) != item.get("sha256"):
                raise ValueError("Uma composição salva está ausente ou foi alterada. A retomada está bloqueada para evitar nova cobrança.")
            quality_path = folder / f"qualidade-{item['sequence']:02}.json"
            if quality_path.is_file() and read_json(quality_path).get("status") == "REJECT":
                continue
            master_path = folder / f"master-{item['sequence']:02}.flac"
            if (master_path.is_file() and item.get("master_sha256") and
                    file_hash(master_path) != item["master_sha256"]):
                raise ValueError("Uma composição masterizada foi alterada. A retomada está bloqueada para evitar perda de qualidade.")
            source = master_path if master_path.is_file() else path
            duration, _ = measure(source, "audio")
            usable.append({"sequence": item["sequence"], "sha256": file_hash(path),
                           "master_sha256": file_hash(master_path) if master_path.is_file() else None,
                           "seconds": duration})
        target = job["spec"]["seconds"]
        fade = 1.5
        completed_coverage = coverage(sum(item["seconds"] for item in usable), len(usable), fade)
        mixed = folder / "trilha-mixada.mp3"
        receipt_path = folder / "mixagem.json"
        if mixed.is_file() and receipt_path.is_file():
            if read_json(receipt_path).get("sha256") != file_hash(mixed):
                raise ValueError("A trilha mixada foi alterada. Confira os arquivos antes de retomar.")
            completed_coverage = target
        remaining = max(0, target - completed_coverage)
        typical = runtime.MODELS[job["quote"]["model"]]["seconds"] or 120
        needed_calls = max(1, math.ceil((remaining - fade) / (typical - fade))) if remaining else 0
        failures = job.get("failed_generations") or ([job["failed_generation"]] if job.get("failed_generation") else [])
        failed = failures[-1] if failures else {}
        attempts = {item["sequence"] for item in generations}
        attempts.update(item["sequence"] for item in failures if item.get("sequence"))
        authorized_attempts = job.get("authorized_attempts", job["quote"]["tracks"])
        already_authorized = max(0, authorized_attempts - len(attempts))
        additional_calls = max(0, needed_calls - already_authorized)
        unit_price = (float(job["quote"]["estimated_usd"]) / job["quote"]["tracks"]
                      if job["quote"]["tracks"] else 0)
        additional_usd = round(additional_calls * unit_price, 4)
        snapshot = {"job_id": job["id"], "completed": usable, "failed": failed,
                    "attempts": sorted(attempts), "failures": failures, "needed_calls": needed_calls,
                    "additional_calls": additional_calls, "additional_usd": additional_usd,
                    "authorized_attempts": authorized_attempts}
        return snapshot | {"quote_sha256": digest(snapshot), "preserved_tracks": len(usable),
                           "uncertain_attempt": bool(failed.get("uncertain_cost"))}

    def resume(self, job_id, request_id, confirmed, quote_sha, max_usd):
        with self.lock:
            job = self.get(job_id)
            request_id = str(uuid.UUID(str(request_id)))
            if request_id in job.get("resume_request_ids", []):
                return job
            quote = self.resume_quote(job_id)
            if quote["quote_sha256"] != quote_sha or max_usd != quote["additional_usd"]:
                raise ValueError("A cotação de retomada mudou. Revise o teto atualizado antes de continuar.")
            if quote["additional_usd"] and not confirmed:
                raise ValueError("Confirme o custo adicional antes de retomar.")
            if any(item["status"] in ACTIVE for item in self.jobs()):
                raise ValueError("Já há uma produção em andamento. Aguarde antes de retomar outra.")
            authorized = max(quote["authorized_attempts"],
                             max(quote["attempts"], default=0) + quote["needed_calls"])
            job["resume_request_ids"] = [*job.get("resume_request_ids", []), request_id]
            self.update(job, status="QUEUED", detail="Retomada autorizada. As composições salvas serão reaproveitadas.",
                        authorized_attempts=authorized,
                        reserved_usd=round(job.get("reserved_usd", 0) + quote["additional_usd"], 4))
            self.wake.set()
            return job

    def cancel(self, job_id):
        with self.lock:
            job = self.get(job_id)
            if job["status"] in ACTIVE:
                self.cancelled.add(job["id"])
                if job["status"] == "QUEUED":
                    self.update(job, status="CANCELLED", detail="Produção cancelada.")
                else:
                    self.update(job, detail="Cancelando. Uma chamada enviada ao provedor pode ser cobrada.")
            return job

    def work(self):
        while not self.stop.is_set():
            self.wake.wait(timeout=1)
            self.wake.clear()
            for job in reversed(self.jobs()):
                if job["status"] != "QUEUED" or self.stop.is_set():
                    continue
                self.execute(job)

    def execute(self, job):
        folder = self.root / "outputs" / job["folder"]
        log_path = self.root / "logs" / (job["id"] + ".log")
        spec = job["spec"]
        cancelled = lambda: self.stop.is_set() or job["id"] in self.cancelled
        def stage(detail):
            if cancelled():
                raise InterruptedError("Produção cancelada.")
            self.update(job, detail=detail)
            with log_path.open("a") as stream:
                stream.write(time.strftime("%H:%M:%S ") + detail + "\n")
        try:
            self.update(job, status="RUNNING")
            stage("Conferindo os arquivos de entrada.")
            self.validate(spec)
            audio = None
            if spec["audio_mode"] == "generate":
                audio = self.generate(job, folder, stage, cancelled)
            else:
                source_id = spec.get("audio_id") or spec.get("visual_id")
                audio, _ = self.input(source_id)
            name = slug(spec["title"])
            # An intermediate soundtrack also supplies all requested videos.
            music = folder / f"musica_{name}.mp3"
            if not music.exists():
                stage("Preparando a trilha.")
                partial = folder / "musica.partial.mp3"
                run_media(["-i", str(audio), "-map", "0:a:0", "-vn", "-t", str(spec["seconds"]),
                           "-c:a", "libmp3lame", "-b:a", "256k", str(partial)],
                          log_path, cancelled, spec["seconds"])
                duration, _ = measure(partial, "audio")
                if abs(duration - spec["seconds"]) > .2:
                    raise ValueError("O áudio final não cobre a duração solicitada.")
                os.replace(partial, music)
            if "music" in spec["outputs"]:
                self.add_output(job, music, "music", audio.name)
            from .video_export import render_local
            long_path = None
            if "long" in spec["outputs"]:
                stage("Renderizando o vídeo longo.")
                visual, meta = self.input(spec["visual_id"])
                long_path = folder / f"video-longo_{name}.mp4"
                render_local(visual, music, long_path, spec["seconds"], False, 0,
                             meta["kind"] == "image", spec["loop_visual"], cancelled,
                             log_path, spec["quality"])
                self.add_output(job, long_path, "long", visual.name)
            if "short" in spec["outputs"]:
                stage("Renderizando o short.")
                if long_path:
                    visual, is_image, loop = long_path, False, False
                else:
                    visual, meta = self.input(spec["visual_id"])
                    is_image, loop = meta["kind"] == "image", spec["loop_visual"]
                short = folder / f"short_{name}.mp4"
                render_local(visual, music, short, spec["short_seconds"], True,
                             spec["short_start"], is_image, loop, cancelled,
                             log_path, spec["quality"])
                self.add_output(job, short, "short", (long_path or visual).name)
            stage("Conferindo a entrega.")
            save_json(folder / "producao.json", job)
            self.update(job, status="COMPLETED", detail="Pronto. Ouça ou assista aos arquivos abaixo.")
            save_json(folder / "producao.json", job)
        except InterruptedError as exc:
            failed = job.get("failed_generation")
            if job.get("request_pending") and job.get("current_generation"):
                failed = job["current_generation"] | {"uncertain_cost": True}
                job["failed_generations"] = [*job.get("failed_generations", []), failed]
            self.update(job, status="CANCELLED", detail=str(exc), request_pending=False,
                        failed_generation=failed)
        except Exception as exc:
            # Never include provider headers, credentials or request bodies in logs.
            detail = str(exc) if isinstance(exc, (ValueError, RuntimeError, TimeoutError)) else (
                "Falha ao processar a produção. Confira os arquivos, o espaço em disco e o log.")
            if isinstance(exc, provider.PartialGenerationError):
                (folder / "geracao-parcial.mp3").write_bytes(exc.buf)
                detail = "OpenRouter interrompeu a resposta. O áudio parcial foi preservado. Confira o consumo antes de iniciar outra geração."
            failed = job.get("failed_generation")
            if job.get("request_pending") and job.get("current_generation"):
                failed = job["current_generation"] | {"uncertain_cost": True}
                if isinstance(exc, provider.PartialGenerationError):
                    partial_path = folder / "geracao-parcial.mp3"
                    failed |= {"reported_usd": str(exc.cost) if exc.cost is not None else None,
                               "generation_id": exc.generation_id,
                               "partial_filename": partial_path.name,
                               "partial_sha256": file_hash(partial_path) if partial_path.is_file() else None}
                job["failed_generations"] = [*job.get("failed_generations", []), failed]
            self.update(job, status="FAILED", detail=detail, request_pending=False,
                        failed_generation=failed)
            log.error("Produção %s falhou (%s)", job["id"], type(exc).__name__)
            with log_path.open("a") as stream:
                stream.write(type(exc).__name__ + ": " + detail + "\n")
        finally:
            for partial in folder.glob("*.partial.*"):
                partial.unlink(missing_ok=True)
            save_json(folder / "producao.json", job)

    def add_output(self, job, path, kind, source):
        if any(item["filename"] == path.name for item in job["outputs"]):
            return
        result = {"kind": kind, "filename": path.name, "source": source,
                  "sha256": file_hash(path), "bytes": path.stat().st_size}
        self.update(job, outputs=[*job["outputs"], result])

    def generate(self, job, folder, stage, cancelled):
        config = self.settings()
        spec = job["spec"]
        plan = {"title": spec["title"], "theme": spec["theme"], "music_brief": spec["music_brief"],
                "recipe": {"music": {"style_id": "custom"}}}
        output = folder / "trilha-mixada.mp3"
        receipt_path = folder / "mixagem.json"
        if output.is_file() and receipt_path.is_file():
            if read_json(receipt_path).get("sha256") == file_hash(output):
                return output
            raise ValueError("A trilha mixada foi alterada. Nenhuma nova chamada foi enviada.")
        files = []
        durations = []
        from .quality_gate import analyze, master
        for entry in sorted(job.get("generations", []), key=lambda item: item["sequence"]):
            raw_path = folder / entry["filename"]
            if not raw_path.is_file() or file_hash(raw_path) != entry.get("sha256"):
                raise ValueError("Uma composição salva está ausente ou foi alterada. Nenhuma nova chamada foi enviada.")
            quality_path = folder / f"qualidade-{entry['sequence']:02}.json"
            before = read_json(quality_path) if quality_path.is_file() else analyze(
                raw_path.read_bytes(), model=job["quote"]["model"])
            if before["status"] == "REJECT":
                continue
            if not quality_path.is_file():
                save_json(quality_path, before)
            path = folder / f"master-{entry['sequence']:02}.flac"
            if not path.is_file():
                mastered, report = master(raw_path.read_bytes(), before)
                path.write_bytes(mastered)
                save_json(folder / f"master-{entry['sequence']:02}.json", report)
            duration, _ = measure(path, "audio")
            files.append(path)
            durations.append(duration)
            entry.update(master_filename=path.name, master_sha256=file_hash(path), seconds=duration)
            self.update(job, generations=job["generations"])
            if coverage(sum(durations), len(files), 1.5) >= spec["seconds"]:
                break
        attempts = [item["sequence"] for item in job.get("generations", [])]
        attempts.extend(item["sequence"] for item in job.get("failed_generations", []) if item.get("sequence"))
        if not job.get("failed_generations") and job.get("failed_generation", {}).get("sequence"):
            attempts.append(job["failed_generation"]["sequence"])
        sequence = max(attempts, default=0) + 1
        attempt_limit = job.get("authorized_attempts", job["quote"]["tracks"])
        while coverage(sum(durations), len(files), 1.5) < spec["seconds"] and sequence <= attempt_limit:
            stage(f"Gerando composição {sequence} de até {job['quote']['tracks']}.")
            request = composition_request(plan, sequence)
            prompt_path = folder / f"pedido-musical-{sequence:02}.txt"
            prompt_path.write_text(request["prompt"])
            pending = {"sequence": sequence, "model": job["quote"]["model"],
                       "direction_sha256": digest(plan), "prompt_sha256": file_hash(prompt_path)}
            self.update(job, request_pending=True, current_generation=pending)
            raw, generation_id, cost = provider.generate_with_key(
                request["prompt"], job["quote"]["model"], config["key"])
            raw_path = folder / f"original-{sequence:02}.mp3"
            raw_path.write_bytes(raw)
            entry = pending | {"id": generation_id, "reported_usd": str(cost) if cost is not None else None,
                               "filename": raw_path.name, "sha256": file_hash(raw_path)}
            self.update(job, request_pending=False, generations=[*job["generations"], entry],
                        reported_usd=job["reported_usd"] + float(cost or 0))
            if cancelled():
                raise InterruptedError("Produção cancelada. A composição recebida foi preservada.")
            before = analyze(raw, model=job["quote"]["model"])
            save_json(folder / f"qualidade-{sequence:02}.json", before)
            if before["status"] == "REJECT":
                raise ValueError("A composição falhou na análise de áudio. Confira o relatório de qualidade e o consumo do OpenRouter.")
            mastered, report = master(raw, before)
            path = folder / f"master-{sequence:02}.flac"
            path.write_bytes(mastered)
            save_json(folder / f"master-{sequence:02}.json", report)
            duration, _ = measure(path, "audio")
            files.append(path)
            durations.append(duration)
            entry.update(master_filename=path.name, master_sha256=file_hash(path), seconds=duration)
            self.update(job, generations=job["generations"])
            if coverage(sum(durations), len(files), 1.5) >= spec["seconds"]:
                break
            sequence += 1
        if coverage(sum(durations), len(files), 1.5) < spec["seconds"]:
            raise ValueError("O provedor entregou menos áudio que a duração solicitada. As composições estão na pasta da produção. Use-as como entrada e reduza a duração.")
        stage("Montando a trilha com as composições geradas.")
        receipt = mix(files, output, 1.5, spec["seconds"])
        save_json(folder / "mixagem.json", receipt)
        return output
