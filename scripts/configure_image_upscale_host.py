"""Operator-only setup of the bounded Real-ESRGAN image slice.

No downloads, inference, journal edits or GPU lifecycle operations. Default is
a read-only plan. --apply preserves the current image/runtime bindings, keeps
backups, and changes only the two upscale configuration keys and model references.
"""

import argparse
import copy
import fcntl
import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import stat
import tempfile
import time
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

APP = "flamoris-generation-mcp"
NODES = ("UpscaleModelLoader", "ImageUpscaleWithModel", "ImageScale")
MODELS = {
    "RealESRGAN_x4plus.pth": "4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1",
    "realesr-animevideov3.pth": "b8a8376811077954d82ca3fcf476f1ac3da3e8a68a4f4d71363008000a18b75d",
}
POLICY = "FLAMORIS_DECLARED_COMFY_NODES"
APPROVALS = "FLAMORIS_IMAGE_UPSCALE_MODELS"


class SetupError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise SetupError(message)


def digest(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        require(
            stat.S_ISREG(before.st_mode) and 0 < before.st_size <= 1024**3,
            "model_file_or_size_invalid",
        )
        checksum, count, deadline = hashlib.sha256(), 0, time.monotonic() + 30
        while part := os.read(fd, 1024 * 1024):
            count += len(part)
            require(count <= before.st_size and time.monotonic() <= deadline, "model_read_bound")
            checksum.update(part)
        after = os.fstat(fd)
        current = path.stat()

        def fields(s):
            return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)

        require(
            fields(before) == fields(after) == fields(current) and count == before.st_size,
            "model_changed_during_read",
        )
        return checksum.hexdigest()
    finally:
        os.close(fd)


def env_map(lines):
    result = {}
    for line in lines:
        key, separator, value = line.partition("=")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        require(
            separator and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) is not None,
            "unsupported_environment_line",
        )
        result[key] = value
    return result


def copy_model(source, destination):
    """Bound the private temporary copy even if the source changes after preflight."""
    descriptor = os.open(source.resolve(), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as reader:
        info = os.fstat(reader.fileno())
        require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= 1024**3, "copy_source_invalid")
        total, deadline = 0, time.monotonic() + 30
        while part := reader.read(1024 * 1024):
            total += len(part)
            require(total <= info.st_size and time.monotonic() <= deadline, "model_copy_bound")
            destination.write(part)
        require(total == info.st_size, "copy_source_changed")


def merge_environment(raw, live):
    require(len(raw) <= 512 * 1024, "environment_too_large")
    lines = raw.decode("utf-8").splitlines(keepends=True)
    stored = env_map(raw.decode("utf-8").splitlines())
    for key, default in ((POLICY, []), (APPROVALS, {})):
        if key in stored:
            require(
                json.loads(stored[key] or json.dumps(default))
                == json.loads(live.get(key) or json.dumps(default)),
                "pending_upscale_config_change",
            )
    nodes = json.loads(live.get(POLICY) or "[]")
    approvals = json.loads(live.get(APPROVALS) or "{}")
    require(isinstance(nodes, list) and all(type(n) is str for n in nodes), "invalid_node_policy")
    require(isinstance(approvals, dict), "invalid_approval_map")
    nodes = list(dict.fromkeys([*nodes, *NODES]))
    approvals = {
        **approvals,
        **{
            "upscale_model:" + name: {"native_scale": 4, "sha256": value}
            for name, value in MODELS.items()
        },
    }
    updates = {
        POLICY: json.dumps(nodes, separators=(",", ":")),
        APPROVALS: json.dumps(approvals, sort_keys=True, separators=(",", ":")),
    }
    remaining, output = set(updates), []
    for line in lines:
        key = line.partition("=")[0]
        if key in updates:
            if key in remaining:
                output.append(key + "=" + updates[key] + "\n")
                remaining.remove(key)
        else:
            output.append(line)
    if remaining and output and not output[-1].endswith("\n"):
        output[-1] += "\n"
    output.extend(key + "=" + updates[key] + "\n" for key in sorted(remaining))
    return "".join(output).encode(), updates


class Engine:
    def __init__(self):
        self.prefix = ""
        version = self.request("GET", "/version")["ApiVersion"]
        require(re.fullmatch(r"[0-9]+\.[0-9]+", version) is not None, "invalid_engine_version")
        self.prefix = "/v" + version

    def request(self, method, path, payload=None, statuses=(200, 201, 204, 304)):
        connection = http.client.HTTPConnection("localhost", timeout=120)
        connection.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connection.sock.settimeout(120)
        connection.sock.connect("/var/run/docker.sock")
        try:
            body = json.dumps(payload).encode() if payload is not None else None
            connection.request(
                method, self.prefix + path, body, {"Content-Type": "application/json"}
            )
            response = connection.getresponse()
            raw = response.read(2 * 1024**2 + 1)
            require(
                response.status in statuses and len(raw) <= 2 * 1024**2,
                "docker_request_failed_" + str(response.status),
            )
            return json.loads(raw) if raw else {}
        finally:
            connection.close()

    def inspect(self, identity):
        return self.request("GET", "/containers/" + quote(identity, safe="") + "/json")

    def stop(self, identity):
        self.request("POST", "/containers/" + quote(identity, safe="") + "/stop?t=30")

    def rename(self, identity, name):
        self.request(
            "POST",
            "/containers/" + quote(identity, safe="") + "/rename?name=" + quote(name, safe=""),
        )

    def start(self, identity):
        self.request("POST", "/containers/" + quote(identity, safe="") + "/start")

    def create(self, payload):
        return self.request("POST", "/containers/create?name=" + APP, payload)["Id"]


def http_json(url, data=None, token=None):
    parsed = urlsplit(url)
    require(
        parsed.scheme in {"http", "https"} and not parsed.username and not parsed.password,
        "invalid_operator_http_url",
    )
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(
        url, data=json.dumps(data).encode() if data is not None else None, headers=headers
    )
    with build_opener(ProxyHandler({})).open(request, timeout=10) as response:
        raw = response.read(512 * 1024 + 1)
    require(len(raw) <= 512 * 1024, "http_metadata_too_large")
    return json.loads(raw)


def container_payload(original, updates, nonce):
    config = copy.deepcopy(original["Config"])
    require(
        config.get("Labels", {}).get("org.opencontainers.image.title") == APP, "wrong_application"
    )
    require(
        config.get("Labels", {}).get("org.opencontainers.image.version") == "1.4.0",
        "expected_generation_1_4_0",
    )
    require(original["HostConfig"].get("NetworkMode") == "host", "expected_retained_host_network")
    require(not original["HostConfig"].get("AutoRemove"), "auto_remove_not_supported")
    require(not original["HostConfig"].get("ContainerIDFile"), "container_id_file_not_supported")
    require(
        all(m["Type"] == "bind" for m in original.get("Mounts", [])),
        "only_existing_bind_mounts_supported",
    )
    live = env_map(config.get("Env", []))
    config["Env"] = [key + "=" + value for key, value in {**live, **updates}.items()]
    config["Image"] = original["Image"]
    config["Labels"] = {**config.get("Labels", {}), "net.flamoris.image-upscale-setup": nonce}
    return {**config, "HostConfig": copy.deepcopy(original["HostConfig"])}


def host_path(original, container_path):
    path = Path(container_path)
    matches = [m for m in original["Mounts"] if path.is_relative_to(Path(m["Destination"]))]
    require(bool(matches), "path_not_in_existing_bind_mount")
    mount = max(matches, key=lambda m: len(m["Destination"]))
    return Path(mount["Source"]) / path.relative_to(Path(mount["Destination"]))


def atomic_bytes(path, data, mode, uid, gid):
    fd, temporary = tempfile.mkstemp(prefix=".upscale-", dir=path.parent)
    with os.fdopen(fd, "wb") as stream:
        os.fchmod(stream.fileno(), mode)
        os.fchown(stream.fileno(), uid, gid)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def no_active_reservation(output):
    path = output / "job-authority/active.json"
    require(not path.parent.is_symlink(), "invalid_reservation_directory")
    if not path.exists() and not path.is_symlink():
        return True
    require(
        path.is_file() and not path.is_symlink() and path.stat().st_size <= 1024**2,
        "invalid_active_reservation",
    )
    value = json.loads(path.read_bytes())
    return value == {"active": None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-source", type=Path, required=True)
    parser.add_argument("--catalog-root", type=Path, required=True)
    parser.add_argument("--environment-file", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    phase, new_id, renamed, started, lock_fd = "preflight", None, False, False, None
    source_backups = []
    engine, original, backup, environment, raw, environment_stat = (
        None,
        None,
        None,
        None,
        None,
        None,
    )
    nonce = uuid4().hex[:16]
    old_name = APP + "-before-upscale-" + nonce
    try:
        require(os.geteuid() == 0, "operator_root_required")
        require(
            all(
                p.is_absolute()
                for p in (args.model_source, args.catalog_root, args.environment_file)
            ),
            "absolute_operator_paths_required",
        )
        environment = args.environment_file
        require(environment.is_file() and not environment.is_symlink(), "environment_not_regular")
        environment_stat = environment.stat()
        require(
            environment_stat.st_uid == 0 and not environment_stat.st_mode & 0o077,
            "environment_must_be_private_root_file",
        )
        require(environment_stat.st_size <= 512 * 1024, "environment_too_large")
        raw = environment.read_bytes()
        engine = Engine()
        original = engine.inspect(APP)
        require(original["State"]["Running"], "generation_not_running")
        live = env_map(original["Config"].get("Env", []))
        updated, updates = merge_environment(raw, live)
        payload = container_payload(original, updates, nonce)
        canonical = (
            host_path(original, live.get("FLAMORIS_MODEL_ROOT", "/data/models")) / "upscale_models"
        )
        require(args.catalog_root.resolve() == canonical.resolve(), "catalog_root_mismatch")
        require(
            args.model_source.resolve() != canonical.resolve(), "source_and_catalog_must_differ"
        )
        model_dirs = json.loads(live.get("FLAMORIS_MODEL_DIRS") or "{}")
        expected_root = str(
            Path(live.get("FLAMORIS_MODEL_ROOT", "/data/models")) / "upscale_models"
        )
        require(
            model_dirs.get("upscale_model", [expected_root]) == [expected_root],
            "unexpected_upscale_model_root",
        )
        output = host_path(original, live.get("FLAMORIS_OUTPUT_DIR", "/data/outputs"))
        port = int(live.get("FLAMORIS_HTTP_PORT", "8765"))
        require(1 <= port <= 65535, "invalid_generation_port")
        base = "http://127.0.0.1:" + str(port)
        token = live.get("FLAMORIS_CONTROLLER_TOKEN")
        require(bool(token), "controller_credential_missing")
        comfy = live.get("FLAMORIS_COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
        parsed = urlsplit(comfy)
        require(
            parsed.path in {"", "/"} and not parsed.query and not parsed.fragment,
            "comfy_origin_required",
        )
        # /healthz is liveness only; the authenticated domain operation owns readiness/activity.
        status = http_json(base + "/api/v1/generation/system.health", {}, token)
        require(
            status.get("healthy") is True
            and status.get("busy") is False
            and not status.get("active_job_id")
            and no_active_reservation(output),
            "generation_not_idle",
        )
        require(
            status.get("version") == "1.4.0"
            and status.get("managed_input_support", {}).get("ready") is True,
            "existing_generation_not_ready",
        )
        queue = http_json(comfy + "/queue")
        require(
            queue.get("queue_running") == [] and queue.get("queue_pending") == [], "comfy_not_idle"
        )
        for name, expected in MODELS.items():
            require(
                digest((args.model_source / name).resolve()) == expected,
                "source_model_digest_mismatch",
            )
            target = canonical / name
            if target.exists() or target.is_symlink():
                require(
                    not target.is_symlink() and digest(target) == expected,
                    "existing_catalog_model_mismatch",
                )
        print(
            json.dumps(
                {
                    "status": "plan_validated",
                    "model_names": list(MODELS),
                    "add_nodes": list(NODES),
                    "bindings_preserved": True,
                }
            )
        )
        if not args.apply:
            return 0
        lock_fd = os.open(
            environment.parent / ".image-upscale-setup.lock",
            os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW,
            0o600,
        )
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(
            environment.read_bytes() == raw and engine.inspect(APP)["Id"] == original["Id"],
            "operator_state_changed",
        )
        status = http_json(base + "/api/v1/generation/system.health", {}, token)
        require(
            status.get("busy") is False and not status.get("active_job_id"),
            "generation_became_active",
        )
        require(no_active_reservation(output), "generation_became_active")
        backup = environment.parent / ("image-upscale-backup-" + nonce)
        backup.mkdir(mode=0o700)
        atomic_bytes(
            backup / "runtime.env", raw, 0o600, environment_stat.st_uid, environment_stat.st_gid
        )
        atomic_bytes(
            backup / "container.json",
            json.dumps(original).encode(),
            0o600,
            environment_stat.st_uid,
            environment_stat.st_gid,
        )
        phase = "stop_original"
        engine.stop(original["Id"])
        require(no_active_reservation(output), "reservation_appeared_during_stop")
        queue = http_json(comfy + "/queue")
        require(
            queue.get("queue_running") == [] and queue.get("queue_pending") == [],
            "comfy_became_active",
        )
        phase = "models"
        canonical.mkdir(parents=True, exist_ok=True, mode=0o755)
        required_bytes = sum(
            (args.model_source / n).stat().st_size for n in MODELS if not (canonical / n).exists()
        )
        require(
            shutil.disk_usage(canonical).free >= required_bytes + 128 * 1024**2,
            "model_disk_reserve",
        )
        for name, expected in MODELS.items():
            source, target = args.model_source / name, canonical / name
            if not target.exists():
                fd, temporary = tempfile.mkstemp(prefix=".upscale-", dir=canonical)
                with os.fdopen(fd, "wb") as stream:
                    copy_model(source, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
                    os.fchmod(stream.fileno(), 0o644)
                require(digest(Path(temporary)) == expected, "copied_model_digest_mismatch")
                os.link(temporary, target)
                os.unlink(temporary)  # Only this unpublished temporary duplicate.
            require(digest(target) == expected, "catalog_model_changed")
            if source.is_symlink() and source.resolve() == target.resolve():
                continue
            require(digest(source.resolve()) == expected, "source_model_changed")
            saved = source.with_name(source.name + ".flamoris-backup-" + nonce)
            os.rename(source, saved)
            source_backups.append((source, saved, target))
            source.symlink_to(target)
        info = http_json(comfy + "/object_info/UpscaleModelLoader")["UpscaleModelLoader"]
        widget = info["input"]["required"]["model_name"]
        choices = widget[0] if isinstance(widget[0], list) else widget[1].get("options", [])
        require(set(MODELS) <= set(choices), "comfy_cannot_see_shared_models")
        phase = "configure"
        atomic_bytes(
            environment,
            updated,
            stat.S_IMODE(environment_stat.st_mode),
            environment_stat.st_uid,
            environment_stat.st_gid,
        )
        engine.rename(original["Id"], old_name)
        renamed = True
        phase = "create_replacement"
        new_id = engine.create(payload)
        phase = "start_replacement"
        engine.start(new_id)
        started = True
        deadline = time.monotonic() + 90
        while True:
            try:
                status = http_json(base + "/api/v1/generation/system.health", {}, token)
                if (
                    status.get("healthy")
                    and status.get("version") == "1.4.0"
                    and status.get("managed_input_support", {}).get("ready")
                ):
                    break
            except (OSError, ValueError, http.client.HTTPException):
                status = None  # Startup connection failures are retried within this deadline.
            require(time.monotonic() < deadline, "replacement_health_timeout")
            time.sleep(2)
        models = http_json(
            base + "/api/v1/generation/models.list", {"kind": "upscale_model"}, token
        )
        require(
            set(MODELS) <= {m["name"] for m in models.get("models", [])}, "catalog_models_missing"
        )
        inspected = engine.inspect(new_id)
        require(inspected["Image"] == original["Image"], "replacement_image_changed")
        require(
            inspected["HostConfig"] == original["HostConfig"],
            "replacement_runtime_bindings_changed",
        )
        print(
            json.dumps(
                {
                    "status": "configured",
                    "version": status["version"],
                    "managed_input_ready": True,
                    "models": MODELS,
                    "backup_directory": str(backup),
                    "retained_container": old_name,
                    "model_backups": [str(saved) for _, saved, _ in source_backups],
                },
                indent=2,
            )
        )
        return 0
    except (Exception, KeyboardInterrupt) as exc:  # noqa: BLE001 - redact operator boundary errors
        # Never print HTTP/engine responses, environment values or tracebacks.
        reason = str(exc) if isinstance(exc, SetupError) else type(exc).__name__
        recovery = "not_needed"
        if original is not None and backup is not None:
            try:
                require(no_active_reservation(output), "active_or_unknown_reservation_keep_current")
                # Rename may have succeeded even if its HTTP acknowledgement was lost.
                original_name = engine.inspect(original["Id"])["Name"]
                require(
                    original_name in {"/" + APP, "/" + old_name},
                    "original_name_changed_keep_evidence",
                )
                renamed = original_name == "/" + old_name
                if new_id is None and renamed:
                    try:
                        found = engine.inspect(APP)
                        require(
                            found["Config"]
                            .get("Labels", {})
                            .get("net.flamoris.image-upscale-setup")
                            == nonce,
                            "unrecognized_replacement_keep_current",
                        )
                        new_id = found["Id"]
                    except SetupError as error:
                        require(str(error) == "docker_request_failed_404", str(error))
                if new_id is not None:
                    engine.stop(new_id)
                    require(no_active_reservation(output), "active_reservation_after_stop")
                    engine.rename(new_id, APP + "-failed-upscale-" + nonce)
                if renamed:
                    engine.rename(original["Id"], APP)
                atomic_bytes(
                    environment,
                    raw,
                    stat.S_IMODE(environment_stat.st_mode),
                    environment_stat.st_uid,
                    environment_stat.st_gid,
                )
                for source, saved, target in reversed(source_backups):
                    require(
                        (not source.exists() and not source.is_symlink())
                        or (source.is_symlink() and source.resolve() == target.resolve()),
                        "model_reference_changed_keep_evidence",
                    )
                    os.replace(saved, source)
                engine.start(original["Id"])
                require(engine.inspect(original["Id"])["State"]["Running"], "original_not_running")
                require(engine.inspect(APP)["Id"] == original["Id"], "original_name_not_restored")
                recovery = "original_restored"
            except (Exception, KeyboardInterrupt):  # noqa: BLE001 - preserve uncertain recovery state
                recovery = "manual_reconciliation_required_no_journals_removed"
        print(
            json.dumps(
                {
                    "status": "failed",
                    "phase": phase,
                    "reason": reason,
                    "recovery": recovery,
                    "replacement_started": started,
                }
            )
        )
        return 1
    finally:
        if lock_fd is not None:
            os.close(lock_fd)


if __name__ == "__main__":
    raise SystemExit(main())
