import hashlib
import json

from studio import delivery_qc


def measurements(duration=180):
    return {
        'sha256':'a'*64, 'bytes':1_000_000, 'container':'mov,mp4,m4a', 'duration_s':duration,
        'video':{'codec':'h264','profile':'High','width':1920,'height':1080,'fps':30,'bitrate_bps':8_000_000},
        'audio':{'codec':'aac','profile':'LC','sample_rate_hz':48_000,'channels':2,'bitrate_bps':384_000,
                 'duration_s':duration,'integrated_lufs':-14,'lra_lu':3,'true_peak_dbtp':-1},
        'black_spans_s':[],'silence_spans_s':[],'av_drift_s':0,'full_decode_pass':True,
    }


def decisions():
    return {key:{'decision':'approved','evidence':'Revisei a origem, direitos e adequação para publicar.'}
            for key in ('rights.human','content_id.human','editorial.human')}


def test_approval_requires_real_measurements_and_human_decisions():
    report=delivery_qc.assess(measurements(),'long','Teste',decisions=decisions())
    assert report['verdict']=='APPROVED'
    assert report['sha256']=='a'*64
    assert report['measurements']['audio']['integrated_lufs']==-14
    assert all(row['command'] and 'target' in row and 'tolerance' in row for row in report['rules'])
    missing=delivery_qc.assess(measurements(),'long','Teste')
    assert missing['verdict']=='INDETERMINATE'


def test_short_over_three_minutes_is_rejected():
    report=delivery_qc.assess(measurements(190),'short','Teste',decisions=decisions())
    assert report['verdict']=='REJECTED'
    assert next(row for row in report['rules'] if row['id']=='short.duration')['status']=='REJECTED'


def test_changed_file_invalidates_saved_report(tmp_path):
    path=tmp_path/'video.mp4';path.write_bytes(b'original')
    report={'sha256':hashlib.sha256(b'original').hexdigest(),'verdict':'APPROVED'}
    assert delivery_qc.invalidate_if_changed(report,path)['verdict']=='APPROVED'
    path.write_bytes(b'replaced')
    invalid=delivery_qc.invalidate_if_changed(report,path)
    assert invalid['verdict']=='INDETERMINATE' and invalid['stale']
    assert invalid['current_sha256']==hashlib.sha256(b'replaced').hexdigest()


def test_publication_gate_refuses_indeterminate_and_stale_reports():
    report=delivery_qc.assess(measurements(),'long','Teste',decisions=decisions())
    assert delivery_qc.require_approved(report,report['sha256']) is report
    try:
        delivery_qc.require_approved(report,'b'*64)
    except delivery_qc.DeliveryBlocked as exc:
        assert exc.report['stale'] is True
    else:
        raise AssertionError('stale report passed the publication gate')
    unresolved=delivery_qc.assess(measurements(),'long','Teste')
    try:
        delivery_qc.require_approved(unresolved)
    except delivery_qc.DeliveryBlocked:
        pass
    else:
        raise AssertionError('indeterminate report passed the publication gate')


def test_rulepack_measures_thumbnail_and_binds_metadata():
    base=measurements()
    base['thumbnail']={'sha256':'c'*64,'bytes':1_500_000,'width':1280,'height':720}
    report=delivery_qc.assess(base,'long','Teste',description='Descrição',tags=['lofi'],decisions=decisions())
    assert report['verdict']=='APPROVED'
    assert report['metadata_sha256']!=delivery_qc.assess(base,'long','Outro',description='Descrição',tags=['lofi'],decisions=decisions())['metadata_sha256']
    base['thumbnail']['width']=500
    rejected=delivery_qc.assess(base,'long','Teste',description='Descrição',tags=['lofi'],decisions=decisions())
    assert next(rule for rule in rejected['rules'] if rule['id']=='thumbnail.width')['status']=='REJECTED'


def test_rulepack_controls_short_limit_and_unicode_character_count(tmp_path,monkeypatch):
    data=measurements(190);data['video'].update(width=1080,height=1920)
    assert delivery_qc.assess(data,'short','Teste',decisions=decisions())['verdict']=='REJECTED'
    pack=delivery_qc.rulepack()
    next(rule for rule in pack['rules'] if rule['id']=='short.duration')['limit_s']=200
    path=tmp_path/'youtube-rules.json';path.write_text(json.dumps(pack));monkeypatch.setattr(delivery_qc,'RULES_PATH',path)
    changed=delivery_qc.assess(data,'short','Teste',decisions=decisions())
    assert next(rule for rule in changed['rules'] if rule['id']=='short.duration')['status']=='APPROVED'
    unicode_report=delivery_qc.assess(measurements(),'long','Teste',description='é'*5000,decisions=decisions())
    assert next(rule for rule in unicode_report['rules'] if rule['id']=='metadata.description')['status']=='APPROVED'


def test_quota_uses_current_rulepack_and_clamps_at_zero():
    from studio.youtube_publish import quota_state
    class Query:
        def __init__(self,row):self.row=row
        def fetchone(self):return self.row
    class Connection:
        def execute(self,sql,args=()):
            return Query({'table_name':'youtube_publications'} if 'to_regclass' in sql else {'n':100})
    quota=quota_state(Connection())
    assert quota['daily_limit']==delivery_qc.rulepack()['api']['quota']['videos_insert_default_daily_calls']
    assert quota['used_in_studio']==100 and quota['remaining']==0 and quota['estimated']
