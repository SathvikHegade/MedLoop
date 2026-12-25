import re
import subprocess
import sys
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt


def scan(raw):
    data = subprocess.run(
        [sys.executable, str(Path(__file__).with_name("private_docs.py"))],
        input=raw,
        capture_output=True,
        check=True,
        timeout=10,
    ).stdout
    text = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", "eng"],
        input=data,
        capture_output=True,
        timeout=12,
        check=True,
    ).stdout.decode()[:4000]
    return data, text, raw


class Review(TypedDict, total=False):
    state_version: int
    document: str
    candidates: list[str]
    decision: str


def wait_for_review(s):
    return {"decision": interrupt({"document": s["document"], "candidates": s["candidates"]})}


def review(db, p, v, decision=None):
    graph = StateGraph(Review)
    graph.add_node("pharmacist", wait_for_review)
    graph.add_edge(START, "pharmacist")
    graph.add_node("return_to_clinic", lambda s: {"decision": s["decision"]})
    graph.add_conditional_edges(
        "pharmacist",
        lambda s: "return_to_clinic" if s["decision"] in ("clarify", "reject") else END,
    )
    graph.add_edge("return_to_clinic", END)
    flow = graph.compile(checkpointer=PostgresSaver(db))
    thread = db.execute(
        "select thread from documents where patient=%s and version=%s", (p, v)
    ).fetchone()["thread"]
    config = {"configurable": {"thread_id": thread}}
    state = flow.get_state(config)
    if state.values and (
        state.values.get("state_version", 1) != 1 or state.values.get("document") != f"{p}/{v}"
    ):
        raise ValueError("Unsupported prescription checkpoint")
    if decision:
        if decision not in ("approve", "clarify", "reject"):
            raise ValueError("Unsupported review decision")
        if state.values.get("decision") == decision and not state.next:
            return
        if "pharmacist" not in state.next:
            raise ValueError("No outstanding pharmacy review")
        result = flow.invoke(Command(resume=decision), config)
        if result.get("decision") != decision:
            raise ValueError("Review state mismatch")
    else:
        text = db.execute(
            "select extracted from documents where patient=%s and version=%s", (p, v)
        ).fetchone()["extracted"]
        candidates = sorted(set(re.findall(r"\bML-[0-9]{3}\b", text)))
        if not state.values:
            flow.invoke(
                {"state_version": 1, "document": f"{p}/{v}", "candidates": candidates}, config
            )
        return candidates


class Chat(TypedDict, total=False):
    text: str
    status: str
    language: str
    reply: str


def route(s):
    t = s["text"].lower().strip()
    if t in ("status", "track", "track order", "ಸ್ಥಿತಿ"):
        return "tracking"
    if t in ("slot", "change slot", "refill", "ಸಮಯ", "ಮರುಪೂರಣ"):
        return "choices"
    if t in ("help", "menu", "ಸಹಾಯ"):
        return "menu"
    return "handoff"


graph = StateGraph(Chat)
graph.add_node("tracking", lambda s: {"reply": s["status"]})
graph.add_node(
    "menu",
    lambda s: {
        "reply": "ಸ್ಥಿತಿ ಎಂದು ಬರೆಯಿರಿ ಅಥವಾ ಕೆಳಗಿನ ಆಯ್ಕೆಗಳನ್ನು ಬಳಸಿ."
        if s["language"] == "Kannada"
        else "Type status to track your order. Use the buttons below to manage refills."
    },
)
graph.add_node(
    "handoff",
    lambda s: {
        "reply": "ಔಷಧ ತಜ್ಞರಿಗೆ ವಿನಂತಿ ಕಳುಹಿಸಲಾಗಿದೆ."
        if s["language"] == "Kannada"
        else "A pharmacist callback has been requested."
    },
)
graph.add_node(
    "choices",
    lambda s: {
        "reply": "ಕೆಳಗೆ ನಿಮ್ಮ ಆದೇಶ ಅಥವಾ ಮರುಪೂರಣ ಆಯ್ಕೆಮಾಡಿ."
        if s["language"] == "Kannada"
        else "Choose the refill or reserved order below. Review the new total or window before confirming."
    },
)
graph.add_conditional_edges(START, route, ["tracking", "menu", "handoff", "choices"])
for node in ["tracking", "menu", "handoff", "choices"]:
    graph.add_edge(node, END)
chat = graph.compile()
