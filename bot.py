import os
import json
import asyncio

import discord
from claude_agent_sdk import (
    query,
    ClaudeAgentOptions,
    AssistantMessage,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

DISCORD_TOKEN = os.environ["DISCORD_BOT_TOKEN"]
WORK_DIR = os.path.expanduser(os.environ.get("CLAUDE_WORK_DIR", "~"))
PERMISSION_MODE = os.environ.get("CLAUDE_PERMISSION_MODE", "bypassPermissions")
ALLOWED_TOOLS = [t.strip() for t in os.environ.get("CLAUDE_ALLOWED_TOOLS", "").split(",") if t.strip()]
MODEL = os.environ.get("CLAUDE_MODEL")  # optional override

MAX_LEN = 1900  # safety margin under Discord's 2000-char limit

SESSIONS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sessions.json")

# One Claude session per channel, so each channel is an independent conversation.
sessions = {}            # channel_id (int) -> session_id
locks = {}               # channel_id -> asyncio.Lock (serialize turns per channel)


def load_sessions():
    """Reload the channel->session map so context survives bot restarts."""
    global sessions
    try:
        with open(SESSIONS_FILE) as f:
            sessions = {int(k): v for k, v in json.load(f).items()}
    except (FileNotFoundError, ValueError):
        sessions = {}


def save_sessions():
    tmp = SESSIONS_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump({str(k): v for k, v in sessions.items()}, f)
    os.replace(tmp, SESSIONS_FILE)


load_sessions()

intents = discord.Intents.default()
intents.message_content = True
client = discord.Client(intents=intents)


def lock_for(channel_id):
    if channel_id not in locks:
        locks[channel_id] = asyncio.Lock()
    return locks[channel_id]


class StreamingReply:
    """Streams text into Discord, chunking at MAX_LEN and throttling edits to ~1/sec."""

    def __init__(self, channel):
        self.channel = channel
        self.messages = []
        self.text = ""
        self._last_edit = 0.0

    async def update(self, text, force=False):
        self.text = text
        now = asyncio.get_event_loop().time()
        if not force and now - self._last_edit < 1.0:
            return
        self._last_edit = now
        await self._render()

    async def _render(self):
        body = self.text or "..."
        chunks = [body[i:i + MAX_LEN] for i in range(0, len(body), MAX_LEN)] or ["..."]
        for i, chunk in enumerate(chunks):
            if i < len(self.messages):
                if self.messages[i].content != chunk:
                    await self.messages[i].edit(content=chunk)
            else:
                self.messages.append(await self.channel.send(chunk))


@client.event
async def on_ready():
    print(f"Logged in as {client.user} | cwd={WORK_DIR} | perms={PERMISSION_MODE}")


@client.event
async def on_message(msg):
    if msg.author.bot or not msg.content:
        return

    text = msg.content.strip()
    if text == "!reset":
        sessions.pop(msg.channel.id, None)
        save_sessions()
        await msg.channel.send("🧹 Session reset — the next message starts fresh.")
        return
    if text.startswith("!resume"):
        parts = text.split(None, 1)
        if len(parts) == 2 and parts[1].strip():
            sid = parts[1].strip()
            sessions[msg.channel.id] = sid
            save_sessions()
            await msg.channel.send(f"🔗 This channel now resumes session `{sid}`.")
        else:
            cur = sessions.get(msg.channel.id)
            await msg.channel.send(
                f"This channel's session: `{cur}`" if cur else "No session yet in this channel."
            )
        return

    async with lock_for(msg.channel.id):
        async with msg.channel.typing():
            await run_agent(msg)


async def run_agent(msg):
    kwargs = dict(
        resume=sessions.get(msg.channel.id),
        cwd=WORK_DIR,
        permission_mode=PERMISSION_MODE,
    )
    if ALLOWED_TOOLS:
        kwargs["allowed_tools"] = ALLOWED_TOOLS
    if MODEL:
        kwargs["model"] = MODEL

    reply = StreamingReply(msg.channel)
    buf = ""
    try:
        async for m in query(prompt=msg.content, options=ClaudeAgentOptions(**kwargs)):
            if isinstance(m, AssistantMessage):
                for block in m.content:
                    if isinstance(block, TextBlock):
                        buf += block.text
                        await reply.update(buf)
                    elif isinstance(block, ToolUseBlock):
                        buf += f"\n_\U0001f527 {block.name}_\n"
                        await reply.update(buf)
            elif isinstance(m, ResultMessage):
                sessions[msg.channel.id] = m.session_id
                save_sessions()
                if not buf.strip():
                    buf = m.result or "(done)"
        await reply.update(buf, force=True)
    except Exception as e:
        await msg.channel.send(f"⚠️ error: `{e}`")


client.run(DISCORD_TOKEN)
