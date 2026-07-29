"""
Turns every TaskActivity into one or more TaskNotification rows, so
notifications never have to be created by hand at each call site (views,
API viewsets, admin) — log the activity once and the notification follows
automatically. This is the single place that decides *who* gets notified
for each kind of event.
"""
import json
import logging

from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.urls import reverse

from pywebpush import WebPushException, webpush

from .models import TaskActivity, TaskNotification

logger = logging.getLogger(__name__)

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

    recipients.update(User.objects.filter(is_superuser=True))
    recipients.update(
        User.objects.filter(designation="MANAGER", is_active=True)
    )
    recipients.discard(activity.actor)

    return recipients


def _send_push_for_new_task(recipient, task, message):
    subscriptions = recipient.push_subscriptions.all()
    if not subscriptions:
        return

    payload = json.dumps({
        "title": "New task assigned",
        "body": message,
        "priority": task.priority,
        "task_id": task.id,
        "url": reverse("task_detail", args=[task.id]),
    })

    for subscription in subscriptions:
        try:
            webpush(
                subscription_info={
                    "endpoint": subscription.endpoint,
                    "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
                },
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": f"mailto:{settings.VAPID_CLAIM_EMAIL}"},
            )
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):
                subscription.delete()
            else:
                logger.warning("Push send failed for %s: %s", recipient, exc)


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

    if instance.verb == "CREATED" and instance.task_id:
        for recipient in recipients:
            _send_push_for_new_task(recipient, instance.task, message)