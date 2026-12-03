# server.py: a simple AG-UI agent with a tool call and a human-in-the-loop approval
import json, os, uuid

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, StreamingResponse
from ag_ui.core import (PROTOCOL_VERSION, Interrupt, RunAgentInput, RunErrorEvent, RunFinishedEvent,
                        RunFinishedInterruptOutcome, RunFinishedSuccessOutcome, RunStartedEvent,
                        TextMessageContentEvent, TextMessageEndEvent, TextMessageStartEvent,
                        ToolCallArgsEvent, ToolCallEndEvent, ToolCallResultEvent, ToolCallStartEvent)
from ag_ui.encoder import EventEncoder

MODEL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:streamGenerateContent?alt=sse"
STYLE = ("You are a helpful email assistant. Look up a contact before emailing them. "
         "Keep emails to one or two friendly sentences, signed 'Cheers!'. Never use placeholders like [Your Name]. "
         "After a tool result, reply to the user in one short sentence.")

# Demo tools. Nothing is really emailed: send_email only reports what it would send.
CONTACTS = {"sam": "sam@example.com", "priya": "priya@example.com"}
def lookup_contact(name): return {"name": name, "email": CONTACTS.get(name.lower(), "unknown")}
def send_email(to, subject, body): return {"status": "sent", "to": to, "note": "demo: no real email"}
TOOLS = {"lookup_contact": lookup_contact, "send_email": send_email}
NEEDS_APPROVAL = {"send_email"}
DECLARATIONS = [
    {"name": "lookup_contact", "description": "Find a contact's email address by first name.",
     "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
    {"name": "send_email", "description": "Send an email. A human must approve it first.",
     "parameters": {"type": "object", "properties": {"to": {"type": "string"}, "subject": {"type": "string"},
                    "body": {"type": "string"}}, "required": ["to", "subject", "body"]}},
]

app = FastAPI()


@app.get("/")
def page():
    return FileResponse("index.html")


# Server-side memory per thread, like a framework checkpoint. It keeps the model's own turns
# (with their thought signatures) so a paused run can resume exactly where it stopped.
THREADS = {}  # thread_id -> Gemini contents
PENDING = {}  # interrupt id -> (tool_call_id, tool name, args)


async def gemini(contents):
    """Stream one Gemini turn; yields its parts (text pieces and function calls)."""
    body = {"contents": contents, "systemInstruction": {"parts": [{"text": STYLE}]},
            "tools": [{"functionDeclarations": DECLARATIONS}],
            "generationConfig": {"thinkingConfig": {"thinkingBudget": 0}}}
    async with httpx.AsyncClient(timeout=60) as http:
        async with http.stream("POST", MODEL, json=body,
                               headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}) as r:
            if r.status_code != 200:
                yield {"error": f"Gemini returned {r.status_code}: {(await r.aread()).decode()[:200]}"}
                return
            async for line in r.aiter_lines():
                if line.startswith("data: "):
                    for part in json.loads(line[6:])["candidates"][0]["content"].get("parts", []):
                        yield part


@app.post("/agent")
async def agent(run: RunAgentInput, request: Request):
    enc = EventEncoder(accept=request.headers.get("accept"))

    async def events():
        yield enc.encode(RunStartedEvent(thread_id=run.thread_id, run_id=run.run_id,
                                         protocol_version=PROTOCOL_VERSION))
        contents = THREADS.setdefault(run.thread_id, [])
        if not run.resume and run.messages and run.messages[-1].role == "user":
            contents.append({"role": "user", "parts": [{"text": run.messages[-1].content}]})

        # Resumed run: the human answered our approval request. Execute (or skip) the tool.
        for answer in run.resume or []:
            call_id, name, args = PENDING.pop(answer.interrupt_id)
            approved = answer.status == "resolved" and (answer.payload or {}).get("approved")
            result = TOOLS[name](**args) if approved else {"status": "rejected by the user"}
            yield enc.encode(ToolCallResultEvent(message_id=str(uuid.uuid4()), tool_call_id=call_id,
                                                 content=json.dumps(result)))
            contents.append({"role": "user", "parts": [{"functionResponse": {"name": name, "response": result}}]})

        while True:  # agent loop: model turn -> tool calls -> model turn ...
            msg, calls, model_parts = None, [], []
            async for part in gemini(contents):
                if part.get("error"):
                    yield enc.encode(RunErrorEvent(message=part["error"]))
                    return
                model_parts.append(part)
                if part.get("text"):
                    if not msg:
                        msg = str(uuid.uuid4())
                        yield enc.encode(TextMessageStartEvent(message_id=msg, role="assistant"))
                    yield enc.encode(TextMessageContentEvent(message_id=msg, delta=part["text"]))
                if part.get("functionCall"):
                    calls.append(part["functionCall"])
            if msg:
                yield enc.encode(TextMessageEndEvent(message_id=msg))
            if not calls:
                break
            contents.append({"role": "model", "parts": model_parts})
            for call in calls:
                call_id = str(uuid.uuid4())
                yield enc.encode(ToolCallStartEvent(tool_call_id=call_id, tool_call_name=call["name"]))
                yield enc.encode(ToolCallArgsEvent(tool_call_id=call_id, delta=json.dumps(call.get("args", {}))))
                yield enc.encode(ToolCallEndEvent(tool_call_id=call_id))
                if call["name"] in NEEDS_APPROVAL:  # pause the run and ask the human
                    args = call.get("args", {})
                    PENDING[f"approve-{call_id}"] = (call_id, call["name"], args)
                    yield enc.encode(RunFinishedEvent(thread_id=run.thread_id, run_id=run.run_id,
                        outcome=RunFinishedInterruptOutcome(type="interrupt", interrupts=[Interrupt(
                            id=f"approve-{call_id}", reason="tool_call", tool_call_id=call_id,
                            message=f"Send this email to {args.get('to')}?",
                            response_schema={"type": "object", "properties": {"approved": {"type": "boolean"}},
                                             "required": ["approved"]},
                            metadata={"ag-ui:tool-execution": "server"})])))
                    return
                result = TOOLS[call["name"]](**call.get("args", {}))
                yield enc.encode(ToolCallResultEvent(message_id=str(uuid.uuid4()), tool_call_id=call_id,
                                                     content=json.dumps(result)))
                contents.append({"role": "user", "parts": [{"functionResponse": {"name": call["name"], "response": result}}]})

        yield enc.encode(RunFinishedEvent(thread_id=run.thread_id, run_id=run.run_id,
                                          outcome=RunFinishedSuccessOutcome(type="success")))

    return StreamingResponse(events(), media_type=enc.get_content_type())
