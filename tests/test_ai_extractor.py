import json
import os
import unittest
from unittest.mock import patch

from room_booking.ai_extractor import ConversationExtractor


class ConversationExtractorTests(unittest.TestCase):
    def test_missing_gemini_key_keeps_local_parser_enabled(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            extractor = ConversationExtractor()
            self.assertEqual(extractor.provider, "none")
            self.assertFalse(extractor.enabled)
            self.assertIsNone(extractor.extract("book a room", {}, []))

    def test_gemini_provider_uses_interactions_api_and_parses_json_without_network(self) -> None:
        response_json = json.dumps({"intent": "booking", "end_time": "10:23"})
        with patch.dict(
            os.environ,
            {"GEMINI_API_KEY": "unit-test-key", "GEMINI_MODEL": "gemini-test-model"},
            clear=True,
        ):
            extractor = ConversationExtractor()
            with patch("google.genai.Client") as client_class:
                client = client_class.return_value
                client.interactions.create.return_value.output_text = response_json
                result = extractor.extract(
                    "10:23",
                    state={"dialogue_status": "awaiting_end_time", "start_time": "09:07"},
                    history=[{"role": "assistant", "content": "What end time?"}],
                )

        self.assertEqual(extractor.provider, "gemini")
        self.assertEqual(result["end_time"], "10:23")
        client_class.assert_called_once_with(api_key="unit-test-key")
        call = client.interactions.create.call_args.kwargs
        self.assertEqual(call["model"], "gemini-test-model")
        self.assertIn("awaiting_end_time", call["input"])
        self.assertTrue(call["system_instruction"])
        self.assertEqual(call["response_format"]["mime_type"], "application/json")
        self.assertIn("office_city", call["response_format"]["schema"]["required"])
        self.assertFalse(call["store"])

    def test_gemini_error_is_actionable_and_redacts_api_key(self) -> None:
        class FakeAPIError(Exception):
            code = 403
            message = "API key unit-test-key is not authorized"

        with patch.dict(
            os.environ,
            {"GEMINI_API_KEY": "unit-test-key"},
            clear=True,
        ):
            extractor = ConversationExtractor()
            with patch("google.genai.Client") as client_class:
                client = client_class.return_value
                client.interactions.create.side_effect = FakeAPIError()
                result = extractor.extract("book a room", {}, [])

        self.assertIsNone(result)
        self.assertIn("HTTP 403", extractor.last_error)
        self.assertIn("not authorized", extractor.last_error)
        self.assertNotIn("unit-test-key", extractor.last_error)


if __name__ == "__main__":
    unittest.main()