#!/usr/bin/env python3
"""Validate evaluation question set schema and evidence paths against the pinned repo."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ALLOWED_TYPES = {"coverage", "retrieval", "negative"}
ALLOWED_BEHAVIORS = {
    "coverage": "answer_with_facts",
    "retrieval": "answer_with_facts",
    "negative": "abstain_if_unsupported",
}
REQUIRED_KEYS = {
    "id",
    "type",
    "question",
    "expected_behavior",
    "required_facts",
    "evidence_paths",
}
EVIDENCE_RE = re.compile(r"^([^#]+)#L(\d+)(?:-L(\d+))?$")


def validate(
    questions_path: Path,
    repo_root: Path | None = None,
    *,
    schema_only: bool = False,
) -> list[str]:
    errors: list[str] = []

    try:
        data = json.loads(questions_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"JSON の読み込みに失敗しました: {exc}"]

    if not isinstance(data, list):
        return ["ルート要素は配列である必要があります。"]

    if not (14 <= len(data) <= 18):
        errors.append(f"質問数が想定範囲 (14〜18) 外です: {len(data)} 件")

    seen_ids: set[str] = set()
    line_cache: dict[Path, int] = {}

    for idx, item in enumerate(data):
        prefix = f"[{idx}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix} オブジェクトではありません")
            continue

        missing = REQUIRED_KEYS - set(item.keys())
        extra = set(item.keys()) - REQUIRED_KEYS
        if missing:
            errors.append(f"{prefix} 必須キーが不足しています: {sorted(missing)}")
            continue
        if extra:
            errors.append(f"{prefix} 未定義のキーが含まれています: {sorted(extra)}")

        qid = item["id"]
        prefix = f"[{qid}]"
        if not isinstance(qid, str) or not qid.strip():
            errors.append(f"[{idx}] id は空でない文字列である必要があります")
        elif qid in seen_ids:
            errors.append(f"{prefix} id が重複しています")
        seen_ids.add(qid)

        qtype = item["type"]
        if qtype not in ALLOWED_TYPES:
            errors.append(f"{prefix} 不正な type: {qtype!r}")
        else:
            expected = ALLOWED_BEHAVIORS[qtype]
            if item["expected_behavior"] != expected:
                errors.append(
                    f"{prefix} type={qtype!r} の expected_behavior は {expected!r} である必要があります (実際: {item['expected_behavior']!r})"
                )

        if not isinstance(item["question"], str) or not item["question"].strip():
            errors.append(f"{prefix} question は空でない文字列である必要があります")

        facts = item["required_facts"]
        if not isinstance(facts, list) or len(facts) < 2 or not all(
            isinstance(f, str) and f.strip() for f in facts
        ):
            errors.append(
                f"{prefix} required_facts は 2 件以上の空でない文字列配列である必要があります"
            )

        evidences = item["evidence_paths"]
        if not isinstance(evidences, list) or len(evidences) == 0:
            errors.append(f"{prefix} evidence_paths は 1 件以上必要です")
            continue

        for ev in evidences:
            if not isinstance(ev, str):
                errors.append(f"{prefix} evidence_paths の要素が文字列ではありません: {ev!r}")
                continue
            m = EVIDENCE_RE.match(ev)
            if not m:
                errors.append(
                    f"{prefix} evidence_path の形式が不正です (path#Lstart-Lend): {ev!r}"
                )
                continue
            rel_path, start_s, end_s = m.group(1), m.group(2), m.group(3)
            start = int(start_s)
            end = int(end_s) if end_s else start
            if start < 1 or end < start:
                errors.append(f"{prefix} 行範囲が不正です: {ev!r}")
                continue
            if schema_only:
                continue
            if repo_root is None:
                errors.append(f"{prefix} 検証先リポジトリが指定されていません: {ev}")
                continue

            target = repo_root / rel_path
            if not target.is_file():
                errors.append(f"{prefix} ファイルが存在しません: {rel_path}")
                continue

            if target not in line_cache:
                line_cache[target] = len(target.read_text(encoding="utf-8").splitlines())
            total_lines = line_cache[target]
            if end > total_lines:
                errors.append(
                    f"{prefix} 行範囲がファイル末尾 ({total_lines} 行) を超えています: {ev}"
                )

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate eval question set.")
    parser.add_argument(
        "--questions",
        type=Path,
        default=Path("eval/questions.json"),
        help="Path to the questions JSON file",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path("repos/openevals"),
        help="Path to the pinned target repository",
    )
    parser.add_argument(
        "--schema-only",
        action="store_true",
        help="スキーマ、必須項目、evidence_path の形式だけを検査し、ファイル実在と行数は見ない",
    )
    args = parser.parse_args()

    errors = validate(
        args.questions,
        None if args.schema_only else args.repo,
        schema_only=args.schema_only,
    )
    if errors:
        print("VALIDATION FAILED:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    data = json.loads(args.questions.read_text(encoding="utf-8"))
    counts = {t: sum(1 for item in data if item["type"] == t) for t in sorted(ALLOWED_TYPES)}
    evidence_count = sum(len(item["evidence_paths"]) for item in data)
    fact_count = sum(len(item["required_facts"]) for item in data)
    evidence_note = "schema-checked" if args.schema_only else "verified"
    print(
        f"OK: {len(data)} questions "
        f"(coverage={counts['coverage']}, retrieval={counts['retrieval']}, negative={counts['negative']}), "
        f"{fact_count} required_facts, {evidence_count} evidence_paths {evidence_note}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
