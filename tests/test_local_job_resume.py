import time
import uuid

import pytest

from studio import local_jobs
from studio.local_jobs import LocalJobs, save_json
from studio.timeline_compositor import file_hash


def _job(root, seconds, tracks, price, completed, failures):
    folder = root / "outputs" / "resume-test"
    folder.mkdir(parents=True)
    generations = []
    for sequence in completed:
        raw = folder / f"original-{sequence:02}.mp3"
        raw.write_bytes(f"raw-{sequence}".encode())
        master = folder / f"master-{sequence:02}.flac"
        master.write_bytes(f"master-{sequence}".encode())
        generations.append({"sequence": sequence, "filename": raw.name, "sha256": file_hash(raw)})
    job = {"id": str(uuid.uuid4()), "title": "Resume", "status": "FAILED", "detail": "provider failed",
           "created_at": time.time(), "folder": folder.name,
           "spec": {"title": "Resume", "theme": "lo-fi", "music_brief": "Instrumental lo-fi",
                    "audio_mode": "generate", "seconds": seconds},
           "quote": {"tracks": tracks, "estimated_usd": tracks * price,
                     "model": "google/lyria-3-pro-preview"},
           "generations": generations, "failed_generations": failures,
           "failed_generation": failures[-1] if failures else {},
           "authorized_attempts": tracks, "reserved_usd": tracks * price,
           "reported_usd": 0, "outputs": [], "resume_request_ids": []}
    save_json(root / "jobs" / f"{job['id']}.json", job)
    return job, folder


def test_resume_quote_reuses_checkpoints_and_skips_uncertain_call(tmp_path, monkeypatch):
    jobs = LocalJobs(tmp_path, lambda: {})
    failure = {"sequence": 10, "uncertain_cost": True}
    job, _ = _job(tmp_path, 4860, 41, .08, range(1, 10), [failure])
    monkeypatch.setattr(local_jobs, "measure", lambda path, kind: (120, {}))

    quote = jobs.resume_quote(job["id"])

    assert quote["preserved_tracks"] == 9
    assert quote["attempts"] == list(range(1, 11))
    assert quote["needed_calls"] == 32
    assert quote["additional_calls"] == 1
    assert quote["additional_usd"] == .08
    assert quote["uncertain_attempt"] is True

    with pytest.raises(ValueError, match="Confirme o custo adicional"):
        jobs.resume(job["id"], uuid.uuid4(), False, quote["quote_sha256"], .08)
    resumed = jobs.resume(job["id"], uuid.uuid4(), True, quote["quote_sha256"], .08)
    assert resumed["status"] == "QUEUED"
    assert resumed["authorized_attempts"] == 42
    assert resumed["reserved_usd"] == 3.36


def test_generate_reuses_saved_tracks_and_starts_after_uncertain_attempt(tmp_path, monkeypatch):
    jobs = LocalJobs(tmp_path, lambda: {"key": "test"})
    failure = {"sequence": 2, "uncertain_cost": True}
    job, folder = _job(tmp_path, 250, 2, .08, [1], [failure])
    job["status"] = "QUEUED"
    job["authorized_attempts"] = 4
    sequences = []

    monkeypatch.setattr(local_jobs, "measure", lambda path, kind: (120, {}))
    monkeypatch.setattr(local_jobs, "composition_request", lambda plan, sequence: {"prompt": f"sequence {sequence}"})
    monkeypatch.setattr(local_jobs.provider, "generate_with_key",
                        lambda prompt, model, key: (sequences.append(int(prompt.split()[-1])) or b"raw-new", "gen", .08))
    monkeypatch.setattr("studio.quality_gate.analyze", lambda raw, model: {"status": "PASS"})
    monkeypatch.setattr("studio.quality_gate.master", lambda raw, report: (b"master-new", {}))

    def mix(files, output, fade, target):
        output.write_bytes(b"mixed")
        return {"sha256": file_hash(output)}

    monkeypatch.setattr(local_jobs, "mix", mix)
    audio = jobs.generate(job, folder, lambda detail: None, lambda: False)

    assert sequences == [3, 4]
    assert (folder / "original-01.mp3").read_bytes() == b"raw-1"
    assert audio.read_bytes() == b"mixed"


@pytest.mark.parametrize(("status", "recovered_status"), [("RUNNING", "INTERRUPTED"), ("FAILED", "FAILED")])
def test_start_marks_inflight_provider_request_uncertain(tmp_path, status, recovered_status):
    jobs = LocalJobs(tmp_path, lambda: {})
    folder = tmp_path / "outputs" / "inflight"
    folder.mkdir()
    job = {"id": str(uuid.uuid4()), "title": "In flight", "status": status,
           "created_at": time.time(), "folder": folder.name, "spec": {"audio_mode": "generate"},
           "outputs": [], "request_pending": True,
           "current_generation": {"sequence": 7, "prompt_sha256": "abc"}, "generations": []}
    save_json(tmp_path / "jobs" / f"{job['id']}.json", job)

    jobs.start()
    jobs.close()

    recovered = jobs.get(job["id"])
    assert recovered["status"] == recovered_status
    assert recovered["request_pending"] is False
    assert recovered["failed_generation"] == {"sequence": 7, "prompt_sha256": "abc", "uncertain_cost": True}
    assert recovered["failed_generations"] == [recovered["failed_generation"]]
