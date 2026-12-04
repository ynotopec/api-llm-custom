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
            "context_length": 65536,
            "max_model_len": 131072,
            "quantization": "fp8",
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
    def test_alias_mirrors_all_upstream_fields(self):
        by_id = merged_by_id()
        entry = by_id["ai-tools"]
        upstream = by_id["real-model"]
        for key, value in upstream.items():
            if key in ("id", "owned_by"):
                continue
            self.assertEqual(entry[key], value, f"field {key} not inherited")

    def test_alias_identity_fields_are_overridden(self):
        by_id = merged_by_id()
        entry = by_id["ai-tools"]
        self.assertEqual(entry["id"], "ai-tools")
        self.assertEqual(entry["object"], "model")
        self.assertEqual(entry["owned_by"], "alias-proxy")
        self.assertTrue(entry["metadata"]["alias"])

    def test_explicit_context_length_wins(self):
        by_id = merged_by_id()
        entry = by_id["ai-override"]
        self.assertEqual(entry["context_length"], 262144)
        self.assertNotEqual(entry["context_length"], by_id["real-model"]["context_length"])

    def test_unmatched_alias_has_no_upstream_fields(self):
        by_id = merged_by_id()
        entry = by_id["ai-nomatch"]
        self.assertNotIn("max_model_len", entry)
        self.assertNotIn("quantization", entry)
        self.assertNotIn("created", entry)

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