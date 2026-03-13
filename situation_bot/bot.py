from __future__ import annotations

import html
from datetime import UTC, datetime
from typing import Any

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from situation_bot import constants
from situation_bot.ai import (
    AIDailyLimitExceeded,
    AIInvalidResponse,
    AIRequestInProgress,
    AIService,
)
from situation_bot.config import Settings, load_settings
from situation_bot.db import Database
from situation_bot.keyboards import (
    completed_session_keyboard,
    main_menu_keyboard,
    profile_detail_keyboard,
    profile_menu_keyboard,
    profile_program_keyboard,
    session_detail_keyboard,
    sessions_keyboard,
    situation_actions_keyboard,
)
from situation_bot.prompts import (
    build_analysis_prompt,
    build_assistant_prompt,
    build_recommendations_prompt,
)
from situation_bot.share import build_share_text, format_created_at, split_message
from situation_bot.state import (
    clear_all_state,
    clear_answer_state,
    clear_input_state,
    clear_profile_state,
    get_answer_state,
    get_input_state,
    get_profile_state,
    set_answer_state,
    set_input_state,
    set_profile_state,
)


class SituationBot:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.db = Database(settings.db_path)
        self.db.init_schema()
        self.ai = AIService(settings, self.db)

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat = update.effective_chat
        user = update.effective_user
        if chat is None or user is None:
            return

        self.db.ensure_user_settings(chat.id, name=user.first_name)
        clear_all_state(context.user_data)
        await update.effective_message.reply_text(
            constants.SITUATION_MENU_TEXT,
            reply_markup=main_menu_keyboard(),
        )

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        clear_all_state(context.user_data)
        await update.effective_message.reply_text(
            constants.HELP_TEXT,
            reply_markup=main_menu_keyboard(),
        )

    async def profile_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat = update.effective_chat
        if chat is None:
            return
        clear_all_state(context.user_data)
        await self._show_profile_menu(context, chat.id, update.effective_message)

    async def personality_on(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat = update.effective_chat
        if chat is None:
            return
        self.db.update_user_settings(chat.id, my_personality_collect_enabled=1)
        await update.effective_message.reply_text(
            "Сбор блока «Моя личность» включён.",
            reply_markup=main_menu_keyboard(),
        )

    async def personality_off(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat = update.effective_chat
        if chat is None:
            return
        self.db.update_user_settings(chat.id, my_personality_collect_enabled=0)
        await update.effective_message.reply_text(
            "Сбор блока «Моя личность» выключен.",
            reply_markup=main_menu_keyboard(),
        )

    async def personality_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat = update.effective_chat
        if chat is None:
            return
        settings = self.db.get_user_settings(chat.id)
        enabled = "включён" if settings.get("my_personality_collect_enabled") else "выключен"
        portrait = (settings.get("my_personality") or "").strip() or "портрет пока не сформирован"
        await update.effective_message.reply_text(
            f"Сбор «Моя личность»: {enabled}\n\nТекущий портрет:\n{portrait}",
            reply_markup=main_menu_keyboard(),
        )

    async def _handle_profile_callback(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        action: str,
    ) -> None:
        if action == "start":
            await self._start_profile_flow(context, chat_id)
            return
        if action == "view":
            await self._show_profile_detail(context, chat_id, with_editor=True)
            return
        if action == "menu":
            clear_profile_state(context.user_data)
            await self._show_profile_menu(context, chat_id)
            return
        if action == "edit_menu":
            clear_profile_state(context.user_data)
            await self._show_profile_detail(context, chat_id, with_editor=True)
            return
        if action == "time":
            await self._prompt_user_time(context, chat_id)
            return
        if action == "edit_name":
            await self._prompt_profile_field(context, chat_id, "single_name")
            return
        if action == "edit_birth_year":
            await self._prompt_profile_field(context, chat_id, "single_birth_year")
            return
        if action == "edit_location":
            await self._prompt_profile_field(context, chat_id, "single_location")
            return
        if action == "edit_program":
            set_profile_state(context.user_data, "single_program_select")
            await context.bot.send_message(
                chat_id,
                "Выбери программу из списка или укажи свою.",
                reply_markup=profile_program_keyboard(),
            )
            return
        if action == "edit_about_me":
            await self._prompt_profile_field(context, chat_id, "single_about_me")
            return
        if action == "edit_user_time":
            await self._prompt_profile_field(context, chat_id, "user_time_only")
            return
        if action == "cancel":
            clear_profile_state(context.user_data)
            await context.bot.send_message(chat_id, "Заполнение анкеты отменено.")
            await self._show_profile_menu(context, chat_id)

    async def _start_profile_flow(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
    ) -> None:
        clear_all_state(context.user_data)
        set_profile_state(context.user_data, "name")
        await context.bot.send_message(
            chat_id,
            "Анкета. Шаг 1 из 6.\nНапиши имя или псевдоним.\nЧтобы пропустить — напиши «Пропустить».",
        )

    async def _prompt_user_time(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
    ) -> None:
        clear_all_state(context.user_data)
        set_profile_state(context.user_data, "user_time_only")
        server_now = datetime.now(UTC).strftime("%H:%M")
        await context.bot.send_message(
            chat_id,
            "Отправь своё текущее местное время в формате ЧЧ:ММ.\n"
            f"Сейчас серверное время: {server_now} UTC.\n"
            "Чтобы пропустить — напиши «Пропустить».",
        )

    async def _prompt_profile_field(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        step: str,
    ) -> None:
        clear_all_state(context.user_data)
        set_profile_state(context.user_data, step)
        prompts = {
            "single_name": "Напиши имя или псевдоним.\nЧтобы очистить поле — напиши «Пропустить».",
            "single_birth_year": "Напиши год рождения в формате ГГГГ.\nЧтобы очистить поле — напиши «Пропустить».",
            "single_location": "Напиши место нахождения.\nЧтобы очистить поле — напиши «Пропустить».",
            "single_about_me": "Напиши короткое описание о себе.\nЧтобы очистить поле — напиши «Пропустить».",
            "user_time_only": (
                "Отправь своё текущее местное время в формате ЧЧ:ММ.\n"
                f"Сейчас серверное время: {datetime.now(UTC).strftime('%H:%M')} UTC.\n"
                "Чтобы очистить или не указывать время — напиши «Пропустить»."
            ),
        }
        await context.bot.send_message(chat_id, prompts[step])

    async def _handle_profile_program_callback(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        program_id: str,
    ) -> None:
        profile_state = get_profile_state(context.user_data) or {}
        single_edit = str(profile_state.get("step", "")).startswith("single_")

        if program_id == constants.PROGRAM_SKIP:
            self.db.update_user_settings(chat_id, recovery_program=None)
            if single_edit:
                clear_profile_state(context.user_data)
                await self._show_profile_detail(context, chat_id, with_editor=True)
                return
            await self._prompt_about_me(context, chat_id)
            return
        if program_id == constants.PROGRAM_CUSTOM:
            set_profile_state(
                context.user_data,
                "single_program_custom" if single_edit else "program_custom",
            )
            await context.bot.send_message(
                chat_id,
                "Напиши название своей программы.\nЧтобы пропустить — напиши «Пропустить».",
            )
            return

        label = dict(constants.PROGRAM_OPTIONS).get(program_id, "")
        self.db.update_user_settings(chat_id, recovery_program=label or None)
        if single_edit:
            clear_profile_state(context.user_data)
            await self._show_profile_detail(context, chat_id, with_editor=True)
            return
        await self._prompt_about_me(context, chat_id)

    async def _handle_profile_input(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        text: str,
        profile_state: dict[str, Any],
    ) -> None:
        message = update.effective_message
        chat = update.effective_chat
        if message is None or chat is None:
            return

        step = str(profile_state["step"])
        normalized = text.strip()
        is_skip = normalized.lower() == constants.BUTTON_SKIP.lower()

        if step == "name":
            self.db.update_user_settings(chat.id, name=None if is_skip else normalized)
            set_profile_state(context.user_data, "birth_year")
            await message.reply_text(
                "Шаг 2 из 6.\nНапиши год рождения, например 1988.\nЧтобы пропустить — напиши «Пропустить»."
            )
            return

        if step == "birth_year":
            if is_skip:
                birth_year = None
            else:
                if not normalized.isdigit() or len(normalized) != 4:
                    await message.reply_text("Укажи год в формате ГГГГ или напиши «Пропустить».")
                    return
                birth_year = int(normalized)
            self.db.update_user_settings(chat.id, birth_year=birth_year)
            set_profile_state(context.user_data, "location")
            await message.reply_text(
                "Шаг 3 из 6.\nНапиши место нахождения.\nЧтобы пропустить — напиши «Пропустить»."
            )
            return

        if step == "single_name":
            self.db.update_user_settings(chat.id, name=None if is_skip else normalized)
            clear_profile_state(context.user_data)
            await message.reply_text("Поле «Имя» сохранено.")
            await self._show_profile_detail(context, chat.id, with_editor=True)
            return

        if step == "single_birth_year":
            if is_skip:
                birth_year = None
            else:
                if not normalized.isdigit() or len(normalized) != 4:
                    await message.reply_text("Укажи год в формате ГГГГ или напиши «Пропустить».")
                    return
                birth_year = int(normalized)
            self.db.update_user_settings(chat.id, birth_year=birth_year)
            clear_profile_state(context.user_data)
            await message.reply_text("Поле «Год рождения» сохранено.")
            await self._show_profile_detail(context, chat.id, with_editor=True)
            return

        if step == "location":
            self.db.update_user_settings(chat.id, location=None if is_skip else normalized)
            set_profile_state(context.user_data, "program_select")
            await message.reply_text(
                "Шаг 4 из 6.\nВыбери программу из списка или укажи свою.",
                reply_markup=profile_program_keyboard(),
            )
            return

        if step == "single_location":
            self.db.update_user_settings(chat.id, location=None if is_skip else normalized)
            clear_profile_state(context.user_data)
            await message.reply_text("Поле «Место нахождения» сохранено.")
            await self._show_profile_detail(context, chat.id, with_editor=True)
            return

        if step == "program_select":
            await message.reply_text(
                "Выбери программу кнопкой ниже или нажми «Отмена».",
                reply_markup=profile_program_keyboard(),
            )
            return

        if step == "single_program_select":
            await message.reply_text(
                "Выбери программу кнопкой ниже или нажми «Отмена».",
                reply_markup=profile_program_keyboard(),
            )
            return

        if step in {"program_custom", "single_program_custom"}:
            self.db.update_user_settings(chat.id, recovery_program=None if is_skip else normalized)
            if step == "single_program_custom":
                clear_profile_state(context.user_data)
                await message.reply_text("Поле «Программа» сохранено.")
                await self._show_profile_detail(context, chat.id, with_editor=True)
                return
            await self._prompt_about_me(context, chat.id)
            return

        if step == "about_me":
            self.db.update_user_settings(chat.id, about_me=None if is_skip else normalized)
            set_profile_state(context.user_data, "user_time")
            server_now = datetime.now(UTC).strftime("%H:%M")
            await message.reply_text(
                "Шаг 6 из 6.\nЕсли хочешь, отправь своё текущее местное время в формате ЧЧ:ММ.\n"
                f"Сейчас серверное время: {server_now} UTC.\n"
                "Чтобы пропустить — напиши «Пропустить».",
            )
            return

        if step == "single_about_me":
            self.db.update_user_settings(chat.id, about_me=None if is_skip else normalized)
            clear_profile_state(context.user_data)
            await message.reply_text("Поле «Описание о себе» сохранено.")
            await self._show_profile_detail(context, chat.id, with_editor=True)
            return

        if step in {"user_time", "user_time_only"}:
            if is_skip:
                if step == "user_time_only":
                    self.db.update_user_settings(chat.id, utc_offset_minutes=None)
                clear_profile_state(context.user_data)
                if step == "user_time_only":
                    await message.reply_text("Поле «Текущее время» очищено.")
                    await self._show_profile_detail(context, chat.id, with_editor=True)
                    return
                await self._finish_profile_flow(message, context, chat.id)
                return

            offset_minutes = self._parse_user_time_offset(normalized)
            if offset_minutes is None:
                await message.reply_text("Укажи время в формате ЧЧ:ММ или напиши «Пропустить».")
                return

            self.db.update_user_settings(chat.id, utc_offset_minutes=offset_minutes)
            if step == "user_time_only":
                clear_profile_state(context.user_data)
                await message.reply_text(
                    "Текущее время пользователя сохранено.",
                )
                await self._show_profile_detail(context, chat.id, with_editor=True)
                return

            await self._finish_profile_flow(message, context, chat.id)
            return

    async def _prompt_about_me(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
    ) -> None:
        set_profile_state(context.user_data, "about_me")
        await context.bot.send_message(
            chat_id,
            "Шаг 5 из 6.\nНапиши короткое описание о себе.\nЧтобы пропустить — напиши «Пропустить».",
        )

    async def _finish_profile_flow(
        self,
        message,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
    ) -> None:
        clear_profile_state(context.user_data)
        await message.reply_text(
            "Анкета сохранена.",
            reply_markup=main_menu_keyboard(),
        )
        await self._show_profile_menu(context, chat_id)

    async def _show_profile_menu(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        message=None,
    ) -> None:
        text = self._render_profile_summary(chat_id)
        if message is not None:
            await message.reply_text(text, reply_markup=main_menu_keyboard())
            await message.reply_text(
                "Открой анкету для заполнения, просмотра или точечного редактирования.",
                reply_markup=profile_menu_keyboard(),
            )
            return
        await context.bot.send_message(chat_id, text, reply_markup=main_menu_keyboard())
        await context.bot.send_message(
            chat_id,
            "Открой анкету для заполнения, просмотра или точечного редактирования.",
            reply_markup=profile_menu_keyboard(),
        )

    async def _show_profile_detail(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        *,
        with_editor: bool = False,
    ) -> None:
        text = self._render_profile_summary(chat_id)
        reply_markup = profile_detail_keyboard() if with_editor else profile_menu_keyboard()
        await context.bot.send_message(chat_id, text, reply_markup=reply_markup)

    async def on_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        message = update.effective_message
        chat = update.effective_chat
        user = update.effective_user
        if message is None or chat is None or user is None or not message.text:
            return

        self.db.ensure_user_settings(chat.id, name=user.first_name)
        text = message.text.strip()
        if text.lower() == constants.BUTTON_CANCEL.lower():
            clear_all_state(context.user_data)
            await message.reply_text(
                "Действие отменено.",
                reply_markup=main_menu_keyboard(),
            )
            return

        answer_state = get_answer_state(context.user_data)
        if answer_state:
            await self._handle_answer_input(update, context, text, answer_state)
            return

        profile_state = get_profile_state(context.user_data)
        if profile_state:
            await self._handle_profile_input(update, context, text, profile_state)
            return

        input_state = get_input_state(context.user_data)
        if input_state:
            await self._handle_entry_input(update, context, text, input_state)
            return

        if text == constants.BUTTON_NEW_SITUATION:
            await self._prompt_for_entry(update, context, constants.ENTRY_TYPE_SITUATION)
            return
        if text == constants.BUTTON_SELF_NOTE:
            await self._prompt_for_entry(update, context, constants.ENTRY_TYPE_SELF_NOTE)
            return
        if text == constants.BUTTON_REMINDER:
            await self._prompt_for_entry(update, context, constants.ENTRY_TYPE_REMINDER)
            return
        if text == constants.BUTTON_NOTE:
            await self._prompt_for_entry(update, context, constants.ENTRY_TYPE_NOTE)
            return
        if text == constants.BUTTON_PENDING:
            await self._show_sessions_list(
                update,
                chat.id,
                statuses=(constants.SESSION_STATUS_NEW, constants.SESSION_STATUS_IN_PROGRESS),
                title="Отложенные ситуации",
            )
            return
        if text == constants.BUTTON_COMPLETED:
            await self._show_sessions_list(
                update,
                chat.id,
                statuses=(constants.SESSION_STATUS_COMPLETED,),
                title="Проработанные ситуации",
            )
            return
        if text == constants.BUTTON_PROFILE:
            await self.profile_command(update, context)
            return
        if text == constants.BUTTON_MAIN_MENU:
            clear_all_state(context.user_data)
            await message.reply_text(
                constants.SITUATION_MENU_TEXT,
                reply_markup=main_menu_keyboard(),
            )
            return

        await message.reply_text(
            "Не совсем понял сообщение. Выбери действие из меню или напиши «Отмена».",
            reply_markup=main_menu_keyboard(),
        )

    async def on_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        chat = update.effective_chat
        user = update.effective_user
        if query is None or chat is None or user is None:
            return

        self.db.ensure_user_settings(chat.id, name=user.first_name)
        await query.answer()
        data = query.data or ""

        if data == "menu:root":
            clear_all_state(context.user_data)
            await context.bot.send_message(
                chat_id=chat.id,
                text=constants.SITUATION_MENU_TEXT,
                reply_markup=main_menu_keyboard(),
            )
            return

        if data.startswith("profile_program:"):
            _, program_id = data.split(":", maxsplit=1)
            await self._handle_profile_program_callback(context, chat.id, program_id)
            return

        if data.startswith("profile:"):
            _, action = data.split(":", maxsplit=1)
            await self._handle_profile_callback(context, chat.id, action)
            return

        if data.startswith("sit:"):
            _, action, raw_id = data.split(":", maxsplit=2)
            await self._handle_situation_action(
                update=update,
                context=context,
                action=action,
                situation_id=int(raw_id),
            )
            return

        if data.startswith("session:"):
            _, action, session_uid = data.split(":", maxsplit=2)
            await self._handle_session_action(
                update=update,
                context=context,
                action=action,
                session_uid=session_uid,
            )
            return

    async def _prompt_for_entry(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        entry_type: str,
    ) -> None:
        clear_answer_state(context.user_data)
        set_input_state(context.user_data, entry_type)

        prompts = {
            constants.ENTRY_TYPE_SITUATION: (
                "Опиши ситуацию: что произошло, кто участвовал, что ты делал, чувствовал или думал.\n"
                "Чтобы отменить — напиши Отмена."
            ),
            constants.ENTRY_TYPE_SELF_NOTE: (
                "Напиши короткую заметку для самоанализа.\n"
                "Чтобы отменить — напиши Отмена."
            ),
            constants.ENTRY_TYPE_REMINDER: (
                "Напиши текст напоминалки, например: «позвонить спонсору».\n"
                "Чтобы отменить — напиши Отмена."
            ),
            constants.ENTRY_TYPE_NOTE: (
                "Напиши любую заметку по дню.\n"
                "Чтобы отменить — напиши Отмена."
            ),
        }
        await update.effective_message.reply_text(prompts[entry_type])

    async def _handle_entry_input(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        text: str,
        input_state: dict[str, Any],
    ) -> None:
        message = update.effective_message
        chat = update.effective_chat
        if message is None or chat is None:
            return

        entry_type = str(input_state["entry_type"])
        clear_input_state(context.user_data)
        situation = self.db.create_situation(chat.id, entry_type, text)

        if entry_type == constants.ENTRY_TYPE_SITUATION:
            await message.reply_text(
                "Ситуация сохранена. Выбери, что сделать дальше с этой ситуацией.",
                reply_markup=situation_actions_keyboard(situation["id"]),
            )
            return

        await message.reply_text(
            "Запись сохранена.",
            reply_markup=main_menu_keyboard(),
        )

    async def _handle_situation_action(
        self,
        *,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        action: str,
        situation_id: int,
    ) -> None:
        message = update.effective_message
        chat = update.effective_chat
        user = update.effective_user
        if message is None or chat is None or user is None:
            return

        situation = self.db.get_situation(situation_id)
        if not situation or int(situation["chat_id"]) != chat.id:
            await context.bot.send_message(chat.id, "Ситуация не найдена.")
            return

        user_settings = self._get_effective_user_settings(chat.id)

        try:
            if action == constants.CALLBACK_ACTION_ANALYZE:
                cache_key = f"situation:{situation_id}:analyze"
                if not self._has_cached_response(cache_key):
                    prompt = build_analysis_prompt(situation["text"], user_settings)
                    await self._send_admin_prompt_if_needed(
                        context,
                        requester_chat_id=chat.id,
                        title="Разобрать ситуацию",
                        prompt=prompt,
                    )
                result = await self.ai.analyze_situation(
                    chat_id=chat.id,
                    situation_id=situation_id,
                    situation_text=situation["text"],
                    user_settings=user_settings,
                )
                await self._send_long_text(context, chat.id, result)
                return

            if action == constants.CALLBACK_ACTION_RECOMMEND:
                cache_key = f"situation:{situation_id}:recommend"
                if not self._has_cached_response(cache_key):
                    prompt = build_recommendations_prompt(situation["text"], user_settings)
                    await self._send_admin_prompt_if_needed(
                        context,
                        requester_chat_id=chat.id,
                        title="Рекомендации по ситуации",
                        prompt=prompt,
                    )
                result = await self.ai.recommend_for_situation(
                    chat_id=chat.id,
                    situation_id=situation_id,
                    situation_text=situation["text"],
                    user_settings=user_settings,
                )
                await self._send_long_text(context, chat.id, result)
                return

            if action == constants.CALLBACK_ACTION_WORK:
                await self._prepare_session_for_situation(
                    context=context,
                    chat_id=chat.id,
                    situation=situation,
                    user_settings=user_settings,
                    start_immediately=True,
                )
                return

            if action == constants.CALLBACK_ACTION_POSTPONE:
                await self._prepare_session_for_situation(
                    context=context,
                    chat_id=chat.id,
                    situation=situation,
                    user_settings=user_settings,
                    start_immediately=False,
                )
                return

            if action == constants.CALLBACK_ACTION_MENU:
                clear_all_state(context.user_data)
                await context.bot.send_message(
                    chat_id=chat.id,
                    text=constants.SITUATION_MENU_TEXT,
                    reply_markup=main_menu_keyboard(),
                )
                return
        except Exception as exc:
            await self._handle_ai_exception(context, chat.id, exc)

    async def _prepare_session_for_situation(
        self,
        *,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        situation: dict[str, Any],
        user_settings: dict[str, Any],
        start_immediately: bool,
    ) -> None:
        existing = self.db.get_latest_open_session_for_situation(chat_id, situation["id"])
        if existing:
            session_uid = existing["session_uid"]
            if start_immediately:
                await self._start_session(context, chat_id, session_uid)
            else:
                await context.bot.send_message(
                    chat_id,
                    "Сессия уже создана и доступна в списке отложенных ситуаций.",
                )
                await self._send_session_details(context, chat_id, session_uid)
            return

        questions = await self.ai.generate_questions(
            chat_id=chat_id,
            situation_text=situation["text"],
            user_settings=user_settings,
        )
        session = self.db.create_session(chat_id, situation["id"], questions)

        if start_immediately:
            await self._start_session(context, chat_id, session["session_uid"])
            return

        await context.bot.send_message(
            chat_id,
            "Вопросы для проработки сохранены. Ситуация добавлена в отложенные.",
        )
        await self._send_session_details(context, chat_id, session["session_uid"])

    async def _start_session(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        session_uid: str,
    ) -> None:
        session = self.db.get_session(session_uid)
        if not session:
            await context.bot.send_message(chat_id, "Сессия не найдена.")
            return

        questions = session["questions"]
        current_index = int(session["current_index"])
        if current_index >= len(questions):
            await context.bot.send_message(chat_id, "Все вопросы уже пройдены.")
            return

        self.db.update_session(
            session_uid,
            status=constants.SESSION_STATUS_IN_PROGRESS,
            current_index=current_index,
        )
        set_answer_state(context.user_data, session_uid, current_index)
        await context.bot.send_message(
            chat_id,
            f"Вопрос {current_index + 1} из {len(questions)}:\n\n{questions[current_index]}",
        )

    async def _handle_answer_input(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        text: str,
        answer_state: dict[str, Any],
    ) -> None:
        message = update.effective_message
        chat = update.effective_chat
        if message is None or chat is None:
            return

        session_uid = str(answer_state["session_uid"])
        question_index = int(answer_state["question_index"])
        session = self.db.get_session(session_uid)
        if not session:
            clear_answer_state(context.user_data)
            await message.reply_text("Сессия не найдена.", reply_markup=main_menu_keyboard())
            return

        questions = session["questions"]
        if question_index >= len(questions):
            clear_answer_state(context.user_data)
            await self._complete_session(context, chat.id, session_uid)
            return

        question_text = questions[question_index]
        self.db.save_answer(chat.id, session_uid, question_index, question_text, text)

        next_index = question_index + 1
        if next_index < len(questions):
            self.db.update_session(
                session_uid,
                status=constants.SESSION_STATUS_IN_PROGRESS,
                current_index=next_index,
            )
            set_answer_state(context.user_data, session_uid, next_index)
            await message.reply_text(
                f"Вопрос {next_index + 1} из {len(questions)}:\n\n{questions[next_index]}"
            )
            return

        clear_answer_state(context.user_data)
        self.db.update_session(
            session_uid,
            status=constants.SESSION_STATUS_COMPLETED,
            current_index=len(questions),
            completed_at=datetime.now(UTC).isoformat(),
        )
        await self._complete_session(context, chat.id, session_uid)

    async def _complete_session(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        session_uid: str,
    ) -> None:
        await context.bot.send_message(
            chat_id,
            "Проработка завершена. Можно открыть ассистента ИИ, поделиться текстом или вернуться в меню.",
            reply_markup=completed_session_keyboard(session_uid),
        )

    async def _handle_session_action(
        self,
        *,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        action: str,
        session_uid: str,
    ) -> None:
        chat = update.effective_chat
        if chat is None:
            return

        if action == "open":
            await self._send_session_details(context, chat.id, session_uid)
            return
        if action == "start":
            await self._start_session(context, chat.id, session_uid)
            return
        if action == "share":
            await self._share_session(context, chat.id, session_uid)
            return
        if action == "assistant":
            await self._send_assistant_response(context, chat.id, session_uid)
            return

    async def _show_sessions_list(
        self,
        update: Update,
        chat_id: int,
        *,
        statuses: tuple[int, ...],
        title: str,
    ) -> None:
        sessions = self.db.list_sessions(chat_id, statuses)
        user_settings = self._get_effective_user_settings(chat_id)
        for session in sessions:
            session["preview"] = self._preview_text(session["situation_text"])
            session["created_label"] = format_created_at(
                session["created_at"],
                user_settings.get("timezone"),
                user_settings.get("utc_offset_minutes"),
            )

        if not sessions:
            await update.effective_message.reply_text(
                f"{title}: пока пусто.",
                reply_markup=main_menu_keyboard(),
            )
            return

        await update.effective_message.reply_text(
            title,
            reply_markup=sessions_keyboard(sessions, "🧩 Ситуации по дню"),
        )

    async def _send_session_details(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        session_uid: str,
    ) -> None:
        bundle = self.db.get_session_bundle(session_uid)
        if not bundle:
            await context.bot.send_message(chat_id, "Сессия не найдена.")
            return

        session, situation, answers = bundle
        status_label = {
            constants.SESSION_STATUS_NEW: "создана",
            constants.SESSION_STATUS_IN_PROGRESS: "в процессе",
            constants.SESSION_STATUS_COMPLETED: "завершена",
        }.get(session["status"], "неизвестно")

        lines = [
            f"Статус: {status_label}",
            "",
            "Ситуация:",
            situation["text"],
        ]

        if answers:
            lines.extend(["", "Вопросы и ответы:"])
            for answer in answers:
                lines.append(f"{answer['question_index'] + 1}. {answer['question_text']}")
                lines.append(f"Ответ: {answer['answer_text']}")
                lines.append("")

        text = "\n".join(lines).strip()
        chunks = split_message(text)
        for chunk in chunks[:-1]:
            await context.bot.send_message(chat_id, chunk)
        await context.bot.send_message(
            chat_id,
            chunks[-1],
            reply_markup=session_detail_keyboard(
                session_uid=session_uid,
                can_start=session["status"] == constants.SESSION_STATUS_NEW,
                can_continue=session["status"] == constants.SESSION_STATUS_IN_PROGRESS,
                can_assistant=session["status"] == constants.SESSION_STATUS_COMPLETED,
                can_share=bool(answers),
            ),
        )

    async def _share_session(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        session_uid: str,
    ) -> None:
        bundle = self.db.get_session_bundle(session_uid)
        if not bundle:
            await context.bot.send_message(chat_id, "Сессия не найдена.")
            return

        session, situation, answers = bundle
        if not answers:
            await context.bot.send_message(chat_id, "Пока нет ответов для отправки.")
            return

        user_settings = self._get_effective_user_settings(chat_id)
        text = build_share_text(
            situation_text=situation["text"],
            answers=answers,
            created_at=session["created_at"],
            timezone_name=user_settings.get("timezone"),
            utc_offset_minutes=user_settings.get("utc_offset_minutes"),
            bot_link=self.settings.bot_link,
        )
        for chunk in split_message(text):
            await context.bot.send_message(chat_id, chunk)

    async def _send_assistant_response(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        session_uid: str,
    ) -> None:
        bundle = self.db.get_session_bundle(session_uid)
        if not bundle:
            await context.bot.send_message(chat_id, "Сессия не найдена.")
            return

        session, situation, answers = bundle
        if session["status"] != constants.SESSION_STATUS_COMPLETED:
            await context.bot.send_message(
                chat_id,
                "Ассистент ИИ доступен после завершения всех вопросов.",
            )
            return

        user_settings = self._get_effective_user_settings(chat_id)
        cache_key = f"session:{session_uid}:assistant"
        if not self._has_cached_response(cache_key):
            prompt = build_assistant_prompt(situation["text"], answers, user_settings)
            await self._send_admin_prompt_if_needed(
                context,
                requester_chat_id=chat_id,
                title="Ассистент ИИ по ситуации",
                prompt=prompt,
            )

        try:
            result = await self.ai.assistant_for_session(
                chat_id=chat_id,
                session_uid=session_uid,
                situation_text=situation["text"],
                answers=answers,
                user_settings=user_settings,
            )
        except Exception as exc:
            await self._handle_ai_exception(context, chat_id, exc)
            return

        await self._send_long_text(context, chat_id, result)

    async def _send_admin_prompt_if_needed(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        *,
        requester_chat_id: int,
        title: str,
        prompt: str,
    ) -> None:
        if requester_chat_id not in self.settings.admin_chat_ids:
            return

        for admin_chat_id in self.settings.admin_chat_ids:
            header = f"📋 Промпт для {title}\n\n"
            for chunk in split_message(prompt, chunk_size=3000):
                await context.bot.send_message(
                    admin_chat_id,
                    f"{header}<pre>{html.escape(chunk)}</pre>",
                    parse_mode=ParseMode.HTML,
                )
                header = ""

    async def _send_long_text(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        text: str,
    ) -> None:
        for chunk in split_message(text):
            await context.bot.send_message(chat_id, chunk)

    async def _handle_ai_exception(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        chat_id: int,
        exc: Exception,
    ) -> None:
        if isinstance(exc, AIRequestInProgress):
            await context.bot.send_message(chat_id, "Запрос уже обрабатывается. Попробуй чуть позже.")
            return
        if isinstance(exc, AIDailyLimitExceeded):
            await context.bot.send_message(chat_id, "Лимит запросов к ИИ на сегодня исчерпан.")
            return
        if isinstance(exc, AIInvalidResponse):
            await context.bot.send_message(
                chat_id,
                "ИИ вернул ответ в неподходящем формате. Попробуй ещё раз чуть позже.",
            )
            return
        await context.bot.send_message(
            chat_id,
            "ИИ временно недоступен. Сохраненные данные не потеряны, попробуй позже.",
        )

    def _preview_text(self, text: str) -> str:
        cleaned = " ".join(text.split())
        if len(cleaned) <= constants.SESSION_PREVIEW_LIMIT:
            return cleaned
        return f"{cleaned[: constants.SESSION_PREVIEW_LIMIT - 1]}…"

    def _render_profile_summary(self, chat_id: int) -> str:
        settings = self._get_effective_user_settings(chat_id)
        offset_minutes = settings.get("utc_offset_minutes")
        if offset_minutes is None:
            time_text = "не указано"
        else:
            sign = "+" if int(offset_minutes) >= 0 else "-"
            hours, minutes = divmod(abs(int(offset_minutes)), 60)
            time_text = f"{sign}{hours:02d}:{minutes:02d} от серверного времени"

        return (
            "Анкета пользователя:\n"
            f"Имя: {settings.get('name') or 'не указано'}\n"
            f"Год рождения: {settings.get('birth_year') or 'не указан'}\n"
            f"Место нахождения: {settings.get('location') or 'не указано'}\n"
            f"Программа: {settings.get('recovery_program') or 'не указана'}\n"
            f"Описание о себе: {settings.get('about_me') or 'не указано'}\n"
            f"Смещение времени: {time_text}"
        )

    def _parse_user_time_offset(self, value: str) -> int | None:
        try:
            hour_str, minute_str = value.split(":", maxsplit=1)
            hours = int(hour_str)
            minutes = int(minute_str)
        except ValueError:
            return None

        if hours < 0 or hours > 23 or minutes < 0 or minutes > 59:
            return None

        server_now = datetime.now(UTC)
        user_minutes = hours * 60 + minutes
        server_minutes = server_now.hour * 60 + server_now.minute
        delta = user_minutes - server_minutes
        while delta <= -720:
            delta += 1440
        while delta > 720:
            delta -= 1440
        return delta

    def _get_effective_user_settings(self, chat_id: int) -> dict[str, Any]:
        user_settings = self.db.get_user_settings(chat_id)
        return user_settings

    def _has_cached_response(self, cache_key: str) -> bool:
        cache = self.db.get_ai_cache(cache_key)
        return bool(cache and cache.get("response_text"))


def build_application(settings: Settings | None = None) -> Application:
    settings = settings or load_settings()
    if not settings.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured")

    bot = SituationBot(settings)
    application = Application.builder().token(settings.telegram_bot_token).build()
    application.add_handler(CommandHandler("start", bot.start))
    application.add_handler(CommandHandler("help", bot.help_command))
    application.add_handler(CommandHandler("profile", bot.profile_command))
    application.add_handler(CommandHandler("personality_on", bot.personality_on))
    application.add_handler(CommandHandler("personality_off", bot.personality_off))
    application.add_handler(CommandHandler("personality_status", bot.personality_status))
    application.add_handler(CallbackQueryHandler(bot.on_callback))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, bot.on_text))
    return application
