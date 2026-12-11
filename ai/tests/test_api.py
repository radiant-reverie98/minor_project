import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
import api

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(api.app)
        self.payload = {"session_id": "123", "question": "Hello", "chat_history": []}
        self.headers = {"X-AI-Service-Token": "test-service-token"}

    def test_backend_token_required(self):
        with patch.dict(os.environ, {"AI_SERVICE_TOKEN": "test-service-token"}):
            self.assertEqual(self.client.post("/chat", json=self.payload).status_code, 403)
            self.assertEqual(self.client.post("/chat", json=self.payload, headers={"X-AI-Service-Token": "wrong"}).status_code, 403)
            with patch.object(api, "respond", return_value={"intent": "conversation", "answer": "Hello!", "faculty_matches": []}):
                response = self.client.post("/chat", json=self.payload, headers=self.headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"session_id": "123", "intent": "conversation", "answer": "Hello!", "faculty_matches": []})

    def test_directory_identity_survives_api_serialization(self):
        response_data = {"intent":"faculty_info", "answer":"Dr. Test Rao is listed as the TPO.",
                         "faculty_matches":[], "directory_person":{"name":"Dr. Test Rao","role":"tpo",
                         "office":"Administrative Block, Room 112","ambiguous":False}}
        with patch.dict(os.environ, {"AI_SERVICE_TOKEN":"test-service-token"}), patch.object(api,"respond",return_value=response_data):
            response = self.client.post("/chat",json=self.payload,headers=self.headers)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()["directory_person"],response_data["directory_person"])

    def test_provider_errors_are_generic(self):
        with patch.dict(os.environ, {"AI_SERVICE_TOKEN": "test-service-token"}), patch.object(api, "respond", side_effect=RuntimeError("private-provider-error-secret")):
            response = self.client.post("/chat", json=self.payload, headers=self.headers)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private-provider-error-secret", response.text)

    def test_invalid_input_not_echoed(self):
        with patch.dict(os.environ, {"AI_SERVICE_TOKEN": "test-service-token"}):
            response = self.client.post("/chat", json={**self.payload, "chat_history": [{"role": "system", "content": "secret-text"}]}, headers=self.headers)
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("secret-text", response.text)

    def test_direct_access_denied_by_default_remote(self):
        with patch.dict(os.environ, {"AI_SERVICE_TOKEN": ""}):
            self.assertEqual(self.client.post("/chat", json=self.payload).status_code, 403)

if __name__ == "__main__":
    unittest.main()
