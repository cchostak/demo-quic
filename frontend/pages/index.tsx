import { useEffect, useMemo, useState } from "react";
import {
  Badge,
  Box,
  Button,
  Divider,
  Flex,
  Heading,
  HStack,
  Input,
  Stack,
  Text,
  Textarea,
  VStack
} from "@chakra-ui/react";

type Message = {
  alias: string;
  to: string;
  body: string;
  transport: string;
  timestamp: number;
};

const keyFor = (m: Message) => `${m.alias}-${m.to}-${m.timestamp}-${m.body}-${m.transport}`;

const apiBase = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

async function postJSON<T>(path: string, payload: unknown): Promise<T> {
  const res = await fetch(`${apiBase}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  if (!res.ok) {
    throw new Error(await res.text());
  }
  return (await res.json()) as T;
}

export default function Home() {
  const [alias, setAlias] = useState("");
  const [friendInput, setFriendInput] = useState("");
  const [sendTo, setSendTo] = useState("");
  const [body, setBody] = useState("");
  const [friends, setFriends] = useState<string[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [online, setOnline] = useState<string[]>([]);
  const [knownAliases, setKnownAliases] = useState<string[]>([]);
  const [status, setStatus] = useState("Set an alias to start chatting.");

  useEffect(() => {
    if (!alias) return;
    // prime history
    fetch(`${apiBase}/messages?alias=${alias}`)
      .then((res) => res.json())
      .then((data: Message[]) => setMessages(data))
      .catch(() => setStatus("Could not load history"));

    fetch(`${apiBase}/friends/${alias}`)
      .then((res) => res.json())
      .then((data) => setFriends(data.friends ?? []))
      .catch(() => setFriends([]));

    const es = new EventSource(`${apiBase}/stream/${alias}`);
    es.onmessage = (evt) => {
      try {
        const payload: Message = JSON.parse(evt.data);
        setMessages((prev) => {
          if (prev.some((m) => keyFor(m) === keyFor(payload))) return prev;
          return [...prev, payload];
        });
      } catch {
        // ignore malformed
      }
    };
    es.onerror = () => setStatus("SSE connection dropped, retrying on refresh.");
    return () => {
      es.close();
    };
  }, [alias]);

  useEffect(() => {
    if (!alias) return;
    let active = true;
    const fetchPresence = async () => {
      try {
        const onlineList: string[] = await (await fetch(`${apiBase}/online`)).json();
        const aliases: string[] = await (await fetch(`${apiBase}/aliases`)).json();
        if (!active) return;
        setOnline(onlineList);
        setKnownAliases(aliases);
      } catch {
        // ignore transient errors
      }
    };
    fetchPresence();
    const handle = setInterval(fetchPresence, 3000);
    return () => {
      active = false;
      clearInterval(handle);
    };
  }, [alias]);

  const sortedMessages = useMemo(
    () => [...messages].sort((a, b) => a.timestamp - b.timestamp),
    [messages]
  );

  const handleAlias = async () => {
    if (!alias) return;
    await postJSON("/alias", { alias });
    setStatus(`Alias "${alias}" registered. Add friends to start.`);
  };

  const handleAddFriend = async () => {
    if (!alias || !friendInput) return;
    const resp = await postJSON<{ friends: string[] }>("/friends", { alias, friend: friendInput });
    setFriends(resp.friends);
    setFriendInput("");
    setStatus(`"${friendInput}" added as friend.`);
  };

  const handleSend = async () => {
    if (!alias || !sendTo || !body) return;
    const resp = await postJSON<Message>("/messages", { alias, to: sendTo, body, transport: "http" });
    setMessages((prev) => {
      if (prev.some((m) => keyFor(m) === keyFor(resp))) return prev;
      return [...prev, resp];
    });
    setBody("");
  };

  return (
    <Flex minH="100vh" bgGradient="linear(to-br, #0f172a, #1e293b)" color="white" justify="center" px={8} py={12}>
      <Box w="full" maxW="1200px">
        <Flex align="center" justify="space-between" mb={10}>
          <Box>
            <Heading size="lg" mb={2}>
              QUIC Messenger Demo
            </Heading>
            <Text color="gray.200">
              FastAPI control plane + aioquic data plane. Frontend is Next.js + Chakra UI.
            </Text>
          </Box>
          <Badge colorScheme="purple" px={3} py={1} borderRadius="lg">
            QUIC on UDP 4433
          </Badge>
        </Flex>

        <Flex gap={8} flexDir={{ base: "column", md: "row" }}>
          <Box flex="1" bg="rgba(255,255,255,0.04)" borderRadius="xl" p={6} backdropFilter="blur(4px)">
            <Heading size="md" mb={4}>
              Identity & Friends
            </Heading>
            <Stack spacing={4}>
              <HStack>
                <Input
                  placeholder="choose alias"
                  value={alias}
                  onChange={(e) => setAlias(e.target.value.trim())}
                  variant="filled"
                  bg="whiteAlpha.100"
                />
                <Button onClick={handleAlias} colorScheme="teal">
                  Set alias
                </Button>
              </HStack>

              <HStack>
                <Input
                  placeholder="friend alias"
                  value={friendInput}
                  onChange={(e) => setFriendInput(e.target.value.trim())}
                  variant="filled"
                  bg="whiteAlpha.100"
                  isDisabled={!alias}
                />
                <Button onClick={handleAddFriend} colorScheme="purple" isDisabled={!alias || !friendInput}>
                  Add friend
                </Button>
              </HStack>

              <Box>
                <Text fontWeight="semibold" mb={2}>
                  Friends
                </Text>
                <HStack spacing={2} wrap="wrap">
                  {friends.length === 0 && <Badge colorScheme="gray">None yet</Badge>}
                  {friends.map((f) => (
                    <Badge key={f} colorScheme="pink" cursor="pointer" onClick={() => setSendTo(f)}>
                      {f}
                    </Badge>
                  ))}
                </HStack>
              </Box>
              <Box>
                <Text fontWeight="semibold" mb={2}>
                  Online now
                </Text>
                <HStack spacing={2} wrap="wrap">
                  {online.length === 0 && <Badge colorScheme="gray">Waiting for someone to connect</Badge>}
                  {online
                    .filter((a) => a !== alias)
                    .map((a) => (
                      <Badge key={a} colorScheme="green" cursor="pointer" onClick={() => setSendTo(a)}>
                        {a}
                      </Badge>
                    ))}
                </HStack>
              </Box>
              <Box>
                <Text fontWeight="semibold" mb={2}>
                  Seen aliases
                </Text>
                <HStack spacing={2} wrap="wrap">
                  {knownAliases.length === 0 && <Badge colorScheme="gray">None yet</Badge>}
                  {knownAliases.map((a) => (
                    <Badge key={a} colorScheme="blue" cursor="pointer" onClick={() => setSendTo(a)}>
                      {a}
                    </Badge>
                  ))}
                </HStack>
              </Box>
              <Text color="gray.300" fontSize="sm">
                QUIC server streams on UDP 4433. Use the bundled Python client to send QUIC messages that land in this
                inbox while the UI listens over SSE.
              </Text>
            </Stack>
          </Box>

          <Box flex="2" bg="rgba(255,255,255,0.04)" borderRadius="xl" p={6} backdropFilter="blur(4px)">
            <Heading size="md" mb={4}>
              Chat
            </Heading>
            <Stack spacing={4}>
              <HStack>
                <Input
                  placeholder="send to alias"
                  value={sendTo}
                  onChange={(e) => setSendTo(e.target.value.trim())}
                  variant="filled"
                  bg="whiteAlpha.100"
                  isDisabled={!alias}
                />
                <Button colorScheme="blue" onClick={handleSend} isDisabled={!alias || !sendTo || !body}>
                  Send
                </Button>
              </HStack>
              <Textarea
                placeholder="Message body"
                value={body}
                onChange={(e) => setBody(e.target.value)}
                bg="whiteAlpha.100"
                isDisabled={!alias}
              />

              <Divider borderColor="whiteAlpha.300" />

              <VStack align="stretch" spacing={3} maxH="420px" overflowY="auto">
                {sortedMessages.map((msg, idx) => (
                  <Box key={`${msg.alias}-${msg.timestamp}-${idx}`} bg="whiteAlpha.50" p={3} borderRadius="md">
                    <HStack justify="space-between">
                      <HStack>
                        <Badge colorScheme={msg.transport === "quic" ? "green" : "cyan"}>{msg.transport}</Badge>
                        <Text fontWeight="bold">
                          {msg.alias} ➜ {msg.to}
                        </Text>
                      </HStack>
                      <Text fontSize="xs" color="gray.300">
                        {new Date(msg.timestamp * 1000).toLocaleTimeString()}
                      </Text>
                    </HStack>
                    <Text mt={2}>{msg.body}</Text>
                  </Box>
                ))}
                {sortedMessages.length === 0 && (
                  <Text color="gray.400" textAlign="center">
                    No messages yet. Start with HTTP send above or hit the QUIC socket with the client script.
                  </Text>
                )}
              </VStack>
              <Box bg="whiteAlpha.50" borderRadius="md" p={3} fontSize="sm" color="gray.200">
                <Text fontWeight="semibold">CLI QUIC demo</Text>
                <Text>
                  python backend/app/quic_client.py --alias alice --to bob --body &quot;hello from QUIC&quot;
                </Text>
              </Box>
            </Stack>
          </Box>
        </Flex>
        <Text mt={6} color="gray.300" fontSize="sm">
          {status}
        </Text>
      </Box>
    </Flex>
  );
}
