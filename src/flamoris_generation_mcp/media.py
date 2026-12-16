"""Authenticated Studio delegation. No browser cookies, files or caller-selected destinations."""

import json
import os
import re

import httpx


async def delegate(actor, action, payload, transport=None):
    endpoint = os.getenv("FLAMORIS_STUDIO_MEDIA_ORIGIN", "")
    token = os.getenv("FLAMORIS_STUDIO_MEDIA_TOKEN", "")
    if (
        actor is None
        or not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?", endpoint)
        or not re.fullmatch(r"[!-~]{32,512}", token)
    ):
        raise ValueError()
    body = json.dumps(
        {
            "actor": {"issuer": actor.issuer, "subject": actor.subject},
            "action": action,
            "payload": payload,
        },
        allow_nan=False,
        ensure_ascii=False,
    ).encode()
    if len(body) > 32768:
        raise ValueError()
    async with httpx.AsyncClient(
        transport=transport, trust_env=False, timeout=120, follow_redirects=False
    ) as client:
        async with client.stream(
            "POST",
            endpoint + "/internal/v1/studio/media",
            content=body,
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
                "Accept-Encoding": "identity",
            },
        ) as response:
            if response.status_code != 200 or "content-encoding" in response.headers:
                raise ValueError()
            data = bytearray()
            async for chunk in response.aiter_bytes(16384):
                data.extend(chunk)
                if len(data) > 65536:
                    raise ValueError()
            result = json.loads(data)
            if not isinstance(result, dict) or set(result) - {
                "id",
                "name",
                "kind",
                "size_bytes",
                "sha256",
                "mime_type",
                "items",
                "draft",
                "preview",
                "state",
                "assets",
                "executionId",
                "error",
            }:
                raise ValueError()
            return result
