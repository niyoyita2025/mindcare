"""Give every new client the assignments that were shared with all clients (hidden or open as the admin left them)."""
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone


def copy_shared_assignments_to(user):
    from .models import Assignment
    seen = set()
    for source in Assignment.objects.filter(shared_with_all=True).order_by('-created_at'):
        key = (source.created_by_id, source.title, source.due_date, source.start_date)
        if key in seen:
            continue
        seen.add(key)
        if source.due_datetime() < timezone.now() and not source.allow_late_submissions:
            continue
        copy = Assignment(
            client=user, created_by=source.created_by, title=source.title, description=source.description,
            instructions=source.instructions, start_date=source.start_date, start_time=source.start_time,
            due_date=source.due_date, due_time=source.due_time, duration_minutes=source.duration_minutes,
            allow_late_submissions=source.allow_late_submissions, priority=source.priority,
            is_published=source.is_published, shared_with_all=True, questions=source.questions,
            total_marks=source.total_marks,
        )
        if source.document:
            try:
                with source.document.open('rb') as handle:
                    copy.document.save(source.document.name.rsplit('/', 1)[-1], ContentFile(handle.read()), save=False)
            except Exception:
                pass
        copy.save()


@receiver(post_save, sender=get_user_model())
def give_new_client_shared_assignments(sender, instance, created, **kwargs):
    if not created or instance.is_staff or instance.is_superuser:
        return

    def run():
        try:
            copy_shared_assignments_to(instance)
        except Exception:
            pass

    transaction.on_commit(run)
