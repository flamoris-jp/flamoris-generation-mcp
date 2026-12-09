"""Read-only host probe stays bounded and never prints unrelated environment secrets."""

import hashlib
import importlib.util
import io
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SPEC = importlib.util.spec_from_file_location(
    "image_probe", ROOT / "scripts/image_upscale_host_probe.py"
)
PROBE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PROBE)


def test_probe_reads_only_target_metadata_and_omits_tokens(tmp_path, monkeypatch):
    root = tmp_path / "models"
    (root / "upscale_models").mkdir(parents=True)
    for name in PROBE.NAMES:
        (root / "upscale_models" / name).write_bytes(b"synthetic non-weight fixture")
    value = {
        "Config": {
            "Labels": {"org.opencontainers.image.title": "flamoris-generation-mcp"},
            "Env": ["FLAMORIS_MODEL_ROOT=/data/models", "SECRET_TOKEN=never-output-this"],
        },
        "State": {"Running": True},
        "Image": "sha256:fixture",
        "Mounts": [{"Source": str(root), "Destination": "/data/models", "RW": False}],
    }
    calls = []

    def docker(args, **kwargs):
        assert args == ["docker", "inspect", "flamoris-generation-mcp"]
        calls.append(args)
        return json.dumps([value]).encode()

    class Opener:
        def open(self, url, timeout):
            cls = url.rsplit("/", 1)[1]
            assert cls in PROBE.CLASSES and timeout == 10
            return io.BytesIO(
                json.dumps(
                    {
                        cls: {
                            "input": {"required": {"model_name": [list(PROBE.NAMES)]}},
                            "output": ["UPSCALE_MODEL"],
                        }
                    }
                ).encode()
            )

    monkeypatch.setattr(PROBE.subprocess, "check_output", docker)
    monkeypatch.setattr(PROBE, "build_opener", lambda *_: Opener())
    result = PROBE.probe("flamoris-generation-mcp")
    assert len(calls) == 1
    assert "never-output-this" not in json.dumps(result)
    assert result["object_info"]["UpscaleModelLoader"]["target_models_available"] == list(
        PROBE.NAMES
    )
    for name in PROBE.NAMES:
        assert (
            result["models"][name][0]["sha256"]
            == hashlib.sha256(b"synthetic non-weight fixture").hexdigest()
        )
        assert result["models"][name][0]["read_only_mount"]


def test_probe_rejects_other_application(monkeypatch):
    monkeypatch.setattr(PROBE.subprocess, "check_output", lambda *a, **k: b'[{"Config":{}}]')
    with pytest.raises(ValueError, match="not the Generation"):
        PROBE.probe("different-application")
