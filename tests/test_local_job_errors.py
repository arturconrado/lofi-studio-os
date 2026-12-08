import time
import uuid

from studio.local_jobs import LocalJobs


def test_provider_failure_clears_pending_request(tmp_path, monkeypatch):
    jobs = LocalJobs(tmp_path, lambda: {})
    job_id = str(uuid.uuid4())
    folder_name = 'job'
    (tmp_path / 'outputs' / folder_name).mkdir()
    job = {'id': job_id, 'title': 'Teste', 'status': 'QUEUED', 'created_at': time.time(),
           'folder': folder_name, 'spec': {'outputs': [], 'audio_mode': 'generate'}, 'outputs': []}
    monkeypatch.setattr(jobs, 'validate', lambda spec: None)

    def fail_during_provider(*args):
        jobs.update(job, request_pending=True)
        raise RuntimeError('OpenRouter HTTP 502')

    monkeypatch.setattr(jobs, 'generate', fail_during_provider)
    jobs.execute(job)

    assert job['status'] == 'FAILED'
    assert job['request_pending'] is False
