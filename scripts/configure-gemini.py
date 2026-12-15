#!/usr/bin/env python3
"""Configure an installed Generation MCP runtime.env before its managed update.

Run locally from a trusted checkout as root with python3 -I. The secret is
read only via a terminal. Docker administrators can read container environment
values. Never copy runtime.env or Docker inspection output into support requests.
"""

import argparse
import fcntl
import getpass
import http.client
import json
import os
import re
import secrets
import stat
import sys
import warnings
from pathlib import Path

KEY = "FLAMORIS_NANO_API_KEY"
FILE = "FLAMORIS_NANO_KEY_FILE"
IMAGES = "FLAMORIS_NANO_MONTHLY_CALLS"
VIDEOS = "FLAMORIS_OMNI_MONTHLY_CALLS"
ENV = "runtime.env"
LIMIT = 1024 * 1024
HOST = "generativelanguage.googleapis.com"


class ConfigError(Exception):
    """Only fixed messages may reach the terminal."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse's default diagnostics echo invalid values and unknown arguments.
        self.print_usage(sys.stderr)
        self.exit(2, "Invalid options. Use --help. Never pass a key on the command line.\n")


def count(value):
    if value == "unlimited":
        return value
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,3}|10000)", value):
        raise argparse.ArgumentTypeError("Expected unlimited or 0 through 10000")
    return int(value)


def arguments(argv):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--env-file", required=True, type=Path, help="Absolute config/runtime.env")
    parser.add_argument(
        "--image-calls",
        required=True,
        type=count,
        help="unlimited removes the cap, 0 disables images",
    )
    parser.add_argument(
        "--video-calls",
        required=True,
        type=count,
        help="unlimited removes the cap, 0 disables video",
    )
    parser.add_argument("--replace-key", action="store_true", help="Replace an existing inline key")
    parser.add_argument(
        "--check-models",
        action="store_true",
        help="GET enabled model metadata from Google before saving. Does not generate media.",
    )
    return parser.parse_args(argv)


def config_dir(path):
    if not path.is_absolute() or path.parts[-2:] != ("config", ENV) or ".." in path.parts:
        raise ConfigError("Expected an absolute path ending in config/runtime.env.")
    # Walk protected directories one component at a time without following links.
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open("/", flags)
    try:
        for part in path.parent.parts[1:]:
            child = os.open(part, flags, dir_fd=directory)
            os.close(directory)
            directory = child
            metadata = os.fstat(directory)
            if metadata.st_uid != 0 or metadata.st_mode & 0o022:
                raise ConfigError("Configuration path must be protected and owned by root.")
        return directory
    except BaseException:
        os.close(directory)
        raise


def parse(raw):
    if len(raw) > LIMIT or b"\x00" in raw:
        raise ConfigError("Invalid environment file size or content.")
    values = {}
    for line in raw.decode("utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        name, sep, value = line.partition("=")
        if not sep or not re.fullmatch(r"[A-Z][A-Z0-9_]*", name) or name in values:
            raise ConfigError("Expected unique literal KEY=value entries.")
        values[name] = value
    if not all(
        values.get(name)
        for name in ("FLAMORIS_WORKFLOW_DIR", "FLAMORIS_OUTPUT_DIR", "FLAMORIS_CONTROLLER_TOKEN")
    ):
        raise ConfigError("Expected a configured Generation MCP runtime environment.")
    return values


def prompt():
    if not sys.stdin.isatty():
        raise ConfigError("Run in a private interactive terminal to enter the key.")
    with warnings.catch_warnings():
        # Refuse getpass's echoed fallback even if the terminal fails mid-prompt.
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass("Gemini API key (hidden): ").strip()


def check_model(key, model):
    # HTTPSConnection verifies the server and neither follows redirects nor uses a proxy.
    connection = http.client.HTTPSConnection(HOST, timeout=12)
    try:
        connection.request("GET", "/v1beta/models/" + model, headers={"x-goog-api-key": key})
        reply = connection.getresponse()
        if reply.status == 200:
            data = reply.read(65537)
            if len(data) <= 65536 and json.loads(data).get("name") == "models/" + model:
                return
    except (OSError, http.client.HTTPException, ValueError, AttributeError, RecursionError):
        pass
    finally:
        connection.close()
    raise ConfigError("Google model metadata check failed. No settings were saved.")


def render(raw, args):
    values = parse(raw)
    updates = {IMAGES: str(args.image_calls), VIDEOS: str(args.video_calls)}
    key = values.get(KEY, "").strip()
    key_file = values.get(FILE, "").strip()
    if key_file:
        if not key_file.startswith("/") or key or args.replace_key or args.check_models:
            raise ConfigError("Check the existing file-based key. No inline changes are allowed.")
    elif args.image_calls or args.video_calls or args.replace_key:
        if not key or args.replace_key:
            key = updates[KEY] = prompt()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{16,1024}", key):
            raise ConfigError("Invalid key format. No changes made.")
        if args.check_models:
            if args.image_calls:
                check_model(key, "gemini-nano-banana-3")
            if args.video_calls:
                check_model(key, "gemini-omni-1.2-flash")

    # Preserve all unrelated bytes, including comments, ordering and line endings.
    lines = []
    for line in raw.splitlines(keepends=True):
        name = line.partition(b"=")[0].decode()
        if name in updates:
            newline = line[len(line.rstrip(b"\r\n")) :]
            line = f"{name}={updates.pop(name)}".encode() + newline
        lines.append(line)
    data = b"".join(lines)
    if updates:
        newline = b"\r\n" if b"\r\n" in raw else b"\n"
        if not data.endswith(b"\n"):
            data += newline
        data += b"".join(f"{k}={v}".encode() + newline for k, v in updates.items())
    parse(data)
    return data


def replace(directory, previous, data):
    temporary = ".runtime-" + secrets.token_hex(16)
    fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, "wb") as out:
            if os.fstat(fd).st_gid != previous.st_gid:
                os.fchown(fd, -1, previous.st_gid)
            os.fchmod(fd, 0o600)
            out.write(data)
            out.flush()
            os.fsync(fd)
        current = os.stat(ENV, dir_fd=directory, follow_symlinks=False)
        if not os.path.samestat(previous, current) or current.st_ctime_ns != previous.st_ctime_ns:
            raise ConfigError("Configuration changed during setup. Review it before continuing.")
        os.replace(temporary, ENV, src_dir_fd=directory, dst_dir_fd=directory)
    except BaseException:
        os.unlink(temporary, dir_fd=directory)
        raise
    os.fsync(directory)


def configure(args):
    if os.geteuid() != 0:
        raise ConfigError("Run as root on the Generation MCP host.")
    directory = config_dir(args.env_file)
    try:
        edit(directory, args)
    finally:
        os.close(directory)


def edit(directory, args):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(ENV, flags, dir_fd=directory), "rb") as source:
        fcntl.flock(source, fcntl.LOCK_EX | fcntl.LOCK_NB)
        info = os.fstat(source.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.geteuid()
            or info.st_nlink != 1
            or stat.S_IMODE(info.st_mode) != 0o600
        ):
            raise ConfigError("Expected a private root-owned regular file with mode 0600.")
        raw = source.read(LIMIT + 1)
        data = render(raw, args)
        if data != raw:
            replace(directory, info, data)


def main(argv=None):
    args = arguments(argv)
    try:
        configure(args)
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        return 1
    except (OSError, ValueError, EOFError, KeyboardInterrupt, getpass.GetPassWarning):
        print("Setup interrupted or storage unavailable. Check the configuration.", file=sys.stderr)
        return 1
    print(f"Google routes configured: images {args.image_calls}, video {args.video_calls}.")
    print("Apply with a managed container update. No service was restarted or media generated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
