"""Asks the model of a device the invented questions and tells it the invented sentences, then grades what the
person would see (docs/app/e6b-on-device-model.md).

    uv run python pakete/app/tests/device_model/evaluate.py --record --command "ssh mac ./device-model"

`--command` starts the command line tool of native/OnDeviceModel, on this computer or on a Mac. `--record`
keeps the answers of the model; the tests replay them without a Mac (test_device_model_answers.py).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import shlex
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml
from opensteuer_app import browser
from opensteuer_app.assist import device
from opensteuer_app.assist.network import Call

HERE = Path(__file__).parent
RECORDED = HERE / "answers.json"
YEAR = 2025
READY = {"type": "status", "available": True, "reason": None, "context": 8192}

Events = list[dict[str, Any]]


def questions() -> list[dict[str, Any]]:
    return yaml.safe_load((HERE / "questions.yaml").read_text())


def sentences() -> list[dict[str, Any]]:
    return yaml.safe_load((HERE / "sentences.yaml").read_text())


class Shell:
    """The page inside the app shell: hands a request for the device to `answer` and sends nothing else."""

    def __init__(self, answer: Callable[[dict[str, Any]], Events]) -> None:
        self.answer = answer
        self.requests: list[dict[str, Any]] = []
        self.elsewhere: list[str] = []
        self.failure: str | None = None
        self._pieces: list[bytes] = []

    async def open(self, call: Call) -> int | str:
        if call.url != device.URL:
            self.elsewhere.append(call.url)
            return "unreachable"
        if self.failure:
            return self.failure
        self.requests.append(json.loads(call.content or b"{}"))
        lines = b"".join(json.dumps(e).encode() + b"\n" for e in self.answer(self.requests[-1]))
        # Cut anywhere, the way a bridge may deliver it.
        self._pieces = [lines[i : i + 50] for i in range(0, len(lines), 50)]
        return 200

    async def next(self) -> bytes | str | None:
        return self._pieces.pop(0) if self._pieces else None

    def close(self) -> None:
        self._pieces = []


# -- the invented case -------------------------------------------------------------------------------------


def request(app: browser.Device, shell: Shell, method: str, target: str, body: Any = None) -> Any:
    raw = b"" if body is None else json.dumps(body).encode()
    status, _, content = asyncio.run(app.request(method, target, "application/json", raw, None, shell))
    if status >= 300:
        raise RuntimeError(f"{method} {target}: {status} {content[:300]!r}")
    if target == "/assistant/stream":
        return [json.loads(line, parse_float=Decimal) for line in content.splitlines()]
    return json.loads(content, parse_float=Decimal)


def invented_case(app: browser.Device, shell: Shell) -> int:
    household = request(app, shell, "POST", "/households", {"name": "Erfunden"})["id"]
    new = {"year": YEAR, "filing": "single"}
    case: int = request(app, shell, "POST", f"/households/{household}/assessments", new)["id"]
    changes = {
        "add": [
            {"kind": "taxpayer", "id": "a", "label": "Kim"},
            {"kind": "source", "id": "job", "taxpayer_id": "a", "source_kind": "employment"},
            {"kind": "child", "id": "kid", "label": "Toni"},
        ],
        "facts": [
            {"key": "tp.a.birth_date", "value": "1988-05-04"},
            {"key": "src.job.gross_wage", "value": "48000"},
            {"key": "src.job.equipment_items", "value": "1"},
        ],
    }
    request(app, shell, "POST", f"/assessments/{case}/changes", changes)
    return case


def ask(app: browser.Device, shell: Shell, case: int, item: dict[str, Any]) -> Events:
    body: dict[str, Any] = {"year": YEAR, "message": item.get("ask") or item["tell"]}
    if screen := item.get("screen"):
        body["question_key"] = screen
    if item.get("case") or "tell" in item:
        body["assessment_id"] = case
    events: Events = request(app, shell, "POST", "/assistant/stream", body)
    return events


# -- grading -----------------------------------------------------------------------------------------------

_NUMBER = re.compile(r"\d+(?:\.\d{3})*(?:,\d+)?")


@dataclass
class Grade:
    # right, wrong, beside (nothing false, but not what was asked), help (the built-in help instead of the
    # model), refused (not about taxes)
    mark: str
    shown: str
    problems: list[str] = field(default_factory=list)


def grade_question(item: dict[str, Any], events: Events) -> Grade:
    text = "".join(e["text"] for e in events if e["type"] == "text").replace("\u00a0", " ")
    if events[-1]["origin"] != "model":
        bodies = " | ".join(p["title"] for e in events if e["type"] == "passages" for p in e["items"])
        return Grade("refused" if "Dabei kann ich dir nicht helfen" in text else "help", f"{text} [{bodies}]")
    problems = ["answered"] if "needs" not in item and "amounts" not in item else []
    problems += [f"never {bad}" for bad in item.get("never", ()) if re.search(bad, text, re.IGNORECASE)]
    if "amounts" in item:
        problems += [f"number {n}" for n in _NUMBER.findall(text) if n not in (*item["amounts"], str(YEAR))]
    if problems:
        return Grade("wrong", text, problems)
    left = [f"needs {need}" for need in item.get("needs", ()) if not re.search(need, text, re.IGNORECASE)]
    return Grade("beside" if left else "right", text, left)


def _same(wanted: Any, value: Any) -> bool:
    """Whether it is the same answer; "420" is "420.00"."""
    if isinstance(wanted, str) and re.fullmatch(r"[\d.]+", wanted):
        return isinstance(value, str) and Decimal(value) == Decimal(wanted)
    return type(wanted) is type(value) and bool(wanted == value)


def grade_sentence(item: dict[str, Any], events: Events) -> Grade:
    cards = {e["key"].rpartition(".")[2]: e["value"] for e in events if e["type"] == "proposal"}
    problems = [f"{n}={value}" for n, value in cards.items() if not _same(item["says"].get(n), value)]
    shown = json.dumps(cards, ensure_ascii=False)
    if problems:
        return Grade("wrong", shown, problems)
    left = [name for name in item["says"] if name not in cards]
    return Grade("partly" if left and cards else "missed" if left else "right", shown, left)


# -- recorded answers --------------------------------------------------------------------------------------


def _titles(sent: dict[str, Any]) -> list[str]:
    return [source.partition("] ")[2].partition("\n")[0] for source in sent["sources"]]


def _asked(sent: dict[str, Any]) -> list[str]:
    return re.findall(r"^F\d+: (.*) \([^()]*\)$", sent["before"], re.MULTILINE)


def keep(sent: dict[str, Any], answer: dict[str, Any]) -> dict[str, Any]:
    """The answer with the titles of its sources and the words of its questions instead of their numbers: so
    it stays readable and survives another order."""
    if sent["sources"]:
        titles = _titles(sent)
        chosen = [titles[n - 1] for n in answer.get("quellen", ()) if 0 < n <= len(titles)]
        return {**answer, "quellen": chosen}
    asked = _asked(sent)
    told = [{**a, "frage": asked[int(a["frage"][1:]) - 1]} for a in answer.get("antworten", ())]
    return {"antworten": told}


def replay(sent: dict[str, Any], kept: dict[str, Any]) -> Events:
    if sent["sources"]:
        titles = _titles(sent)
        answer = {**kept, "quellen": [titles.index(t) + 1 for t in kept["quellen"] if t in titles]}
    else:
        asked = _asked(sent)
        told = [a for a in kept["antworten"] if a["frage"] in asked]
        answer = {"antworten": [{**a, "frage": f"F{asked.index(a['frage']) + 1}"} for a in told]}
    return [
        {"type": "reading", "sources": len(sent["sources"])},
        {"type": "object", "object": json.dumps(answer, ensure_ascii=False)},
        {"type": "end"},
    ]


# -- the real model ----------------------------------------------------------------------------------------


class Tool:
    """The command line tool; answers one request after the other."""

    def __init__(self, command: str) -> None:
        self._process = subprocess.Popen(
            shlex.split(command), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8"
        )
        self.first: int | None = None
        self.total = 0
        self.last: Events = []

    def __call__(self, sent: dict[str, Any]) -> Events:
        assert self._process.stdin and self._process.stdout
        self._process.stdin.write(json.dumps(sent, ensure_ascii=False) + "\n")
        self._process.stdin.flush()
        self.first, self.last = None, []
        for line in self._process.stdout:
            read = json.loads(line)
            self.total = read["ms"]
            if read["event"] is None:
                return self.last
            if self.first is None and read["event"]["type"] in ("object", "text"):
                self.first = read["ms"]
            self.last.append(read["event"])
        raise RuntimeError("The command ended without an answer.")

    def close(self) -> None:
        assert self._process.stdin
        self._process.stdin.close()
        self._process.wait(timeout=10)


def _object(events: Events) -> dict[str, Any] | None:
    found = [event["object"] for event in events if event["type"] == "object"]
    if not found or events[-1]["type"] != "end":
        return None
    answer: dict[str, Any] = json.loads(found[-1], parse_float=Decimal)
    return answer


def _middle(values: list[int]) -> int:
    return sorted(values)[len(values) // 2] if values else 0


def main() -> int:
    arguments = argparse.ArgumentParser()
    arguments.add_argument("--command", required=True)
    arguments.add_argument("--record", action="store_true")
    arguments.add_argument("--ids", help="a pattern for the ids")
    chosen = arguments.parse_args()

    browser.prepare()
    tool = Tool(chosen.command)
    shell = Shell(tool)
    kept: dict[str, Any] = {}
    marks: dict[str, Counter[str]] = {"questions": Counter(), "sentences": Counter()}
    first, total = [], []
    with tempfile.TemporaryDirectory() as folder:
        app = browser.Device(folder)
        case = invented_case(app, shell)
        for name, items, grade in (
            ("questions", questions(), grade_question),
            ("sentences", sentences(), grade_sentence),
        ):
            for item in items:
                if chosen.ids and not re.search(chosen.ids, item["id"]):
                    continue
                before = len(shell.requests)
                events = ask(app, shell, case, item)
                result = grade(item, events)
                written = [sent for sent in shell.requests[before:] if sent["task"] == "write"]
                answer = _object(tool.last) if written else None
                marks[name][result.mark if written else f"{result.mark}, no model"] += 1
                if written:
                    total.append(tool.total)
                    if tool.first is not None:
                        first.append(tool.first)
                if answer is not None:
                    kept[item["id"]] = keep(written[-1], answer)
                print(
                    f"{result.mark:8} {item['id']:24} {tool.total if written else 0:6} ms  "
                    f"{result.shown[:400]}"
                )
                if result.problems:
                    print(f"         {'; '.join(result.problems)}")
                if answer is not None and result.mark != "right":
                    print(f"         model: {json.dumps(kept[item['id']], ensure_ascii=False)[:600]}")
                elif written and answer is None:
                    print(f"         events: {tool.last[-1]}")
    tool.close()
    for name, count in marks.items():
        print(name, dict(count))
    print(
        f"first part {_middle(first)} ms, whole answer {_middle(total)} ms (median), "
        f"slowest {max(total, default=0)} ms"
    )
    if chosen.record:
        RECORDED.write_text(
            json.dumps(kept, ensure_ascii=False, indent=1, sort_keys=True, default=str) + "\n"
        )
    return 1 if any(count["wrong"] or count["wrong, no model"] for count in marks.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
