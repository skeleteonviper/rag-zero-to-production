"""Run with: py -3.12 -m unittest discover -s lessons/01_tiny_rag"""

import unittest

from tiny_rag import HANDBOOK, NOT_FOUND, answer, build_prompt, load_chunks, search


class TinyRagTest(unittest.TestCase):
    def setUp(self):
        self.chunks = load_chunks(HANDBOOK)

    def test_each_section_becomes_one_chunk(self):
        self.assertEqual(len(self.chunks), 9)
        self.assertIn("leave.md > Annual leave", [chunk.source for chunk in self.chunks])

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
        prompt = build_prompt("How long?", self.chunks[:2])
        self.assertIn("[1] expenses.md", prompt)
        self.assertIn("[2] expenses.md", prompt)
        self.assertIn("How long?", prompt)

    def test_model_is_not_called_when_nothing_is_found(self):
        def model(prompt):
            self.fail("the model should not be called")

        self.assertEqual(answer("zebra?", self.chunks, model), (NOT_FOUND, []))


if __name__ == "__main__":
    unittest.main()
