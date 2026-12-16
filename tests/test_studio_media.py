from types import SimpleNamespace

import httpx
import pytest

from flamoris_generation_mcp.media import delegate


async def test_studio_identity_and_private_transport(monkeypatch):
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(200, json={"items": []})

    monkeypatch.setenv("FLAMORIS_STUDIO_MEDIA_ORIGIN", "https://studio.example")
    monkeypatch.setenv("FLAMORIS_STUDIO_MEDIA_TOKEN", "x" * 40)
    actor = SimpleNamespace(issuer="hub", subject="editor")
    transport = httpx.MockTransport(handler)
    with pytest.raises(ValueError):
        await delegate(None, "history", {}, transport)
    assert await delegate(actor, "history", {"kind": "video"}, transport) == {"items": []}
    assert len(seen) == 1 and b'"subject": "editor"' in seen[0].content
    assert seen[0].url.path == "/internal/v1/studio/media"
    assert seen[0].headers["Authorization"] == "Bearer " + "x" * 40
    with pytest.raises(ValueError):
        await delegate(
            actor,
            "history",
            {},
            httpx.MockTransport(lambda req: httpx.Response(200, json={"data": "raw"})),
        )
