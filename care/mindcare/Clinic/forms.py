from django import forms
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm, PasswordChangeForm
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import UploadedFile
from django.core.validators import URLValidator
from django.contrib.auth import password_validation
from django.utils import timezone
from datetime import time
import json
import re
from .models import (
    Appointment, Assessment, Message, Announcement, DashboardContent, ClinicForm,
    ClinicFormField, WebsiteSettings, ClientProfile, StaffMember, Assignment,
    ClientAssessment, PublicPageSection, PublicPageItem, WellnessCheckIn, LegalDocument,
    LegalDocumentSection, PublicInquiry, MentalHealthTest, TestQuestion, HomeImage, SocialLink,
)
from .mental_tests import bands_text, parse_bands

User = get_user_model()


class EmailLoginForm(AuthenticationForm):
    remember_me = forms.BooleanField(required=False, label='Remember me')

    def clean(self):
        identifier = self.cleaned_data.get('username', '').strip()
        if '@' in identifier:
            matching_user = User.objects.filter(email__iexact=identifier).first()
            if matching_user:
                self.cleaned_data['username'] = matching_user.get_username()
        return super().clean()


class TwoFactorCodeForm(forms.Form):
    token = forms.RegexField(
        regex=r'^\d{6}$',
        label='Authenticator code',
        error_messages={'invalid': 'Enter the six-digit code from your authenticator app.'},
        widget=forms.TextInput(attrs={
            'inputmode': 'numeric', 'autocomplete': 'one-time-code',
            'pattern': '[0-9]{6}', 'maxlength': '6',
        }),
    )


class TwoFactorDisableForm(TwoFactorCodeForm):
    password = forms.CharField(widget=forms.PasswordInput, label='Current password')


class RegistrationForm(UserCreationForm):
    full_name = forms.CharField(
        max_length=150,
        label='Full name',
        widget=forms.TextInput(attrs={'placeholder': 'Enter your full name', 'autocomplete': 'name'}),
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'placeholder': 'Enter your email', 'autocomplete': 'email'}),
    )
    policies_acknowledged = forms.BooleanField(
        required=True,
        label='I have read and agree to the Privacy Policy and Terms and Conditions',
        error_messages={'required': 'Please confirm that you have read and agree to these policies.'},
    )

    class Meta:
        model = User
        fields = ('email',)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs.update({
            'placeholder': 'Create a password',
            'autocomplete': 'new-password',
        })
        self.fields['password2'].widget.attrs.update({
            'placeholder': 'Confirm your password',
            'autocomplete': 'new-password',
        })

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("A user with this email already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        full_name_parts = self.cleaned_data['full_name'].strip().split(maxsplit=1)
        user.first_name = full_name_parts[0]
        user.last_name = full_name_parts[1] if len(full_name_parts) > 1 else ''
        user.email = self.cleaned_data['email']
        user.username = self.username_for_email(self.cleaned_data['email'])
        if commit:
            user.save()
            self.save_m2m()
        return user

    @staticmethod
    def username_for_email(email):
        username_base = ''.join(
            character for character in email.split('@', 1)[0]
            if character.isalnum() or character in '._-'
        )[:120] or 'client'
        username = username_base
        suffix = 1
        while User.objects.filter(username__iexact=username).exists():
            username = f'{username_base[:125]}-{suffix}'
            suffix += 1
        return username


def published_service_queryset():
    return PublicPageItem.objects.filter(
        is_published=True, section__key='care', section__is_published=True,
    ).order_by('display_order', 'id')


class AppointmentForm(forms.ModelForm):
    service = forms.ModelChoiceField(
        queryset=published_service_queryset(),
        required=False,
        empty_label='General session (no specific service)',
        widget=forms.Select(attrs={'class': 'form-control'}),
        help_text="Optional: choose the service this session is for",
    )
    date = forms.DateField(
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
        help_text="Select your preferred date"
    )
    time = forms.TimeField(
        widget=forms.TimeInput(attrs={'type': 'time', 'class': 'form-control'}),
        help_text="Select your preferred time"
    )

    class Meta:
        model = Appointment
        fields = ['service', 'title', 'date', 'time', 'clinician', 'notes']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Session title'}),
            'clinician': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Preferred clinician'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Any special notes or concerns'}),
        }

    def clean_date(self):
        appointment_date = self.cleaned_data['date']
        if appointment_date < timezone.localdate():
            raise forms.ValidationError('Choose today or a future date.')
        return appointment_date


class AssessmentForm(forms.Form):
    assessment_type = forms.ChoiceField(
        choices=[('depression', 'Depression screening (PHQ-9)')],
        widget=forms.Select(attrs={'class': 'form-control'})
    )

    # PHQ-9 Questions
    q1 = forms.ChoiceField(label="Little interest or pleasure in doing things", choices=[(i, str(i)) for i in range(4)], widget=forms.RadioSelect)
    q2 = forms.ChoiceField(label="Feeling down, depressed, or hopeless", choices=[(i, str(i)) for i in range(4)], widget=forms.RadioSelect)
    q3 = forms.ChoiceField(label="Trouble falling or staying asleep, or sleeping too much", choices=[(i, str(i)) for i in range(4)], widget=forms.RadioSelect)
    q4 = forms.ChoiceField(label="Feeling tired or having little energy", choices=[(i, str(i)) for i in range(4)], widget=forms.RadioSelect)
    q5 = forms.ChoiceField(label="Poor appetite or overeating", choices=[(i, str(i)) for i in range(4)], widget=forms.RadioSelect)
    q6 = forms.ChoiceField(label="Feeling bad about yourself or that you are a failure", choices=[(i, str(i)) for i in range(4)], widget=forms.RadioSelect)
    q7 = forms.ChoiceField(label="Trouble concentrating on things", choices=[(i, str(i)) for i in range(4)], widget=forms.RadioSelect)
    q8 = forms.ChoiceField(label="Moving or speaking so slowly that others noticed", choices=[(i, str(i)) for i in range(4)], widget=forms.RadioSelect)
    q9 = forms.ChoiceField(label="Thoughts that you would be better off dead", choices=[(i, str(i)) for i in range(4)], widget=forms.RadioSelect)


class ClientAssessmentBuilderForm(forms.ModelForm):
    questions_json = forms.CharField(widget=forms.HiddenInput)

    class Meta:
        model = ClientAssessment
        fields = ['title', 'description', 'assigned_users', 'due_date', 'status']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'assigned_users': forms.SelectMultiple(attrs={'size': 5}),
            'due_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['assigned_users'].queryset = User.objects.filter(
            is_active=True, is_staff=False, is_superuser=False,
        )
        self.fields['assigned_users'].help_text = 'Select one or more clients. Leave empty to save a draft without recipients.'
        if self.instance.pk and not self.is_bound:
            self.fields['questions_json'].initial = json.dumps([
                {
                    'prompt': question.prompt,
                    'type': question.question_type,
                    'options': question.options,
                    'correct_answers': question.correct_answers,
                    'points': question.points,
                }
                for question in self.instance.questions.all()
            ])

    def clean_questions_json(self):
        raw_value = self.cleaned_data['questions_json']
        try:
            questions = json.loads(raw_value)
        except (TypeError, json.JSONDecodeError) as error:
            raise forms.ValidationError('The questions could not be read. Please review the assessment builder.') from error
        if not isinstance(questions, list) or not 1 <= len(questions) <= 10:
            raise forms.ValidationError('An assessment must contain between 1 and 10 questions.')

        valid_types = {'multiple_choice', 'checkboxes', 'short_answer', 'true_false'}
        for index, question in enumerate(questions, start=1):
            if not isinstance(question, dict):
                raise forms.ValidationError(f'Question {index} is invalid.')
            prompt = question.get('prompt')
            question_type = question.get('type')
            options = question.get('options', [])
            correct_answers = question.get('correct_answers', [])
            points = question.get('points', 1)
            if not isinstance(prompt, str) or not prompt.strip() or len(prompt.strip()) > 500:
                raise forms.ValidationError(f'Question {index} needs text (up to 500 characters).')
            if question_type not in valid_types:
                raise forms.ValidationError(f'Question {index} has an unsupported answer type.')
            if not isinstance(points, int) or not 1 <= points <= 100:
                raise forms.ValidationError(f'Question {index} marks must be between 1 and 100.')
            if not isinstance(options, list) or not isinstance(correct_answers, list):
                raise forms.ValidationError(f'Question {index} options and answer keys must be lists.')
            options = [option.strip() for option in options if isinstance(option, str) and option.strip()]
            correct_answers = [answer.strip() for answer in correct_answers if isinstance(answer, str) and answer.strip()]
            if question_type in {'multiple_choice', 'checkboxes'} and (len(options) < 2 or len(options) > 12):
                raise forms.ValidationError(f'Question {index} needs between 2 and 12 answer options.')
            if question_type == 'true_false':
                options = ['True', 'False']
            if question_type in {'multiple_choice', 'checkboxes', 'true_false'}:
                if not correct_answers or any(answer not in options for answer in correct_answers):
                    raise forms.ValidationError(f'Question {index} needs a correct answer selected from its options.')
                if question_type in {'multiple_choice', 'true_false'} and len(correct_answers) != 1:
                    raise forms.ValidationError(f'Question {index} must have exactly one correct answer.')
            question['prompt'] = prompt.strip()
            question['options'] = options
            question['correct_answers'] = correct_answers
        return questions

MESSAGE_AUDIO_EXTENSIONS = ('.webm', '.ogg', '.oga', '.m4a', '.mp4', '.mp3', '.wav')
MESSAGE_ATTACHMENT_ACCEPT = 'image/jpeg,image/png,image/gif,image/webp,audio/webm,audio/ogg,audio/mp4,audio/mpeg,audio/wav,.webm,.ogg,.m4a,.mp3,.wav'


def validate_message_attachment(attachment):
    """Accept chat images and voice notes only, checking size, extension and file signature."""
    if not attachment:
        return attachment
    if attachment.size > 8 * 1024 * 1024:
        raise forms.ValidationError('Files must be 8 MB or smaller.')
    header = attachment.read(12)
    attachment.seek(0)
    name = (attachment.name or '').lower()
    extension = f".{name.rsplit('.', 1)[-1]}" if '.' in name else ''
    is_image = (
        header.startswith((b'\xff\xd8\xff', b'\x89PNG\r\n\x1a\n', b'GIF87a', b'GIF89a'))
        or (header[:4] == b'RIFF' and header[8:12] == b'WEBP')
    )
    is_audio = extension in MESSAGE_AUDIO_EXTENSIONS and (
        header.startswith((b'\x1aE\xdf\xa3', b'OggS', b'ID3', b'\xff\xfb', b'\xff\xf3'))
        or header[4:8] == b'ftyp'
        or (header[:4] == b'RIFF' and header[8:12] == b'WAVE')
    )
    if not is_image and not is_audio:
        raise forms.ValidationError('Choose a valid image (JPEG, PNG, GIF, WebP) or a voice note.')
    return attachment


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ['recipient', 'content', 'attachment']
        widgets = {
            'recipient': forms.Select(attrs={'class': 'form-control'}),
            'content': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Type your message here...'}),
            'attachment': forms.ClearableFileInput(attrs={'accept': MESSAGE_ATTACHMENT_ACCEPT}),
        }

    def clean_attachment(self):
        return validate_message_attachment(self.cleaned_data.get('attachment'))
        if attachment.size > 8 * 1024 * 1024:
            raise forms.ValidationError('Images must be 8 MB or smaller.')
        signatures = (
            (b'\xff\xd8\xff', 'image/jpeg'),
            (b'\x89PNG\r\n\x1a\n', 'image/png'),
            (b'GIF87a', 'image/gif'),
            (b'GIF89a', 'image/gif'),
        )
        header = attachment.read(12)
        attachment.seek(0)
        is_webp = header[:4] == b'RIFF' and header[8:12] == b'WEBP'
        if not is_webp and not any(header.startswith(signature) for signature, _ in signatures):
            raise forms.ValidationError('Choose a valid JPEG, PNG, GIF, or WebP image.')
        return attachment

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if user:
            if user.is_superuser:
                contacts = User.objects.filter(is_staff=False, is_superuser=False, is_active=True)
            elif user.is_staff:
                contacts = User.objects.filter(is_staff=False, is_superuser=False, is_active=True)
            else:
                contacts = User.objects.filter(is_staff=True, is_active=True)
            self.fields['recipient'].queryset = contacts
            if contacts.exists() and not user.is_superuser and not user.is_staff:
                self.fields['recipient'].initial = contacts.first()


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ['title', 'content', 'image', 'attachment', 'target_users', 'is_active']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Announcement title'}),
            'content': forms.Textarea(attrs={'class': 'form-control', 'rows': 6, 'placeholder': 'Announcement content'}),
            'attachment': forms.FileInput(attrs={
                'class': 'form-control',
                'accept': '.pdf,.doc,.docx,.odt,.rtf,.txt,.png,.jpg,.jpeg,.webp',
            }),
            'target_users': forms.SelectMultiple(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['target_users'].queryset = User.objects.filter(is_superuser=False, is_staff=False, is_active=True)
        self.fields['target_users'].required = False
        self.fields['target_users'].help_text = "Select specific users or leave empty to send to all users"
        self.fields['attachment'].required = False
        self.fields['attachment'].help_text = 'Optional: PDF, Word, OpenDocument, text, or image file (10 MB maximum).'
        self.fields['image'].required = False
        self.fields['image'].label = 'Picture (optional)'
        self.fields['image'].widget.attrs['accept'] = '.png,.jpg,.jpeg,.webp'

    def clean_attachment(self):
        attachment = self.cleaned_data.get('attachment')
        if not attachment:
            return attachment
        if attachment.size > 10 * 1024 * 1024:
            raise forms.ValidationError('Announcement files must be 10 MB or smaller.')
        allowed_extensions = {
            '.pdf', '.doc', '.docx', '.odt', '.rtf', '.txt',
            '.png', '.jpg', '.jpeg', '.webp',
        }
        extension = f".{attachment.name.rsplit('.', 1)[-1].lower()}" if '.' in attachment.name else ''
        if extension not in allowed_extensions:
            raise forms.ValidationError('Upload a PDF, Word, OpenDocument, text, PNG, JPG, or WebP file.')
        return attachment


    def clean_image(self):
        image = self.cleaned_data.get('image')
        if image and hasattr(image, 'size') and image.size > 5 * 1024 * 1024:
            raise forms.ValidationError('Pictures must be 5 MB or smaller.')
        return image


class ContactForm(forms.Form):
    recipient = forms.ModelChoiceField(queryset=User.objects.none(), label='Clinic professional')
    message = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 6, 'placeholder': 'Type your message to your clinician...'})
    )
    attachment = forms.FileField(
        required=False,
        widget=forms.ClearableFileInput(attrs={'accept': MESSAGE_ATTACHMENT_ACCEPT}),
    )

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if user:
            self.fields['recipient'].queryset = User.objects.filter(is_staff=True, is_active=True)

    def clean_attachment(self):
        return validate_message_attachment(self.cleaned_data.get('attachment'))
        if attachment.size > 8 * 1024 * 1024:
            raise forms.ValidationError('Images must be 8 MB or smaller.')
        header = attachment.read(12)
        attachment.seek(0)
        signatures = (b'\xff\xd8\xff', b'\x89PNG\r\n\x1a\n', b'GIF87a', b'GIF89a')
        is_webp = header[:4] == b'RIFF' and header[8:12] == b'WEBP'
        if not is_webp and not any(header.startswith(signature) for signature in signatures):
            raise forms.ValidationError('Choose a valid JPEG, PNG, GIF, or WebP image.')
        return attachment


class DashboardContentForm(forms.ModelForm):
    class Meta:
        model = DashboardContent
        fields = ['user', 'target_users', 'title', 'body', 'category', 'image', 'url', 'shared', 'active']
        widgets = {
            'user': forms.Select(attrs={'class': 'form-control'}),
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Content title'}),
            'body': forms.Textarea(attrs={'class': 'form-control', 'rows': 4, 'placeholder': 'Description or instructions'}),
            'url': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'Optional URL'}),
            'shared': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['user'].queryset = User.objects.filter(is_superuser=False, is_staff=False)
        self.fields['target_users'].queryset = User.objects.filter(is_superuser=False, is_staff=False, is_active=True)
        self.fields['target_users'].required = False
        target_widget = forms.CheckboxSelectMultiple()
        self.fields['target_users'].widget = target_widget
        target_widget.choices = self.fields['target_users'].choices
        self.fields['target_users'].help_text = 'Select one or more clients, or use Share with all users.'
        self.fields['user'].required = False
        self.fields['user'].help_text = 'Leave blank for shared announcements available to all users.'
        self.fields['shared'].label = 'Share with all users'
        self.fields['active'].label = 'Active'

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if isinstance(image, UploadedFile):
            if image.size > 4 * 1024 * 1024:
                raise forms.ValidationError('Resource images must be 4 MB or smaller.')
            if not image.name.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                raise forms.ValidationError('Upload a PNG, JPG, or WebP image.')
        return image


class UserManagementForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'is_active', 'is_staff']

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('A user with this email already exists.')
        return email


class ClinicFormBuilder(forms.ModelForm):
    questions_json = forms.CharField(required=False, initial='[]', widget=forms.HiddenInput())

    class Meta:
        model = ClinicForm
        fields = ['title', 'description', 'category', 'attachment', 'assigned_users', 'allow_multiple_responses']
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'attachment': forms.ClearableFileInput(attrs={'accept': '.pdf,.doc,.docx,.odt,.rtf,.txt,.png,.jpg,.jpeg'}),
            'assigned_users': forms.SelectMultiple(attrs={'size': 6}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['allow_multiple_responses'].label = 'Allow multiple responses from each client'
        self.fields['allow_multiple_responses'].initial = True
        self.fields['category'].required = False
        self.fields['category'].initial = self.fields['category'].initial or 'wellness'
        self.fields['assigned_users'].queryset = User.objects.filter(
            is_active=True, is_staff=False, is_superuser=False,
        )
        self.fields['assigned_users'].required = False
        self.fields['assigned_users'].label = 'Clients who can access this form'
        self.fields['assigned_users'].help_text = 'Select one or more clients. Leave empty to make this available to all active clients.'
        if self.instance.pk:
            questions = [
                {
                    'label': field.label,
                    'type': field.field_type,
                    'required': field.required,
                    'choices': field.choices.splitlines(),
                    'section': field.section,
                    'url': field.link_url,
                }
                for field in self.instance.fields.order_by('order')
            ]
            self.fields['questions_json'].initial = json.dumps(questions)
            if self.instance.responses.exists():
                self.fields['questions_json'].disabled = True

    def clean_questions_json(self):
        raw_questions = self.cleaned_data.get('questions_json', '').strip() or '[]'
        try:
            questions = json.loads(raw_questions)
        except (TypeError, json.JSONDecodeError):
            raise forms.ValidationError('The questions could not be read. Please review them and try again.')
        if not isinstance(questions, list) or not 1 <= len(questions) <= 50:
            raise forms.ValidationError('Add between 1 and 50 questions to this form.')
        valid_types = {choice[0] for choice in ClinicFormField.FIELD_TYPES}
        choice_types = {'select', 'radio', 'multiselect'}
        url_validator = URLValidator(schemes=['http', 'https'])
        cleaned_questions = []
        for index, question in enumerate(questions, start=1):
            if not isinstance(question, dict):
                raise forms.ValidationError(f'Question {index} is invalid.')
            label = str(question.get('label', '')).strip()
            field_type = question.get('type')
            required = question.get('required') is True
            section = str(question.get('section', '')).strip()
            url = str(question.get('url', '')).strip()
            choices = question.get('choices', [])
            if not label or len(label) > 180:
                raise forms.ValidationError(f'Question {index} needs a title of 1 to 180 characters.')
            if not isinstance(field_type, str) or field_type not in valid_types:
                raise forms.ValidationError(f'Choose a valid answer type for question {index}.')
            if len(section) > 120:
                raise forms.ValidationError(f'The section name for question {index} is too long.')
            if not isinstance(choices, list):
                raise forms.ValidationError(f'Choices for question {index} are invalid.')
            if field_type == 'link':
                try:
                    url_validator(url)
                except forms.ValidationError:
                    raise forms.ValidationError(f'Question {index} needs a valid link starting with https:// or http://.')
            elif url:
                raise forms.ValidationError(f'Only link questions can include a URL (question {index}).')
            options = [str(option).strip() for option in choices if str(option).strip()]
            if field_type in choice_types and not 2 <= len(options) <= 20:
                raise forms.ValidationError(f'Question {index} needs between 2 and 20 choices.')
            if any(len(option) > 180 for option in options):
                raise forms.ValidationError(f'Each choice in question {index} must be 180 characters or fewer.')
            if len({option.casefold() for option in options}) != len(options):
                raise forms.ValidationError(f'Question {index} contains duplicate choices.')
            cleaned_questions.append({
                'label': label,
                'type': field_type,
                'required': required if field_type != 'link' else False,
                'choices': options if field_type in choice_types else [],
                'section': section,
                'url': url if field_type == 'link' else '',
            })
        return cleaned_questions


class WebsiteSettingsForm(forms.ModelForm):
    remove_logo = forms.BooleanField(required=False, label='Remove current logo')

    class Meta:
        model = WebsiteSettings
        fields = [
            'clinic_name', 'website_name', 'contact_email', 'contact_phone', 'contact_address',
            'primary_color', 'secondary_color', 'homepage_heading', 'homepage_intro',
            'homepage_meet_title', 'homepage_meet_intro', 'homepage_clinicians',
            'homepage_featured_resource', 'homepage_resources', 'homepage_next_session',
            'homepage_mood_prompt', 'logo',
        ]
        widgets = {
            'primary_color': forms.TextInput(attrs={'type': 'color'}),
            'secondary_color': forms.TextInput(attrs={'type': 'color'}),
            'logo': forms.FileInput(attrs={'accept': 'image/png,image/jpeg,image/webp'}),
            'homepage_intro': forms.Textarea(attrs={'rows': 4}),
            'homepage_meet_intro': forms.Textarea(attrs={'rows': 2}),
            'homepage_clinicians': forms.Textarea(attrs={'rows': 8}),
            'homepage_featured_resource': forms.Textarea(attrs={'rows': 6}),
            'homepage_resources': forms.Textarea(attrs={'rows': 8}),
            'homepage_next_session': forms.Textarea(attrs={'rows': 6}),
        }

    def clean_primary_color(self):
        return self._clean_color('primary_color')

    def clean_secondary_color(self):
        return self._clean_color('secondary_color')

    def _clean_color(self, field_name):
        value = self.cleaned_data[field_name]
        if len(value) != 7 or not value.startswith('#') or any(character not in '0123456789abcdefABCDEF' for character in value[1:]):
            raise forms.ValidationError('Enter a valid six-digit hex color.')
        return value

    def clean_logo(self):
        logo = self.cleaned_data.get('logo')
        if isinstance(logo, UploadedFile):
            if logo.size > 2 * 1024 * 1024:
                raise forms.ValidationError('Logo files must be 2 MB or smaller.')
            if not logo.name.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                raise forms.ValidationError('Upload a PNG, JPG, or WebP image.')
        return logo


class WelcomeAudioSettingsForm(forms.ModelForm):
    class Meta:
        model = WebsiteSettings
        fields = [
            'welcome_audio_enabled',
            'welcome_audio_message',
            'welcome_audio_language',
            'welcome_audio_voice',
            'welcome_audio_interval',
        ]
        labels = {
            'welcome_audio_language': 'Spoken language',
            'welcome_audio_voice': 'Voice gender',
            'welcome_audio_interval': 'Repeat interval (minutes)',
        }
        widgets = {
            'welcome_audio_enabled': forms.CheckboxInput(attrs={'class': 'welcome-audio-checkbox'}),
            'welcome_audio_message': forms.Textarea(attrs={
                'rows': 3,
                'maxlength': 280,
                'class': 'welcome-audio-control',
            }),
            'welcome_audio_language': forms.Select(attrs={'class': 'welcome-audio-control'}),
            'welcome_audio_voice': forms.Select(attrs={'class': 'welcome-audio-control'}),
            'welcome_audio_interval': forms.NumberInput(attrs={
                'min': 1,
                'max': 1440,
                'class': 'welcome-audio-control',
            }),
        }

    def clean_welcome_audio_message(self):
        message = self.cleaned_data['welcome_audio_message'].strip()
        if '{name}' not in message:
            raise forms.ValidationError('Include {name} where the user account name should be spoken.')
        return message


class WebsiteLogoForm(forms.ModelForm):
    remove_logo = forms.BooleanField(required=False, label='Remove current logo')

    class Meta:
        model = WebsiteSettings
        fields = ['logo']
        widgets = {'logo': forms.FileInput(attrs={'accept': 'image/png,image/jpeg,image/webp'})}

    def clean_logo(self):
        logo = self.cleaned_data.get('logo')
        if isinstance(logo, UploadedFile):
            if logo.size > 2 * 1024 * 1024:
                raise forms.ValidationError('Logo files must be 2 MB or smaller.')
            if not logo.name.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                raise forms.ValidationError('Upload a PNG, JPG, or WebP image.')
        return logo

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('logo') and cleaned_data.get('remove_logo'):
            self.add_error('remove_logo', 'Upload a new logo or remove the current one, not both.')
        if not cleaned_data.get('logo') and not cleaned_data.get('remove_logo') and not self.instance.logo:
            self.add_error('logo', 'Choose a logo image to upload.')
        return cleaned_data


class WebsiteDetailsForm(forms.ModelForm):
    class Meta:
        model = WebsiteSettings
        fields = [
            'clinic_name', 'website_name', 'contact_email', 'contact_phone',
            'contact_address', 'primary_color', 'secondary_color',
        ]
        widgets = {
            'primary_color': forms.TextInput(attrs={'type': 'color'}),
            'secondary_color': forms.TextInput(attrs={'type': 'color'}),
        }

    def clean_primary_color(self):
        return self._clean_color('primary_color')

    def clean_secondary_color(self):
        return self._clean_color('secondary_color')

    def _clean_color(self, field_name):
        value = self.cleaned_data[field_name]
        if len(value) != 7 or not value.startswith('#') or any(character not in '0123456789abcdefABCDEF' for character in value[1:]):
            raise forms.ValidationError('Enter a valid six-digit hex color.')
        return value


class UrgentHelpSettingsForm(forms.ModelForm):
    class Meta:
        model = WebsiteSettings
        fields = [
            'urgent_help_published', 'urgent_help_heading', 'urgent_help_message',
            'urgent_help_note', 'urgent_help_emergency_label', 'urgent_help_emergency_phone',
            'urgent_help_ambulance_label', 'urgent_help_ambulance_phone', 'urgent_help_contact_label',
        ]
        widgets = {
            'urgent_help_message': forms.Textarea(attrs={'rows': 3}),
            'urgent_help_note': forms.Textarea(attrs={'rows': 2}),
        }
        labels = {
            'urgent_help_published': 'Publish urgent-help banner',
            'urgent_help_heading': 'Banner heading',
            'urgent_help_message': 'Emergency instructions',
            'urgent_help_note': 'Additional note',
            'urgent_help_emergency_label': 'Emergency button text',
            'urgent_help_emergency_phone': 'Emergency phone number',
            'urgent_help_ambulance_label': 'Ambulance button text',
            'urgent_help_ambulance_phone': 'Ambulance phone number',
            'urgent_help_contact_label': 'Clinic contact button text',
        }
        help_texts = {
            'urgent_help_published': 'Turn off to hide this banner from the public homepage.',
            'urgent_help_message': 'This message is shown to visitors in the urgent-help banner.',
            'urgent_help_emergency_phone': 'Digits and an optional leading + sign. The button uses a tap-to-call link.',
            'urgent_help_ambulance_phone': 'Digits and an optional leading + sign. The button uses a tap-to-call link.',
        }

    def clean_urgent_help_emergency_phone(self):
        return self._clean_phone('urgent_help_emergency_phone')

    def clean_urgent_help_ambulance_phone(self):
        return self._clean_phone('urgent_help_ambulance_phone')

    def _clean_phone(self, field_name):
        value = self.cleaned_data[field_name].strip()
        if not re.fullmatch(r'\+?\d[\d\s().-]{2,22}', value):
            raise forms.ValidationError('Enter a valid telephone number.')
        return re.sub(r'[^\d+]', '', value)


class AssignmentGradeScaleForm(forms.ModelForm):
    class Meta:
        model = WebsiteSettings
        fields = ['grade_a_min', 'grade_b_min', 'grade_c_min', 'grade_d_min']
        labels = {
            'grade_a_min': 'A starts at (%)',
            'grade_b_min': 'B starts at (%)',
            'grade_c_min': 'C starts at (%)',
            'grade_d_min': 'D starts at (%)',
        }
        widgets = {
            'grade_a_min': forms.NumberInput(attrs={'min': 0, 'max': 100}),
            'grade_b_min': forms.NumberInput(attrs={'min': 0, 'max': 100}),
            'grade_c_min': forms.NumberInput(attrs={'min': 0, 'max': 100}),
            'grade_d_min': forms.NumberInput(attrs={'min': 0, 'max': 100}),
        }

    def clean(self):
        cleaned = super().clean()
        thresholds = [cleaned.get(f'grade_{letter}_min') for letter in 'abcd']
        if all(value is not None for value in thresholds) and not all(
            high > low for high, low in zip(thresholds, thresholds[1:])
        ):
            raise forms.ValidationError('Grade thresholds must descend from A through D.')
        return cleaned


class AppointmentStatusForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ['status', 'clinician', 'notes']


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['username', 'first_name', 'last_name', 'email']

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('A user with this email already exists.')
        return email


class ClientAccountForm(forms.ModelForm):
    full_name = forms.CharField(max_length=150, label='Full name')
    phone = forms.CharField(max_length=40, required=False, label='Phone number')

    class Meta:
        model = User
        fields = ['email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields['full_name'].initial = self.instance.get_full_name()

    def clean_email(self):
        email = self.cleaned_data['email'].strip()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('A user with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        name_parts = self.cleaned_data['full_name'].strip().split(maxsplit=1)
        user.first_name = name_parts[0]
        user.last_name = name_parts[1] if len(name_parts) > 1 else ''
        if commit:
            user.save()
        return user


class ClientProfileForm(forms.ModelForm):
    remove_image = forms.BooleanField(required=False, label='Remove profile image')

    class Meta:
        model = ClientProfile
        fields = ['phone', 'image']

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if isinstance(image, UploadedFile):
            if image.size > 3 * 1024 * 1024:
                raise forms.ValidationError('Profile images must be 3 MB or smaller.')
            if not image.name.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                raise forms.ValidationError('Upload a PNG, JPG, or WebP image.')
        return image


class NotificationPreferencesForm(forms.ModelForm):
    class Meta:
        model = ClientProfile
        fields = ['email_notifications', 'appointment_reminders', 'message_alerts']


class DataSharingPreferenceForm(forms.ModelForm):
    class Meta:
        model = ClientProfile
        fields = ['anonymous_data_sharing']


class StaffManagementForm(forms.ModelForm):
    remove_image = forms.BooleanField(required=False, label='Remove current photo')

    class Meta:
        model = StaffMember
        fields = ['user', 'full_name', 'position', 'image', 'phone', 'email', 'biography', 'is_active']
        widgets = {'biography': forms.Textarea(attrs={'rows': 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['user'].queryset = User.objects.filter(is_staff=True, is_active=True, is_superuser=False)
        self.fields['user'].required = False

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if isinstance(image, UploadedFile):
            if image.size > 4 * 1024 * 1024:
                raise forms.ValidationError('Staff photos must be 4 MB or smaller.')
            if not image.name.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                raise forms.ValidationError('Upload a PNG, JPG, or WebP image.')
        return image


class AssignmentForm(forms.ModelForm):
    questions_json = forms.CharField(
        required=False,
        initial='[]',
        widget=forms.HiddenInput(attrs={'id': 'id_questions_json'}),
        label='Assignment questions',
    )
    clients = forms.ModelMultipleChoiceField(
        queryset=User.objects.none(),
        label='Client or clients',
        required=False,
        widget=forms.SelectMultiple(attrs={'size': 6}),
    )
    all_clients = forms.BooleanField(
        required=False,
        label='Share with all active clients',
        help_text='If selected, the assignment will be created separately for every active client.',
    )

    class Meta:
        model = Assignment
        fields = [
            'title', 'description', 'instructions', 'start_date', 'start_time',
            'due_date', 'due_time', 'duration_minutes', 'total_marks',
            'priority', 'document', 'status', 'is_published',
        ]
        widgets = {
            'start_date': forms.DateInput(attrs={'type': 'date'}),
            'start_time': forms.TimeInput(attrs={'type': 'time'}),
            'due_date': forms.DateInput(attrs={'type': 'date'}),
            'due_time': forms.TimeInput(attrs={'type': 'time'}),
            'total_marks': forms.NumberInput(attrs={'min': 1}),
            'description': forms.Textarea(attrs={'rows': 3}),
            'instructions': forms.Textarea(attrs={'rows': 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['clients'].queryset = User.objects.filter(is_active=True, is_staff=False, is_superuser=False)
        if self.instance.pk:
            self.fields['clients'].initial = [self.instance.client_id]
            self.fields['questions_json'].initial = json.dumps(self.instance.questions or [])
            if self.instance.started_at or self.instance.submitted_at:
                self.fields['questions_json'].disabled = True

    def clean_questions_json(self):
        raw_questions = self.cleaned_data.get('questions_json', '').strip() or '[]'
        try:
            questions = json.loads(raw_questions)
        except (TypeError, json.JSONDecodeError):
            raise forms.ValidationError('The questions could not be read. Please review them and try again.')
        if not isinstance(questions, list) or len(questions) > 30:
            raise forms.ValidationError('Add no more than 30 assignment questions.')
        cleaned_questions = []
        for index, question in enumerate(questions, start=1):
            if not isinstance(question, dict):
                raise forms.ValidationError(f'Question {index} is invalid.')
            prompt = str(question.get('prompt', '')).strip()
            options = question.get('options', [])
            if not prompt or len(prompt) > 500:
                raise forms.ValidationError(f'Question {index} needs a prompt of 1 to 500 characters.')
            if not isinstance(options, list) or not 2 <= len(options) <= 8:
                raise forms.ValidationError(f'Question {index} needs between 2 and 8 choices.')
            choices = [str(option).strip() for option in options]
            if any(not option or len(option) > 160 for option in choices):
                raise forms.ValidationError(f'Every choice in question {index} must contain 1 to 160 characters.')
            if len({choice.casefold() for choice in choices}) != len(choices):
                raise forms.ValidationError(f'Question {index} contains duplicate choices.')
            cleaned_questions.append({'prompt': prompt, 'options': choices})
        return cleaned_questions

    def clean_clients(self):
        clients = self.cleaned_data['clients']
        if self.instance.pk and len(clients) > 1:
            raise forms.ValidationError('Edit one client assignment at a time. Create a new assignment to share with a group.')
        return clients

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get('start_date')
        start_time = cleaned_data.get('start_time') or time.min
        due_date = cleaned_data.get('due_date')
        due_time = cleaned_data.get('due_time') or time.max
        questions = cleaned_data.get('questions_json', [])
        if questions and self.instance.pk and (self.instance.started_at or self.instance.submitted_at):
            if questions != (self.instance.questions or []):
                self.add_error('questions_json', 'Questions cannot be changed after a client has started this assignment.')
        if start_date and due_date and (start_date, start_time) > (due_date, due_time):
            self.add_error('start_date', 'The assignment must start before its deadline.')
        all_clients = cleaned_data.get('all_clients', False)
        clients = cleaned_data.get('clients')
        if all_clients and self.instance.pk:
            self.add_error('all_clients', 'Create a new assignment to share with all clients.')
        elif all_clients and clients:
            self.add_error('clients', 'Clear the selected clients or uncheck the all-clients option.')
        elif all_clients and not User.objects.filter(
            is_active=True,
            is_staff=False,
            is_superuser=False,
        ).exists():
            self.add_error('all_clients', 'There are no active client accounts to receive this assignment.')
        elif not all_clients and not clients:
            self.add_error('clients', 'Select at least one client or choose all active clients.')
        return cleaned_data

    def save(self, commit=True):
        assignment = super().save(commit=False)
        assignment.questions = self.cleaned_data.get('questions_json', [])
        if commit:
            assignment.save()
            self.save_m2m()
        return assignment

    def clean_document(self):
        document = self.cleaned_data.get('document')
        if isinstance(document, UploadedFile):
            if document.size > 10 * 1024 * 1024:
                raise forms.ValidationError('Assignment documents must be 10 MB or smaller.')
            if not document.name.lower().endswith(('.pdf', '.doc', '.docx', '.txt', '.png', '.jpg', '.jpeg', '.webp')):
                raise forms.ValidationError('Upload a PDF, Word document, text file, PNG, JPG, or WebP file.')
        return document


class AssignmentGradeForm(forms.ModelForm):
    class Meta:
        model = Assignment
        fields = ['obtained_marks', 'grade_feedback']
        widgets = {'obtained_marks': forms.NumberInput(attrs={'min': 0}), 'grade_feedback': forms.Textarea(attrs={'rows': 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['obtained_marks'].required = True

    def clean_obtained_marks(self):
        marks = self.cleaned_data['obtained_marks']
        if marks is not None and marks > self.instance.total_marks:
            raise forms.ValidationError(f'Obtained marks cannot exceed {self.instance.total_marks}.')
        return marks


class WellnessCheckInForm(forms.ModelForm):
    class Meta:
        model = WellnessCheckIn
        fields = ['mood', 'stress', 'reflection']
        labels = {
            'mood': 'How has your mood been today?',
            'stress': 'How are you feeling about stress today?',
            'reflection': 'Anything you would like to remember? (optional)',
        }
        widgets = {
            'mood': forms.RadioSelect,
            'stress': forms.RadioSelect,
            'reflection': forms.Textarea(attrs={
                'rows': 3,
                'maxlength': 500,
                'placeholder': 'A short private note for yourself...',
            }),
        }


class PublicPageSectionForm(forms.ModelForm):
    HERO_FIELDS = [
        'heading', 'description', 'eyebrow', 'primary_button_text', 'primary_button_url',
        'secondary_button_text', 'secondary_button_url', 'trust_point_one',
        'trust_point_two', 'trust_point_three', 'session_label', 'session_name',
        'session_detail', 'session_status', 'session_initials', 'mood_prompt',
        'mood_emoji_one', 'mood_emoji_two', 'mood_emoji_three', 'mood_emoji_four',
        'mood_emoji_five', 'is_published',
    ]

    class Meta:
        model = PublicPageSection
        fields = [
            'heading', 'description', 'eyebrow', 'primary_button_text', 'primary_button_url',
            'secondary_button_text', 'secondary_button_url', 'trust_point_one',
            'trust_point_two', 'trust_point_three', 'session_label', 'session_name',
            'session_detail', 'session_status', 'session_initials', 'mood_prompt',
            'mood_emoji_one', 'mood_emoji_two', 'mood_emoji_three', 'mood_emoji_four',
            'mood_emoji_five', 'is_published',
        ]
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'primary_button_url': forms.TextInput(attrs={'placeholder': '/register/ or https://example.com'}),
            'secondary_button_url': forms.TextInput(attrs={'placeholder': '/login/ or https://example.com'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.key != 'hero':
            for field_name in self.HERO_FIELDS:
                if field_name not in ('heading', 'description', 'is_published'):
                    self.fields.pop(field_name, None)

    def clean_primary_button_url(self):
        return self._clean_link('primary_button_url')

    def clean_secondary_button_url(self):
        return self._clean_link('secondary_button_url')

    def _clean_link(self, field_name):
        from urllib.parse import urlsplit

        value = self.cleaned_data[field_name].strip()
        parsed = urlsplit(value)
        if value.startswith('/') and not value.startswith('//'):
            return value
        if parsed.scheme in ('http', 'https') and parsed.netloc:
            return value
        raise forms.ValidationError('Enter a safe local path or an http/https link.')


class PublicPageItemForm(forms.ModelForm):
    SECTION_FIELDS = {
        'care': ('title', 'subtitle', 'category', 'description', 'image', 'body', 'who_for', 'benefits',
                 'how_it_works', 'faqs', 'contact_info', 'button_text', 'url', 'display_order', 'is_published'),
        'wellbeing': ('title', 'description', 'body', 'image', 'button_text', 'url', 'display_order', 'is_published'),
        'steps': ('title', 'description', 'image', 'display_order', 'is_published'),
        'clinicians': ('title', 'subtitle', 'body', 'image', 'url', 'button_text', 'display_order', 'is_published'),
        'resources': ('title', 'description', 'body', 'category', 'image', 'url', 'publication_date', 'display_order', 'is_published'),
        'testimonials': ('display_name', 'body', 'image', 'display_order', 'consent_obtained', 'is_published'),
        'faqs': ('title', 'body', 'url', 'button_text', 'display_order', 'is_published'),
    }

    def __init__(self, *args, **kwargs):
        self.section = kwargs.pop('section', None)
        super().__init__(*args, **kwargs)
        if self.section:
            section_key = self.section.key
        elif self.instance.pk and self.instance.section_id:
            section_key = self.instance.section.key
        else:
            section_key = None
        if section_key in self.SECTION_FIELDS:
            keep_fields = set(self.SECTION_FIELDS[section_key])
            for field_name in list(self.fields):
                if field_name not in keep_fields:
                    self.fields.pop(field_name)
        if section_key == 'care' and 'category' in self.fields:
            self.fields['category'].widget.attrs.update({'list': 'service-category-options', 'placeholder': 'e.g. Counselling'})
            self.fields['category'].help_text = 'Pick an existing category or type a new one.'
            self.fields['faqs'].help_text = 'One FAQ per line, written as: Question | Answer'
        if section_key == 'steps':
            self.fields['image'].required = True
            self.fields['image'].help_text = 'Upload an image that illustrates this step.'

    class Meta:
        model = PublicPageItem
        fields = [
            'title', 'subtitle', 'description', 'body', 'display_name', 'category',
            'image', 'button_text', 'url', 'publication_date', 'display_order',
            'step_number', 'is_published', 'consent_obtained',
            'who_for', 'benefits', 'how_it_works', 'faqs', 'contact_info',
        ]
        widgets = {
            'who_for': forms.Textarea(attrs={'rows': 3}),
            'benefits': forms.Textarea(attrs={'rows': 4, 'placeholder': 'One benefit per line'}),
            'how_it_works': forms.Textarea(attrs={'rows': 4}),
            'faqs': forms.Textarea(attrs={'rows': 6, 'placeholder': 'Question? | Answer'}),
            'contact_info': forms.Textarea(attrs={'rows': 3}),
            'description': forms.Textarea(attrs={'rows': 3}),
            'body': forms.Textarea(attrs={'rows': 5}),
            'publication_date': forms.DateInput(attrs={'type': 'date'}),
            'display_order': forms.NumberInput(attrs={'min': 0}),
            'step_number': forms.NumberInput(attrs={'min': 1}),
        }

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if isinstance(image, UploadedFile):
            if image.size > 5 * 1024 * 1024:
                raise forms.ValidationError('Public page images must be 5 MB or smaller.')
            if not image.name.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.gif')):
                raise forms.ValidationError('Upload a PNG, JPG, WebP, or GIF image.')
        return image

    def clean(self):
        cleaned_data = super().clean()
        if (
            self.section
            and self.section.key == 'testimonials'
            and cleaned_data.get('is_published')
            and not cleaned_data.get('consent_obtained')
        ):
            self.add_error('consent_obtained', 'Obtain and record consent before publishing a testimonial.')
        return cleaned_data


class LegalDocumentForm(forms.ModelForm):
    class Meta:
        model = LegalDocument
        fields = ['title', 'summary', 'image', 'is_published']
        widgets = {
            'summary': forms.Textarea(attrs={'rows': 2}),
        }

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if isinstance(image, UploadedFile):
            if image.size > 5 * 1024 * 1024:
                raise forms.ValidationError('Image must be 5 MB or smaller.')
            if not image.name.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                raise forms.ValidationError('Upload a PNG, JPG, or WebP image.')
        return image


class LegalDocumentSectionForm(forms.ModelForm):
    class Meta:
        model = LegalDocumentSection
        fields = ['title', 'body', 'image', 'display_order']
        widgets = {
            'body': forms.Textarea(attrs={'rows': 8, 'placeholder': 'Write the details for this section...'}),
            'display_order': forms.NumberInput(attrs={'min': 0}),
        }

    def clean_image(self):
        image = self.cleaned_data.get('image')
        if isinstance(image, UploadedFile):
            if image.size > 5 * 1024 * 1024:
                raise forms.ValidationError('Image must be 5 MB or smaller.')
            if not image.name.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                raise forms.ValidationError('Upload a PNG, JPG, or WebP image.')
        return image


class DeleteAccountForm(forms.Form):
    password = forms.CharField(widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}))
    confirmation = forms.CharField(widget=forms.TextInput(attrs={'autocomplete': 'off', 'placeholder': 'DELETE'}))

    def clean_confirmation(self):
        confirmation = self.cleaned_data['confirmation']
        if confirmation != 'DELETE':
            raise forms.ValidationError('Type DELETE exactly to confirm account deletion.')
        return confirmation


class PasswordResetEmailForm(forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={'autocomplete': 'email'}))


class NewPasswordForm(forms.Form):
    password1 = forms.CharField(widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}), label='New password')
    password2 = forms.CharField(widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}), label='Confirm new password')

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_password1(self):
        password = self.cleaned_data['password1']
        if self.user:
            password_validation.validate_password(password, self.user)
        return password

    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('password1')
        password2 = cleaned_data.get('password2')
        if password1 and password2 and password1 != password2:
            self.add_error('password2', 'The two password fields did not match.')
        return cleaned_data


def build_submission_form(clinic_form, data=None):
    submission_form = forms.Form(data)
    for field in clinic_form.fields.all():
        field_name = f'field_{field.pk}'
        if field.field_type == 'link':
            generated = forms.CharField(required=False, label=field.label, widget=forms.HiddenInput())
            generated.section = field.section
            generated.is_link = True
            generated.link_url = field.link_url
            submission_form.fields[field_name] = generated
            continue
        common = {
            'label': field.label,
            'required': field.required,
            'help_text': 'Required' if field.required else 'Optional',
        }
        choices = [(choice.strip(), choice.strip()) for choice in field.choices.splitlines() if choice.strip()]
        if field.field_type == 'textarea':
            generated = forms.CharField(widget=forms.Textarea(attrs={'rows': 4}), **common)
        elif field.field_type == 'email':
            generated = forms.EmailField(**common)
        elif field.field_type == 'number':
            generated = forms.DecimalField(max_digits=12, decimal_places=2, **common)
        elif field.field_type == 'date':
            generated = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}), **common)
        elif field.field_type == 'select':
            generated = forms.ChoiceField(choices=[('', 'Select an option')] + choices, **common)
        elif field.field_type == 'radio':
            generated = forms.ChoiceField(choices=choices, widget=forms.RadioSelect, **common)
        elif field.field_type == 'multiselect':
            generated = forms.MultipleChoiceField(choices=choices, widget=forms.CheckboxSelectMultiple, **common)
        elif field.field_type == 'checkbox':
            generated = forms.BooleanField(**common)
        elif field.field_type == 'yesno':
            generated = forms.ChoiceField(choices=[('', 'Select yes or no'), ('yes', 'Yes'), ('no', 'No')], **common)
        elif field.field_type == 'rating':
            generated = forms.IntegerField(min_value=1, max_value=5, widget=forms.NumberInput(attrs={'min': 1, 'max': 5}), **common)
        else:
            generated = forms.CharField(max_length=2000, **common)
        generated.section = field.section
        generated.is_link = False
        submission_form.fields[field_name] = generated
    return submission_form


def build_client_assessment_form(assessment, data=None):
    response_form = forms.Form(data)
    for question in assessment.questions.all():
        field_name = f'question_{question.pk}'
        if question.question_type == 'multiple_choice':
            choices = [(option, option) for option in question.options]
            generated = forms.ChoiceField(choices=choices, widget=forms.RadioSelect, label=question.prompt)
        elif question.question_type == 'checkboxes':
            choices = [(option, option) for option in question.options]
            generated = forms.MultipleChoiceField(choices=choices, widget=forms.CheckboxSelectMultiple, label=question.prompt)
        elif question.question_type == 'true_false':
            generated = forms.ChoiceField(
                choices=[('True', 'True'), ('False', 'False')],
                widget=forms.RadioSelect,
                label=question.prompt,
            )
        else:
            generated = forms.CharField(label=question.prompt, max_length=2000)
        response_form.fields[field_name] = generated
    return response_form


class PublicInquiryForm(forms.ModelForm):
    """Contact form on the public homepage. Visitors do not need an account."""

    class Meta:
        model = PublicInquiry
        fields = ['name', 'email', 'phone', 'message', 'consent_to_contact']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Your full name', 'autocomplete': 'name'}),
            'email': forms.EmailInput(attrs={'placeholder': 'you@example.com', 'autocomplete': 'email'}),
            'phone': forms.TextInput(attrs={'placeholder': 'Optional', 'autocomplete': 'tel'}),
            'message': forms.Textarea(attrs={'rows': 5, 'placeholder': 'How can we help you?'}),
        }
        labels = {
            'consent_to_contact': 'I agree that MindCare Haven may contact me about my message.',
        }

    def clean_consent_to_contact(self):
        if not self.cleaned_data.get('consent_to_contact'):
            raise forms.ValidationError('Please confirm consent so we can reply to you.')
        return True


class MentalHealthTestForm(forms.ModelForm):
    bands_text = forms.CharField(
        label='Score interpretation',
        required=False,
        widget=forms.Textarea(attrs={'rows': 6, 'placeholder': '0-4 | Minimal | Guidance text | Next steps'}),
        help_text='One band per line: min-max | Label | guidance | next steps. Leave empty for tests without published score ranges.',
    )

    class Meta:
        model = MentalHealthTest
        fields = ['title', 'category', 'description', 'instructions', 'estimated_minutes', 'frequency', 'allow_guests']
        labels = {
            'estimated_minutes': 'Estimated completion time (minutes)',
            'allow_guests': 'Allow guests (not logged in) to take this test',
        }
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'instructions': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and not self.is_bound:
            self.fields['bands_text'].initial = bands_text(self.instance.scoring_configuration)

    def clean_bands_text(self):
        try:
            return parse_bands(self.cleaned_data.get('bands_text', ''))
        except ValueError as error:
            raise forms.ValidationError(str(error))

    def save(self, commit=True):
        test = super().save(commit=False)
        test.scoring_configuration = self.cleaned_data.get('bands_text') or {}
        if commit:
            test.save()
        return test


class TestQuestionForm(forms.ModelForm):
    options_text = forms.CharField(
        label='Answer options',
        widget=forms.Textarea(attrs={'rows': 6, 'placeholder': 'Not at all | 0\nSeveral days | 1'}),
        help_text='One option per line: Option text | score. Scores are added together for the total.',
    )

    class Meta:
        model = TestQuestion
        fields = ['question_text', 'question_type', 'is_required']
        labels = {'question_text': 'Question text', 'question_type': 'Question type', 'is_required': 'Required'}
        widgets = {'question_text': forms.Textarea(attrs={'rows': 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and not self.is_bound:
            self.fields['options_text'].initial = '\n'.join(
                f'{option.option_text} | {option.score_value}' for option in self.instance.options.all()
            )

    def clean_options_text(self):
        options = []
        for line_number, raw in enumerate((self.cleaned_data.get('options_text') or '').splitlines(), start=1):
            line = raw.strip()
            if not line:
                continue
            text, _, score_text = line.rpartition('|')
            if not text:
                text, score_text = line, '0'
            try:
                score = int(score_text.strip())
            except ValueError:
                raise forms.ValidationError(f'Option line {line_number}: the score must be a whole number.')
            options.append((text.strip(), score))
        if not options:
            raise forms.ValidationError('Add at least one answer option.')
        return options


class HomeImageForm(forms.ModelForm):
    """Upload or replace a photo shown on the public home page."""

    class Meta:
        model = HomeImage
        fields = ['image', 'title', 'caption', 'alt_text', 'display_order', 'is_active']
        labels = {
            'image': 'Photo',
            'title': 'Title',
            'caption': 'Short caption',
            'alt_text': 'Picture description (for screen readers)',
            'display_order': 'Order',
            'is_active': 'Show on the home page',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields['image'].required = False
            self.fields['image'].help_text = 'Leave empty to keep the current photo. JPG, PNG or WebP, 5 MB or smaller.'


class SocialLinkForm(forms.ModelForm):
    """Add or edit a social-media link shown in the website footer."""

    class Meta:
        model = SocialLink
        fields = ['platform', 'label', 'url', 'display_order', 'is_published']
        labels = {
            'platform': 'Platform',
            'label': 'Text next to the icon (optional)',
            'url': 'Link (https://...)',
            'display_order': 'Order',
            'is_published': 'Show in the footer',
        }
