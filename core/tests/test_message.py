import time

from core.message import Message, MessagePriority


def test_message_defaults():
    msg = Message(sender_role="editor", content="Hello")
    assert msg.id          # non-empty uuid
    assert msg.timestamp   # non-zero
    assert msg.recipient_role is None
    assert msg.priority == MessagePriority.NORMAL


def test_message_reply_preserves_thread():
    original = Message(sender_role="reporter", content="Draft")
    reply = original.reply("Looks good", sender_role="editor")
    assert reply.recipient_role == "reporter"
    assert reply.thread_id == original.id


def test_message_reply_preserves_existing_thread():
    m1 = Message(sender_role="a", content="1", thread_id="thread-X")
    m2 = m1.reply("2", sender_role="b")
    assert m2.thread_id == "thread-X"


def test_env_event_factory():
    msg = Message.env_event("scout-1", "log_region:api", {"line": 42}, "append")
    assert msg.sender_role == "scout-1"
    assert msg.recipient_role is None
    assert msg.content["op"] == "append"


def test_message_priority_ordering():
    assert MessagePriority.LOW.value < MessagePriority.NORMAL.value
    assert MessagePriority.NORMAL.value < MessagePriority.HIGH.value
    assert MessagePriority.HIGH.value < MessagePriority.CRITICAL.value
