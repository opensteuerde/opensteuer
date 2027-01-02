"""Builds the extension for Claude Desktop: dist/opensteuer.mcpb, for opensteuer installed with Docker.

    uv run python scripts/build-extension.py

An installed opensteuer builds the same one with its own command (page "Mit deinem KI-Assistenten
verbinden"). Check with the official tool: npx @anthropic-ai/mcpb info dist/opensteuer.mcpb
"""

from pathlib import Path

from opensteuer_app.connect import DOCKER_COMMAND, extension

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    icon = ROOT.joinpath("plugins", "opensteuer", ".claude-plugin", "icon.png").read_bytes()
    target = ROOT.joinpath("dist", "opensteuer.mcpb")
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(extension(DOCKER_COMMAND, icon))
    print(f"{target} ({target.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
