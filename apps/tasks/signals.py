"""
Turns every TaskActivity into one or more TaskNotification rows, so
notifications never have to be created by hand at each call site (views,
API viewsets, admin) — log the activity once and the notification follows
automatically. This is the single place that decides *who* gets notified
for each kind of event.
"""
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import TaskActivity, TaskNotification

# Status changes: the people managing the task should hear about it.
STATUS_VERBS = {"PENDING", "IN_PROGRESS", "BLOCKED", "COMPLETED"}

# Changes to the task itself: the assignee should hear about it.
ASSIGNEE_NOTIFY_VERBS = {"CREATED", "REASSIGNED", "PRIORITY_CHANGED", "DUE_DATE_CHANGED"}

# Collaborative events: everyone with a stake in the task should hear about it.
PARTICIPANT_VERBS = {"COMMENTED", "ATTACHMENT_ADDED", "ATTACHMENT_REMOVED", "PROGRESS_UPDATED"}


from django.contrib.auth import get_user_model

User = get_user_model()

def _recipients_for(activity):
    task = activity.task
    recipients = set()

    if activity.verb in STATUS_VERBS:
        recipients.update(filter(None, [task.created_by, task.reporting_to]))

    elif activity.verb in ASSIGNEE_NOTIFY_VERBS:
        recipients.update(filter(None, [task.assigned_to]))

    elif activity.verb in PARTICIPANT_VERBS:
        recipients.update(filter(None, [
            task.assigned_to,
            task.created_by,
            task.reporting_to,
        ]))

    # Notify all Admins
    recipients.update(User.objects.filter(is_superuser=True))

    # Notify all Overall Leads / Managers
    recipients.update(
        User.objects.filter(designation="MANAGER", is_active=True)
    )

    # Don't notify the person who performed the action
    recipients.discard(activity.actor)

    return recipients


@receiver(post_save, sender=TaskActivity)
def create_notifications_for_activity(sender, instance, created, **kwargs):
    if not created:
        return

    recipients = _recipients_for(instance)
    if not recipients:
        return

    message = instance.description()
    TaskNotification.objects.bulk_create([
        TaskNotification(
            recipient=recipient,
            task=instance.task,
            actor=instance.actor,
            verb=instance.verb,
            message=message,
        )
        for recipient in recipients
    ])
