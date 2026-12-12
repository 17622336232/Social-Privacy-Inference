"""One request per fresh process or stateless HTTP exchange. Never auto-retry."""
import http.client
import os
import shlex
import subprocess
from urllib.parse import urlsplit

from .protocol import encode, v3


def endpoint_parts(endpoint):
    parsed = urlsplit(endpoint)
    if (parsed.scheme not in ("http", "https") or not parsed.hostname or
            parsed.username is not None or parsed.password is not None or
            parsed.query or parsed.fragment or not parsed.path.strip("/")):
        raise ValueError("use a complete endpoint URL without credentials, query or fragment")
    if parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("use HTTPS outside localhost")
    return parsed


def settings(backend, model, endpoint, command, timeout):
    if not model.strip() or timeout < 1:
        raise ValueError("model is required and timeout must be positive")
    if bool(command) != (backend == "command") or bool(endpoint) != (backend == "http"):
        raise ValueError("use --command for command only, --endpoint for http only")
    if backend == "http":
        endpoint_parts(endpoint)
    argv = shlex.split(command) if command else []
    if backend == "command" and not argv:
        raise ValueError("empty command")
    return {"backend": backend, "model": model, "endpoint": endpoint, "argv": argv, "timeout": timeout}


def invoke(config, request):
    if config["backend"] == "demo":
        from .mock import respond
        return encode(respond(request))
    if config["backend"] == "command":
        result = subprocess.run(config["argv"], input=encode(request), capture_output=True,
                                timeout=config["timeout"], check=False, shell=False)
        if result.returncode:
            raise ValueError(f"adapter exit {result.returncode}. Check your adapter separately.")
        return result.stdout
    if config["backend"] != "http":
        raise ValueError("manual mode uses next and import")
    url = endpoint_parts(config["endpoint"])
    cls = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
    conn = cls(url.hostname, url.port, timeout=config["timeout"])
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("CLUELINK_API_KEY"):
        headers["Authorization"] = "Bearer " + key
    body = {"model": config["model"], "messages": [{"role": "user", "content": request["prompt"]}],
            "stream": False}
    try:
        conn.request("POST", url.path, body=encode(body), headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"HTTP {response.status}. No redirects or retries.")
        result = v3.decode(response.read(4_000_000))
    finally:
        conn.close()
    choice = result["choices"][0]
    if choice.get("finish_reason") in ("length", "content_filter"):
        raise ValueError("incomplete model output: " + choice["finish_reason"])
    content = choice["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        raise ValueError("expected choices[0].message.content as nonempty text")
    return content.encode("utf-8")
