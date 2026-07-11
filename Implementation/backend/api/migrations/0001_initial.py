from __future__ import annotations

import api.models
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="PlanUploadHistory",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("accessed_at", models.DateTimeField(auto_now_add=True)),
                ("client_ip", models.CharField(max_length=64)),
                ("api_path", models.CharField(max_length=255)),
                ("original_filename", models.CharField(max_length=255)),
                ("workbook", models.FileField(upload_to=api.models.plan_upload_path)),
                ("job_id", models.CharField(blank=True, db_index=True, max_length=64)),
            ],
            options={
                "verbose_name": "Plan upload history",
                "verbose_name_plural": "Plan upload histories",
                "ordering": ["-accessed_at"],
            },
        ),
    ]
