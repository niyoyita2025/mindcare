"""Smart Wellness views: client consent and device controls, and administrator device and sensor monitoring."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from .models import ConnectedDevice, SensorMeasurement, WellnessAuditLog
from .smart_wellness import (
    CATEGORY_LABELS, connect_device, delete_measurements, disconnect_device, granted_categories,
    latest_by_category, audit, reconnect_device, revoke_device_permission, set_consents, simulation_allowed,
    summary_text, sync_device,
)
from .views import non_client_redirect
from .views_mental_tests import admin_required

DEVICE_TYPES = ConnectedDevice.DEVICE_TYPES


def _render_page(request, body, context, portal=True):
    """Render a Smart Wellness body inside the portal shell with its own page title."""
    return render(request, 'Clinic/smart_wellness/portal_wrap.html', {**context, 'body': body})


@login_required
def smart_wellness(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    user = request.user
    if request.method == 'POST':
        action = request.POST.get('action', '')
        categories = request.POST.getlist('categories')
        if action == 'connect':
            device, error = connect_device(
                user,
                request.POST.get('device_type', 'other'),
                request.POST.get('manufacturer', ''),
                request.POST.get('label', ''),
                categories,
            )
            if device:
                audit(user, user, 'device_connected', device.get_device_type_display())
                messages.success(request, 'Simulated device connected. Its data is labelled as simulated.')
            else:
                messages.info(request, error)
        elif action == 'consents':
            granted, revoked = set_consents(user, categories)
            audit(user, user, 'consent_updated', f'granted={",".join(granted)} revoked={",".join(revoked)}')
            messages.success(request, 'Your data-sharing choices were saved.')
        elif action in ('disconnect', 'reconnect', 'revoke', 'sync'):
            device = get_object_or_404(ConnectedDevice, pk=request.POST.get('device_id'), user=user)
            if action == 'disconnect':
                disconnect_device(device)
                audit(user, user, 'device_disconnected', str(device.id))
                messages.success(request, 'Device disconnected. Your collected data is kept until you delete it.')
            elif action == 'reconnect':
                reconnect_device(device)
                audit(user, user, 'device_reconnected', str(device.id))
                messages.success(request, 'Device reconnected.')
            elif action == 'revoke':
                revoke_device_permission(device)
                audit(user, user, 'device_permission_revoked', str(device.id))
                messages.success(request, 'Permission revoked. The device will not send data.')
            else:
                stored, rejected = sync_device(device)
                audit(user, user, 'device_synced', f'stored={stored} rejected={rejected}')
                if device.last_sync_error and device.connection_status == 'error':
                    messages.error(request, device.last_sync_error)
                else:
                    messages.success(request, f'Sync finished: {stored} reading(s) stored.' + (f' {rejected} reading(s) rejected as implausible.' if rejected else ''))
        elif action == 'delete_data':
            scope = request.POST.get('scope', 'all')
            device = None
            category = None
            if scope == 'device':
                device = get_object_or_404(ConnectedDevice, pk=request.POST.get('device_id'), user=user)
            elif scope == 'category' and request.POST.get('category') in CATEGORY_LABELS:
                category = request.POST.get('category')
            count = delete_measurements(user, device=device, category=category)
            audit(user, user, 'data_deleted', f'scope={scope} count={count}')
            messages.success(request, f'{count} measurement(s) deleted.')
        return redirect('smart_wellness')

    devices = ConnectedDevice.objects.filter(user=user)
    granted = granted_categories(user)
    return _render_page(request, 'Clinic/smart_wellness/client_body.html', {
        'devices': devices,
        'categories': [(key, label, key in granted) for key, label in CATEGORY_LABELS.items()],
        'device_types': DEVICE_TYPES,
        'latest_rows': latest_by_category(user),
        'recent': SensorMeasurement.objects.filter(user=user, validation_status='valid')[:20],
        'summary': summary_text(user),
        'simulation_allowed': simulation_allowed(),
        'portal_active': 'smart_wellness',
    }, portal=True)


@admin_required
def admin_iot_devices(request):
    devices = ConnectedDevice.objects.select_related('user').order_by('-connected_at', '-id')
    audit(request.user, None, 'viewed_device_list')
    return _render_page(request, 'Clinic/smart_wellness/admin_devices_body.html', {
        'devices': devices[:300],
        'error_count': devices.filter(Q(connection_status='error') | ~Q(last_sync_error='')).count(),
        'portal_active': 'iot_devices',
    }, portal=True)


@admin_required
def admin_sensor_monitoring(request):
    counts = (
        SensorMeasurement.objects.values('measurement_type', 'validation_status')
        .annotate(total=Count('id')).order_by('measurement_type')
    )
    rows = {}
    for item in counts:
        row = rows.setdefault(item['measurement_type'], {'label': CATEGORY_LABELS.get(item['measurement_type'], item['measurement_type']), 'valid': 0, 'rejected': 0})
        row[item['validation_status']] = item['total']
    audit(request.user, None, 'viewed_sensor_monitoring')
    return _render_page(request, 'Clinic/smart_wellness/admin_monitoring_body.html', {
        'rows': sorted(rows.values(), key=lambda row: row['label']),
        'device_total': ConnectedDevice.objects.count(),
        'simulated_total': ConnectedDevice.objects.filter(is_simulated=True).count(),
        'audit_entries': WellnessAuditLog.objects.select_related('actor')[:30],
        'portal_active': 'sensor_monitoring',
    }, portal=True)
