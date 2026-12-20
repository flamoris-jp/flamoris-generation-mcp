import hashlib
import io
import json

import httpx
import pytest
from flamoris_generation_controller.contracts import OPERATIONS
from flamoris_generation_controller.input_uploads import InputUploads
from flamoris_generation_controller.inputs import ManagedInputs
from flamoris_generation_controller.provenance import ExternalProvenance
from PIL import Image

from flamoris_generation_mcp.files_import import import_files, plan

ACTOR = ExternalProvenance(issuer="test", subject="example")
BATCH = "a" * 32
TOKEN = "Z" * 40


@pytest.fixture
def images(monkeypatch):
    monkeypatch.setenv("FLAMORIS_FILES_ORIGIN", "https://files.example")
    monkeypatch.setenv("FLAMORIS_FILES_TOKEN", TOKEN)
    monkeypatch.setenv(
        "FLAMORIS_FILES_GRANTS",
        json.dumps(
            [dict(issuer="test", subject="example", root_id="assets", prefix="allow/photos")]
        ),
    )
    out = io.BytesIO()
    Image.new("RGB", (320, 320), "blue").save(out, format="PNG", compress_level=0)
    raw = out.getvalue()
    return raw, [
        dict(
            root_id="assets",
            path=f"allow/photos/{i}.PNG",
            size_bytes=len(raw),
            sha256="sha256:" + hashlib.sha256(raw).hexdigest(),
            revision=f"sha256:{i:064x}",
        )
        for i in range(32)
    ]


class Inputs:
    """Use the pinned Controller validators and real managed-input storage."""

    def __init__(self, root):
        self.managed = ManagedInputs(None, root)
        self.uploads = InputUploads(self.managed)
        self.writes = []

    async def invoke(self, operation, args, *, context):
        assert context.provenance == ACTOR
        args = OPERATIONS[operation].model_validate(args).model_dump()
        if operation == "inputs.get":
            return self.managed.get(**args)
        if operation == "inputs.upload.write":
            self.writes.append(args["offset"])
        return await {
            "inputs.upload.begin": self.uploads.begin,
            "inputs.upload.write": self.uploads.write,
            "inputs.upload.finish": self.uploads.finish,
        }[operation](**args)


class Files:
    def __init__(self, raw):
        self.raw = raw
        self.requests = []
        self.fault = None

    def handle(self, request):
        assert request.url.host == "files.example"
        assert request.headers["accept-encoding"] == "identity"
        key = "1" * 36
        ticket = "FilesTransfer " + "x" * 43
        path = "/api/v1/binary/" + key
        if request.method == "POST":
            assert request.url.path == "/api/v1/transfers/download"
            assert request.headers["authorization"] == "Bearer " + TOKEN
            binding = json.loads(request.content)
            self.requests.append(binding["path"])
            self.binding = binding
            if self.fault == "redirect":
                return httpx.Response(307, headers={"location": "https://other.example/"})
            if self.fault == "binding":
                binding["revision"] = "sha256:" + "e" * 64
            return httpx.Response(
                200,
                json=dict(
                    direction="download",
                    transfer_id=key,
                    file=binding,
                    _transport=dict(
                        path="https://other.example/" if self.fault == "url" else path,
                        authorization=ticket,
                    ),
                ),
            )
        assert request.method == "GET" and request.url.path == path
        assert request.headers["authorization"] == ticket
        size = len(self.raw)
        sha = self.binding["sha256"]
        assert request.headers["if-match"] == '"' + sha + '"'
        assert request.headers["range"] == f"bytes=0-{size - 1}"
        if len(self.requests) == 3 and self.fault == "interrupted":
            raise httpx.ReadTimeout("synthetic interruption")
        headers = {
            "etag": '"' + sha + '"',
            "content-range": f"bytes 0-{size - 1}/{size}",
            "content-length": str(size),
            "x-files-sha256": sha,
        }
        if self.fault == "etag":
            headers["etag"] = "invalid"
        if self.fault == "encoded":
            headers["content-encoding"] = "identity"
        raw = {"oversize": self.raw + b"x", "digest": b"x" * size, "short": self.raw[:-1]}.get(
            self.fault, self.raw
        )
        return httpx.Response(206, headers=headers, content=raw)


async def test_resume_and_replay(tmp_path, images):
    raw, items = images
    files = Files(raw)
    files.fault = "interrupted"

    async def run():
        return await import_files(
            Inputs(tmp_path), ACTOR, BATCH, items, transport=httpx.MockTransport(files.handle)
        )

    partial = await run()
    assert not partial["complete"] and partial["failed_source"] == 3
    assert list(partial["parameters"]) == ["sheet", "sheet2"]
    files.fault = None
    result = await run()
    assert result["complete"]
    assert result["parameters"]["sheet2"] == partial["parameters"]["sheet2"]
    assert list(result["parameters"]) == ["sheet"] + [f"sheet{i}" for i in range(2, 33)]
    assert len(set(result["parameters"].values())) == 32
    assert await run() == result
    assert files.requests == [s["path"] for s in items[:3] + items[2:]]
    assert TOKEN not in str(result) and "data_base64" not in str(result)


@pytest.mark.parametrize(
    "fault", ["redirect", "url", "binding", "etag", "digest", "oversize", "short", "encoded"]
)
async def test_invalid_transfer_never_writes(tmp_path, images, fault):
    raw, items = images
    files = Files(raw)
    files.fault = fault
    result = await import_files(
        Inputs(tmp_path), ACTOR, BATCH, items[:1], transport=httpx.MockTransport(files.handle)
    )
    assert result == dict(complete=False, failed_source=1, parameters={})
    assert not list(tmp_path.iterdir())


def test_preflight(images, monkeypatch):
    _, items = images
    item = items[0]
    for changes in (
        dict(root_id="other"),
        dict(path="allow/photos2/a.png"),
        dict(path="allow/photos/../a.png"),
        dict(path="allow/photos/.secret.png"),
        dict(size_bytes=True),
        dict(size_bytes=8388609),
        dict(sha256="invalid"),
        dict(path="allow/photos/a.wav"),
        dict(url="https://other.example"),
    ):
        with pytest.raises(ValueError):
            plan(ACTOR, [item, item | changes])
    for batch in ([], items + [item], [item | dict(size_bytes=8388608)] * 17):
        with pytest.raises(ValueError):
            plan(ACTOR, batch)
    for actor in (
        None,
        ExternalProvenance(issuer="other", subject="example"),
        ExternalProvenance(issuer="test", subject="other"),
    ):
        with pytest.raises(ValueError):
            plan(actor, items)
    monkeypatch.delenv("FLAMORIS_FILES_TOKEN")
    with pytest.raises(ValueError):
        plan(ACTOR, items)
