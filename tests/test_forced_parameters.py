import json
import os
import unittest
from unittest.mock import patch

import app


class ForcedParametersTests(unittest.TestCase):
    def test_force_parameters_override_client_fields_and_defaults(self):
        aliases = {
            "custom": {
                "upstream_model": "real-model",
                "parameters": {"temperature": 0.8, "max_tokens": 1024, "top_p": 0.9},
                "force_parameters": {"temperature": 0, "max_tokens": 4096},
            },
        }
        client_payload = {"model": "custom", "temperature": 1.0, "top_p": 0.7}
        with patch.object(app, "MODEL_ALIASES", aliases):
            outbound = app.apply_model_policy(client_payload)
            unaliased = app.apply_model_policy({"model": "real-model", "temperature": 1.0})

        self.assertEqual(outbound, {
            "model": "real-model",
            "temperature": 0,
            "max_tokens": 4096,
            "top_p": 0.7,
        })
        self.assertEqual(client_payload["temperature"], 1.0)
        self.assertEqual(unaliased, {"model": "real-model", "temperature": 1.0})

    def test_force_parameters_are_loaded(self):
        config = {"custom": {"upstream_model": "real-model", "force_parameters": {"temperature": 0}}}
        with patch.dict(os.environ, {"MODEL_ALIASES": json.dumps(config)}):
            self.assertEqual(app.load_model_aliases(), config)

    def test_invalid_force_parameters_are_rejected(self):
        for invalid in (["temperature"], {"": 0}, {"model": "other-model"}):
            with self.subTest(invalid=invalid):
                config = {"custom": {"upstream_model": "real-model", "force_parameters": invalid}}
                with patch.dict(os.environ, {"MODEL_ALIASES": json.dumps(config)}):
                    with self.assertRaisesRegex(RuntimeError, "force_parameters"):
                        app.load_model_aliases()
