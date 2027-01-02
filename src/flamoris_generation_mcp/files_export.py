"""Opt-in Generation asset delivery to Files' existing upload/exchange authority."""

import asyncio
import base64
import hashlib
import json
import os
import re
import uuid

import httpx

MAX_FILE = 1024**3
READ_CHUNK = 256 * 1024
WRITE_CHUNK = 4 * 1024**2
FILES_CHUNK = 10 * 1024**2
UPLOAD_NAMESPACE = uuid.UUID("a39068b9-94bd-453f-9ec5-923747283a20")
ASSET_PATTERN = r"^[a-f0-9]{32}:[0-9]{3,6}$"
DIGEST_PATTERN = r"^[a-f0-9]{64}$"
JOB_PATTERN = r"^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$"


class ExportRejected(ValueError):
    """Fixed, credential-free rejection."""


def plan(actor):
    origin = os.getenv("FLAMORIS_FILES_EXPORT_ORIGIN", "")
    token = os.getenv("FLAMORIS_FILES_EXPORT_TOKEN", "")
    if (
        actor is None
        or not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", origin)
        or not re.fullmatch(r"[!-~]{32,512}", token)
    ):
        raise ExportRejected("export_disabled_or_forbidden")
    try:
        grants = json.loads(os.getenv("FLAMORIS_FILES_EXPORT_GRANTS", "[]"))
        if not isinstance(grants, list) or len(grants) > 64:
            raise ValueError()
        matches = []
        for grant in grants:
            if (
                not isinstance(grant, dict)
                or set(grant) != {"issuer", "subject", "root_id", "prefix"}
                or any(not isinstance(v, str) for v in grant.values())
                or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", grant["root_id"])
                or not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", grant["prefix"])
                or len(grant["prefix"]) > 600
                or len(grant["prefix"].split("/")) > 30
                or any(len(p) > 240 for p in grant["prefix"].split("/"))
            ):
                raise ValueError()
            if (grant["issuer"], grant["subject"]) == (actor.issuer, actor.subject):
                matches.append(grant)
        if len(matches) != 1:
            raise ValueError()
    except (ValueError, TypeError, RecursionError):
        raise ExportRejected("export_disabled_or_forbidden") from None
    return origin, token, matches[0]


def digest(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


async def request(client, method, path, auth, **kwargs):
    async with client.stream(method, path, headers=auth, **kwargs) as response:
        if response.status_code != 200 or "content-encoding" in response.headers:
            raise ExportRejected("files_request_rejected")
        data = bytearray()
        async for chunk in response.aiter_bytes(chunk_size=65536):
            if len(data) + len(chunk) > 256 * 1024:
                raise ExportRejected("invalid_files_response")
            data.extend(chunk)
        result = json.loads(data)
        if not isinstance(result, dict):
            raise ExportRejected("invalid_files_response")
        # Files 0.5.6 exchange receipts carry a nullable job error field, even
        # when admission succeeded. Keep all other response checks fail-closed.
        if "error" in result and not (
            method == "POST"
            and path == "/api/v1/tools/files_exchange_start"
            and result["error"] is None
        ):
            raise ExportRejected("invalid_files_response")
        return result


def require_binding(receipt, binding):
    if any(receipt.get(k) != v for k, v in binding.items()):
        raise ExportRejected("files_binding_changed")


async def read_chunk(invoke, asset_id, sha256, offset, length, size):
    chunks = bytearray()
    end = offset + length
    while offset < end:
        count = min(READ_CHUNK, end - offset)
        result = await invoke(
            "assets.read",
            dict(asset_id=asset_id, sha256=sha256, offset=offset, length=count),
        )
        # Validate the encoded length before decoding. No whole-file buffering.
        encoded = result["data_base64"]
        if not isinstance(encoded, str) or len(encoded) != 4 * ((count + 2) // 3):
            raise ExportRejected("invalid_asset_chunk")
        raw = base64.b64decode(encoded, validate=True)
        if (
            len(raw) != count
            or result.get("asset_id") != asset_id
            or result.get("sha256") != sha256
            or result.get("offset") != offset
            or result.get("size_bytes") != size
            or result.get("next_offset") != offset + count
            or result.get("eof") is not (offset + count == size)
            or result.get("chunk_sha256") != digest(raw)[7:]
        ):
            raise ExportRejected("invalid_asset_chunk")
        chunks.extend(raw)
        offset += count
    return bytes(chunks)


async def export_asset(invoke, actor, asset_id, sha256, job_id, *, transport=None):
    """Retry only the same bound UUID; Files owns every durable transfer receipt."""
    origin, token, grant = plan(actor)
    if (
        not re.fullmatch(ASSET_PATTERN, asset_id)
        or not re.fullmatch(DIGEST_PATTERN, sha256)
        or not re.fullmatch(JOB_PATTERN, job_id)
    ):
        raise ExportRejected("invalid_export_request")

    # The selected immutable digest must match a verified, actor-owned asset.
    prepared = await invoke("assets.prepare", {"asset_id": asset_id})
    owner = prepared.get("external_provenance")
    size, filename = prepared.get("size_bytes"), prepared.get("filename")
    if (
        not isinstance(owner, dict)
        or (owner.get("issuer"), owner.get("subject")) != (actor.issuer, actor.subject)
        or prepared.get("asset_id") != asset_id
        or prepared.get("sha256") != sha256
        or prepared.get("materialized") is not True
        or prepared.get("transfer_version") != 1
        or prepared.get("chunk_bytes") != READ_CHUNK
        or type(size) is not int
        or not 1 <= size <= MAX_FILE
        or not isinstance(filename, str)
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", filename)
    ):
        raise ExportRejected("asset_not_owned_or_changed")

    # Fixed keep namespace opts this handoff out of automatic-copy cleanup in Files.
    # Including the asset ID binds an upload UUID even if two assets have equal bytes.
    leaf = f"exchange-keep-{job_id}-{asset_id.replace(':', '-')}-{filename}"
    location = dict(root_id=grant["root_id"], path=f"{grant['prefix']}/{leaf}")
    binding = dict(
        **location,
        upload_id=str(uuid.uuid5(UPLOAD_NAMESPACE, job_id)),
        size_bytes=size,
        sha256="sha256:" + sha256,
        expected_sha256=None,
    )
    exchange = dict(
        job_id=job_id,
        direction="to_dropbox",
        source=dict(kind="local", **location, expected_sha256=binding["sha256"]),
        destination=None,
    )
    public = dict(
        job_id=job_id,
        asset_id=asset_id,
        size_bytes=size,
        sha256=sha256,
        files_sha256=binding["sha256"],
        files_location=location,
    )
    auth = {"Authorization": "Bearer " + token}
    stage = "preflight"
    async with httpx.AsyncClient(
        base_url=origin,
        trust_env=False,
        follow_redirects=False,
        timeout=30,
        headers={"Accept-Encoding": "identity"},
        transport=transport,
    ) as client:

        async def call(name, args):
            return await request(client, "POST", "/api/v1/tools/" + name, auth, json=args)

        try:
            # No implicit cloud cleanup/ack, provider retry, or legacy transfer fallback.
            async with asyncio.timeout(45):
                health = await request(client, "GET", "/healthz", auth)
                if health != {
                    "status": "ok",
                    "application": "flamoris-files",
                    "version": "0.5.6",
                }:
                    raise ExportRejected("files_version_not_reviewed")
                await request(client, "GET", "/api/v1/exchange/usage", auth)
                capabilities = await request(client, "GET", "/api/v1/transfers", auth)
                if (
                    capabilities.get("transport") != "files-https-binary-v1"
                    or capabilities.get("available") is not True
                    or capabilities.get("chunk_bytes") != FILES_CHUNK
                ):
                    raise ExportRejected("direct_transport_unavailable")
                stage = "files_upload"
                receipt = await call("files_upload_begin", binding)
                require_binding(receipt, binding)
                phase = receipt.get("phase")
                if phase == "receiving":
                    offset = receipt.get("received_bytes")
                    if type(offset) is not int or not 0 <= offset <= size:
                        raise ExportRejected("invalid_files_progress")
                    pending = receipt.get("pending_chunk")
                    if offset < size:
                        lease = await request(
                            client, "POST", "/api/v1/transfers/upload", auth, json=binding
                        )
                        target = lease["_transport"]
                        path, authorization = target["path"], target["authorization"]
                        if (
                            lease.get("direction") != "upload"
                            or lease.get("file") != binding
                            or lease.get("chunk_bytes") != FILES_CHUNK
                            or not re.fullmatch(r"/api/v1/binary/[a-f0-9-]{36}", path)
                            or path.rsplit("/", 1)[-1] != lease.get("transfer_id")
                            or not re.fullmatch(r"FilesTransfer [A-Za-z0-9_-]{43}", authorization)
                        ):
                            raise ExportRejected("invalid_files_lease")
                        while offset < size:
                            length = min(WRITE_CHUNK, size - offset)
                            if pending is not None:
                                length = pending.get("size_bytes")
                                if (
                                    pending.get("offset") != offset
                                    or type(length) is not int
                                    or not 0 < length <= min(WRITE_CHUNK, size - offset)
                                ):
                                    raise ExportRejected("invalid_pending_chunk")
                            raw = await read_chunk(invoke, asset_id, sha256, offset, length, size)
                            checksum = digest(raw)
                            if pending is not None and pending.get("sha256") != checksum:
                                raise ExportRejected("pending_chunk_changed")
                            reply = await request(
                                client,
                                "PATCH",
                                path,
                                {
                                    "Authorization": authorization,
                                    "Content-Type": "application/octet-stream",
                                    "Content-Length": str(length),
                                    "Upload-Offset": str(offset),
                                    "X-Files-Chunk-SHA256": checksum,
                                },
                                content=raw,
                            )
                            require_binding(reply, binding)
                            offset += length
                            if (
                                reply.get("phase") != "receiving"
                                or reply.get("received_bytes") != offset
                            ):
                                raise ExportRejected("invalid_files_progress")
                            pending = None
                elif phase not in {"copying", "publishing", "published", "committed"}:
                    raise ExportRejected("files_upload_not_resumable")
                stage = "files_publish"
                final = await call("files_upload_finish", {"upload_id": binding["upload_id"]})
                require_binding(final, binding)
                if final.get("phase") != "committed":
                    raise ExportRejected("files_publication_incomplete")
                stat = await call("files_stat", location)
                require_binding(stat, location)
                if (
                    stat.get("sha256") != binding["sha256"]
                    or stat.get("size_bytes") != size
                    or stat.get("peer_id") is not None
                ):
                    raise ExportRejected("files_destination_changed")
                stage = "exchange_start"
                result = await call("files_exchange_start", exchange)
                if (
                    result.get("job_id") != job_id
                    or result.get("binding") != exchange
                    or result.get("automatic_copy") is not False
                    or result.get("phase")
                    not in {
                        "queued",
                        "transferring",
                        "verifying",
                        "cloud_ready",
                        "acknowledged",
                        "cleaned",
                        "failed",
                        "aborted",
                        "cleanup_conflict",
                    }
                ):
                    raise ExportRejected("exchange_binding_changed")
                # Never present a queued/failed/unknown exchange as delivered.
                return public | {"exchange_started": True, "phase": result["phase"]}
        except (
            ExportRejected,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            OSError,
            TimeoutError,
            httpx.HTTPError,
            RecursionError,
        ) as exc:
            reason = str(exc) if isinstance(exc, ExportRejected) else "transfer_interrupted"
            return public | {
                "exchange_started": False,
                "phase": "unconfirmed",
                "stage": stage,
                "reason": reason,
                "retry_same_job": True,
            }
