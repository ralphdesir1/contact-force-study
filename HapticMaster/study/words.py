"""Loads words.md: every word said or shown, with its source. A DRAFT source marks words nobody has approved yet."""
from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "words.md")
FIELDS = ("say", "do", "tv")


@dataclass(frozen=True)
class Entry:
    key: str
    say: tuple
    do: tuple
    tv: tuple
    source: str
    draft: bool


class Words:
    def __init__(self, entries: dict):
        self._entries = entries

    def get(self, key: str) -> Entry:
        if key not in self._entries:
            raise KeyError("no words for key %r" % key)
        return self._entries[key]

    def keys(self) -> list:
        return list(self._entries)

    def tv_lines(self) -> list:
        """Every TV text, for the fit test (a text may hold line breaks)."""
        return [line for e in self._entries.values() for line in e.tv]


def _text(line: str) -> str:
    return line.replace("\\n", "\n")


def load(path: str | None = None) -> Words:
    """One block per key: '## key', then 'source:' (required) and any of say:, do:, tv:. Lines before the first heading
    that are '#' comments or an HTML comment, and blank lines, are ignored. Anything else is an error."""
    path = path or DEFAULT_PATH
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    blocks, cur, in_comment = {}, None, False
    for n, raw in enumerate(lines, 1):
        line = raw.strip()
        if in_comment:
            in_comment = "-->" not in line
            continue
        if line.startswith("<!--"):
            in_comment = "-->" not in line
            continue
        if not line:
            continue
        if line.startswith("## "):
            cur = line[3:].strip()
            if not cur or cur in blocks:
                raise ValueError("%s line %d: empty or repeated key %r" % (path, n, cur))
            blocks[cur] = {"source": None, "say": [], "do": [], "tv": []}
            continue
        if line.startswith("#"):
            if cur is None:
                continue
            raise ValueError("%s line %d: a comment inside a block" % (path, n))
        if cur is None:
            raise ValueError("%s line %d: text before the first key" % (path, n))
        name, sep, value = line.partition(":")
        value = value.strip()
        if not sep or name not in ("source",) + FIELDS:
            raise ValueError("%s line %d: unknown field in %r" % (path, n, line))
        if name == "source":
            blocks[cur]["source"] = value
        else:
            blocks[cur][name].append(_text(value))
    entries = {}
    for key, b in blocks.items():
        if not b["source"]:
            raise ValueError("%s: key %r has no source" % (path, key))
        entries[key] = Entry(key=key, say=tuple(b["say"]), do=tuple(b["do"]), tv=tuple(b["tv"]), source=b["source"],
                             draft=b["source"] == "DRAFT")
    return Words(entries)
