"""The services for the voice interview (docs/app/e5h-voice.md, "Adding a provider")."""

from __future__ import annotations

from opensteuer_app.assist.speech_providers.base import Adapter, Target
from opensteuer_app.assist.speech_providers.compatible import Compatible
from opensteuer_app.assist.speech_providers.fish import Fish, IncludedFish

__all__ = ["ADAPTERS", "Adapter", "Target"]

# The ids are those of the page (web/src/voice/providers).
ADAPTERS: dict[str, Adapter] = {"compatible": Compatible(), "fish": Fish(), "included": IncludedFish()}
