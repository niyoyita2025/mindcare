from django.db import migrations


def repair_announcement_publication_date(apps, schema_editor):
    announcement_model = apps.get_model('Clinic', 'Announcement')
    table_name = announcement_model._meta.db_table
    database_alias = schema_editor.connection.alias

    with schema_editor.connection.cursor() as cursor:
        column_names = {
            column.name
            for column in schema_editor.connection.introspection.get_table_description(cursor, table_name)
        }

    if 'published_at' not in column_names:
        schema_editor.add_field(
            announcement_model,
            announcement_model._meta.get_field('published_at'),
        )

    manager = announcement_model.objects.using(database_alias)
    for announcement in manager.filter(
        is_active=True,
        published_at__isnull=True,
    ).only('id', 'created_at').iterator():
        manager.filter(pk=announcement.pk).update(published_at=announcement.created_at)


class Migration(migrations.Migration):
    dependencies = [
        ('Clinic', '0005_resources_twofactor'),
    ]

    operations = [
        migrations.RunPython(repair_announcement_publication_date, migrations.RunPython.noop),
    ]
