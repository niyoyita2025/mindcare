"""Views for the MindCare AI Assistant chat (client) and its review page (administrator)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import ai_assistant as ai
from .mental_tests import available_tests, interpret, latest_version, save_attempt, score_submission, test_summary
from .models import AIConversation, AIMessage, MentalHealthTest, WellnessAuditLog
from .smart_wellness import audit, summary_text
from .views import non_client_redirect
from .views_mental_tests import admin_required

FLOW_KEY = 'ai_assistant_flow'
CONVERSATION_KEY = 'ai_assistant_conversation_id'
LAST_ATTEMPT_KEY = 'ai_assistant_last_attempt_id'


def _render(request, body, context):
    return render(request, 'Clinic/ai_assistant/portal_wrap.html', {**context, 'body': body})


def _conversation(request):
    conversation = None
    conversation_id = request.session.get(CONVERSATION_KEY)
    if conversation_id:
        conversation = AIConversation.objects.filter(pk=conversation_id, user=request.user).first()
    if conversation is None:
        conversation = AIConversation.objects.create(user=request.user, conversation_type='assistant')
        request.session[CONVERSATION_KEY] = conversation.id
        AIMessage.objects.create(conversation=conversation, sender='assistant', message=ai.WELCOME)
    return conversation


def _say(conversation, text, sender='assistant'):
    AIMessage.objects.create(conversation=conversation, sender=sender, message=text)


def _flow(request):
    """The client's in-progress assessment, or None. Answers stay here until the client submits."""
    flow = request.session.get(FLOW_KEY)
    if not flow:
        return None, None, None
    test = MentalHealthTest.objects.filter(pk=flow['test_id']).first()
    version = latest_version(test) if test else None
    if test is None or version is None or version.id != flow['version_id'] or test.status != 'published':
        request.session.pop(FLOW_KEY, None)
        return None, None, None
    return flow, test, version


def _ask(conversation, flow, snapshot):
    questions = snapshot.get('questions', [])
    question = ai.current_question(flow, snapshot)
    if question is None:
        _say(conversation, 'You have reached the end of the questions. Press Submit to save your result.')
        return
    _say(conversation, f'Question {flow["index"] + 1} of {len(questions)}: {question["text"]}'
                       + (' (required)' if question['required'] else ' (optional)'))


def _quick_replies(request, flow, test, snapshot):
    """Buttons for the current state. Typed text is never turned into answers; these buttons are the only way to answer."""
    if flow is None:
        replies = [{'label': f'Start: {item["test"].title}', 'action': 'start', 'value': item['test'].id}
                   for item in (test_summary(t) for t in available_tests())]
        replies.append({'label': 'Summarise my wellness', 'action': 'wellness'})
        last = request.session.get(LAST_ATTEMPT_KEY)
        if last:
            replies.append({'label': 'View my last result', 'url': reverse('mental_test_result', args=[last])})
        return replies
    question = ai.current_question(flow, snapshot)
    replies = []
    if question is not None:
        selected = ai.selected_ids(flow, question)
        for option in question['options']:
            if question['type'] == 'multiple':
                mark = '✓ ' if str(option['id']) in selected else ''
                replies.append({'label': f'{mark}{option["text"]}', 'action': 'toggle', 'value': option['id']})
            else:
                replies.append({'label': option['text'], 'action': 'answer', 'value': option['id']})
        if question['type'] == 'multiple' or not question['required']:
            replies.append({'label': 'Next', 'action': 'next'})
        replies.append({'label': 'Explain this question', 'action': 'explain'})
    if flow['index'] > 0:
        replies.append({'label': 'Previous question', 'action': 'back'})
    if question is None or ai.is_complete(flow, snapshot):
        replies.append({'label': 'Submit my answers', 'action': 'submit'})
    replies.append({'label': 'Stop without saving', 'action': 'cancel'})
    return replies


@login_required
def assistant_page(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    conversation = _conversation(request)
    flow, test, version = _flow(request)
    snapshot = version.snapshot if version else {'questions': []}
    return _render(request, 'Clinic/ai_assistant/chat_body.html', {
        'conversation': conversation,
        'chat_messages': conversation.messages.all(),
        'replies': _quick_replies(request, flow, test, snapshot),
        'flow': flow,
        'test': test,
        'disclaimer': ai.DISCLAIMER,
        'emergency_note': ai.EMERGENCY_NOTE,
        'portal_active': 'ai_assistant',
    })


@login_required
@require_POST
def assistant_action(request):
    role_redirect = non_client_redirect(request.user)
    if role_redirect:
        return role_redirect
    conversation = _conversation(request)
    typed = (request.POST.get('message') or '').strip()
    action = request.POST.get('action', '')
    label = (request.POST.get('label') or '').strip()
    flow, test, version = _flow(request)
    snapshot = version.snapshot if version else {'questions': []}

    if typed:
        _say(conversation, typed, sender='client')
        if ai.is_crisis_text(typed):
            _say(conversation, ai.CRISIS_REPLY)
            audit(request.user, request.user, 'crisis_flag', 'Assistant conversation flagged for human review')
            return redirect('ai_assistant')
        if flow:
            _say(conversation, 'I can only record answers from the buttons, so I have not saved what you typed. Please choose one of the choices below.')
        elif any(word in typed.lower() for word in ('test', 'assess', 'questionnaire', 'start')):
            _say(conversation, 'These are the assessments you can start. Choose one below.')
        else:
            _say(conversation, 'I can help you start an assessment, explain a question, or summarise your wellness. Please use the buttons below.')
        return redirect('ai_assistant')

    if label:
        _say(conversation, label, sender='client')

    if action == 'start':
        test_obj = get_object_or_404(MentalHealthTest, pk=request.POST.get('value'))
        version_obj = latest_version(test_obj) if test_obj.status == 'published' else None
        if version_obj is None:
            raise Http404('This assessment is not available.')
        new = ai.new_flow(test_obj, version_obj)
        request.session[FLOW_KEY] = new
        _say(conversation, f'Starting {test_obj.title}. It has {len(version_obj.snapshot.get("questions", []))} questions and takes about '
                           f'{test_obj.estimated_minutes} minutes. {test_obj.instructions} Only you can choose your answers.')
        _ask(conversation, new, version_obj.snapshot)
        return redirect('ai_assistant')

    if action == 'wellness':
        _say(conversation, summary_text(request.user) + ' These readings describe body signals only and do not diagnose any condition.')
        return redirect('ai_assistant')

    if action == 'cancel':
        request.session.pop(FLOW_KEY, None)
        _say(conversation, 'Stopped. Nothing from that assessment was saved.')
        return redirect('ai_assistant')

    if flow is None:
        messages.info(request, 'Please start an assessment first.')
        return redirect('ai_assistant')

    if action == 'submit':
        if not ai.is_complete(flow, snapshot):
            position = ai.first_unanswered_required(flow, snapshot)
            flow['index'] = position
            request.session[FLOW_KEY] = flow
            _say(conversation, 'Some required questions still need an answer. I have returned you to the first one.')
            _ask(conversation, flow, snapshot)
            return redirect('ai_assistant')
        submitted = ai.submitted_answers(flow)
        errors, selections, total = score_submission(snapshot, submitted)
        if errors:
            _say(conversation, 'Some answers are not valid. Please review the highlighted questions.')
            return redirect('ai_assistant')
        band = interpret(version.scoring_configuration, total)
        attempt = save_attempt(version, test, request.user, selections, total, band)
        request.session.pop(FLOW_KEY, None)
        request.session[LAST_ATTEMPT_KEY] = attempt.id
        audit(request.user, request.user, 'assistant_assessment_completed', test.title)
        if ai.safety_item_positive(selections):
            _say(conversation, ai.SAFETY_ITEM_REPLY)
            audit(request.user, request.user, 'crisis_flag', 'Safety-related item answered above zero')
        _say(conversation, ai.build_summary(test, total, band))
        return redirect('ai_assistant')

    if action in ('answer', 'toggle', 'next', 'back', 'explain'):
        previous_index = flow['index']
        flow, notice = ai.step(flow, snapshot, action, request.POST.get('value'))
        request.session[FLOW_KEY] = flow
        if notice:
            _say(conversation, notice)
        if flow['index'] != previous_index:
            _ask(conversation, flow, snapshot)
        return redirect('ai_assistant')

    _say(conversation, 'I did not understand that. Please use one of the buttons.')
    return redirect('ai_assistant')


@admin_required
def admin_ai_assistant(request):
    flags = WellnessAuditLog.objects.filter(action='crisis_flag').select_related('subject').order_by('-created_at')[:200]
    audit(request.user, None, 'viewed_ai_assistant_review')
    return _render(request, 'Clinic/ai_assistant/admin_body.html', {
        'conversation_total': AIConversation.objects.count(),
        'message_total': AIMessage.objects.count(),
        'flags': flags,
        'portal_active': 'ai_assistant_admin',
    })
