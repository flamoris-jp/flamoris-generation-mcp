"""App-owned packaging rejects mismatched bytes and foreign release destinations."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = next(
    parent for parent in Path(__file__).resolve().parents if (parent / "pyproject.toml").exists()
)
SPEC = importlib.util.spec_from_file_location(
    "repository_packager", ROOT / "scripts/package_updater_release.py"
)
PACKAGER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PACKAGER)


@pytest.fixture
def candidates(tmp_path):
    image = tmp_path / "image.tar"
    image.write_bytes(b"controlled image fixture")
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    (wheels / "example-1.0-py3-none-any.whl").write_bytes(b"controlled wheel fixture")
    native = (
        json.loads((ROOT / "release/install-recipe.json").read_text())["recipe"]["application"][
            "kind"
        ]
        == "native"
    )
    source = tmp_path / "candidates"
    for arch in ("amd64", "arm64"):
        options = (
            {"wheels": wheels} if native else {"image": image, "image_id": "sha256:" + "b" * 64}
        )
        PACKAGER.package(source / arch, "linux/" + arch, "a" * 40, **options)
    return source, tmp_path / "distribution"


def test_both_platforms_use_own_repository_payloads_and_exact_checksums(candidates):
    source, output = candidates
    PACKAGER.combine(source, output)
    catalog = json.loads((output / "catalog.json").read_text())
    assert catalog["updater_releases"] == []
    assert {recipe["platform"] for recipe in catalog["recipes"]} == {"linux/amd64", "linux/arm64"}
    for recipe in catalog["recipes"]:
        assert recipe["compatible_from"] == [
            "1.0.2",
            "1.0.3",
            "1.0.4",
            "1.0.5",
            "1.0.6",
            "1.0.7",
            "1.0.8",
            "1.0.9",
            "1.0.10",
            "1.1.0",
            "1.1.1",
            "1.2.0",
            "1.2.1",
            "1.3.0",
            "1.4.0",
            "1.4.1",
            "1.5.0",
            "1.6.0",
            "1.6.1",
            "2.0.0",
            "2.1.0",
            "2.2.0",
            "2.2.1",
            "2.2.2",
            "2.2.3",
            "2.2.4",
            "2.2.5",
            "2.3.0",
            "2.4.0",
            "2.5.0",
            "2.6.0",
            "2.7.0",
            "2.8.0",
            "2.9.0",
            "2.10.0",
            "2.11.0",
            "2.11.1",
            "2.12.0",
            "2.12.1",
        ]
        assert recipe["application"]["components"] == {"flamoris-generation-controller": "2.10.1"}
        prefix = (
            "https://github.com/flamoris-jp/"
            + recipe["application_id"]
            + "/releases/download/v"
            + recipe["release"]
            + "/"
        )
        for logical, download in recipe["downloads"].items():
            assert download["url"].startswith(prefix)
            assert (
                PACKAGER.checksum(output / download["url"].rsplit("/", 1)[1]) == download["digest"]
            )
            assert not logical.startswith("/")
    for line in (output / "SHA256SUMS").read_text().splitlines():
        checksum, name = line.split("  ")
        assert PACKAGER.checksum(output / name) == "sha256:" + checksum
    with pytest.raises(ValueError, match="replace"):
        PACKAGER.combine(source, output)


@pytest.mark.parametrize("fault", ["payload", "foreign_url", "platform", "private_extra"])
def test_mismatched_or_unexpected_publication_inputs_fail_before_output(candidates, fault):
    source, output = candidates
    catalog_path = source / "amd64/catalog-linux-amd64.json"
    catalog = json.loads(catalog_path.read_text())
    recipe = catalog["recipes"][0]
    if fault == "payload":
        next(path for path in (source / "amd64").iterdir() if "--" in path.name).write_bytes(
            b"altered"
        )
    elif fault == "foreign_url":
        next(iter(recipe["downloads"].values()))["url"] = (
            "https://github.com/other/repo/releases/download/v1/image.tar"
        )
    elif fault == "platform":
        recipe["platform"] = "linux/arm64"
    else:
        (source / "amd64/private.env").write_bytes(b"must not publish")
    catalog_path.write_text(json.dumps(catalog))
    with pytest.raises(ValueError):
        PACKAGER.combine(source, output)
    assert not output.exists()


def test_runtime_build_pins_and_image_labels_match_the_catalog():
    import re
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    recipe = json.loads((ROOT / "release/install-recipe.json").read_text())["recipe"]
    dockerfile = (ROOT / "Dockerfile").read_text()
    frozen = (ROOT / "docker-requirements.txt").read_text()
    assert f'org.opencontainers.image.version="{project["version"]}"' in dockerfile
    components = json.loads(re.search(r"LABEL net.flamoris.components='([^']+)'", dockerfile)[1])
    assert components == recipe["application"]["components"]
    assert recipe["release"] == recipe["application"]["release"] == project["version"]
    assert components["flamoris-generation-controller"] == "2.10.1"
    controller = next(
        d for d in project["dependencies"] if d.startswith("flamoris-generation-controller[")
    )
    assert (
        controller.split(" @ ", 1)[1]
        == re.search(r"^flamoris-generation-controller @ (.+)$", frozen, re.MULTILINE)[1]
    )


def test_update_can_render_with_predecessor_settings_without_new_setting_keys():
    from string import Template

    recipe = json.loads((ROOT / "release/install-recipe.json").read_text())["recipe"]
    retained = {
        "PORT": "8765",
        "COMFYUI_URL": "http://127.0.0.1:8188",
        "MODEL_ROOT": "/operator/models",
        "CONTROLLER_TOKEN": "private-fixture-token",
    }
    for template in recipe["generated"].values():
        rendered = Template(template).substitute(retained)
        assert "private-fixture-token" in rendered
    assert "1.3.0" in recipe["compatible_from"]


def test_release_workflow_checks_and_publishes_the_current_package_version():
    import tomllib

    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    workflow = (ROOT / ".github/workflows/publish-updater-release.yml").read_text()
    assert 'm.version("flamoris-generation-mcp") == "' + version + '"' in workflow
    assert "gh release create v" + version + " " in workflow
    recipe = json.loads((ROOT / "release/install-recipe.json").read_text())["recipe"]
    predecessor = recipe["compatible_from"][-1]
    assert f"/releases/download/v{predecessor}/catalog-linux-" in workflow
