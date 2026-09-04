# Hand-adjusted for safe data migration.
#
# Order matters here: the old single-value `designation` CharField has to
# stay in place long enough for `copy_designation_to_m2m` to read it and
# create the equivalent Designation row + link, and only THEN gets dropped.
# Doing it in the naively auto-generated order (RemoveField before the data
# copy) would silently lose every existing user's designation.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def copy_designation_to_m2m(apps, schema_editor):
    User = apps.get_model('accounts', 'User')
    Designation = apps.get_model('accounts', 'Designation')

    for user in User.objects.exclude(designation__isnull=True).exclude(designation=""):
        designation, _ = Designation.objects.get_or_create(code=user.designation)
        user.designations.add(designation)


def noop_reverse(apps, schema_editor):
    """Not reversible: multiple designations can't be collapsed back into a
    single CharField without picking one arbitrarily. If you need to roll
    back, restore from a backup taken before this migration ran."""
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0011_alter_team_department'),
    ]

    operations = [
        migrations.CreateModel(
            name='Designation',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('code', models.CharField(choices=[('MANAGER', 'Manager'), ('HR', 'HR'), ('TECHNICAL_LEAD', 'Technical Lead'), ('TEAM_LEAD_DEVELOPER', 'Team Lead (Developer)'), ('SOFTWARE_DEVELOPER', 'Software Developer'), ('TESTING_LEAD', 'Testing Lead'), ('TESTING', 'Testing'), ('DIGITAL_MARKETING_LEAD', 'Digital Marketing Lead'), ('DIGITAL_MARKETING_EXECUTIVE', 'Digital Marketing Executive'), ('TRAINER', 'Trainer'), ('BDE', 'Business Development Executive'), ('UI/UX_DESIGNER', 'UI/UX Designer'), ('INTERN', 'Intern'), ('FOUNDER_TECHNICAL_MENTOR', 'Founder & Technical Mentor')], max_length=30, unique=True)),
            ],
            options={
                'ordering': ['code'],
            },
        ),
        migrations.AddField(
            model_name='user',
            name='designations',
            field=models.ManyToManyField(blank=True, help_text='A user can hold more than one designation (e.g. Technical Lead + Team Lead (Developer)).', related_name='users', to='accounts.designation'),
        ),
        migrations.AddField(
            model_name='user',
            name='reports_to',
            field=models.ForeignKey(blank=True, help_text="The Reporting person this user reports to. Selected at registration time; drives the 'My Team' roster for that Reporting person, in addition to the existing department/team-based scoping.", null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='direct_reports', to=settings.AUTH_USER_MODEL),
        ),
        migrations.RunPython(copy_designation_to_m2m, noop_reverse),
        migrations.RemoveField(
            model_name='user',
            name='designation',
        ),
    ]
