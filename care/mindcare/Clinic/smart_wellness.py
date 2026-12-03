"""Smart Wellness rules: consent gating, device lifecycle, validated sensor ingestion, audit trail and summaries.

Sensor values are never used to change a questionnaire score. Nothing here makes a clinical judgement.
"""
import random
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from .models import (
    MEASUREMENT_CHOICES, MEASUREMENT_UNITS, ConnectedDevice, SensorMeasurement, WellnessAuditLog, WellnessConsent,
)

# Plausible physiological ranges. Readings outside these are rejected, not stored.
VALID_RANGES = {
    'heart_rate': (30, 220),
    'hrv': (5, 300),
    'sleep_duration': (0, 24),
    'sleep_consistency': (0, 100),
    'physical_activity': (0, 1440),
    'step_count': (0, 100000),
    'respiratory_rate': (4, 60),
}
CATEGORY_LABELS = dict(MEASUREMENT_CHOICES)
PROFESSIONAL_GROUP = 'Professional'


def is_professional(user):
    return user.is_authenticated and user.groups.filter(name=PROFESSIONAL_GROUP).exists()


def audit(actor, subject, action, detail=''):
    WellnessAuditLog.objects.create(
        actor=actor if actor and actor.is_authenticated else None,
        subject=subject,
        action=action,
        detail=detail[:255],
    )


def granted_categories(user):
    """Categories the client has explicitly granted. No row means no permission."""
    return set(WellnessConsent.objects.filter(user=user, permission_status='granted').values_list('consent_type', flat=True))


def set_consents(user, categories):
    """Grant the chosen categories and revoke the rest. Returns (granted, revoked) lists."""
    chosen = set(categories) & set(CATEGORY_LABELS)
    now = timezone.now()
    granted, revoked = [], []
    for key in CATEGORY_LABELS:
        consent, _ = WellnessConsent.objects.get_or_create(user=user, consent_type=key)
        if key in chosen and consent.permission_status != 'granted':
            consent.permission_status = 'granted'
            consent.granted_at = now
            consent.save()
            granted.append(key)
        elif key not in chosen and consent.permission_status == 'granted':
            consent.permission_status = 'revoked'
            consent.revoked_at = now
            consent.save()
            revoked.append(key)
    return granted, revoked


def simulation_allowed():
    """Simulated devices exist only in development or testing, never in production."""
    return bool(settings.DEBUG)


def connect_device(user, device_type, manufacturer, label, categories):
    """Create a device record. Real device integrations are not configured yet, so only simulated devices are created."""
    set_consents(user, categories)
    if not simulation_allowed():
        return None, 'Device integrations are not available yet. Your data-sharing choices are saved.'
    device = ConnectedDevice.objects.create(
        user=user,
        device_type=device_type,
        manufacturer=manufacturer[:80],
        label=label[:120] or 'Simulated device',
        is_simulated=True,
        connection_status='connected',
        consent_status='granted',
    )
    return device, ''


def disconnect_device(device):
    device.connection_status = 'disconnected'
    device.save(update_fields=['connection_status'])


def reconnect_device(device):
    device.connection_status = 'connected'
    device.consent_status = 'granted'
    device.save(update_fields=['connection_status', 'consent_status'])


def revoke_device_permission(device):
    device.consent_status = 'revoked'
    device.connection_status = 'disconnected'
    device.save(update_fields=['consent_status', 'connection_status'])


def delete_measurements(user, device=None, category=None):
    qs = SensorMeasurement.objects.filter(user=user)
    if device is not None:
        qs = qs.filter(device=device)
    if category is not None:
        qs = qs.filter(measurement_type=category)
    count, _ = qs.delete()
    return count


def _simulated_value(category):
    low, high = VALID_RANGES[category]
    if category in ('heart_rate', 'respiratory_rate'):
        return Decimal(random.randint(low + 10, min(high, 100)))
    if category == 'hrv':
        return Decimal(random.randint(25, 90))
    if category == 'sleep_duration':
        return Decimal(str(round(random.uniform(5.5, 8.5), 2)))
    if category == 'sleep_consistency':
        return Decimal(random.randint(55, 95))
    if category == 'physical_activity':
        return Decimal(random.randint(10, 90))
    return Decimal(random.randint(2000, 11000))


def sync_device(device):
    """Pull measurements for granted categories. Returns (stored, rejected) counts.

    Only simulated devices can produce data here; a real device would need its own integration.
    """
    if device.consent_status != 'granted' or device.connection_status != 'connected':
        return 0, 0
    if not (device.is_simulated and simulation_allowed()):
        device.connection_status = 'error'
        device.last_sync_error = 'No data source is configured for this device.'
        device.save(update_fields=['connection_status', 'last_sync_error'])
        return 0, 0
    now = timezone.now()
    stored = rejected = 0
    for category in granted_categories(device.user):
        value = _simulated_value(category)
        low, high = VALID_RANGES[category]
        status = 'valid' if low <= value <= high else 'rejected'
        if status == 'valid':
            SensorMeasurement.objects.create(
                user=device.user, device=device, measurement_type=category, measurement_value=value,
                unit=MEASUREMENT_UNITS[category], recorded_at=now, source='simulated', validation_status='valid',
            )
            stored += 1
        else:
            rejected += 1
    device.last_sync_at = now
    device.last_sync_error = f'{rejected} reading(s) were outside the plausible range and were not stored.' if rejected else ''
    device.save(update_fields=['last_sync_at', 'last_sync_error'])
    return stored, rejected


def latest_by_category(user):
    """Newest valid reading per granted category, for the dashboard."""
    rows = []
    for key in sorted(granted_categories(user)):
        latest = SensorMeasurement.objects.filter(user=user, measurement_type=key, validation_status='valid').first()
        rows.append({'key': key, 'label': CATEGORY_LABELS[key], 'latest': latest})
    return rows


def weekly_average(user, category, days=7):
    since = timezone.now() - timedelta(days=days)
    values = [m.measurement_value for m in SensorMeasurement.objects.filter(
        user=user, measurement_type=category, validation_status='valid', recorded_at__gte=since)]
    if not values:
        return None
    return round(sum(values) / len(values), 1)


def summary_text(user):
    """Plain-language, descriptive summary. It states what was measured and does not diagnose."""
    parts = []
    for key in ('sleep_duration', 'physical_activity', 'heart_rate'):
        if key in granted_categories(user):
            average = weekly_average(user, key)
            label = CATEGORY_LABELS[key].lower()
            parts.append(f'7-day average {label}: {average} {MEASUREMENT_UNITS[key]}.' if average is not None else f'No {label} data in the last 7 days.')
    return ' '.join(parts) or 'No sensor data is shared with MindCare right now.'
