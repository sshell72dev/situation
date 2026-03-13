from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup

from situation_bot import constants


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [constants.BUTTON_NEW_SITUATION, constants.BUTTON_SELF_NOTE],
            [constants.BUTTON_REMINDER, constants.BUTTON_NOTE],
            [constants.BUTTON_PENDING, constants.BUTTON_COMPLETED],
            [constants.BUTTON_PROFILE, constants.BUTTON_MAIN_MENU],
        ],
        resize_keyboard=True,
    )


def situation_actions_keyboard(situation_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "✅ Разобрать ситуацию",
                    callback_data=f"sit:{constants.CALLBACK_ACTION_ANALYZE}:{situation_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    "💡 Рекомендации по ситуации",
                    callback_data=f"sit:{constants.CALLBACK_ACTION_RECOMMEND}:{situation_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    "🔍 Проработка ситуации",
                    callback_data=f"sit:{constants.CALLBACK_ACTION_WORK}:{situation_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    "⏱ Отложить",
                    callback_data=f"sit:{constants.CALLBACK_ACTION_POSTPONE}:{situation_id}",
                )
            ],
            [
                InlineKeyboardButton(
                    "⬅️ В главное меню блока",
                    callback_data=f"sit:{constants.CALLBACK_ACTION_MENU}:{situation_id}",
                )
            ],
        ]
    )


def sessions_keyboard(
    sessions: list[dict],
    empty_text: str,
) -> InlineKeyboardMarkup | None:
    if not sessions:
        return None

    rows = []
    for session in sessions:
        label = f"{session['created_label']} | {session['preview']}"
        rows.append(
            [InlineKeyboardButton(label, callback_data=f"session:open:{session['session_uid']}")]
        )
    rows.append([InlineKeyboardButton(empty_text, callback_data="menu:root")])
    return InlineKeyboardMarkup(rows)


def session_detail_keyboard(
    session_uid: str,
    can_start: bool,
    can_continue: bool,
    can_assistant: bool,
    can_share: bool,
) -> InlineKeyboardMarkup:
    rows = []
    if can_start:
        rows.append(
            [InlineKeyboardButton("▶️ Начать проработку", callback_data=f"session:start:{session_uid}")]
        )
    if can_continue:
        rows.append(
            [InlineKeyboardButton("➡️ Продолжить", callback_data=f"session:start:{session_uid}")]
        )
    if can_assistant:
        rows.append(
            [InlineKeyboardButton("🤖 Ассистент ИИ по ситуации", callback_data=f"session:assistant:{session_uid}")]
        )
    if can_share:
        rows.append(
            [InlineKeyboardButton("📤 Поделиться текстом", callback_data=f"session:share:{session_uid}")]
        )
    rows.append([InlineKeyboardButton("🧩 Ситуации по дню", callback_data="menu:root")])
    rows.append([InlineKeyboardButton("🏠 Главное меню", callback_data="menu:root")])
    return InlineKeyboardMarkup(rows)


def completed_session_keyboard(session_uid: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "🤖 Ассистент ИИ по ситуации",
                    callback_data=f"session:assistant:{session_uid}",
                )
            ],
            [
                InlineKeyboardButton(
                    "📤 Поделиться текстом",
                    callback_data=f"session:share:{session_uid}",
                )
            ],
            [InlineKeyboardButton("🧩 Ситуации по дню", callback_data="menu:root")],
            [InlineKeyboardButton("🏠 Главное меню", callback_data="menu:root")],
        ]
    )


def profile_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("👁️ Просмотр анкеты", callback_data="profile:view")],
            [InlineKeyboardButton("✏️ Редактировать по полям", callback_data="profile:edit_menu")],
            [InlineKeyboardButton("✏️ Заполнить анкету", callback_data="profile:start")],
            [InlineKeyboardButton("🕒 Указать текущее время", callback_data="profile:time")],
            [InlineKeyboardButton("🧩 Ситуации по дню", callback_data="menu:root")],
        ]
    )


def profile_program_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(label, callback_data=f"profile_program:{program_id}")]
        for program_id, label in constants.PROGRAM_OPTIONS
    ]
    rows.append([InlineKeyboardButton("Отмена", callback_data="profile:cancel")])
    return InlineKeyboardMarkup(rows)


def profile_detail_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Имя", callback_data="profile:edit_name")],
            [InlineKeyboardButton("Год рождения", callback_data="profile:edit_birth_year")],
            [InlineKeyboardButton("Место нахождения", callback_data="profile:edit_location")],
            [InlineKeyboardButton("Программа", callback_data="profile:edit_program")],
            [InlineKeyboardButton("Описание о себе", callback_data="profile:edit_about_me")],
            [InlineKeyboardButton("Текущее время", callback_data="profile:edit_user_time")],
            [InlineKeyboardButton("⬅️ Назад", callback_data="profile:menu")],
        ]
    )
