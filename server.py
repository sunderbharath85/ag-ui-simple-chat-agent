# server.py: a simple chat agent that speaks AG-UI
import json, os, uuid

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, StreamingResponse
from ag_ui.core import (PROTOCOL_VERSION, RunAgentInput, RunFinishedEvent, RunStartedEvent,
                        TextMessageContentEvent, TextMessageEndEvent, TextMessageStartEvent)
from ag_ui.encoder import EventEncoder

GEMINI = ("https://generativelanguage.googleapis.com/v1beta/models/"
          "gemini-flash-latest:streamGenerateContent?alt=sse")
STYLE = "You are a friendly assistant. Answer in two or three short sentences."
app = FastAPI()


@app.get("/")
def page():
    return FileResponse("index.html")


@app.post("/agent")
async def agent(run: RunAgentInput, request: Request):
    enc = EventEncoder(accept=request.headers.get("accept"))
    chat = [{"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
            for m in run.messages if m.role in ("user", "assistant") and m.content]

    async def events():
        yield enc.encode(RunStartedEvent(thread_id=run.thread_id, run_id=run.run_id,
                                         protocol_version=PROTOCOL_VERSION))
        msg = str(uuid.uuid4())
        yield enc.encode(TextMessageStartEvent(message_id=msg, role="assistant"))
        body = {"contents": chat, "systemInstruction": {"parts": [{"text": STYLE}]}}
        async with httpx.AsyncClient(timeout=60) as http:
            async with http.stream("POST", GEMINI, json=body,
                                   headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}) as r:
                async for line in r.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    for part in json.loads(line[6:])["candidates"][0]["content"].get("parts", []):
                        if part.get("text") and not part.get("thought"):
                            yield enc.encode(TextMessageContentEvent(message_id=msg, delta=part["text"]))
        yield enc.encode(TextMessageEndEvent(message_id=msg))
        yield enc.encode(RunFinishedEvent(thread_id=run.thread_id, run_id=run.run_id))

    return StreamingResponse(events(), media_type=enc.get_content_type())
