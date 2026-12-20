"""Opt-in external Files ingress. The Controller owns all upload and input state."""

import asyncio
import base64
import hashlib
import hmac
import json
import os
import re

import httpx
from flamoris_generation_controller.contracts import CallerContext, ControllerError
from flamoris_generation_controller.inputs import MAX_JOB_BYTES, MAX_UPLOAD_BYTES
from flamoris_generation_controller.lora_training import MAX_SOURCES, source_role
from pydantic import BaseModel, ConfigDict, Field

from .lora_files import MIME


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    root_id: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")
    path: str = Field(min_length=1, max_length=1024)
    revision: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    sha256: str = Field(pattern=r"^sha256:[a-f0-9]{64}$")
    size_bytes: int = Field(gt=0, le=MAX_UPLOAD_BYTES)


def safe_path(path):
    return not re.search(r"[\\:\x00-\x1f\x7f]", path) and all(
        part and not part.startswith(".") and len(part.encode()) <= 240 for part in path.split("/")
    )


def plan(actor, sources):
    origin = os.getenv("FLAMORIS_FILES_ORIGIN", "")
    token = os.getenv("FLAMORIS_FILES_TOKEN", "")
    if (
        actor is None
        or not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", origin)
        or not re.fullmatch(r"[!-~]{32,512}", token)
        or not 1 <= len(sources) <= MAX_SOURCES
    ):
        raise ValueError()
    grants = json.loads(os.getenv("FLAMORIS_FILES_GRANTS", "[]"))
    if not isinstance(grants, list):
        raise ValueError()
    folders = set()
    for grant in grants:
        if not isinstance(grant, dict) or set(grant) != {"issuer", "subject", "root_id", "prefix"}:
            raise ValueError()
        if grant["issuer"] == actor.issuer and grant["subject"] == actor.subject:
            if not safe_path(grant["prefix"]):
                raise ValueError()
            folders.add((grant["root_id"], grant["prefix"] + "/"))
    items = [Source.model_validate(item) for item in sources]
    if sum(item.size_bytes for item in items) > MAX_JOB_BYTES:
        raise ValueError()
    for item in items:
        if (
            not safe_path(item.path)
            or item.path.rsplit(".", 1)[-1].lower() not in MIME
            or not any(root == item.root_id and item.path.startswith(p) for root, p in folders)
        ):
            raise ValueError()
    return origin, token, items


async def limited(response, limit):
    if "content-encoding" in response.headers:
        raise ValueError()
    data = bytearray()
    async for chunk in response.aiter_bytes():
        if len(data) + len(chunk) > limit:
            raise ValueError()
        data.extend(chunk)
    return data


async def download(client, token, source):
    binding = source.model_dump()
    async with client.stream(
        "POST",
        "/api/v1/transfers/download",
        json=binding,
        headers={"Authorization": "Bearer " + token},
    ) as response:
        if response.status_code != 200:
            raise ValueError()
        lease = json.loads(await limited(response, 65536))
    ticket = lease["_transport"]
    path = ticket["path"]
    auth = ticket["authorization"]
    if (
        lease["direction"] != "download"
        or lease["file"] != binding
        or not re.fullmatch(r"/api/v1/binary/[a-f0-9-]{36}", path)
        or path.split("/")[-1] != lease["transfer_id"]
        or not re.fullmatch(r"FilesTransfer [A-Za-z0-9_-]{43}", auth)
    ):
        raise ValueError()
    size = source.size_bytes
    etag = '"' + source.sha256 + '"'
    async with client.stream(
        "GET",
        path,
        headers={"Authorization": auth, "If-Match": etag, "Range": f"bytes=0-{size - 1}"},
    ) as response:
        if (
            response.status_code != 206
            or response.headers.get("etag") != etag
            or response.headers.get("x-files-sha256") != source.sha256
            or response.headers.get("content-range") != f"bytes 0-{size - 1}/{size}"
            or response.headers.get("content-length") != str(size)
        ):
            raise ValueError()
        data = await limited(response, size)
    if len(data) != size or "sha256:" + hashlib.sha256(data).hexdigest() != source.sha256:
        raise ValueError()
    return data


async def publish(invoke, client, token, key, source):
    expected = dict(
        size_bytes=source.size_bytes,
        sha256=source.sha256[7:],
        mime_type=MIME[source.path.rsplit(".", 1)[-1].lower()],
    )
    try:
        image = await invoke("inputs.get", {"input_id": key})
    except ValueError:
        image = None
    if image is None:
        data = await download(client, token, source)
        start = await invoke("inputs.upload.begin", dict(upload_id=key, **expected))
        offset = start["offset"]
        if start["upload_id"] != key or not 0 <= offset <= len(data):
            raise ValueError()
        while offset < len(data):
            chunk = data[offset : offset + 256 * 1024]
            wrote = await invoke(
                "inputs.upload.write",
                dict(
                    upload_id=key,
                    offset=offset,
                    data_base64=base64.b64encode(chunk).decode(),
                    chunk_sha256=hashlib.sha256(chunk).hexdigest(),
                ),
            )
            offset += len(chunk)
            if wrote != {"upload_id": key, "offset": offset}:
                raise ValueError()
        image = await invoke("inputs.upload.finish", {"upload_id": key})
    if image["input_id"] != key or any(image[k] != v for k, v in expected.items()):
        raise ValueError()


async def import_files(controller, actor, batch_id, sources, *, transport=None):
    origin, token, items = plan(actor, sources)
    context = CallerContext.external(actor)

    async def invoke(operation, args):
        return await controller.invoke(operation, args, context=context)

    parameters = {}
    async with httpx.AsyncClient(
        base_url=origin,
        trust_env=False,
        follow_redirects=False,
        timeout=10,
        headers={"Accept-Encoding": "identity"},
        transport=transport,
    ) as client:
        try:
            async with asyncio.timeout(45):
                for number, item in enumerate(items, 1):
                    # Recover the same private upload after a lost response, even on restart.
                    identity = json.dumps(
                        [
                            "files-v1",
                            origin,
                            actor.issuer,
                            actor.subject,
                            batch_id,
                            number,
                            item.model_dump(),
                        ],
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode()
                    key = hmac.new(token.encode(), identity, hashlib.sha256).hexdigest()[:32]
                    await publish(invoke, client, token, key, item)
                    parameters[source_role(number)] = key
        except (
            ValueError,
            KeyError,
            TypeError,
            OSError,
            TimeoutError,
            httpx.HTTPError,
            ControllerError,
            RecursionError,
        ):
            return {
                "complete": False,
                "failed_source": len(parameters) + 1,
                "parameters": parameters,
            }
    return {"complete": True, "parameters": parameters}
