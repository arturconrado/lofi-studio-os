import base64
import json
import pytest
from studio import provider


def test_parse_message_audio():
    expected=b'RIFFabcdWAVE'
    message={'choices':[{'message':{'audio':{'data':base64.b64encode(expected).decode()}}}]}
    assert provider.collect_stream(['data: '+json.dumps(message),'data: [DONE]'])[0]==expected


def test_parse_data_uri():
    assert provider.decode_chunk('data:audio/mpeg;base64,'+base64.b64encode(b'ID3abcd').decode())==b'ID3abcd'


def test_reject_text_only():
    with pytest.raises(provider.PartialGenerationError):
        provider.collect_stream(['data: '+json.dumps({'choices':[{'message':{'content':'Hello'}}]}),'data: [DONE]'])


def test_paid_block(monkeypatch):
    monkeypatch.setattr(provider.runtime,'settings',lambda:{'enabled':False})
    monkeypatch.setattr(provider.runtime,'key',lambda:pytest.fail('Disabled generation must not access a key'))
    with pytest.raises(RuntimeError,match='desativada'):
        provider.generate('music','google/lyria-3-pro-preview')


def test_http_error_includes_safe_provider_diagnostics():
    class Response:
        status_code=502
        headers={'x-openrouter-request-id':'req-123'}
        def json(self):
            return {'error':{'code':502,'message':'upstream unavailable Bearer super-secret-token',
                             'metadata':{'provider_name':'Google AI Studio','raw':'do not log'}}}

    with pytest.raises(RuntimeError) as error:
        provider._http_error(Response())
    assert 'HTTP 502' in str(error.value)
    assert 'Google AI Studio' in str(error.value)
    assert 'req-123' in str(error.value)
    assert '[redigido]' in str(error.value)
    assert 'super-secret-token' not in str(error.value)
    assert 'do not log' not in str(error.value)
