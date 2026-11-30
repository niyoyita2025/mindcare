from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('Clinic', '0017_websitesettings_homepage_clinicians_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='clinicform',
            name='allow_multiple_responses',
            field=models.BooleanField(default=True, help_text='Allow a client to submit more than one response for this form.'),
        ),
        migrations.AddField(
            model_name='clinicform',
            name='category',
            field=models.CharField(choices=[('intake', 'Intake'), ('assessment', 'Assessment'), ('support', 'Support'), ('wellness', 'Wellness')], default='wellness', max_length=20),
        ),
    ]
