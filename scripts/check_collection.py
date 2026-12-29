"""Read-only check for the course collection artifacts in this workspace."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def run_git(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )


def inspect(root: Path, min_assistant_turns: int) -> tuple[list[str], dict]:
    errors: list[str] = []
    chats: list[dict] = []
    paste_events: list[dict] = []
    commits: list[dict] = []
    ignored: dict[str, bool] = {}

    chat_dir = root / ".chat"
    chat_files = sorted(chat_dir.glob("*.json")) if chat_dir.is_dir() else []
    for path in chat_files:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            errors.append(f"无法解析会话文件 {path.name}: {exc}")
            continue
        turns = document.get("turns") or []
        chats.append(
            {
                "file": path.name,
                "provider": document.get("provider"),
                "id": document.get("id"),
                "total_turns": document.get("totalTurns"),
                "saved_at": document.get("savedAt"),
                "assistant_responses": sum(1 for turn in turns if turn.get("type") == "response"),
            }
        )
    if not chats:
        errors.append(".chat/ 中没有可解析的 Session Control 会话 JSON")
    elif not any(chat["assistant_responses"] >= min_assistant_turns for chat in chats):
        errors.append(f".chat/ 中没有至少 {min_assistant_turns} 轮模型回复的会话")

    snapshot_dir = root / ".snapshots"
    paste_file = snapshot_dir / "_paste_events.jsonl"
    if paste_file.is_file():
        for line_number, line in enumerate(paste_file.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                paste_events.append(json.loads(line))
            except ValueError as exc:
                errors.append(f"_paste_events.jsonl 第 {line_number} 行不是有效 JSON: {exc}")
    if not paste_file.is_file():
        errors.append(".snapshots/_paste_events.jsonl 不存在")
    elif not any(event.get("isClipboardMatch") for event in paste_events):
        errors.append("未发现 isClipboardMatch=true 的剪贴板粘贴事件")

    shadow = root / ".archiver_shadow"
    if not (shadow / ".git").is_dir():
        errors.append(".archiver_shadow/.git 不存在")
    else:
        result = run_git(
            f"--git-dir={shadow / '.git'}",
            f"--work-tree={shadow}",
            "log",
            "--format=%h%x09%cI%x09%s",
        )
        if result.returncode:
            errors.append(f"无法读取 RECAP 影子仓库提交: {result.stderr.strip()}")
        else:
            for line in result.stdout.splitlines():
                parts = line.split("\t", 2)
                if len(parts) == 3:
                    commits.append({"commit": parts[0], "committed_at": parts[1], "subject": parts[2]})
        if not any(commit["subject"].startswith("USER EDIT") for commit in commits):
            errors.append("RECAP 影子仓库中没有 USER EDIT 提交")

    for relative in (
        ".chat",
        ".snapshots",
        ".snapshots/_paste_events.jsonl",
        ".archiver_shadow",
    ):
        result = run_git("-C", str(root), "check-ignore", "-q", relative)
        ignored[relative] = result.returncode == 0
        if result.returncode != 0:
            errors.append(f"{relative} 未被 Git 忽略")

    return errors, {
        "root": str(root),
        "chats": chats,
        "paste_events": {
            "file": str(paste_file),
            "total": len(paste_events),
            "clipboard_matches": sum(1 for event in paste_events if event.get("isClipboardMatch")),
        },
        "shadow_commits": commits,
        "ignored": ignored,
    }


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--min-assistant-turns", type=int, default=3)
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    args = parser.parse_args()
    errors, report = inspect(args.root.resolve(), args.min_assistant_turns)
    if args.json:
        print(json.dumps({**report, "ok": not errors, "errors": errors}, ensure_ascii=False, indent=2))
    else:
        print("采集记录检查")
        for chat in report["chats"]:
            print(
                f"- .chat/{chat['file']}: provider={chat['provider']}, "
                f"id={chat['id']}, assistant_responses={chat['assistant_responses']}, "
                f"saved_at={chat['saved_at']}"
            )
        paste = report["paste_events"]
        print(
            f"- .snapshots/_paste_events.jsonl: events={paste['total']}, "
            f"clipboard_matches={paste['clipboard_matches']}"
        )
        print(f"- .archiver_shadow commits={len(report['shadow_commits'])}")
        for commit in report["shadow_commits"][:5]:
            print(f"  {commit['commit']} {commit['committed_at']} {commit['subject']}")
        print(f"- ignored: {report['ignored']}")
        if errors:
            print("\n检查未通过:")
            for error in errors:
                print(f"- {error}")
        else:
            print("\nOK: 采集目录、三轮回复、粘贴事件和 Git 忽略规则均通过检查。")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
