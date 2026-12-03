"""Seed the four standard screening tests as published, with their published scoring rules.

The Burnout Self-Assessment is not seeded: no validated item set or score ranges are
included here, so administrators create it themselves. Existing rows are never overwritten.
"""
from django.db import migrations
from django.utils import timezone

FREQ_LABELS = {'phq9': 'Every 2 weeks', 'gad7': 'Every 2 weeks', 'k10': 'Every 30 days', 'pss10': 'Every 30 days'}

FREQUENCY_OPTIONS = [
    ('Not at all', 0), ('Several days', 1), ('More than half the days', 2), ('Nearly every day', 3),
]
K10_OPTIONS = [
    ('All of the time', 5), ('Most of the time', 4), ('Some of the time', 3), ('A little of the time', 2), ('None of the time', 1),
]
PSS_OPTIONS = [('Never', 0), ('Almost never', 1), ('Sometimes', 2), ('Fairly often', 3), ('Very often', 4)]
PSS_REVERSED_OPTIONS = [('Never', 4), ('Almost never', 3), ('Sometimes', 2), ('Fairly often', 1), ('Very often', 0)]

TESTS = [
    {
        'title': 'Patient Health Questionnaire-9 (PHQ-9)',
        'category': 'phq9',
        'description': 'A 9-question instrument for screening, monitoring and measuring the severity of depression symptoms.',
        'instructions': 'Over the last 2 weeks, how often have you been bothered by any of the following problems? Choose the answer that fits you best for each question.',
        'minutes': 3,
        'allow_guests': True,
        'bands': [
            (0, 4, 'Minimal', 'Your answers suggest few or no depressive symptoms.', 'Keep up your healthy routines and check in with yourself regularly.'),
            (5, 9, 'Mild', 'Some depressive symptoms may be present.', 'Consider talking with someone you trust, or with a clinician, about how you have been feeling.'),
            (10, 14, 'Moderate', 'Moderate depressive symptoms may be present.', 'Consider booking a session with a clinician for a professional evaluation.'),
            (15, 19, 'Moderately severe', 'Several depressive symptoms may be present.', 'Please book a session with a clinician soon for a professional evaluation.'),
            (20, 27, 'Severe', 'Many depressive symptoms may be present.', 'Please contact a clinician as soon as possible. If you feel unsafe, contact emergency services now.'),
        ],
        'questions': [
            'Little interest or pleasure in doing things',
            'Feeling down, depressed, or hopeless',
            'Trouble falling or staying asleep, or sleeping too much',
            'Feeling tired or having little energy',
            'Poor appetite or overeating',
            'Feeling bad about yourself, or that you are a failure or have let yourself or your family down',
            'Trouble concentrating on things, such as reading or watching television',
            'Moving or speaking so slowly that other people could have noticed, or being so fidgety or restless that you have been moving around a lot more than usual',
            'Thoughts that you would be better off dead, or of hurting yourself',
        ],
        'options': [FREQUENCY_OPTIONS] * 9,
    },
    {
        'title': 'Generalized Anxiety Disorder (GAD-7)',
        'category': 'gad7',
        'description': 'A 7-question screening tool for identifying probable cases of generalized anxiety and measuring anxiety symptom severity.',
        'instructions': 'Over the last 2 weeks, how often have you been bothered by the following problems? Choose the answer that fits you best for each question.',
        'minutes': 3,
        'allow_guests': True,
        'bands': [
            (0, 4, 'Minimal', 'Your answers suggest minimal anxiety symptoms.', 'Keep up your healthy routines and check in with yourself regularly.'),
            (5, 9, 'Mild', 'Some anxiety symptoms may be present.', 'Consider talking with someone you trust, or with a clinician, about how you have been feeling.'),
            (10, 14, 'Moderate', 'Moderate anxiety symptoms may be present.', 'Consider booking a session with a clinician for a professional evaluation.'),
            (15, 21, 'Severe', 'Severe anxiety symptoms may be present.', 'Please contact a clinician as soon as possible for a professional evaluation.'),
        ],
        'questions': [
            'Feeling nervous, anxious, or on edge',
            'Not being able to stop or control worrying',
            'Worrying too much about different things',
            'Trouble relaxing',
            'Being so restless that it is hard to sit still',
            'Becoming easily annoyed or irritable',
            'Feeling afraid, as if something awful might happen',
        ],
        'options': [FREQUENCY_OPTIONS] * 7,
    },
    {
        'title': 'Kessler Psychological Distress Scale (K-10)',
        'category': 'k10',
        'description': 'A 10-question measure of psychological distress based on questions about anxiety and depressive symptoms.',
        'instructions': 'In the past 4 weeks, about how often did you feel the following way? Choose the answer that fits you best for each question.',
        'minutes': 3,
        'allow_guests': True,
        'bands': [
            (10, 15, 'Likely well', 'Your answers suggest a low level of psychological distress.', 'Keep up your healthy routines and check in with yourself regularly.'),
            (16, 21, 'Likely mild', 'Your answers suggest mild psychological distress.', 'Consider talking with someone you trust, or with a clinician, about how you have been feeling.'),
            (22, 29, 'Likely moderate', 'Your answers suggest moderate psychological distress.', 'Consider booking a session with a clinician for a professional evaluation.'),
            (30, 50, 'Likely severe', 'Your answers suggest severe psychological distress.', 'Please contact a clinician as soon as possible. If you feel unsafe, contact emergency services now.'),
        ],
        'questions': [
            'Tired out for no good reason',
            'Nervous',
            'So nervous that nothing could calm you down',
            'Hopeless',
            'Restless or fidgety',
            'So restless you could not sit still',
            'Depressed',
            'That everything was an effort',
            'So sad that nothing could cheer you up',
            'Worthless',
        ],
        'options': [K10_OPTIONS] * 10,
    },
    {
        'title': 'Perceived Stress Scale (PSS-10)',
        'category': 'pss10',
        'description': 'A 10-item scale that measures how situations in your life have been appraised as stressful over the last month.',
        'instructions': 'In the last month, how often have you felt or thought the following way? Choose the answer that fits you best for each question.',
        'minutes': 5,
        'allow_guests': True,
        'bands': [
            (0, 13, 'Low perceived stress', 'Your answers suggest a low level of perceived stress.', 'Keep up the routines that help you feel balanced.'),
            (14, 26, 'Moderate perceived stress', 'Your answers suggest a moderate level of perceived stress.', 'Consider rest, support from people you trust, and talking with a clinician if stress keeps building.'),
            (27, 40, 'High perceived stress', 'Your answers suggest a high level of perceived stress.', 'Consider booking a session with a clinician to talk through what is making things hard.'),
        ],
        'questions': [
            ('Been upset because of something that happened unexpectedly', PSS_OPTIONS),
            ('Felt that you were unable to control the important things in your life', PSS_OPTIONS),
            ('Felt nervous and stressed', PSS_OPTIONS),
            ('Felt confident about your ability to handle your personal problems', PSS_REVERSED_OPTIONS),
            ('Felt that things were going your way', PSS_REVERSED_OPTIONS),
            ('Found that you could not cope with all the things that you had to do', PSS_OPTIONS),
            ('Been able to control irritations in your life', PSS_REVERSED_OPTIONS),
            ('Felt that you were on top of things', PSS_REVERSED_OPTIONS),
            ('Been angered because of things that happened that were outside of your control', PSS_OPTIONS),
            ('Felt difficulties were piling up so high that you could not overcome them', PSS_OPTIONS),
        ],
        'options': None,
    },
]


def seed_tests(apps, schema_editor):
    MentalHealthTest = apps.get_model('Clinic', 'MentalHealthTest')
    TestQuestion = apps.get_model('Clinic', 'TestQuestion')
    TestAnswerOption = apps.get_model('Clinic', 'TestAnswerOption')
    TestVersion = apps.get_model('Clinic', 'TestVersion')

    for spec in TESTS:
        if MentalHealthTest.objects.filter(title=spec['title']).exists():
            continue
        bands = [
            {'min': low, 'max': high, 'label': label, 'guidance': guidance, 'next_steps': next_steps}
            for low, high, label, guidance, next_steps in spec['bands']
        ]
        test = MentalHealthTest.objects.create(
            title=spec['title'],
            category=spec['category'],
            description=spec['description'],
            instructions=spec['instructions'],
            status='published',
            estimated_minutes=spec['minutes'],
            frequency=FREQ_LABELS[spec['category']],
            scoring_configuration={'bands': bands},
            allow_guests=spec['allow_guests'],
        )
        for position, item in enumerate(spec['questions'], start=1):
            if isinstance(item, tuple):
                text, options = item
            else:
                text, options = item, spec['options'][position - 1]
            question = TestQuestion.objects.create(
                test=test, question_text=text, question_type='single', question_order=position, is_required=True,
            )
            for option_position, (option_text, score) in enumerate(options, start=1):
                TestAnswerOption.objects.create(
                    question=question, option_text=option_text, score_value=score, option_order=option_position,
                )
        snapshot = {'questions': []}
        for question in TestQuestion.objects.filter(test=test).order_by('question_order', 'id'):
            snapshot['questions'].append({
                'id': question.id,
                'text': question.question_text,
                'type': question.question_type,
                'required': question.is_required,
                'options': [
                    {'id': option.id, 'text': option.option_text, 'score': option.score_value}
                    for option in TestAnswerOption.objects.filter(question=question).order_by('option_order', 'id')
                ],
            })
        TestVersion.objects.create(
            test=test,
            version_number=1,
            scoring_configuration={'bands': bands},
            snapshot=snapshot,
            published_at=timezone.now(),
        )


def unseed_tests(apps, schema_editor):
    MentalHealthTest = apps.get_model('Clinic', 'MentalHealthTest')
    MentalHealthTest.objects.filter(title__in=[spec['title'] for spec in TESTS], attempts__isnull=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0051_mental_health_tests'),
    ]

    operations = [
        migrations.RunPython(seed_tests, unseed_tests),
    ]
