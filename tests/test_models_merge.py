import json
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ALIASES = {
    "ai-tools": {"upstream_model": "real-model", "reasoning_effort": "low"},
    "ai-override": {"upstream_model": "real-model", "context_length": 262144},
    "ai-nomatch": {"upstream_model": "missing-model"},
    "ai-hidden": {"upstream_model": "real-model", "hidden": True},
}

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
            "metadata": {"architecture": "moe", "alias": False},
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
    def setUp(self):
        aliases = patch.object(app, "MODEL_ALIASES", ALIASES)
        aliases.start()
        self.addCleanup(aliases.stop)

    def test_alias_mirrors_all_upstream_fields(self):
        by_id = merged_by_id()
        entry = by_id["ai-tools"]
        upstream = by_id["real-model"]
        for key, value in upstream.items():
            if key in ("id", "owned_by", "metadata"):
                continue
            self.assertEqual(entry[key], value, f"field {key} not inherited")

    def test_alias_identity_fields_are_overridden(self):
        by_id = merged_by_id()
        entry = by_id["ai-tools"]
        self.assertEqual(entry["id"], "ai-tools")
        self.assertEqual(entry["object"], "model")
        self.assertEqual(entry["owned_by"], "alias-proxy")
        self.assertTrue(entry["metadata"]["alias"])
        self.assertEqual(entry["metadata"]["architecture"], "moe")

    def test_explicit_context_length_wins(self):
        by_id = merged_by_id()
        entry = by_id["ai-override"]
        self.assertEqual(entry["context_length"], 262144)
        self.assertEqual(entry["max_model_len"], 131072)
        self.assertEqual(by_id["real-model"]["context_length"], 65536)
        self.assertEqual(by_id["real-model"]["max_model_len"], 131072)

    def test_normalizes_backend_context_length(self):
        for field in ("max_model_len", "context_window"):
            with self.subTest(field=field):
                payload = {"data": [{"id": "real-model", field: 131072}]}
                merged = app.merge_models_payload(payload)
                by_id = {entry["id"]: entry for entry in merged["data"]}
                self.assertEqual(by_id["ai-tools"]["context_length"], 131072)
                self.assertEqual(by_id["ai-tools"][field], 131072)
                self.assertNotIn("context_length", by_id["real-model"])

    def test_alias_collision_uses_routed_model(self):
        for target in ("plain-model", "real-model"):
            with self.subTest(target=target), patch.dict(
                app.MODEL_ALIASES,
                {"plain-model": {"upstream_model": target, "context_length": 32768}},
            ):
                payload = json.loads(json.dumps(UPSTREAM_PAYLOAD))
                entries = app.merge_models_payload(payload)["data"]
                matching = [entry for entry in entries if entry["id"] == "plain-model"]
                self.assertEqual(len(matching), 1)
                entry = matching[0]
                self.assertEqual(entry["context_length"], 32768)
                self.assertEqual(entry["metadata"]["upstream_model"], target)
                if target == "real-model":
                    self.assertEqual(entry["quantization"], "fp8")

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
        self.assertEqual(by_id["real-model"]["metadata"], {"architecture": "moe", "alias": False})
        self.assertNotIn("metadata", by_id["plain-model"])

    def test_invalid_context_length_rejected(self):
        for bad in (0, -1, "128000", True):
            raw = json.dumps({"x": {"upstream_model": "m", "context_length": bad}})
            with self.subTest(value=bad), patch.dict(os.environ, {"MODEL_ALIASES": raw}):
                with self.assertRaises(RuntimeError):
                    app.load_model_aliases()


if __name__ == "__main__":
    unittest.main()
