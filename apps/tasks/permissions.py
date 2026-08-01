"""
Task-management RBAC helpers.

These compose the existing rules in `apps.accounts.permissions` (the single
source of truth for who can see/assign what) rather than redefining them, so
comments, attachments, and notifications all stay consistent with the roles
already enforced on the Task itself:

    ADMIN (is_superuser)                       -> full access to every task
    REPORTING_PERSON, designation=MANAGER      -> full access to every task
    REPORTING_PERSON, designation=HR           -> every task, VIEW ONLY (no
                                                   comments/attachments/edits)
    REPORTING_PERSON, dept-scoped designations -> full access within their
                                                   department (Technical/
                                                   Testing/Digital Marketing Lead)
    REPORTING_PERSON, designation=TEAM_LEAD_DEVELOPER -> full access, own team
    EMPLOYEE / INTERN                          -> own tasks only; may update
                                                   status/progress and post
                                                   comments/attachments on
                                                   their own tasks, but cannot
                                                   change priority, due date,
                                                   or reassign
"""
from apps.accounts.models import Designation, Role
from apps.accounts.permissions import (
    DESIGNATION_DEPARTMENT_MAP,
    get_visible_tasks_queryset,
    has_full_access,
    is_employee_tier,
)
from .models import TaskStatus


def can_view_task(user, task):
    """Whether `user` may see this task at all (list or detail)."""
    if has_full_access(user):
        return True
    return get_visible_tasks_queryset(user, type(task)).filter(pk=task.pk).exists()


def can_edit_task_fields(user, task):
    """Full field edits: priority, due date, description, reassignment.
    Deliberately excludes HR (view-only) and the Employee/Intern tier
    (who only ever touch status, progress, comments, attachments)."""
    if user.is_superuser:
        return True

    if user.role == Role.REPORTING_PERSON:
        if user.designation == Designation.HR:
            return False
        if user.designation == Designation.MANAGER:
            return True
        department = DESIGNATION_DEPARTMENT_MAP.get(user.designation)
        if department:
            return bool(task.team) and task.team.department == department
        if user.designation == Designation.TEAM_LEAD_DEVELOPER:
            return task.team_id == user.team_id and user.team_id is not None

    return False


def can_update_status_progress(user, task):
    """Status + progress updates:
    - Employee/Intern: own tasks only
    - HR: own tasks only
    - Others with edit permission: as per RBAC

    A Cancelled task (Team Lead rejected the cross-team assignment) is
    frozen for the assignee/HR self-service path — they can no longer touch
    status or progress on it. Leads/managers with full edit rights can still
    act on it (e.g. to reassign or clean it up).
    """
    if task.status == TaskStatus.CANCELLED and not can_edit_task_fields(user, task):
        return False

    # Employees and Interns can update only their own tasks
    if is_employee_tier(user):
        return task.assigned_to_id == user.id
    
    # HR can update only their own tasks
    if (
        user.role == Role.REPORTING_PERSON
        and user.designation == Designation.HR
    ):
        return task.assigned_to_id == user.id
    
    return can_edit_task_fields(user, task)


def can_comment_or_attach(user, task):
    """Comments and attachments: same population as status/progress updates
    — the assignee, or anyone with full edit rights on the task. HR remains
    read-only, consistent with the rest of the RBAC model."""
    return can_update_status_progress(user, task)


def can_delete_attachment(user, attachment):
    """The person who uploaded it, or anyone with full edit rights on the
    parent task (so a lead/manager can clean up a mistaken upload)."""
    task = attachment.task
    if attachment.uploaded_by_id == user.id:
        return True
    return can_edit_task_fields(user, task)