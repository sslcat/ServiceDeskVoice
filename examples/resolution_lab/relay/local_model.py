"""CPU-only local adapter adapted from sslcat/ModelLab at 8b3829b. See MODEL_NOTICE.md."""

import hashlib
import json
import math
import os
import secrets
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib import error, request

WEIGHT_SHA = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
LETTERS = "ABCD"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf8")).hexdigest()


def verify_weights(path: Path):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != WEIGHT_SHA:
        raise ValueError("Unexpected model hash")


def api_client(port, key):
    # Never forward a prompt through a proxy. Only this child and port are used.
    client = request.build_opener(request.ProxyHandler({}))

    def call(endpoint, payload=None, timeout=25):
        req = request.Request(
            f"http://127.0.0.1:{port}/{endpoint}",
            data=None if payload is None else json.dumps(payload).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + key,
            },
        )
        with client.open(req, timeout=timeout) as response:
            return json.load(response)

    return call


@contextmanager
def local_server(binary: Path, model: Path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    key = secrets.token_hex(32)
    api = api_client(port, key)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "local-auth"
        path.write_text(key + "\n", encoding="ascii")
        args = [
            str(binary.resolve()),
            "-m",
            str(model.resolve()),
            "--offline",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "-ngl",
            "0",
            "-t",
            "4",
            "-tb",
            "4",
            "-c",
            "1024",
            "-np",
            "1",
            "--no-ui",
            "--no-slots",
            "--no-mmproj",
            "--cache-ram",
            "0",
            "--api-key-file",
            str(path),
        ]
        safe_env = {
            k: v
            for k, v in os.environ.items()
            if k.upper()
            in {
                "PATH",
                "SYSTEMROOT",
                "WINDIR",
                "TEMP",
                "TMP",
                "TMPDIR",
                "LD_LIBRARY_PATH",
            }
        }
        with tempfile.TemporaryFile() as log:
            proc = subprocess.Popen(
                args,
                cwd=tmp,
                env=safe_env,
                stdout=log,
                stderr=log,
                stdin=subprocess.DEVNULL,
            )
            try:
                deadline = time.monotonic() + 45
                while True:
                    if proc.poll() is not None:
                        raise RuntimeError(
                            f"Server exited with {proc.returncode}. Check standalone version and flags."
                        )
                    try:
                        if api("health", timeout=1).get("status") == "ok":
                            break
                    except (error.URLError, TimeoutError):
                        pass
                    if time.monotonic() > deadline:
                        raise TimeoutError("Model readiness timed out")
                    time.sleep(0.2)
                yield api
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()


def classify(api, text):
    started = time.perf_counter_ns()
    result = api(
        "completion",
        {
            "prompt": text,
            "grammar": "root ::= [ABCD]",
            "n_predict": 1,
            "temperature": 0,
            "seed": 812,
            "cache_prompt": False,
            "stream": False,
        },
    )
    elapsed = (time.perf_counter_ns() - started) / 1e6
    letter = result["content"]
    ms = float(result["timings"]["prompt_ms"])
    n = int(result["timings"]["prompt_n"])
    if (
        len(letter) != 1
        or letter not in LETTERS
        or result["tokens_predicted"] != 1
        or result.get("truncated")
        or not math.isfinite(ms)
        or ms < 0
        or not 0 < n < 1024
    ):
        raise ValueError("Unusable prediction or timing")
    return {
        "letter": letter,
        "promptTokens": n,
        "promptMs": round(ms, 3),
        "roundtripMs": round(elapsed, 3),
        "promptHash": sha(text),
    }
