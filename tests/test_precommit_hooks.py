"""Specify the two published pre-commit hook contracts without a YAML dependency."""

import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / ".pre-commit-hooks.yaml"


def _hooks() -> dict[str, dict[str, str]]:
    text = HOOKS.read_text(encoding="utf-8")
    blocks = re.split(r"(?m)^-\s+id:\s*", text)[1:]
    result = {}
    for block in blocks:
        name, _, body = block.partition("\n")
        fields = dict(re.findall(r"(?m)^\s+([a-z_]+):\s*([^\n]+)$", body))
        result[name.strip().strip("\"'")] = {
            key: value.strip().strip("\"'") for key, value in fields.items()
        }
    return result


def test_hook_ids() -> None:
    """Publish exactly the staged-file and manual whole-project hooks."""
    assert set(_hooks()) == {"pipeline-init-check", "pipeline-init-check-all"}


@pytest.mark.parametrize(
    ("hook", "fields"),
    [
        (
            "pipeline-init-check",
            {
                "name": "pipeline-init check",
                "language": "python",
                "entry": "pipeline-init check",
                "types_or": "[file, symlink]",
                "minimum_pre_commit_version": "3.2.0",
                "pass_filenames": "true",
                "stages": "[pre-commit]",
            },
        ),
        (
            "pipeline-init-check-all",
            {
                "language": "python",
                "entry": "pipeline-init check --all",
                "pass_filenames": "false",
                "always_run": "true",
                "stages": "[manual]",
                "minimum_pre_commit_version": "3.2.0",
            },
        ),
    ],
)
def test_hook_fields(hook: str, fields: dict[str, str]) -> None:
    """Use argv for staged files and no filenames for the manual scanner."""
    actual = _hooks()[hook]
    assert actual.items() >= fields.items()
    assert actual.get("name")
    if hook == "pipeline-init-check":
        assert actual.get("description") not in {None, "", "|", ">", "|-", ">-"}
    assert "--stdin" not in actual["entry"]
    assert "types" not in actual


@pytest.mark.parametrize("readme", ["README.md", "README.ja.md"])
def test_integration_documentation(readme: str) -> None:
    """Document setup, emergency removal, server limitations and safe input modes."""
    text = (ROOT / readme).read_text(encoding="utf-8")
    for required in (
        ".pre-commit-config.yaml",
        "https://github.com/nokgc333/pipeline-init",
        "rev: v1.0.1",
        "pipeline-init-check-all",
        "pre-commit run --hook-stage manual",
        "SKIP=pipeline-init-check git commit",
        "git commit --no-verify",
        "pre-commit uninstall",
        "NFR-001",
        "3.2.0",
        "language_version",
        "uvx pipeline-init@1.0.1",
        '--p4 "p4 -p <port> -u svc_pipeline"',
        'p4 -p <port> -u svc_pipeline "$@"',
        'uvx pipeline-init@1.0.1 "$@"',
        "%serverport%",
        "P4TICKETS",
        "--timeout",
        "examples/github-actions/pipeline-init.yml",
        "examples/perforce/submit_trigger.py",
        "--changelist %changelist%",
        "--depot-root //depot/game/",
        "--project-dir /opt/pipeline-project",
    ):
        assert required in text, required


def test_readme_integration_commands_match() -> None:
    """Keep the executable examples in the new bilingual sections identical."""
    commands = []
    for name in ("README.md", "README.ja.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        heading = re.search(r"(?mi)^## (?:Version control integration|バージョン管理.*)\s*$", text)
        assert heading is not None, f"Missing version-control integration section in {name}"
        section = re.split(r"(?m)^## ", text[heading.end() :], maxsplit=1)[0]
        blocks = re.findall(r"```(?:sh|bash|yaml)\n(.*?)```", section, flags=re.S)
        assert blocks, f"Missing integration commands in {name}"
        commands.append([re.sub(r"(?m)\s*#.*$", "", block).strip() for block in blocks])
    assert commands[0] == commands[1]


class _HtmlLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.targets: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attribute = {"a": "href", "img": "src"}.get(tag)
        target = dict(attrs).get(attribute) if attribute else None
        if target:
            self.targets.append(target)


def _readme_targets(text: str) -> list[str]:
    inline = re.findall(r"\[[^\]]+\]\([ \t]*(<[^>\n]+>|[^)\s]+)", text)
    references = re.findall(r"(?m)^ {0,3}\[(?!\^)[^\]\n]+\]:[ \t]*(<[^>\n]+>|[^\s]+)", text)
    html = _HtmlLinks()
    html.feed(text)
    return [
        target.removeprefix("<").removesuffix(">") for target in inline + references + html.targets
    ]


def _relative_readme_links(text: str) -> list[str]:
    return [
        target
        for target in _readme_targets(text)
        if not target.startswith("#") and urlsplit(target).scheme not in {"http", "https", "mailto"}
    ]


@pytest.mark.parametrize(
    "text",
    [
        "[guide](docs/guide.md)",
        '[guide][ref]\n\n[ref]: <docs/guide.md> "Full guide"',
        "<a href='docs/guide.md'>guide</a>",
        '<img alt="guide" src="docs/guide.md" />',
    ],
)
def test_readme_guard_detects_relative_targets(text: str) -> None:
    assert _relative_readme_links(text) == ["docs/guide.md"]


def test_readme_links_resolve_on_pypi() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert _readme_targets(text)
    assert not (relative := _relative_readme_links(text)), (
        f"PyPI does not resolve repo-relative README links: {relative}"
    )
