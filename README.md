# AG-UI simple chat agent: tool calls + human in the loop

A small email assistant that speaks [AG-UI](https://github.com/ag-ui-protocol/ag-ui), the open event-based protocol between agents and user-facing apps. It calls a tool, then pauses and asks you before it sends anything.

![The chat page: a tool call, an approval card, and the live event stream](docs/screenshot.png)

- **`server.py`**: a FastAPI endpoint that takes AG-UI's `RunAgentInput`, runs Gemini with two tools, and streams everything back as AG-UI events.
  - `lookup_contact` runs straight away (`TOOL_CALL_START / ARGS / END / RESULT`).
  - `send_email` needs a human: the run ends with `RUN_FINISHED { outcome: { type: "interrupt", reason: "tool_call" } }`. **It's a demo stub: no real email is sent.**
- **`index.html`**: a chat page using the official `@ag-ui/client` (`HttpAgent`). It renders tool calls as cards, shows an approval card on the interrupt, and resumes the run with `resume: [{ interruptId, status: "resolved", payload: { approved } }]`. Every event shows up in the panel on the right.

One conversation, two runs:

```
run 1   RUN_STARTED
        TOOL_CALL_START lookup_contact · TOOL_CALL_ARGS {"name": "Sam"} · TOOL_CALL_END
        TOOL_CALL_RESULT {"email": "sam@example.com"}
        TOOL_CALL_START send_email · TOOL_CALL_ARGS {...} · TOOL_CALL_END
        RUN_FINISHED  outcome: interrupt          <- the page asks you
run 2   RUN_STARTED                               <- you approved (resume)
        TOOL_CALL_RESULT {"status": "sent", "note": "demo: no real email"}
        TEXT_MESSAGE_START · TEXT_MESSAGE_CONTENT · TEXT_MESSAGE_END
        RUN_FINISHED  outcome: success
```

The page never talks to the model. It only reads events, so any agent framework with an AG-UI integration (LangGraph, CrewAI, Mastra, Google ADK, AWS Strands, ...) can drive the same page, interrupts included.

The server keeps each thread's model turns in memory (like a framework checkpoint), so a paused run resumes exactly where it stopped.

## Run it

Needs Python 3.9+ and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip install -r requirements.txt
echo "GEMINI_API_KEY=your-key" > .env              # or export GEMINI_API_KEY=...
.venv/bin/python run_local.py                      # Windows: .venv\Scripts\python run_local.py
```

Open http://127.0.0.1:8765 and try: *Email Sam that the AG-UI demo is ready.*

## Three steps to your own

1. Stream tool calls: `TOOL_CALL_START → ARGS → END → RESULT`
2. Pause risky ones with an interrupt: `RUN_FINISHED · outcome: interrupt`
3. Resume the run when the user decides: `agent.runAgent({ resume: [{ interruptId, status: "resolved", payload: { approved: true } }] })`

More: [AG-UI docs](https://docs.ag-ui.com) · [interrupts](https://docs.ag-ui.com/concepts/interrupts) · [live demos (Dojo)](https://dojo.ag-ui.com)

## License

MIT
