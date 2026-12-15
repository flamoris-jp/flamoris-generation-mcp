from pathlib import Path

from flamoris_generation_mcp.config import Settings


def test_stale_standalone_settings_do_not_activate_music_or_redirect_outputs(monkeypatch):
    monkeypatch.delenv("FLAMORIS_YUE2_COMFY_CONFIG", raising=False)
    monkeypatch.setenv("FLAMORIS_YUE2_CONFIG", "/configured/retired.json")
    monkeypatch.setenv("FLAMORIS_YUE2_OUTPUT_ROOT", "/data/music-output")
    monkeypatch.setenv("FLAMORIS_OUTPUT_DIR", "/data/outputs")
    monkeypatch.setenv("FLAMORIS_WORKFLOW_DIR", "/data/workflows")
    settings = Settings.from_env()
    assert settings.yue2_comfy_config is None
    assert settings.output_dir == Path("/data/outputs")
    assert settings.workflow_dir == Path("/data/workflows")
    assert not {"yue2_config", "yue2_output_root"} & set(Settings.model_fields)
