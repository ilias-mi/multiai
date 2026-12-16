# multiai

A [Pydantic AI](https://ai.pydantic.dev) coordinator with a team of agents on Claude Haiku, and a web UI
where you build agents, skills, tools and MCP server connections and try them before saving.

## Run

Needs [uv](https://docs.astral.sh/uv/), Node.js 22.12 or newer, and Claude Code.

```bash
claude                                             # once: /login with your Claude subscription
uv sync
cd frontend && npm install && npm run build && cd ..
uv run main.py                                     # http://localhost:8000
```

No credential is stored in this project.

For frontend work, keep `uv run main.py` running and start `npm run dev` in `frontend/`.

## Debug values

Put `DEBUG="True"` in a `.env` file in the project root and restart. The activity panel then shows the LLM calls and
tokens of each agent (with how many input tokens came from the prompt cache), and their total for the turn. A `DEBUG` environment variable overrides the file. Drafting with
AI in the Studio is not counted.

## Mascot

The raccoon is presentation only, so the backend knows nothing about it. `frontend/src/mascot/` holds its artwork,
animations and the one function that turns a turn into a mood. It is also the coordinator's avatar.

## Themes

Pick one in Settings; it applies at once and the browser remembers it. Browsers that never picked one get
`MULTIAI_THEME` (`winter` or `midnight`, default `winter`), which can go in `.env`. Restart after changing it. To add a theme, create a folder in `frontend/src/themes/` like
`winter/` (colours in CSS, and optionally a scene and a mascot outfit), then list it in `themes/index.ts`.

## Chats

Use the folder icon on a chat to move it into a new or existing folder. A folder lasts as long as a chat is in it.
**Delete all chats** removes every stored conversation, including those in folders.

## Studio assistant

Under **Assistant**, ask in your own words for something the team should be able to do. The Studio assistant works
on it in the background, also with the page closed, and every step shows up there as it happens:

1. **Plan.** It reads the request and everything the team has: the agents, skills, tools, MCP servers and the
   coordinator's instructions. It decides whether a skill for one of the agents or a new agent fits, and writes
   down what is settled.
2. **Find out, then ask.** For each open point it first tries to settle it itself, by reading an entry or by
   running an agent, or the whole team, **read-only**. The plan shows what it found out and how. Only what you must
   decide becomes a question, with suggested answers to pick from (or "You decide"). Your answers refine the plan,
   which may raise new questions; after three rounds it decides the rest itself.
3. **Write.** When nothing is open, the Studio's drafting writes it from the plan.
4. **Your review.** Try it next to the plan, with the real team. Then save it, or say what should be different:
   your review, with the test conversation, goes back to step 1 and the draft is changed. Saving a skill also adds
   it to the agent it was made for.

Read-only means the agents it runs get only tools that cannot change anything: Python tools (they can only make
GET requests) and the MCP tools whose server declares them read-only (`readOnlyHint`). Your own tries in step 4
use all the tools, as the chat does.

A badge on **Assistant** counts the requests waiting for you. Requests are saved in `data/requests/` after every
step, and those under way continue after a restart.

Without a login everyone is the same user. Behind a proxy that signs people in, set `MULTIAI_USER_HEADER` to the
header it puts the user name in (such as `X-Forwarded-User`): each person then sees only their own requests. Only do
that when the proxy is the only way to reach the app, since anyone else could send the header themselves.

## Long chats

Once the messages the model is sent reach about 400,000 tokens (`MULTIAI_COMPACT_AFTER_TOKENS`), the older ones are
summarized. All of them stay stored and visible. Size is estimated at four characters a token. Choose a model whose
context window is larger than the limit: Claude Haiku 5.5 has 1M.

## Credentials

| `MULTIAI_BACKEND` | Uses | Billed to |
|---|---|---|
| `subscription` (default) | your local `claude` CLI login | your Claude plan's usage limits |
| `api` | `ANTHROPIC_API_KEY` | your Claude Console account |

The subscription route is for your own personal use. If other people will use the app, switch to
`api`: Anthropic does not allow serving other users with subscription credentials.

## How it works

```
React  ->  FastAPI (:8000)  ->  application  ->  Pydantic AI  ->  Claude
  ^            |
  +--- AG-UI --+   (server-sent events)
```

| Layer | Folder | Holds |
|---|---|---|
| Domain | `multiai/domain` | models, events and the interfaces (ports) |
| Application | `multiai/application` | the team, the Studio and its assistant, requests, chat and catalog rules |
| Infrastructure | `multiai/infrastructure` | Claude, file storage, the tool sandbox, MCP |
| API | `multiai/api` | HTTP and AG-UI |

`multiai/bootstrap.py` is the only place that picks implementations. A test enforces the import direction.

- **Coordinator:** it knows each agent's skills and tools, delegates, and writes the answer. An agent with
  "replies in the chat itself" on answers you directly. In the chat you always talk to the coordinator.
- **Studio:** draft with AI or write by hand, then test in a chat, run tool code, or connect to an MCP server.
  Nothing is written until you press Save.
- **Files:** `agents/<name>.md`, `skills/<name>/SKILL.md`, `tools/<name>.md` and `mcp/<name>.md` are Markdown
  with YAML frontmatter. Conversations, requests and settings are in `data/`. Both `data/` and `mcp/` are not in git.
- **Tools** are Python run by [Monty](https://github.com/pydantic/monty): no files, environment or processes,
  and HTTP only to the hosts the tool lists.
- **MCP servers** use Streamable HTTP or stdio. A stdio server runs a command on your machine;
  `MULTIAI_ALLOW_STDIO_MCP=false` switches that off. Write secrets as `${VAR}` to keep them out of the file.
- **Logs and traces** go to the console through [Logfire](https://pydantic.dev/logfire). Nothing is sent
  anywhere unless `LOGFIRE_TOKEN` is set, and prompts are left out unless `MULTIAI_LOG_CONTENT=true`.

There is no login, so the server listens on `127.0.0.1` only (`MULTIAI_HOST`, `MULTIAI_PORT`,
`MULTIAI_ALLOWED_HOSTS` override this).

## Test

```bash
uv run pytest     # no credentials or model calls needed
uv run ruff check . && uv run pyright
cd frontend && npm run build
```
