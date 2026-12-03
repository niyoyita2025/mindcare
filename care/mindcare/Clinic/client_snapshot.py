"""Real wellness figures for the client dashboard snapshot.

Every value comes from data the client has actually shared (consented device readings)
or completed (assessment results). Nothing is sample or placeholder data: when a figure
has not been shared or assessed yet, the tile says so instead of showing a number.
"""
from decimal import Decimal

from .models import TestAttempt
from .smart_wellness import latest_by_category


def _format_reading(value, key):
    if value is None:
        return ''
    if key in ('heart_rate', 'step_count'):
        return f'{int(Decimal(value)):,}'
    return f'{Decimal(value):.1f}'.rstrip('0').rstrip('.')


def wellness_snapshot(user):
    """Four dashboard tiles: heart rate, sleep, steps (device readings) and stress (PSS-10 result)."""
    granted = {row['key']: row['latest'] for row in latest_by_category(user)}
    tiles = []

    def reading_tile(key, label, icon, unit):
        latest = granted.get(key)
        if latest is None:
            caption = 'Not shared yet. Choose what to share in Smart Wellness.'
            value = ''
        else:
            value = _format_reading(latest.measurement_value, key)
            caption = f'{latest.recorded_at:%b %d, %H:%M}'
        tiles.append({
            'key': key, 'label': label, 'icon': icon, 'unit': unit,
            'value': value, 'caption': caption, 'has_data': latest is not None,
            'url': 'smart_wellness',
        })

    reading_tile('heart_rate', 'Heart rate', 'fa-heart-pulse', 'bpm')
    reading_tile('sleep_duration', 'Sleep', 'fa-moon', 'hours')
    reading_tile('step_count', 'Steps', 'fa-shoe-prints', 'steps')

    stress = TestAttempt.objects.filter(user=user, test__category='pss10').order_by('-completed_at', '-id').first()
    if stress is None:
        tiles.append({
            'key': 'stress', 'label': 'Stress', 'icon': 'fa-wind', 'unit': '',
            'value': '', 'caption': 'Not assessed yet. Take the Perceived Stress Scale.',
            'has_data': False, 'url': 'mental_tests',
        })
    else:
        tiles.append({
            'key': 'stress', 'label': 'Stress (PSS-10)', 'icon': 'fa-wind', 'unit': 'score',
            'value': str(stress.total_score), 'caption': stress.interpretation or stress.completed_at.strftime('%b %d'),
            'has_data': True, 'url': 'mental_test_result', 'url_arg': stress.id,
        })
    return {
        'tiles': tiles,
        'has_devices': bool(granted),
    }
