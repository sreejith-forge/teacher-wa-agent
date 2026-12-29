from app.whatsapp.parser import parse_whatsapp_message


def test_parse_text_with_reply_context():
    raw = {
        "id": "wamid.1",
        "from": "919800000000",
        "type": "text",
        "context": {"id": "wamid.prev"},
        "text": {"body": "  Any HW today?  "},
    }
    parsed = parse_whatsapp_message(raw)
    assert parsed.msg_type == "text"
    assert parsed.text == "Any HW today?"
    assert parsed.reply_to_message_id == "wamid.prev"


def test_parse_audio_voice_note():
    raw = {
        "id": "wamid.2",
        "from": "919800000000",
        "type": "audio",
        "audio": {"id": "media_123", "mime_type": "audio/ogg; codecs=opus"},
    }
    parsed = parse_whatsapp_message(raw)
    assert parsed.msg_type == "audio"
    assert parsed.media_id == "media_123"