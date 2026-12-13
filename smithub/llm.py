"""Model calls, cached by prompt so a rerun does not ask again."""

import hashlib
import json
import os
import subprocess
import tempfile
import urllib.request
from pathlib import Path

SYSTEM = "You are a careful analyst. Answer only from the given data."


def ask(prompt, model, llm, cache_dir, check=None):
    """The model's answer to one prompt; llm is the "llm" section of the config. check, if given,
    raises on an unusable answer, which is then not cached."""
    key = hashlib.sha256(f"{llm['backend']}\n{model}\n{llm['thinking']}\n{prompt}".encode()).hexdigest()
    cached = Path(cache_dir) / f"{key}.txt"
    if cached.exists():
        return cached.read_text(encoding="utf-8")
    answer = BACKENDS[llm["backend"]](prompt, model, llm, Path(cache_dir))
    if not answer:
        raise RuntimeError(f"{model} returned an empty answer")
    if check:
        try:
            check(answer)
        except ValueError as error:
            raise RuntimeError(f"{model} returned an unusable answer ({error}): {answer[:300]}") from error
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(answer, encoding="utf-8")
    return answer


def api_key(llm):
    """The API key: from api_key_file if set, else from the environment variable api_key_env."""
    if llm.get("api_key_file"):
        return Path(llm["api_key_file"]).expanduser().read_text(encoding="utf-8").strip()
    return os.environ.get(llm["api_key_env"] or "", "")


def openai_compatible(prompt, model, llm, cache_dir):
    """POST /chat/completions on any OpenAI-compatible API. The key goes as "Bearer <key>" in
    api_key_header: Authorization for most APIs, another header for a proxy that keeps
    Authorization for the destination."""
    key = api_key(llm)
    body = {"model": model, "messages": [{"role": "system", "content": SYSTEM},
                                         {"role": "user", "content": prompt}]}
    if llm["thinking"]:
        body["reasoning_effort"] = llm["thinking"]
    headers = {"Content-Type": "application/json"}
    if key:
        headers[llm["api_key_header"]] = f"Bearer {key}"
    request = urllib.request.Request(llm["base_url"].rstrip("/") + "/chat/completions",
                                     data=json.dumps(body).encode(), headers=headers)
    with urllib.request.urlopen(request, timeout=llm["timeout_seconds"]) as response:
        return json.load(response)["choices"][0]["message"]["content"].strip()


def omp(prompt, model, llm, cache_dir):
    """The omp command line, with tools, context files and memory off."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    overlay = (cache_dir / "omp-no-memory.yml").resolve()
    overlay.write_text("memory:\n  backend: off\n")
    command = ["omp", "-p", "--model", model, "--no-tools", "--no-session", "--no-context-files", "--no-skills",
               "--no-rules", "--no-extensions", "--no-lsp", "--config", str(overlay), "--system-prompt", SYSTEM]
    if llm["thinking"]:
        command[4:4] = ["--thinking", llm["thinking"]]
    run = subprocess.run(command, input=prompt, capture_output=True, text=True, cwd=tempfile.gettempdir(),
                         timeout=llm["timeout_seconds"])
    if run.returncode:
        raise RuntimeError(f"omp {model} failed: {run.stderr[-500:]}")
    return "\n".join(line for line in run.stdout.splitlines()
                     if not line.startswith(("Warning:", "Working..."))).strip()


BACKENDS = {"openai": openai_compatible, "omp": omp}
