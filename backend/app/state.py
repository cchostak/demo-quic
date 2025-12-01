import asyncio
import json
import time
from collections import defaultdict
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional, Set


@dataclass
class ChatMessage:
    alias: str
    to: str
    body: str
    transport: str
    timestamp: float

    def as_json(self) -> str:
        """Serialize the message as a JSON line suitable for QUIC streams."""
        return json.dumps(asdict(self)) + "\n"


class ChatState:
    """
    In-memory store for aliases, friendships, messages, and live QUIC streams.
    """

    def __init__(self) -> None:
        self._alias_friends: Dict[str, Set[str]] = defaultdict(set)
        self._messages: List[ChatMessage] = []
        self._streams: Dict[str, Set[asyncio.StreamWriter]] = defaultdict(set)
        self._subscribers: Dict[str, List[asyncio.Queue]] = defaultdict(list)
        self._online_counts: Dict[str, int] = defaultdict(int)
        self._lock = asyncio.Lock()

    async def ensure_alias(self, alias: str) -> None:
        async with self._lock:
            _ = self._alias_friends[alias]

    async def add_friend(self, alias: str, friend: str) -> List[str]:
        async with self._lock:
            self._alias_friends[alias].add(friend)
            # also ensure friend exists
            _ = self._alias_friends[friend]
            return sorted(self._alias_friends[alias])

    async def friends_of(self, alias: str) -> List[str]:
        async with self._lock:
            return sorted(self._alias_friends.get(alias, set()))

    async def record_message(self, alias: str, to: str, body: str, transport: str) -> ChatMessage:
        msg = ChatMessage(alias=alias, to=to, body=body, transport=transport, timestamp=time.time())
        async with self._lock:
            self._messages.append(msg)
        await self._publish(msg)
        return msg

    async def messages_for(self, alias: Optional[str] = None) -> List[ChatMessage]:
        async with self._lock:
            if alias is None:
                return list(self._messages)
            return [m for m in self._messages if m.alias == alias or m.to == alias]

    async def attach_stream(self, alias: str, writer: asyncio.StreamWriter) -> None:
        async with self._lock:
            writers = self._streams[alias]
            if writer not in writers:
                writers.add(writer)
                self._online_counts[alias] += 1

    async def detach_stream(self, alias: str, writer: asyncio.StreamWriter) -> None:
        async with self._lock:
            writers = self._streams.get(alias)
            if writers and writer in writers:
                writers.remove(writer)
                self._online_counts[alias] = max(0, self._online_counts[alias] - 1)
            if writers and len(writers) == 0:
                self._streams.pop(alias, None)
                if self._online_counts[alias] == 0:
                    self._online_counts.pop(alias, None)

    async def deliver_to_alias(self, alias: str, message: ChatMessage) -> None:
        """
        Send a message to every open QUIC stream registered for the alias.
        Closed/failed streams are pruned.
        """
        async with self._lock:
            targets = list(self._streams.get(alias, set()))
        if not targets:
            return

        payload = message.as_json().encode()
        to_remove: List[asyncio.StreamWriter] = []
        for writer in targets:
            try:
                writer.write(payload)
                await writer.drain()
            except Exception:
                to_remove.append(writer)

        if to_remove:
            async with self._lock:
                for writer in to_remove:
                    streams = self._streams.get(alias)
                    if streams and writer in streams:
                        streams.remove(writer)
                    if streams and len(streams) == 0:
                        self._streams.pop(alias, None)

    async def subscribe(self, alias: str) -> asyncio.Queue:
        """
        Subscribe to SSE notifications for an alias. Caller must call unsubscribe.
        """
        queue: asyncio.Queue = asyncio.Queue()
        async with self._lock:
            self._subscribers[alias].append(queue)
            self._online_counts[alias] += 1
        return queue

    async def unsubscribe(self, alias: str, queue: asyncio.Queue) -> None:
        async with self._lock:
            subscribers = self._subscribers.get(alias, [])
            if queue in subscribers:
                subscribers.remove(queue)
                self._online_counts[alias] = max(0, self._online_counts[alias] - 1)
            if len(subscribers) == 0:
                self._subscribers.pop(alias, None)
                if self._online_counts[alias] == 0:
                    self._online_counts.pop(alias, None)

    async def _publish(self, message: ChatMessage) -> None:
        """
        Send the message to SSE subscribers for the sender and receiver.
        """
        payload = message
        async with self._lock:
            targets = list(self._subscribers.get(message.alias, []))
            if message.to != message.alias:
                targets += list(self._subscribers.get(message.to, []))

        for queue in targets:
            await queue.put(payload)

    async def aliases(self) -> List[str]:
        async with self._lock:
            return sorted(self._alias_friends.keys())

    async def online_aliases(self) -> List[str]:
        async with self._lock:
            return sorted([alias for alias, count in self._online_counts.items() if count > 0])
