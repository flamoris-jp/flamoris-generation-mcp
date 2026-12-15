"""Native Music remains behind the same 25-tool MCP/Controller authority."""

import hashlib

import httpx
from flamoris_generation_controller.providers.base import ProviderJob
from flamoris_generation_controller.yue2_native import NODES, NativeMusicConfig
from mcp import Client
from test_mcp import TOOL_NAMES

from flamoris_generation_mcp.server import create_server


async def test_native_music_build_and_shared_admission_through_mcp(
    settings, fake, tmp_path, monkeypatch
):
    checkpoint = settings.model_root / "checkpoints" / "base.safetensors"
    config = NativeMusicConfig(
        source_revision="c21722a1c0b596629d055ac5f55490f42859ecdb",
        checkpoint="base.safetensors",
        checkpoint_sha256=hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
        node_manifest="sha256:" + "0" * 64,
    )
    path = tmp_path / "native.json"
    path.write_text(config.model_dump_json())
    settings = settings.model_copy(
        update={"yue2_comfy_config": path, "declared_comfy_nodes": list(NODES)}
    )
    server = create_server(settings, transport=httpx.MockTransport(fake.handle))
    requests = []

    async def accept(request, job_id):
        requests.append(request)
        return ProviderJob("synthetic-native")

    monkeypatch.setattr(server.controller.providers.get("comfyui-music"), "submit", accept)
    async with Client(server) as client:
        assert {tool.name for tool in (await client.list_tools()).tools} == TOOL_NAMES
        catalog = (await client.call_tool("workflows.list")).structured_content
        descriptors = {d["id"]: d for d in catalog["descriptors"]}
        assert {"music-compose", "music-native-generate"} <= set(descriptors)
        assert "music-generate" not in descriptors
        retired = await client.call_tool(
            "workflows.build", {"template": "music-generate", "parameters": {"style": "synthetic"}}
        )
        assert retired.is_error and "retired" in retired.content[0].text
        assert requests == []
        built = (
            await client.call_tool(
                "workflows.build",
                {
                    "template": "music-native-generate",
                    "parameters": {
                        "style": "synthetic",
                        "composition": {"seed": 11},
                        "semantic": {"seed": 22},
                        "acoustic": {"seed": 33},
                    },
                },
            )
        ).structured_content
        assert built["schema_version"] == 15 and built["prompt"] is None
        first = await client.call_tool("jobs.submit", {"workflow_id": built["workflow_id"]})
        assert (
            not first.is_error and first.structured_content["operation"] == "music.native.generate"
        )
        second = await client.call_tool("jobs.submit", {"workflow_id": built["workflow_id"]})
        assert second.is_error and len(requests) == 1
        assert [
            requests[0].payload.parameters.composition.seed,
            requests[0].payload.parameters.semantic.seed,
            requests[0].payload.parameters.acoustic.seed,
        ] == [11, 22, 33]
