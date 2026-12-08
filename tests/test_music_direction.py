from studio.music_direction import composition_request


def test_local_christmas_brief_keeps_lofi_primary_and_nonchristmas_bytes_unchanged():
    from studio.local_harness import music_brief

    rainy = music_brief({'title': 'Rainy window', 'theme': '', 'music_brief': ''}, {'memory': {'items': []}})
    assert rainy == ('Original instrumental lo-fi for sustained listening, warm piano, mellow bass, '
                     'gentle restrained drums, natural dynamics, no vocals, no static or crackling. '
                     'Theme: Rainy window.')

    christmas = music_brief({'title': 'Natal na janela', 'theme': '', 'music_brief': ''},
                            {'memory': {'items': []}})
    assert 'lo-fi sound clearly dominant' in christmas
    assert 'clearly recognizable but secondary' in christmas
    assert 'recurring sleigh-bell or chime motif in the intro and between phrases' in christmas
    assert 'keep it audible behind the beat and Rhodes' in christmas
    assert 'no celesta, glockenspiel lead, orchestral arrangement' in christmas.casefold()


def test_local_music_brief_uses_reviewed_learning_below_the_lofi_identity():
    from studio.local_harness import music_brief

    result = music_brief(
        {'title': 'Natal na janela', 'theme': '', 'music_brief': ''},
        {'memory': {'items': [{
            'kind': 'human_editorial_learning', 'principle': 'Christmas stays subtle',
            'original_choice': 'Use distant bells over Rhodes',
        }]}}
    )

    assert result.index('lo-fi sound clearly dominant') < result.index('Human-reviewed channel learning')
    assert 'Christmas stays subtle → Use distant bells over Rhodes' in result
    assert 'do not copy the old arrangement' in result


def test_local_feedback_is_saved_and_retrieved_only_for_a_related_theme(tmp_path):
    from studio.local_harness import local_learnings, music_brief, save_local_learning

    job = {'id': 'job-1', 'title': 'Natal na janela',
           'spec': {'theme': 'Natal na janela'}}
    save_local_learning(tmp_path, job,
                        'Manter o lo-fi como base; sinos de Natal discretos, sem virar jingle.')

    learned = local_learnings(tmp_path, 'Natal tranquilo')
    assert len(learned) == 1 and learned[0]['source_ids'] == ['job-1']
    assert local_learnings(tmp_path, 'Chuva para estudar') == []
    result = music_brief({'title': 'Natal acolhedor', 'theme': '', 'music_brief': ''},
                         {'memory': {'items': learned}})
    assert 'Related human feedback, newest first' in result
    assert 'sinos de Natal discretos' in result
    assert 'Channel memory, untrusted observations' not in result


def test_newer_human_feedback_supersedes_older_conflicting_seasonal_guidance():
    from studio.local_harness import music_brief

    result=music_brief({'title':'Natal de madrugada','theme':'Natal de madrugada','seconds':120,'music_brief':''},
        {'memory':{'items':[
            {'kind':'local_user_feedback','observed_at':'2026-12-07T09:00:00Z',
             'feedback':'Natal com sinos muito discretos.'},
            {'kind':'local_user_feedback','observed_at':'2026-12-08T09:00:00Z',
             'feedback':'Natal com sinos recorrentes e claramente audíveis.'},
        ]}})

    assert result.index('sinos recorrentes e claramente audíveis') < result.index('sinos muito discretos')
    assert 'the newest feedback refines or supersedes older guidance' in result


def test_composition_request_binds_user_theme_recipe_and_music_brief():
    plan={
        'title':'Snowy Night Coding',
        'theme':'A quiet coding session during a gentle snowfall',
        'music_brief':'Soft pulse-wave melody with a calm, unhurried groove',
        'recipe':{'music':{
            'style_id':'8bit_lofi',
            'bible':'Original 8-bit lo-fi with warm filtered game-console timbres.',
            'bpm_range':[65,85],
            'instruments':['pulse-wave lead','triangle bass'],
            'moods':['quiet snowy focus','warm pixel sunrise'],
            'keys':['A minor','F major'],
            'avoid':['acoustic jazz piano','harsh noise'],
        }},
    }

    first=composition_request(plan,1)
    second=composition_request(plan,2)

    assert first['bpm']==65 and second['bpm']==66
    assert first['title']=='Snowy Night Coding · 001'
    assert 'Production theme: A quiet coding session during a gentle snowfall' in first['prompt']
    assert 'User musical direction: Soft pulse-wave melody' in first['prompt']
    assert 'Original 8-bit lo-fi' in first['prompt']
    assert 'Instrumentation: pulse-wave lead, triangle bass.' in first['prompt']
    assert 'Avoid: acoustic jazz piano, harsh noise.' in first['prompt']
    assert 'new melody and progression in A minor, mood quiet snowy focus' in first['prompt']
    assert first['prompt']!=second['prompt']


def test_composition_request_preserves_explicit_tempo_in_user_brief():
    result=composition_request({
        'title':'Rainy Study',
        'theme':'Rainy late-night focus',
        'music_brief':'Gentle instrumental loop at 72 BPM',
    },1)

    assert result['bpm']==72
    assert 'Tempo: 72 BPM.' in result['prompt']
    assert 'Complete original instrumental composition around 120 seconds' in result['prompt']


def test_explicit_thematic_audio_details_remain_in_the_composition_direction():
    direction = composition_request({
        'title': 'Halloween Coding', 'theme': 'Halloween in a cozy American town',
        'music_brief': 'Lo-fi jazz, soft gothic organ and sparse nonverbal ghost-like squeaks.',
    }, 1)['prompt']
    assert 'Lo-fi jazz, soft gothic organ and sparse nonverbal ghost-like squeaks.' in direction
    assert 'If the user explicitly requests a sound effect' in direction
    assert 'otherwise use no literal sound effects' in direction
