import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('Clinic', '0026_chat_preferences_and_message_images'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='assignment',
            name='total_marks',
            field=models.PositiveSmallIntegerField(default=100),
        ),
        migrations.AddField(
            model_name='assignment',
            name='obtained_marks',
            field=models.PositiveSmallIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='assignment',
            name='grade_feedback',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='assignment',
            name='graded_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='assignment',
            name='graded_by',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='graded_assignments',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name='websitesettings',
            name='grade_a_min',
            field=models.PositiveSmallIntegerField(default=90, validators=[django.core.validators.MaxValueValidator(100)]),
        ),
        migrations.AddField(
            model_name='websitesettings',
            name='grade_b_min',
            field=models.PositiveSmallIntegerField(default=80, validators=[django.core.validators.MaxValueValidator(100)]),
        ),
        migrations.AddField(
            model_name='websitesettings',
            name='grade_c_min',
            field=models.PositiveSmallIntegerField(default=70, validators=[django.core.validators.MaxValueValidator(100)]),
        ),
        migrations.AddField(
            model_name='websitesettings',
            name='grade_d_min',
            field=models.PositiveSmallIntegerField(default=60, validators=[django.core.validators.MaxValueValidator(100)]),
        ),
    ]
