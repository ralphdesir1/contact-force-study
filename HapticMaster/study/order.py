"""The order table (code to orders) and the drawn list of steps for one code (PLAN section 5)."""
from __future__ import annotations

import csv
import dataclasses
import os
from dataclasses import dataclass

import settings

DEFAULT_TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ORDER_TABLE.csv")


@dataclass(frozen=True)
class Row:
    code: str
    kind: str       # "participant", "pilot", "rehearsal"
    main: str       # "ABBA" or "BAAB"; A is help off, B is help on (protocol Appendix C)
    free: str       # "off-on" or "on-off": the free job's two rounds


@dataclass(frozen=True)
class RoundSpec:
    kind: str       # feel, learn, first, teach, main, weight_warmup, weight, free, extra
    help: bool
    weight: bool
    length_s: float
    beat: bool
    strips: str     # "both", "patch" (the free job) or "none" (the feel round: the bare pipe, protocol 5.0)
    show_number: bool
    question: bool
    rest_s: float
    group: int | None
    index_in_group: int | None
    analysed: bool  # main, weight, free and the first-try pair (protocol 5, O43: beside the main result, not mixed into
                    # it); the feel, learn and teaching rounds, the warm-up and extra rounds are not
    setting: str    # "off" or "on"


@dataclass(frozen=True)
class Step:
    nr: int
    kind: str       # checks, words, round, chat, group_start, tlx, break, zero_check, end
    part: str       # sit, feel, learn, first, teach, main, weight, free, end
    words: str
    round: RoundSpec | None
    round_nr: int | None
    minutes: float
    cut_rank: int | None


def load_table(path: str | None = None) -> dict:
    with open(path or DEFAULT_TABLE, newline="", encoding="utf-8") as f:
        return {r["code"]: Row(r["code"], r["kind"], r["main"], r["free"]) for r in csv.DictReader(f)}


def _setting(letter: str) -> str:
    return "on" if letter == "B" else "off"


def build_steps(row: Row, weight_cleared: bool, quick: bool = False, one_of_each: bool = False) -> list:
    q = settings.QUICK
    m = settings.MINUTES
    steps = []
    counter = {"round": 0}

    def add(kind, part, words="", spec=None, minutes=0.0, cut_rank=None):
        rnd = None
        if spec is not None:
            counter["round"] += 1
            rnd = counter["round"]
        steps.append(Step(nr=len(steps) + 1, kind=kind, part=part, words=words, round=spec, round_nr=rnd,
                          minutes=minutes, cut_rank=cut_rank))

    def spec(kind, setting, group=None, idx=None, weight=None, rest=None):
        free = kind == "free"
        feel = kind == "feel"                           # protocol 5.0: the count-in, then no beat; the bare pipe
        warm = kind == "weight_warmup"
        # the tool weight: the weight block, and the free job's first pair (Ralph, 12 November, after the pilot)
        heavy = kind in ("weight", "weight_warmup") if weight is None else weight
        if quick:
            length = q["free_max_s"] if free else q["warmup_s"] if warm else q["length_s"]
            rest = q["rest_s"]
        else:
            length = settings.FREE_MAX_S if free else settings.WEIGHT_WARMUP_S if warm else settings.ROUND_S
            if rest is None:
                rest = settings.rest_after(kind, heavy)  # 10, 15 or 30 s (Ralph, 12 November, after the pilot)
        if feel:                                        # 5.0: the count-in, then 60 s (Ralph, 12 November)
            length = (length if quick else settings.FEEL_S) + settings.COUNT_IN * 60.0 / settings.TEMPO_PER_MIN
        return RoundSpec(kind=kind, help=setting == "on", weight=heavy, length_s=length,
                         beat=not (free or feel), strips="patch" if free else "none" if feel else "both",
                         show_number=kind == "learn",
                         question=kind in ("main", "weight"), rest_s=rest, group=group, index_in_group=idx,
                         analysed=kind in ("first", "main", "weight", "free"), setting=setting)

    def minutes_of(kind):
        return {"feel": m["round_feel"], "learn": m["round_practice"], "first": m["round_practice"],
                "teach": m["round_practice"],
                "extra": m["round_practice"], "main": m["round_main"], "weight": m["round_main"],
                "weight_warmup": m["round_warmup"], "free": m["round_free"]}[kind]

    def rnd(kind, setting, part, **kw):
        s = spec(kind, setting, kw.pop("group", None), kw.pop("idx", None), kw.pop("weight", None), kw.pop("rest", None))
        add("round", part, spec=s, minutes=minutes_of(kind), **kw)

    def last_round_rests():
        """No rest after the session's last round: the end chat follows (12 November, after the pilot)."""
        if quick:
            return steps
        k = max(i for i, s in enumerate(steps) if s.kind == "round")
        steps[k] = dataclasses.replace(steps[k], round=dataclasses.replace(steps[k].round, rest_s=settings.REST_NONE_S))
        return steps

    add("checks", "sit", "checks.start")
    add("words", "sit", "sit.down", minutes=m["sit"])
    main = [_setting(c) for c in row.main]
    free = row.free.split("-")

    if one_of_each:
        rnd("feel", "off", "feel")
        rnd("learn", "off", "learn")
        rnd("main", "off", "main")
        rnd("main", "on", "main")
        if weight_cleared:
            rnd("weight", "on", "weight")
            rnd("free", "on", "free", weight=True)      # the free job with the tool weight (12 November)
        rnd("free", "on", "free")
        add("end", "end", "end.done")
        return last_round_rests()

    add("words", "feel", "feel.intro")                  # protocol 5.0 (Ralph, 12 November): feel the pipe first
    rnd("feel", "off", "feel")
    add("words", "learn", "learn.intro")
    rnd("learn", "off", "learn")
    rnd("learn", "off", "learn")
    add("words", "first", "first.intro")
    rnd("first", "off", "first")
    rnd("first", "on", "first")
    add("chat", "first", "first.ask_change")
    add("words", "teach", "teach.sentence")
    rnd("teach", "on", "teach")
    rnd("teach", "on", "teach")
    add("words", "main", "main.intro")                  # protocol 5.6: before the main part
    n_group = settings.ROUNDS_PER_GROUP                 # two (Ralph, 12 November, after the pilot); no main round is cut
    for g, setting in enumerate(main, 1):
        add("group_start", "main", "group." + setting)
        for i in range(1, n_group + 1):
            # the group's last round has no rest: the TLX that follows is the rest (Ralph, 12 November)
            rnd("main", setting, "main", group=g, idx=i, rest=settings.REST_NONE_S if i == n_group else None)
        add("tlx", "main", minutes=m["tlx"])
        # protocol 6.8: after the last group the break says what is left (break.last)
        add("break", "main", "break.last" if g == len(main) else "break.say", minutes=m["break"])
        if g == 2:
            add("zero_check", "main", "zero.check")
    if weight_cleared:
        add("words", "weight", "weight.intro")
        rnd("weight_warmup", "off", "weight")
        for setting in main:
            rnd("weight", setting, "weight")
    else:
        add("words", "weight", "weight.skipped")
    # the free job (Ralph, 12 November, after the pilot): with and without the tool weight, each with help off and on.
    # The pair with the weight first, as the weight is on after the weight block; each pair in the code's free order.
    # If the session runs late the cuts take the weighted pair first, then the light pair's help-off round.
    # After each free-job round the six TLX scales, with no rest before them (Ralph, 13 November: each round is a
    # condition of its own, and by then they know the scales); a cut round's TLX is passed by with it (engine).
    def free_round(setting, heavy, rank):
        rnd("free", setting, "free", weight=heavy, cut_rank=rank, rest=settings.REST_NONE_S)
        add("tlx", "free", minutes=m["tlx"])

    if weight_cleared:
        add("words", "free", "free.intro")
        for setting in free:
            free_round(setting, True, 1)
        add("words", "free", "free.light")
    else:
        add("words", "free", "free.intro_two")
    for setting in free:
        free_round(setting, False, 2 if setting == "off" else None)
    add("chat", "end", "end.chat")
    add("end", "end", "end.done")
    return last_round_rests()
