"""Read-only operator probe for Controller #37; prints only selected non-secret fields.

Run on the generation host with permission to inspect its existing Docker
container and read the mounted model store. Does not register, install, modify
configuration, restart, activate a runtime or submit a generation job.
"""

import argparse
import hashlib
import json
import os
import stat
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

NAMES = ("RealESRGAN_x4plus.pth", "realesr-animevideov3.pth")
CLASSES = ("LoadImage", "UpscaleModelLoader", "ImageUpscaleWithModel", "ImageScale", "SaveImage")


def digest(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= 1024**3:
            raise ValueError("model outside file/size bounds")
        checksum = hashlib.sha256()
        deadline = time.monotonic() + 30
        size = 0
        while part := os.read(fd, 1024 * 1024):
            size += len(part)
            if size > before.st_size or time.monotonic() > deadline:
                raise ValueError("model hash bound exceeded")
            checksum.update(part)
        after = os.fstat(fd)
        if (before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        ) or size != before.st_size:
            raise ValueError("model changed during probe")
        return {"size_bytes": size, "sha256": checksum.hexdigest()}
    finally:
        os.close(fd)


def probe(container):
    value = json.loads(
        subprocess.check_output(
            ["docker", "inspect", container], timeout=15, stderr=subprocess.DEVNULL
        )
    )[0]
    if (
        value.get("Config", {}).get("Labels", {}).get("org.opencontainers.image.title")
        != "flamoris-generation-mcp"
    ):
        raise ValueError("selected container is not the Generation application")
    env = dict(item.split("=", 1) for item in value["Config"].get("Env", []) if "=" in item)
    result = {
        "container": container,
        "running": value["State"]["Running"],
        "image": value["Image"],
        "nodes": json.loads(env.get("FLAMORIS_DECLARED_COMFY_NODES", "[]")),
        "input_root": env.get("FLAMORIS_COMFYUI_INPUT_ROOT"),
        "models": {},
        "mounts": [
            {"source": m["Source"], "target": m["Destination"], "writable": m["RW"]}
            for m in value.get("Mounts", [])
        ],
    }
    model_root = Path(env.get("FLAMORIS_MODEL_ROOT", "/data/models"))
    dirs = json.loads(env.get("FLAMORIS_MODEL_DIRS", "{}"))
    roots = [Path(p) for p in dirs.get("upscale_model", [str(model_root / "upscale_models")])]
    for name in NAMES:
        candidates = []
        for root in roots:
            mounts = [
                m for m in value.get("Mounts", []) if root.is_relative_to(Path(m["Destination"]))
            ]
            if not mounts:
                continue
            mount = max(mounts, key=lambda m: len(m["Destination"]))
            host_root = Path(mount["Source"]) / root.relative_to(Path(mount["Destination"]))
            path = host_root / name
            if path.is_file() and path.resolve().is_relative_to(host_root.resolve()):
                candidates.append(
                    {"path": str(path), "read_only_mount": not mount["RW"], **digest(path)}
                )
        result["models"][name] = candidates
    origin = env.get("FLAMORIS_COMFYUI_URL", "http://127.0.0.1:8188")
    url = urlsplit(origin)
    if (
        url.scheme not in {"http", "https"}
        or url.username
        or url.password
        or url.query
        or url.fragment
        or url.path not in {"", "/"}
    ):
        raise ValueError("ComfyUI must be an operator-configured HTTP origin")
    opener = build_opener(ProxyHandler({}))
    result["object_info"] = {}
    for cls in CLASSES:
        try:
            with opener.open(origin.rstrip("/") + "/object_info/" + cls, timeout=10) as response:
                raw = response.read(256 * 1024 + 1)
            if len(raw) > 256 * 1024:
                raise ValueError("object_info exceeds bound")
            spec = json.loads(raw)[cls]
            # No filesystem paths, arbitrary strings or full model catalogs in the receipt.
            required = spec.get("input", {}).get("required", {})
            result["object_info"][cls] = {
                "input_names": sorted(required),
                "output": spec.get("output"),
                "output_node": spec.get("output_node", False),
            }
            if cls == "UpscaleModelLoader":
                widget = required.get("model_name", [])
                choices = (
                    widget[0]
                    if widget and isinstance(widget[0], list)
                    else (widget[1].get("options", []) if len(widget) == 2 else [])
                )
                result["object_info"][cls]["target_models_available"] = [
                    n for n in NAMES if n in choices
                ]
        except Exception as exc:
            result["object_info"][cls] = {"error": type(exc).__name__}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--container", default="flamoris-generation-mcp")
    args = parser.parse_args()
    try:
        result = probe(args.container)
    except Exception as exc:
        raise SystemExit("Read-only probe failed: " + type(exc).__name__) from None
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
