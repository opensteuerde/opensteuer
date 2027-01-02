"""The questions of questions.yaml against a real language model, with a key of your own.

    OPENSTEUER_ASSISTANT_PROVIDER=anthropic OPENSTEUER_ASSISTANT_MODEL=... \\
    OPENSTEUER_ASSISTANT_KEY_FILE=/path/to/key \\
    uv run python pakete/app/tests/assistant_eval/evaluate.py --group complex --budget 1 --price 1 5

Not part of the test run: it costs money and the answers differ from time to time. All questions are
invented, so nothing about a real person is sent. Stops when the budget is used up; `--price` is what the
provider takes for a million tokens read and written. The key is never shown.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from steuerkern.yaml_loader import load_file

sys.path.insert(0, str(Path(__file__).parents[1]))

from opensteuer_app import assistant
from opensteuer_app.api import create_app
from opensteuer_app.assist.providers import AnthropicMessages
from test_assistant_questions import QUESTIONS, judged

# A model says in its own words that it does not know or that it is not about taxes.
DECLINES = re.compile(
    r"nicht sicher|nicht zuständig|kann ich (?:dir )?nicht|nicht helfen|keine? Frage zur|nicht zur|nur bei"
)
MILLION = Decimal("0.000001")


class Meter:
    """Counts what the provider reports; only the Messages API tells it while it streams."""

    def __init__(self, price: list[Decimal]) -> None:
        self.read, self.written, self.price = 0, 0, price

    def watch(self, events: Iterator[Any]) -> Iterator[Any]:
        written = 0
        for event in events:
            if isinstance(event, dict):
                start = (
                    event.get("message", {}).get("usage", {}) if event.get("type") == "message_start" else {}
                )
                self.read += start.get("input_tokens", 0)
                written = event.get("usage", {}).get("output_tokens", written)
            yield event
        self.written += written

    @property
    def cost(self) -> Decimal:
        return (self.read * self.price[0] + self.written * self.price[1]) * MILLION


def _names(reply: dict[str, Any], place: str) -> bool:
    """Whether the answer or one of its sources names the section, whatever paragraph of it."""
    kind, number, *_, law = place.split()
    said = " ; ".join([reply["answer"], *(source["citation"] or "" for source in reply["sources"])])
    return re.search(rf"{kind} {re.escape(number)}\b[^;]*?{law}", said) is not None


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--group", action="append", help="a group of questions.yaml, repeatable; default: all"
    )
    parser.add_argument(
        "--law", action="store_true", help="the unseen questions of law_questions.yaml instead"
    )
    parser.add_argument("--every", type=int, default=1, help="only every n-th question")
    parser.add_argument("--budget", type=Decimal, required=True)
    parser.add_argument("--price", type=Decimal, nargs=2, required=True, metavar=("READ", "WRITTEN"))
    parser.add_argument("--show", action="store_true", help="print right answers as well")
    given = parser.parse_args()

    meter = Meter(given.price)
    read = AnthropicMessages.read
    AnthropicMessages.read = lambda self, events: read(self, meter.watch(events))  # type: ignore[method-assign]
    assistant.RATE_LIMIT_CALLS = 100_000
    groups = load_file(QUESTIONS)
    questions = [q for name in given.group or groups for q in groups[name]]
    if given.law:
        questions = load_file(QUESTIONS.parents[1].joinpath("law_questions.yaml"))["unseen"]
    questions = questions[:: given.every]
    right = asked = fallen_back = 0
    with TestClient(create_app("sqlite://"), base_url="http://localhost") as client:
        if not client.get("/assistant/status").json()["configured"]:
            raise SystemExit("No model is set up, see OPENSTEUER_ASSISTANT_* in docs/app/e5f-assistant.md.")
        for question in questions:
            if meter.cost >= given.budget:
                print(f"Budget reached after {asked} of {len(questions)} questions.")
                break
            body = {"year": int(question.get("year", 2025)), "message": question["ask"]}
            reply = client.post("/assistant", json=body).json()
            asked += 1
            if reply.get("notice"):
                fallen_back += 1
                print(f"NO MODEL  {question['ask'][:70]}: {reply['notice']}")
                continue
            faults = judged(reply["answer"], question)
            if given.law and not any(_names(reply, place) for place in question["law"]):
                faults.append(f"names none of {question['law']}")
            if question.get("unsure") and not DECLINES.search(reply["answer"]):
                faults.append("does not say that it is not sure")
            right += not faults
            if faults or given.show:
                print(
                    f"{'WRONG' if faults else 'right'}  {question['ask']}\n  {faults}\n  {reply['answer']}\n"
                )
    print(
        f"{right} of {asked} right, {fallen_back} without the model, {meter.cost:.3f} spent "
        f"({meter.read} tokens read, {meter.written} written)."
    )


if __name__ == "__main__":
    main()
