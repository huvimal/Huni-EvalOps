"""Collect answers from a model or a Python function."""
from __future__ import annotations

import importlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from .suite import Suite, score


class TargetError(RuntimeError):
    pass


class Chat:
    """An OpenAI-compatible chat endpoint and a prompt file."""

    def __init__(self, model, base_url, api_key, prompt, temperature=0.0, max_tokens=300, retries=2, opener=urllib.request.urlopen):
        self.model, self.url, self.key, self.prompt = model, base_url.rstrip("/") + "/chat/completions", api_key, prompt
        self.temperature, self.max_tokens, self.retries, self.opener = temperature, max_tokens, retries, opener

    def __call__(self, text: str, sample: int) -> str:
        body = {"model": self.model, "temperature": self.temperature, "max_tokens": self.max_tokens, "seed": 815 + sample,
                "messages": [{"role": "system", "content": self.prompt}, {"role": "user", "content": text}]}
        reason = ""
        for attempt in range(self.retries + 1):
            if attempt:
                time.sleep(2 ** attempt)
            request = urllib.request.Request(self.url, json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
            try:
                with self.opener(request, timeout=300) as response:
                    return json.loads(response.read())["choices"][0]["message"]["content"] or ""
            except urllib.error.HTTPError as error:
                reason = f"HTTP {error.code}"
                if error.code not in (408, 429) and error.code < 500:
                    break
            except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
                reason = type(error).__name__
        raise TargetError(reason)

    def describe(self):
        return {"model": self.model, "prompt": self.prompt, "temperature": self.temperature, "max_tokens": self.max_tokens}


class Function:
    """A function in your own code, named as module:function."""

    def __init__(self, name):
        module, _, attribute = name.partition(":")
        sys.path.insert(0, os.getcwd())
        self.name, self.call = name, getattr(importlib.import_module(module), attribute)

    def __call__(self, text, sample):
        answer = self.call(text)
        return answer if isinstance(answer, str) else json.dumps(answer, ensure_ascii=False)

    def describe(self):
        return {"function": self.name}


def collect(suite: Suite, target, samples: int = 1, workers: int = 1) -> dict:
    """With several samples, a case passes if most of them pass."""
    def one(job):
        case, sample = job
        started = time.perf_counter()
        try:
            answer, error = target(case.input, sample), None
        except TargetError as problem:
            answer, error = None, str(problem)
        return {"answer": answer, "failed": score(case, answer), "seconds": round(time.perf_counter() - started, 3)} | ({"error": error} if error else {})
    jobs = [(case, s) for case in suite.cases for s in range(samples)]
    with ThreadPoolExecutor(workers) as pool:
        done = list(pool.map(one, jobs))
    results = {}
    for index, case in enumerate(suite.cases):
        mine = done[index * samples:(index + 1) * samples]
        results[case.id] = {"passed": sum(not s["failed"] for s in mine) * 2 > samples, "samples": mine}
    errors = sum("error" in s for s in done)
    if errors > len(done) * 0.02:
        # Failing the model for a broken connection would look like a regression.
        raise TargetError(f"{errors} of {len(done)} calls got no answer, so this run would not measure quality")
    return {"suite_sha256": suite.sha256, "target": target.describe(), "samples": samples, "created": datetime.now(UTC).isoformat(timespec="seconds"), "results": results}


def save(run: dict, path: str | Path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(run, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
