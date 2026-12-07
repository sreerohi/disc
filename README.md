# disc — Discord ↔ Claude Code bridge

Chat with Claude Code agents running on your remote/SSH machines from Discord,
instead of SSHing into each box. The bot runs on the machine; each Discord
channel is an independent, context-preserving Claude session.

```
You (Discord)  ──►  Bot (on the SSH box)  ──►  Claude Agent SDK  ──►  Claude Code ──► your repo/tools
             ◄──  streamed replies   ◄──
```

## Files

| File | Purpose |
|---|---|
| `bot.py` | The bridge — one Claude session per channel, streamed replies, tool-use indicators |
| `disc.env.example` | Env template; copy to `disc.env` and fill in |
| `disc.service` | systemd **user** unit — auto-restart, survives logout |
| `requirements.txt` | Python dependencies |

## Prerequisites

- Python 3.10+
- A Discord application with a **bot token** (Dev Portal → your app → **Bot** tab).
  Enable **Message Content Intent**. This is NOT the Public Key.
- Claude Code auth available in the environment (API key, or a company gateway via
  `ANTHROPIC_BASE_URL` + `ANTHROPIC_CUSTOM_HEADERS`).

## Setup

```bash
pip install -r requirements.txt   # claude-agent-sdk, discord.py
```

### 1. Invite the bot to your server

Dev Portal → **OAuth2 → URL Generator** → scopes `bot` + `applications.commands`,
bot permissions **Send Messages**, **View Channels**, **Read Message History**
(+ **Create Public Threads** if wanted). Open the generated URL and add the bot
to your server. Bots don't host servers — the bot joins yours.

### 2. Create your env file

```bash
cp disc.env.example disc.env
chmod 600 disc.env
# edit disc.env — fill in the real gateway key, DISCORD_BOT_TOKEN, CLAUDE_WORK_DIR
```

`disc.env` holds secrets and is gitignored — never commit it.

### Configuration (env vars)

| Var | Meaning |
|---|---|
| `DISCORD_BOT_TOKEN` | Bot token from the Bot tab |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_BASE_URL` / `ANTHROPIC_CUSTOM_HEADERS` | Claude Code auth (inherited by the subprocess) |
| `CLAUDE_WORK_DIR` | Directory the agent reads/edits/runs commands in (default `~`) |
| `CLAUDE_PERMISSION_MODE` | `bypassPermissions` (default; unattended) / `acceptEdits` |
| `CLAUDE_ALLOWED_TOOLS` | Comma-separated allowlist, e.g. `Read,Grep,Glob` (empty = all) |
| `CLAUDE_MODEL` | Optional model id override |

> **Permissions:** no one can click "approve" from Discord, so the default
> `bypassPermissions` lets the agent run tools unattended — it will run shell
> commands and edit files on that box without asking. Narrow it with
> `CLAUDE_ALLOWED_TOOLS` if you want a read-only agent.

## Run

### Smoke test (foreground) — do this first

```bash
set -a; . ./disc.env; set +a
python3 bot.py
```

Wait for `Logged in as <bot> | cwd=... | perms=...`. The bot goes green in Discord;
type a message in any channel it can see and it replies, streaming as it works.
`Ctrl-C` to stop. Errors (bad token, header typo) are easiest to read here.

### As a systemd user service

```bash
mkdir -p ~/.config/systemd/user
cp disc.service ~/.config/systemd/user/disc.service
systemctl --user daemon-reload
systemctl --user enable --now disc        # start now + on login
loginctl enable-linger "$USER"            # keep running after logout (run once)
```

> The provided `disc.service` hardcodes paths/user for `sreerohi`. Adjust
> `WorkingDirectory`, `EnvironmentFile`, `ExecStart` if your paths differ.

### Everyday commands

```bash
systemctl --user status disc        # is it running?
journalctl --user -u disc -f        # live logs
systemctl --user restart disc       # after editing bot.py or disc.env
systemctl --user stop disc          # take it offline
```

## Usage notes

- **One channel = one conversation.** Use a channel (or thread) per machine/task;
  context stays isolated per channel.
- The bot replies in **every** channel it can read. Restrict its channel access
  via Discord permissions if you want it scoped to one place.
- You can also DM the bot (right-click → Message) for a private 1-on-1.
- The bot only responds while the process/service is running (green in Discord).
