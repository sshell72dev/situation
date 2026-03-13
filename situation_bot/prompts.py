from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any


PROMPTS_FILE_ENV_VAR = "SITUATION_PROMPTS_FILE"
DEFAULT_PROMPTS_PATH = Path(__file__).resolve().parent.parent / ".private" / "ai_prompts.json"
REQUIRED_PROMPT_KEYS = (
    "system_prompt",
    "analysis_instruction",
    "recommendations_instruction",
    "questions_instruction",
    "assistant_instruction",
    "personality_appendix",
    "questions_retry_instruction",
)

PERSONALITY_BLOCK_RE = re.compile(
    r"### МОЯ_ЛИЧНОСТЬ ###\s*(.*?)\s*### КОНЕЦ_МОЯ_ЛИЧНОСТЬ ###",
    re.DOTALL,
)


@lru_cache(maxsize=1)
def _load_prompt_config() -> dict[str, str]:
    custom_path = os.getenv(PROMPTS_FILE_ENV_VAR, "").strip()
    prompt_path = Path(custom_path).expanduser() if custom_path else DEFAULT_PROMPTS_PATH
    if not prompt_path.exists():
        raise RuntimeError(
            "AI prompt file is missing. Create `.private/ai_prompts.json` "
            "or set SITUATION_PROMPTS_FILE."
        )

    raw = json.loads(prompt_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise RuntimeError("AI prompt file must contain a JSON object.")

    config: dict[str, str] = {}
    missing_keys: list[str] = []
    for key in REQUIRED_PROMPT_KEYS:
        value = raw.get(key)
        if not isinstance(value, str) or not value.strip():
            missing_keys.append(key)
            continue
        config[key] = value.strip()

    if missing_keys:
        missing = ", ".join(sorted(missing_keys))
        raise RuntimeError(f"AI prompt file is missing required keys: {missing}")

    return config


def reset_prompt_cache() -> None:
    _load_prompt_config.cache_clear()


def get_system_prompt() -> str:
    return _load_prompt_config()["system_prompt"]


def render_personality_context(user_settings: dict[str, Any]) -> str:
    if not user_settings.get("my_personality_collect_enabled"):
        return ""

    personality = (user_settings.get("my_personality") or "").strip()
    if not personality:
        personality = "портрет пока не сформирован"

    return (
        "\nМОЯ ЛИЧНОСТЬ (портрет личности пользователя):\n"
        f"{personality}\n"
    )


def render_profile_context(user_settings: dict[str, Any]) -> str:
    current_dt = render_current_datetime_context(user_settings)
    lines = [
        f"Имя: {user_settings.get('name') or 'не указано'}",
        f"Год рождения: {user_settings.get('birth_year') or 'не указан'}",
        f"Место нахождения: {user_settings.get('location') or 'не указано'}",
        f"Описание о себе: {user_settings.get('about_me') or 'не указано'}",
        current_dt,
    ]
    program = (user_settings.get("recovery_program") or "").strip()
    if program:
        lines.insert(3, f"Программа: {program}")
    return "\n".join(lines)


def render_program_context(user_settings: dict[str, Any]) -> str:
    program = (user_settings.get("recovery_program") or "").strip()
    if not program:
        return ""
    return (
        "\nПРОГРАММА ПОЛЬЗОВАТЕЛЯ:\n"
        f"{program}\n"
        "Если уместно, можешь учитывать язык, подход и принципы этой программы. "
        "Если это не помогает ответу, не акцентируй на ней внимание.\n"
    )


def render_current_datetime_context(user_settings: dict[str, Any]) -> str:
    offset_minutes = user_settings.get("utc_offset_minutes")
    now = datetime.now(UTC)
    if offset_minutes is not None:
        now = now + timedelta(minutes=int(offset_minutes))
        suffix = "время пользователя"
    else:
        suffix = "серверное время"
    return f"Текущая дата и время: {now.strftime('%d.%m.%Y %H:%M')} ({suffix})"


def build_analysis_prompt(situation_text: str, user_settings: dict[str, Any]) -> str:
    prompt_config = _load_prompt_config()
    return (
        f"{prompt_config['analysis_instruction']}\n\n"
        f"АНКЕТА:\n{render_profile_context(user_settings)}\n"
        f"{render_program_context(user_settings)}"
        f"СИТУАЦИЯ:\n{situation_text}\n"
        f"{render_personality_context(user_settings)}"
    )


def build_recommendations_prompt(situation_text: str, user_settings: dict[str, Any]) -> str:
    prompt_config = _load_prompt_config()
    tail = ""
    if user_settings.get("my_personality_collect_enabled"):
        tail = f"\n{prompt_config['personality_appendix']}\n"
    return (
        f"{prompt_config['recommendations_instruction']}\n\n"
        f"АНКЕТА:\n{render_profile_context(user_settings)}\n"
        f"{render_program_context(user_settings)}"
        f"СИТУАЦИЯ:\n{situation_text}\n"
        f"{render_personality_context(user_settings)}"
        f"{tail}"
    )


def build_questions_prompt(situation_text: str, user_settings: dict[str, Any]) -> str:
    prompt_config = _load_prompt_config()
    return (
        f"{prompt_config['questions_instruction']}\n\n"
        f"АНКЕТА:\n{render_profile_context(user_settings)}\n"
        f"{render_program_context(user_settings)}"
        f"СИТУАЦИЯ:\n{situation_text}\n"
        f"{render_personality_context(user_settings)}"
    )


def build_questions_retry_prompt(situation_text: str, user_settings: dict[str, Any]) -> str:
    prompt_config = _load_prompt_config()
    return (
        f"{prompt_config['questions_retry_instruction']}\n\n"
        f"Исходная задача:\n{build_questions_prompt(situation_text, user_settings)}"
    )


def build_assistant_prompt(
    situation_text: str,
    answers: list[dict[str, Any]],
    user_settings: dict[str, Any],
) -> str:
    prompt_config = _load_prompt_config()
    qa_lines = []
    for answer in answers:
        qa_lines.append(f"Вопрос {answer['question_index'] + 1}: {answer['question_text']}")
        qa_lines.append(f"Ответ: {answer['answer_text']}")
    qa_block = "\n".join(qa_lines) if qa_lines else "Ответы пока отсутствуют."

    tail = ""
    if user_settings.get("my_personality_collect_enabled"):
        tail = f"\n{prompt_config['personality_appendix']}\n"

    return (
        f"{prompt_config['assistant_instruction']}\n\n"
        f"СИТУАЦИЯ:\n{situation_text}\n\n"
        f"АНКЕТА:\n{render_profile_context(user_settings)}\n\n"
        f"{render_program_context(user_settings)}"
        f"ВОПРОСЫ И ОТВЕТЫ:\n{qa_block}\n"
        f"{render_personality_context(user_settings)}"
        f"{tail}"
    )


def extract_personality_block(text: str) -> tuple[str, str | None]:
    match = PERSONALITY_BLOCK_RE.search(text)
    if not match:
        return text.strip(), None

    personality = match.group(1).strip()
    cleaned = PERSONALITY_BLOCK_RE.sub("", text).strip()
    return cleaned, personality
