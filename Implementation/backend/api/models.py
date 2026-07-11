from __future__ import annotations

from pathlib import Path

from django.db import models
from django.utils import timezone
from django.utils.text import get_valid_filename


def plan_upload_path(_instance: "PlanUploadHistory", filename: str) -> str:
    safe_name = get_valid_filename(Path(filename or "workbook.xlsx").name)
    timestamp = timezone.now().strftime("%Y%m%d_%H%M%S_%f")
    return f"plan_uploads/{timezone.now():%Y/%m/%d}/{timestamp}_{safe_name}"


class PlanUploadHistory(models.Model):
    accessed_at = models.DateTimeField(auto_now_add=True)
    client_ip = models.CharField(max_length=64)
    api_path = models.CharField(max_length=255)
    original_filename = models.CharField(max_length=255)
    workbook = models.FileField(upload_to=plan_upload_path)
    job_id = models.CharField(max_length=64, blank=True, db_index=True)

    class Meta:
        ordering = ["-accessed_at"]
        verbose_name = "Plan upload history"
        verbose_name_plural = "Plan upload histories"

    def __str__(self) -> str:
        return f"{self.accessed_at:%Y-%m-%d %H:%M:%S} {self.client_ip} {self.original_filename}"
