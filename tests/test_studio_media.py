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


async def test_live_export_matches_hub(settings):
    from mcp import Client

    from flamoris_generation_mcp.server import create_server

    async with Client(create_server(settings)) as client:
        tool = next(t for t in (await client.list_tools()).tools if t.name == "studio.media")
        assert tool.input_schema == {
            "type": "object",
            "properties": {
                "action": {
                    "enum": [
                        "files",
                        "save",
                        "list",
                        "get",
                        "preview",
                        "submit",
                        "history",
                        "result",
                        "reuse",
                    ],
                    "title": "Action",
                    "type": "string",
                },
                "payload": {"additionalProperties": True, "title": "Payload", "type": "object"},
            },
            "required": ["action", "payload"],
            "title": "studio_mediaArguments",
        }
        assert tool.annotations.model_dump(by_alias=True, exclude_none=True) == {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        }
        assert (
            await client.call_tool(
                "studio.media", {"action": "history", "payload": {"kind": "image"}}
            )
        ).is_error
