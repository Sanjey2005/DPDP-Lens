"""YAML rule schema and loader. Any schema error fails loudly and names the rule id.

A condition is one of:
    {all: [cond, ...]}   {any: [cond, ...]}   {not: cond}
    {path: <fact path>, op: empty | not_empty}
    {path: <fact path>, op: eq, value: <scalar>}
    {path: <fact path>, op: le, value: <number>}   (at most; for counts such as days)
    {path: <list path>, op: contains, value: <scalar>}
    {path: <list path>, op: subset, of: <list path>}  (every item of path is in of)
A fact path is dotted and starts with a source, e.g. ``runtime.trackers_before_action.host``.
Paths map over lists. Paths are checked against the facts models at load time.
"""

import re
import types
import typing
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, ValidationError, model_validator

from dpdp_lens.facts import Facts, Source, Strict

DEFAULT_RULESET = Path(__file__).resolve().parent.parent / "rules" / "ruleset.yaml"
PLACEHOLDER = re.compile(r"\{([a-z_][a-z0-9_.]*)\}")
OPS = ("empty", "not_empty", "eq", "le", "contains", "subset")
SCALAR_OPS = ("eq", "le")  # the path is a single value
VALUE_OPS = ("eq", "le", "contains")  # need ``value``


class RuleError(ValueError):
    pass


def _unwrap(t):
    """Strip ``X | None`` and ``list[X]`` down to X; also say whether a list was stripped."""
    is_list = False
    while True:
        origin = typing.get_origin(t)
        if origin in (typing.Union, types.UnionType):
            t = next(a for a in typing.get_args(t) if a is not type(None))
        elif origin is list:
            t, is_list = typing.get_args(t)[0], True
        else:
            return t, is_list


def check_path(path: str) -> bool:
    """Raise on a path the facts models do not have. Return True if its value is a list."""
    t, is_list = Facts, False
    for seg in path.split("."):
        t, saw = _unwrap(t)
        is_list |= saw
        if (
            not (isinstance(t, type) and issubclass(t, BaseModel))
            or seg not in t.model_fields
        ):
            raise ValueError(f"unknown fact path {path!r}")
        t = t.model_fields[seg].annotation
    return is_list | _unwrap(t)[1]


class Condition(Strict):
    all: list["Condition"] | None = None
    any: list["Condition"] | None = None
    not_: "Condition | None" = Field(default=None, alias="not")
    path: str | None = None
    op: Literal["empty", "not_empty", "eq", "le", "contains", "subset"] | None = None
    value: str | int | float | bool | None = None
    of: str | None = None  # second list path, for op subset

    @model_validator(mode="after")
    def _shape(self):
        kinds = [
            k for k in ("all", "any", "not_", "path") if getattr(self, k) is not None
        ]
        if len(kinds) != 1:
            raise ValueError("a condition has exactly one of: all, any, not, path")
        if self.path is not None:
            if self.op is None:
                raise ValueError(f"path {self.path!r} needs an op ({', '.join(OPS)})")
            if (self.op in VALUE_OPS) != ("value" in self.model_fields_set):
                raise ValueError(
                    "value goes with op eq, le or contains, and only with them"
                )
            if (self.op == "subset") != (self.of is not None):
                raise ValueError("of goes with op subset, and only with it")
            if self.of is not None and not check_path(self.of):
                raise ValueError(f"of {self.of!r}: subset needs a list")
            if self.op == "le" and (
                isinstance(self.value, bool) or not isinstance(self.value, int | float)
            ):
                raise ValueError("op le needs a number")
            if check_path(self.path) != (self.op not in SCALAR_OPS):
                raise ValueError(
                    f"path {self.path!r}: eq/le need a single value, other ops a list"
                )
        elif self.op is not None or "value" in self.model_fields_set or self.of:
            raise ValueError("op, value and of go with path")
        if (
            self.all is not None
            and not self.all
            or self.any is not None
            and not self.any
        ):
            raise ValueError("all/any need at least one condition")
        return self

    def paths(self):
        if self.path:
            yield self.path
        if self.of:
            yield self.of
        for c in (
            (self.all or []) + (self.any or []) + ([self.not_] if self.not_ else [])
        ):
            yield from c.paths()


class LegalRef(Strict):
    ref: str  # e.g. "Act s.5(1)"
    quote: str  # verbatim, from docs/obligations*.md
    source: str  # e.g. "ACT p.4"


class Rule(Strict):
    id: str = Field(pattern=r"^[A-Z][0-9]+[a-z]?$")  # C3b
    version: int = Field(ge=1)
    title: str
    legal: list[LegalRef] = Field(min_length=1)
    basis: Literal["stated in the law", "our reading"]
    check_class: Literal["A", "B"] = Field(alias="class")
    scored: bool
    weight: float = Field(ge=0)
    weight_reason: str | None = None  # one line; required for a scored rule
    # A fail of a serious rule makes ``dpdp audit --fail-on serious`` exit non-zero.
    serious: bool = False
    sources: list[Source] = Field(min_length=1)
    applies_if: Condition | None = None
    pass_if: Condition
    fix: str

    @model_validator(mode="after")
    def _consistent(self):
        if self.scored and self.weight <= 0:
            raise ValueError("a scored rule needs weight > 0")
        if self.scored != bool(self.weight_reason):
            raise ValueError(
                "a scored rule needs a weight_reason; an unscored one none"
            )
        if self.serious and not self.scored:
            raise ValueError("only a scored rule can be serious")
        paths = list(self.pass_if.paths())
        if self.applies_if:
            paths += self.applies_if.paths()
        for p in PLACEHOLDER.findall(self.fix):
            check_path(p)
            paths.append(p)
        for p in paths:
            if p.split(".")[0] not in self.sources:
                raise ValueError(f"path {p!r} reads a source not listed in sources")
        return self


class RuleSet(Strict):
    version: str
    rules: list[Rule]


def load_rules(path: Path = DEFAULT_RULESET) -> RuleSet:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("version"), str):
        raise RuleError(
            f"{path}: needs a top-level string 'version' and a 'rules' list"
        )
    if not isinstance(raw.get("rules"), list) or not raw["rules"]:
        raise RuleError(f"{path}: 'rules' must be a non-empty list")
    rules, seen = [], set()
    for i, r in enumerate(raw["rules"]):
        rid = r.get("id", f"#{i + 1}") if isinstance(r, dict) else f"#{i + 1}"
        try:
            rule = Rule.model_validate(r)
        except ValidationError as e:
            raise RuleError(f"rule {rid}: {e}") from None
        if rule.id in seen:
            raise RuleError(f"rule {rid}: duplicate id")
        seen.add(rule.id)
        rules.append(rule)
    return RuleSet(version=raw["version"], rules=rules)
