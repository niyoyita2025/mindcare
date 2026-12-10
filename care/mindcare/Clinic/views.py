from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth import get_user_model, logout, update_session_auth_hash
from django.conf import settings
from django.core.paginator import Paginator
from django.core.files.base import ContentFile
from django import forms
from django.shortcuts import redirect, render, get_object_or_404
from django.urls import reverse
from django.contrib import messages
from django.http import JsonResponse, HttpResponseForbidden, HttpResponse
from django.http import FileResponse
from django.views.decorators.http import require_GET, require_POST
from django.db.models import Prefetch, Q, Sum, Max, F, Count
from django.db import transaction
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils import timezone
from datetime import datetime, time, timedelta
from decimal import Decimal
import csv
import hmac
import json
import math
import time
import pyotp
import secrets
import logging
import os
from urllib.parse import urlencode

# REST Framework imports
from rest_framework import viewsets, permissions, mixins
from rest_framework.decorators import action
from rest_framework.response import Response

from .mental_tests import progress_summary, test_summary, available_tests
from .smart_wellness import latest_by_category
from .models import ConnectedDevice
from .client_snapshot import wellness_snapshot
from .forms import (
    RegistrationForm, EmailLoginForm, TwoFactorCodeForm, TwoFactorDisableForm, PasswordChangeForm,
    AppointmentForm, AssessmentForm, ClientAssessmentBuilderForm, MessageForm, AnnouncementForm,
    ContactForm, DashboardContentForm, UserManagementForm, ClinicFormBuilder,
    WebsiteSettingsForm, UrgentHelpSettingsForm, AppointmentStatusForm, ClientAccountForm, build_submission_form,
    build_client_assessment_form,
    ClientProfileForm, NotificationPreferencesForm, DataSharingPreferenceForm,
    StaffManagementForm, AssignmentForm, AssignmentGradeForm, AssignmentGradeScaleForm, DeleteAccountForm,
    PasswordResetEmailForm, NewPasswordForm, WellnessCheckInForm,
    PublicPageSectionForm, PublicPageItemForm, WebsiteLogoForm, WebsiteDetailsForm,
    WelcomeAudioSettingsForm, LegalDocumentForm, LegalDocumentSectionForm, PublicInquiryForm,
    HomeImageForm, SocialLinkForm,
)
from .otp import (
    OTP_LIFETIME_SECONDS, OTP_MAX_ATTEMPTS, OTP_MAX_RESENDS, OTP_MAX_ISSUES_PER_HOUR,
    OTP_RESEND_COOLDOWN_SECONDS, OTPDeliveryError, code_from_post, code_matches,
    format_clock, generate_code, hash_code, is_well_formed, send_verification_email,
)
from .models import (
    Appointment, Assessment, ChatPreference, ClientAssessment, ClientAssessmentQuestion,
    ClientAssessmentSubmission, ClientAssessmentAnswer, ClinicNotification, Message, Announcement, DashboardContent, AccountConsent, ClinicForm,
    ClinicFormField, ClinicFormResponse, ClinicFormAnswer, WebsiteSettings, TwoFactorDevice,
    ClientProfile, ClientActivitySession, StaffMember, Assignment, PasswordResetOTP,
    PublicPageSection, PublicPageItem, WellnessCheckIn, LegalDocument, LegalDocumentSection, PublicInquiry, HomeImage, SocialLink,
)

User = get_user_model()
logger = logging.getLogger(__name__)
# Sign-up keeps pending details in the session; allow time for one resend after expiry.
SIGNUP_SESSION_SECONDS = 30 * 60


def non_client_redirect(user):
    if user.is_superuser:
        return redirect('admin_dashboard')
    if user.is_staff:
        return redirect('admin_messages')
    return None


def startpage(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    public_forms = ClinicForm.objects.filter(is_published=True, assigned_users__isnull=True).distinct().select_related('created_by')
    public_items = PublicPageItem.objects.filter(is_published=True).order_by('display_order', 'id')
    public_sections = PublicPageSection.objects.filter(is_published=True).prefetch_related(
        Prefetch('items', queryset=public_items, to_attr='published_items')
    )
    public_hero = PublicPageSection.objects.filter(key='hero', is_published=True).first()
    visible_public_items = PublicPageItem.objects.filter(
        is_published=True,
        section__is_published=True,
    )
    public_section_list = list(public_sections)
    return render(request, 'Clinic/startpage.html', {
        'public_forms': public_forms,
        'public_sections': public_section_list,
        # Lookup by key so the homepage can show each brief section in the brief's order.
        'section_by_key': {section.key: section for section in public_section_list},
        'public_inquiry_form': PublicInquiryForm(),
        'mental_test_summaries': [test_summary(test) for test in available_tests()[:4]],
        'home_images': HomeImage.objects.filter(is_active=True).order_by('display_order', 'id'),
        'public_hero': public_hero,
        'legal_documents': LegalDocument.objects.filter(is_published=True),
        'public_stats': {
            'clients': User.objects.filter(is_staff=False, is_superuser=False).count(),
            'services': visible_public_items.filter(section__key='care').count(),
            'resources': visible_public_items.filter(section__key='resources').count(),
            'assessments': visible_public_items.filter(section__key='wellbeing').count(),
        },
    })


def public_about(request):
    clinician_section = PublicPageSection.objects.filter(key='clinicians', is_published=True).prefetch_related(
        Prefetch('items', queryset=PublicPageItem.objects.filter(is_published=True).order_by('display_order', 'id'), to_attr='published_items')
    ).first()
    return render(request, 'Clinic/public_about.html', {
        'clinician_section': clinician_section,
        'portal_points': [
            ('Our mission', 'Make compassionate, confidential mental health care easier to access wherever clients are.'),
            ('Clinical philosophy', 'Care is collaborative, trauma-informed, culturally respectful, and grounded in evidence-based practice.'),
            ('Confidentiality', 'Private messages, assessments, appointments, and resources are protected by authenticated access and role-based views.'),
            ('Accessibility', 'Online booking, shared resources, forms, and assessment follow-up help clients stay connected between sessions.'),
        ],
    })


def public_services(request):
    services_section = PublicPageSection.objects.filter(key='care', is_published=True).prefetch_related(
        Prefetch('items', queryset=PublicPageItem.objects.filter(is_published=True).order_by('display_order', 'id'), to_attr='published_items')
    ).first()
    assessment_section = PublicPageSection.objects.filter(key='wellbeing', is_published=True).prefetch_related(
        Prefetch('items', queryset=PublicPageItem.objects.filter(is_published=True).order_by('display_order', 'id'), to_attr='published_items')
    ).first()
    return render(request, 'Clinic/public_services.html', {
        'services_section': services_section,
        'assessment_section': assessment_section,
    })


def service_detail(request, slug):
    item = get_object_or_404(
        PublicPageItem, slug=slug, is_published=True, section__key='care', section__is_published=True,
    )
    related_services = PublicPageItem.objects.filter(
        is_published=True, section=item.section,
    ).exclude(pk=item.pk).order_by('display_order', 'id')[:3]
    return render(request, 'Clinic/service_detail.html', {
        'item': item,
        'related_services': related_services,
    })


def post_login_redirect(user, next_url=''):
    if user.is_superuser:
        return 'admin_dashboard'
    if user.is_staff:
        return 'staff_appointments'
    if next_url:
        return next_url
    return 'dashboard'


def finish_login(request, user, remember_me, next_url=''):
    login(request, user)
    request.session['welcome_audio_login_id'] = secrets.token_urlsafe(16)
    request.session.set_expiry(60 * 60 * 24 * 14 if remember_me else 0)
    request.session['two_factor_verified_user_id'] = user.pk if TwoFactorDevice.objects.filter(user=user, is_confirmed=True).exists() else None
    destination = post_login_redirect(user, next_url)
    if destination in ('admin_dashboard', 'admin_messages', 'staff_appointments', 'dashboard'):
        return redirect(destination)
    if url_has_allowed_host_and_scheme(destination, allowed_hosts={request.get_host()}):
        return redirect(destination)
    return redirect('dashboard')


def verify_totp(device, token):
    totp = pyotp.TOTP(device.secret)
    current_counter = int(time.time() // totp.interval)
    for counter in (current_counter - 1, current_counter, current_counter + 1):
        if device.last_used_counter is not None and counter <= device.last_used_counter:
            continue
        if hmac.compare_digest(totp.at(counter * totp.interval), token):
            device.last_used_counter = counter
            device.save(update_fields=['last_used_counter'])
            return True
    return False


def login_view(request):
    if request.user.is_authenticated:
        if request.user.is_superuser:
            return redirect('admin_dashboard')
        if request.user.is_staff:
            return redirect('staff_appointments')
        return redirect('dashboard')

    next_url = request.GET.get('next') or request.POST.get('next') or ''
    form = EmailLoginForm(request, data=request.POST or None)
    form.fields['username'].label = 'Email address'

    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        remember_me = form.cleaned_data['remember_me']
        device = TwoFactorDevice.objects.filter(user=user, is_confirmed=True).first()
        if device:
            request.session['pending_2fa_user_id'] = user.pk
            request.session['pending_2fa_remember_me'] = remember_me
            request.session['pending_2fa_next'] = next_url
            request.session['pending_2fa_attempts'] = 0
            return redirect('two_factor_login')
        return finish_login(request, user, remember_me, next_url)

    form.fields['username'].widget.attrs.update({
        'placeholder': 'Enter your email or username',
        'autocomplete': 'username',
    })
    form.fields['password'].widget.attrs.update({
        'placeholder': 'Password',
        'autocomplete': 'current-password',
    })

    return render(request, 'Clinic/login.html', {'form': form, 'next': next_url})


def two_factor_login(request):
    user_id = request.session.get('pending_2fa_user_id')
    if not user_id:
        return redirect('login')
    user = get_object_or_404(User, pk=user_id)
    device = get_object_or_404(TwoFactorDevice, user=user, is_confirmed=True)
    form = TwoFactorCodeForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if verify_totp(device, form.cleaned_data['token']):
            remember_me = request.session.pop('pending_2fa_remember_me', False)
            next_url = request.session.pop('pending_2fa_next', '')
            request.session.pop('pending_2fa_user_id', None)
            request.session.pop('pending_2fa_attempts', None)
            return finish_login(request, user, remember_me, next_url)
        attempts = request.session.get('pending_2fa_attempts', 0) + 1
        request.session['pending_2fa_attempts'] = attempts
        form.add_error('token', 'That code is not valid or has already been used.')
        if attempts >= 5:
            for key in ('pending_2fa_user_id', 'pending_2fa_remember_me', 'pending_2fa_next', 'pending_2fa_attempts'):
                request.session.pop(key, None)
            messages.error(request, 'Too many verification attempts. Please sign in again.')
            return redirect('login')
    return render(request, 'Clinic/two_factor_login.html', {'form': form, 'user': user})


def register_view(request):
    if request.user.is_authenticated:
        if request.user.is_superuser:
            return redirect('admin_dashboard')
        if request.user.is_staff:
            return redirect('admin_messages')
        return redirect('dashboard')

    form = RegistrationForm(request.POST or None)

    if request.method == 'POST' and form.is_valid():
        now = timezone.now().timestamp()
        if now - request.session.get('signup_code_sent_at', 0) < OTP_RESEND_COOLDOWN_SECONDS:
            form.add_error(None, 'Please wait one minute before requesting another verification code.')
            return render(request, 'Clinic/register.html', {'form': form})
        code = generate_code()
        pending_user = form.save(commit=False)
        try:
            send_verification_email(
                recipient=form.cleaned_data['email'],
                purpose_label='email verification',
                code=code,
                clinic_name=WebsiteSettings.current().clinic_name,
            )
        except OTPDeliveryError:
            form.add_error(None, 'We could not send a verification code to that email. Check the address or try again later.')
        else:
            # The account is created only after this code is entered correctly.
            request.session['pending_signup'] = {
                'email': form.cleaned_data['email'],
                'full_name': form.cleaned_data['full_name'].strip(),
                'password_hash': pending_user.password,
                'code_hash': hash_code(code),
                'expires_at': now + OTP_LIFETIME_SECONDS,
                'sent_at': now,
                'attempts': 0,
                'resends': 0,
                'status': 'active',
            }
            request.session['signup_code_sent_at'] = now
            request.session.set_expiry(SIGNUP_SESSION_SECONDS)
            return redirect('verify_signup_email')

    return render(request, 'Clinic/register.html', {'form': form})


def _signup_status(pending, now):
    """'active', 'expired' (time ran out or the code was voided) or 'locked' (too many wrong entries)."""
    if pending.get('status') == 'locked':
        return 'locked'
    if pending.get('status') == 'expired' or now >= pending.get('expires_at', 0):
        return 'expired'
    return 'active'


def verify_signup_email(request):
    pending = request.session.get('pending_signup')
    if not pending:
        messages.info(request, 'Start sign-up to request an email verification code.')
        return redirect('register')

    now = timezone.now().timestamp()
    error = ''
    if request.method == 'POST' and request.POST.get('action') == 'resend':
        wait = OTP_RESEND_COOLDOWN_SECONDS - (now - pending.get('sent_at', 0))
        if pending.get('resends', 0) >= OTP_MAX_RESENDS:
            error = 'You have requested the maximum number of codes. Please start sign-up again later.'
        elif wait > 0:
            error = f'Please wait {math.ceil(wait)} seconds before requesting another code.'
        else:
            code = generate_code()
            try:
                send_verification_email(
                    recipient=pending['email'],
                    purpose_label='email verification',
                    code=code,
                    clinic_name=WebsiteSettings.current().clinic_name,
                )
            except OTPDeliveryError:
                error = 'We could not send a new code. Please try again later.'
            else:
                # Issuing a new code replaces the previous one, which can no longer be used.
                pending.update({
                    'code_hash': hash_code(code),
                    'expires_at': now + OTP_LIFETIME_SECONDS,
                    'sent_at': now,
                    'attempts': 0,
                    'resends': pending.get('resends', 0) + 1,
                    'status': 'active',
                })
                request.session['pending_signup'] = pending
                messages.success(request, 'A new code was accepted by the email service. Check your spam folder if it does not arrive.')
                return redirect('verify_signup_email')
    elif request.method == 'POST':
        status = _signup_status(pending, now)
        code = code_from_post(request.POST)
        if status == 'expired':
            pending.update({'status': 'expired', 'code_hash': ''})
            error = 'OTP expired. Request a new code to continue.'
        elif status == 'locked':
            error = 'Too many incorrect attempts. Request a new code to continue.'
        elif not is_well_formed(code):
            error = 'Enter all six digits of the code.'
        elif not code_matches(code, pending.get('code_hash')):
            pending['attempts'] = pending.get('attempts', 0) + 1
            if pending['attempts'] >= OTP_MAX_ATTEMPTS:
                pending.update({'status': 'locked', 'code_hash': ''})
                error = 'Too many incorrect attempts. Request a new code to continue.'
            else:
                error = f'That code is incorrect. {OTP_MAX_ATTEMPTS - pending["attempts"]} attempts left.'
        elif User.objects.filter(email__iexact=pending['email']).exists():
            request.session.pop('pending_signup', None)
            messages.error(request, 'An account with that email already exists. Please sign in.')
            return redirect('login')
        else:
            full_name_parts = pending['full_name'].split(maxsplit=1)
            user = User(
                username=RegistrationForm.username_for_email(pending['email']),
                email=pending['email'],
                first_name=full_name_parts[0],
                last_name=full_name_parts[1] if len(full_name_parts) > 1 else '',
                password=pending['password_hash'],
            )
            with transaction.atomic():
                user.save()
                AccountConsent.objects.create(user=user)
                ClientProfile.objects.create(user=user, email_verified_at=timezone.now())
            request.session.pop('pending_signup', None)
            login(request, user)
            request.session['welcome_audio_login_id'] = secrets.token_urlsafe(16)
            messages.success(request, f'Welcome to {WebsiteSettings.current().clinic_name}, {user.first_name}!')
            return redirect('dashboard')
        request.session['pending_signup'] = pending

    status = _signup_status(pending, now)
    seconds_left = math.ceil(pending['expires_at'] - now) if status == 'active' else 0
    return render(request, 'Clinic/register_verify_email.html', {
        'email': pending['email'],
        'error': error,
        'otp_status': status,
        'seconds_left': seconds_left,
        'clock_text': format_clock(seconds_left),
        'resend_wait': max(0, math.ceil(OTP_RESEND_COOLDOWN_SECONDS - (now - pending.get('sent_at', 0)))),
        'resends_left': max(0, OTP_MAX_RESENDS - pending.get('resends', 0)),
        'lifetime_minutes': OTP_LIFETIME_SECONDS // 60,
    })


def privacy_view(request):
    document = LegalDocument.objects.filter(document_type='privacy', is_published=True).first()
    return render(request, 'Clinic/legal_document.html', {'document': document, 'document_type': 'privacy'})


def terms_view(request):
    document = LegalDocument.objects.filter(document_type='terms', is_published=True).first()
    return render(request, 'Clinic/legal_document.html', {'document': document, 'document_type': 'terms'})


PASSWORD_RESET_REQUEST_MESSAGE = (
    'If an active account matches this email, we will send a six-digit code once the email service '
    'accepts it. Check your spam folder if it does not arrive.'
)
PASSWORD_RESET_INVALID_MESSAGE = 'That code is not valid. Check the code, or request a new one to continue.'


def _issue_password_reset_code(user, now):
    """Replace any open code for this account with a new one and email it.

    Returns the new PasswordResetOTP, or None when the hourly limit is reached or the
    provider does not accept the email. Callers never reveal which of these happened.
    """
    recent_issues = PasswordResetOTP.objects.filter(
        user=user,
        created_at__gte=now - timedelta(hours=1),
    ).count()
    if recent_issues >= OTP_MAX_ISSUES_PER_HOUR:
        return None
    # Invalidate earlier codes first so only the newest one can be used.
    PasswordResetOTP.objects.filter(user=user, consumed_at__isnull=True).update(consumed_at=now)
    code = generate_code()
    otp = PasswordResetOTP.objects.create(
        user=user,
        code_hash=hash_code(code),
        expires_at=now + timedelta(seconds=OTP_LIFETIME_SECONDS),
    )
    try:
        send_verification_email(
            recipient=user.email,
            purpose_label='password reset',
            code=code,
            clinic_name=WebsiteSettings.current().clinic_name,
        )
    except OTPDeliveryError:
        otp.consumed_at = timezone.now()
        otp.save(update_fields=['consumed_at'])
        return None
    return otp


def _reset_clock_timestamp(request):
    """Session-based timer shared by known and unknown emails, so the page looks the same for both."""
    return request.session.get('password_reset_requested_at')


def password_reset_request(request):
    form = PasswordResetEmailForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        email = form.cleaned_data['email'].strip()
        now = timezone.now()
        for key in ('password_reset_otp_id', 'password_reset_verified_user_id', 'password_reset_verified_until'):
            request.session.pop(key, None)
        request.session['password_reset_email'] = email
        request.session['password_reset_requested_at'] = now.timestamp()
        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if user:
            # Cooldown: a code issued moments ago is reused instead of emailing another one.
            recent_otp = PasswordResetOTP.objects.filter(
                user=user,
                consumed_at__isnull=True,
                expires_at__gt=now,
                created_at__gte=now - timedelta(seconds=OTP_RESEND_COOLDOWN_SECONDS),
            ).first()
            otp = recent_otp or _issue_password_reset_code(user, now)
            if otp:
                request.session['password_reset_otp_id'] = otp.pk
        messages.success(request, PASSWORD_RESET_REQUEST_MESSAGE)
        return redirect('password_reset_verify')
    return render(request, 'Clinic/password_reset_request.html', {'form': form})


def password_reset_verify(request):
    requested_at = _reset_clock_timestamp(request)
    if requested_at is None:
        messages.info(request, 'Enter your email address to request a code.')
        return redirect('password_reset')

    now = timezone.now()
    now_ts = now.timestamp()
    otp_id = request.session.get('password_reset_otp_id')
    otp = PasswordResetOTP.objects.select_related('user').filter(pk=otp_id).first() if otp_id else None
    # Expiry is enforced on the server: the stored code's expiry when one exists, otherwise the session timer.
    expires_at = otp.expires_at.timestamp() if otp else requested_at + OTP_LIFETIME_SECONDS
    error = ''

    if request.method == 'POST' and request.POST.get('action') == 'resend':
        wait = OTP_RESEND_COOLDOWN_SECONDS - (now_ts - requested_at)
        if wait > 0:
            error = f'Please wait {math.ceil(wait)} seconds before requesting another code.'
        else:
            email = request.session.get('password_reset_email', '')
            user = User.objects.filter(email__iexact=email, is_active=True).first() if email else None
            if user:
                new_otp = _issue_password_reset_code(user, now)
                if new_otp:
                    request.session['password_reset_otp_id'] = new_otp.pk
            request.session['password_reset_requested_at'] = now_ts
            messages.success(request, PASSWORD_RESET_REQUEST_MESSAGE)
            return redirect('password_reset_verify')
    elif request.method == 'POST':
        code = code_from_post(request.POST)
        usable = otp is not None and otp.consumed_at is None and otp.attempts < OTP_MAX_ATTEMPTS
        if now_ts >= expires_at:
            error = 'OTP expired. Request a new code to continue.'
        elif not is_well_formed(code):
            error = 'Enter all six digits of the code.'
        elif not usable:
            error = PASSWORD_RESET_INVALID_MESSAGE
        else:
            otp.attempts += 1
            otp.save(update_fields=['attempts'])
            if code_matches(code, otp.code_hash):
                otp.consumed_at = now
                otp.save(update_fields=['consumed_at'])
                request.session['password_reset_verified_user_id'] = otp.user_id
                request.session['password_reset_verified_until'] = (now + timedelta(minutes=10)).timestamp()
                request.session.pop('password_reset_otp_id', None)
                request.session.pop('password_reset_requested_at', None)
                return redirect('password_reset_new_password')
            if otp.attempts >= OTP_MAX_ATTEMPTS:
                otp.consumed_at = now
                otp.save(update_fields=['consumed_at'])
            error = PASSWORD_RESET_INVALID_MESSAGE

    seconds_left = max(0, math.ceil(expires_at - now_ts))
    resend_wait = max(0, math.ceil(OTP_RESEND_COOLDOWN_SECONDS - (now_ts - requested_at)))
    status = 'active' if seconds_left > 0 else 'expired'
    return render(request, 'Clinic/password_reset_verify.html', {
        'error': error,
        'otp_status': status,
        'seconds_left': seconds_left,
        'clock_text': format_clock(seconds_left),
        'resend_wait': resend_wait,
        'lifetime_minutes': OTP_LIFETIME_SECONDS // 60,
    })


def password_reset_new_password(request):
    user_id = request.session.get('password_reset_verified_user_id')
    verified_until = request.session.get('password_reset_verified_until', 0)
    if not user_id or timezone.now().timestamp() >= verified_until:
        request.session.pop('password_reset_verified_user_id', None)
        request.session.pop('password_reset_verified_until', None)
        messages.error(request, 'Verify a current reset code before choosing a new password.')
        return redirect('password_reset')
    user = get_object_or_404(User, pk=user_id, is_active=True)
    form = NewPasswordForm(request.POST or None, user=user)
    if request.method == 'POST' and form.is_valid():
        user.set_password(form.cleaned_data['password1'])
        user.save(update_fields=['password'])
        PasswordResetOTP.objects.filter(user=user, consumed_at__isnull=True).update(consumed_at=timezone.now())
        request.session.pop('password_reset_verified_user_id', None)
        request.session.pop('password_reset_verified_until', None)
        messages.success(request, 'Your password has been reset. Sign in with your new password.')
        return redirect('login')
    return render(request, 'Clinic/password_reset_new_password.html', {'form': form})


def logout_view(request):
    if request.user.is_authenticated and not request.user.is_superuser:
        ClientActivitySession.objects.filter(
            user=request.user,
            ended_at__isnull=True,
        ).update(ended_at=F('last_seen_at'))
    logout(request)
    return redirect('startpage')


@login_required
@require_GET
def welcome_audio_settings(request):
    settings_obj = WebsiteSettings.current()
    response = JsonResponse({
        'enabled': settings_obj.welcome_audio_enabled,
        'message': settings_obj.welcome_audio_message,
        'language': settings_obj.welcome_audio_language,
        'voice': settings_obj.welcome_audio_voice,
        'interval': settings_obj.welcome_audio_interval,
    })
    response['Cache-Control'] = 'no-store'
    return response


@login_required
def dashboard(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    today = timezone.localdate()
    today_checkin = WellnessCheckIn.objects.filter(user=request.user, day=today).first()
    checkin_form = WellnessCheckInForm(instance=today_checkin)
    if request.method == 'POST' and request.POST.get('action') == 'wellness_checkin':
        checkin_form = WellnessCheckInForm(request.POST, instance=today_checkin)
        if checkin_form.is_valid():
            checkin = checkin_form.save(commit=False)
            checkin.user = request.user
            checkin.day = today
            checkin.save()
            messages.success(request, 'Your private check-in has been saved.')
            return redirect('dashboard')
        messages.error(request, 'Please choose a mood and stress level before saving.')
    user_items = DashboardContent.objects.filter(user=request.user, active=True)
    targeted_items = DashboardContent.objects.filter(target_users=request.user, active=True)
    shared_items = DashboardContent.objects.filter(shared=True, active=True)
    items = (user_items | targeted_items | shared_items).distinct()

    # Get recent announcements for this user
    recent_cutoff = timezone.now() - timedelta(days=3)
    user_announcements = Announcement.objects.filter(
        Q(target_users=request.user) | Q(target_users__isnull=True),
        is_active=True
    ).distinct()[:3]
    assigned_forms = list(ClinicForm.objects.filter(is_published=True).filter(
        Q(assigned_users=request.user) | Q(assigned_users__isnull=True),
    ).distinct().prefetch_related(Prefetch(
        'responses',
        queryset=ClinicFormResponse.objects.filter(user=request.user).order_by('-submitted_at'),
        to_attr='my_responses',
    )))
    current_time = timezone.localtime().time()
    upcoming_appointments = list(Appointment.objects.filter(
        Q(date__gt=today) | Q(date=today, time__gte=current_time),
        user=request.user,
        status__in=['requested', 'confirmed'],
    ).order_by('date', 'time')[:3])
    recent_messages = Message.objects.filter(
        Q(sender=request.user, recipient__is_staff=True) |
        Q(sender__is_staff=True, recipient=request.user)
    ).select_related('sender', 'recipient').order_by('-created_at')[:4]
    latest_appointment = upcoming_appointments[0] if upcoming_appointments else None

    # Compute unread messages count correctly depending on user role
    if request.user.is_superuser:
        unread_messages = Message.objects.filter(
            sender__is_staff=False,
            recipient__is_staff=True,
            is_read=False,
        ).count()
    else:
        unread_messages = Message.objects.filter(recipient=request.user, is_read=False).count()

    assignments = list(Assignment.objects.filter(
        client=request.user,
        is_published=True,
        status__in=['pending', 'in_progress'],
    ).order_by('due_date', 'due_time')[:5])
    completed_assignments = list(Assignment.objects.filter(
        client=request.user,
        is_published=True,
        status__in=['submitted', 'completed'],
    ).order_by('-submitted_at', '-updated_at')[:5])
    client_assessments = list(ClientAssessmentSubmission.objects.filter(
        user=request.user,
        assessment__status='published',
        assessment__assigned_users=request.user,
    ).select_related('assessment').order_by('status', 'assessment__due_date'))

    journey_next_steps = []
    journey_history = []

    def add_journey_item(target, *, date, category, title, status, detail, url, icon, action):
        target.append({
            'date': date,
            'category': category,
            'title': title,
            'status': status,
            'detail': detail,
            'url': url,
            'icon': icon,
            'action': action,
            'phase': 'recent' if target is journey_history else 'upcoming',
        })

    for appointment in upcoming_appointments:
        appointment_at = timezone.make_aware(
            datetime.combine(appointment.date, appointment.time),
            timezone.get_default_timezone(),
        )
        add_journey_item(
            journey_next_steps, date=appointment_at, category='Appointment', title=appointment.title,
            status=appointment.get_status_display(), detail=f'With {appointment.clinician}',
            url=reverse('appointments'), icon='fa-regular fa-calendar-check', action='View appointment',
        )
    for appointment in Appointment.objects.filter(
        Q(date__lt=today) | Q(date=today, time__lt=current_time),
        user=request.user,
        status='completed',
    ).order_by('-date', '-time')[:2]:
        appointment_at = timezone.make_aware(
            datetime.combine(appointment.date, appointment.time),
            timezone.get_default_timezone(),
        )
        add_journey_item(
            journey_history, date=appointment_at, category='Appointment', title=appointment.title,
            status='Completed', detail=f'Session with {appointment.clinician}',
            url=reverse('appointments'), icon='fa-regular fa-calendar-check', action='View appointments',
        )
    for assignment in assignments:
        is_closed = assignment.scheduling_status() == 'closed'
        add_journey_item(
            journey_history if is_closed else journey_next_steps,
            date=assignment.due_datetime(), category='Assignment', title=assignment.title,
            status=assignment.scheduling_label, detail=f'Due {assignment.due_date:%b %d, %Y}',
            url=reverse('client_assignment', args=[assignment.pk]),
            icon='fa-solid fa-list-check', action='Review assignment' if is_closed else 'Open assignment',
        )
    for assignment in completed_assignments:
        state = assignment.get_status_display()
        detail = f'{assignment.obtained_marks} / {assignment.total_marks} marks' if assignment.obtained_marks is not None else 'Submitted work'
        add_journey_item(
            journey_history, date=assignment.submitted_at or assignment.updated_at,
            category='Assignment', title=assignment.title, status=state, detail=detail,
            url=reverse('client_assignment', args=[assignment.pk]),
            icon='fa-solid fa-list-check', action='View result',
        )
    for submission in client_assessments:
        assessment = submission.assessment
        if submission.status == 'assigned':
            due_at = timezone.make_aware(datetime.combine(assessment.due_date, datetime.min.time()), timezone.get_default_timezone()) if assessment.due_date else submission.created_at
            add_journey_item(
                journey_next_steps, date=due_at, category='Assessment', title=assessment.title,
                status='Not started', detail='An assessment is ready for you.',
                url=reverse('take_client_assessment', args=[submission.pk]),
                icon='fa-regular fa-clipboard', action='Start assessment',
            )
        else:
            add_journey_item(
                journey_history, date=submission.submitted_at or submission.created_at,
                category='Assessment', title=assessment.title, status=submission.get_status_display(),
                detail=f'{submission.percentage}% score' if submission.status == 'graded' else 'Sent for review',
                url=reverse('client_assessment_result', args=[submission.pk]),
                icon='fa-regular fa-clipboard', action='View result',
            )
    for clinic_form in assigned_forms:
        latest_response = clinic_form.my_responses[0] if clinic_form.my_responses else None
        if latest_response:
            add_journey_item(
                journey_history, date=latest_response.submitted_at, category='Form', title=clinic_form.title,
                status='Completed', detail='Your response has been recorded.',
                url=reverse('client_form_response', args=[latest_response.pk]),
                icon='fa-regular fa-file-lines', action='View response',
            )
        else:
            add_journey_item(
                journey_next_steps, date=timezone.now(), category='Form', title=clinic_form.title,
                status='Ready', detail=clinic_form.description or 'A form is ready for you to complete.',
                url=reverse('submit_clinic_form', args=[clinic_form.pk]),
                icon='fa-regular fa-file-lines', action='Open form',
            )
    journey_next_steps.sort(key=lambda item: item['date'])
    journey_recent = sorted(journey_history, key=lambda item: item['date'], reverse=True)[:3]
    journey_recent.reverse()
    journey_items = journey_recent + journey_next_steps[:5]

    context = {
        'items': items,
        'today': today,
        'wellness_checkin_form': checkin_form,
        'today_checkin': today_checkin,
        'wellness_checkins': list(WellnessCheckIn.objects.filter(
            user=request.user, day__gte=today - timedelta(days=6), day__lte=today,
        ).order_by('day')),
        'wellness_percent': round(len(list(WellnessCheckIn.objects.filter(user=request.user, day__gte=today - timedelta(days=6), day__lte=today))) * 100 / 7),
        'recent_cutoff': recent_cutoff,
        'hero_image': HomeImage.objects.filter(is_active=True).order_by('display_order', 'id').first(),
        'announcements': user_announcements,
        'assigned_forms': assigned_forms,
        'journey_items': journey_items,
        'journey_next_step': journey_next_steps[0]['title'] if journey_next_steps else 'You are all caught up',
        'unread_messages': Message.objects.filter(recipient=request.user, is_read=False).count(),
        'upcoming_appointments': upcoming_appointments,
        'latest_appointment': latest_appointment,
        'recent_messages': recent_messages,
        # Completed = self-screening results plus clinic assessments the client has submitted or that were graded.
        'assessment_count': (
            Assessment.objects.filter(user=request.user).count()
            + ClientAssessmentSubmission.objects.filter(
                user=request.user, status__in=['submitted', 'graded'],
            ).count()
        ),
        # Forms still waiting for this client's response (the card shows these, not every form).
        'forms_needing_attention': sum(1 for clinic_form in assigned_forms if not clinic_form.my_responses),
        'assignments': assignments,
        'completed_assignments': completed_assignments,
        'client_assessments': client_assessments,
        'staff_members': StaffMember.objects.filter(is_active=True),
        'mental_progress': progress_summary(request.user)[:3],
        'smart_rows': latest_by_category(request.user),
        'smart_device_count': ConnectedDevice.objects.filter(user=request.user, connection_status='connected').count(),
        'wellness_snapshot': wellness_snapshot(request.user),
    }
    return render(request, 'Clinic/client_home_workspace.html', {**context, 'portal_active': 'dashboard'})


@login_required
def appointments(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    if request.method == 'POST' and request.POST.get('action') == 'cancel':
        appointment = get_object_or_404(Appointment, pk=request.POST.get('appointment_id'), user=request.user)
        if appointment.status in ('requested', 'confirmed') and appointment.date >= timezone.localdate():
            appointment.status = 'cancelled'
            appointment.save(update_fields=['status'])
            messages.success(request, 'Appointment cancelled.')
        else:
            messages.error(request, 'This appointment can no longer be cancelled online.')
        return redirect('appointments')
    elif request.method == 'POST' and request.POST.get('action') == 'reschedule':
        appointment = get_object_or_404(Appointment, pk=request.POST.get('appointment_id'), user=request.user, status='requested')
        form = AppointmentForm(request.POST, instance=appointment)
        if form.is_valid():
            form.save()
            messages.success(request, 'Your revised appointment request was saved.')
            return redirect('appointments')
        appointment_form = form
    elif request.method == 'POST':
        form = AppointmentForm(request.POST)
        if form.is_valid():
            appointment = form.save(commit=False)
            appointment.user = request.user
            appointment.save()
            messages.success(request, 'Appointment request sent to the clinic.')
            return redirect('appointments')
        appointment_form = form
    else:
        initial = {}
        service_slug = request.GET.get('service', '')
        if service_slug:
            pre_service = PublicPageItem.objects.filter(
                slug=service_slug, is_published=True, section__key='care', section__is_published=True,
            ).first()
            if pre_service:
                initial = {'service': pre_service, 'title': pre_service.title}
        form = AppointmentForm(initial=initial)
        appointment_form = form

    user_appointments = Appointment.objects.filter(user=request.user).order_by('-date', '-time')
    new_clinic_notification_count = ClinicNotification.objects.filter(user=request.user, is_read=False).count()
    clinic_notifications = list(ClinicNotification.objects.filter(user=request.user).order_by('-created_at')[:8])
    ClinicNotification.objects.filter(user=request.user, is_read=False).update(is_read=True)
    today = timezone.localdate()
    return render(request, 'Clinic/client_appointments.html', {
        'form': appointment_form,
        'preselected_service': appointment_form.initial.get('service'),
        'appointments': user_appointments,
        'upcoming_appointments': user_appointments.filter(date__gte=today, status__in=['requested', 'confirmed']).order_by('date', 'time'),
        'past_appointments': user_appointments.filter(
            Q(date__lt=today) | Q(status__in=['completed', 'cancelled', 'rejected'])
        ).order_by('-date', '-time'),
        'requested_count': user_appointments.filter(status='requested').count(),
        'confirmed_count': user_appointments.filter(status='confirmed').count(),
        'completed_count': user_appointments.filter(status='completed').count(),
        'cancelled_count': user_appointments.filter(status='cancelled').count(),
        'clinic_notifications': clinic_notifications,
        'appointment_notifications': clinic_notifications,
        'new_clinic_notification_count': new_clinic_notification_count,
        'unread_clinic_notifications': 0,
        'unread_messages': Message.objects.filter(recipient=request.user, is_read=False).count(),
        'portal_active': 'appointments',
    })


@login_required
def assessments(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    if request.method == 'POST':
        form = AssessmentForm(request.POST)
        if form.is_valid():
            # Calculate PHQ-9 score
            questions = ['q1', 'q2', 'q3', 'q4', 'q5', 'q6', 'q7', 'q8', 'q9']
            score = sum(int(form.cleaned_data[q]) for q in questions)
            max_score = 27

            # Determine result
            if score <= 4:
                result = "Minimal depression"
            elif score <= 9:
                result = "Mild depression"
            elif score <= 14:
                result = "Moderate depression"
            elif score <= 19:
                result = "Moderately severe depression"
            else:
                result = "Severe depression"

            # Save assessment
            assessment = Assessment.objects.create(
                user=request.user,
                assessment_type=form.cleaned_data['assessment_type'],
                score=score,
                max_score=max_score,
                result=result
            )

            messages.success(request, f'Assessment completed! Your score: {score}/{max_score} - {result}')
            return redirect('assessments')
    else:
        form = AssessmentForm()

    user_assessments = Assessment.objects.filter(user=request.user)
    context = {
        'form': form,
        'assessments': user_assessments,
        'unread_messages': Message.objects.filter(recipient=request.user, is_read=False).count(),
        'portal_active': 'assessments',
        'website_settings': WebsiteSettings.current(),
    }
    return render(request, 'Clinic/assessments_workspace.html', context)


@login_required
def client_assessments(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    submissions = ClientAssessmentSubmission.objects.filter(
        user=request.user,
        assessment__status='published',
        assessment__assigned_users=request.user,
    ).select_related('assessment').order_by('status', 'assessment__due_date')
    submission_list = list(submissions)
    total = len(submission_list)
    completed = sum(1 for item in submission_list if item.status == 'graded')
    in_progress = sum(1 for item in submission_list if item.status == 'submitted')
    pending = sum(1 for item in submission_list if item.status == 'assigned')
    return render(request, 'Clinic/client_assessments.html', {
        'submissions': submission_list,
        'assessment_totals': {
            'total': total,
            'completed': completed,
            'in_progress': in_progress,
            'pending': pending,
            'overall_percent': round(completed * 100 / total) if total else 0,
        },
        'portal_active': 'assessments',
        'unread_messages': Message.objects.filter(recipient=request.user, is_read=False).count(),
    })


@login_required
def take_client_assessment(request, submission_id):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    submission = get_object_or_404(
        ClientAssessmentSubmission.objects.select_related('assessment').prefetch_related('assessment__questions'),
        pk=submission_id,
        user=request.user,
        assessment__status='published',
        assessment__assigned_users=request.user,
    )
    if submission.status != 'assigned':
        return redirect('client_assessment_result', submission_id=submission.pk)
    response_form = build_client_assessment_form(
        submission.assessment,
        request.POST if request.method == 'POST' else None,
    )
    if request.method == 'POST' and response_form.is_valid():
        with transaction.atomic():
            submission = ClientAssessmentSubmission.objects.select_for_update().get(pk=submission.pk)
            if submission.status != 'assigned':
                return redirect('client_assessment_result', submission_id=submission.pk)
            score = 0
            ungraded_answers = False
            questions = list(submission.assessment.questions.all())
            max_score = sum(question.points for question in questions)
            for question in questions:
                response = response_form.cleaned_data[f'question_{question.pk}']
                normalized_response = response if isinstance(response, list) else [response]
                correct_answers = question.correct_answers or []
                if question.question_type == 'short_answer' and not correct_answers:
                    is_correct = None
                    awarded_points = 0
                    ungraded_answers = True
                else:
                    expected = {str(answer).strip().casefold() for answer in correct_answers}
                    actual = {str(answer).strip().casefold() for answer in normalized_response}
                    is_correct = actual == expected
                    awarded_points = question.points if is_correct else 0
                    score += awarded_points
                ClientAssessmentAnswer.objects.create(
                    submission=submission,
                    question=question,
                    response=normalized_response,
                    is_correct=is_correct,
                    awarded_points=awarded_points,
                )
            submission.score = score
            submission.max_score = max_score
            submission.percentage = (Decimal(score * 100) / Decimal(max_score)).quantize(Decimal('0.01')) if max_score else Decimal('0')
            submission.status = 'submitted' if ungraded_answers else 'graded'
            submission.submitted_at = timezone.now()
            submission.save(update_fields=['score', 'max_score', 'percentage', 'status', 'submitted_at'])
        messages.success(request, 'Your assessment was submitted securely.')
        return redirect('client_assessment_result', submission_id=submission.pk)
    return render(request, 'Clinic/take_client_assessment.html', {
        'submission': submission,
        'assessment': submission.assessment,
        'form': response_form,
        'portal_active': 'assessments',
        'unread_messages': Message.objects.filter(recipient=request.user, is_read=False).count(),
    })


@login_required
def client_assessment_result(request, submission_id):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    submission = get_object_or_404(
        ClientAssessmentSubmission.objects.select_related('assessment').prefetch_related('answers__question'),
        pk=submission_id,
        user=request.user,
        assessment__assigned_users=request.user,
    )
    if submission.status == 'assigned':
        return redirect('take_client_assessment', submission_id=submission.pk)
    return render(request, 'Clinic/client_assessment_result.html', {
        'submission': submission,
        'portal_active': 'assessments',
        'unread_messages': Message.objects.filter(recipient=request.user, is_read=False).count(),
    })


@login_required
def resources(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    resources_list = DashboardContent.objects.filter(active=True).filter(
        Q(user=request.user) | Q(target_users=request.user) | Q(shared=True)
    ).distinct()
    category = request.GET.get('category', '')
    search_query = request.GET.get('q', '').strip()
    valid_categories = dict(DashboardContent.RESOURCE_CATEGORIES)
    if category in valid_categories:
        resources_list = resources_list.filter(category=category)
    else:
        category = ''
    if search_query:
        resources_list = resources_list.filter(
            Q(title__icontains=search_query) | Q(body__icontains=search_query)
        )
    return render(request, 'Clinic/resources_workspace.html', {
        'resources': resources_list.order_by('-created_at'),
        'categories': DashboardContent.RESOURCE_CATEGORIES,
        'active_category': category,
        'search_query': search_query,
        'unread_messages': Message.objects.filter(recipient=request.user, is_read=False).count(),
        'portal_active': 'resources',
    })


@login_required
def contact(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    preference, _ = ChatPreference.objects.get_or_create(user=request.user, contact=request.user)
    if request.method == 'POST' and request.POST.get('action') in ('edit_message', 'delete_message'):
        message = get_object_or_404(Message, pk=request.POST.get('message_id'))
        if message.sender_id != request.user.pk or request.user not in (message.sender, message.recipient):
            return HttpResponseForbidden()
        if request.POST.get('action') == 'delete_message':
            message.delete()
            messages.success(request, 'Message deleted.')
        else:
            content = request.POST.get('content', '').strip()
            if not content:
                messages.error(request, 'Message content cannot be empty.')
            else:
                message.content = content
                message.edited_at = timezone.now()
                message.save(update_fields=['content', 'edited_at'])
                messages.success(request, 'Message updated.')
        return redirect('contact')
    if request.method == 'POST' and request.POST.get('action') == 'archive_conversation':
        preference.is_archived = not preference.is_archived
        preference.save(update_fields=['is_archived'])
        messages.success(request, 'Conversation archived.' if preference.is_archived else 'Conversation restored.')
        return redirect('contact')
    if request.method == 'POST' and request.POST.get('action') == 'delete_conversation':
        Message.objects.filter(
            Q(sender=request.user, recipient__is_staff=True) |
            Q(sender__is_staff=True, recipient=request.user)
        ).delete()
        preference.is_archived = False
        preference.save(update_fields=['is_archived'])
        messages.success(request, 'Conversation deleted.')
        return redirect('contact')
    if request.method == 'POST' and request.POST.get('action') == 'save_chat_preferences':
        accent_color = request.POST.get('accent_color', '')
        theme = request.POST.get('theme', 'light')
        wallpaper = request.POST.get('wallpaper', 'soft')
        if (
            len(accent_color) != 7
            or not accent_color.startswith('#')
            or any(character not in '0123456789abcdefABCDEF' for character in accent_color[1:])
            or theme not in ('light', 'dark')
            or wallpaper not in dict(ChatPreference.WALLPAPER_CHOICES)
        ):
            messages.error(request, 'Choose valid chat appearance settings.')
        else:
            preference.accent_color = accent_color
            preference.theme = theme
            preference.wallpaper = wallpaper
            preference.save(update_fields=['accent_color', 'theme', 'wallpaper'])
            messages.success(request, 'Chat appearance saved.')
        return redirect('contact')
    if request.method == 'POST':
        form = ContactForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            reply_to = None
            if request.POST.get('reply_to'):
                reply_to = get_object_or_404(
                    Message.objects.filter(Q(sender=request.user) | Q(recipient=request.user)),
                    pk=request.POST.get('reply_to'),
                )
                if form.cleaned_data['recipient'] not in (reply_to.sender, reply_to.recipient):
                    return HttpResponseForbidden()
            Message.objects.create(
                sender=request.user,
                recipient=form.cleaned_data['recipient'],
                content=form.cleaned_data['message'],
                reply_to=reply_to,
                attachment=form.cleaned_data['attachment'],
            )
            if preference.is_archived:
                preference.is_archived = False
                preference.save(update_fields=['is_archived'])
            messages.success(request, 'Message sent successfully!')
            return redirect('contact')
    else:
        form = ContactForm(user=request.user)

    sent_messages = Message.objects.filter(sender=request.user, recipient__is_staff=True)
    received_messages = Message.objects.filter(sender__is_staff=True, recipient=request.user)
    unread_before_read = received_messages.filter(is_read=False).count()
    received_messages.filter(is_read=False).update(is_read=True)
    messages_list = (sent_messages | received_messages).select_related('sender', 'recipient', 'reply_to').order_by('created_at')
    total_messages = messages_list.count()

    return render(request, 'Clinic/contact_workspace.html', {
        'form': form,
        'conversation_messages': messages_list,
        'message_totals': {'total': total_messages, 'unread': unread_before_read, 'read': total_messages - unread_before_read},
        'client_profile': ClientProfile.objects.filter(user=request.user).first(),
        'chat_preference': preference,
        'portal_active': 'messages',
        'unread_messages': Message.objects.filter(recipient=request.user, is_read=False).count(),
    })


def _admin_activity_chart(today):
    """Clients, appointments and assignments per month for the last six months (real records)."""
    months = []
    year, month = today.year, today.month
    for _ in range(6):
        months.insert(0, (year, month))
        month -= 1
        if month == 0:
            month, year = 12, year - 1
    rows = []
    for year, month in months:
        start = datetime(year, month, 1).date()
        end_year, end_month = (year + 1, 1) if month == 12 else (year, month + 1)
        end = datetime(end_year, end_month, 1).date()
        clients = User.objects.filter(is_superuser=False, is_staff=False, date_joined__date__gte=start, date_joined__date__lt=end).count()
        appointments = Appointment.objects.filter(date__gte=start, date__lt=end).count()
        assignments = Assignment.objects.filter(due_date__gte=start, due_date__lt=end).count()
        rows.append({'label': start.strftime('%b'), 'clients': clients, 'appointments': appointments, 'assignments': assignments})
    peak = max([max(r['clients'], r['appointments'], r['assignments']) for r in rows] + [1])
    for r in rows:
        r['clients_h'] = round(r['clients'] * 100 / peak)
        r['appointments_h'] = round(r['appointments'] * 100 / peak)
        r['assignments_h'] = round(r['assignments'] * 100 / peak)
    return rows


# Admin views
@user_passes_test(lambda u: u.is_superuser)
def admin_dashboard(request):
    today = timezone.localdate()
    total_users = User.objects.filter(is_superuser=False, is_staff=False, is_active=True).count()
    total_appointments = Appointment.objects.count()
    total_assessments = Assessment.objects.count()
    unread_messages = Message.objects.filter(
        sender__is_staff=False, recipient__is_staff=True, is_read=False
    ).count()

    recent_users = User.objects.filter(is_superuser=False, is_staff=False).order_by('-date_joined')[:5]
    today_appointments = Appointment.objects.filter(date=today).exclude(status='cancelled').count()
    pending_appointments = Appointment.objects.filter(status='requested').count()
    status_counts = {
        status: Appointment.objects.filter(status=status).count()
        for status, _label in Appointment._meta.get_field('status').choices
    }
    upcoming_appointment_count = Appointment.objects.filter(
        date__gte=today, status__in=['requested', 'confirmed']
    ).count()
    recent_appointments = Appointment.objects.select_related('user').filter(
        date__gte=today
    ).exclude(status='cancelled').order_by('date', 'time')[:5]
    recent_messages = Message.objects.filter(
        sender__is_staff=False, recipient__is_staff=True
    ).select_related('sender', 'recipient').order_by('-created_at')[:5]
    recent_assessments = Assessment.objects.select_related('user').order_by('-completed_at')[:4]
    assignment_records = list(
        Assignment.objects.filter(is_published=True).select_related('client', 'graded_by')
    )
    assignment_status_counts = {'active': 0, 'upcoming': 0, 'closed': 0}
    for assignment in assignment_records:
        status = assignment.scheduling_status()
        if status in ('available', 'in_progress'):
            assignment_status_counts['active'] += 1
        elif status == 'scheduled':
            assignment_status_counts['upcoming'] += 1
        elif status in ('closed', 'overdue'):
            assignment_status_counts['closed'] += 1
    assignment_dashboard_rows = sorted(
        (assignment for assignment in assignment_records if assignment.scheduling_status() in ('scheduled', 'available', 'in_progress', 'overdue', 'closed')),
        key=lambda assignment: assignment.due_datetime(),
    )[:8]
    assignment_percentages = [assignment.percentage for assignment in assignment_records if assignment.percentage is not None]

    context = {
        'total_users': total_users,
        'total_appointments': total_appointments,
        'total_assessments': total_assessments,
        'unread_messages': unread_messages,
        'recent_users': recent_users,
        'recent_appointments': recent_appointments,
        'recent_messages': recent_messages,
        'recent_assessments': recent_assessments,
        'today_appointments': today_appointments,
        'pending_appointments': pending_appointments,
        'appointment_notifications': Appointment.objects.select_related('user').filter(
            status='requested'
        ).order_by('-created_at')[:8],
        'status_counts': status_counts,
        'appointment_statuses': Appointment._meta.get_field('status').choices,
        'upcoming_appointment_count': upcoming_appointment_count,
        'new_clients': User.objects.filter(is_superuser=False, is_staff=False, date_joined__date__gte=today - timedelta(days=6)).count(),
        'active_staff_count': StaffMember.objects.filter(is_active=True).count(),
        'assignments': assignment_dashboard_rows,
        'assignment_status_counts': assignment_status_counts,
        'assignment_submitted_count': sum(bool(assignment.submitted_at) for assignment in assignment_records),
        'assignment_graded_count': sum(assignment.status == 'completed' for assignment in assignment_records),
        'form_count': ClinicForm.objects.count(),
        'assignment_student_count': len(assignment_records),
        'activity_chart': _admin_activity_chart(today),
        'top_services': list(PublicPageItem.objects.filter(section__key='care', is_published=True).order_by('display_order', 'id')[:3]),
        'upcoming_list': list(Appointment.objects.select_related('user').filter(
            date__gte=today, status__in=['requested', 'confirmed']).order_by('date', 'time')[:3]),
        'status_rows': [{'label': label, 'count': status_counts.get(code, 0)} for code, label in Appointment._meta.get_field('status').choices],
        'home_photo': HomeImage.objects.filter(is_active=True).order_by('display_order', 'id').first(),
        'completed_percent': round(status_counts.get('completed', 0) * 100 / sum(status_counts.values())) if sum(status_counts.values()) else 0,
        'assignment_average_percentage': round(sum(assignment_percentages) / len(assignment_percentages), 1) if assignment_percentages else None,
        'pending_assignment_count': assignment_status_counts['active'] + assignment_status_counts['upcoming'],
        'today': today,
        'portal_active': 'dashboard',
        'unread_messages': unread_messages,
    }
    return render(request, 'Clinic/admin_dashboard_workspace.html', context)


@user_passes_test(lambda u: u.is_superuser)
def admin_users(request):
    users = User.objects.filter(is_superuser=False).select_related(
        'clinic_profile',
    ).prefetch_related('account_consents').order_by('-date_joined')
    editing_user = get_object_or_404(User, pk=request.GET.get('edit'), is_superuser=False) if request.GET.get('edit') else None
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'delete':
            target = get_object_or_404(User, pk=request.POST.get('user_id'), is_superuser=False)
            target.delete()
            messages.success(request, 'User account deleted.')
            return redirect('admin_users')
        if action == 'edit':
            target = get_object_or_404(User, pk=request.POST.get('user_id'), is_superuser=False)
            form = UserManagementForm(request.POST, instance=target)
            if form.is_valid():
                form.save()
                messages.success(request, 'User account updated.')
                return redirect('admin_users')
            editing_user = target
        else:
            form = RegistrationForm(request.POST)
            if form.is_valid():
                form.save()
                messages.success(request, 'Client account created.')
                return redirect('admin_users')
    elif editing_user:
        form = UserManagementForm(instance=editing_user)
    else:
        form = RegistrationForm()
    ClientActivitySession.objects.filter(
        ended_at__isnull=True,
        last_seen_at__lt=timezone.now() - timedelta(minutes=2),
    ).update(ended_at=F('last_seen_at'))
    activity_by_user = {
        row['user_id']: row
        for row in ClientActivitySession.objects.values('user_id').annotate(
            seconds=Sum('active_seconds'),
            last_active=Max('last_seen_at'),
        )
    }
    users = list(users)
    for account in users:
        summary = activity_by_user.get(account.pk, {})
        seconds = summary.get('seconds') or 0
        days, remainder = divmod(seconds, 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes, _seconds = divmod(remainder, 60)
        account.active_time_display = (
            f'{days}d {hours:02}:{minutes:02}' if days
            else f'{hours:02}:{minutes:02}'
        )
        account.last_activity = summary.get('last_active')
    month_start = timezone.localdate().replace(day=1)
    reg_stats = {
        'total': len(users),
        'active': sum(1 for account in users if account.is_active),
        'verified': sum(1 for account in users if getattr(getattr(account, 'clinic_profile', None), 'email_verified_at', None)),
        'this_month': sum(1 for account in users if account.date_joined.date() >= month_start),
    }
    return render(request, 'Clinic/admin_account_manager.html', {
        'users': users,
        'reg_stats': reg_stats,
        'form': form,
        'editing_user': editing_user,
        'portal_active': 'clients',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_activity(request):
    ClientActivitySession.objects.filter(
        ended_at__isnull=True,
        last_seen_at__lt=timezone.now() - timedelta(minutes=2),
    ).update(ended_at=F('last_seen_at'))

    search_term = request.GET.get('q', '').strip()[:100]
    start_value = request.GET.get('start_date', '').strip()
    end_value = request.GET.get('end_date', '').strip()
    start_date = end_date = None
    try:
        if start_value:
            start_date = forms.DateField().clean(start_value)
        if end_value:
            end_date = forms.DateField().clean(end_value)
        if start_date and end_date and start_date > end_date:
            raise forms.ValidationError('The start date must be before the end date.')
    except forms.ValidationError:
        messages.error(request, 'Choose valid dates and make sure the start date is not after the end date.')
        start_date = end_date = None

    session_records = ClientActivitySession.objects.select_related('user')
    user_search = (
        Q(user__username__icontains=search_term)
        | Q(user__email__icontains=search_term)
        | Q(user__first_name__icontains=search_term)
        | Q(user__last_name__icontains=search_term)
    )
    if search_term:
        session_records = session_records.filter(user_search)
    if start_date:
        session_records = session_records.filter(started_at__date__gte=start_date)
    if end_date:
        session_records = session_records.filter(started_at__date__lte=end_date)

    if request.method == 'POST' and request.POST.get('action') == 'delete_session':
        activity_session = get_object_or_404(
            ClientActivitySession,
            pk=request.POST.get('session_id'),
        )
        activity_session.delete()
        messages.success(request, 'The activity session record was deleted.')
        query_params = {
            key: request.POST.get(key, '')
            for key in ('q', 'start_date', 'end_date', 'page')
            if request.POST.get(key, '')
        }
        query_string = urlencode(query_params)
        return redirect(f"{reverse('admin_activity')}?{query_string}" if query_string else 'admin_activity')

    totals = {
        row['user_id']: row
        for row in session_records.values('user_id').annotate(
            seconds=Sum('active_seconds'),
            last_active=Max('last_seen_at'),
            session_count=Count('id'),
        )
    }
    participants_query = User.objects.filter(is_superuser=False)
    if search_term:
        participants_query = participants_query.filter(
            Q(username__icontains=search_term)
            | Q(email__icontains=search_term)
            | Q(first_name__icontains=search_term)
            | Q(last_name__icontains=search_term)
        )
    participants = []
    for account in participants_query.order_by('first_name', 'last_name', 'username'):
        summary = totals.get(account.pk, {})
        seconds = summary.get('seconds') or 0
        hours, remainder = divmod(seconds, 3600)
        minutes, remainder = divmod(remainder, 60)
        days, hours = divmod(hours, 24)
        account.active_time_display = (
            f'{days}d {hours:02}:{minutes:02}:{remainder:02}' if days
            else f'{hours:02}:{minutes:02}:{remainder:02}'
        )
        account.activity_session_count = summary.get('session_count', 0)
        account.last_activity = summary.get('last_active')
        participants.append(account)

    sessions_page = Paginator(session_records.order_by('-started_at'), 50).get_page(request.GET.get('page'))
    sessions = list(sessions_page.object_list)
    for activity_session in sessions:
        seconds = activity_session.active_seconds
        hours, remainder = divmod(seconds, 3600)
        minutes, remainder = divmod(remainder, 60)
        days, hours = divmod(hours, 24)
        activity_session.duration_display = (
            f'{days}d {hours:02}:{minutes:02}:{remainder:02}' if days
            else f'{hours:02}:{minutes:02}:{remainder:02}'
        )

    active_cutoff = timezone.now() - timedelta(days=7)
    total_seconds = sum(row.get('seconds') or 0 for row in totals.values())
    hours, remainder = divmod(total_seconds, 3600)
    minutes = remainder // 60
    for account in participants:
        account.is_recently_active = bool(account.last_activity and account.last_activity >= active_cutoff)
    activity_stats = {
        'total_sessions': session_records.count(),
        'active_users': sum(1 for account in participants if account.activity_session_count),
        'total_active_time': f'{hours}h {minutes:02}m',
        'range_label': (
            f'{start_value} – {end_value}' if start_value and end_value
            else f'From {start_value}' if start_value
            else f'Until {end_value}' if end_value
            else 'All activity'
        ),
    }

    return render(request, 'Clinic/admin_activity.html', {
        'activity_stats': activity_stats,
        'participants': participants,
        'activity_sessions': sessions,
        'sessions_page': sessions_page,
        'search_term': search_term,
        'start_date': start_value,
        'end_date': end_value,
        'portal_active': 'activity',
        'unread_messages': Message.objects.filter(
            sender__is_staff=False,
            recipient__is_staff=True,
            is_read=False,
        ).count(),
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_staff(request):
    editing_staff = get_object_or_404(StaffMember, pk=request.GET.get('edit')) if request.GET.get('edit') else None
    if request.method == 'POST':
        if request.POST.get('action') == 'delete':
            staff_member = get_object_or_404(StaffMember, pk=request.POST.get('staff_id'))
            staff_image = staff_member.image
            staff_member.delete()
            if staff_image:
                staff_image.delete(save=False)
            messages.success(request, 'Staff profile deleted.')
            return redirect('admin_staff')
        editing_staff = get_object_or_404(StaffMember, pk=request.POST.get('staff_id')) if request.POST.get('staff_id') else None
        previous_image = editing_staff.image if editing_staff else None
        form = StaffManagementForm(request.POST, request.FILES, instance=editing_staff)
        if form.is_valid():
            staff_member = form.save(commit=False)
            if form.cleaned_data.get('remove_image'):
                staff_member.image = ''
            staff_member.save()
            if previous_image and previous_image.name != staff_member.image.name:
                previous_image.delete(save=False)
            messages.success(request, 'Staff profile saved.')
            return redirect('admin_staff')
    elif editing_staff:
        form = StaffManagementForm(instance=editing_staff)
    else:
        form = StaffManagementForm()
    return render(request, 'Clinic/admin_staff_workspace.html', {
        'form': form,
        'editing_staff': editing_staff,
        'staff_members': StaffMember.objects.select_related('user').all(),
        'portal_active': 'staff',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


def notify_assignment_deadline_extended(assignment):
    due = timezone.localtime(assignment.due_datetime())
    due_label = f'{due:%A, %B} {due.day}, {due.year} at {due:%I:%M %p}'
    ClinicNotification.objects.create(
        user=assignment.client,
        title='Assignment deadline extended',
        message=f'The deadline for {assignment.title} was extended to {due_label}. You may continue working until then.',
    )


@user_passes_test(lambda user: user.is_staff)
def admin_assignments(request):
    managed_assignments = Assignment.objects.all()
    if not request.user.is_superuser:
        managed_assignments = managed_assignments.filter(created_by=request.user)
    editing_assignment = get_object_or_404(managed_assignments, pk=request.GET.get('edit')) if request.GET.get('edit') else None
    grade_scale = WebsiteSettings.current()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'save_grade_scale':
            grade_scale_form = AssignmentGradeScaleForm(request.POST, instance=grade_scale)
            if grade_scale_form.is_valid():
                grade_scale_form.save()
                messages.success(request, 'Assignment grade scale updated.')
            else:
                messages.error(request, 'Set grade thresholds from A through D in descending order.')
            return redirect('admin_assignments')
        if action in ('publish', 'unpublish'):
            assignment = get_object_or_404(managed_assignments, pk=request.POST.get('assignment_id'))
            was_published = assignment.is_published
            assignment.is_published = action == 'publish'
            assignment.save(update_fields=['is_published', 'updated_at'])
            if assignment.is_published and not was_published:
                ClinicNotification.objects.create(
                    user=assignment.client,
                    title='New assignment available',
                    message=f'{assignment.title} is now available in your dashboard.',
                )
            messages.success(request, 'Assignment published to its client.' if assignment.is_published else 'Assignment unpublished.')
            return redirect('admin_assignments')
        if action in ('publish_all', 'unpublish_all'):
            source = get_object_or_404(managed_assignments, pk=request.POST.get('assignment_id'))
            group = managed_assignments.filter(
                shared_with_all=True, created_by=source.created_by, title=source.title,
                due_date=source.due_date, start_date=source.start_date,
            )
            opening = action == 'publish_all'
            changed = 0
            for item in group:
                if item.is_published == opening:
                    continue
                if not opening and (item.started_at or item.submitted_at):
                    continue
                item.is_published = opening
                item.save(update_fields=['is_published', 'updated_at'])
                changed += 1
                if opening:
                    ClinicNotification.objects.create(
                        user=item.client,
                        title='New assignment available',
                        message=f'{item.title} is now available in your dashboard.',
                    )
            messages.success(request, f'{source.title} is now open for {changed} client(s).' if opening else f'{source.title} was hidden from {changed} client(s).')
            return redirect('admin_assignments')
        if action == 'delete':
            assignment = get_object_or_404(managed_assignments, pk=request.POST.get('assignment_id'))
            document = assignment.document
            assignment.delete()
            if document:
                document.delete(save=False)
            messages.success(request, 'Assignment deleted.')
            return redirect('admin_assignments')
        if action == 'extend_deadline':
            assignment = get_object_or_404(managed_assignments, pk=request.POST.get('assignment_id'))
            try:
                new_date = forms.DateField().clean(request.POST.get('new_due_date'))
                new_time = forms.TimeField(required=False).clean(request.POST.get('new_due_time')) or time.max
                new_due = timezone.make_aware(
                    datetime.combine(new_date, new_time),
                    timezone.get_default_timezone(),
                )
            except forms.ValidationError:
                messages.error(request, 'Enter a valid extended deadline.')
                return redirect('admin_assignments')
            if assignment.submitted_at or assignment.status in ('submitted', 'completed'):
                messages.error(request, 'A submitted assignment cannot be reopened by changing its deadline.')
            elif new_due <= max(assignment.due_datetime(), timezone.now()):
                messages.error(request, 'The new deadline must be later than the current deadline and current time.')
            else:
                assignment.due_date = new_date
                assignment.due_time = None if new_time == time.max else new_time
                assignment.save(update_fields=['due_date', 'due_time', 'updated_at'])
                notify_assignment_deadline_extended(assignment)
                messages.success(request, f'The deadline for {assignment.title} was extended and the client was notified.')
            return redirect('admin_assignments')
        if action == 'grade':
            assignment = get_object_or_404(managed_assignments, pk=request.POST.get('assignment_id'))
            grade_form = AssignmentGradeForm(request.POST, instance=assignment)
            if not assignment.submitted_at:
                messages.error(request, 'A student must submit the assignment before it can be graded.')
            elif grade_form.is_valid():
                assignment = grade_form.save(commit=False)
                assignment.status = 'completed'
                assignment.graded_by = request.user
                assignment.graded_at = timezone.now()
                assignment.save(update_fields=['obtained_marks', 'grade_feedback', 'status', 'graded_by', 'graded_at', 'updated_at'])
                messages.success(request, f'{assignment.title} was graded. The student can now view the result.')
            else:
                messages.error(request, 'Check the score and feedback. Obtained marks cannot exceed total marks.')
            return redirect('admin_assignments')

        editing_assignment = get_object_or_404(managed_assignments, pk=request.POST.get('assignment_id')) if request.POST.get('assignment_id') else None
        previous_document = editing_assignment.document if editing_assignment else None
        previous_deadline = editing_assignment.due_datetime() if editing_assignment else None
        form = AssignmentForm(request.POST, request.FILES, instance=editing_assignment)
        if form.is_valid():
            selected_clients = list(form.cleaned_data['clients'])
            if form.cleaned_data['all_clients']:
                selected_clients = list(User.objects.filter(is_active=True, is_staff=False, is_superuser=False))
            if editing_assignment:
                previous_client = editing_assignment.client
                was_published = editing_assignment.is_published
                assignment = form.save(commit=False)
                assignment.client = selected_clients[0]
                assignment.save()
                if assignment.is_published and (not was_published or assignment.client_id != previous_client.pk):
                    ClinicNotification.objects.create(
                        user=assignment.client,
                        title='Assignment available',
                        message=f'{assignment.title} is available in your dashboard.',
                    )
                if assignment.due_datetime() > previous_deadline:
                    notify_assignment_deadline_extended(assignment)
            else:
                uploaded_document = request.FILES.get('document')
                assignment = None
                for client in selected_clients:
                    assignment = form.save(commit=False)
                    assignment.pk = None
                    assignment.client = client
                    assignment.created_by = request.user
                    assignment.shared_with_all = bool(form.cleaned_data['all_clients'])
                    if uploaded_document:
                        uploaded_document.seek(0)
                        assignment.document.save(uploaded_document.name, ContentFile(uploaded_document.read()), save=False)
                    assignment.save()
                    if assignment.is_published:
                        ClinicNotification.objects.create(
                            user=client,
                            title='New assignment available',
                            message=f'{assignment.title} is available in your dashboard.',
                        )
            if previous_document and assignment and previous_document.name != assignment.document.name:
                previous_document.delete(save=False)
            messages.success(request, 'Assignment saved for the selected client or clients.')
            return redirect('admin_assignments')
    elif editing_assignment:
        form = AssignmentForm(instance=editing_assignment)
    else:
        form = AssignmentForm()
    return render(request, 'Clinic/admin_assignments_scheduling.html', {
        'form': form,
        'editing_assignment': editing_assignment,
        'assignments': managed_assignments.select_related('client', 'created_by', 'graded_by'),
        'grade_scale_form': AssignmentGradeScaleForm(instance=grade_scale),
        'portal_active': 'assignments',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_public_pages(request):
    return redirect('admin_public_page', section_key='care')


@user_passes_test(lambda user: user.is_superuser)
def admin_public_page(request, section_key):
    section = get_object_or_404(PublicPageSection, key=section_key)
    editing_item = get_object_or_404(PublicPageItem, pk=request.GET.get('edit'), section=section) if request.GET.get('edit') else None
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'save_section':
            section_form = PublicPageSectionForm(request.POST, instance=section)
            if section_form.is_valid():
                section = section_form.save()
                if section.key == 'hero':
                    settings_obj = WebsiteSettings.current()
                    settings_obj.homepage_heading = section.heading
                    settings_obj.homepage_intro = section.description
                    settings_obj.homepage_mood_prompt = section.mood_prompt
                    settings_obj.homepage_next_session = {
                        'name': section.session_name,
                        'time': section.session_detail,
                        'status': section.session_status,
                        'initials': section.session_initials,
                    }
                    settings_obj.save()
                messages.success(request, 'Public page section settings saved.')
                return redirect('admin_public_page', section_key=section.key)
            form = PublicPageItemForm(instance=editing_item, section=section)
        elif action in ('publish', 'unpublish', 'delete'):
            item = get_object_or_404(PublicPageItem, pk=request.POST.get('item_id'), section=section)
            if action == 'delete':
                old_image = item.image
                item.delete()
                if old_image:
                    old_image.delete(save=False)
                messages.success(request, 'Public page item deleted.')
            elif action == 'publish':
                if section.key == 'steps' and not item.image:
                    messages.error(request, 'Add an image before publishing this step.')
                elif section.key == 'testimonials' and not item.consent_obtained:
                    messages.error(request, 'Record client consent before publishing this testimonial.')
                else:
                    item.is_published = True
                    item.published_at = item.published_at or timezone.now()
                    item.save(update_fields=['is_published', 'published_at', 'updated_at'])
                    messages.success(request, 'Public page item published.')
            else:
                item.is_published = False
                item.save(update_fields=['is_published', 'updated_at'])
                messages.success(request, 'Public page item unpublished.')
            return redirect('admin_public_page', section_key=section.key)
        elif action == 'rename_category':
            old_name = request.POST.get('old_category', '').strip()
            new_name = request.POST.get('new_category', '').strip()[:80]
            if not old_name or not new_name:
                messages.error(request, 'Enter both the current and the new category name.')
            else:
                updated = section.items.filter(category=old_name).update(category=new_name)
                messages.success(request, f'Renamed category "{old_name}" to "{new_name}" on {updated} service(s).')
            return redirect('admin_public_page', section_key=section.key)
        else:
            editing_item = get_object_or_404(PublicPageItem, pk=request.POST.get('item_id'), section=section) if request.POST.get('item_id') else None
            previous_image = editing_item.image if editing_item else None
            form = PublicPageItemForm(request.POST, request.FILES, instance=editing_item, section=section)
            if editing_item is None:
                form.instance.section = section
            if form.is_valid():
                item = form.save(commit=False)
                item.section = section
                if item.is_published:
                    item.published_at = item.published_at or timezone.now()
                item.save()
                if previous_image and previous_image.name != item.image.name:
                    previous_image.delete(save=False)
                messages.success(request, 'Public page item saved.')
                return redirect('admin_public_page', section_key=section.key)
            section_form = PublicPageSectionForm(instance=section)
    else:
        section_form = PublicPageSectionForm(instance=section)
        form = PublicPageItemForm(instance=editing_item, section=section)
        if editing_item is None:
            form.instance.section = section

    items = section.items.all()
    search_query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '')
    if search_query:
        items = items.filter(
            Q(title__icontains=search_query) |
            Q(subtitle__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(body__icontains=search_query) |
            Q(display_name__icontains=search_query)
        )
    if status_filter == 'published':
        items = items.filter(is_published=True)
    elif status_filter in ('draft', 'unpublished'):
        items = items.filter(is_published=False)
    service_categories = list(
        section.items.exclude(category='').values('category').annotate(total=Count('id', distinct=True)).order_by('category')
    ) if section.key == 'care' else []
    return render(request, 'Clinic/admin_public_page.html', {
        'section': section,
        'service_categories': service_categories,
        'section_form': section_form,
        'form': form,
        'editing_item': editing_item,
        'items': items,
        'search_query': search_query,
        'status_filter': status_filter,
        'section_choices': PublicPageSection.SECTION_CHOICES,
        'portal_active': 'public_page',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_public_page_preview(request, item_id):
    item = get_object_or_404(PublicPageItem.objects.select_related('section'), pk=item_id)
    return render(request, 'Clinic/admin_public_page_preview.html', {
        'item': item,
        'portal_active': 'public_page',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


def _simple_manager(request, *, model, form_class, url_name, template, portal_active, title, intro, empty_text, delete_message):
    """Shared list + add/edit/delete screen for small website-content records."""
    editing = None
    edit_id = request.POST.get('item_id') if request.method == 'POST' else request.GET.get('edit')
    if edit_id:
        editing = get_object_or_404(model, pk=edit_id)
    form = form_class(instance=editing)
    if request.method == 'POST':
        action = request.POST.get('action', 'save')
        if action in ('delete', 'show', 'hide') and editing is None:
            return redirect(url_name)
        if action == 'delete':
            old_image = getattr(editing, 'image', None)
            editing.delete()
            if old_image:
                old_image.delete(save=False)
            messages.success(request, delete_message)
            return redirect(url_name)
        if action in ('show', 'hide'):
            flag = 'is_active' if hasattr(editing, 'is_active') else 'is_published'
            setattr(editing, flag, action == 'show')
            editing.save()
            return redirect(url_name)
        form = form_class(request.POST, request.FILES, instance=editing)
        if form.is_valid():
            previous_image = getattr(editing, 'image', None) if editing else None
            saved = form.save()
            new_image = getattr(saved, 'image', None)
            if previous_image and new_image and previous_image.name != new_image.name:
                previous_image.delete(save=False)
            messages.success(request, 'Changes saved.' if editing else 'Added successfully.')
            return redirect(url_name)
    return render(request, template, {
        'items': model.objects.all(),
        'form': form,
        'editing': editing,
        'page_title': title,
        'page_intro': intro,
        'empty_text': empty_text,
        'list_url': reverse(url_name),
        'portal_active': portal_active,
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_home_images(request):
    return _simple_manager(
        request, model=HomeImage, form_class=HomeImageForm, url_name='admin_home_images',
        template='Clinic/admin_home_images.html', portal_active='home_images',
        title='Homepage images',
        intro='Upload the photos shown on the public home page. Use Order to choose which one appears first.',
        empty_text='No photos yet. Add the first one using the form.',
        delete_message='Photo deleted.',
    )


@user_passes_test(lambda user: user.is_superuser)
def admin_social_links(request):
    return _simple_manager(
        request, model=SocialLink, form_class=SocialLinkForm, url_name='admin_social_links',
        template='Clinic/admin_social_links.html', portal_active='social_links',
        title='Social media links',
        intro='Choose a platform, paste its link, and show or hide it in the website footer.',
        empty_text='No social links yet. Add the first one using the form.',
        delete_message='Link deleted.',
    )


@user_passes_test(lambda user: user.is_superuser)
def admin_legal_documents(request):
    selected_type = request.GET.get('type') or request.POST.get('document_type', '')
    if selected_type not in dict(LegalDocument.DOCUMENT_TYPES):
        selected_type = ''
    document = None
    if selected_type:
        document, _ = LegalDocument.objects.get_or_create(
            document_type=selected_type,
            defaults={'title': dict(LegalDocument.DOCUMENT_TYPES)[selected_type], 'body': ''},
        )
    editing_section = None
    section_id = request.POST.get('section_id') if request.method == 'POST' else request.GET.get('edit_section')
    if document and section_id:
        editing_section = get_object_or_404(LegalDocumentSection, pk=section_id, document=document)

    form = LegalDocumentForm(instance=document) if document else None
    section_form = LegalDocumentSectionForm(instance=editing_section) if document else None
    if request.method == 'POST':
        action = request.POST.get('action', 'save_document')
        if not document:
            return redirect('admin_legal_documents')
        if action == 'delete_document':
            document_images = [section.image for section in document.sections.all() if section.image]
            image = document.image
            document.delete()
            for old_image in [image, *document_images]:
                old_image.delete(save=False)
            messages.success(request, 'Document and its sections deleted.')
            return redirect('admin_legal_documents')
        if action == 'delete_section':
            section = get_object_or_404(LegalDocumentSection, pk=request.POST.get('section_id'), document=document)
            image = section.image
            section.delete()
            document.save()
            if image:
                image.delete(save=False)
            messages.success(request, 'Section deleted.')
            return redirect(f"{reverse('admin_legal_documents')}?type={selected_type}#sections")
        if action == 'save_section':
            section_form = LegalDocumentSectionForm(request.POST, request.FILES, instance=editing_section)
            if section_form.is_valid():
                previous_image = editing_section.image if editing_section else None
                section = section_form.save(commit=False)
                section.document = document
                section.save()
                document.save()
                if previous_image and previous_image.name != section.image.name:
                    previous_image.delete(save=False)
                messages.success(request, 'Section saved.')
                return redirect(f"{reverse('admin_legal_documents')}?type={selected_type}#sections")
        else:
            form = LegalDocumentForm(request.POST, request.FILES, instance=document)
            if form.is_valid():
                previous_image = document.image
                saved = form.save()
                if previous_image and previous_image.name != saved.image.name:
                    previous_image.delete(save=False)
                messages.success(request, f'{saved.get_document_type_display()} details saved.')
                return redirect(f"{reverse('admin_legal_documents')}?type={selected_type}#sections")
    return render(request, 'Clinic/admin_legal_documents.html', {
        'document': document,
        'form': form,
        'section_form': section_form,
        'editing_section': editing_section,
        'document_sections': document.sections.all() if document else [],
        'document_types': LegalDocument.DOCUMENT_TYPES,
        'legal_cards': [
            {
                'key': key,
                'label': label,
                'exists': LegalDocument.objects.filter(document_type=key).exists(),
                'published': LegalDocument.objects.filter(document_type=key, is_published=True).exists(),
                'updated_at': LegalDocument.objects.filter(document_type=key).values_list('updated_at', flat=True).first(),
            }
            for key, label in LegalDocument.DOCUMENT_TYPES
        ],
        'selected_type': selected_type,
        'portal_active': 'legal_documents',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


@login_required
def download_assignment_document(request, assignment_id):
    assignments = Assignment.objects.exclude(document='')
    if request.user.is_superuser:
        assignment = get_object_or_404(assignments, pk=assignment_id)
    elif request.user.is_staff:
        return HttpResponseForbidden()
    else:
        assignment = get_object_or_404(assignments, pk=assignment_id, client=request.user, is_published=True)
        if assignment.scheduling_status() in ('scheduled', 'closed'):
            return HttpResponseForbidden()
    return FileResponse(
        assignment.document.open('rb'),
        as_attachment=True,
        filename=os.path.basename(assignment.document.name),
    )


@login_required
def client_assignment(request, assignment_id):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    assignment = get_object_or_404(
        Assignment.objects.select_related('client'),
        pk=assignment_id,
        client=request.user,
        is_published=True,
    )
    current_status = assignment.scheduling_status()
    submitted_answer_values = {}
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'start':
            if current_status != 'available':
                messages.error(request, 'This assignment is not available to start right now.')
            else:
                assignment.started_at = timezone.now()
                assignment.status = 'in_progress'
                assignment.save(update_fields=['started_at', 'status', 'updated_at'])
                messages.success(request, 'Assignment started. You can submit your work when ready.')
            return redirect('client_assignment', assignment_id=assignment.pk)
        if action == 'submit':
            current_status = assignment.scheduling_status()
            can_submit = current_status in ('available', 'in_progress', 'overdue')
            if not can_submit:
                messages.error(request, 'The submission period for this assignment has ended.')
            else:
                submission = request.POST.get('submission', '').strip()
                questions = assignment.questions or []
                answer_errors = []
                for index, question in enumerate(questions):
                    answer = request.POST.get(f'assignment_choice_{index}', '').strip()
                    if answer not in question.get('options', []):
                        answer_errors.append(f'Choose an answer for question {index + 1}.')
                    else:
                        submitted_answer_values[str(index)] = answer
                if answer_errors:
                    messages.error(request, ' '.join(answer_errors))
                elif not submission and not questions:
                    messages.error(request, 'Enter your response before submitting the assignment.')
                elif len(submission) > 20000:
                    messages.error(request, 'Your response must be 20,000 characters or fewer.')
                else:
                    now = timezone.now()
                    assignment.submitted_content = submission
                    assignment.started_at = assignment.started_at or now
                    assignment.submitted_at = now
                    assignment.submitted_answers = submitted_answer_values
                    assignment.is_late = now >= assignment.due_datetime()
                    assignment.status = 'submitted'
                    assignment.save(update_fields=[
                        'submitted_content', 'submitted_answers', 'started_at', 'submitted_at', 'is_late',
                        'status', 'updated_at',
                    ])
                    messages.success(request, 'Your assignment was submitted successfully.')
                    return redirect('client_assignment', assignment_id=assignment.pk)
            current_status = assignment.scheduling_status()
    question_rows = [
        {
            'prompt': question.get('prompt', ''),
            'options': question.get('options', []),
            'selected': submitted_answer_values.get(str(index), ''),
        }
        for index, question in enumerate(assignment.questions or [])
    ]
    return render(request, 'Clinic/client_assignment.html', {
        'assignment': assignment,
        'assignment_status': current_status,
        'submitted_answer_values': submitted_answer_values,
        'question_rows': question_rows,
        'can_start': current_status == 'available',
        'can_submit': current_status in ('available', 'in_progress', 'overdue'),
        'portal_active': 'assignments',
    })


@user_passes_test(lambda u: u.is_superuser)
def admin_announcements(request):
    editing_announcement = get_object_or_404(Announcement, pk=request.GET.get('edit')) if request.GET.get('edit') else None
    if request.method == 'POST':
        action = request.POST.get('action')
        if action in ('delete', 'toggle'):
            announcement = get_object_or_404(Announcement, pk=request.POST.get('announcement_id'))
            if action == 'delete':
                attachment = announcement.attachment
                picture = announcement.image
                announcement.delete()
                if attachment:
                    attachment.delete(save=False)
                if picture:
                    picture.delete(save=False)
                messages.success(request, 'Announcement deleted.')
            else:
                announcement.is_active = not announcement.is_active
                announcement.published_at = timezone.now() if announcement.is_active else None
                announcement.save(update_fields=['is_active', 'published_at'])
                messages.success(request, 'Announcement publication updated.')
            return redirect('admin_announcements')
        editing_announcement = get_object_or_404(Announcement, pk=request.POST.get('announcement_id')) if request.POST.get('announcement_id') else None
        previous_attachment = editing_announcement.attachment if editing_announcement else None
        previous_image = editing_announcement.image if editing_announcement else None
        form = AnnouncementForm(request.POST, request.FILES, instance=editing_announcement)
        if form.is_valid():
            announcement = form.save(commit=False)
            if not announcement.pk:
                announcement.created_by = request.user
            if announcement.is_active and not announcement.published_at:
                announcement.published_at = timezone.now()
            elif not announcement.is_active:
                announcement.published_at = None
            announcement.save()
            form.save_m2m()
            if (
                previous_attachment
                and previous_attachment.name != announcement.attachment.name
            ):
                previous_attachment.delete(save=False)
            if previous_image and previous_image.name != announcement.image.name:
                previous_image.delete(save=False)
            messages.success(request, 'Announcement created successfully!')
            return redirect('admin_announcements')
    else:
        form = AnnouncementForm(instance=editing_announcement)

    announcements = Announcement.objects.order_by('-created_at')
    return render(request, 'Clinic/admin_announcement_manager.html', {
        'form': form,
        'announcements': announcements,
        'editing_announcement': editing_announcement,
        'portal_active': 'announcements',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


@login_required
@require_GET
def download_announcement_attachment(request, announcement_id):
    announcements = Announcement.objects.exclude(attachment='')
    if not request.user.is_superuser:
        announcements = announcements.filter(is_active=True).filter(
            Q(target_users=request.user) | Q(target_users__isnull=True)
        ).distinct()
    announcement = get_object_or_404(announcements, pk=announcement_id)
    response = FileResponse(
        announcement.attachment.open('rb'),
        as_attachment=True,
        filename=os.path.basename(announcement.attachment.name),
    )
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@user_passes_test(lambda u: u.is_superuser)
def admin_dashboard_content(request):
    editing_content = get_object_or_404(DashboardContent, pk=request.GET.get('edit')) if request.GET.get('edit') else None
    if request.method == 'POST':
        action = request.POST.get('action')
        if action in ('publish', 'unpublish'):
            content = get_object_or_404(DashboardContent, pk=request.POST.get('content_id'))
            was_active = content.active
            content.active = action == 'publish'
            content.save(update_fields=['active'])
            if content.active and not was_active:
                recipient_ids = set(content.target_users.values_list('id', flat=True))
                if content.user_id:
                    recipient_ids.add(content.user_id)
                if content.shared:
                    recipient_ids = set(User.objects.filter(
                        is_active=True, is_staff=False, is_superuser=False,
                    ).values_list('id', flat=True))
                for client_id in recipient_ids:
                    ClinicNotification.objects.create(
                        user_id=client_id,
                        title='New resource available',
                        message=f'{content.title} is available in your dashboard.',
                    )
            messages.success(request, 'Content published.' if content.active else 'Content unpublished.')
            return redirect('admin_dashboard_content')
        if action == 'delete':
            content = get_object_or_404(DashboardContent, pk=request.POST.get('content_id'))
            image_file = content.image
            content.delete()
            if image_file:
                image_file.delete(save=False)
            messages.success(request, 'Dashboard content deleted.')
            return redirect('admin_dashboard_content')
        editing_content = get_object_or_404(DashboardContent, pk=request.POST.get('content_id')) if request.POST.get('content_id') else None
        previous_image = editing_content.image if editing_content else None
        form = DashboardContentForm(request.POST, request.FILES, instance=editing_content)
        if form.is_valid():
            old_recipient_ids = set()
            if editing_content and editing_content.active:
                if editing_content.shared:
                    old_recipient_ids = set(User.objects.filter(
                        is_active=True, is_staff=False, is_superuser=False,
                    ).values_list('id', flat=True))
                else:
                    old_recipient_ids = set(editing_content.target_users.values_list('id', flat=True))
                    if editing_content.user_id:
                        old_recipient_ids.add(editing_content.user_id)
            content = form.save(commit=False)
            if content.shared:
                content.user = None
            content.save()
            form.save_m2m()
            if content.active:
                new_recipient_ids = set(content.target_users.values_list('id', flat=True))
                if content.user_id:
                    new_recipient_ids.add(content.user_id)
                if content.shared:
                    new_recipient_ids = set(User.objects.filter(
                        is_active=True, is_staff=False, is_superuser=False,
                    ).values_list('id', flat=True))
                for client_id in new_recipient_ids - old_recipient_ids:
                    ClinicNotification.objects.create(
                        user_id=client_id,
                        title='New resource available',
                        message=f'{content.title} is available in your dashboard.',
                    )
            if previous_image and previous_image.name != content.image.name:
                previous_image.delete(save=False)
            messages.success(request, 'Dashboard content saved.')
            return redirect('admin_dashboard_content')
    elif editing_content:
        form = DashboardContentForm(instance=editing_content)
    else:
        form = DashboardContentForm()

    contents = DashboardContent.objects.order_by('-created_at')
    return render(request, 'Clinic/admin_content_manager.html', {
        'form': form,
        'contents': contents,
        'editing_content': editing_content,
        'portal_active': 'resources',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_appointments(request):
    if request.method == 'POST':
        appointment = get_object_or_404(Appointment, pk=request.POST.get('appointment_id'))
        old_status = appointment.status
        action = request.POST.get('action') or 'status_update'
        if action == 'reschedule':
            form = AppointmentForm(request.POST, instance=appointment)
            if form.is_valid():
                appointment = form.save()
                ClinicNotification.objects.create(
                    user=appointment.user,
                    appointment=appointment,
                    title='Appointment rescheduled',
                    message=f'{appointment.title} was moved to {appointment.date:%B %d, %Y} at {appointment.time:%I:%M %p}.',
                )
                messages.success(request, 'Appointment date and time updated.')
                return redirect('admin_appointments')
            messages.error(request, 'Choose a valid future date and time.')
        else:
            form = AppointmentStatusForm(request.POST, instance=appointment)
            if form.is_valid():
                appointment = form.save()
                if old_status != appointment.status:
                    ClinicNotification.objects.create(
                        user=appointment.user,
                        appointment=appointment,
                        title=f'Appointment {appointment.get_status_display().lower()}',
                        message=f'Your {appointment.title} request for {appointment.date:%B %d, %Y} at {appointment.time:%I:%M %p} is now {appointment.get_status_display().lower()}.',
                    )
                messages.success(request, 'Appointment updated.')
                return redirect('admin_appointments')
            messages.error(request, 'Please correct the appointment details.')
    appointments_list = Appointment.objects.select_related('user')
    status_filter = request.GET.get('status', '')
    date_filter = request.GET.get('range', 'all')
    search_query = request.GET.get('q', '').strip()
    if status_filter in dict(Appointment._meta.get_field('status').choices):
        appointments_list = appointments_list.filter(status=status_filter)
    today = timezone.localdate()
    if date_filter == 'today':
        appointments_list = appointments_list.filter(date=today)
    elif date_filter == 'upcoming':
        appointments_list = appointments_list.filter(date__gte=today).exclude(status='cancelled')
    elif date_filter == 'past':
        appointments_list = appointments_list.filter(date__lt=today)
    if search_query:
        appointments_list = appointments_list.filter(
            Q(user__first_name__icontains=search_query) |
            Q(user__last_name__icontains=search_query) |
            Q(user__email__icontains=search_query) |
            Q(title__icontains=search_query)
        )
    if request.GET.get('format') == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="clinic-appointments.csv"'
        writer = csv.writer(response)
        writer.writerow(['Client', 'Email', 'Appointment', 'Date', 'Time', 'Clinician', 'Status', 'Notes'])
        for appointment in appointments_list.order_by('date', 'time'):
            writer.writerow([
                appointment.user.get_full_name() or appointment.user.username,
                appointment.user.email,
                appointment.title,
                appointment.date,
                appointment.time,
                appointment.clinician,
                appointment.get_status_display(),
                appointment.notes,
            ])
        return response
    status_counts = {
        status: Appointment.objects.filter(status=status).count()
        for status, _label in Appointment._meta.get_field('status').choices
    }
    return render(request, 'Clinic/admin_appointments_workspace_full.html', {
        'appointments': appointments_list.order_by('date', 'time'),
        'status_filter': status_filter,
        'date_filter': date_filter,
        'search_query': search_query,
        'status_counts': status_counts,
        'total_appointments': sum(status_counts.values()),
        'appointment_statuses': Appointment._meta.get_field('status').choices,
        'staff_members': StaffMember.objects.filter(is_active=True).order_by('full_name'),
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
        'portal_active': 'appointments',
    })


@login_required
def staff_appointments(request):
    if not request.user.is_staff or request.user.is_superuser:
        return HttpResponseForbidden()
    staff_profile = StaffMember.objects.filter(user=request.user, is_active=True).first()
    if not staff_profile:
        return render(request, 'Clinic/staff_appointments.html', {
            'staff_profile': None,
            'appointments': [],
            'requested_count': 0,
            'confirmed_count': 0,
            'portal_active': 'appointments',
            'unread_messages': Message.objects.filter(recipient=request.user, is_read=False).count(),
        })

    assigned_appointments = Appointment.objects.select_related('user').filter(
        clinician__iexact=staff_profile.full_name,
    )
    if request.method == 'POST' and request.POST.get('action') == 'confirm':
        appointment = get_object_or_404(assigned_appointments, pk=request.POST.get('appointment_id'))
        if appointment.status != 'requested':
            messages.error(request, 'Only pending appointment requests can be confirmed.')
        else:
            appointment.status = 'confirmed'
            appointment.save(update_fields=['status', 'updated_at'])
            ClinicNotification.objects.create(
                user=appointment.user,
                appointment=appointment,
                title='Appointment confirmed',
                message=f'Your {appointment.title} appointment on {appointment.date:%B %d, %Y} at {appointment.time:%I:%M %p} has been confirmed by {staff_profile.full_name}.',
            )
            messages.success(request, 'Appointment confirmed. The client has been notified.')
        return redirect('staff_appointments')

    return render(request, 'Clinic/staff_appointments.html', {
        'staff_profile': staff_profile,
        'appointments': assigned_appointments.order_by('date', 'time'),
        'requested_count': assigned_appointments.filter(status='requested').count(),
        'confirmed_count': assigned_appointments.filter(status='confirmed').count(),
        'portal_active': 'appointments',
        'unread_messages': Message.objects.filter(recipient=request.user, is_read=False).count(),
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_assessments(request):
    editing_assessment = get_object_or_404(
        ClientAssessment,
        pk=request.GET.get('edit'),
    ) if request.GET.get('edit') else None
    if request.method == 'POST' and request.POST.get('action') == 'delete_client_assessment':
        client_assessment = get_object_or_404(ClientAssessment, pk=request.POST.get('assessment_id'))
        client_assessment.delete()
        messages.success(request, 'Assessment and its submissions were deleted.')
        return redirect('admin_assessments')
    if request.method == 'POST':
        editing_assessment = get_object_or_404(
            ClientAssessment,
            pk=request.POST.get('assessment_id'),
        ) if request.POST.get('assessment_id') else None
        form = ClientAssessmentBuilderForm(request.POST, instance=editing_assessment)
        if form.is_valid():
            if form.cleaned_data['status'] == 'published' and not form.cleaned_data['assigned_users'].exists():
                form.add_error('assigned_users', 'Select at least one client before publishing.')
            elif editing_assessment and editing_assessment.submissions.filter(status__in=['submitted', 'graded']).exists():
                form.add_error('questions_json', 'This assessment has submissions and its questions are locked.')
            else:
                with transaction.atomic():
                    client_assessment = form.save(commit=False)
                    if not client_assessment.pk:
                        client_assessment.created_by = request.user
                    client_assessment.save()
                    form.save_m2m()
                    client_assessment.questions.all().delete()
                    for index, question_data in enumerate(form.cleaned_data['questions_json']):
                        ClientAssessmentQuestion.objects.create(
                            assessment=client_assessment,
                            prompt=question_data['prompt'],
                            question_type=question_data['type'],
                            options=question_data['options'],
                            correct_answers=question_data['correct_answers'],
                            points=question_data['points'],
                            order=index,
                        )
                    if client_assessment.status == 'published':
                        for client_user in client_assessment.assigned_users.all():
                            _, created = ClientAssessmentSubmission.objects.get_or_create(
                                assessment=client_assessment,
                                user=client_user,
                            )
                            if created:
                                ClinicNotification.objects.create(
                                    user=client_user,
                                    title='New assessment available',
                                    message=f'{client_assessment.title} is available in your dashboard.',
                                )
                messages.success(request, 'Assessment published to selected clients.' if client_assessment.status == 'published' else 'Assessment draft saved.')
                return redirect('admin_assessments')
    elif editing_assessment:
        form = ClientAssessmentBuilderForm(instance=editing_assessment)
    else:
        form = ClientAssessmentBuilderForm(initial={'status': 'draft', 'questions_json': '[]'})
    assessments_list = Assessment.objects.select_related('user').order_by('-completed_at')
    return render(request, 'Clinic/admin_assessment_manager.html', {
        'assessments': assessments_list,
        'client_assessments': ClientAssessment.objects.prefetch_related('assigned_users', 'submissions').all(),
        'form': form,
        'editing_assessment': editing_assessment,
        'portal_active': 'assessments',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_assessment_results(request, assessment_id):
    client_assessment = get_object_or_404(ClientAssessment, pk=assessment_id)
    if request.method == 'POST' and request.POST.get('action') == 'grade':
        submission = get_object_or_404(
            ClientAssessmentSubmission.objects.select_related('assessment'),
            pk=request.POST.get('submission_id'),
            assessment=client_assessment,
        )
        answers = list(submission.answers.select_related('question').filter(is_correct__isnull=True))
        try:
            grades = {
                answer.pk: int(request.POST.get(f'answer_{answer.pk}', '0'))
                for answer in answers
            }
            if any(grade < 0 or grade > answer.question.points for answer in answers for grade in [grades[answer.pk]]):
                raise ValueError
        except (TypeError, ValueError):
            messages.error(request, 'Enter a valid score no greater than the question marks.')
        else:
            with transaction.atomic():
                for answer in answers:
                    answer.awarded_points = grades[answer.pk]
                    answer.is_correct = answer.awarded_points == answer.question.points
                    answer.save(update_fields=['awarded_points', 'is_correct'])
                submission.score = sum(answer.awarded_points for answer in submission.answers.all())
                submission.max_score = client_assessment.max_score
                submission.percentage = (Decimal(submission.score * 100) / Decimal(submission.max_score)).quantize(Decimal('0.01')) if submission.max_score else Decimal('0')
                submission.status = 'graded'
                submission.save(update_fields=['score', 'max_score', 'percentage', 'status'])
            messages.success(request, 'Assessment graded and result shared with the client.')
            return redirect('admin_assessment_results', assessment_id=client_assessment.pk)
    submissions = client_assessment.submissions.select_related('user').prefetch_related('answers__question')
    return render(request, 'Clinic/admin_assessment_results.html', {
        'client_assessment': client_assessment,
        'submissions': submissions,
        'portal_active': 'assessments',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_forms(request):
    editing_form = get_object_or_404(ClinicForm, pk=request.GET.get('edit')) if request.GET.get('edit') else None
    if request.method == 'POST':
        action = request.POST.get('action')
        if action in ('share', 'unpublish'):
            clinic_form = get_object_or_404(ClinicForm, pk=request.POST.get('form_id'))
            was_published = clinic_form.is_published
            clinic_form.is_published = action == 'share'
            clinic_form.save(update_fields=['is_published'])
            if action == 'share':
                if not was_published:
                    recipients = clinic_form.assigned_users.filter(
                        is_active=True, is_staff=False, is_superuser=False,
                    )
                    if not recipients.exists():
                        recipients = User.objects.filter(is_active=True, is_staff=False, is_superuser=False)
                    for client in recipients:
                        ClinicNotification.objects.create(
                            user=client,
                            title='New form available',
                            message=f'{clinic_form.title} is available in your dashboard.',
                        )
                messages.success(
                    request,
                    'Form published to selected clients.' if clinic_form.assigned_users.exists()
                    else 'Form published to all active clients.',
                )
            else:
                messages.success(request, 'Form unpublished.')
            return redirect('admin_forms')
        if action == 'delete':
            clinic_form = get_object_or_404(ClinicForm, pk=request.POST.get('form_id'))
            clinic_form.delete()
            messages.success(request, 'Form and its responses deleted.')
            return redirect('admin_forms')
        editing_form = get_object_or_404(ClinicForm, pk=request.POST.get('form_id')) if request.POST.get('form_id') else None
        form = ClinicFormBuilder(request.POST, request.FILES, instance=editing_form)
        if form.is_valid():
            has_responses = editing_form and editing_form.responses.exists()
            if has_responses:
                saved_specs = [
                    {
                        'label': field.label,
                        'type': field.field_type,
                        'required': field.required,
                        'choices': field.choices.splitlines(),
                        'section': field.section,
                        'url': field.link_url,
                    }
                    for field in editing_form.fields.order_by('order')
                ]
                if form.cleaned_data['questions_json'] != saved_specs:
                    form.add_error('questions_json', 'Submitted forms keep their original questions. Create a new form version to change fields.')
                    return render(request, 'Clinic/admin_forms.html', {
                        'form': form,
                        'editing_form': editing_form,
                        'clinic_forms': ClinicForm.objects.prefetch_related('assigned_users', 'fields'),
                        'portal_active': 'forms',
                        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
                    })
            was_published = editing_form.is_published if editing_form else False
            previous_recipient_ids = set()
            if editing_form and was_published:
                previous_recipient_ids = set(editing_form.assigned_users.values_list('id', flat=True))
                if not previous_recipient_ids:
                    previous_recipient_ids = set(User.objects.filter(
                        is_active=True, is_staff=False, is_superuser=False,
                    ).values_list('id', flat=True))
            with transaction.atomic():
                clinic_form = form.save(commit=False)
                if not clinic_form.pk:
                    clinic_form.created_by = request.user
                clinic_form.is_published = action != 'save_draft'
                clinic_form.save()
                form.save_m2m()
                if clinic_form.is_published:
                    recipient_ids = set(clinic_form.assigned_users.values_list('id', flat=True))
                    if not recipient_ids:
                        recipient_ids = set(User.objects.filter(
                            is_active=True, is_staff=False, is_superuser=False,
                        ).values_list('id', flat=True))
                    for client_id in recipient_ids - previous_recipient_ids:
                        ClinicNotification.objects.create(
                            user_id=client_id,
                            title='New form available',
                            message=f'{clinic_form.title} is available in your dashboard.',
                        )
                if not has_responses:
                    clinic_form.fields.all().delete()
                    for order, question in enumerate(form.cleaned_data['questions_json']):
                        ClinicFormField.objects.create(
                            form=clinic_form,
                            label=question['label'],
                            field_type=question['type'],
                            required=question['required'],
                            choices='\n'.join(question['choices']),
                            section=question['section'],
                            link_url=question['url'],
                            order=order,
                        )
            if clinic_form.is_published:
                messages.success(
                    request,
                    'Form published to selected clients.' if clinic_form.assigned_users.exists()
                    else 'Form published to all active clients.',
                )
            else:
                messages.success(request, 'Form saved as an unpublished draft.')
            return redirect('admin_forms')
    else:
        form = ClinicFormBuilder(instance=editing_form)
    return render(request, 'Clinic/admin_forms.html', {
        'form': form,
        'editing_form': editing_form,
        'clinic_forms': ClinicForm.objects.prefetch_related('assigned_users', 'fields'),
        'portal_active': 'forms',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_form_preview(request, form_id):
    clinic_form = get_object_or_404(
        ClinicForm.objects.prefetch_related('fields', 'assigned_users'),
        pk=form_id,
    )
    preview_form = build_submission_form(clinic_form)
    for field in preview_form.fields.values():
        field.widget.attrs['disabled'] = True
    return render(request, 'Clinic/admin_form_preview.html', {
        'clinic_form': clinic_form,
        'form': preview_form,
        'portal_active': 'forms',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_form_responses(request, form_id):
    clinic_form = get_object_or_404(ClinicForm, pk=form_id)
    responses = clinic_form.responses.select_related('user').prefetch_related('answers__field')
    return render(request, 'Clinic/admin_form_responses.html', {
        'clinic_form': clinic_form,
        'responses': responses,
        'portal_active': 'forms',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


@login_required
def client_forms(request):
    if request.user.is_superuser:
        return redirect('admin_forms')
    if request.user.is_staff:
        return redirect('admin_messages')
    available_forms = ClinicForm.objects.filter(is_published=True).filter(
        Q(assigned_users=request.user) | Q(assigned_users__isnull=True),
    ).distinct()
    completed_responses = ClinicFormResponse.objects.filter(user=request.user).select_related('form')
    latest_by_form = {}
    for response in completed_responses:  # newest first, so the first one seen is the latest
        latest_by_form.setdefault(response.form_id, response)
    form_rows = [
        {'form': clinic_form, 'latest': latest_by_form.get(clinic_form.id), 'questions': clinic_form.fields.count()}
        for clinic_form in available_forms
    ]
    return render(request, 'Clinic/client_forms.html', {
        'clinic_forms': available_forms,
        'form_rows': form_rows,
        'form_totals': {
            'available': len(form_rows),
            'completed': sum(1 for row in form_rows if row['latest']),
        },
        'completed_responses': completed_responses,
        'portal_active': 'forms',
        'unread_messages': Message.objects.filter(recipient=request.user, is_read=False).count(),
    })


@login_required
def submit_clinic_form(request, form_id):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    clinic_form = get_object_or_404(
        ClinicForm.objects.prefetch_related('fields'),
        Q(assigned_users=request.user) | Q(assigned_users__isnull=True),
        pk=form_id,
        is_published=True,
    )
    response_form = build_submission_form(clinic_form, request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and response_form.is_valid():
        existing_response = ClinicFormResponse.objects.filter(form=clinic_form, user=request.user).first()
        if not clinic_form.allow_multiple_responses and existing_response:
            messages.error(request, 'You have already submitted this form. Duplicate submissions are not allowed for this form.')
            return redirect('client_forms')
        with transaction.atomic():
            response = ClinicFormResponse.objects.create(form=clinic_form, user=request.user)
            for field in clinic_form.fields.all():
                if field.field_type == 'link':
                    continue
                value = response_form.cleaned_data.get(f'field_{field.pk}', '')
                if isinstance(value, list):
                    value = '\n'.join(value)
                ClinicFormAnswer.objects.create(response=response, field=field, value=str(value))
        messages.success(request, 'Your response was submitted securely.')
        return redirect('client_forms')
    return render(request, 'Clinic/submit_clinic_form_workspace.html', {'clinic_form': clinic_form, 'form': response_form})


@login_required
def client_form_response(request, response_id):
    if request.user.is_superuser:
        response_record = get_object_or_404(ClinicFormResponse, pk=response_id)
        return redirect('admin_form_responses', form_id=response_record.form_id)
    if request.user.is_staff:
        return redirect('admin_messages')
    response = get_object_or_404(
        ClinicFormResponse.objects.select_related('form').prefetch_related('answers__field'),
        pk=response_id,
        user=request.user,
    )
    return render(request, 'Clinic/client_form_response.html', {
        'response': response,
        'portal_active': 'forms',
        'unread_messages': Message.objects.filter(recipient=request.user, is_read=False).count(),
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_settings(request):
    settings_obj = WebsiteSettings.current()
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'upload_logo':
            previous_logo = settings_obj.logo
            logo_form = WebsiteLogoForm(request.POST, request.FILES, instance=settings_obj)
            if logo_form.is_valid():
                settings_obj = logo_form.save(commit=False)
                if logo_form.cleaned_data['remove_logo']:
                    settings_obj.logo = ''
                settings_obj.save()
                if previous_logo and (logo_form.cleaned_data['remove_logo'] or request.FILES.get('logo')):
                    previous_logo.delete(save=False)
                messages.success(request, 'Logo saved and updated across the site.')
                return redirect('admin_settings')
            details_form = WebsiteDetailsForm(instance=settings_obj)
            welcome_audio_form = WelcomeAudioSettingsForm(instance=settings_obj)
            urgent_help_form = UrgentHelpSettingsForm(instance=settings_obj)
        elif action == 'welcome_audio':
            welcome_audio_form = WelcomeAudioSettingsForm(request.POST, instance=settings_obj)
            if welcome_audio_form.is_valid():
                welcome_audio_form.save()
                messages.success(request, 'Welcome audio settings saved and will apply to signed-in users.')
                return redirect('admin_settings')
            logo_form = WebsiteLogoForm(instance=settings_obj)
            details_form = WebsiteDetailsForm(instance=settings_obj)
            urgent_help_form = UrgentHelpSettingsForm(instance=settings_obj)
        elif action == 'urgent_help':
            urgent_help_form = UrgentHelpSettingsForm(request.POST, instance=settings_obj)
            if urgent_help_form.is_valid():
                urgent_help_form.save()
                messages.success(request, 'Urgent-help banner settings saved.')
                return redirect('admin_settings')
            logo_form = WebsiteLogoForm(instance=settings_obj)
            details_form = WebsiteDetailsForm(instance=settings_obj)
            welcome_audio_form = WelcomeAudioSettingsForm(instance=settings_obj)
        else:
            details_form = WebsiteDetailsForm(request.POST, instance=settings_obj)
            if details_form.is_valid():
                details_form.save()
                messages.success(request, 'Website details saved.')
                return redirect('admin_settings')
            logo_form = WebsiteLogoForm(instance=settings_obj)
            welcome_audio_form = WelcomeAudioSettingsForm(instance=settings_obj)
            urgent_help_form = UrgentHelpSettingsForm(instance=settings_obj)
    else:
        logo_form = WebsiteLogoForm(instance=settings_obj)
        details_form = WebsiteDetailsForm(instance=settings_obj)
        welcome_audio_form = WelcomeAudioSettingsForm(instance=settings_obj)
        urgent_help_form = UrgentHelpSettingsForm(instance=settings_obj)
    return render(request, 'Clinic/admin_settings.html', {
        'logo_form': logo_form,
        'details_form': details_form,
        'welcome_audio_form': welcome_audio_form,
        'urgent_help_form': urgent_help_form,
        'website_settings': settings_obj,
        'portal_active': 'settings',
        'unread_messages': Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count(),
    })


@login_required
def profile(request):
    if request.method == 'POST' and request.POST.get('action') == 'delete_account':
        if request.user.is_staff or request.user.is_superuser:
            return HttpResponseForbidden()
        if request.POST.get('confirm_delete') and not request.POST.get('confirmation'):
            request.POST = request.POST.copy()
            request.POST['confirmation'] = 'DELETE'
    profile_form = ClientAccountForm(request.POST if request.method == 'POST' and request.POST.get('action') == 'profile' else None, instance=request.user)
    client_profile, _created = ClientProfile.objects.get_or_create(user=request.user)
    if not profile_form.is_bound:
        profile_form.initial['phone'] = client_profile.phone
    notifications_form = NotificationPreferencesForm(
        request.POST if request.method == 'POST' and request.POST.get('action') == 'notifications' else None,
        instance=client_profile,
    )
    sharing_form = DataSharingPreferenceForm(
        request.POST if request.method == 'POST' and request.POST.get('action') == 'sharing' else None,
        instance=client_profile,
    )
    client_profile_form = ClientProfileForm(
        request.POST if request.method == 'POST' and request.POST.get('action') == 'profile_image' else None,
        request.FILES if request.method == 'POST' and request.POST.get('action') == 'profile_image' else None,
        instance=client_profile,
    )
    two_factor_form = TwoFactorCodeForm(request.POST if request.method == 'POST' and request.POST.get('action') == 'two_factor_confirm' else None)
    disable_form = TwoFactorDisableForm(request.POST if request.method == 'POST' and request.POST.get('action') == 'two_factor_disable' else None)
    delete_form = DeleteAccountForm(request.POST if request.method == 'POST' and request.POST.get('action') == 'delete_account' else None)
    password_form = PasswordChangeForm(
        request.user,
        request.POST if request.method == 'POST' and request.POST.get('action') == 'password' else None,
    )
    delete_form.fields['password'].widget.attrs['id'] = 'id_delete_password'
    delete_form.fields['confirmation'].widget.attrs.update({'id': 'id_delete_confirmation', 'placeholder': 'DELETE'})
    device = TwoFactorDevice.objects.filter(user=request.user).first()
    enrollment_uri = ''

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'profile' and profile_form.is_valid():
            profile_form.save()
            client_profile.phone = profile_form.cleaned_data['phone']
            client_profile.save(update_fields=['phone', 'updated_at'])
            messages.success(request, 'Your profile was updated.')
            return redirect('profile')
        if action == 'notifications' and notifications_form.is_valid():
            notifications_form.save()
            messages.success(request, 'Your notification preferences were saved.')
            return redirect('profile')
        if action == 'sharing' and sharing_form.is_valid():
            sharing_form.save()
            messages.success(request, 'Your data-sharing preference was saved.')
            return redirect('profile')
        if action == 'password' and password_form.is_valid():
            user = password_form.save()
            update_session_auth_hash(request, user)
            messages.success(request, 'Your password was updated.')
            return redirect('profile')
        if action == 'profile_image' and client_profile_form.is_valid():
            old_image = client_profile.image
            client_profile = client_profile_form.save(commit=False)
            if client_profile_form.cleaned_data.get('remove_image'):
                client_profile.image = ''
            client_profile.save()
            if old_image and old_image.name != client_profile.image.name:
                old_image.delete(save=False)
            messages.success(request, 'Your profile photo was updated.')
            return redirect('profile')
        if action == 'delete_account' and delete_form.is_valid():
            if not request.user.check_password(delete_form.cleaned_data['password']):
                delete_form.add_error('password', 'Enter your current password to confirm account deletion.')
            else:
                user = request.user
                image_files = [client_profile.image] if client_profile.image else []
                image_files.extend(
                    content.image for content in DashboardContent.objects.filter(user=user).exclude(image='')
                )
                assignment_files = list(
                    Assignment.objects.filter(client=user).exclude(document='').values_list('document', flat=True)
                )
                storage = Assignment._meta.get_field('document').storage
                for filename in assignment_files:
                    storage.delete(filename)
                logout(request)
                user.delete()
                for image_file in image_files:
                    image_file.delete(save=False)
                messages.success(request, 'Your account and associated records have been deleted.')
                return redirect('startpage')
        if action == 'two_factor_start':
            if not device or not device.is_confirmed:
                if not device:
                    device = TwoFactorDevice.objects.create(user=request.user, secret=pyotp.random_base32())
                elif not device.secret:
                    device.secret = pyotp.random_base32()
                    device.save(update_fields=['secret'])
                messages.info(request, 'Add this account to an authenticator app, then verify a code to finish setup.')
        elif action == 'two_factor_confirm' and device and not device.is_confirmed:
            if two_factor_form.is_valid() and verify_totp(device, two_factor_form.cleaned_data['token']):
                device.is_confirmed = True
                device.save(update_fields=['is_confirmed'])
                request.session['two_factor_verified_user_id'] = request.user.pk
                messages.success(request, 'Two-factor authentication is enabled.')
                return redirect('profile')
            if two_factor_form.is_valid():
                two_factor_form.add_error('token', 'That code is not valid or has already been used.')
        elif action == 'two_factor_disable' and device and device.is_confirmed:
            if disable_form.is_valid():
                if not request.user.check_password(disable_form.cleaned_data['password']):
                    disable_form.add_error('password', 'Enter your current password.')
                elif not verify_totp(device, disable_form.cleaned_data['token']):
                    disable_form.add_error('token', 'That code is not valid or has already been used.')
                else:
                    device.delete()
                    request.session.pop('two_factor_verified_user_id', None)
                    messages.success(request, 'Two-factor authentication is disabled.')
                    return redirect('profile')

    if device and not device.is_confirmed:
        totp = pyotp.TOTP(device.secret)
        enrollment_uri = totp.provisioning_uri(
            name=request.user.email or request.user.get_username(),
            issuer_name=WebsiteSettings.current().clinic_name,
        )
    # Compute unread messages for profile context depending on role
    if request.user.is_superuser:
        unread_messages = Message.objects.filter(
            sender__is_staff=False,
            recipient__is_staff=True,
            is_read=False,
        ).count()
    else:
        unread_messages = Message.objects.filter(recipient=request.user, is_read=False).count()
    context = {
        'profile_form': profile_form,
        'client_profile': client_profile,
        'notifications_form': notifications_form,
        'sharing_form': sharing_form,
        'client_profile_form': client_profile_form,
        'delete_form': delete_form,
        'password_form': password_form,
        'two_factor_device': device,
        'enrollment_uri': enrollment_uri,
        'two_factor_form': two_factor_form,
        'disable_form': disable_form,
        'portal_active': 'profile' if request.user.is_superuser else 'settings',
        'unread_messages': unread_messages,
    }
    return render(request, 'Clinic/profile.html', context)


@login_required
def download_my_data(request):
    user = request.user
    data = {
        'profile': {
            'username': user.get_username(),
            'first_name': user.first_name,
            'last_name': user.last_name,
            'email': user.email,
            'joined': user.date_joined.isoformat(),
        },
        'appointments': list(Appointment.objects.filter(user=user).values(
            'title', 'date', 'time', 'clinician', 'notes', 'status', 'created_at'
        )),
        'assessments': list(Assessment.objects.filter(user=user).values(
            'assessment_type', 'score', 'max_score', 'result', 'completed_at'
        )),
        'wellness_checkins': list(WellnessCheckIn.objects.filter(user=user).values(
            'day', 'mood', 'stress', 'reflection', 'created_at'
        )),
        'submitted_forms': [
            {
                'form': response.form.title,
                'submitted_at': response.submitted_at.isoformat(),
                'answers': [
                    {'question': answer.field.label, 'answer': answer.value}
                    for answer in response.answers.select_related('field').all()
                ],
            }
            for response in ClinicFormResponse.objects.filter(user=user).select_related('form')
        ],
        'messages': list(Message.objects.filter(Q(sender=user) | Q(recipient=user)).values(
            'sender__username', 'recipient__username', 'content', 'created_at'
        )),
    }
    response = HttpResponse(json.dumps(data, default=str, indent=2), content_type='application/json')
    response['Content-Disposition'] = 'attachment; filename="mindcare-account-data.json"'
    return response


def staff_conversation_items(user):
    if user.is_superuser:
        messages_query = Message.objects.filter(
            Q(sender__is_staff=True, recipient__is_staff=False) |
            Q(sender__is_staff=False, recipient__is_staff=True)
        )
    else:
        messages_query = Message.objects.filter(Q(sender=user) | Q(recipient=user))
    all_messages = messages_query.select_related('sender', 'recipient').order_by('created_at')
    conversations = {}
    for message in all_messages:
        if user.is_superuser:
            other_user = message.recipient if message.sender.is_staff else message.sender
        else:
            other_user = message.recipient if message.sender == user else message.sender
        if other_user not in conversations:
            conversations[other_user] = []
        conversations[other_user].append(message)
    conversation_items = []
    for other_user, conversation in conversations.items():
        if user.is_superuser:
            unread_count = Message.objects.filter(
                sender=other_user,
                recipient__is_staff=True,
                is_read=False,
            ).count()
        else:
            unread_count = Message.objects.filter(sender=other_user, recipient=user, is_read=False).count()
        preference, _ = ChatPreference.objects.get_or_create(user=user, contact=other_user)
        conversation_items.append({
            'other_user': other_user,
            'last_message': conversation[-1],
            'unread_count': unread_count,
            'is_archived': preference.is_archived,
        })
    return sorted(conversation_items, key=lambda item: item['last_message'].created_at, reverse=True)


@login_required
def admin_messages(request):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    if request.user.is_superuser:
        unread_messages = Message.objects.filter(
            sender__is_staff=False,
            recipient__is_staff=True,
            is_read=False,
        ).count()
    else:
        unread_messages = Message.objects.filter(recipient=request.user, is_read=False).count()

    archived_view = request.GET.get('view') == 'archived'
    conversation_items = [
        item for item in staff_conversation_items(request.user)
        if item['is_archived'] == archived_view
    ]
    if request.user.is_superuser:
        visible_messages = Message.objects.filter(
            Q(sender__is_staff=False, recipient__is_staff=True) | Q(sender__is_staff=True, recipient__is_staff=False)
        )
    else:
        visible_messages = Message.objects.filter(Q(sender=request.user) | Q(recipient=request.user))
    total_messages = visible_messages.count()
    message_stats = {
        'total': total_messages,
        'unread': unread_messages,
        'read': max(total_messages - unread_messages, 0),
        'conversations': len(conversation_items),
    }
    return render(request, 'Clinic/admin_inbox_workspace.html', {
        'conversation_items': conversation_items,
        'archived_view': archived_view,
        'unread_messages': unread_messages,
        'message_stats': message_stats,
        'portal_active': 'messages',
    })


@login_required
def admin_message_detail(request, user_id):
    if not request.user.is_staff:
        return HttpResponseForbidden()
    other_user = get_object_or_404(User, id=user_id, is_staff=False, is_superuser=False)
    other_profile = ClientProfile.objects.filter(user=other_user).first()
    if not request.user.is_superuser and not Message.objects.filter(
        Q(sender=request.user, recipient=other_user) | Q(sender=other_user, recipient=request.user)
    ).exists():
        return redirect('admin_messages')

    preference, _ = ChatPreference.objects.get_or_create(user=request.user, contact=other_user)
    action = request.POST.get('action') if request.method == 'POST' else None
    if action == 'archive_conversation':
        preference.is_archived = not preference.is_archived
        preference.save(update_fields=['is_archived'])
        messages.success(request, 'Conversation archived.' if preference.is_archived else 'Conversation restored.')
        return redirect('admin_messages')
    if action == 'delete_conversation':
        if request.user.is_superuser:
            conversation_filter = (
                Q(sender=other_user, recipient__is_staff=True) |
                Q(sender__is_staff=True, recipient=other_user)
            )
        else:
            conversation_filter = (
                Q(sender=request.user, recipient=other_user) |
                Q(sender=other_user, recipient=request.user)
            )
        Message.objects.filter(conversation_filter).delete()
        preference.delete()
        messages.success(request, 'Conversation deleted.')
        return redirect('admin_messages')
    if action == 'save_chat_preferences':
        accent_color = request.POST.get('accent_color', '')
        if (
            len(accent_color) != 7
            or not accent_color.startswith('#')
            or any(character not in '0123456789abcdefABCDEF' for character in accent_color[1:])
        ):
            messages.error(request, 'Choose a valid accent color.')
        else:
            theme = request.POST.get('theme', 'light')
            wallpaper = request.POST.get('wallpaper', 'soft')
            if theme not in ('light', 'dark') or wallpaper not in dict(ChatPreference.WALLPAPER_CHOICES):
                messages.error(request, 'Choose a valid chat appearance.')
            else:
                preference.accent_color = accent_color
                preference.theme = theme
                preference.wallpaper = wallpaper
                preference.save(update_fields=['accent_color', 'theme', 'wallpaper'])
                messages.success(request, 'Chat appearance saved.')
        return redirect('admin_message_detail', user_id=user_id)
    if action in ('edit_message', 'delete_message'):
        message = get_object_or_404(Message, pk=request.POST.get('message_id'))
        if message.sender_id != request.user.pk or other_user not in (message.sender, message.recipient):
            return HttpResponseForbidden()
        if request.POST.get('action') == 'delete_message':
            message.delete()
            messages.success(request, 'Message deleted.')
        else:
            content = request.POST.get('content', '').strip()
            if not content:
                messages.error(request, 'Message content cannot be empty.')
            else:
                message.content = content
                message.edited_at = timezone.now()
                message.save(update_fields=['content', 'edited_at'])
                messages.success(request, 'Message updated.')
        return redirect('admin_message_detail', user_id=user_id)
    if request.method == 'POST':
        form = MessageForm(request.POST, request.FILES, user=request.user)
        if form.is_valid():
            message = form.save(commit=False)
            message.sender = request.user
            message.recipient = other_user
            reply_to_id = request.POST.get('reply_to')
            if reply_to_id:
                message.reply_to = get_object_or_404(
                    Message,
                    pk=reply_to_id,
                )
                if other_user not in (message.reply_to.sender, message.reply_to.recipient):
                    return HttpResponseForbidden()
            message.save()
            if preference.is_archived:
                preference.is_archived = False
                preference.save(update_fields=['is_archived'])
            messages.success(request, 'Message sent!')
            return redirect('admin_message_detail', user_id=user_id)
    else:
        form = MessageForm(user=request.user)
        form.fields['recipient'].initial = other_user
    form.fields['recipient'].widget = forms.HiddenInput()

    # Get conversation
    if request.user.is_superuser:
        conversation = Message.objects.filter(
            Q(sender=other_user, recipient__is_staff=True) |
            Q(sender__is_staff=True, recipient=other_user)
        ).select_related('sender', 'recipient').order_by('created_at')
        received = Message.objects.filter(sender=other_user, recipient__is_staff=True)
    else:
        sent = Message.objects.filter(sender=request.user, recipient=other_user)
        received = Message.objects.filter(sender=other_user, recipient=request.user)
        conversation = (sent | received).select_related('sender', 'recipient').order_by('created_at')

    # Mark received messages as read
    received.filter(is_read=False).update(is_read=True)
    if request.user.is_superuser:
        unread_messages = Message.objects.filter(sender__is_staff=False, recipient__is_staff=True, is_read=False).count()
    else:
        unread_messages = Message.objects.filter(recipient=request.user, is_read=False).count()

    return render(request, 'Clinic/admin_chat_workspace.html', {
        'form': form,
        'conversation': conversation,
        'other_user': other_user,
        'other_profile': other_profile,
        'chat_preference': preference,
        'conversation_items': staff_conversation_items(request.user),
        'unread_messages': unread_messages,
        'portal_active': 'messages',
    })


@login_required
def message_attachment(request, message_id):
    message = get_object_or_404(Message, pk=message_id)
    can_view = request.user in (message.sender, message.recipient)
    if request.user.is_superuser and (message.sender.is_staff or message.recipient.is_staff):
        can_view = True
    if not can_view:
        return HttpResponseForbidden()
    if not message.attachment:
        return HttpResponse(status=404)
    try:
        if not message.attachment.storage.exists(message.attachment.name):
            return HttpResponse(status=404)
    except Exception:
        return HttpResponse(status=404)
    import mimetypes
    name = message.attachment.name.lower()
    audio_types = {'.webm': 'audio/webm', '.ogg': 'audio/ogg', '.oga': 'audio/ogg', '.m4a': 'audio/mp4', '.mp4': 'audio/mp4', '.mp3': 'audio/mpeg', '.wav': 'audio/wav'}
    extension = f".{name.rsplit('.', 1)[-1]}" if '.' in name else ''
    content_type = audio_types.get(extension)
    if not content_type:
        content_type, _ = mimetypes.guess_type(message.attachment.name)
    if content_type not in ('image/jpeg', 'image/png', 'image/gif', 'image/webp') and extension not in audio_types:
        return HttpResponse(status=404)
    if extension in audio_types:
        with message.attachment.open('rb') as handle:
            data = handle.read()
        total = len(data)
        start, end, status = 0, total - 1, 200
        range_header = request.headers.get('Range', '')
        if range_header.startswith('bytes='):
            first, _, last = range_header[6:].partition('-')
            try:
                start = int(first) if first else max(total - int(last), 0)
                end = int(last) if first and last else total - 1
            except ValueError:
                start, end = 0, total - 1
            end = min(end, total - 1)
            if start > end:
                return HttpResponse(status=416)
            status = 206
        response = HttpResponse(data[start:end + 1], content_type=content_type, status=status)
        response['Accept-Ranges'] = 'bytes'
        if status == 206:
            response['Content-Range'] = f'bytes {start}-{end}/{total}'
    else:
        response = FileResponse(message.attachment.open('rb'), content_type=content_type)
    response['Content-Disposition'] = 'inline'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@require_POST
@login_required
def activity_heartbeat(request):
    if request.user.is_superuser:
        return JsonResponse({'active': False, 'session_seconds': 0})
    try:
        payload = json.loads(request.body or b'{}')
    except (TypeError, json.JSONDecodeError):
        return JsonResponse({'error': 'Invalid request body.'}, status=400)
    if not isinstance(payload, dict) or not isinstance(payload.get('active'), bool):
        return JsonResponse({'error': 'An active status is required.'}, status=400)

    now = timezone.now()
    is_active = payload['active']
    with transaction.atomic():
        activity_session = ClientActivitySession.objects.select_for_update().filter(
            user=request.user,
            ended_at__isnull=True,
        ).order_by('-started_at').first()

        if activity_session and now - activity_session.last_seen_at > timedelta(minutes=2):
            activity_session.ended_at = activity_session.last_seen_at
            activity_session.save(update_fields=['ended_at'])
            activity_session = None

        if not is_active:
            closed_seconds = 0
            if activity_session:
                closed_seconds = activity_session.active_seconds
                activity_session.ended_at = activity_session.last_seen_at
                activity_session.save(update_fields=['ended_at'])
            return JsonResponse({'active': False, 'session_seconds': closed_seconds})

        if activity_session is None:
            activity_session = ClientActivitySession.objects.create(
                user=request.user,
                started_at=now,
                last_seen_at=now,
            )
        else:
            elapsed = max(0, min(45, int((now - activity_session.last_seen_at).total_seconds())))
            activity_session.active_seconds += elapsed
            activity_session.last_seen_at = now
            activity_session.save(update_fields=['active_seconds', 'last_seen_at'])

    return JsonResponse({
        'active': True,
        'session_seconds': activity_session.active_seconds,
    })


@require_POST
@login_required
def mark_messages_read(request):
    Message.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    return JsonResponse({'status': 'success'})


# API ViewSets
from .serializers import (
    UserSerializer, AppointmentSerializer, AssessmentSerializer,
    MessageSerializer, AnnouncementSerializer, DashboardContentSerializer
)


class AppointmentViewSet(viewsets.ModelViewSet):
    serializer_class = AppointmentSerializer
    permission_classes = [permissions.IsAuthenticated]
    queryset = Appointment.objects.all()

    def get_queryset(self):
        return Appointment.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class AssessmentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AssessmentSerializer
    permission_classes = [permissions.IsAuthenticated]
    queryset = Assessment.objects.all()

    def get_queryset(self):
        return Assessment.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class MessageViewSet(mixins.CreateModelMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = MessageSerializer
    permission_classes = [permissions.IsAuthenticated]
    queryset = Message.objects.all()

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return Message.objects.filter(
                Q(sender__is_staff=True, recipient__is_staff=False) |
                Q(sender__is_staff=False, recipient__is_staff=True)
            ).distinct()
        return Message.objects.filter(
            Q(sender=user) | Q(recipient=user)
        ).distinct()

    def perform_create(self, serializer):
        serializer.save(sender=self.request.user)


class AnnouncementViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AnnouncementSerializer
    permission_classes = [permissions.AllowAny]  # Public announcements
    queryset = Announcement.objects.all()

    def get_queryset(self):
        user = self.request.user
        if user.is_authenticated:
            return Announcement.objects.filter(
                Q(target_users=user) | Q(target_users__isnull=True),
                is_active=True
            ).distinct()
        return Announcement.objects.filter(
            target_users__isnull=True,
            is_active=True
        )


class DashboardContentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = DashboardContentSerializer
    permission_classes = [permissions.IsAuthenticated]
    queryset = DashboardContent.objects.all()

    def get_queryset(self):
        user = self.request.user
        if user.is_superuser:
            return DashboardContent.objects.all()
        return DashboardContent.objects.filter(
            Q(user=user) | Q(target_users=user) | Q(shared=True),
            active=True
        ).distinct()

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class UserViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    queryset = User.objects.all()

    def get_queryset(self):
        if self.request.user.is_superuser:
            return User.objects.all()
        return User.objects.filter(id=self.request.user.id)


def _public_section(key):
    """Published section for a homepage/public page, with its published items attached."""
    return PublicPageSection.objects.filter(key=key, is_published=True).prefetch_related(
        Prefetch(
            'items',
            queryset=PublicPageItem.objects.filter(is_published=True).order_by('display_order', 'id'),
            to_attr='published_items',
        )
    ).first()


def public_unmasking(request):
    return render(request, 'Clinic/public_unmasking.html', {
        'unmasking_section': _public_section('unmasking'),
    })


@require_POST
def submit_public_inquiry(request):
    """Handle the contact form on the public homepage. No account is needed."""
    form = PublicInquiryForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, 'Thank you. Your message has been sent to the MindCare Haven team.')
        return redirect(reverse('startpage') + '#contact')
    for field_errors in form.errors.values():
        for error in field_errors:
            messages.error(request, error)
    return redirect(reverse('startpage') + '#contact')


@login_required
def client_assignments(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    today = timezone.localdate()
    assignments = list(Assignment.objects.filter(client=request.user, is_published=True).order_by('due_date', 'due_time'))
    open_items = [item for item in assignments if item.status in ('pending', 'in_progress')]
    done_items = [item for item in assignments if item.status in ('submitted', 'completed')]
    return render(request, 'Clinic/client_assignments.html', {
        'open_assignments': open_items,
        'done_assignments': done_items,
        'overdue_count': sum(1 for item in open_items if item.due_date < today),
        'total_count': len(open_items) + len(done_items),
        'today': today,
        'portal_active': 'assignments',
    })


@login_required
def client_wellness(request):
    """My Mental Wellness: optional daily check-in, history, and coping strategies."""
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    today = timezone.localdate()
    today_checkin = WellnessCheckIn.objects.filter(user=request.user, day=today).first()
    if request.method == 'POST':
        form = WellnessCheckInForm(request.POST, instance=today_checkin)
        if form.is_valid():
            checkin = form.save(commit=False)
            checkin.user = request.user
            checkin.day = today
            checkin.save()
            messages.success(request, 'Your private check-in has been saved.')
            return redirect('client_wellness')
        messages.error(request, 'Please choose a mood and stress level before saving.')
    else:
        initial = {}
        tapped = request.GET.get('mood', '')
        if tapped.isdigit() and 1 <= int(tapped) <= 5:
            initial['mood'] = int(tapped)  # mood chosen on the homepage
        form = WellnessCheckInForm(instance=today_checkin, initial=initial)
    history = list(WellnessCheckIn.objects.filter(user=request.user).order_by('-day')[:14])
    mood_labels = {5: ('Great', '😄'), 4: ('Good', '🙂'), 3: ('Okay', '😐'), 2: ('Sad', '🙁'), 1: ('Very Sad', '😢')}
    for checkin in history:
        checkin.mood_label, checkin.mood_emoji = mood_labels.get(checkin.mood, ('', ''))
    # Oldest first for the chart; each point is placed on a 600x240 canvas (mood 5 at the top).
    history_asc = list(reversed(history))
    count = len(history_asc)
    chart_points = []
    for index, checkin in enumerate(history_asc):
        x = 40 + index * (520 / (count - 1)) if count > 1 else 300
        y = 20 + (5 - checkin.mood) * 50
        chart_points.append({'x': round(x, 1), 'y': round(y, 1)})
    overall_checkin = today_checkin or (history[0] if history else None)
    if overall_checkin is not None:
        overall_checkin.mood_label, overall_checkin.mood_emoji = mood_labels.get(overall_checkin.mood, ('', ''))
    return render(request, 'Clinic/client_wellness.html', {
        'wellness_form': form,
        'today': today,
        'today_checkin': today_checkin,
        'history': history,
        'mood_tiles': [(value, *mood_labels[value]) for value in (5, 4, 3, 2, 1)],
        'chart_points': chart_points,
        'chart_polyline': ' '.join(f"{p['x']},{p['y']}" for p in chart_points),
        'overall_checkin': overall_checkin,
        'month_count': WellnessCheckIn.objects.filter(user=request.user, day__year=today.year, day__month=today.month).count(),
        'strategies_section': _public_section('wellness'),
        'portal_active': 'wellness',
    })


@login_required
def client_help(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    return render(request, 'Clinic/client_help.html', {
        'help_section': _public_section('help'),
        'portal_active': 'help',
    })


def public_innovation(request):
    """AI, IoT and machine-learning work, managed by the administrator as a public section."""
    return render(request, 'Clinic/public_innovation.html', {
        'innovation_section': _public_section('innovation'),
    })


@user_passes_test(lambda user: user.is_superuser)
def admin_wellness_checkins(request):
    """Clinic overview of client mood and stress check-ins. Private reflections are not shown here."""
    checkins = WellnessCheckIn.objects.select_related('user').order_by('-day', '-created_at')
    today = timezone.localdate()
    last_week = list(checkins.filter(day__gte=today - timedelta(days=6)))
    summary = {
        'today_count': checkins.filter(day=today).count(),
        'week_count': len(last_week),
        'week_avg_mood': round(sum(c.mood for c in last_week) / len(last_week), 1) if last_week else None,
    }

    def share(rows, test):
        return round(100 * sum(1 for c in rows if test(c.mood)) / len(rows)) if rows else 0

    month = list(checkins.filter(day__gte=today - timedelta(days=29)))
    previous = list(checkins.filter(day__gte=today - timedelta(days=59), day__lt=today - timedelta(days=29)))
    positive = share(month, lambda m: m >= 4)
    neutral = share(month, lambda m: m == 3)
    low = share(month, lambda m: m <= 2)
    positive_before = share(previous, lambda m: m >= 4)
    mood_stats = {
        'total': len(month), 'positive': positive, 'neutral': neutral, 'low': low,
        'positive_change': positive - positive_before if previous else None,
    }

    # Trend of the last 7 days as an inline SVG chart (width 640, height 220).
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    chart = {'labels': [], 'lines': []}
    series = {'happy': [], 'neutral': [], 'low': []}
    for index, day in enumerate(days):
        rows = [c for c in last_week if c.day == day]
        x = 50 + index * (560 / 6)
        chart['labels'].append({'x': round(x, 1), 'text': day.strftime('%b %d')})
        if rows:
            for key, test in (('happy', lambda m: m >= 4), ('neutral', lambda m: m == 3), ('low', lambda m: m <= 2)):
                value = share(rows, test)
                series[key].append((round(x, 1), round(190 - value * 1.7, 1)))
    for key, color, name in (('happy', '#16A34A', 'Happy'), ('neutral', '#2563EB', 'Neutral'), ('low', '#EF4A5B', 'Sad / stress')):
        points = series[key]
        chart['lines'].append({
            'name': name, 'color': color,
            'points': ' '.join(f'{x},{y}' for x, y in points),
            'dots': [{'x': x, 'y': y} for x, y in points],
        })
    chart['grid'] = [{'y': round(190 - value * 1.7, 1), 'text': value} for value in (0, 20, 40, 60, 80, 100)]

    insights = []
    if month:
        if mood_stats['positive_change'] is not None and mood_stats['positive_change'] > 0:
            insights.append({'kind': 'good', 'icon': 'fa-arrow-trend-up', 'title': 'Mood is improving!', 'text': f"Positive mood increased by {mood_stats['positive_change']}% compared to last period."})
        elif mood_stats['positive_change'] is not None and mood_stats['positive_change'] < 0:
            insights.append({'kind': 'warn', 'icon': 'fa-arrow-trend-down', 'title': 'Mood is dipping', 'text': f"Positive mood decreased by {abs(mood_stats['positive_change'])}% compared to last period."})
        else:
            insights.append({'kind': 'good', 'icon': 'fa-chart-line', 'title': 'Steady mood', 'text': f"{positive}% of check-ins this month were positive."})
        insights.append({'kind': 'info', 'icon': 'fa-circle-info', 'title': 'Watch for stress', 'text': f'{low}% of check-ins reported low mood. Consider reaching out.'})
        top = max((('Happy', positive), ('Neutral', neutral), ('Stressed / low', low)), key=lambda item: item[1])
        insights.append({'kind': 'top', 'icon': 'fa-lightbulb', 'title': 'Top mood', 'text': f'{top[0]} is the most common mood ({top[1]}%).'})
    else:
        insights.append({'kind': 'info', 'icon': 'fa-circle-info', 'title': 'No data yet', 'text': 'Insights appear once clients save mood check-ins.'})

    return render(request, 'Clinic/admin_wellness_checkins.html', {
        'checkins': checkins[:200],
        'summary': summary,
        'mood_stats': mood_stats,
        'chart': chart,
        'insights': insights,
        'portal_active': 'wellness_admin',
    })


CALL_SIGNAL_KINDS = {'invite', 'accept', 'decline', 'busy', 'end', 'offer', 'answer', 'ice'}


@require_POST
@login_required
def call_send(request):
    """Store one call-signalling message for the other person (clinic staff <-> client only)."""
    from .models import CallSignal
    try:
        data = json.loads(request.body or b'{}')
        recipient = User.objects.filter(pk=int(data.get('to')), is_active=True).first()
    except (ValueError, TypeError):
        return JsonResponse({'ok': False}, status=400)
    kind = data.get('kind')
    payload = json.dumps(data.get('data') or {})
    if (
        recipient is None
        or kind not in CALL_SIGNAL_KINDS
        or len(payload) > 20000
        or recipient.pk == request.user.pk
        or bool(request.user.is_staff) == bool(recipient.is_staff)
    ):
        return JsonResponse({'ok': False}, status=403)
    targets = [recipient]
    if kind == 'invite' and not request.user.is_staff:
        # A client's call rings every active staff member; the first to answer takes it.
        targets = list(User.objects.filter(is_staff=True, is_active=True))
    CallSignal.objects.bulk_create([
        CallSignal(sender=request.user, recipient=target, kind=kind, payload=payload) for target in targets
    ])
    if kind == 'accept' and request.user.is_staff:
        # Stop the call from ringing for the other staff members.
        CallSignal.objects.bulk_create([
            CallSignal(sender=recipient, recipient=other, kind='end', payload='{}')
            for other in User.objects.filter(is_staff=True, is_active=True).exclude(pk=request.user.pk)
        ])
    return JsonResponse({'ok': True})


@require_GET
@login_required
def call_poll(request):
    """Return and clear the call-signalling messages waiting for the signed-in user."""
    from .models import CallSignal
    from .models import UserPresence
    _now = timezone.now()
    _presence = UserPresence.objects.filter(user=request.user).first()
    if _presence is None:
        UserPresence.objects.get_or_create(user=request.user)
    elif (_now - _presence.last_seen).total_seconds() > 15:
        UserPresence.objects.filter(pk=_presence.pk).update(last_seen=_now)
    if secrets.randbelow(40) == 0:
        CallSignal.objects.filter(created_at__lt=timezone.now() - timedelta(minutes=3)).delete()
    signals = list(CallSignal.objects.filter(recipient=request.user).select_related('sender').order_by('id'))
    if signals:
        CallSignal.objects.filter(pk__in=[signal.pk for signal in signals]).delete()
    ice_servers = [{'urls': 'stun:stun.l.google.com:19302'}]
    turn_url = os.environ.get('TURN_URL', '').strip()
    if turn_url:
        ice_servers.append({
            'urls': [url.strip() for url in turn_url.split(',') if url.strip()],
            'username': os.environ.get('TURN_USERNAME', ''),
            'credential': os.environ.get('TURN_CREDENTIAL', ''),
        })
    now = timezone.now()
    from .models import CallRingtone
    ringtone_id = CallRingtone.objects.order_by('-id').values_list('id', flat=True).first()
    return JsonResponse({
        'ice': ice_servers,
        'ringtone': reverse('call_ringtone', args=[ringtone_id]) if ringtone_id else None,
        'signals': [{
            'from': signal.sender_id,
            'name': signal.sender.get_full_name() or signal.sender.username,
            'kind': signal.kind,
            'age': (now - signal.created_at).total_seconds(),
            'data': json.loads(signal.payload or '{}'),
        } for signal in signals],
    })



@require_POST
@login_required
def call_log(request):
    """Add a short "call" line to the conversation once a call attempt is over (sent by the caller)."""
    try:
        data = json.loads(request.body or b'{}')
        recipient = User.objects.filter(pk=int(data.get('to')), is_active=True).first()
        seconds = max(0, min(int(data.get('seconds') or 0), 86400))
    except (ValueError, TypeError):
        return JsonResponse({'ok': False}, status=400)
    outcome = data.get('outcome')
    if (
        recipient is None
        or outcome not in ('completed', 'missed', 'declined')
        or recipient.pk == request.user.pk
        or bool(request.user.is_staff) == bool(recipient.is_staff)
    ):
        return JsonResponse({'ok': False}, status=403)
    label = 'Video call' if data.get('video') else 'Voice call'
    icon = '\U0001F4F9' if data.get('video') else '\U0001F4DE'
    if outcome == 'completed':
        text = f'{icon} {label} · {seconds // 60}:{seconds % 60:02d}'
    elif outcome == 'declined':
        text = f'{icon} {label} · Declined'
    else:
        text = f'{icon} Missed {label.lower()}'
    Message.objects.create(sender=request.user, recipient=recipient, content=text)
    return JsonResponse({'ok': True})


RINGTONE_EXTENSIONS = {'.mp3': 'audio/mpeg', '.wav': 'audio/wav', '.ogg': 'audio/ogg', '.m4a': 'audio/mp4', '.webm': 'audio/webm'}


@login_required
@user_passes_test(lambda user: user.is_superuser)
def admin_call_settings(request):
    from .models import CallRingtone
    if request.method == 'POST':
        if request.POST.get('action') == 'remove':
            CallRingtone.objects.all().delete()
            messages.success(request, 'Ringtone removed. Calls will use the default beep.')
            return redirect('admin_call_settings')
        upload = request.FILES.get('ringtone')
        error = ''
        if not upload:
            error = 'Choose an audio file first.'
        else:
            name = upload.name.lower()
            extension = f".{name.rsplit('.', 1)[-1]}" if '.' in name else ''
            header = upload.read(12)
            upload.seek(0)
            looks_like_audio = (
                header.startswith((b'ID3', b'OggS', b'\x1aE\xdf\xa3'))
                or (len(header) > 1 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0)
                or header[4:8] == b'ftyp'
                or (header[:4] == b'RIFF' and header[8:12] == b'WAVE')
            )
            if extension not in RINGTONE_EXTENSIONS:
                error = 'Upload an MP3, WAV, OGG, M4A or WebM audio file.'
            elif upload.size > 6 * 1024 * 1024:
                error = 'The ringtone must be 6 MB or smaller.'
            elif not looks_like_audio:
                error = 'That file does not look like a valid audio file.'
        if error:
            messages.error(request, error)
        else:
            CallRingtone.objects.all().delete()
            CallRingtone.objects.create(
                name=upload.name[:200],
                content_type=RINGTONE_EXTENSIONS[extension],
                data=upload.read(),
                uploaded_by=request.user,
            )
            messages.success(request, 'Ringtone saved. It will play for every incoming call.')
        return redirect('admin_call_settings')
    ringtone = CallRingtone.objects.order_by('-id').first()
    return render(request, 'Clinic/admin_call_settings.html', {
        'ringtone': ringtone,
        'portal_active': 'call_settings',
    })


@login_required
def call_ringtone(request, pk):
    from .models import CallRingtone
    ringtone = get_object_or_404(CallRingtone, pk=pk)
    data = bytes(ringtone.data)
    total = len(data)
    start, end, status = 0, total - 1, 200
    range_header = request.headers.get('Range', '')
    if range_header.startswith('bytes='):
        first, _, last = range_header[6:].partition('-')
        try:
            start = int(first) if first else max(total - int(last), 0)
            end = int(last) if first and last else total - 1
        except ValueError:
            start, end = 0, total - 1
        end = min(end, total - 1)
        if start > end:
            return HttpResponse(status=416)
        status = 206
    response = HttpResponse(data[start:end + 1], content_type=ringtone.content_type, status=status)
    response['Accept-Ranges'] = 'bytes'
    if status == 206:
        response['Content-Range'] = f'bytes {start}-{end}/{total}'
    response['Cache-Control'] = 'private, max-age=86400'
    response['X-Content-Type-Options'] = 'nosniff'
    return response



@require_GET
@login_required
def presence_status(request):
    """Online / last-seen information for the people the signed-in user can chat with."""
    from .models import UserPresence
    try:
        ids = [int(part) for part in request.GET.get('ids', '').split(',') if part.strip()][:100]
    except ValueError:
        return JsonResponse({'ok': False}, status=400)
    people = User.objects.filter(pk__in=ids, is_active=True, is_staff=not request.user.is_staff)
    seen = {row.user_id: row.last_seen for row in UserPresence.objects.filter(user__in=people)}
    now = timezone.now()
    result = {}
    for person in people:
        last = seen.get(person.pk) or person.last_login
        result[str(person.pk)] = {
            'online': bool(last and (now - last).total_seconds() < 90),
            'last_seen': last.isoformat() if last else None,
        }
    return JsonResponse({'ok': True, 'people': result})
