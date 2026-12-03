"""Mental health test engine: snapshots, publishing rules, scoring and interpretation.

Clients only ever see a TestVersion snapshot, so editing a draft never changes what
clients see until the test is published again, and old results keep their original
questions, options and scoring bands.
"""
from django.db import transaction
from django.utils import timezone

from .models import MentalHealthTest, TestAnswer, TestAnswerOption, TestAttempt, TestQuestion, TestVersion

PUBLISHABLE_TYPES = {'single', 'multiple', 'rating', 'yes_no'}
DISCLAIMER = (
    'This assessment is a screening and self-reflection tool. It does not replace '
    'professional mental health evaluation or diagnosis.'
)
EMERGENCY_NOTE = 'If you are in danger or thinking about harming yourself, contact emergency services now (Rwanda: 112).'


def draft_snapshot(test):
    """Build the client-facing structure from the editable draft tables."""
    questions = []
    for question in test.questions.prefetch_related('options').all():
        questions.append({
            'id': question.id,
            'text': question.question_text,
            'type': question.question_type,
            'required': question.is_required,
            'options': [
                {'id': option.id, 'text': option.option_text, 'score': option.score_value}
                for option in question.options.all()
            ],
        })
    return {'questions': questions}


def publish_errors(test):
    """Return a list of problems that stop a test from being published. Empty means publishable."""
    errors = []
    if not test.title.strip():
        errors.append('Add a test title.')
    if not test.description.strip():
        errors.append('Add a test description.')
    if not test.instructions.strip():
        errors.append('Add instructions for clients.')
    if not test.estimated_minutes or test.estimated_minutes < 1:
        errors.append('Set an estimated completion time.')
    questions = list(test.questions.prefetch_related('options').all())
    if not questions:
        errors.append('Add at least one question before publishing.')
    for index, question in enumerate(questions, start=1):
        label = f'Question {index}'
        if not question.question_text.strip():
            errors.append(f'{label} needs question text.')
        if question.question_type not in PUBLISHABLE_TYPES:
            errors.append(f'{label} has an unknown question type.')
        options = list(question.options.all())
        if question.question_type == 'yes_no':
            if len(options) != 2:
                errors.append(f'{label} (Yes / No) needs exactly two options.')
        elif len(options) < 2:
            errors.append(f'{label} needs at least two answer options.')
        if any(not option.option_text.strip() for option in options):
            errors.append(f'{label} has an empty answer option.')
    return errors


def latest_version(test):
    return test.versions.order_by('-version_number').first()


@transaction.atomic
def publish_test(test):
    """Snapshot the draft into a new version and mark the test as published. Returns (ok, errors)."""
    errors = publish_errors(test)
    if errors:
        return False, errors
    previous = latest_version(test)
    number = (previous.version_number + 1) if previous else 1
    TestVersion.objects.create(
        test=test,
        version_number=number,
        scoring_configuration=test.scoring_configuration or {},
        snapshot=draft_snapshot(test),
        published_at=timezone.now(),
    )
    test.status = 'published'
    test.save(update_fields=['status', 'updated_at'])
    return True, []


def available_tests():
    """Tests clients may open right now: published and with at least one version."""
    return (
        MentalHealthTest.objects.filter(status='published', versions__isnull=False)
        .distinct()
        .order_by('title', 'id')
    )


def test_summary(test):
    """Template-friendly dict for cards: latest version, question count and display fields."""
    version = latest_version(test)
    snapshot = version.snapshot if version else {'questions': []}
    return {
        'test': test,
        'version': version,
        'question_count': len(snapshot.get('questions', [])),
    }


def parse_bands(text):
    """Parse 'min-max | Label | guidance | next steps' lines. Returns a dict for scoring_configuration.

    Raises ValueError with a readable message when a line is malformed.
    """
    bands = []
    for line_number, raw in enumerate((text or '').splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split('|', 3)]
        if len(parts) < 2:
            raise ValueError(f'Line {line_number}: use "min-max | Label | guidance | next steps".')
        range_text = parts[0].replace('–', '-')
        if '-' not in range_text:
            raise ValueError(f'Line {line_number}: the score range must look like 0-4.')
        low_text, high_text = [item.strip() for item in range_text.split('-', 1)]
        try:
            low, high = int(low_text), int(high_text)
        except ValueError:
            raise ValueError(f'Line {line_number}: the score range must use whole numbers.')
        if low > high:
            raise ValueError(f'Line {line_number}: the lower score is higher than the upper score.')
        bands.append({
            'min': low,
            'max': high,
            'label': parts[1],
            'guidance': parts[2] if len(parts) > 2 else '',
            'next_steps': parts[3] if len(parts) > 3 else '',
        })
    bands.sort(key=lambda band: band['min'])
    for previous, current in zip(bands, bands[1:]):
        if current['min'] <= previous['max']:
            raise ValueError(f'Score ranges {previous["min"]}-{previous["max"]} and {current["min"]}-{current["max"]} overlap.')
    return {'bands': bands}


def bands_text(configuration):
    lines = []
    for band in (configuration or {}).get('bands', []):
        pieces = [f"{band['min']}-{band['max']}", band['label'], band.get('guidance', ''), band.get('next_steps', '')]
        lines.append(' | '.join(pieces).rstrip(' |'))
    return '\n'.join(lines)


def interpret(configuration, total):
    for band in (configuration or {}).get('bands', []):
        if band['min'] <= total <= band['max']:
            return band
    return None


def score_submission(snapshot, submitted):
    """Validate and score a submission.

    submitted maps str(question id) -> list of str(option id). Returns (errors, selections, total)
    where selections is a list of (question_dict, option_dict) pairs in question order.
    """
    errors = []
    selections = []
    total = 0
    for question in snapshot.get('questions', []):
        key = str(question['id'])
        chosen_ids = {str(value) for value in submitted.get(key, [])}
        options = {str(option['id']): option for option in question['options']}
        chosen = [options[option_id] for option_id in options if option_id in chosen_ids]
        if question['required'] and not chosen:
            errors.append(question['text'])
            continue
        if question['type'] != 'multiple' and len(chosen) > 1:
            errors.append(question['text'])
            continue
        for option in chosen:
            selections.append((question, option))
            total += option['score']
    return errors, selections, total


@transaction.atomic
def save_attempt(version, test, user, selections, total, band):
    attempt = TestAttempt.objects.create(
        user=user if user and user.is_authenticated else None,
        test=test,
        test_version=version,
        test_title=version.test.title,
        total_score=total,
        interpretation=band['label'] if band else 'No interpretation bands are configured for this test.',
        guidance=band.get('guidance', '') if band else '',
        next_steps=band.get('next_steps', '') if band else '',
        completion_status='completed',
        completed_at=timezone.now(),
    )
    # Keep live links only where the draft row still exists; the snapshot text is always stored.
    question_ids = {question['id'] for question, _ in selections}
    option_ids = {option['id'] for _, option in selections}
    live_questions = set(TestQuestion.objects.filter(id__in=question_ids).values_list('id', flat=True))
    live_options = set(TestAnswerOption.objects.filter(id__in=option_ids).values_list('id', flat=True))
    TestAnswer.objects.bulk_create([
        TestAnswer(
            attempt=attempt,
            question_id=question['id'] if question['id'] in live_questions else None,
            selected_option_id=option['id'] if option['id'] in live_options else None,
            question_text=question['text'],
            option_text=option['text'],
            score_value=option['score'],
        )
        for question, option in selections
    ])
    return attempt


def progress_summary(user):
    """Latest result and previous result for each test the signed-in client has completed."""
    if not user.is_authenticated:
        return []
    grouped = {}
    for attempt in TestAttempt.objects.filter(user=user).order_by('completed_at', 'id'):
        grouped.setdefault(attempt.test_title, []).append(attempt)
    rows = []
    for title, attempts in grouped.items():
        latest = attempts[-1]
        previous = attempts[-2] if len(attempts) > 1 else None
        rows.append({
            'title': title,
            'latest': latest,
            'previous': previous,
            'count': len(attempts),
            'change': (latest.total_score - previous.total_score) if previous else None,
        })
    rows.sort(key=lambda row: row['latest'].completed_at, reverse=True)
    return rows


def client_test_cards(user):
    """Each available test with this client's latest completed attempt and how many times they completed it."""
    latest = {}
    counts = {}
    for attempt in TestAttempt.objects.filter(user=user, test__isnull=False).order_by('completed_at', 'id'):
        latest[attempt.test_id] = attempt
        counts[attempt.test_id] = counts.get(attempt.test_id, 0) + 1
    cards = []
    for test in available_tests():
        cards.append({
            **test_summary(test),
            'last': latest.get(test.id),
            'count': counts.get(test.id, 0),
        })
    return cards
