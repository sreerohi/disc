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
| `bot.py` | The bridge — one Claude session per channel, streamed replies, tool-use indicators, persisted sessions |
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

Use a virtual environment (required on Debian/Ubuntu with Python 3.11+, which
blocks system-wide pip under PEP 668 — `externally-managed-environment`):

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt   # claude-agent-sdk, discord.py
```

If `python3 -m venv` fails, install it first: `sudo apt install python3-venv`.
Everything below runs through `.venv/bin/python` — the `.venv/` folder is gitignored.

### 1. Invite the bot to your server

Dev Portal → **OAuth2 → URL Generator** → scopes `bot` + `applications.commands`,
bot permissions **Send Messages**, **View Channels**, **Read Message History**
(+ **Create Public Threads** if wanted). Open the generated URL and add the bot
to your server. Bots don't host servers — the bot joins yours.

### 2. Create your env file

Gateway/Anthropic auth lives in `~/.config/claude-code/env.sh` (a shell script that
`export`s `ANTHROPIC_*`). The systemd unit **sources** it, so you don't duplicate the
key here. `disc.env` only holds the Discord token + agent-behavior vars:

```bash
cp disc.env.example disc.env
chmod 600 disc.env
# edit disc.env — DISCORD_BOT_TOKEN, CLAUDE_WORK_DIR, etc.
```

`disc.env` is gitignored — never commit it.

### Configuration (env vars)

| Var | Meaning |
|---|---|
| `DISCORD_BOT_TOKEN` | Bot token from the Bot tab (in `disc.env`) |
| `ANTHROPIC_*` | Claude Code auth — set in `~/.config/claude-code/env.sh`, not `disc.env` |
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
source ~/.config/claude-code/env.sh      # gateway auth (ANTHROPIC_*)
set -a; . ./disc.env; set +a             # discord token + agent vars
.venv/bin/python bot.py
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

> The provided `disc.service` sources `~/.config/claude-code/env.sh` for gateway
> auth and runs the **venv** python. It hardcodes paths/user for `sreerohi` — adjust
> `WorkingDirectory`, `EnvironmentFile`, and the paths inside `ExecStart` if yours
> differ.

### Everyday commands

```bash
systemctl --user status disc        # is it running?
journalctl --user -u disc -f        # live logs
systemctl --user restart disc       # after editing bot.py or disc.env
systemctl --user stop disc          # take it offline
```

## Sessions & commands

- **Auto-resume per channel.** Each channel's `session_id` is remembered and
  replayed as `resume=` on the next message, so context carries across messages.
  A different channel = a fresh session.
- **Survives restarts.** The channel→session map is persisted to `sessions.json`
  (gitignored) and reloaded on startup, so restarting the bot keeps context.

Type these in any channel:

| Command | Effect |
|---|---|
| `!reset` | Forget this channel's session; the next message starts fresh |
| `!resume <session_id>` | Attach this channel to a specific past session |
| `!resume` | Show this channel's current session id |

## Usage notes

- **One channel = one conversation.** Use a channel (or thread) per machine/task;
  context stays isolated per channel.
- The bot replies in **every** channel it can read. Restrict its channel access
  via Discord permissions if you want it scoped to one place.
- You can also DM the bot (right-click → Message) for a private 1-on-1.
- The bot only responds while the process/service is running (green in Discord).
