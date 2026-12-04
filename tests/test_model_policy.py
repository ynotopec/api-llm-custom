import json
import os
import unittest
from unittest.mock import patch

import app


class ModelPolicyTests(unittest.TestCase):
    def setUp(self):
        config = {
            "custom": {
                "upstream_model": "real-model",
                "reasoning_effort": "low",
                "parameters": {
                    "temperature": 0.8,
                    "stream": True,
                    "stop": ["END"],
                    "top_p": 0.9,
                },
            },
        }
        with patch.dict(os.environ, {"MODEL_ALIASES": json.dumps(config)}):
            aliases = app.load_model_aliases()
        policy = patch.object(app, "MODEL_ALIASES", aliases)
        policy.start()
        self.addCleanup(policy.stop)

    def test_client_fields_take_precedence_over_alias_defaults(self):
        payload = {"model": "custom", "temperature": 0, "stream": False, "stop": None}
        result = app.apply_model_policy(payload)

        self.assertEqual(result["model"], "real-model")
        self.assertEqual(result["temperature"], 0)
        self.assertIs(result["stream"], False)
        self.assertIsNone(result["stop"])
        self.assertEqual(result["top_p"], 0.9)
        self.assertEqual(result["reasoning_effort"], "low")
        self.assertEqual(result["reasoning"], {"effort": "low"})
        self.assertEqual(payload["model"], "custom")

    def test_explicit_reasoning_values_take_precedence(self):
        for fields in (
            {"reasoning_effort": "high"},
            {"reasoning_effort": None},
            {"reasoning": {"effort": "high"}},
            {"reasoning": {"effort": None}},
            {"reasoning": None},
        ):
            with self.subTest(fields=fields):
                result = app.apply_model_policy({"model": "custom", **fields})
                actual = {key: result[key] for key in ("reasoning_effort", "reasoning") if key in result}
                self.assertEqual(actual, fields)

    def test_fills_missing_effort_inside_reasoning_object(self):
        payload = {"model": "custom", "reasoning": {"summary": "auto"}}
        result = app.apply_model_policy(payload)

        self.assertEqual(result["reasoning"], {"summary": "auto", "effort": "low"})
        self.assertEqual(payload["reasoning"], {"summary": "auto"})
