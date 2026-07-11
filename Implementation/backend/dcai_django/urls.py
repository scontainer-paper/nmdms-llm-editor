from __future__ import annotations

from django.urls import path

from api import views


def api_paths(prefix: str):
    return [
        path(f"{prefix}excel/extract", views.extract_excel),
        path(f"{prefix}intentions/check", views.check_intentions),
        path(f"{prefix}ai/plan", views.plan_from_excel),
        path(f"{prefix}ai/plan/jobs", views.create_plan_job),
        path(f"{prefix}ai/plan/jobs/<str:job_id>", views.get_plan_job),
        path(f"{prefix}dev/mock-plan", views.mock_plan),
        path(f"{prefix}operations/replay", views.replay_schema_operations),
        path(f"{prefix}schema/export/json-schema", views.export_schema_as_json_schema),
    ]


urlpatterns = [
    path("health", views.health),
    path("api/health", views.health),
    path("demo/editor/api/health", views.health),
    *api_paths("api/"),
    *api_paths("demo/editor/api/"),
]
