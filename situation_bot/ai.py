from __future__ import annotations

import json
from typing import Any

from openai import AsyncOpenAI

from situation_bot.config import Settings
from situation_bot.db import Database
from situation_bot.prompts import (
    build_analysis_prompt,
    build_assistant_prompt,
    build_questions_prompt,
    build_questions_retry_prompt,
    build_recommendations_prompt,
    extract_personality_block,
    get_system_prompt,
)


class AIServiceError(Exception):
    """Base AI service error."""


class AIRequestInProgress(AIServiceError):
    """A request for this cache key is already running."""


class AIDailyLimitExceeded(AIServiceError):
    """The user reached the daily AI quota."""


class AIInvalidResponse(AIServiceError):
    """The model returned data in an unexpected format."""


class AIService:
    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings = settings
        self.db = db
        self.client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
            timeout=settings.openai_timeout_seconds,
        )

    def _check_daily_limit(self, chat_id: int) -> None:
        if self.settings.daily_ai_limit <= 0:
            return
        used = self.db.count_ai_usage_today(chat_id)
        if used >= self.settings.daily_ai_limit:
            raise AIDailyLimitExceeded

    async def _complete(self, prompt: str) -> str:
        response = await self.client.chat.completions.create(
            model=self.settings.openai_model,
            temperature=0.5,
            max_tokens=self.settings.openai_max_tokens,
            messages=[
                {"role": "system", "content": get_system_prompt()},
                {"role": "user", "content": prompt},
            ],
        )
        text = response.choices[0].message.content or ""
        if not text.strip():
            raise AIInvalidResponse("Пустой ответ модели")
        return text.strip()

    async def _run_cached_request(
        self,
        *,
        chat_id: int,
        cache_key: str,
        request_type: str,
        prompt: str,
        allow_personality_update: bool,
    ) -> str:
        cached = self.db.get_ai_cache(cache_key)
        if cached and cached.get("response_text"):
            return str(cached["response_text"])

        self._check_daily_limit(chat_id)
        acquired = self.db.acquire_ai_lock(
            cache_key,
            chat_id=chat_id,
            request_type=request_type,
            ttl_seconds=self.settings.ai_lock_seconds,
        )
        if not acquired:
            raise AIRequestInProgress

        try:
            raw_text = await self._complete(prompt)
            cleaned_text, personality = extract_personality_block(raw_text)
            if allow_personality_update and personality is not None:
                self.db.update_user_settings(chat_id, my_personality=personality)
            self.db.save_ai_response(
                cache_key,
                chat_id=chat_id,
                request_type=request_type,
                response_text=cleaned_text,
            )
            self.db.log_ai_usage(chat_id, request_type)
            return cleaned_text
        except Exception:
            self.db.release_ai_lock(cache_key)
            raise

    async def analyze_situation(
        self,
        *,
        chat_id: int,
        situation_id: int,
        situation_text: str,
        user_settings: dict[str, Any],
    ) -> str:
        return await self._run_cached_request(
            chat_id=chat_id,
            cache_key=f"situation:{situation_id}:analyze",
            request_type="analyze",
            prompt=build_analysis_prompt(situation_text, user_settings),
            allow_personality_update=False,
        )

    async def recommend_for_situation(
        self,
        *,
        chat_id: int,
        situation_id: int,
        situation_text: str,
        user_settings: dict[str, Any],
    ) -> str:
        return await self._run_cached_request(
            chat_id=chat_id,
            cache_key=f"situation:{situation_id}:recommend",
            request_type="recommend",
            prompt=build_recommendations_prompt(situation_text, user_settings),
            allow_personality_update=bool(user_settings.get("my_personality_collect_enabled")),
        )

    async def assistant_for_session(
        self,
        *,
        chat_id: int,
        session_uid: str,
        situation_text: str,
        answers: list[dict[str, Any]],
        user_settings: dict[str, Any],
    ) -> str:
        return await self._run_cached_request(
            chat_id=chat_id,
            cache_key=f"session:{session_uid}:assistant",
            request_type="assistant",
            prompt=build_assistant_prompt(situation_text, answers, user_settings),
            allow_personality_update=bool(user_settings.get("my_personality_collect_enabled")),
        )

    async def generate_questions(
        self,
        *,
        chat_id: int,
        situation_text: str,
        user_settings: dict[str, Any],
    ) -> list[str]:
        self._check_daily_limit(chat_id)
        prompt = build_questions_prompt(situation_text, user_settings)

        errors: list[str] = []
        for _ in range(2):
            raw_text = await self._complete(prompt)
            try:
                questions = json.loads(raw_text)
            except json.JSONDecodeError as exc:
                errors.append(str(exc))
                prompt = build_questions_retry_prompt(situation_text, user_settings)
                continue

            if (
                isinstance(questions, list)
                and questions
                and all(isinstance(item, str) and item.strip() for item in questions)
            ):
                self.db.log_ai_usage(chat_id, "questions")
                return [item.strip() for item in questions][:5]

            errors.append("Ответ не является непустым массивом строк")
            prompt = build_questions_retry_prompt(situation_text, user_settings)

        raise AIInvalidResponse("; ".join(errors))
