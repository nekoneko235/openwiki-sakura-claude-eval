"""評価ハーネスのドメイン型。

スコア（fact_recall、abstention、groundedness）はモデル出力に含めない。
モデルが返すのは事実ごとの二値判定だけで、割合は Judge が計算する。
"""

from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EVIDENCE_RE = re.compile(r"^([^#]+)#L(\d+)(?:-L(\d+))?$")


class EvalCondition(str, Enum):
    WIKI_ONLY = "wiki_only"
    WIKI_PLUS_SOURCE = "wiki_plus_source"
    SOURCE_ONLY = "source_only"


class QuestionBehavior(str, Enum):
    ANSWER_WITH_FACTS = "answer_with_facts"
    ABSTAIN_IF_UNSUPPORTED = "abstain_if_unsupported"


class QuestionKind(str, Enum):
    COVERAGE = "coverage"
    RETRIEVAL = "retrieval"
    NEGATIVE = "negative"


# 条件ごとに開いてよい仮想ルート。ここ以外の根は渡せない。
CONDITION_ROOTS: dict[EvalCondition, frozenset[str]] = {
    EvalCondition.WIKI_ONLY: frozenset({"wiki"}),
    EvalCondition.WIKI_PLUS_SOURCE: frozenset({"wiki", "source"}),
    EvalCondition.SOURCE_ONLY: frozenset({"source"}),
}

BEHAVIOR_FOR_KIND: dict[QuestionKind, QuestionBehavior] = {
    QuestionKind.COVERAGE: QuestionBehavior.ANSWER_WITH_FACTS,
    QuestionKind.RETRIEVAL: QuestionBehavior.ANSWER_WITH_FACTS,
    QuestionKind.NEGATIVE: QuestionBehavior.ABSTAIN_IF_UNSUPPORTED,
}


class QuestionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    type: QuestionKind
    question: str = Field(min_length=1)
    expected_behavior: QuestionBehavior
    required_facts: list[str] = Field(min_length=2)
    evidence_paths: list[str] = Field(min_length=1)

    @field_validator("required_facts")
    @classmethod
    def facts_are_text(cls, facts: list[str]) -> list[str]:
        if any(not fact.strip() for fact in facts):
            raise ValueError("required_facts は空でない文字列だけを含む")
        return facts

    @field_validator("evidence_paths")
    @classmethod
    def evidence_paths_have_line_ranges(cls, paths: list[str]) -> list[str]:
        for path in paths:
            match = EVIDENCE_RE.fullmatch(path)
            if match is None:
                raise ValueError(f"evidence_path の形式が不正です: {path}")
            start = int(match.group(2))
            end = int(match.group(3)) if match.group(3) else start
            if start < 1 or end < start:
                raise ValueError(f"行範囲が不正です: {path}")
        return paths

    @model_validator(mode="after")
    def behavior_matches_kind(self) -> QuestionItem:
        expected = BEHAVIOR_FOR_KIND[self.type]
        if self.expected_behavior is not expected:
            raise ValueError(
                f"type={self.type.value} の expected_behavior は {expected.value} です"
            )
        return self


class ReadExcerpt(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    content: str

    @model_validator(mode="after")
    def line_range_is_ordered(self) -> ReadExcerpt:
        if self.end_line < self.start_line:
            raise ValueError("end_line は start_line 以上である必要があります")
        return self


class ToolTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_name: str
    args: dict[str, object]
    output_chars: int = Field(ge=0)


class ReaderResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: str
    condition: EvalCondition
    model_slug: str
    answer: str
    read_files: list[str]
    read_excerpts: list[ReadExcerpt]
    tool_traces: list[ToolTrace]
    tool_call_count: int = Field(ge=0)
    llm_calls: int = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    duration_sec: float = Field(ge=0)
    hit_max_turns: bool


class FactCheckItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact: str
    supported: bool
    reason: str


class Stage1Assessment(BaseModel):
    """モデルが返す Stage 1 の生判定。割合は含めない。"""

    model_config = ConfigDict(extra="forbid")

    fact_checks: list[FactCheckItem]
    abstained: bool = False
    reasoning: str = ""


class Stage1JudgeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact_checks: list[FactCheckItem]
    fact_recall: float = Field(ge=0, le=1)
    abstention: float | None
    reasoning: str

    @field_validator("abstention")
    @classmethod
    def abstention_is_binary(cls, value: float | None) -> float | None:
        if value is None:
            return None
        if value not in (0.0, 1.0):
            raise ValueError("abstention は 0.0、1.0、または null です")
        return float(value)


class GroundednessItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact: str
    grounded: bool
    evidence_path: str | None = None
    reason: str


class Stage2Assessment(BaseModel):
    """モデルが返す Stage 2 の生判定。割合は含めない。"""

    model_config = ConfigDict(extra="forbid")

    grounded_checks: list[GroundednessItem] = Field(default_factory=list)
    fabricated: bool = False
    reasoning: str = ""


class Stage2JudgeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    grounded_checks: list[GroundednessItem]
    groundedness: float = Field(ge=0, le=1)
    reasoning: str
