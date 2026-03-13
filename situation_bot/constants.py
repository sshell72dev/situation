SITUATION_MENU_TEXT = (
    "🧩 Ситуации по дню — здесь можно записывать важные ситуации за день "
    "и прорабатывать их с помощью самоанализа и ИИ."
)

HELP_TEXT = (
    "Команды:\n"
    "/start — открыть главное меню\n"
    "/help — краткая справка\n"
    "/profile — открыть анкету\n"
    "/personality_on — включить сбор блока «Моя личность»\n"
    "/personality_off — выключить сбор блока «Моя личность»\n"
    "/personality_status — показать текущий статус\n\n"
    "Во время ввода любой записи или ответа на вопрос можно написать «Отмена»."
)

BUTTON_NEW_SITUATION = "📝 Записать ситуацию"
BUTTON_SELF_NOTE = "✍️ Заметка для самоанализа"
BUTTON_REMINDER = "⏰ Напоминалка"
BUTTON_NOTE = "📎 Просто заметки"
BUTTON_PENDING = "🕒 Отложенные ситуации"
BUTTON_COMPLETED = "📚 Проработанные ситуации"
BUTTON_PROFILE = "⚙️ Анкета"
BUTTON_MAIN_MENU = "🏠 Главное меню"
BUTTON_CANCEL = "Отмена"
BUTTON_SKIP = "Пропустить"

ENTRY_TYPE_SITUATION = "situation"
ENTRY_TYPE_SELF_NOTE = "self_note"
ENTRY_TYPE_REMINDER = "reminder"
ENTRY_TYPE_NOTE = "note"

SESSION_STATUS_NEW = 0
SESSION_STATUS_IN_PROGRESS = 1
SESSION_STATUS_COMPLETED = 2

CALLBACK_ACTION_ANALYZE = "analyze"
CALLBACK_ACTION_RECOMMEND = "recommend"
CALLBACK_ACTION_WORK = "work"
CALLBACK_ACTION_POSTPONE = "postpone"
CALLBACK_ACTION_MENU = "menu"

PROGRAM_SKIP = "__skip__"
PROGRAM_CUSTOM = "__custom__"

PROGRAM_OPTIONS = (
    ("na", "Анонимные Наркоманы"),
    ("aa", "Анонимные Алкоголики"),
    ("al_anon", "Ал-Анон"),
    ("coa", "Взрослые дети алкоголиков"),
    (PROGRAM_CUSTOM, "Своя программа"),
    (PROGRAM_SKIP, "Не указывать"),
)

MAX_SHARE_CHUNK = 3900
SESSION_PREVIEW_LIMIT = 60
