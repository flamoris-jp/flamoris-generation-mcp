import base64
import hashlib
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from flamoris_generation_mcp.files_export import (
    FILES_CHUNK,
    READ_CHUNK,
    WRITE_CHUNK,
    ExportRejected,
    export_asset,
)

ASSET = "a" * 32 + ":000"
JOB = "b243858a-8376-46ee-b50b-e8c24cadcb82"
ACTOR = SimpleNamespace(issuer="synthetic", subject="test-client")
TOKEN = "t" * 32
LEASE = "c" * 43
LEASE_ID = "cc8c875a-df73-41a8-ac70-9c5d206be1a8"
ENV = {
    "FLAMORIS_FILES_EXPORT_ORIGIN": "https://files.example.invalid",
    "FLAMORIS_FILES_EXPORT_TOKEN": TOKEN,
    "FLAMORIS_FILES_EXPORT_GRANTS": json.dumps(
        [dict(issuer=ACTOR.issuer, subject=ACTOR.subject, root_id="inbox", prefix="generation")]
    ),
}


class Fake:
    def __init__(self, size=WRITE_CHUNK + 11):
        self.data = bytes(i % 251 for i in range(size))
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.owner = vars(ACTOR).copy()
        self.binding = None
        self.received = bytearray()
        self.committed = False
        self.exchange = None
        self.calls = []
        self.break_patch = False
        self.break_exchange = False
        self.exchange_response_update = {}
        self.exchange_http_status = 200
        self.usage_null_error = False
        self.bad_chunk = False
        self.wrong_source_size = False
        self.direct = True
        self.wrong_stat = False
        self.version = "0.5.6"

    async def invoke(self, name, args):
        if name == "assets.prepare":
            return dict(
                asset_id=ASSET,
                filename="000.wav",
                sha256=self.sha,
                size_bytes=len(self.data),
                external_provenance=self.owner,
                materialized=True,
                chunk_bytes=READ_CHUNK,
                transfer_version=1,
            )
        assert name == "assets.read"
        assert args["asset_id"] == ASSET and args["sha256"] == self.sha
        offset, length = args["offset"], args["length"]
        assert 0 < length <= READ_CHUNK
        raw = self.data[offset : offset + length]
        return dict(
            asset_id=ASSET,
            sha256=self.sha,
            offset=offset,
            # Controller reports the full prepared asset size for every read.
            size_bytes=len(raw) if self.wrong_source_size else len(self.data),
            next_offset=offset + length,
            eof=offset + length == len(self.data),
            chunk_sha256="0" * 64 if self.bad_chunk else hashlib.sha256(raw).hexdigest(),
            data_base64=base64.b64encode(raw).decode(),
        )

    def receipt(self):
        return self.binding | dict(
            phase="committed" if self.committed else "receiving",
            received_bytes=len(self.received),
            pending_chunk=None,
        )

    def handle(self, req):
        path = req.url.path
        self.calls.append(path)
        assert req.url.host == "files.example.invalid"
        if req.method != "PATCH":
            assert req.headers["authorization"] == "Bearer " + TOKEN
        if path == "/healthz":
            value = dict(status="ok", application="flamoris-files", version=self.version)
        elif path == "/api/v1/exchange/usage":
            value = {"error": None} if self.usage_null_error else {}
        elif path == "/api/v1/transfers":
            value = dict(
                transport="files-https-binary-v1", available=self.direct, chunk_bytes=FILES_CHUNK
            )
        elif path.endswith("/files_upload_begin"):
            binding = json.loads(req.content)
            if self.binding is not None and binding != self.binding:
                return httpx.Response(409, json={"error": "operation_conflict"})
            self.binding = binding
            value = self.receipt()
        elif path == "/api/v1/transfers/upload":
            assert json.loads(req.content) == self.binding
            value = dict(
                direction="upload",
                file=self.binding,
                chunk_bytes=FILES_CHUNK,
                transfer_id=LEASE_ID,
                _transport=dict(
                    path="/api/v1/binary/" + LEASE_ID,
                    authorization="FilesTransfer " + LEASE,
                ),
            )
        elif path == "/api/v1/binary/" + LEASE_ID:
            assert req.headers["authorization"] == "FilesTransfer " + LEASE
            assert int(req.headers["upload-offset"]) == len(self.received)
            assert len(req.content) <= WRITE_CHUNK
            assert req.headers["x-files-chunk-sha256"] == (
                "sha256:" + hashlib.sha256(req.content).hexdigest()
            )
            self.received.extend(req.content)
            if self.break_patch:
                self.break_patch = False
                raise httpx.ReadError("simulated lost reply", request=req)
            value = self.receipt()
        elif path.endswith("/files_upload_finish"):
            assert bytes(self.received) == self.data
            self.committed = True
            value = self.receipt()
        elif path.endswith("/files_stat"):
            value = json.loads(req.content) | dict(
                sha256="sha256:" + ("0" * 64 if self.wrong_stat else self.sha),
                size_bytes=len(self.data),
            )
        elif path.endswith("/files_exchange_start"):
            assert self.committed
            binding = json.loads(req.content)
            assert binding["direction"] == "to_dropbox"
            assert binding["source"]["expected_sha256"] == "sha256:" + self.sha
            assert "exchange-keep-" in binding["source"]["path"]
            if self.exchange is not None:
                assert self.exchange == binding
            self.exchange = binding
            if self.break_exchange:
                self.break_exchange = False
                raise httpx.ReadError("simulated lost exchange reply", request=req)
            # Real Files 0.5.6 durable exchange receipts include error=None.
            value = dict(
                job_id=JOB, binding=binding, phase="queued", automatic_copy=False, error=None
            )
            value.update(self.exchange_response_update)
            return httpx.Response(self.exchange_http_status, json=value)
        else:
            raise AssertionError(path)
        return httpx.Response(200, json=value)

    async def run(self, *, actor=ACTOR, sha=None):
        return await export_asset(
            self.invoke,
            actor,
            ASSET,
            sha or self.sha,
            JOB,
            transport=httpx.MockTransport(self.handle),
        )


class ExportTests(unittest.IsolatedAsyncioTestCase):
    async def test_handoff_and_retry(self):
        fake = Fake()
        with patch.dict(os.environ, ENV):
            first = await fake.run()
            self.assertTrue(first["exchange_started"])
            self.assertEqual(first["phase"], "queued")
            self.assertNotIn(TOKEN, json.dumps(first))
            self.assertNotIn(LEASE, json.dumps(first))
            self.assertTrue((await fake.run())["exchange_started"])
        self.assertEqual(bytes(fake.received), fake.data)

    async def test_lost_patch_and_exchange_replies(self):
        fake = Fake()
        fake.break_patch = fake.break_exchange = True
        with patch.dict(os.environ, ENV):
            first = await fake.run()
            self.assertFalse(first["exchange_started"])
            self.assertEqual(first["stage"], "files_upload")
            self.assertEqual(len(fake.received), WRITE_CHUNK)
            second = await fake.run()
            self.assertEqual(second["stage"], "exchange_start")
            self.assertTrue(fake.committed)
            self.assertTrue((await fake.run())["exchange_started"])
        self.assertEqual(bytes(fake.received), fake.data)

    async def test_exchange_null_error_preserves_actual_phase(self):
        for phase in ("queued", "transferring", "verifying", "cloud_ready"):
            with self.subTest(phase=phase), patch.dict(os.environ, ENV):
                fake = Fake(10)
                fake.exchange_response_update = {"phase": phase}
                result = await fake.run()
                self.assertTrue(result["exchange_started"])
                self.assertEqual(result["phase"], phase)

    async def test_non_null_exchange_error_is_not_success(self):
        for error in ("quota_exceeded", "", False, 0, {}, []):
            with self.subTest(error=error), patch.dict(os.environ, ENV):
                fake = Fake(10)
                fake.exchange_response_update = {"error": error}
                result = await fake.run()
                self.assertFalse(result["exchange_started"])
                self.assertEqual(result["phase"], "unconfirmed")
                self.assertEqual(result["stage"], "exchange_start")
                self.assertEqual(result["reason"], "invalid_files_response")
                self.assertTrue(result["retry_same_job"])
                self.assertEqual(fake.calls.count("/api/v1/tools/files_exchange_start"), 1)

    async def test_null_exchange_error_does_not_bypass_receipt_binding(self):
        for override in (
            {"job_id": "different-job"},
            {"binding": {}},
            {"automatic_copy": True},
            {"phase": "unrecognized"},
        ):
            with self.subTest(override=override), patch.dict(os.environ, ENV):
                fake = Fake(10)
                fake.exchange_response_update = override
                result = await fake.run()
                self.assertFalse(result["exchange_started"])
                self.assertEqual(result["reason"], "exchange_binding_changed")

    async def test_null_error_does_not_bypass_http_status_or_other_endpoints(self):
        with patch.dict(os.environ, ENV):
            fake = Fake(10)
            fake.exchange_http_status = 409
            result = await fake.run()
            self.assertFalse(result["exchange_started"])
            self.assertEqual(result["reason"], "files_request_rejected")
            fake = Fake(10)
            fake.usage_null_error = True
            result = await fake.run()
            self.assertFalse(result["exchange_started"])
            self.assertEqual(result["stage"], "preflight")
            self.assertEqual(result["reason"], "invalid_files_response")
            self.assertIsNone(fake.exchange)

    async def test_unsigned_wrong_owner_and_changed_digest(self):
        fake = Fake(10)
        with patch.dict(os.environ, ENV):
            with self.assertRaises(ExportRejected):
                await fake.run(actor=None)
            fake.owner["subject"] = "another-client"
            with self.assertRaises(ExportRejected):
                await fake.run()
            fake.owner = vars(ACTOR).copy()
            with self.assertRaises(ExportRejected):
                await fake.run(sha="0" * 64)
        self.assertEqual(fake.calls, [])

    async def test_disabled_and_unreviewed_transport(self):
        fake = Fake(10)
        fake.direct = False
        with patch.dict(os.environ, ENV):
            self.assertEqual((await fake.run())["reason"], "direct_transport_unavailable")
            fake.version = "0.5.5"
            self.assertEqual((await fake.run())["reason"], "files_version_not_reviewed")
        self.assertNotIn("/api/v1/tools/files_upload_begin", fake.calls)

    async def test_chunk_size_used_as_total_is_rejected(self):
        fake = Fake(READ_CHUNK + 1)
        fake.wrong_source_size = True
        with patch.dict(os.environ, ENV):
            result = await fake.run()
        self.assertEqual(result["reason"], "invalid_asset_chunk")
        self.assertFalse(result["exchange_started"])
        self.assertEqual(len(fake.received), 0)
        self.assertIsNone(fake.exchange)

    async def test_corrupt_source_or_destination_never_starts_exchange(self):
        fake = Fake(10)
        fake.bad_chunk = True
        with patch.dict(os.environ, ENV):
            self.assertEqual((await fake.run())["reason"], "invalid_asset_chunk")
            self.assertEqual(len(fake.received), 0)
            fake.bad_chunk = False
            fake.wrong_stat = True
            self.assertEqual((await fake.run())["reason"], "files_destination_changed")
        self.assertIsNone(fake.exchange)


if __name__ == "__main__":
    unittest.main()
