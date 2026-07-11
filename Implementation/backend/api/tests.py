from __future__ import annotations

import json
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from jsonschema.exceptions import SchemaError

from app.request_limiter import IP_RATE_LIMIT_MESSAGE, RequestLimitError

from .models import PlanUploadHistory


class UploadPersistenceLimitTest(TestCase):
    def test_plan_request_does_not_save_temp_file_when_limited(self) -> None:
        with (
            patch("api.views.acquire_llm_request", side_effect=RequestLimitError(IP_RATE_LIMIT_MESSAGE)),
            patch("api.views._save_upload") as save_upload,
        ):
            response = self.client.post(
                "/demo/editor/api/ai/plan",
                {"file": self._upload()},
                HTTP_X_FORWARDED_FOR="203.0.113.10",
            )

        self.assertEqual(response.status_code, 429)
        save_upload.assert_not_called()

    def test_plan_job_request_does_not_persist_history_when_limited(self) -> None:
        with (
            patch("api.views.acquire_llm_request", side_effect=RequestLimitError(IP_RATE_LIMIT_MESSAGE)),
            patch("api.views._create_plan_upload_history") as create_history,
        ):
            response = self.client.post(
                "/demo/editor/api/ai/plan/jobs",
                {"file": self._upload()},
                HTTP_X_FORWARDED_FOR="203.0.113.11",
            )

        self.assertEqual(response.status_code, 429)
        create_history.assert_not_called()
        self.assertEqual(PlanUploadHistory.objects.count(), 0)

    @staticmethod
    def _upload() -> SimpleUploadedFile:
        return SimpleUploadedFile(
            "limited.xlsx",
            b"placeholder",
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )


class JsonSchemaExportTest(TestCase):
    def test_export_converts_editor_properties_to_standard_json_schema(self) -> None:
        response = self.client.post(
            "/demo/editor/api/schema/export/json-schema",
            data=json.dumps(
                {
                    "template": {
                        "name": "Example schema",
                        "description": "A test schema",
                        "fields": [
                            {
                                "id": "phase",
                                "name": "Phase",
                                "type": "Str",
                                "properties": {"required": True, "multiplicity": True, "choice": ["FCC", "BCC"]},
                            },
                            {
                                "id": "measurement",
                                "name": "Measurement",
                                "type": "Ctn",
                                "properties": {"mutex": True},
                                "children": [
                                    {"id": "action", "name": "Action", "type": "Str"},
                                    {"id": "value", "name": "Value", "type": "Num", "properties": {"unit": "K"}},
                                ],
                            },
                            {"id": "image", "name": "Micrograph", "type": "Image"},
                        ],
                    }
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200, response.content)
        schema = response.json()
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(schema["type"], "object")
        self.assertEqual(schema["required"], ["Phase"])
        self.assertEqual(schema["properties"]["Phase"], {"type": "array", "items": {"type": "string", "enum": ["FCC", "BCC"]}})
        self.assertEqual(schema["properties"]["Measurement"]["oneOf"], [{"required": ["Action"]}, {"required": ["Value"]}])
        self.assertEqual(schema["properties"]["Measurement"]["properties"]["Value"]["description"], "Unit: K")
        self.assertEqual(schema["properties"]["Micrograph"]["format"], "uri-reference")

    @patch("app.json_schema_export.Draft202012Validator.check_schema")
    def test_export_rejects_document_that_fails_draft_2020_12_validation(self, check_schema) -> None:
        check_schema.side_effect = SchemaError("invalid generated schema")

        response = self.client.post(
            "/demo/editor/api/schema/export/json-schema",
            data=json.dumps({"template": {"fields": [{"id": "a", "name": "Value", "type": "Num"}]}}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("not valid Draft 2020-12", response.json()["detail"])

    def test_export_rejects_duplicate_sibling_names(self) -> None:
        response = self.client.post(
            "/api/schema/export/json-schema",
            data=json.dumps(
                {
                    "template": {
                        "fields": [
                            {"id": "a", "name": "Value", "type": "Num"},
                            {"id": "b", "name": "Value", "type": "Str"},
                        ]
                    }
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("unique names", response.json()["detail"])
