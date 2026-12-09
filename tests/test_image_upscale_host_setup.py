"""Synthetic operator setup tests: no Docker, GPUs, downloads or production paths."""

import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "upscale_host_setup", Path(__file__).parents[1] / "scripts/configure_image_upscale_host.py"
)
SETUP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SETUP)


class UnitTests(unittest.TestCase):
    def test_environment_merge_keeps_other_nodes_approvals_and_secret_bytes(self):
        raw = (
            b"# operator comment\nSECRET=private-do-not-output\n"
            b'FLAMORIS_DECLARED_COMFY_NODES=["Existing"]\n'
        )
        live = {
            SETUP.POLICY: '["Existing"]',
            SETUP.APPROVALS: '{"upscale_model:other.pth":{"native_scale":4,"sha256":"old"}}',
        }
        updated, delta = SETUP.merge_environment(raw, live)
        self.assertIn(b"SECRET=private-do-not-output\n", updated)
        self.assertTrue(updated.startswith(b"# operator comment\n"))
        self.assertEqual(json.loads(delta[SETUP.POLICY]), ["Existing", *SETUP.NODES])
        self.assertIn("upscale_model:other.pth", json.loads(delta[SETUP.APPROVALS]))
        self.assertEqual(set(delta), {SETUP.POLICY, SETUP.APPROVALS})

    def test_pending_policy_change_is_rejected(self):
        with self.assertRaisesRegex(SETUP.SetupError, "pending"):
            SETUP.merge_environment(
                b'FLAMORIS_DECLARED_COMFY_NODES=["changed"]\n', {SETUP.POLICY: "[]"}
            )

    def test_duplicate_target_keys_and_missing_final_newline(self):
        raw = b"FLAMORIS_DECLARED_COMFY_NODES=[]\nFLAMORIS_DECLARED_COMFY_NODES=[]\nSECRET=x"
        result, _ = SETUP.merge_environment(raw, {SETUP.POLICY: "[]"})
        self.assertEqual(result.count((SETUP.POLICY + "=").encode()), 1)
        self.assertIn(b"SECRET=x\n", result)

    def test_payload_preserves_complete_host_configuration_and_image(self):
        original = fixture_original(Path("/synthetic"))
        prior = copy.deepcopy(original)
        result = SETUP.container_payload(original, {SETUP.POLICY: '["new"]'}, "nonce")
        self.assertEqual(result["HostConfig"], original["HostConfig"])
        self.assertEqual(result["Image"], original["Image"])
        self.assertEqual(result["Healthcheck"], original["Config"]["Healthcheck"])
        self.assertIn("SECRET=private-do-not-output", result["Env"])
        self.assertEqual(original, prior)

    def test_unexpected_runtime_contracts_fail(self):
        for field, value in [
            ("NetworkMode", "bridge"),
            ("AutoRemove", True),
            ("ContainerIDFile", "/other"),
        ]:
            original = fixture_original(Path("/synthetic"))
            original["HostConfig"][field] = value
            with self.assertRaises(SETUP.SetupError):
                SETUP.container_payload(original, {}, "nonce")
        original = fixture_original(Path("/synthetic"))
        original["Mounts"][0]["Type"] = "volume"
        with self.assertRaises(SETUP.SetupError):
            SETUP.container_payload(original, {}, "nonce")

    def test_only_bound_paths_are_resolved(self):
        original = fixture_original(Path("/synthetic"))
        self.assertEqual(
            SETUP.host_path(original, "/data/models/upscale_models"),
            Path("/synthetic/models/upscale_models"),
        )
        with self.assertRaises(SETUP.SetupError):
            SETUP.host_path(original, "/etc/private")

    def test_broken_reservation_symlink_is_not_treated_as_idle(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "job-authority").mkdir()
            (root / "job-authority/active.json").symlink_to(root / "missing")
            with self.assertRaises(SETUP.SetupError):
                SETUP.no_active_reservation(root)


def fixture_original(root):
    return {
        "Id": "original-id",
        "Name": "/" + SETUP.APP,
        "Image": "sha256:approved-image",
        "State": {"Running": True},
        "Config": {
            "Image": "mutable-tag",
            "User": "10001:10001",
            "Cmd": ["server"],
            "WorkingDir": "/data",
            "Healthcheck": {"Test": ["CMD", "health"]},
            "Labels": {
                "org.opencontainers.image.title": SETUP.APP,
                "org.opencontainers.image.version": "1.4.0",
            },
            "Env": [
                "SECRET=private-do-not-output",
                "FLAMORIS_CONTROLLER_TOKEN=fixture-private-token",
                "FLAMORIS_MODEL_ROOT=/data/models",
                "FLAMORIS_OUTPUT_DIR=/data/outputs",
                'FLAMORIS_DECLARED_COMFY_NODES=["Existing"]',
            ],
        },
        "HostConfig": {
            "NetworkMode": "host",
            "ReadonlyRootfs": True,
            "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges"],
            "RestartPolicy": {"Name": "unless-stopped"},
            "AutoRemove": False,
            "Tmpfs": {"/tmp": "rw,nosuid"},
            "Binds": ["retained-bind"],
        },
        "Mounts": [
            {
                "Type": "bind",
                "Source": str(root / "models"),
                "Destination": "/data/models",
                "RW": False,
            },
            {
                "Type": "bind",
                "Source": str(root / "outputs"),
                "Destination": "/data/outputs",
                "RW": True,
            },
        ],
    }


class FakeEngine:
    def __init__(self, root, fault):
        self.root, self.fault = root, fault
        self.items = {"original-id": fixture_original(root)}
        self.create_count = 0
        self.stop_count = 0

    def inspect(self, key):
        for item in self.items.values():
            if key in (item["Id"], item["Name"].lstrip("/")):
                return copy.deepcopy(item)
        raise SETUP.SetupError("docker_request_failed_404")

    def stop(self, key):
        self.stop_count += 1
        self.items[key]["State"]["Running"] = False

    def start(self, key):
        self.items[key]["State"]["Running"] = True

    def rename(self, key, name):
        self.items[key]["Name"] = "/" + name
        if self.fault == "uncertain_rename" and key == "original-id" and name != SETUP.APP:
            raise TimeoutError("rename acknowledgement lost")

    def create(self, payload):
        self.create_count += 1
        original = self.items["original-id"]
        self.items["replacement-id"] = {
            "Id": "replacement-id",
            "Name": "/" + SETUP.APP,
            "Image": payload["Image"],
            "State": {"Running": False},
            "Config": {k: copy.deepcopy(v) for k, v in payload.items() if k != "HostConfig"},
            "HostConfig": copy.deepcopy(payload["HostConfig"]),
            "Mounts": copy.deepcopy(original["Mounts"]),
        }
        if self.fault == "uncertain_create":
            raise TimeoutError("not safe to retry create")
        return "replacement-id"

    def http(self, url, data=None, token=None):
        if url.endswith("/healthz"):
            return {"healthy": True}
        if url.endswith("/api/v1/generation/system.health"):
            assert data == {} and token == "fixture-private-token"
            return {
                "healthy": True,
                "busy": False,
                "active_job_id": None,
                "version": "1.4.0",
                "managed_input_support": {"ready": True},
            }
        if url.endswith("/queue"):
            return {"queue_running": [], "queue_pending": []}
        if "/object_info/" in url:
            return {
                "UpscaleModelLoader": {"input": {"required": {"model_name": [list(SETUP.MODELS)]}}}
            }
        if url.endswith("/models.list"):
            if self.fault == "active_on_failure":
                state = self.root / "outputs/job-authority"
                state.mkdir(parents=True, exist_ok=True)
                (state / "active.json").write_text(
                    json.dumps({"active": {"job_id": "owned-active"}})
                )
            return {
                "models": []
                if self.fault in {"catalog", "active_on_failure"}
                else [{"name": name} for name in SETUP.MODELS]
            }
        raise AssertionError(url)


class LifecycleTests(unittest.TestCase):
    def run_case(self, fault, apply=True):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            (root / "models").mkdir()
            (root / "outputs").mkdir()
            environment = root / "runtime.env"
            raw = (
                b"# keep comment\nSECRET=private-do-not-output\n"
                b'FLAMORIS_DECLARED_COMFY_NODES=["Existing"]\n'
            )
            environment.write_bytes(raw)
            environment.chmod(0o600)
            models = {}
            for index, name in enumerate(SETUP.MODELS):
                data = ("not weights " + str(index)).encode()
                (source / name).write_bytes(data)
                models[name] = hashlib.sha256(data).hexdigest()
            if fault == "bad_hash":
                (source / next(iter(models))).write_bytes(b"changed")
            engine = FakeEngine(root, fault)
            real_stat = Path.stat
            real_atomic = SETUP.atomic_bytes

            def owner_stat(path, *args, **kwargs):
                result = real_stat(path, *args, **kwargs)
                if path == environment:
                    values = list(result)
                    values[4] = 0
                    return os.stat_result(values)
                return result

            def atomic(path, data, mode, uid, gid):
                self.assertEqual(uid, 0)
                return real_atomic(path, data, mode, os.getuid(), os.getgid())

            argv = [
                "setup",
                "--model-source",
                str(source),
                "--catalog-root",
                str(root / "models/upscale_models"),
                "--environment-file",
                str(environment),
            ] + (["--apply"] if apply else [])
            output = io.StringIO()
            with (
                patch.object(SETUP, "MODELS", models),
                patch.object(SETUP, "Engine", lambda: engine),
                patch.object(SETUP, "http_json", engine.http),
                patch.object(SETUP.os, "geteuid", lambda: 0),
                patch.object(Path, "stat", owner_stat),
                patch.object(SETUP, "atomic_bytes", atomic),
                patch.object(sys, "argv", argv),
                contextlib.redirect_stdout(output),
            ):
                result = SETUP.main()
            self.assertNotIn("private-do-not-output", output.getvalue())
            self.assertNotIn("fixture-private-token", output.getvalue())
            if not apply or fault == "bad_hash":
                self.assertEqual(engine.stop_count, 0)
                self.assertEqual(environment.read_bytes(), raw)
                self.assertFalse((root / "models/upscale_models").exists())
            elif fault is None:
                self.assertEqual(result, 0)
                self.assertEqual(engine.inspect(SETUP.APP)["Id"], "replacement-id")
                self.assertEqual(engine.create_count, 1)
                self.assertFalse(engine.inspect("original-id")["State"]["Running"])
                self.assertTrue(list(root.glob("image-upscale-backup-*/runtime.env")))
                for name, expected in models.items():
                    self.assertTrue((source / name).is_symlink())
                    self.assertEqual(SETUP.digest((source / name).resolve()), expected)
                    self.assertTrue(list(source.glob(name + ".flamoris-backup-*")))
            elif fault == "active_on_failure":
                self.assertEqual(result, 1)
                self.assertTrue(engine.inspect("replacement-id")["State"]["Running"])
                self.assertTrue((root / "outputs/job-authority/active.json").exists())
                self.assertIn("manual_reconciliation_required", output.getvalue())
            else:
                self.assertEqual(result, 1)
                self.assertEqual(engine.inspect(SETUP.APP)["Id"], "original-id")
                self.assertTrue(engine.inspect("original-id")["State"]["Running"])
                self.assertEqual(environment.read_bytes(), raw)
                self.assertEqual(engine.create_count, 0 if fault == "uncertain_rename" else 1)
                for name, expected in models.items():
                    self.assertFalse((source / name).is_symlink())
                    self.assertEqual(SETUP.digest(source / name), expected)
                self.assertIn("original_restored", output.getvalue())

    def test_dry_run_has_no_mutations(self):
        self.run_case(None, apply=False)

    def test_success_keeps_original_and_shares_reviewed_models(self):
        self.run_case(None)

    def test_wrong_hash_stops_before_effects(self):
        self.run_case("bad_hash")

    def test_failed_validation_restores_original_without_deletion(self):
        self.run_case("catalog")

    def test_uncertain_create_is_inspected_not_replayed(self):
        self.run_case("uncertain_create")

    def test_uncertain_rename_restores_original_canonical_name(self):
        self.run_case("uncertain_rename")

    def test_active_reservation_prevents_rollback(self):
        self.run_case("active_on_failure")


if __name__ == "__main__":
    unittest.main()
