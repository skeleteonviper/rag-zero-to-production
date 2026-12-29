"""Tests for lesson 1. They need no model, no internet and no API key.

Run with: py -3.12 -m unittest discover -s lessons/01_tiny_rag
"""

import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from tiny_rag import (
    DEFAULT_MODEL_NAME,
    DEFAULT_MODEL_URL,
    HANDBOOK,
    NOT_FOUND,
    Chunk,
    answer,
    ask_model,
    build_prompt,
    load_chunks,
    read_model_settings,
    search,
)


class RagStepsTest(unittest.TestCase):
    """Check splitting, searching and the message we send to the model."""

    def setUp(self):
        self.chunks = load_chunks(HANDBOOK)

    def test_each_section_becomes_one_chunk(self):
        # Our own small documents, so that the test still works when the handbook grows.
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "a.md").write_text(
                "# Title\n\n## Café\nFree.\n\n## Dogs\nOn Fridays.\n", encoding="utf-8"
            )
            Path(folder, "b.md").write_text("# Title\n\n## Bikes\nIn the yard.\n")
            chunks = load_chunks(Path(folder))
        self.assertEqual(
            [(chunk.source, chunk.text) for chunk in chunks],
            [
                ("a.md > Café", "Café\nFree."),
                ("a.md > Dogs", "Dogs\nOn Fridays."),
                ("b.md > Bikes", "Bikes\nIn the yard."),
            ],
        )

    def test_search_puts_the_right_section_first(self):
        expected = {
            "How many days of annual leave do I get?": "leave.md > Annual leave",
            "What should I do about a stolen laptop?": "security.md > Lost devices",
            "How long must passwords be?": "security.md > Passwords",
        }
        for question, source in expected.items():
            with self.subTest(question):
                self.assertEqual(search(question, self.chunks)[0][1].source, source)

    def test_prompt_contains_question_and_numbered_sources(self):
        prompt = build_prompt(
            "How long?", [Chunk("a.md > Tea", "Tea\nFree."), Chunk("b.md > Dogs", "Dogs")]
        )
        self.assertIn("[1] a.md > Tea", prompt)
        self.assertIn("Free.", prompt)
        self.assertIn("[2] b.md > Dogs", prompt)
        self.assertIn("How long?", prompt)

    def test_model_is_not_called_when_nothing_is_found(self):
        def model(prompt):
            self.fail("the model should not be called")

        self.assertEqual(answer("zebra?", self.chunks, model), (NOT_FOUND, []))


class ModelSettingsTest(unittest.TestCase):
    """Check that people can choose a model safely."""

    def test_local_model_is_the_default(self):
        settings = read_model_settings({})
        self.assertEqual((settings.url, settings.name), (DEFAULT_MODEL_URL, DEFAULT_MODEL_NAME))
        self.assertEqual(settings.api_key, "")

    def test_another_local_model_needs_only_its_name(self):
        self.assertEqual(read_model_settings({"MODEL_NAME": "other"}).name, "other")

    def test_hosted_model_gets_no_extra_options(self):
        settings = read_model_settings(
            {"MODEL_URL": "https://models.example/v1/", "MODEL_NAME": "big", "MODEL_API_KEY": "k"}
        )
        self.assertEqual(settings.url, "https://models.example/v1")
        self.assertEqual(settings.extra, {})

    def test_incomplete_or_unsafe_settings_are_refused(self):
        refused = {
            "no model name": {"MODEL_URL": "https://models.example/v1"},
            "key without address": {"MODEL_API_KEY": "k"},
            "plain http": {"MODEL_URL": "http://models.example/v1", "MODEL_NAME": "big"},
            "not a web address": {"MODEL_URL": "file:///secret", "MODEL_NAME": "big"},
        }
        for reason, env in refused.items():
            with self.subTest(reason), self.assertRaises(SystemExit):
                read_model_settings(env)


class FakeModel(BaseHTTPRequestHandler):
    """A tiny web server that stands in for a model provider."""

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        # Remember the request, so that a test can look at what we sent.
        self.server.received = (self.path, self.headers.get("Authorization"), body)
        self.send_response(self.server.status)
        self.end_headers()
        self.wfile.write(self.server.reply.encode())

    def log_message(self, *args):
        """Stay quiet, so that the test output is easy to read."""


class AskModelTest(unittest.TestCase):
    """Check the real web request, using the fake provider."""

    def ask(self, status=200, reply='{"choices": [{"message": {"content": " 24 days [1] "}}]}'):
        # Port 0 asks the computer for any free port.
        with HTTPServer(("127.0.0.1", 0), FakeModel) as server:
            server.status, server.reply = status, reply
            threading.Thread(target=server.serve_forever, daemon=True).start()
            env = {
                "MODEL_URL": f"http://127.0.0.1:{server.server_port}/v1",
                "MODEL_NAME": "big",
                "MODEL_API_KEY": "secret-key",
            }
            try:
                with patch.dict("os.environ", env):
                    return ask_model("How many days?"), server.received
            finally:
                server.shutdown()

    def test_request_carries_the_model_the_key_and_the_question(self):
        reply, (path, authorization, body) = self.ask()
        self.assertEqual(reply, "24 days [1]")
        self.assertEqual(path, "/v1/chat/completions")
        self.assertEqual(authorization, "Bearer secret-key")
        self.assertEqual(
            body, {"model": "big", "messages": [{"role": "user", "content": "How many days?"}]}
        )

    def test_wrong_key_gives_a_clear_message_without_the_key(self):
        with self.assertRaises(SystemExit) as caught:
            self.ask(status=401, reply='{"error": "bad key secret-key"}')
        self.assertIn("401", str(caught.exception))
        self.assertNotIn("secret-key", str(caught.exception))

    def test_unreadable_replies_give_a_clear_message(self):
        for reply in ("not json", "{}", "[]", '{"choices": [{"message": {"content": null}}]}'):
            with self.subTest(reply), self.assertRaises(SystemExit) as caught:
                self.ask(reply=reply)
            self.assertIn("could not read", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
