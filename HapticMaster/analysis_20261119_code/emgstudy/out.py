"""Everything the code writes goes through Writer, and only into the output folder (plan 3, 9.10).

Blind rule (plan 14, step 2): without the freeze commit a table that holds a number or a word of one setting, or one
that compares the two settings, is written without its rows: its title, its columns and one fixed note, nothing else.
Such a table is marked by_setting=True where it is made. What a blind run writes may not depend on a result in any
way: not through a cell, a row, a note, a title, or which files exist. So every such table is always written, its
title is fixed text, and anything made from the data sits in the rows or in the note, which a blind run drops.
"""
from __future__ import annotations

import csv
import io
import json
import math
import os

import numpy as np

from . import guard

HIDDEN = "hidden"
BLIND_NOTE = "Blind run: the rows of this table are not written."


class Table:
    """A table of the report. columns: names; rows: lists; by_setting: holds numbers or words of one setting, or a
    comparison of the two. title must be fixed text; note may hold text made from the data."""

    def __init__(self, name, title, columns, rows=None, by_setting=False, note=""):
        self.name, self.title, self.columns = name, title, list(columns)
        self.rows = [list(r) for r in (rows or [])]
        self.by_setting, self.note = by_setting, note

    def add(self, *row):
        self.rows.append(list(row))

    def hidden(self):
        """The same table for a blind run: no rows, and one fixed note in place of its own."""
        return Table(self.name, self.title, self.columns, [], True, BLIND_NOTE)


def fmt(v, digits=4):
    if v is None:
        return ""
    if isinstance(v, (bool, np.bool_)):
        return "yes" if v else "no"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        if not math.isfinite(float(v)):
            return "not defined"
        return ("%." + str(digits) + "g") % float(v)
    return str(v)


class Writer:
    def __init__(self, out_dir, blind=True, stamp=None, session_dirs=()):
        self.out_dir = guard.check_out_dir(out_dir, session_dirs)
        self.blind = bool(blind)
        self.stamp = dict(stamp or {})            # the freeze commit and the settings, put into every output file
        os.makedirs(self.out_dir, exist_ok=True)

    def path(self, *rel):
        p = os.path.abspath(os.path.join(self.out_dir, *rel))
        if not guard.inside(p, self.out_dir):
            raise guard.SealError("refused to write outside the output folder: %s" % p)
        for root in guard.DATA_ROOTS:
            if guard.inside(p, root):
                raise guard.SealError("refused to write into a data folder: %s" % p)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        return p

    def exists(self, *rel):
        return os.path.isfile(os.path.join(self.out_dir, *rel))

    def stamp_line(self):
        return "; ".join("%s: %s" % kv for kv in sorted(self.stamp.items()))

    def text(self, rel, text):
        with open(self.path(rel), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)

    def append(self, rel, text):
        """Adds to a file and never overwrites it (the record of the order of work, plan 14 step 5)."""
        with open(self.path(rel), "a", encoding="utf-8", newline="\n") as fh:
            fh.write(text)

    def json(self, rel, obj, by_setting=False):
        """Returns the text that was written."""
        if self.blind and by_setting:
            obj = HIDDEN + " (blind run)"
        text = json.dumps({"stamp": self.stamp, "data": obj}, indent=1, default=_plain)
        self.text(rel, text)
        return text

    def npz(self, rel, **arrays):
        np.savez_compressed(self.path(rel), **arrays)

    def table(self, folder, table):
        """One table as a .csv file; returns the table as it was written (without rows in a blind run if by_setting)."""
        t = table.hidden() if (self.blind and table.by_setting) else table
        buf = io.StringIO()
        buf.write("# %s\n# %s\n" % (t.title, self.stamp_line()))
        if t.note:
            buf.write("# %s\n" % t.note)
        wr = csv.writer(buf, lineterminator="\n")
        wr.writerow(t.columns)
        for r in t.rows:
            wr.writerow([fmt(v) for v in r])
        self.text(os.path.join(folder, t.name + ".csv"), buf.getvalue())
        return t


def markdown(t):
    lines = ["**%s**" % t.title, ""]
    if t.note:
        lines += [t.note, ""]
    lines.append("| " + " | ".join(str(c) for c in t.columns) + " |")
    lines.append("|" + "---|" * len(t.columns))
    for r in t.rows:
        lines.append("| " + " | ".join(fmt(v) for v in r) + " |")
    return "\n".join(lines) + "\n"


def _plain(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)
