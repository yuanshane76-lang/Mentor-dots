"""Learning concepts, task capabilities and claims within one desktop profile."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Concept:
    id: str
    label: str
    domain: str
    aliases: tuple[str, ...]
    definition: str


@dataclass(frozen=True)
class Occurrence:
    course: str
    revision: str
    node: str
    concept: str
    source: dict
    state: str


@dataclass(frozen=True)
class Capability:
    id: str
    concept: Concept
    label: str
    criteria: tuple[str, ...]
    rubric: str = ""
    uses: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()


@dataclass(frozen=True)
class Intent:
    text: str
    mode: str
    revision: int
    finished: bool
    finish_condition: str
    deadline: str
    selection: str
    preset: str
    detail: str
    strategy: str


@dataclass(frozen=True)
class Observation:
    course: str
    event: str
    question: str
    capability: str
    rubric: str
    doc: str
    page: int
    sequence: int
    happened: str
    status: str
    helped: bool


@dataclass(frozen=True)
class Claim:
    id: str
    revision: int
    text: str
    basis: str
    state: str
