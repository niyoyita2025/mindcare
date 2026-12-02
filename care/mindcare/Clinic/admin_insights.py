"""Superuser pages for Email management, IoT sensors and AI & analytics.

Every figure on these pages is calculated from live site data, so nothing is typed in by
hand. The "insights" are fixed rules over those figures (for example, "3 appointment
requests are waiting"). They are not produced by an AI model.
"""
from datetime import timedelta

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import user_passes_test
from django.core.mail import EmailMessage
from django.db.models import Avg, Count
from django.db.models.functions import TruncDate
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from .email_log import send_logged_email
from .models import (
    Appointment, Assignment, ClientAssessmentSubmission, EmailLog, Message, WebsiteSettings,
    WellnessCheckIn,
)

User = get_user_model()

superuser_required = user_passes_test(lambda user: user.is_superuser)


def _unread_messages():
    return Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count()


# ---------------------------------------------------------------------------
# Email management
# ---------------------------------------------------------------------------

class TestEmailForm(forms.Form):
    recipient = forms.EmailField(label='Send the test to', max_length=254)


def _email_service():
    """Describe where email goes, without revealing any secret. Returns (label, really_delivers)."""
    backend = settings.EMAIL_BACKEND
    if backend.endswith('BrevoApiEmailBackend'):
        return 'Brevo (HTTPS API)', True
    if backend.endswith('smtp.EmailBackend'):
        if 'brevo' in settings.EMAIL_HOST.lower():
            return 'Brevo (SMTP relay)', True
        return f'SMTP server ({settings.EMAIL_HOST})', True
    if backend.endswith('console.EmailBackend'):
        return 'Console only: emails are printed on the server and not delivered', False
    if backend.endswith('locmem.EmailBackend'):
        return 'Test mode: messages are kept in memory and not sent', False
    return f'Custom email backend ({backend.rsplit(".", 1)[-1]})', True


@superuser_required
def email_management(request):
    service_label, really_delivers = _email_service()
    test_form = TestEmailForm(initial={'recipient': request.user.email})

    if request.method == 'POST' and request.POST.get('action') == 'send_test':
        test_form = TestEmailForm(request.POST)
        if test_form.is_valid():
            recipient = test_form.cleaned_data['recipient']
            clinic_name = WebsiteSettings.current().clinic_name
            message = EmailMessage(
                subject=f'{clinic_name}: test email',
                body='This is a test from Email management. If you received it, the sending service works.',
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[recipient],
            )
            if not send_logged_email(message, purpose='test email'):
                messages.error(request, 'The test email was not accepted. The reason is shown in the log below.')
            elif not really_delivers:
                messages.warning(request, 'Console mode: the test was printed on the server only. Set BREVO_API_KEY to send real email.')
            else:
                messages.success(request, f'Test email accepted by {service_label}. Ask the recipient to check the inbox and spam folder.')
            return redirect('admin_email')

    status_filter = request.GET.get('status', '')
    logs = EmailLog.objects.all()
    if status_filter in ('sent', 'failed'):
        logs = logs.filter(status=status_filter)

    week_start = timezone.now() - timedelta(days=7)
    week_counts = {
        row['status']: row['total']
        for row in EmailLog.objects.filter(created_at__gte=week_start).values('status').annotate(total=Count('id')).order_by()
    }
    return render(request, 'Clinic/admin_email.html', {
        'service_label': service_label,
        'really_delivers': really_delivers,
        'sender_address': settings.DEFAULT_FROM_EMAIL,
        'brevo_configured': bool(settings.BREVO_API_KEY),
        'sent_week': week_counts.get('sent', 0),
        'failed_week': week_counts.get('failed', 0),
        'logs': logs[:100],
        'status_filter': status_filter,
        'test_form': test_form,
        'portal_active': 'email',
        'unread_messages': _unread_messages(),
    })


# ---------------------------------------------------------------------------
# IoT sensors
# ---------------------------------------------------------------------------

class SensorLinkForm(forms.ModelForm):
    class Meta:
        model = WebsiteSettings
        fields = ['sensor_monitoring_url']
        labels = {'sensor_monitoring_url': 'Sensor monitoring address'}

    def clean_sensor_monitoring_url(self):
        url = (self.cleaned_data.get('sensor_monitoring_url') or '').strip()
        if url and not url.startswith('https://'):
            raise forms.ValidationError('Use an https:// address so the link opens securely.')
        return url


@superuser_required
def iot_sensors(request):
    settings_obj = WebsiteSettings.current()
    if request.method == 'POST' and request.POST.get('action') == 'save_link':
        link_form = SensorLinkForm(request.POST, instance=settings_obj)
        if link_form.is_valid():
            link_form.save()
            messages.success(request, 'Sensor monitoring link saved. The sidebar uses it straight away.')
            return redirect('admin_iot')
    else:
        link_form = SensorLinkForm(instance=settings_obj)
    return render(request, 'Clinic/admin_iot.html', {
        'link_form': link_form,
        'sensor_url': settings_obj.sensor_monitoring_url,
        'portal_active': 'iot',
        'unread_messages': _unread_messages(),
    })


# ---------------------------------------------------------------------------
# AI & analytics
# ---------------------------------------------------------------------------

def _daily_counts(queryset, datetime_field, start_date, days):
    """Rows per calendar day for the last `days` days, oldest first, with zero-filled gaps."""
    counts = {
        row['day']: row['total']
        for row in queryset.filter(**{f'{datetime_field}__date__gte': start_date})
        .annotate(day=TruncDate(datetime_field))
        .values('day')
        .annotate(total=Count('id'))
        .order_by()
    }
    series = []
    for offset in range(days):
        day = start_date + timedelta(days=offset)
        series.append({'date': day, 'count': counts.get(day, 0)})
    return series


def _bar_chart(title, caption, series):
    """Turn a daily series into bar heights (percent of the busiest day)."""
    peak = max((row['count'] for row in series), default=0)
    return {
        'title': title,
        'caption': caption,
        'total': sum(row['count'] for row in series),
        'peak': peak,
        'days': [
            {
                'date': row['date'],
                'count': row['count'],
                'height': round(row['count'] * 100 / peak) if peak else 0,
            }
            for row in series
        ],
    }


@superuser_required
def analytics(request):
    now = timezone.now()
    today = timezone.localdate()
    month_start = today - timedelta(days=29)
    week_start = today - timedelta(days=6)

    clients = User.objects.filter(is_superuser=False, is_staff=False)
    appointments = Appointment.objects.all()
    pending_appointments = appointments.filter(status='requested').count()
    appointments_next_7 = appointments.filter(
        date__gte=today, date__lte=today + timedelta(days=6), status__in=['requested', 'confirmed'],
    ).count()
    new_clients_30 = clients.filter(date_joined__date__gte=month_start).count()
    active_clients = clients.filter(is_active=True).count()

    assessments_30 = ClientAssessmentSubmission.objects.filter(submitted_at__date__gte=month_start).count()
    checkins_30 = WellnessCheckIn.objects.filter(day__gte=month_start).aggregate(
        total=Count('id'), mood=Avg('mood'),
    )
    checkins_week = WellnessCheckIn.objects.filter(day__gte=week_start).aggregate(
        total=Count('id'), mood=Avg('mood'), stress=Avg('stress'),
    )
    messages_30 = Message.objects.filter(
        sender__is_staff=False, recipient__is_staff=True, created_at__date__gte=month_start,
    ).count()

    published_assignments = list(Assignment.objects.filter(is_published=True))
    overdue_assignments = sum(a.scheduling_status() == 'overdue' for a in published_assignments)
    submitted_assignments = sum(bool(a.submitted_at) for a in published_assignments)

    email_week = {
        row['status']: row['total']
        for row in EmailLog.objects.filter(created_at__gte=now - timedelta(days=7)).values('status').annotate(total=Count('id')).order_by()
    }
    unread = _unread_messages()

    mood_30 = round(checkins_30['mood'], 1) if checkins_30['mood'] is not None else None
    mood_week = round(checkins_week['mood'], 1) if checkins_week['mood'] is not None else None
    stress_week = round(checkins_week['stress'], 1) if checkins_week['stress'] is not None else None

    metric_tiles = [
        {'icon': 'fa-solid fa-users', 'label': 'Active clients', 'value': active_clients,
         'caption': 'Client accounts that can sign in'},
        {'icon': 'fa-solid fa-user-plus', 'label': 'New clients', 'value': new_clients_30,
         'caption': 'Accounts created in the last 30 days'},
        {'icon': 'fa-regular fa-calendar-check', 'label': 'Upcoming appointments', 'value': appointments_next_7,
         'caption': 'Requested or confirmed, next 7 days'},
        {'icon': 'fa-solid fa-clipboard-check', 'label': 'Assessments completed', 'value': assessments_30,
         'caption': 'Self-screenings submitted, last 30 days'},
        {'icon': 'fa-solid fa-heart-pulse', 'label': 'Mood check-ins', 'value': checkins_30['total'],
         'caption': f'Average mood {mood_30} of 5' if mood_30 else 'No check-ins in the last 30 days'},
        {'icon': 'fa-regular fa-message', 'label': 'Messages from clients', 'value': messages_30,
         'caption': 'Received in the inbox, last 30 days'},
        {'icon': 'fa-solid fa-list-check', 'label': 'Assignments submitted', 'value': submitted_assignments,
         'caption': f'Out of {len(published_assignments)} published'},
        {'icon': 'fa-regular fa-envelope', 'label': 'Emails sent', 'value': email_week.get('sent', 0),
         'caption': f"{email_week.get('failed', 0)} failed in the last 7 days"},
    ]

    insights = []
    if pending_appointments:
        insights.append({'icon': 'fa-regular fa-calendar-check', 'action': 'Review requests',
                         'url': reverse('admin_appointments'),
                         'text': f'{pending_appointments} appointment request(s) are waiting for confirmation.'})
    if unread:
        insights.append({'icon': 'fa-regular fa-message', 'action': 'Open inbox',
                         'url': reverse('admin_messages'),
                         'text': f'{unread} unread message(s) from clients.'})
    if overdue_assignments:
        insights.append({'icon': 'fa-solid fa-list-check', 'action': 'Open assignments',
                         'url': reverse('admin_assignments'),
                         'text': f'{overdue_assignments} published assignment(s) are overdue.'})
    if email_week.get('failed'):
        insights.append({'icon': 'fa-regular fa-envelope', 'action': 'Open email management',
                         'url': reverse('admin_email') + '?status=failed',
                         'text': f"{email_week['failed']} email(s) failed to send in the last 7 days."})
    if checkins_week['total'] and mood_week is not None and mood_week < 2.5:
        insights.append({'icon': 'fa-solid fa-heart-pulse', 'action': 'Open mood check-ins',
                         'url': reverse('admin_wellness_checkins'),
                         'text': f'Average mood this week is {mood_week} of 5 across {checkins_week["total"]} check-in(s).'})
    if checkins_week['total'] and stress_week is not None and stress_week >= 4:
        insights.append({'icon': 'fa-solid fa-heart-pulse', 'action': 'Open mood check-ins',
                         'url': reverse('admin_wellness_checkins'),
                         'text': f'Average stress this week is {stress_week} of 5 across {checkins_week["total"]} check-in(s).'})

    status_counts = {
        row['status']: row['total']
        for row in appointments.values('status').annotate(total=Count('id')).order_by()
    }
    appointment_rows = [
        {'label': label, 'total': status_counts.get(value, 0)}
        for value, label in Appointment._meta.get_field('status').choices
    ]

    sign_ups = _daily_counts(clients, 'date_joined', month_start, 30)
    bookings = _daily_counts(appointments, 'created_at', month_start, 30)

    return render(request, 'Clinic/admin_analytics.html', {
        'metric_tiles': metric_tiles,
        'insights': insights,
        'appointment_rows': appointment_rows,
        'charts': [
            _bar_chart('New client accounts per day', 'Last 30 days', sign_ups),
            _bar_chart('Appointment requests per day', 'Last 30 days, by the day each request was made', bookings),
        ],
        'month_start': month_start,
        'today': today,
        'portal_active': 'analytics',
        'unread_messages': unread,
    })
