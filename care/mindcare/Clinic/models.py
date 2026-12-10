from datetime import datetime, time

from django.contrib.auth import get_user_model
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.core.validators import MaxValueValidator, MinValueValidator
from django.utils.deconstruct import deconstructible
from django.utils import timezone
from django.utils.text import slugify

User = get_user_model()


@deconstructible
class PrivateAssignmentStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(location=settings.BASE_DIR / 'private_media')

    def _db(self):
        # On Render the disk is wiped on every deploy, so private files live in the database there.
        if getattr(settings, 'USE_DB_MEDIA', False):
            from .storage import DatabaseStorage
            return DatabaseStorage(prefix='private/')
        return None

    def _open(self, name, mode='rb'):
        db = self._db()
        return db._open(name, mode) if db else super()._open(name, mode)

    def _save(self, name, content):
        db = self._db()
        return db._save(name, content) if db else super()._save(name, content)

    def exists(self, name):
        db = self._db()
        return db.exists(name) if db else super().exists(name)

    def delete(self, name):
        db = self._db()
        return db.delete(name) if db else super().delete(name)

    def size(self, name):
        db = self._db()
        return db.size(name) if db else super().size(name)


class DashboardContent(models.Model):
    RESOURCE_CATEGORIES = [
        ('article', 'Articles'),
        ('guide', 'Guides'),
        ('tool', 'Tools and downloads'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='dashboard_items', blank=True, null=True)
    target_users = models.ManyToManyField(User, blank=True, related_name='targeted_dashboard_items')
    title = models.CharField(max_length=180)
    body = models.TextField()
    category = models.CharField(max_length=20, choices=RESOURCE_CATEGORIES, default='article')
    image = models.FileField(upload_to='clinic/resources/', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    active = models.BooleanField(default=True)
    url = models.URLField(blank=True, null=True)
    shared = models.BooleanField(default=False, help_text="If checked, this content will appear on all users' dashboards")

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Dashboard content'

    def __str__(self):
        if self.shared:
            return f'Shared — {self.title}'
        return f'{self.user} — {self.title}'


class Appointment(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='appointments')
    title = models.CharField(max_length=200, default="Therapy Session")
    date = models.DateField()
    time = models.TimeField()
    clinician = models.CharField(max_length=100, default="Dr. James Wilson")
    notes = models.TextField(blank=True)
    service = models.ForeignKey(
        'PublicPageItem', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='appointments', help_text='Service chosen when the appointment was booked.',
    )
    status = models.CharField(max_length=20, choices=[
        ('requested', 'Requested'),
        ('confirmed', 'Confirmed'),
        ('rejected', 'Rejected'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ], default='requested')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', '-time']

    def __str__(self):
        return f'{self.user.username} - {self.title} on {self.date}'


class ClinicNotification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='clinic_notifications')
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, blank=True, null=True, related_name='notifications')
    title = models.CharField(max_length=180)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} · {self.user}'


class Assessment(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='assessments')
    assessment_type = models.CharField(max_length=100, choices=[
        ('depression', 'Depression (PHQ-9)'),
        ('anxiety', 'Anxiety Test'),
        ('ptsd', 'PTSD Checklist'),
        ('trauma', 'Trauma Screening'),
    ])
    score = models.IntegerField()
    max_score = models.IntegerField()
    result = models.TextField()
    completed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.user.username} - {self.assessment_type} ({self.score}/{self.max_score})'


class ClientAssessment(models.Model):
    STATUSES = [('draft', 'Draft'), ('published', 'Published')]

    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_client_assessments')
    assigned_users = models.ManyToManyField(User, blank=True, related_name='client_assessments')
    due_date = models.DateField(blank=True, null=True)
    status = models.CharField(max_length=12, choices=STATUSES, default='draft')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    @property
    def max_score(self):
        return sum(question.points for question in self.questions.all())


class ClientAssessmentQuestion(models.Model):
    QUESTION_TYPES = [
        ('multiple_choice', 'Multiple choice'),
        ('checkboxes', 'Checkboxes'),
        ('short_answer', 'Short answer'),
        ('true_false', 'True / False'),
    ]

    assessment = models.ForeignKey(ClientAssessment, on_delete=models.CASCADE, related_name='questions')
    prompt = models.CharField(max_length=500)
    question_type = models.CharField(max_length=20, choices=QUESTION_TYPES)
    options = models.JSONField(default=list, blank=True)
    correct_answers = models.JSONField(default=list, blank=True)
    points = models.PositiveSmallIntegerField(default=1)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.prompt


class ClientAssessmentSubmission(models.Model):
    STATUSES = [
        ('assigned', 'Not started'),
        ('submitted', 'Submitted for review'),
        ('graded', 'Graded'),
    ]

    assessment = models.ForeignKey(ClientAssessment, on_delete=models.CASCADE, related_name='submissions')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='assessment_submissions')
    status = models.CharField(max_length=12, choices=STATUSES, default='assigned')
    score = models.PositiveIntegerField(default=0)
    max_score = models.PositiveIntegerField(default=0)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    submitted_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['assessment', 'user'], name='unique_client_assessment_submission'),
        ]

    def __str__(self):
        return f'{self.assessment.title} · {self.user}'


class ClientAssessmentAnswer(models.Model):
    submission = models.ForeignKey(ClientAssessmentSubmission, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(ClientAssessmentQuestion, on_delete=models.CASCADE, related_name='answers')
    response = models.JSONField(default=list, blank=True)
    is_correct = models.BooleanField(blank=True, null=True)
    awarded_points = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['submission', 'question'], name='unique_client_assessment_answer'),
        ]


class Message(models.Model):
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_messages')
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='received_messages')
    subject = models.CharField(max_length=200, blank=True)
    content = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(blank=True, null=True)
    reply_to = models.ForeignKey('self', on_delete=models.SET_NULL, blank=True, null=True, related_name='replies')
    attachment = models.FileField(
        storage=PrivateAssignmentStorage(),
        upload_to='clinic/messages/',
        blank=True,
    )

    class Meta:
        ordering = ['-created_at']

    @property
    def attachment_is_audio(self):
        name = (self.attachment.name or '').lower() if self.attachment else ''
        return name.endswith(('.webm', '.ogg', '.oga', '.m4a', '.mp4', '.mp3', '.wav'))

    def __str__(self):
        return f'From {self.sender.username} to {self.recipient.username}: {self.content[:50]}'


class ChatPreference(models.Model):
    WALLPAPER_CHOICES = [
        ('soft', 'Soft neutral'),
        ('dots', 'Subtle dots'),
        ('blue', 'Blue gradient'),
        ('night', 'Night sky'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='chat_preferences')
    contact = models.ForeignKey(User, on_delete=models.CASCADE, related_name='chat_preferences_for_contact')
    is_archived = models.BooleanField(default=False)
    theme = models.CharField(max_length=8, choices=[('light', 'Light'), ('dark', 'Dark')], default='light')
    accent_color = models.CharField(max_length=7, default='#087eab')
    wallpaper = models.CharField(max_length=12, choices=WALLPAPER_CHOICES, default='soft')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'contact'], name='unique_chat_preference_per_contact'),
        ]


class WellnessCheckIn(models.Model):
    MOOD_CHOICES = [
        (1, 'Very low'),
        (2, 'Low'),
        (3, 'Okay'),
        (4, 'Good'),
        (5, 'Very good'),
    ]
    STRESS_CHOICES = [
        (1, 'Calm'),
        (2, 'A little tense'),
        (3, 'Somewhat stressed'),
        (4, 'Very stressed'),
        (5, 'Overwhelmed'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='wellness_checkins')
    day = models.DateField(default=timezone.localdate)
    mood = models.PositiveSmallIntegerField(choices=MOOD_CHOICES)
    stress = models.PositiveSmallIntegerField(choices=STRESS_CHOICES)
    reflection = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-day']
        constraints = [
            models.UniqueConstraint(fields=['user', 'day'], name='unique_wellness_checkin_per_day'),
        ]


class Announcement(models.Model):
    title = models.CharField(max_length=200)
    content = models.TextField()
    attachment = models.FileField(
        storage=PrivateAssignmentStorage(),
        upload_to='clinic/announcements/',
        blank=True,
    )
    image = models.ImageField(
        upload_to='clinic/announcement-images/',
        blank=True,
        help_text='Optional picture shown next to the announcement. JPG, PNG or WebP, 5 MB or smaller.',
    )
    created_by = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    target_users = models.ManyToManyField(User, blank=True, related_name='announcements', help_text="Leave empty to send to all users")

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Announcement: {self.title}'


class ClinicForm(models.Model):
    FORM_CATEGORIES = [
        ('intake', 'Intake'),
        ('assessment', 'Assessment'),
        ('support', 'Support'),
        ('wellness', 'Wellness'),
    ]

    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=20, choices=FORM_CATEGORIES, default='wellness')
    attachment = models.FileField(upload_to='clinic/forms/', blank=True, help_text='Optional file clients can download while completing this form.')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='clinic_forms')
    assigned_users = models.ManyToManyField(User, blank=True, related_name='assigned_clinic_forms')
    is_published = models.BooleanField(default=True)
    allow_multiple_responses = models.BooleanField(default=True, help_text='Allow a client to submit more than one response for this form.')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title


class ClinicFormField(models.Model):
    FIELD_TYPES = [
        ('text', 'Short text'),
        ('textarea', 'Long text'),
        ('email', 'Email'),
        ('number', 'Number'),
        ('date', 'Date'),
        ('select', 'Dropdown'),
        ('radio', 'Single choice'),
        ('multiselect', 'Multiple choice'),
        ('checkbox', 'Checkbox'),
        ('yesno', 'Yes / No'),
        ('rating', 'Rating scale (1-5)'),
        ('link', 'Clickable link'),
    ]

    form = models.ForeignKey(ClinicForm, on_delete=models.CASCADE, related_name='fields')
    label = models.CharField(max_length=180)
    field_type = models.CharField(max_length=20, choices=FIELD_TYPES, default='text')
    required = models.BooleanField(default=False)
    choices = models.TextField(blank=True, help_text='One option per line for dropdown fields.')
    link_url = models.URLField(blank=True, max_length=2048)
    section = models.CharField(max_length=120, blank=True)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']

    def __str__(self):
        return self.label


class ClinicFormResponse(models.Model):
    form = models.ForeignKey(ClinicForm, on_delete=models.CASCADE, related_name='responses')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='clinic_form_responses')
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-submitted_at']


class ClinicFormAnswer(models.Model):
    response = models.ForeignKey(ClinicFormResponse, on_delete=models.CASCADE, related_name='answers')
    field = models.ForeignKey(ClinicFormField, on_delete=models.CASCADE, related_name='answers')
    value = models.TextField(blank=True)


class WebsiteSettings(models.Model):
    WELCOME_LANGUAGE_CHOICES = [
        ('en-US', 'English'),
        ('rw-RW', 'Kinyarwanda'),
        ('fr-FR', 'French'),
        ('sw-KE', 'Kiswahili'),
        ('es-ES', 'Spanish'),
        ('pt-PT', 'Portuguese'),
        ('de-DE', 'German'),
        ('it-IT', 'Italian'),
        ('ar-SA', 'Arabic'),
        ('hi-IN', 'Hindi'),
        ('zh-CN', 'Chinese'),
    ]
    WELCOME_VOICE_CHOICES = [
        ('female', 'Female'),
        ('male', 'Male'),
    ]

    clinic_name = models.CharField(max_length=120, default='MindCare Haven')
    website_name = models.CharField(max_length=120, blank=True, default='MindCare Haven')
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=40, blank=True)
    contact_address = models.CharField(max_length=240, blank=True)
    primary_color = models.CharField(max_length=7, default='#075BC8')
    secondary_color = models.CharField(max_length=7, default='#EAF3FF')
    grade_a_min = models.PositiveSmallIntegerField(default=90, validators=[MaxValueValidator(100)])
    grade_b_min = models.PositiveSmallIntegerField(default=80, validators=[MaxValueValidator(100)])
    grade_c_min = models.PositiveSmallIntegerField(default=70, validators=[MaxValueValidator(100)])
    grade_d_min = models.PositiveSmallIntegerField(default=60, validators=[MaxValueValidator(100)])
    homepage_heading = models.CharField(max_length=180, default='A calmer path starts here')
    homepage_intro = models.TextField(blank=True)
    homepage_meet_title = models.CharField(max_length=120, default='Meet our clinicians')
    homepage_meet_intro = models.TextField(default='Experienced, warm and committed to your recovery.')
    homepage_clinicians = models.JSONField(default=list, blank=True)
    homepage_featured_resource = models.JSONField(default=dict, blank=True)
    homepage_resources = models.JSONField(default=list, blank=True)
    homepage_next_session = models.JSONField(default=dict, blank=True)
    homepage_mood_prompt = models.CharField(max_length=120, default='How are you feeling today?')
    urgent_help_published = models.BooleanField(default=True)
    urgent_help_heading = models.CharField(max_length=160, default='Need urgent help in Rwanda?')
    urgent_help_message = models.TextField(default='For an emergency, call 112. For an ambulance, call 912 (SAMU). You can also go to the nearest health facility.')
    urgent_help_note = models.CharField(max_length=300, default='This website is not monitored for emergencies. Contact the clinic for non-emergency support.')
    urgent_help_emergency_label = models.CharField(max_length=60, default='Call 112')
    urgent_help_emergency_phone = models.CharField(max_length=24, default='112')
    urgent_help_ambulance_label = models.CharField(max_length=60, default='Ambulance 912')
    urgent_help_ambulance_phone = models.CharField(max_length=24, default='912')
    urgent_help_contact_label = models.CharField(max_length=60, default='Contact clinic')
    logo = models.FileField(upload_to='clinic/branding/', blank=True)
    welcome_audio_enabled = models.BooleanField(default=True)
    welcome_audio_message = models.CharField(
        max_length=280,
        default='Welcome, {name}! We are happy to have you back.',
    )
    welcome_audio_language = models.CharField(
        max_length=16,
        choices=WELCOME_LANGUAGE_CHOICES,
        default='en-US',
    )
    welcome_audio_voice = models.CharField(
        max_length=10,
        choices=WELCOME_VOICE_CHOICES,
        default='female',
    )
    welcome_audio_interval = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(1440)],
    )

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def current(cls):
        return cls.objects.first() or cls()

    def __str__(self):
        return self.clinic_name


class TwoFactorDevice(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='two_factor_device')
    secret = models.CharField(max_length=64)
    is_confirmed = models.BooleanField(default=False)
    last_used_counter = models.PositiveBigIntegerField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Two-factor authenticator for {self.user}'


class AccountConsent(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='account_consents')
    policy_version = models.CharField(max_length=32, default='2026-10-08')
    accepted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-accepted_at']

    def __str__(self):
        return f'{self.user} accepted policy {self.policy_version}'


class LegalDocument(models.Model):
    DOCUMENT_TYPES = [('privacy', 'Privacy Policy'), ('terms', 'Terms and Conditions')]

    document_type = models.CharField(max_length=12, choices=DOCUMENT_TYPES, unique=True)
    title = models.CharField(max_length=180)
    summary = models.CharField(max_length=300, blank=True)
    body = models.TextField(help_text='Plain text is supported; paragraphs and line breaks will be displayed.')
    image = models.FileField(upload_to='clinic/legal/', blank=True)
    is_published = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['document_type']

    def __str__(self):
        return self.get_document_type_display()


class LegalDocumentSection(models.Model):
    document = models.ForeignKey(LegalDocument, on_delete=models.CASCADE, related_name='sections')
    title = models.CharField(max_length=180)
    body = models.TextField()
    image = models.FileField(upload_to='clinic/legal/sections/', blank=True)
    display_order = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', 'id']

    def __str__(self):
        return f'{self.document.get_document_type_display()} — {self.title}'


class ClientProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='clinic_profile')
    email_verified_at = models.DateTimeField(blank=True, null=True)
    phone = models.CharField(max_length=40, blank=True)
    image = models.FileField(upload_to='clinic/profiles/', blank=True)
    email_notifications = models.BooleanField(default=False)
    appointment_reminders = models.BooleanField(default=False)
    message_alerts = models.BooleanField(default=True)
    anonymous_data_sharing = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)
    email_notifications = models.BooleanField(default=False)
    appointment_reminders = models.BooleanField(default=False)
    message_alerts = models.BooleanField(default=True)
    anonymous_data_sharing = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Profile for {self.user}'


class ClientActivitySession(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='activity_sessions')
    started_at = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(blank=True, null=True)
    active_seconds = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['-started_at']
        indexes = [models.Index(fields=['user', '-started_at'])]

    def __str__(self):
        return f'{self.user} · {self.active_seconds} active seconds · {self.started_at:%Y-%m-%d %H:%M}'


class StaffMember(models.Model):
    user = models.OneToOneField(
        User, on_delete=models.SET_NULL, related_name='staff_directory_profile',
        blank=True, null=True,
    )
    full_name = models.CharField(max_length=150)
    position = models.CharField(max_length=120)
    image = models.FileField(upload_to='clinic/staff/', blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField()
    biography = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['full_name']

    def __str__(self):
        return f'{self.full_name} · {self.position}'


class Assignment(models.Model):
    PRIORITIES = [
        ('low', 'Low'),
        ('normal', 'Normal'),
        ('high', 'High'),
    ]
    STATUSES = [
        ('pending', 'Pending'),
        ('in_progress', 'In progress'),
        ('submitted', 'Submitted'),
        ('completed', 'Completed'),
    ]

    client = models.ForeignKey(User, on_delete=models.CASCADE, related_name='clinic_assignments')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_clinic_assignments')
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    instructions = models.TextField(blank=True)
    start_date = models.DateField(blank=True, null=True)
    start_time = models.TimeField(blank=True, null=True)
    due_date = models.DateField()
    due_time = models.TimeField(blank=True, null=True)
    duration_minutes = models.PositiveIntegerField(blank=True, null=True)
    allow_late_submissions = models.BooleanField(default=False)
    priority = models.CharField(max_length=12, choices=PRIORITIES, default='normal')
    document = models.FileField(storage=PrivateAssignmentStorage(), upload_to='clinic/assignments/', blank=True)
    status = models.CharField(max_length=12, choices=STATUSES, default='pending')
    is_published = models.BooleanField(default=False)
    shared_with_all = models.BooleanField(default=False)
    started_at = models.DateTimeField(blank=True, null=True)
    submitted_at = models.DateTimeField(blank=True, null=True)
    submitted_content = models.TextField(blank=True)
    questions = models.JSONField(default=list, blank=True)
    submitted_answers = models.JSONField(default=dict, blank=True)
    is_late = models.BooleanField(default=False)
    total_marks = models.PositiveSmallIntegerField(default=100)
    obtained_marks = models.PositiveSmallIntegerField(blank=True, null=True)
    grade_feedback = models.TextField(blank=True)
    graded_by = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True, related_name='graded_assignments')
    graded_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['status', 'due_date', '-created_at']

    def __str__(self):
        return f'{self.title} · {self.client}'

    def start_datetime(self):
        if not self.start_date:
            return self.created_at
        start_time = self.start_time or time.min
        return timezone.make_aware(
            datetime.combine(self.start_date, start_time),
            timezone.get_default_timezone(),
        )

    def due_datetime(self):
        due_time = self.due_time or time.max
        return timezone.make_aware(
            datetime.combine(self.due_date, due_time),
            timezone.get_default_timezone(),
        )

    def scheduling_status(self, now=None):
        now = now or timezone.now()
        if self.status == 'completed':
            return 'completed'
        if self.status == 'submitted' or self.submitted_at:
            return 'submitted'
        if not self.is_published:
            return 'draft'
        if now < self.start_datetime():
            return 'scheduled'
        if now >= self.due_datetime():
            if self.allow_late_submissions:
                return 'overdue'
            return 'closed'
        if self.started_at:
            return 'in_progress'
        return 'available'

    @property
    def scheduling_label(self):
        return {
            'draft': 'Draft',
            'scheduled': 'Upcoming',
            'available': 'Active',
            'in_progress': 'Active',
            'closed': 'Closed',
            'overdue': 'Overdue · late work accepted',
            'submitted': 'Submitted',
            'completed': 'Graded',
        }.get(self.scheduling_status(), 'Active')

    @property
    def percentage(self):
        if self.obtained_marks is None or not self.total_marks:
            return None
        return round(self.obtained_marks * 100 / self.total_marks, 1)

    @property
    def grade(self):
        percentage = self.percentage
        if percentage is None:
            return ''
        scale = WebsiteSettings.current()
        if percentage >= scale.grade_a_min:
            return 'A'
        if percentage >= scale.grade_b_min:
            return 'B'
        if percentage >= scale.grade_c_min:
            return 'C'
        if percentage >= scale.grade_d_min:
            return 'D'
        return 'F'

    @property
    def submitted_question_answers(self):
        answers = self.submitted_answers or {}
        return [
            {'prompt': question['prompt'], 'answer': answers.get(str(index), '')}
            for index, question in enumerate(self.questions or [])
        ]


class PublicPageSection(models.Model):
    SECTION_CHOICES = [
        ('hero', 'Hero and welcome section'),
        ('care', 'Care that fits your life'),
        ('wellbeing', 'Understand your well-being'),
        ('steps', 'Getting started takes four steps'),
        ('clinicians', 'Meet our clinicians'),
        ('resources', 'News and wellness resources'),
        ('testimonials', 'Kind words from our clients'),
        ('faqs', 'Common questions'),
        ('welcome', 'Welcome to MindCare Haven'),
        ('why', 'Why choose MindCare Haven'),
        ('services', 'How we can support you'),
        ('awareness', 'Mental health awareness and education'),
        ('featured', 'Featured mental health resources'),
        ('assess', 'Mental health self-assessment'),
        ('unmasking', 'The Unmasking Project'),
        ('community', 'Community impact and youth engagement'),
        ('help', 'Need someone to talk to?'),
        ('partners', 'Our partners and collaborators'),
        ('join', 'Join the MindCare Haven community'),
        ('contact_cta', 'Contact and final call to action'),
        ('wellness', 'Coping strategies for your wellness'),
        ('innovation', 'Innovation: AI, IoT and machine learning'),
    ]

    key = models.CharField(max_length=20, choices=SECTION_CHOICES, unique=True)
    heading = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    eyebrow = models.CharField(max_length=120, blank=True, default='')
    primary_button_text = models.CharField(max_length=80, blank=True, default='Book a session')
    primary_button_url = models.CharField(max_length=300, blank=True, default='/register/')
    secondary_button_text = models.CharField(max_length=80, blank=True, default='Take a free assessment')
    secondary_button_url = models.CharField(max_length=300, blank=True, default='/login/')
    trust_point_one = models.CharField(max_length=100, blank=True, default='Licensed clinicians')
    trust_point_two = models.CharField(max_length=100, blank=True, default='Confidential')
    trust_point_three = models.CharField(max_length=100, blank=True, default='Sessions on Zoom')
    session_label = models.CharField(max_length=120, blank=True, default='Your next session')
    session_name = models.CharField(max_length=120, blank=True, default='Dr. Emily Parker')
    session_detail = models.CharField(max_length=180, blank=True, default='Friday · 10:00 AM · 50 mins')
    session_status = models.CharField(max_length=60, blank=True, default='Confirmed')
    session_initials = models.CharField(max_length=8, blank=True, default='EP')
    mood_prompt = models.CharField(max_length=120, blank=True, default='How are you feeling today?')
    mood_emoji_one = models.CharField(max_length=8, blank=True, default='😔')
    mood_emoji_two = models.CharField(max_length=8, blank=True, default='😕')
    mood_emoji_three = models.CharField(max_length=8, blank=True, default='😐')
    mood_emoji_four = models.CharField(max_length=8, blank=True, default='🙂')
    mood_emoji_five = models.CharField(max_length=8, blank=True, default='😊')
    is_published = models.BooleanField(default=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.get_key_display()


class PublicPageItem(models.Model):
    section = models.ForeignKey(PublicPageSection, on_delete=models.CASCADE, related_name='items')
    title = models.CharField(max_length=180, blank=True)
    subtitle = models.CharField(max_length=180, blank=True)
    description = models.TextField(blank=True)
    body = models.TextField(blank=True)
    display_name = models.CharField(max_length=120, blank=True)
    category = models.CharField(max_length=80, blank=True)
    image = models.FileField(upload_to='clinic/public-page/', blank=True)
    button_text = models.CharField(max_length=80, blank=True)
    url = models.URLField(blank=True)
    publication_date = models.DateField(blank=True, null=True)
    display_order = models.PositiveIntegerField(default=0)
    step_number = models.PositiveSmallIntegerField(blank=True, null=True)
    is_published = models.BooleanField(default=False)
    published_at = models.DateTimeField(blank=True, null=True)
    consent_obtained = models.BooleanField(default=False)
    slug = models.SlugField(max_length=180, unique=True, null=True, blank=True)
    who_for = models.TextField(blank=True, help_text='Who this service is for.')
    benefits = models.TextField(blank=True, help_text='One benefit per line.')
    how_it_works = models.TextField(blank=True, help_text='How a session or pathway works.')
    faqs = models.TextField(blank=True, help_text='One FAQ per line, written as: Question | Answer')
    contact_info = models.TextField(blank=True, help_text='Contact details shown on the service page.')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', 'id']

    def __str__(self):
        return self.title or self.display_name or self.section.heading

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._unique_slug()
        super().save(*args, **kwargs)

    def _unique_slug(self):
        base = slugify(self.title or self.display_name or 'service')[:150] or 'service'
        candidate, counter = base, 2
        while PublicPageItem.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
            candidate = f'{base}-{counter}'
            counter += 1
        return candidate

    @property
    def benefit_list(self):
        return [line.strip() for line in self.benefits.splitlines() if line.strip()]

    @property
    def faq_list(self):
        pairs = []
        for line in self.faqs.splitlines():
            if '|' in line:
                question, answer = line.split('|', 1)
                if question.strip() and answer.strip():
                    pairs.append((question.strip(), answer.strip()))
        return pairs


class PasswordResetOTP(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='password_reset_otps')
    code_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(blank=True, null=True)
    attempts = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Password reset verification for {self.user}'


class PublicInquiry(models.Model):
    """A message sent from the public homepage contact form (no account needed)."""

    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=40, blank=True)
    message = models.TextField(max_length=2000)
    consent_to_contact = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    is_handled = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'public inquiry'
        verbose_name_plural = 'public inquiries'

    def __str__(self):
        return f'{self.name} <{self.email}>'


class SocialLink(models.Model):
    """A social-media account shown in the website footer. Managed by the administrator."""

    PLATFORM_CHOICES = [
        ('facebook', 'Facebook'),
        ('instagram', 'Instagram'),
        ('x', 'X (Twitter)'),
        ('linkedin', 'LinkedIn'),
        ('youtube', 'YouTube'),
        ('tiktok', 'TikTok'),
        ('whatsapp', 'WhatsApp'),
        ('other', 'Other'),
    ]

    platform = models.CharField(max_length=20, choices=PLATFORM_CHOICES, default='facebook')
    label = models.CharField(max_length=60, blank=True, help_text='Optional text shown next to the icon.')
    url = models.URLField(max_length=300)
    display_order = models.PositiveIntegerField(default=0)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'id']
        verbose_name = 'social media link'
        verbose_name_plural = 'social media links'

    def __str__(self):
        return self.label or self.get_platform_display()

    @property
    def icon_class(self):
        return {
            'facebook': 'fa-brands fa-facebook-f',
            'instagram': 'fa-brands fa-instagram',
            'x': 'fa-brands fa-x-twitter',
            'linkedin': 'fa-brands fa-linkedin-in',
            'youtube': 'fa-brands fa-youtube',
            'tiktok': 'fa-brands fa-tiktok',
            'whatsapp': 'fa-brands fa-whatsapp',
        }.get(self.platform, 'fa-solid fa-link')


def validate_home_image_size(file):
    """Keep homepage images small enough to load quickly (5 MB limit)."""
    from django.core.exceptions import ValidationError
    if file and file.size > 5 * 1024 * 1024:
        raise ValidationError('Choose an image that is 5 MB or smaller.')


class HomeImage(models.Model):
    """A photo shown in the homepage carousel. Managed by the administrator."""

    title = models.CharField(max_length=120, blank=True)
    caption = models.CharField(max_length=200, blank=True)
    alt_text = models.CharField(
        max_length=200, blank=True,
        help_text='Describe the picture for screen-reader users, e.g. "Two people talking in a bright room".',
    )
    image = models.ImageField(
        upload_to='clinic/home-carousel/',
        validators=[validate_home_image_size],
        help_text='JPG, PNG or WebP, 5 MB or smaller. Landscape photos work best.',
    )
    display_order = models.PositiveIntegerField(default=0, help_text='Lower numbers appear first.')
    is_active = models.BooleanField(default=True, help_text='Untick to hide the image without deleting it.')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', 'id']
        verbose_name = 'homepage image'
        verbose_name_plural = 'homepage images'

    def __str__(self):
        return self.title or f'Homepage image {self.pk}'


class MentalHealthTest(models.Model):
    """An administrator-managed screening test. Clients only see the snapshot of its latest published version."""
    CATEGORY_CHOICES = [
        ('phq9', 'Patient Health Questionnaire (PHQ-9)'),
        ('gad7', 'Generalized Anxiety Disorder (GAD-7)'),
        ('k10', 'Kessler Psychological Distress Scale (K-10)'),
        ('pss10', 'Perceived Stress Scale (PSS-10)'),
        ('burnout', 'Burnout Self-Assessment'),
        ('other', 'Other self-reflection tool'),
    ]
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('published', 'Published'),
        ('unpublished', 'Unpublished'),
    ]
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='other')
    description = models.TextField(blank=True)
    instructions = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    estimated_minutes = models.PositiveSmallIntegerField(default=5, validators=[MinValueValidator(1), MaxValueValidator(120)])
    frequency = models.CharField(max_length=100, blank=True, help_text='For example: Every 2 weeks')
    scoring_configuration = models.JSONField(default=dict, blank=True, help_text='List of score bands with min, max, label, guidance and next_steps.')
    allow_guests = models.BooleanField(default=False, help_text='Let visitors who are not logged in take this test. Their results are not saved to an account.')
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_mental_tests')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['title', 'id']

    def __str__(self):
        return self.title


class TestQuestion(models.Model):
    TYPE_CHOICES = [
        ('single', 'Single choice'),
        ('multiple', 'Multiple choice'),
        ('rating', 'Rating scale'),
        ('yes_no', 'Yes / No'),
    ]
    test = models.ForeignKey(MentalHealthTest, on_delete=models.CASCADE, related_name='questions')
    question_text = models.TextField()
    question_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='single')
    question_order = models.PositiveIntegerField(default=1)
    is_required = models.BooleanField(default=True)

    class Meta:
        ordering = ['question_order', 'id']

    def __str__(self):
        return self.question_text[:80]


class TestAnswerOption(models.Model):
    question = models.ForeignKey(TestQuestion, on_delete=models.CASCADE, related_name='options')
    option_text = models.CharField(max_length=200)
    score_value = models.IntegerField(default=0)
    option_order = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ['option_order', 'id']

    def __str__(self):
        return f'{self.option_text} ({self.score_value})'


class TestVersion(models.Model):
    """Frozen copy of a test taken at publish time, so old results keep their original questions and scoring."""
    test = models.ForeignKey(MentalHealthTest, on_delete=models.CASCADE, related_name='versions')
    version_number = models.PositiveIntegerField()
    scoring_configuration = models.JSONField(default=dict, blank=True)
    snapshot = models.JSONField(default=dict)
    published_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-version_number']
        constraints = [models.UniqueConstraint(fields=['test', 'version_number'], name='unique_test_version_number')]

    def __str__(self):
        return f'{self.test.title} v{self.version_number}'


class TestAttempt(models.Model):
    """One completed test. user is empty for guest attempts, which are only shown to the browser session that made them."""
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='mental_test_attempts')
    test = models.ForeignKey(MentalHealthTest, on_delete=models.SET_NULL, null=True, related_name='attempts')
    test_version = models.ForeignKey(TestVersion, on_delete=models.PROTECT, related_name='attempts')
    test_title = models.CharField(max_length=200)
    total_score = models.IntegerField(default=0)
    interpretation = models.CharField(max_length=200, blank=True)
    guidance = models.TextField(blank=True)
    next_steps = models.TextField(blank=True)
    completion_status = models.CharField(max_length=20, default='completed')
    completed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-completed_at', '-id']

    def __str__(self):
        return f'{self.test_title} · {self.total_score}'


class TestAnswer(models.Model):
    attempt = models.ForeignKey(TestAttempt, on_delete=models.CASCADE, related_name='answers')
    question = models.ForeignKey(TestQuestion, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    selected_option = models.ForeignKey(TestAnswerOption, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    question_text = models.TextField()
    option_text = models.CharField(max_length=200)
    score_value = models.IntegerField(default=0)

    class Meta:
        ordering = ['id']


# ---------------------------------------------------------------- Smart Wellness foundation
# Sensor data is collected only with explicit consent. Simulated devices are labelled
# is_simulated=True and are only created in development/testing (see the simulate command).

MEASUREMENT_CHOICES = [
    ('heart_rate', 'Heart rate'),
    ('hrv', 'Heart-rate variability'),
    ('sleep_duration', 'Sleep duration'),
    ('sleep_consistency', 'Sleep consistency'),
    ('physical_activity', 'Physical activity'),
    ('step_count', 'Step count'),
    ('respiratory_rate', 'Respiratory rate'),
]
MEASUREMENT_UNITS = {
    'heart_rate': 'bpm', 'hrv': 'ms', 'sleep_duration': 'hours', 'sleep_consistency': '%',
    'physical_activity': 'minutes', 'step_count': 'steps', 'respiratory_rate': 'breaths/min',
}


class ConnectedDevice(models.Model):
    DEVICE_TYPES = [
        ('smartwatch', 'Smartwatch'), ('fitness_band', 'Fitness band'),
        ('heart_rate_monitor', 'Heart-rate monitor'), ('sleep_tracker', 'Sleep tracker'), ('other', 'Other'),
    ]
    CONNECTION_STATUSES = [('connected', 'Connected'), ('disconnected', 'Disconnected'), ('error', 'Sync error')]
    CONSENT_STATUSES = [('granted', 'Permission granted'), ('revoked', 'Permission revoked')]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='connected_devices')
    device_type = models.CharField(max_length=30, choices=DEVICE_TYPES, default='smartwatch')
    manufacturer = models.CharField(max_length=80, blank=True)
    label = models.CharField(max_length=120, blank=True)
    connection_status = models.CharField(max_length=20, choices=CONNECTION_STATUSES, default='connected')
    consent_status = models.CharField(max_length=20, choices=CONSENT_STATUSES, default='granted')
    is_simulated = models.BooleanField(default=False, help_text='Development/testing data only.')
    connected_at = models.DateTimeField(auto_now_add=True)
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_sync_error = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-connected_at', '-id']

    def __str__(self):
        return f"{self.get_device_type_display()} ({self.user})"


class WellnessConsent(models.Model):
    PERMISSION_STATUSES = [('granted', 'Granted'), ('revoked', 'Revoked')]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='wellness_consents')
    consent_type = models.CharField(max_length=30, choices=MEASUREMENT_CHOICES)
    permission_status = models.CharField(max_length=10, choices=PERMISSION_STATUSES, default='granted')
    granted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['user', 'consent_type'], name='unique_wellness_consent')]

    def __str__(self):
        return f"{self.user} · {self.consent_type} · {self.permission_status}"


class SensorMeasurement(models.Model):
    VALIDATION_STATUSES = [('valid', 'Valid'), ('rejected', 'Rejected')]
    SOURCES = [('simulated', 'Simulated (development)'), ('device', 'Connected device')]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sensor_measurements')
    device = models.ForeignKey(ConnectedDevice, on_delete=models.SET_NULL, null=True, blank=True, related_name='measurements')
    measurement_type = models.CharField(max_length=30, choices=MEASUREMENT_CHOICES)
    measurement_value = models.DecimalField(max_digits=10, decimal_places=2)
    unit = models.CharField(max_length=20)
    recorded_at = models.DateTimeField()
    source = models.CharField(max_length=20, choices=SOURCES, default='device')
    validation_status = models.CharField(max_length=20, choices=VALIDATION_STATUSES, default='valid')

    class Meta:
        ordering = ['-recorded_at', '-id']
        indexes = [models.Index(fields=['user', 'measurement_type', 'recorded_at'])]


class AIConversation(models.Model):
    CONVERSATION_TYPES = [('assistant', 'Assistant chat'), ('assessment_guide', 'Assessment guide'), ('wellness_question', 'Wellness question')]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='ai_conversations')
    conversation_type = models.CharField(max_length=30, choices=CONVERSATION_TYPES, default='assistant')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']


class AIMessage(models.Model):
    SENDERS = [('client', 'Client'), ('assistant', 'MindCare AI Assistant'), ('system', 'System')]

    conversation = models.ForeignKey(AIConversation, on_delete=models.CASCADE, related_name='messages')
    sender = models.CharField(max_length=10, choices=SENDERS)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']


class AIReport(models.Model):
    REPORT_STATUSES = [
        ('draft', 'Draft'), ('pending_review', 'Pending professional review'),
        ('reviewed', 'Reviewed by professional'), ('follow_up', 'Follow-up recommended'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='ai_reports')
    assessment_attempt = models.ForeignKey('TestAttempt', on_delete=models.SET_NULL, null=True, blank=True, related_name='ai_reports')
    report_content = models.JSONField(default=dict)
    report_status = models.CharField(max_length=20, choices=REPORT_STATUSES, default='pending_review')
    generated_at = models.DateTimeField(auto_now_add=True)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_ai_reports')

    class Meta:
        ordering = ['-generated_at', '-id']


class WellnessSummary(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='wellness_summaries')
    summary_period = models.CharField(max_length=40)
    sleep_summary = models.TextField(blank=True)
    activity_summary = models.TextField(blank=True)
    sensor_summary = models.TextField(blank=True)
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-generated_at', '-id']


class WellnessAuditLog(models.Model):
    """Records who viewed or changed private wellness data, and when."""
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='wellness_actions')
    subject = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='wellness_audit_entries')
    action = models.CharField(max_length=60)
    detail = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at', '-id']



class CallSignal(models.Model):
    """Short-lived signalling message used to set up in-app audio/video calls."""
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='call_signals_sent')
    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='call_signals_received')
    kind = models.CharField(max_length=16)
    payload = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        indexes = [models.Index(fields=['recipient', 'id'], name='clinic_call_recipient_idx')]



class CallRingtone(models.Model):
    """Ringtone played when someone receives an in-app call. Stored in the database so it survives redeploys."""
    name = models.CharField(max_length=200)
    content_type = models.CharField(max_length=60)
    data = models.BinaryField()
    uploaded_at = models.DateTimeField(auto_now_add=True)
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')


class StoredFile(models.Model):
    """An uploaded file (profile photo, logo, ...) kept in the database so it survives redeploys."""
    name = models.CharField(max_length=500, unique=True)
    content_type = models.CharField(max_length=100)
    data = models.BinaryField()
    created_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name


class UserPresence(models.Model):
    """When a signed-in person was last seen with the portal open (drives the green "online" dot)."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='presence')
    last_seen = models.DateTimeField(default=timezone.now)
