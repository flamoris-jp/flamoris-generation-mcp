import base64
import hashlib
import io
import json

import pytest
from mcp import Client
from PIL import Image

from flamoris_generation_mcp.lora_files import prepare_lora_files
from flamoris_generation_mcp.server import create_server


def checksum(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


@pytest.mark.parametrize("count", [4, 32])
async def test_revision_pinned_files_to_managed_inputs(settings, count):
    data = {}
    sources = []
    for i in range(count):
        stream = io.BytesIO()
        Image.new("RGB", (320 + i, 320), "blue").save(stream, format="PNG", compress_level=0)
        path = f"pose{i}.png"
        data[path] = stream.getvalue()
        sources.append(
            dict(
                root_id="assets",
                path=path,
                size_bytes=len(data[path]),
                revision=f"rev{i}",
                sha256=checksum(data[path]),
            )
        )

    calls = []

    async def files(op, args):
        assert op == "files.read"
        calls.append(args)
        raw = data[args["path"]]
        start = args["offset"]
        end = start + args["length"]
        chunk = raw[start:end]
        return dict(
            offset=start,
            eof=end == len(raw),
            revision=args["revision"],
            size_bytes=len(chunk),
            chunk_sha256=checksum(chunk),
            data_base64=base64.b64encode(chunk).decode(),
        )

    async with Client(create_server(settings)) as client:

        async def generation(op, args):
            if op == "inputs.upload.write":
                # Reserve room for tool name and signed provenance fields.
                assert len(json.dumps(args).encode()) + 4096 <= 256 * 1024
            reply = await client.call_tool(op, args)
            assert not reply.is_error
            return reply.structured_content

        result = await prepare_lora_files(files, generation, sources)
        assert list(result) == ["sheet", *[f"sheet{i}" for i in range(2, count + 1)]]
        assert len(set(result.values())) == count
        assert [call["revision"] for call in calls] == [
            s["revision"] for s in sources for _ in range(2)
        ]


async def test_changed_revision_stops_before_writing():
    async def files(op, args):
        return {"revision": "changed"}

    async def generation(op, args):
        assert op == "inputs.upload.begin"
        return {"upload_id": args["upload_id"], "offset": 0}

    source = dict(
        root_id="assets",
        path="image.png",
        size_bytes=500,
        revision="pinned",
        sha256=checksum(b"sample"),
    )
    with pytest.raises(ValueError, match="revision"):
        await prepare_lora_files(files, generation, [source])
    with pytest.raises(ValueError, match="32"):
        await prepare_lora_files(files, generation, [source] * 33)

    with pytest.raises(ValueError, match="128 MiB"):
        await prepare_lora_files(files, generation, [dict(source, size_bytes=8 * 1024**2)] * 17)
    with pytest.raises(ValueError, match="8 MiB"):
        await prepare_lora_files(files, generation, [dict(source, size_bytes=8 * 1024**2 + 1)])
