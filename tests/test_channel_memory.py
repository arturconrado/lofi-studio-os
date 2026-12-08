from datetime import date

from studio.channel_memory import retrieve_channel_memory


class MemoryCursor:
    def __init__(self, rows):
        self.rows = rows
        self.result = []
        self.queries = []

    def execute(self, sql, params=()):
        self.queries.append((sql, params))
        if 'to_regclass' in sql:
            self.result = [{'t': 'episode_briefs' if self.rows.get('episode_briefs') is not None else None}]
            return self
        elif 'FROM episode_briefs' in sql:
            self.result = [row for row in self.rows['episode_briefs'] if row['channel_id'] == str(params[0])]
            return self
        elif 'FROM reference_observations' in sql:
            table = 'reference_observations'
        elif 'FROM analytics_snapshots' in sql:
            table = 'analytics_snapshots'
        elif 'FROM growth_experiments' in sql:
            table = 'growth_experiments'
        else:
            raise AssertionError(f'Unexpected query: {sql}')
        channel_id = str(params[0])
        self.result = [row for row in self.rows[table] if row['channel_id'] == channel_id]
        if table == 'analytics_snapshots' and len(params) > 1:
            self.result = [row for row in self.result
                           if row['content_format'] == params[1] and row['intent'] == params[2]]
        return self

    def fetchall(self):
        return self.result

    def fetchone(self):
        return self.result[0] if self.result else None


def test_retrieval_is_channel_scoped_and_cites_own_studio_snapshot():
    rows = {
        'reference_observations': [],
        'analytics_snapshots': [
            {'channel_id': 'channel-a', 'id': 'snapshot-a', 'video_url': 'https://youtube.com/watch?v=a',
             'observed_date': date(2026, 10, 27), 'window': '28d', 'video_age_days': 28,
             'content_format': 'long_form', 'intent': 'coding_focus',
             'metrics': {'video_title': 'Rainy coding desk', 'content_theme': 'Rainy coding focus',
                         'impressions': 100, 'ctr_percent': 4.2,
                         'search_terms': ['rainy coding focus']}},
            {'channel_id': 'channel-b', 'id': 'snapshot-b', 'video_url': 'https://youtube.com/watch?v=b',
             'observed_date': date(2026, 10, 27), 'window': '28d', 'video_age_days': 28,
             'content_format': 'long_form', 'intent': 'coding_focus',
             'metrics': {'video_title': 'Rainy coding desk', 'content_theme': 'Rainy coding focus',
                         'impressions': 999999, 'ctr_percent': 99,
                         'search_terms': ['cross-channel secret']}},
        ],
        'growth_experiments': [],
    }
    cursor = MemoryCursor(rows)

    memory = retrieve_channel_memory(cursor, 'channel-a', 'rainy coding focus',
                                     intent='coding_focus', content_format='long_form')

    assert memory['channel_scope'] == 'channel-a'
    assert any(item['source_ids'] == ['snapshot-a'] for item in memory['items'])
    assert any(item['evidence'].get('ctr_percent') == 4.2 for item in memory['items'])
    assert all('snapshot-b' not in item['source_ids'] for item in memory['items'])
    assert all(params[0] == 'channel-a' for sql, params in cursor.queries if params)
    assert all('WHERE channel_id=%s' in sql for sql, params in cursor.queries if params)


def test_memory_retrieves_human_listening_details_and_reviewed_editorial_learning():
    rows = {
        'reference_observations': [{
            'channel_id': 'channel-a', 'id': 'ref-a', 'reference_name': 'Quiet reference',
            'reference_url': 'https://youtube.com/@quiet', 'reference_type': 'direct',
            'video_url': 'https://youtube.com/watch?v=quiet', 'video_title': 'Christmas study',
            'published_date': date(2026, 12, 1), 'observed_date': date(2026, 12, 2),
            'public_views': 10, 'content_format': 'long_form', 'intent': 'focus', 'notes': '',
            'observation_type': 'human_listening', 'fit_reason': 'Keeps the lo-fi identity',
            'observed_features': 'Sleigh bells stay quiet behind the Rhodes and slow beat.',
            'observed_timestamp': '00:14:20',
        }],
        'analytics_snapshots': [], 'growth_experiments': [],
        'episode_briefs': [{
            'channel_id': 'channel-a', 'project_id': 'project-a', 'revision': 2,
            'sha256': 'brief-sha', 'created_at': date(2026, 12, 3),
            'data': {'temporary_theme': 'Christmas study', 'music_direction': 'Keep lo-fi first',
                     'transformations': [{'principle': 'Christmas stays subtle',
                                          'original_choice': 'Use distant bells over Rhodes',
                                          'evidence': 'The previous track sounded like a jingle'}]},
        }],
    }
    memory = retrieve_channel_memory(MemoryCursor(rows), 'channel-a', 'Christmas lo-fi bells',
                                     intent='focus', content_format='long_form')

    reference = next(item for item in memory['items'] if item['kind'] == 'public_reference')
    learning = next(item for item in memory['items'] if item['kind'] == 'human_editorial_learning')
    assert 'quiet behind the Rhodes' in reference['observed_features']
    assert learning['principle'] == 'Christmas stays subtle'
    assert learning['original_choice'] == 'Use distant bells over Rhodes'
    assert 'subordinate to the recipe profile' in memory['interpretation_note']


def test_public_reference_outlier_requires_three_comparable_videos():
    rows = {'reference_observations': [], 'analytics_snapshots': [], 'growth_experiments': []}
    for index, rate in enumerate((10, 20, 200)):
        for day, views in ((25, 100), (27, 100 + rate * 2)):
            rows['reference_observations'].append({
                'channel_id': 'channel-a', 'id': f'ref-{index}-{day}',
                'reference_name': 'Reference channel', 'reference_url': 'https://youtube.com/@reference',
                'reference_type': 'direct', 'video_url': f'https://youtube.com/watch?v={index}',
                'video_title': f'Rainy desk story {index}', 'published_date': date(2026, 10, 1),
                'observed_date': date(2026, 10, day), 'public_views': views,
                'content_format': 'long_form', 'intent': 'coding_focus',
                'notes': 'rainy coding focus',
            })
    cursor = MemoryCursor(rows)

    memory = retrieve_channel_memory(cursor, 'channel-a', 'rainy coding focus',
                                     intent='coding_focus', content_format='long_form')

    references = [item for item in memory['items'] if item['kind'] == 'public_reference']
    assert references
    assert all(item['evidence']['comparable_reference_videos'] == 3 for item in references)
    assert all(item['evidence']['relative_pace_in_reference_channel'] is not None for item in references)


def test_newer_equal_relevance_observations_win_the_memory_limit():
    snapshots = []
    for day in range(1, 11):
        snapshots.append({
            'channel_id': 'channel-a', 'id': f'snapshot-{day}',
            'video_url': f'https://youtube.com/watch?v={day}',
            'observed_date': date(2026, 10, day), 'window': '28d', 'video_age_days': 28,
            'content_format': 'long_form', 'intent': 'coding_focus',
            'metrics': {'video_title': 'Rainy coding desk', 'content_theme': 'Rainy coding focus'},
        })
    cursor = MemoryCursor({'reference_observations': [], 'analytics_snapshots': snapshots,
                           'growth_experiments': []})

    memory = retrieve_channel_memory(cursor, 'channel-a', 'rainy', intent='coding_focus',
                                     content_format='long_form', limit=8)

    selected = [item['source_ids'][0] for item in memory['items']]
    assert selected == [f'snapshot-{day}' for day in range(10, 2, -1)]
