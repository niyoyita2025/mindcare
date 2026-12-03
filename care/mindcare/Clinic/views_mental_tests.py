"""Views for the Mental Health Tests feature (client take/result pages and administrator test management)."""
from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import MentalHealthTestForm, TestQuestionForm
from .mental_tests import (
    DISCLAIMER, EMERGENCY_NOTE, available_tests, client_test_cards, draft_snapshot, interpret, latest_version,
    progress_summary, publish_test, save_attempt, score_submission, test_summary,
)
from .models import MentalHealthTest, TestAnswerOption, TestAttempt, TestQuestion
from .views import non_client_redirect

GUEST_ATTEMPTS_KEY = 'guest_mental_test_attempts'
FORM_TOKENS_KEY = 'mental_test_form_tokens'
MAX_TOKENS = 10

admin_required = user_passes_test(lambda user: user.is_superuser)


def _portal_for(user):
    return user.is_authenticated and not user.is_superuser and not user.is_staff


def _render_page(request, body, context, portal=None):
    """Render a body template inside the public site or the signed-in portal shell."""
    if portal is None:
        portal = _portal_for(request.user)
    wrapper = 'Clinic/mental_tests/portal_wrap.html' if portal else 'Clinic/mental_tests/public_wrap.html'
    return render(request, wrapper, {**context, 'body': body})


def _issue_form_token(request):
    tokens = request.session.get(FORM_TOKENS_KEY, [])
    token = uuid4().hex
    tokens = (tokens + [token])[-MAX_TOKENS:]
    request.session[FORM_TOKENS_KEY] = tokens
    return token


def _consume_form_token(request, token):
    tokens = request.session.get(FORM_TOKENS_KEY, [])
    if token and token in tokens:
        tokens.remove(token)
        request.session[FORM_TOKENS_KEY] = tokens
        return True
    return False


def _render_take(request, test, questions, *, token='', selected=None, errors=None, preview=False):
    selected = selected or {}
    rows = [
        {**question, 'chosen': {str(value) for value in selected.get(str(question['id']), [])}}
        for question in questions
    ]
    return _render_page(request, 'Clinic/mental_tests/take_body.html', {
        'test': test,
        'questions': rows,
        'token': token,
        'selected': selected or {},
        'errors': errors or [],
        'preview': preview,
        'portal_active': 'mental_tests',
        'is_guest': not request.user.is_authenticated,
    }, portal=True if preview else _portal_for(request.user))


# ---------------------------------------------------------------- client side

def mental_tests_list(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    if _portal_for(request.user):
        return _render_page(request, 'Clinic/mental_tests/client_list_body.html', {
            'cards': client_test_cards(request.user),
            'progress': progress_summary(request.user),
            'portal_active': 'mental_tests',
        }, portal=True)
    tests = [test_summary(test) for test in available_tests()]
    return _render_page(request, 'Clinic/mental_tests/list_body.html', {
        'tests': tests,
        'portal_active': 'mental_tests',
    })


def take_mental_test(request, test_id):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    test = get_object_or_404(MentalHealthTest, pk=test_id)
    version = latest_version(test) if test.status == 'published' else None
    if version is None:
        raise Http404('This test is not available.')
    if not request.user.is_authenticated and not test.allow_guests:
        messages.info(request, 'Please log in to take this assessment.')
        return redirect(f"{reverse('login')}?next={request.path}")
    questions = version.snapshot.get('questions', [])

    if request.method == 'POST':
        if not _consume_form_token(request, request.POST.get('form_token', '')):
            # Re-submission (double click or refresh) of a form that was already used.
            messages.error(request, 'This assessment was already submitted or the form expired. Please start again.')
            return redirect('take_mental_test', test_id=test.id)
        submitted = {str(question['id']): request.POST.getlist(f"q{question['id']}") for question in questions}
        errors, selections, total = score_submission(version.snapshot, submitted)
        if errors:
            messages.error(request, 'Please answer every required question before submitting.')
            selected = {key: set(value) for key, value in submitted.items()}
            return _render_take(request, test, questions, token=_issue_form_token(request), selected=selected,
                                errors=[str(item) for item in errors])
        band = interpret(version.scoring_configuration, total)
        attempt = save_attempt(version, test, request.user, selections, total, band)
        if not request.user.is_authenticated:
            kept = request.session.get(GUEST_ATTEMPTS_KEY, [])
            request.session[GUEST_ATTEMPTS_KEY] = (kept + [attempt.id])[-MAX_TOKENS:]
        return redirect('mental_test_result', attempt_id=attempt.id)

    return _render_take(request, test, questions, token=_issue_form_token(request))


def mental_test_result(request, attempt_id):
    attempt = get_object_or_404(TestAttempt.objects.select_related('test_version'), pk=attempt_id)
    is_owner = attempt.user_id is not None and request.user.is_authenticated and attempt.user_id == request.user.id
    is_guest_session = attempt.user_id is None and attempt.id in request.session.get(GUEST_ATTEMPTS_KEY, [])
    if not (is_owner or is_guest_session):
        raise Http404('Result not found.')
    return _render_page(request, 'Clinic/mental_tests/result_body.html', {
        'attempt': attempt,
        'answers': attempt.answers.all(),
        'is_guest': attempt.user_id is None,
        'disclaimer': DISCLAIMER,
        'emergency_note': EMERGENCY_NOTE,
        'portal_active': 'my_test_results',
    })


@login_required
def my_test_results(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    attempts = TestAttempt.objects.filter(user=request.user).order_by('-completed_at', '-id')
    return _render_page(request, 'Clinic/mental_tests/my_results_body.html', {
        'attempts': attempts,
        'progress': progress_summary(request.user),
        'portal_active': 'my_test_results',
    }, portal=True)


# ---------------------------------------------------------------- administrator side

@admin_required
def admin_mental_tests(request):
    if request.method == 'POST':
        test = get_object_or_404(MentalHealthTest, pk=request.POST.get('test_id'))
        action = request.POST.get('action')
        if action == 'publish':
            ok, errors = publish_test(test)
            if ok:
                messages.success(request, f'"{test.title}" is published and visible to clients.')
            else:
                for error in errors:
                    messages.error(request, error)
        elif action == 'unpublish':
            test.status = 'unpublished'
            test.save(update_fields=['status', 'updated_at'])
            messages.success(request, f'"{test.title}" is hidden from clients. Past results are kept.')
        elif action == 'delete':
            if test.attempts.exists():
                messages.error(request, 'This test has saved client results, so it cannot be deleted. Unpublish it to hide it instead.')
            else:
                title = test.title
                test.delete()
                messages.success(request, f'"{title}" was deleted.')
        return redirect('admin_mental_tests')
    tests = MentalHealthTest.objects.annotate(
        question_total=Count('questions', distinct=True),
        attempt_total=Count('attempts', distinct=True),
    ).order_by('-updated_at', 'id')
    return _render_page(request, 'Clinic/mental_tests/admin_list_body.html', {
        'tests': tests,
        'portal_active': 'mental_tests_admin',
    }, portal=True)


@admin_required
def admin_mental_test_form(request, test_id=None):
    test = get_object_or_404(MentalHealthTest, pk=test_id) if test_id else None
    form = MentalHealthTestForm(request.POST or None, instance=test)
    if request.method == 'POST' and form.is_valid():
        test = form.save(commit=False)
        if test.pk is None:
            test.created_by = request.user
        test.save()
        if request.POST.get('action') == 'publish':
            ok, errors = publish_test(test)
            if not ok:
                for error in errors:
                    messages.error(request, error)
                messages.info(request, 'Your changes were saved as a draft.')
                return redirect('admin_mental_test_edit', test_id=test.id)
            messages.success(request, f'"{test.title}" is published.')
            return redirect('admin_mental_tests')
        messages.success(request, 'Draft saved. It is not visible to clients yet.')
        return redirect('admin_mental_test_questions', test_id=test.id)
    return _render_page(request, 'Clinic/mental_tests/admin_form_body.html', {
        'form': form,
        'test': test,
        'portal_active': 'mental_tests_admin',
    }, portal=True)


@admin_required
def admin_mental_test_questions(request, test_id):
    test = get_object_or_404(MentalHealthTest, pk=test_id)
    editing_id = request.POST.get('question_id') or request.GET.get('edit')
    editing = get_object_or_404(TestQuestion, pk=editing_id, test=test) if editing_id else None

    if request.method == 'POST' and request.POST.get('action') in ('delete_question', 'move_up', 'move_down'):
        question = get_object_or_404(TestQuestion, pk=request.POST.get('question_id'), test=test)
        ordered = list(test.questions.order_by('question_order', 'id'))
        index = ordered.index(question)
        action = request.POST['action']
        if action == 'delete_question':
            question.delete()
            messages.success(request, 'Question deleted.')
            ordered = [item for item in ordered if item.id != question.id]
        else:
            target = index - 1 if action == 'move_up' else index + 1
            if 0 <= target < len(ordered):
                ordered[index], ordered[target] = ordered[target], ordered[index]
        for position, item in enumerate(ordered, start=1):
            if item.question_order != position:
                item.question_order = position
                item.save(update_fields=['question_order'])
        return redirect('admin_mental_test_questions', test_id=test.id)

    form = TestQuestionForm(request.POST or None, instance=editing)
    if request.method == 'POST' and form.is_valid():
        question = form.save(commit=False)
        question.test = test
        if editing is None:
            question.question_order = test.questions.count() + 1
        question.save()
        question.options.all().delete()
        for position, (text, score) in enumerate(form.cleaned_data['options_text'], start=1):
            TestAnswerOption.objects.create(question=question, option_text=text, score_value=score, option_order=position)
        messages.success(request, 'Question saved.' if editing else 'Question added.')
        return redirect('admin_mental_test_questions', test_id=test.id)

    return _render_page(request, 'Clinic/mental_tests/admin_questions_body.html', {
        'test': test,
        'questions': test.questions.prefetch_related('options').order_by('question_order', 'id'),
        'form': form,
        'editing': editing,
        'portal_active': 'mental_tests_admin',
    }, portal=True)


@admin_required
def admin_mental_test_preview(request, test_id):
    test = get_object_or_404(MentalHealthTest, pk=test_id)
    questions = draft_snapshot(test)['questions']
    return _render_take(request, test, questions, preview=True)


@admin_required
def admin_mental_test_results(request):
    attempts = TestAttempt.objects.select_related('user', 'test_version').order_by('-completed_at', '-id')
    test_id = request.GET.get('test', '')
    if test_id.isdigit():
        attempts = attempts.filter(test_id=int(test_id))
    query = request.GET.get('q', '').strip()
    if query:
        attempts = attempts.filter(
            Q(user__username__icontains=query) | Q(user__first_name__icontains=query)
            | Q(user__last_name__icontains=query) | Q(test_title__icontains=query)
        )
    stats = {
        'total': attempts.count(),
        'this_week': attempts.filter(completed_at__gte=timezone.now() - timedelta(days=7)).count(),
        'clients': attempts.exclude(user__isnull=True).values('user').distinct().count(),
        'guests': attempts.filter(user__isnull=True).count(),
    }
    return _render_page(request, 'Clinic/mental_tests/admin_results_body.html', {
        'attempts': attempts[:300],
        'stats': stats,
        'query': query,
        'tests': MentalHealthTest.objects.order_by('title'),
        'selected_test': test_id,
        'portal_active': 'mental_tests_results',
    }, portal=True)
