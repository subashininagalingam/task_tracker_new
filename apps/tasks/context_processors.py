def unread_task_notifications(request):
    """Makes `unread_task_notification_count` available in every template so
    the sidebar/topbar can show a notification bell + badge without every
    view having to remember to pass it in explicitly."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    return {
        "unread_task_notification_count": user.task_notifications.filter(is_read=False).count(),
    }
