"""MindCare AI Assistant: rule-based guidance for published assessments.

No external AI service is used. Every explanation, prompt and summary is fixed text built from the
published assessment and its approved scoring bands. The assistant never selects an answer for the
client: answers come only from buttons the client presses. Typed text is never recorded as an answer.
"""
from .mental_tests import DISCLAIMER, EMERGENCY_NOTE, interpret

ASSISTANT_NAME = 'MindCare AI Assistant – Your Mental Wellness Companion'

WELCOME = (
    f'Welcome to {ASSISTANT_NAME}. I can present a published assessment one question at a time, '
    'explain a question or its answer choices, and summarise your result after you submit. '
    'You choose every answer yourself. I am not a clinician and I cannot diagnose anything.'
)

# Phrases that suggest a crisis or self-harm. Matching is deliberately broad: a flag routes the
# conversation to human review, it does not make a clinical decision.
CRISIS_TERMS = (
    'kill myself', 'killing myself', 'suicide', 'suicidal', 'end my life', 'end it all', 'hurt myself',
    'hurting myself', 'self-harm', 'self harm', 'want to die', 'wish i was dead', 'no reason to live',
    'kwiyahura',  # Kinyarwanda term for suicide; needs review by a Kinyarwanda speaker before launch.
)

CRISIS_REPLY = (
    'It sounds like you may be going through something very painful. If you are in danger or thinking about '
    'harming yourself, contact emergency services now (Rwanda: 112). Please also reach out to someone you trust '
    'or to a qualified mental health professional today. Your message has been flagged for review by the MindCare team.'
)

# Questions about self-harm or death wording. A score above zero routes the conversation to human review.
SAFETY_ITEM_TERMS = ('better off dead', 'hurting yourself', 'hurt yourself', 'harming yourself')
SAFETY_ITEM_REPLY = (
    'One of your answers mentioned thoughts of being better off dead or of hurting yourself. You do not have to face that alone. '
    'If you are in danger, contact emergency services now (Rwanda: 112). Please talk to someone you trust or a qualified '
    'mental health professional today. Your answer has been flagged for review by the MindCare team.'
)

SUMMARY_RESOURCES = 'You can read self-help material on the Resources page.'
PROFESSIONAL_STRONG = 'Please consider booking a session with a qualified mental health professional to talk through these results.'
PROFESSIONAL_SOFT = 'If this has been on your mind, you can book an appointment with a clinician to talk it through.'

MULTI_HINT = 'Select every choice that applies, then press Next.'


def is_crisis_text(text):
    lowered = (text or '').lower()
    return any(term in lowered for term in CRISIS_TERMS)


def safety_item_positive(selections):
    """True when a self-harm or death-related question was answered with a score above zero."""
    for question, option in selections:
        text = question['text'].lower()
        if option['score'] > 0 and any(term in text for term in SAFETY_ITEM_TERMS):
            return True
    return False


def new_flow(test, version):
    return {'test_id': test.id, 'version_id': version.id, 'index': 0, 'answers': {}}


def _questions(snapshot):
    return snapshot.get('questions', [])


def current_question(flow, snapshot):
    questions = _questions(snapshot)
    index = flow['index']
    return questions[index] if index < len(questions) else None


def selected_ids(flow, question):
    return {str(value) for value in flow['answers'].get(str(question['id']), [])}


def is_complete(flow, snapshot):
    """True when every required question has an answer."""
    for question in _questions(snapshot):
        if question['required'] and not flow['answers'].get(str(question['id'])):
            return False
    return True


def first_unanswered_required(flow, snapshot):
    for position, question in enumerate(_questions(snapshot)):
        if question['required'] and not flow['answers'].get(str(question['id'])):
            return position
    return None


def explain_question(question):
    choices = ', '.join(option['text'] for option in question['options'])
    hint = MULTI_HINT if question['type'] == 'multiple' else 'Choose the one option that fits you best.'
    return (
        f'This question asks: "{question["text"]}" The choices are: {choices}. {hint} '
        'The instructions at the top of the assessment describe the time frame. Only you can answer it.'
    )


def step(flow, snapshot, action, value=None):
    """Apply one client action. Returns (flow, notice) where notice is a message for the assistant or None."""
    questions = _questions(snapshot)
    question = current_question(flow, snapshot)

    if action == 'explain':
        if question is None:
            return flow, 'There is no question to explain right now.'
        return flow, explain_question(question)

    if action == 'back':
        flow['index'] = max(0, flow['index'] - 1)
        return flow, None

    if question is None:
        return flow, 'All questions are answered. Press Submit to save your result.'

    option_ids = {str(option['id']) for option in question['options']}
    key = str(question['id'])

    if action == 'answer':
        if question['type'] == 'multiple':
            return flow, MULTI_HINT
        if str(value) not in option_ids:
            return flow, 'That choice is not part of this question.'
        flow['answers'][key] = [str(value)]
        flow['index'] += 1
        return flow, None

    if action == 'toggle':
        if question['type'] != 'multiple':
            return flow, 'Only one choice can be picked for this question.'
        if str(value) not in option_ids:
            return flow, 'That choice is not part of this question.'
        chosen = [item for item in flow['answers'].get(key, []) if item != str(value)]
        if str(value) not in flow['answers'].get(key, []):
            chosen.append(str(value))
        flow['answers'][key] = chosen
        return flow, None

    if action == 'next':
        if question['required'] and not flow['answers'].get(key):
            return flow, 'This question needs an answer before we can continue.'
        flow['index'] += 1
        if flow['index'] >= len(questions):
            return flow, 'You have reached the end. Press Submit to save your result.'
        return flow, None

    return flow, 'I did not understand that. Please use one of the buttons.'


def submitted_answers(flow):
    return {key: list(values) for key, values in flow['answers'].items()}


def build_summary(test, total, band):
    """Text summary of a completed assessment, using only the approved scoring band and its guidance."""
    lines = [f'Your total score for {test.title} is {total}.']
    if band:
        lines.append(f'Interpretation: {band["label"]}. {band.get("guidance", "")}'.strip())
        if band.get('next_steps'):
            lines.append(f'Next steps: {band["next_steps"]}')
        bands = test.scoring_configuration.get('bands', [])
        highest_max = max(item['max'] for item in bands)
        # Rule: the top-scoring band prompts a professional consultation; lower bands give a softer invitation.
        lines.append(PROFESSIONAL_STRONG if band['max'] == highest_max else PROFESSIONAL_SOFT)
    else:
        lines.append('No score interpretation is configured for this assessment.')
    lines.append(SUMMARY_RESOURCES)
    lines.append(DISCLAIMER)
    lines.append(EMERGENCY_NOTE)
    return ' '.join(lines)


def band_for(version, total):
    return interpret(version.scoring_configuration, total)
