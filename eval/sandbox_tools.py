"""条件ごとの wiki/ と source/ に閉じた読み取りツール。"""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from langchain_core.tools import BaseTool, tool

from eval.models import CONDITION_ROOTS, EvalCondition, ReadExcerpt

DEFAULT_MAX_EXCERPT_CHARS = 8_000
DEFAULT_MAX_TOTAL_CHARS = 48_000
DEFAULT_MAX_TOOL_EXCERPT_CHARS = 4_000
DEFAULT_LINE_WINDOW = 200
MAX_LIST_FILES = 400
MAX_GREP_MATCHES = 40
MAX_GREP_LINE_CHARS = 200
MAX_PATTERN_CHARS = 200
MAX_GREP_FILE_BYTES = 1_000_000


class SandboxError(Exception):
    pass


@dataclass(frozen=True)
class SandboxRoots:
    condition: EvalCondition
    wiki_dir: Path | None
    source_dir: Path | None

    def __post_init__(self) -> None:
        required = CONDITION_ROOTS[self.condition]
        self._check("wiki", self.wiki_dir, required)
        self._check("source", self.source_dir, required)

    @staticmethod
    def _check(name: str, directory: Path | None, required: frozenset[str]) -> None:
        if name in required:
            if directory is None:
                raise ValueError(f"この条件には {name}_dir が必要です")
            if not directory.is_dir():
                raise ValueError(f"{name}_dir がディレクトリではありません: {directory}")
            return
        if directory is not None:
            raise ValueError(f"この条件に {name}_dir は渡せません")

    def roots(self) -> dict[str, Path]:
        found: dict[str, Path] = {}
        if self.wiki_dir is not None:
            found["wiki"] = self.wiki_dir
        if self.source_dir is not None:
            found["source"] = self.source_dir
        return found


@dataclass
class ReadTracker:
    max_excerpt_chars: int = DEFAULT_MAX_EXCERPT_CHARS
    max_total_chars: int = DEFAULT_MAX_TOTAL_CHARS
    max_tool_excerpt_chars: int = DEFAULT_MAX_TOOL_EXCERPT_CHARS
    read_files: list[str] = field(default_factory=list)
    excerpts: list[ReadExcerpt] = field(default_factory=list)
    total_chars: int = 0

    def record(self, excerpt: ReadExcerpt) -> None:
        if excerpt.path not in self.read_files:
            self.read_files.append(excerpt.path)
        self._store(excerpt)

    def record_tool_output(self, excerpt: ReadExcerpt) -> None:
        self._store(excerpt)

    def _store(self, excerpt: ReadExcerpt) -> None:
        self.excerpts.append(excerpt)
        self.total_chars += len(excerpt.content)

    def clip(self, text: str, *, max_chars: int | None = None) -> tuple[str, bool]:
        remaining = self.max_total_chars - self.total_chars
        cap = self.max_excerpt_chars if max_chars is None else max_chars
        allowed = min(cap, remaining)
        if allowed <= 0:
            return "", True
        if len(text) <= allowed:
            return text, False
        return text[:allowed], True


def build_tools(roots: SandboxRoots, tracker: ReadTracker) -> list[BaseTool]:
    @tool
    def list_files(prefix: str = "") -> str:
        """wiki/ または source/ から始まる範囲のファイルを列挙する。"""
        return _list_files(roots, tracker, prefix)

    @tool
    def read_file(path: str, start_line: int = 1, end_line: int = 0) -> str:
        """仮想パスの行範囲を読む。end_line が 0 のときは開始行から 200 行まで。"""
        return _read_file(roots, tracker, path, start_line, end_line)

    @tool
    def grep_search(pattern: str, prefix: str = "") -> str:
        """仮想パス配下を正規表現で検索する。"""
        return _grep(roots, tracker, pattern, prefix)

    return [list_files, read_file, grep_search]


def _finish_tool(tracker: ReadTracker, path: str, output: str) -> str:
    clipped, truncated = tracker.clip(output, max_chars=tracker.max_tool_excerpt_chars)
    if not clipped and truncated:
        return output
    tracker.record_tool_output(
        ReadExcerpt(
            path=path,
            start_line=1,
            end_line=max(1, len(clipped.splitlines())),
            content=clipped,
        )
    )
    return output


def _list_files(roots: SandboxRoots, tracker: ReadTracker, prefix: str) -> str:
    label = f"tool:list_files({prefix.strip() or '*'})"
    try:
        scopes = _select_scopes(roots, prefix)
        lines: list[str] = []
        for name, root, relative in scopes:
            base = _resolve_inside(root, relative)
            if not base.exists():
                return _finish_tool(tracker, label, f"見つかりません: {prefix}")
            for file in _iter_files(root, base):
                lines.append(_logical(name, root, file))
                if len(lines) >= MAX_LIST_FILES:
                    lines.append("... 打ち切り")
                    return _finish_tool(tracker, label, "\n".join(lines))
        if not lines:
            return _finish_tool(tracker, label, "ファイルがありません")
        return _finish_tool(tracker, label, "\n".join(lines))
    except SandboxError as exc:
        return str(exc)


def _read_file(
    roots: SandboxRoots,
    tracker: ReadTracker,
    path: str,
    start_line: int,
    end_line: int,
) -> str:
    try:
        name, relative = _split_virtual_path(path)
        root = _root_for(roots, name)
        target = _resolve_inside(root, relative)
        if not target.is_file():
            return f"ファイルがありません: {path}"
        if start_line < 1 or (end_line != 0 and end_line < start_line):
            return "行範囲が不正です"
        if end_line == 0:
            end_line = start_line + DEFAULT_LINE_WINDOW - 1
        body, actual_end = _read_lines(target, start_line, end_line)
        if actual_end < start_line:
            return f"指定した行はファイルにありません: {path}"
        clipped, truncated = tracker.clip(body)
        if not clipped and truncated:
            return "証拠の上限に達したため、これ以上読めません。"
        logical = _logical(name, root, target)
        tracker.record(
            ReadExcerpt(
                path=logical,
                start_line=start_line,
                end_line=actual_end,
                content=clipped,
            )
        )
        header = f"{logical}#L{start_line}-L{actual_end}"
        if truncated:
            return f"{header}\n{clipped}\n...[truncated]"
        return f"{header}\n{clipped}"
    except SandboxError as exc:
        return str(exc)
    except OSError as exc:
        return f"読めませんでした: {exc.strerror or exc.__class__.__name__}"


def _grep(roots: SandboxRoots, tracker: ReadTracker, pattern: str, prefix: str) -> str:
    shown = prefix.strip()
    label = f"tool:grep_search({pattern})" if not shown else f"tool:grep_search({pattern}, {shown})"
    try:
        if len(pattern) > MAX_PATTERN_CHARS:
            return _finish_tool(tracker, label, "正規表現が長すぎます")
        try:
            compiled = re.compile(pattern)
        except re.error as exc:
            return _finish_tool(tracker, label, f"正規表現が不正です: {exc}")
        scopes = _select_scopes(roots, prefix)
        matches: list[str] = []
        for name, root, relative in scopes:
            base = _resolve_inside(root, relative)
            if not base.exists():
                return _finish_tool(tracker, label, f"見つかりません: {prefix}")
            for file in _iter_files(root, base):
                text = _grep_text(file)
                if text is None:
                    continue
                for lineno, line in enumerate(text.splitlines(), start=1):
                    if compiled.search(line) is None:
                        continue
                    shown_line = line[:MAX_GREP_LINE_CHARS]
                    matches.append(f"{_logical(name, root, file)}:{lineno}:{shown_line}")
                    if len(matches) >= MAX_GREP_MATCHES:
                        matches.append("... 打ち切り")
                        return _finish_tool(tracker, label, "\n".join(matches))
        if not matches:
            return _finish_tool(tracker, label, "一致はありません")
        return _finish_tool(tracker, label, "\n".join(matches))
    except SandboxError as exc:
        return str(exc)


def _select_scopes(roots: SandboxRoots, prefix: str) -> list[tuple[str, Path, Path]]:
    available = roots.roots()
    if not prefix.strip():
        return [(name, root, Path()) for name, root in available.items()]
    name, relative = _split_virtual_path(prefix)
    root = _root_for(roots, name)
    return [(name, root, relative)]


def _root_for(roots: SandboxRoots, name: str) -> Path:
    root = roots.roots().get(name)
    if root is None:
        raise SandboxError(f"{name}/ はこの条件では参照できません")
    return root


def _split_virtual_path(path: str) -> tuple[str, Path]:
    normalized = path.strip().replace("\\", "/")
    if "\x00" in normalized:
        raise SandboxError("パスにヌル文字があります")
    if normalized.startswith("/") or _is_drive_path(normalized):
        raise SandboxError("絶対パスは使えません")
    parts: list[str] = []
    for part in normalized.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise SandboxError(".. は使えません")
        parts.append(part)
    if not parts:
        raise SandboxError("パスが空です")
    name, *rest = parts
    return name, Path(*rest) if rest else Path()


def _is_drive_path(path: str) -> bool:
    return len(path) >= 2 and path[0].isalpha() and path[1] == ":"


def _resolve_inside(root: Path, relative: Path) -> Path:
    if relative.is_absolute() or ".." in relative.parts:
        raise SandboxError("パスが範囲外です")
    candidate = root.joinpath(relative) if relative.parts else root
    try:
        resolved = candidate.resolve()
        resolved.relative_to(root.resolve())
    except (OSError, ValueError) as exc:
        raise SandboxError("パスが範囲外です") from exc
    return resolved


def _inside(root_resolved: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(root_resolved)
    except (OSError, ValueError):
        return False
    return True


def _iter_files(root: Path, base: Path) -> Iterator[Path]:
    root_resolved = root.resolve()
    if not _inside(root_resolved, base):
        return
    if base.is_file():
        yield base
        return
    if not base.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
        current = Path(dirpath)
        dirnames[:] = [
            name
            for name in dirnames
            if name != ".git" and _inside(root_resolved, current / name)
        ]
        for name in filenames:
            candidate = current / name
            if _inside(root_resolved, candidate) and candidate.is_file():
                yield candidate


def _logical(prefix: str, root: Path, file: Path) -> str:
    relative = file.resolve().relative_to(root.resolve()).as_posix()
    if relative == ".":
        return prefix
    return f"{prefix}/{relative}"


def _read_lines(path: Path, start_line: int, end_line: int) -> tuple[str, int]:
    selected: list[str] = []
    actual_end = start_line - 1
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for lineno, line in enumerate(handle, start=1):
            if lineno < start_line:
                continue
            if lineno > end_line:
                break
            selected.append(line.rstrip("\n\r"))
            actual_end = lineno
    return "\n".join(selected), actual_end


def _grep_text(path: Path) -> str | None:
    try:
        if path.stat().st_size > MAX_GREP_FILE_BYTES:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:1024]:
        return None
    return data.decode("utf-8", errors="replace")
