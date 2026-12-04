import importlib
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ALIASES = {
    "ai-tools": {"upstream_model": "real-model", "reasoning_effort": "low"},
    "ai-override": {"upstream_model": "real-model", "context_length": 262144},
    "ai-nomatch": {"upstream_model": "missing-model"},
    "ai-hidden": {"upstream_model": "real-model", "hidden": True},
}

os.environ["MODEL_ALIASES"] = json.dumps(ALIASES)

import app  # noqa: E402


UPSTREAM_PAYLOAD = {
    "object": "list",
    "data": [
        {
            "id": "real-model",
            "object": "model",
            "created": 1700000000,
            "owned_by": "upstream",
            "max_model_len": 131072,
        },
        {
            "id": "plain-model",
            "object": "model",
            "created": 1700000000,
            "owned_by": "upstream",
        },
    ],
}


def merged_by_id():
    payload = json.loads(json.dumps(UPSTREAM_PAYLOAD))
    merged = app.merge_models_payload(payload)
    return {item["id"]: item for item in merged["data"]}


class MergeModelsTests(unittest.TestCase):
    def test_alias_inherits_context_field_from_upstream(self):
        by_id = merged_by_id()
        self.assertEqual(by_id["ai-tools"]["max_model_len"], 131072)

    def test_explicit_context_length_is_reported(self):
        by_id = merged_by_id()
        entry = by_id["ai-override"]
        self.assertEqual(entry["context_length"], 262144)
        self.assertNotIn("max_model_len", entry)

    def test_unmatched_alias_has_no_context_field(self):
        by_id = merged_by_id()
        entry = by_id["ai-nomatch"]
        self.assertFalse(any(key in entry for key in app.CONTEXT_LENGTH_KEYS))

    def test_hidden_alias_not_listed(self):
        by_id = merged_by_id()
        self.assertNotIn("ai-hidden", by_id)

    def test_upstream_entries_untouched(self):
        by_id = merged_by_id()
        self.assertEqual(by_id["real-model"]["max_model_len"], 131072)
        self.assertNotIn("metadata", by_id["real-model"])
        self.assertNotIn("metadata", by_id["plain-model"])

    def test_invalid_context_length_rejected(self):
        original = json.dumps(ALIASES)
        try:
            for bad in (0, -1, "128000", True):
                os.environ["MODEL_ALIASES"] = json.dumps(
                    {"x": {"upstream_model": "m", "context_length": bad}}
                )
                with self.assertRaises(RuntimeError):
                    importlib.reload(app)
        finally:
            os.environ["MODEL_ALIASES"] = original
            importlib.reload(app)


if __name__ == "__main__":
    unittest.main()