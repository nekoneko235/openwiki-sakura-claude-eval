"""質問セットの読み込みと LangSmith Dataset への冪等な同期。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Protocol

from eval.models import QuestionItem

DATASET_DESCRIPTION = "OpenWiki さくらの AI Engine 評価の質問セット"


class DatasetClient(Protocol):
    def has_dataset(self, *, dataset_name: str) -> bool: ...

    def read_dataset(self, *, dataset_name: str) -> Any: ...

    def create_dataset(self, dataset_name: str, *, description: str | None = None) -> Any: ...

    def list_examples(self, *, dataset_id: Any) -> Any: ...

    def create_example(
        self,
        *,
        dataset_id: Any,
        inputs: dict[str, Any],
        outputs: dict[str, Any],
        metadata: dict[str, Any],
    ) -> Any: ...

    def update_example(
        self,
        example_id: Any,
        *,
        inputs: dict[str, Any],
        outputs: dict[str, Any],
        metadata: dict[str, Any],
    ) -> Any: ...


def load_questions(path: Path) -> list[QuestionItem]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("質問ファイルのルートは配列である必要があります")
    return [QuestionItem.model_validate(item) for item in data]


def example_record(question: QuestionItem) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    inputs = {
        "question_id": question.id,
        "type": question.type.value,
        "question": question.question,
    }
    outputs = {
        "expected_behavior": question.expected_behavior.value,
        "required_facts": list(question.required_facts),
        "evidence_paths": list(question.evidence_paths),
    }
    metadata = {"question_id": question.id}
    return inputs, outputs, metadata


def sync_dataset(
    client: DatasetClient,
    dataset_name: str,
    questions: list[QuestionItem],
) -> dict[str, int]:
    if client.has_dataset(dataset_name=dataset_name):
        dataset = client.read_dataset(dataset_name=dataset_name)
    else:
        dataset = client.create_dataset(dataset_name, description=DATASET_DESCRIPTION)
    grouped: dict[str, list[Any]] = {}
    for example in client.list_examples(dataset_id=dataset.id):
        question_id = (example.metadata or {}).get("question_id")
        if isinstance(question_id, str):
            grouped.setdefault(question_id, []).append(example)

    created = 0
    updated = 0
    unchanged = 0
    for question in questions:
        inputs, outputs, metadata = example_record(question)
        matches = grouped.get(question.id, [])
        if not matches:
            client.create_example(
                dataset_id=dataset.id,
                inputs=inputs,
                outputs=outputs,
                metadata=metadata,
            )
            created += 1
            continue
        stale = [example for example in matches if not _same(example, inputs, outputs, metadata)]
        if not stale:
            unchanged += 1
            continue
        for example in stale:
            client.update_example(
                example.id,
                inputs=inputs,
                outputs=outputs,
                metadata=metadata,
            )
        updated += 1
    return {"created": created, "updated": updated, "unchanged": unchanged}


def _same(example: Any, inputs: dict[str, Any], outputs: dict[str, Any], metadata: dict[str, Any]) -> bool:
    current_inputs = example.inputs or {}
    current_outputs = example.outputs or {}
    current_metadata = example.metadata or {}
    return (
        all(current_inputs.get(key) == value for key, value in inputs.items())
        and all(current_outputs.get(key) == value for key, value in outputs.items())
        and current_metadata.get("question_id") == metadata["question_id"]
    )
