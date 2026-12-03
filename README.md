# AG-UI simple chat agent

A chat agent in two small files that speaks [AG-UI](https://github.com/ag-ui-protocol/ag-ui), the open event-based protocol between agents and user-facing apps.

![The chat page with its live event stream](docs/screenshot.png)

- **`server.py`**: a FastAPI endpoint that takes AG-UI's `RunAgentInput`, sends the chat to Gemini, and streams the reply back as AG-UI events.
- **`index.html`**: a chat page that uses the official `@ag-ui/client` (`HttpAgent`) and shows every event as it arrives.

One run looks like this:

```
RUN_STARTED
TEXT_MESSAGE_START      role: assistant
TEXT_MESSAGE_CONTENT    "Here is a haiku for you!..."
TEXT_MESSAGE_CONTENT    "Sharing data in the cloud,..."
TEXT_MESSAGE_END
RUN_FINISHED
```

The page never talks to the model. It only reads events, so you can swap this server for any agent framework with an AG-UI integration (LangGraph, CrewAI, Mastra, Google ADK, AWS Strands, ...) and the page stays the same.

## Run it

Needs Python 3.9+ and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip install -r requirements.txt
echo "GEMINI_API_KEY=your-key" > .env              # or export GEMINI_API_KEY=...
.venv/bin/python run_local.py                      # Windows: .venv\Scripts\python run_local.py
```

Open http://127.0.0.1:8765 and ask something.

## Three steps to your own

1. Install the package: `pip install ag-ui-protocol`
2. Stream events from your endpoint: `RUN_STARTED` → `TEXT_MESSAGE_*` → `RUN_FINISHED`
3. Point the client at it: `new HttpAgent({ url: "/agent" })`

More: [AG-UI docs](https://docs.ag-ui.com) · [live demos (Dojo)](https://dojo.ag-ui.com)

## License

MIT
