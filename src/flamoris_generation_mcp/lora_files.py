"""Client-side transfer between authorized Files and Generation MCP sessions."""

import re
from uuid import uuid4

from flamoris_generation_controller.inputs import MAX_JOB_BYTES, MAX_UPLOAD_BYTES
from flamoris_generation_controller.lora_training import MAX_SOURCES, source_role

MIME = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}
# Leave room for Base64 expansion and the signed Hub envelope (256 KiB total).
CHUNK = 180 * 1024


async def prepare_lora_files(files, generation, sources):
    """Return workflows.build parameters. Callbacks return structured MCP results.

    Supply pinned Files stat records in crop source order. No job submission,
    credentials, local filesystem access, URL handling or binary logging here.
    """
    if not isinstance(sources, list) or not 1 <= len(sources) <= MAX_SOURCES:
        raise ValueError("Select 1 to 32 Files images")
    plan = []
    for source in sources:
        path = source["path"]
        mime = MIME.get(path.rsplit(".", 1)[-1].lower())
        size = source["size_bytes"]
        revision = source["revision"]
        digest = source["sha256"]
        if (
            not mime
            or type(size) is not int
            or not 0 < size <= MAX_UPLOAD_BYTES
            or not isinstance(revision, str)
            or not revision
            or not isinstance(digest, str)
            or not re.fullmatch("sha256:[0-9a-f]{64}", digest)
        ):
            raise ValueError("Invalid Files image metadata (PNG, JPEG or WebP, at most 8 MiB each)")
        plan.append(
            (dict(root_id=source["root_id"], path=path, revision=revision), size, digest[7:], mime)
        )

    if sum(item[1] for item in plan) > MAX_JOB_BYTES:
        raise ValueError("LoRA inputs exceed 128 MiB in total")

    parameters = {}
    for number, (ref, size, digest, mime) in enumerate(plan, 1):
        key = uuid4().hex
        start = await generation(
            "inputs.upload.begin",
            dict(upload_id=key, size_bytes=size, sha256=digest, mime_type=mime),
        )
        if start["upload_id"] != key or start["offset"] != 0:
            raise ValueError("Unexpected upload session")
        for offset in range(0, size, CHUNK):
            length = min(CHUNK, size - offset)
            part = await files("files.read", dict(**ref, offset=offset, length=length))
            if (
                part["revision"] != ref["revision"]
                or part["offset"] != offset
                or part["size_bytes"] != length
                or part["eof"] != (offset + length == size)
                or not re.fullmatch("sha256:[0-9a-f]{64}", part["chunk_sha256"])
            ):
                raise ValueError("Files revision or chunk mismatch")
            # The Generation endpoint validates each chunk and the final file before publication.
            written = await generation(
                "inputs.upload.write",
                dict(
                    upload_id=key,
                    offset=offset,
                    data_base64=part["data_base64"],
                    chunk_sha256=part["chunk_sha256"][7:],
                ),
            )
            if written["upload_id"] != key or written["offset"] != offset + length:
                raise ValueError("Unconfirmed upload chunk")
        image = await generation("inputs.upload.finish", dict(upload_id=key))
        if (
            image["input_id"] != key
            or image["sha256"] != digest
            or image["size_bytes"] != size
            or image["mime_type"] != mime
        ):
            raise ValueError("Managed image identity mismatch")
        parameters[source_role(number)] = key
    return parameters
