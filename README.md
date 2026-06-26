# ResearchBot

A complete, production-ready Discord bot built with **Python 3.12+** and **discord.py 2.x**, designed for research communities. Slash commands only, fully async, SQLite-backed persistence, and modern `discord.ui` components (buttons) throughout.

---

## Features

- **Slash commands only** — automatic command syncing on startup
- **Welcome / Goodbye system** — join/leave embeds, account age, live member count, new-member ping
- **Moderation** — `/ban` `/unban` `/kick` `/timeout` `/untimeout` `/warn` `/warnings` `/removewarn` `/clear` `/lock` `/unlock` `/slowmode` `/nickname`
- **Persistent warnings** — stored permanently in SQLite, survive restarts
- **Announcements** — `/announce` `/say` `/embed` `/poll` (interactive button-based polls with live results)
- **Utilities** — `/ping` `/help` `/avatar` `/userinfo` `/serverinfo` `/membercount` `/roleinfo` `/channelinfo`
- **Logging** — deleted/edited messages, role changes, bans, kicks, timeouts, warnings, joins/leaves, all to a configurable logs channel
- **Tickets** — `/ticket` (panel or instant open) and `/close`, private channels with persistent close buttons
- **Auto Roles** — automatically assigns a configured role to new members, plus `/autorole status` / `/autorole toggle`
- **Reaction Roles** — `/reactionrole create` posts a message with up to 5 **buttons** (not legacy emoji reactions) that toggle roles
- **Research commands** — `/resources` `/guidelines` `/submission` `/about` `/contact`, all configurable via `config.json`
- **Centralized error handling** — every command failure (permissions, Discord API errors, bad input) returns a clean embed instead of crashing or showing a raw traceback
- **Rotating file + console logging** for the bot process itself

---

## Project Structure

```
ResearchBot/
├── main.py                  # Entry point: bot setup, cog loading, command sync, error handling
├── config.json               # All server-specific configuration (channel IDs, role IDs, text, etc.)
├── .env.example               # Template for your secrets file
├── requirements.txt
├── README.md
├── database.db                # Created automatically on first run (SQLite)
├── cogs/
│   ├── moderation.py
│   ├── welcome.py
│   ├── announcements.py
│   ├── utility.py
│   ├── logging.py
│   ├── tickets.py
│   ├── autoroles.py
│   ├── reactionroles.py
│   └── research.py
├── database/
│   └── warnings.py            # Async SQLite layer: warnings, tickets, reaction roles
└── utils/
    ├── embeds.py               # Centralized embed styling/factory
    ├── checks.py                # Reusable app_commands permission checks
    └── views.py                 # Buttons: tickets, reaction roles, polls, confirmations
```

---

## Requirements

- Python **3.12** or newer
- A Discord bot application (create one at https://discord.com/developers/applications)

---

## Setup Instructions

### 1. Clone / extract the project

Extract the project to a folder of your choice and open a terminal there.

### 2. Create a virtual environment (recommended)

```bash
python3 -m venv venv
source venv/bin/activate        # On Windows: venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Create your Discord application & bot

1. Go to https://discord.com/developers/applications and click **New Application**.
2. Go to the **Bot** tab, click **Add Bot**.
3. Under **Privileged Gateway Intents**, enable:
   - **Server Members Intent**
   - **Message Content Intent**
4. Click **Reset Token** and copy the token — you will need it in step 6.
5. Go to **OAuth2 → URL Generator**, select the `bot` and `applications.commands` scopes, and under **Bot Permissions** select at minimum:
   `Manage Roles, Manage Channels, Kick Members, Ban Members, Moderate Members, Manage Messages, Manage Nicknames, Read Message History, Send Messages, Embed Links, Attach Files, View Channels`
6. Open the generated URL and invite the bot to your server.

### 5. Configure `config.json`

Open `config.json` and replace every placeholder ID with real values from your server (enable Developer Mode in Discord settings, then right-click a channel/role/server to **Copy ID**):

| Key | Description |
|---|---|
| `guild_id` | Your server's ID (used for fast slash-command syncing) |
| `channels.welcome_channel_id` | Channel for join messages |
| `channels.goodbye_channel_id` | Channel for leave messages |
| `channels.logs_channel_id` | Channel for all moderation/event logs |
| `channels.announcements_channel_id` | Channel used by `/announce` |
| `tickets.category_id` | Category new ticket channels are created under |
| `tickets.support_role_id` | Role automatically given access to new tickets |
| `tickets.log_channel_id` | Channel where ticket open/close events are logged |
| `autorole.enabled` / `autorole.role_id` | Toggle and target role for automatic role assignment |
| `research.*` | URLs/text used by `/resources`, `/guidelines`, `/submission`, `/about`, `/contact` |
| `moderation.max_warnings_before_action` | Warning count at which the bot flags the user in chat |

### 6. Configure your token

Copy `.env.example` to `.env`:

```bash
cp .env.example .env       # On Windows: copy .env.example .env
```

Open `.env` and paste your bot token:

```
DISCORD_TOKEN=your_actual_bot_token_here
GUILD_ID=your_actual_guild_id_here
```

`GUILD_ID` in `.env` is optional — if present, it overrides `guild_id` from `config.json` for command syncing. Never commit your `.env` file.

### 7. Run the bot

```bash
python main.py
```

On first run, `database.db` is created automatically with all required tables. Slash commands are synced to your configured guild within seconds — no need to wait for the up-to-1-hour global propagation delay.

---

## Notes on Permissions & Role Hierarchy

For moderation commands (ban/kick/timeout/nickname) and reaction roles to work, **the bot's role must be positioned above** any role it needs to manage in your server's role list (Server Settings → Roles). Discord enforces this at the API level; the bot will return a clear "Role Hierarchy" error embed if this isn't the case, rather than failing silently.

## Database

ResearchBot uses `aiosqlite` for fully asynchronous, non-blocking database access. All warnings, ticket records, and reaction-role mappings are stored in `database.db` in the project root and persist across restarts. Persistent `discord.ui.View`s (ticket buttons, reaction role buttons) are automatically re-registered every time the bot starts, so existing messages keep working after a restart or redeploy.

## Logging

Bot-process logs (startup, errors, extension loading) are written both to the console and to a rotating log file at `logs/researchbot.log` (created automatically, max 5MB per file, 3 backups kept). This is separate from the in-Discord event logging feature, which posts to your configured `logs_channel_id`.

## Extending

Each feature lives in its own cog under `cogs/`, and shared logic (embeds, permission checks, UI views, the database layer) is factored into `utils/` and `database/`. To add a new command, add a method to the relevant cog (or create a new cog and register it in the `COGS` tuple in `main.py`) — no other wiring is required, since `setup_hook` loads every extension and syncs the command tree automatically on startup.
