from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class MessagePriority(Enum):
    LOW      = 0
    NORMAL   = 1
    HIGH     = 2
    CRITICAL = 3   # Interrupt topology only


@dataclass
class Message:
    """
    The unit of inter-agent communication for message-passing topologies.

    For Swarm, Message is repurposed as an environment event log entry:
        sender_role    = the agent that wrote to the environment
        recipient_role = None  (no recipient — environment write)
        content        = {"key": str, "value": Any, "op": "append"|"write"}
    """

    id: str                        = field(default_factory=lambda: str(uuid.uuid4()))
    sender_role: str               = ""
    recipient_role: str | None     = None   # None = broadcast / environment write
    content: Any                   = None
    priority: MessagePriority      = MessagePriority.NORMAL
    timestamp: float               = field(default_factory=time.time)
    thread_id: str | None          = None   # Conversation chain tracking
    metadata: dict                 = field(default_factory=dict)

    def reply(self, content: Any, sender_role: str) -> "Message":
        """Create a reply to this message, preserving thread_id."""
        return Message(
            sender_role=sender_role,
            recipient_role=self.sender_role,
            content=content,
            thread_id=self.thread_id or self.id,
        )

    @classmethod
    def env_event(cls, agent_role: str, key: str, value: Any, op: str) -> "Message":
        """Construct an environment event log entry (used by Swarm topology)."""
        return cls(
            sender_role=agent_role,
            recipient_role=None,
            content={"key": key, "value": value, "op": op},
        )
