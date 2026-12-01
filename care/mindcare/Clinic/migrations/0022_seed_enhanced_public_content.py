from django.db import migrations


def seed_enhanced_public_content(apps, schema_editor):
    section_model = apps.get_model('Clinic', 'PublicPageSection')
    item_model = apps.get_model('Clinic', 'PublicPageItem')

    section_updates = {
        'hero': {
            'heading': 'Be Seen. Be Heard. Be You.',
            'description': 'No More Hiding. Just Healing.',
            'eyebrow': 'Integrated mental health care',
            'primary_button_text': 'Book a Session',
            'primary_button_url': '/register/',
            'secondary_button_text': 'Start a Free Self-Check',
            'secondary_button_url': '/login/',
            'trust_point_one': 'Confidential care',
            'trust_point_two': 'Tele-therapy access',
            'trust_point_three': 'Clinician-led support',
            'is_published': True,
        },
        'care': {
            'heading': 'Services and specialties',
            'description': 'Tele-therapy, psychoeducation, support groups, and workplace wellness services managed by the clinic team.',
            'is_published': True,
        },
        'wellbeing': {
            'heading': 'Mental Health Assessment Center',
            'description': 'Screening tools can help you and your clinician understand symptoms and plan next steps. Results are supportive information, not a diagnosis.',
            'is_published': True,
        },
        'clinicians': {
            'heading': 'Meet your clinician',
            'description': 'Professional, ethical, and compassionate care with attention to confidentiality, accessibility, and client well-being.',
            'is_published': True,
        },
        'resources': {
            'heading': 'Latest mental health articles and resources',
            'description': 'Psychoeducation, coping tools, worksheets, and learning materials published by the clinic.',
            'is_published': True,
        },
    }
    for key, values in section_updates.items():
        section_model.objects.update_or_create(
            key=key,
            defaults={
                'heading': values.pop('heading'),
                'description': values.pop('description', ''),
                **values,
            },
        )

    service_section = section_model.objects.get(key='care')
    services = [
        ('Individual Tele-Therapy', 'Video and audio consultations', 'One-to-one online therapy sessions for adults seeking confidential support.', 'Video, audio', '/register/'),
        ('Trauma and PTSD Recovery', 'Trauma-informed therapy', 'Support for trauma symptoms, safety, grounding, and paced recovery work.', 'Video, audio', '/register/'),
        ('Anxiety and Depression Support', 'Evidence-based care', 'Structured support for worry, low mood, motivation, sleep, and daily functioning.', 'Video, audio', '/register/'),
        ('Stress and Burnout Management', 'Coping and recovery planning', 'Tools for overload, work stress, study pressure, and sustainable routines.', 'Video, audio', '/register/'),
        ('Tele-CBT and Trauma-Focused Therapy', 'Structured treatment', 'Collaborative online therapy using CBT and trauma-focused approaches where appropriate.', 'Video', '/register/'),
        ('Virtual Support Groups and Psychoeducation', 'Group learning', 'Clinician-guided groups and learning sessions for shared skills and support.', 'Group sessions', '/register/'),
        ('Corporate Wellness and EAPs', 'Workplace care', 'Employee assistance, psychoeducation, and workplace mental-health support.', 'Corporate', '/register/'),
        ('Asynchronous Text and Voice Support', 'Supervised support', 'Text or voice support where clinically appropriate and professionally supervised.', 'Text, voice', '/register/'),
    ]
    for order, (title, subtitle, description, category, url) in enumerate(services):
        item_model.objects.update_or_create(
            section=service_section,
            title=title,
            defaults={
                'subtitle': subtitle,
                'description': description,
                'category': category,
                'button_text': 'Book this service',
                'url': url,
                'display_order': order,
                'is_published': True,
            },
        )

    assessment_section = section_model.objects.get(key='wellbeing')
    assessments = [
        ('PHQ-9', 'Depression Screening', 'Includes item 9 safety awareness. If responses indicate self-harm thoughts, seek immediate support and contact emergency services if danger is present.'),
        ('GAD-7', 'Anxiety Screening', 'A brief anxiety symptom screening tool to support discussion with a clinician.'),
        ('PCL-5', 'PTSD Symptom Screening', 'A PTSD symptom checklist that should be used with appropriate wording, scoring, and permissions.'),
        ('PSS-10', 'Perceived Stress Scale', 'A stress screening tool focused on perceived stress and coping.'),
        ('MBI', 'Burnout Assessment', 'A burnout-focused assessment to support workplace and personal recovery planning.'),
        ('OCI-R', 'Obsessive-Compulsive Symptom Screening', 'A screening tool for obsessive-compulsive symptoms and related concerns.'),
    ]
    for order, (title, subtitle, body) in enumerate(assessments):
        item_model.objects.update_or_create(
            section=assessment_section,
            title=title,
            defaults={
                'subtitle': subtitle,
                'description': subtitle,
                'body': body,
                'button_text': 'Start self-check',
                'url': '/login/',
                'display_order': order,
                'is_published': True,
            },
        )

    resource_section = section_model.objects.get(key='resources')
    resources = [
        ('Grounding skills for stressful moments', 'Grounding and breathing exercises', 'A quick guide to orienting, breathing, and calming the body during overwhelm.'),
        ('Understanding trauma responses', 'Psychoeducation', 'Learn how trauma can affect the body, mood, sleep, and relationships.'),
        ('Building a care routine', 'Wellness planning', 'Small steps for sleep, movement, connection, and follow-through between sessions.'),
    ]
    for order, (title, category, description) in enumerate(resources):
        item_model.objects.update_or_create(
            section=resource_section,
            title=title,
            defaults={
                'category': category,
                'description': description,
                'body': description,
                'button_text': 'Read resource',
                'display_order': order,
                'is_published': True,
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0021_unpublish_steps_without_images'),
    ]

    operations = [
        migrations.RunPython(seed_enhanced_public_content, migrations.RunPython.noop),
    ]
