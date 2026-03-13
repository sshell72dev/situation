from pathlib import Path

from situation_bot import constants
from situation_bot.db import Database


def test_database_flow(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.sqlite3")
    db.init_schema()

    settings = db.ensure_user_settings(123, name="Test User")
    assert settings["name"] == "Test User"
    updated = db.update_user_settings(
        123,
        birth_year=1988,
        location="Москва",
        recovery_program="Анонимные Наркоманы",
        about_me="Люблю честный самоанализ.",
        utc_offset_minutes=180,
    )
    assert updated["birth_year"] == 1988
    assert updated["recovery_program"] == "Анонимные Наркоманы"
    assert updated["utc_offset_minutes"] == 180

    situation = db.create_situation(123, constants.ENTRY_TYPE_SITUATION, "Тестовая ситуация")
    assert situation["type"] == constants.ENTRY_TYPE_SITUATION

    session = db.create_session(123, situation["id"], ["Вопрос 1", "Вопрос 2"])
    assert session["status"] == constants.SESSION_STATUS_NEW
    assert session["questions"] == ["Вопрос 1", "Вопрос 2"]

    db.save_answer(123, session["session_uid"], 0, "Вопрос 1", "Ответ 1")
    answers = db.list_answers(session["session_uid"])
    assert len(answers) == 1
    assert answers[0]["answer_text"] == "Ответ 1"

    open_sessions = db.list_sessions(
        123,
        (constants.SESSION_STATUS_NEW, constants.SESSION_STATUS_IN_PROGRESS),
    )
    assert len(open_sessions) == 1

    db.update_session(session["session_uid"], status=constants.SESSION_STATUS_COMPLETED, current_index=2)
    completed = db.list_sessions(123, (constants.SESSION_STATUS_COMPLETED,))
    assert len(completed) == 1
