import hashlib

from django.db import migrations


LEGACY_USER_AGENT = 'Existing session from before session history was enabled'


def migrate_legacy_tokens(apps, schema_editor):
    database = schema_editor.connection.alias
    legacy_tokens = apps.get_model('authtoken', 'Token').objects.using(database)
    user_sessions = apps.get_model('budgetbuddy', 'UserSession').objects.using(database)
    login_history = apps.get_model('budgetbuddy', 'LoginHistory').objects.using(database)

    for token in legacy_tokens.all().iterator():
        token_hash = hashlib.sha256(token.key.encode()).hexdigest()
        user_sessions.create(
            user_id=token.user_id,
            token_hash=token_hash,
            created_at=token.created,
            last_used_at=None,
            user_agent=LEGACY_USER_AGENT,
        )
        login_history.create(
            user_id=token.user_id,
            created_at=token.created,
            user_agent=LEGACY_USER_AGENT,
        )

    legacy_tokens.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('authtoken', '0001_initial'),
        ('budgetbuddy', '0013_loginhistory_usersession'),
    ]

    operations = [
        migrations.RunPython(migrate_legacy_tokens, migrations.RunPython.noop),
    ]
