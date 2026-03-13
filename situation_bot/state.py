from __future__ import annotations

from typing import Any


INPUT_STATE_KEY = "input_state"
ANSWER_STATE_KEY = "answer_state"
PROFILE_STATE_KEY = "profile_state"


def set_input_state(user_data: dict[str, Any], entry_type: str) -> None:
    user_data[INPUT_STATE_KEY] = {"entry_type": entry_type}


def get_input_state(user_data: dict[str, Any]) -> dict[str, Any] | None:
    return user_data.get(INPUT_STATE_KEY)


def clear_input_state(user_data: dict[str, Any]) -> None:
    user_data.pop(INPUT_STATE_KEY, None)


def set_answer_state(user_data: dict[str, Any], session_uid: str, question_index: int) -> None:
    user_data[ANSWER_STATE_KEY] = {
        "session_uid": session_uid,
        "question_index": question_index,
    }


def get_answer_state(user_data: dict[str, Any]) -> dict[str, Any] | None:
    return user_data.get(ANSWER_STATE_KEY)


def clear_answer_state(user_data: dict[str, Any]) -> None:
    user_data.pop(ANSWER_STATE_KEY, None)


def set_profile_state(user_data: dict[str, Any], step: str, payload: dict[str, Any] | None = None) -> None:
    user_data[PROFILE_STATE_KEY] = {"step": step, "payload": payload or {}}


def get_profile_state(user_data: dict[str, Any]) -> dict[str, Any] | None:
    return user_data.get(PROFILE_STATE_KEY)


def clear_profile_state(user_data: dict[str, Any]) -> None:
    user_data.pop(PROFILE_STATE_KEY, None)


def clear_all_state(user_data: dict[str, Any]) -> None:
    clear_input_state(user_data)
    clear_answer_state(user_data)
    clear_profile_state(user_data)
