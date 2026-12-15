"""Offline operator checks. Run python3 -I scripts/test_configure_gemini.py."""

import importlib.util
import io
import json
import os
import stat
import tempfile
import unittest
import warnings
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "configure_gemini", Path(__file__).with_name("configure-gemini.py")
)
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)
FAKE_KEY = "synthetic-credential-1234"
BASE = (
    b"# Test only\r\nFLAMORIS_WORKFLOW_DIR=/work\r\n"
    b"FLAMORIS_OUTPUT_DIR=/out\r\nFLAMORIS_CONTROLLER_TOKEN=fake-value==\r\n"
)


class TestOperator(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "config" / "runtime.env"
        self.path.parent.mkdir()
        self.path.write_bytes(BASE)
        self.path.chmod(0o600)
        self.directory = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.directory)
        self.argv = ["--env-file", str(self.path), "--image-calls", "3", "--video-calls", "2"]
        self.key = self.enterContext(patch.object(setup.getpass, "getpass", return_value=FAKE_KEY))
        self.tty = self.enterContext(patch.object(setup.sys.stdin, "isatty", return_value=True))
        self.https = self.enterContext(patch.object(setup.http.client, "HTTPSConnection"))

    def edit(self, *options):
        setup.edit(self.directory, setup.arguments([*self.argv, *options]))

    def test_unlimited_replaces_existing_limits_without_changing_key(self):
        self.path.write_bytes(
            BASE + f"{setup.KEY}={FAKE_KEY}\n{setup.IMAGES}=30\n{setup.VIDEOS}=5\n".encode()
        )
        self.argv[-3:] = ["unlimited", "--video-calls", "unlimited"]
        self.edit()
        saved = setup.parse(self.path.read_bytes())
        self.assertEqual(saved[setup.KEY], FAKE_KEY)
        for route in (setup.IMAGES, setup.VIDEOS):
            self.assertEqual(saved[route], "unlimited")

    def test_private_atomic_idempotent_update(self):
        self.path.write_bytes(BASE + b"FLAMORIS_NANO_KEY_FILE=\r\n")
        before = self.path.stat()
        self.edit()
        after = self.path.stat()
        self.assertNotEqual(before.st_ino, after.st_ino)
        self.assertEqual((before.st_uid, before.st_gid), (after.st_uid, after.st_gid))
        self.assertEqual(stat.S_IMODE(after.st_mode), 0o600)
        output = self.path.read_bytes()
        self.assertTrue(output.startswith(BASE))
        self.assertEqual(output.count(b"\r\n"), output.count(b"\n"))
        values = setup.parse(output)
        self.assertEqual(values[setup.IMAGES], "3")
        self.assertEqual(values[setup.VIDEOS], "2")
        self.assertEqual(values[setup.KEY], FAKE_KEY)
        self.edit()
        self.assertEqual(self.path.stat().st_ino, after.st_ino)
        self.key.assert_called_once()
        self.https.assert_not_called()

    def test_explicit_rotation_only(self):
        self.path.write_bytes(BASE + b"FLAMORIS_NANO_API_KEY=old-synthetic-key")
        self.edit()
        self.key.assert_not_called()
        self.assertEqual(setup.parse(self.path.read_bytes())[setup.KEY], "old-synthetic-key")
        self.edit("--replace-key")
        self.assertEqual(setup.parse(self.path.read_bytes())[setup.KEY], FAKE_KEY)

    def test_file_source_and_zero_limits_avoid_key_prompt(self):
        self.argv[-3:] = ["0", "--video-calls", "0"]
        self.edit()
        self.assertNotIn(setup.KEY, setup.parse(self.path.read_bytes()))
        self.argv[-1] = "10000"
        self.path.write_bytes(BASE + b"FLAMORIS_NANO_KEY_FILE=/test/private")
        self.edit()
        self.assertNotIn(setup.KEY, setup.parse(self.path.read_bytes()))
        with self.assertRaises(setup.ConfigError):
            self.edit("--replace-key")
        self.key.assert_not_called()

    def test_redirect_or_mismatched_response_does_not_write(self):
        client = self.https.return_value
        reply = client.getresponse.return_value
        reply.status = 302
        with self.assertRaises(setup.ConfigError):
            self.edit("--check-models")
        self.assertEqual(client.request.call_count, 1)
        reply.read.assert_not_called()
        reply.status = 200
        reply.read.return_value = b'{"name":"models/something-else"}'
        with self.assertRaises(setup.ConfigError):
            self.edit("--check-models")
        self.assertEqual(self.path.read_bytes(), BASE)

    def test_metadata_only_on_enabled_models(self):
        self.argv[-1] = "0"
        client = self.https.return_value
        reply = client.getresponse.return_value
        reply.status = 200
        reply.read.return_value = json.dumps({"name": "models/gemini-nano-banana-3"}).encode()
        self.edit("--check-models")
        self.https.assert_called_once_with("generativelanguage.googleapis.com", timeout=12)
        client.request.assert_called_once_with(
            "GET", "/v1beta/models/gemini-nano-banana-3", headers={"x-goog-api-key": FAKE_KEY}
        )

    def test_tty_is_required_and_getpass_must_not_echo(self):
        self.tty.return_value = False
        with self.assertRaises(setup.ConfigError):
            self.edit()
        self.key.assert_not_called()
        self.tty.return_value = True
        self.key.side_effect = lambda *_: warnings.warn(
            "fallback", setup.getpass.GetPassWarning, stacklevel=2
        )
        with self.assertRaises(setup.getpass.GetPassWarning):
            self.edit()
        self.assertEqual(self.path.read_bytes(), BASE)

    def test_rejects_exposed_or_linked_files(self):
        self.path.chmod(0o640)
        with self.assertRaises(setup.ConfigError):
            self.edit()
        self.path.chmod(0o600)
        other = self.path.with_name("other")
        other.hardlink_to(self.path)
        with self.assertRaises(setup.ConfigError):
            self.edit()
        self.path.unlink()
        self.path.symlink_to(other)
        with self.assertRaises(OSError):
            self.edit()
        self.assertEqual(other.read_bytes(), BASE)
        self.key.assert_not_called()

    def test_does_not_clobber_concurrent_edits_or_failed_write(self):
        def concurrent(*_):
            self.path.write_bytes(BASE + b"# external change")
            return FAKE_KEY

        self.key.side_effect = concurrent
        with self.assertRaises(setup.ConfigError):
            self.edit()
        self.key.side_effect = None
        with patch.object(setup.os, "replace", side_effect=OSError), self.assertRaises(OSError):
            self.edit()
        self.assertEqual(self.path.read_bytes(), BASE + b"# external change")
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_invalid_settings_and_argument_errors_do_not_echo_values(self):
        for suffix in (b"FLAMORIS_OUTPUT_DIR=/second", b"bad", b"X=\x00"):
            with self.assertRaises(setup.ConfigError):
                setup.parse(BASE + suffix)
        with self.assertRaises(setup.ConfigError):
            setup.config_dir(Path("config/runtime.env"))
        output = io.StringIO()
        with redirect_stderr(output), redirect_stdout(output):
            for invalid in ("10001", "-1", FAKE_KEY):
                with self.assertRaises(SystemExit):
                    setup.arguments(self.argv[:-1] + [invalid])
            with patch.object(setup, "configure", side_effect=OSError(FAKE_KEY)):
                self.assertEqual(setup.main(self.argv), 1)
        self.assertNotIn(FAKE_KEY, output.getvalue())


if __name__ == "__main__":
    unittest.main()
