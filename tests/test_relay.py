import gzip
import json
import unittest
from unittest.mock import patch

import httpx

import app


class RelayTests(unittest.IsolatedAsyncioTestCase):
    async def test_compressed_event_stream_preserves_wire_body_and_repeated_headers(self):
        wire = gzip.compress(b'data: {"model":"real"}\n\ndata: [DONE]\n\n')

        def upstream(request):
            self.assertEqual(json.loads(request.content), {"model": "real", "temperature": 0, "top_p": 0.9})
            return httpx.Response(
                200,
                headers=[("content-type", "text/event-stream"), ("content-encoding", "gzip"),
                         ("set-cookie", "a=1"), ("set-cookie", "b=2")],
                stream=httpx.ByteStream(wire),
            )

        aliases = {"custom": {"upstream_model": "real", "parameters": {"temperature": 0.2, "top_p": 0.9}}}
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as backend:
            with patch.multiple(app, app_state={"client": backend}, MODEL_ALIASES=aliases, REQUIRE_PROXY_AUTH=False):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app), base_url="http://proxy") as client:
                    async with client.stream("POST", "/v1/chat/completions", json={"model": "custom", "temperature": 0}) as response:
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(response.headers["content-encoding"], "gzip")
                        self.assertEqual(response.headers.get_list("set-cookie"), ["a=1", "b=2"])
                        self.assertEqual(b"".join([part async for part in response.aiter_raw()]), wire)
