from situation_bot.share import build_share_text, split_message


def test_build_share_text_contains_expected_sections() -> None:
    text = build_share_text(
        situation_text="Было напряжение в разговоре.",
        answers=[
            {
                "question_index": 0,
                "question_text": "Что ты почувствовал?",
                "answer_text": "Злость и страх.",
            }
        ],
        created_at="2026-03-10T10:00:00+00:00",
        timezone_name="Europe/Moscow",
        utc_offset_minutes=180,
        bot_link="https://t.me/example_bot",
    )

    assert "🧩 Ситуация по дню" in text
    assert "❓ Вопросы и ответы" in text
    assert "Ответ: Злость и страх." in text
    assert "https://t.me/example_bot" in text


def test_split_message_preserves_all_text() -> None:
    text = ("Строка 1\n" * 1000).strip()
    chunks = split_message(text, chunk_size=100)
    assert len(chunks) > 1
    assert "".join(chunk + "\n" for chunk in chunks).strip() == text
