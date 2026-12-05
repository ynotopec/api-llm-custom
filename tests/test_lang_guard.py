import json
import os
import tempfile
import unittest
from unittest.mock import patch

import app


class LangGuardTests(unittest.TestCase):
    def _enable(self, bias_map=None):
        if bias_map is None:
            bias_map = {"100": -100.0, "200": -100.0}
        p = patch.object(app, "LANG_GUARD_BIAS_MAP", bias_map)
        p.start()
        self.addCleanup(p.stop)
        return bias_map

    def test_disabled_by_default_is_noop(self):
        # module default: LANG_GUARD_BIAS_MAP is None unless env configured
        payload = {"model": "m", "messages": [{"role": "user", "content": "Bonjour"}]}
        with patch.object(app, "LANG_GUARD_BIAS_MAP", None):
            self.assertEqual(app.apply_lang_guard(payload), payload)

    def test_injects_bias_on_french_prompt(self):
        self._enable()
        payload = {"model": "m", "messages": [{"role": "user", "content": "Explique TCP"}]}
        out = app.apply_lang_guard(payload)
        self.assertEqual(out["logit_bias"], {"100": -100.0, "200": -100.0})
        # original payload untouched
        self.assertNotIn("logit_bias", payload)

    def test_cjk_prompt_skips_gate(self):
        self._enable()
        payload = {"model": "m", "messages": [{"role": "user", "content": "Écris un poème en chinois sur la mer"}]}
        # prompt itself contains CJK? no — but a zh prompt does:
        payload_zh = {"model": "m", "messages": [{"role": "user", "content": "写一首关于海的诗"}]}
        self.assertIn("logit_bias", app.apply_lang_guard(payload))
        self.assertNotIn("logit_bias", app.apply_lang_guard(payload_zh))

    def test_model_filter(self):
        self._enable()
        with patch.object(app, "LANG_GUARD_MODELS", {"guarded-model"}):
            payload = {"model": "other-model", "messages": [{"role": "user", "content": "Bonjour"}]}
            self.assertNotIn("logit_bias", app.apply_lang_guard(payload))
            payload2 = {"model": "guarded-model", "messages": [{"role": "user", "content": "Bonjour"}]}
            self.assertIn("logit_bias", app.apply_lang_guard(payload2))

    def test_client_logit_bias_takes_precedence(self):
        self._enable({"100": -100.0})
        payload = {
            "model": "m",
            "messages": [{"role": "user", "content": "Bonjour"}],
            "logit_bias": {"100": -50.0},
        }
        out = app.apply_lang_guard(payload)
        self.assertEqual(out["logit_bias"]["100"], -50.0)

    def test_missing_token_file_fails_open(self):
        with patch.multiple(app, LANG_GUARD_ENABLED=True,
                            LANG_GUARD_TOKEN_IDS_FILE="/nonexistent/x.json"):
            self.assertIsNone(app.load_lang_guard_bias())

    def test_token_file_loads(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump([1, 2, 3], fh)
            path = fh.name
        try:
            with patch.multiple(app, LANG_GUARD_ENABLED=True,
                                LANG_GUARD_TOKEN_IDS_FILE=path,
                                LANG_GUARD_BIAS=-100.0):
                bias = app.load_lang_guard_bias()
            self.assertEqual(bias, {"1": -100.0, "2": -100.0, "3": -100.0})
        finally:
            os.unlink(path)

    def test_patch_payload_chains_guard_after_alias_policy(self):
        aliases = {"custom": {"upstream_model": "real-model"}}
        with patch.dict(os.environ, {"MODEL_ALIASES": json.dumps(aliases)}):
            loaded = app.load_model_aliases()
        with patch.object(app, "MODEL_ALIASES", loaded), \
             patch.object(app, "LANG_GUARD_BIAS_MAP", {"9": -100.0}), \
             patch.object(app, "LANG_GUARD_MODELS", {"real-model"}):
            payload = {"model": "custom", "messages": [{"role": "user", "content": "Salut"}]}
            out = app.patch_payload(payload)
            self.assertEqual(out["model"], "real-model")
            self.assertIn("logit_bias", out)


if __name__ == "__main__":
    unittest.main()