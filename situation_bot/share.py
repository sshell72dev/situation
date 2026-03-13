from __future__ import annotations

from datetime import datetime, timedelta

from situation_bot.constants import MAX_SHARE_CHUNK


def format_created_at(
    created_at: str,
    timezone_name: str | None,
    utc_offset_minutes: int | None = None,
) -> str:
    dt = datetime.fromisoformat(created_at)
    if utc_offset_minutes is not None:
        dt = dt + timedelta(minutes=utc_offset_minutes)
    return dt.strftime("%d.%m.%Y %H:%M")


def build_share_text(
    *,
    situation_text: str,
    answers: list[dict],
    created_at: str,
    timezone_name: str | None,
    utc_offset_minutes: int | None,
    bot_link: str,
) -> str:
    lines = ["🧩 Ситуация по дню", "", situation_text.strip(), "", "❓ Вопросы и ответы"]
    for answer in answers:
        lines.append(f"{answer['question_index'] + 1}. {answer['question_text']}")
        lines.append(f"Ответ: {answer['answer_text']}")
        lines.append("")

    lines.append(f"Дата и время: {format_created_at(created_at, timezone_name, utc_offset_minutes)}")
    if bot_link:
        lines.append(f"Бот: {bot_link}")
    return "\n".join(lines).strip()


def split_message(text: str, chunk_size: int = MAX_SHARE_CHUNK) -> list[str]:
    if len(text) <= chunk_size:
        return [text]

    chunks: list[str] = []
    current = ""
    for line in text.splitlines(keepends=True):
        if len(current) + len(line) > chunk_size and current:
            chunks.append(current.rstrip())
            current = line
        else:
            current += line

    if current:
        chunks.append(current.rstrip())
    return chunks
