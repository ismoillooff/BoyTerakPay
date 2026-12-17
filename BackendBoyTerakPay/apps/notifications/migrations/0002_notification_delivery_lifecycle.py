from django.db import migrations, models
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [("notifications", "0001_initial")]

    operations = [
        migrations.AlterField(
            model_name="notification",
            name="telegram_status",
            field=models.CharField(
                choices=[
                    ("PENDING", "Navbatda"),
                    ("PROCESSING", "Yuborilmoqda"),
                    ("SENT", "Yuborildi"),
                    ("FAILED", "Yuborilmadi"),
                    ("RETRYING", "Qayta urinish kutilmoqda"),
                    ("DEAD", "Qayta urinishlar tugadi"),
                    ("SKIPPED", "O'tkazib yuborildi"),
                ],
                db_index=True,
                default="PENDING",
                max_length=12,
            ),
        ),
        migrations.AddField(model_name="notification", name="telegram_attempt_count", field=models.PositiveSmallIntegerField(default=0)),
        migrations.AddField(model_name="notification", name="telegram_available_at", field=models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
        migrations.AddField(model_name="notification", name="telegram_processing_started_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="notification", name="telegram_last_attempt_at", field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name="notification", name="telegram_message_id", field=models.BigIntegerField(blank=True, null=True)),
        migrations.AddIndex(
            model_name="notification",
            index=models.Index(fields=["telegram_status", "telegram_available_at"], name="notificatio_telegra_2add42_idx"),
        ),
    ]
