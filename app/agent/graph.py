import json
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from app.llm.base import ChatMessage
from app.llm.factory import get_llm_provider
from app.rag.retriever import fetch_recent_homework, lookup_student_by_wa, search_knowledge_vector

IntentType = Literal["homework", "absence", "faq", "sensitive", "unknown"]

class AgentState(TypedDict):
    sender_wa: str
    message_text: str
    query_embedding: list[float] | None
    student: dict | None
    intent: IntentType
    context_items: list[str]
    draft_reply: str
    requires_hitl: bool

async def resolve_student_node(state: AgentState) -> dict:
    student = lookup_student_by_wa(state["sender_wa"])
    return {"student": student}

async def triage_intent_node(state: AgentState) -> dict:
    provider = get_llm_provider()
    system_prompt = (
        "Classify the parent WhatsApp message into exactly one intent: "
        "homework, absence, faq, sensitive, unknown. "
        'Return JSON only: {"intent": "..."}'
    )
    result = await provider.complete(
        [
            ChatMessage(role="system", content=system_prompt),
            ChatMessage(role="user", content=state["message_text"]),
        ],
        temperature=0.0,
        json_mode=True,
        timeout_seconds=5.0,
    )
    try:
        intent = json.loads(result.text).get("intent", "unknown")
    except Exception:
        intent = "unknown"

    if intent not in {"homework", "absence", "faq", "sensitive", "unknown"}:
        intent = "unknown"
    return {"intent": intent}

async def retrieve_rag_node(state: AgentState) -> dict:
    student = state.get("student") or {}
    grade = student.get("grade")
    section = student.get("section")
    items: list[str] = []

    if state["intent"] == "homework" and grade and section:
        for row in fetch_recent_homework(grade, section):
            items.append(f"[HW {row['subject']} due {row['due_on']}] {row['details']}")

    embedding = state.get("query_embedding")
    if embedding:
        chunks = search_knowledge_vector(embedding, grade=grade, limit=4)
        for ch in chunks:
            items.append(f"[{ch['source_type']}: {ch['title']}] {ch['content']}")

    return {"context_items": items}

async def draft_reply_node(state: AgentState) -> dict:
    intent = state["intent"]
    context_block = "\n".join(state.get("context_items") or []) or "No grounded records found."

    if intent == "sensitive":
        return {
            "draft_reply": "Thank you for sharing this. I am routing your message directly to the class teacher for personal review.",
            "requires_hitl": True,
        }

    provider = get_llm_provider()
    system_prompt = (
        "You are a concise, polite school WhatsApp assistant. "
        "Answer ONLY using the provided context. If context is missing or the message is an absence request, "
        "keep the draft tentative and state that the teacher will confirm."
    )
    user_prompt = f"Intent: {intent}\nParent message: {state['message_text']}\nContext:\n{context_block}"

    result = await provider.complete(
        [
            ChatMessage(role="system", content=system_prompt),
            ChatMessage(role="user", content=user_prompt),
        ],
        temperature=0.2,
        timeout_seconds=8.0,
    )
    requires_hitl = intent in {"absence", "unknown"} or not state.get("context_items")
    return {"draft_reply": result.text.strip(), "requires_hitl": requires_hitl}

def build_agent_graph():
    graph = StateGraph(AgentState)
    graph.add_node("resolve_student", resolve_student_node)
    graph.add_node("triage_intent", triage_intent_node)
    graph.add_node("retrieve_rag", retrieve_rag_node)
    graph.add_node("draft_reply", draft_reply_node)

    graph.add_edge(START, "resolve_student")
    graph.add_edge("resolve_student", "triage_intent")
    graph.add_edge("triage_intent", "retrieve_rag")
    graph.add_edge("retrieve_rag", "draft_reply")
    graph.add_edge("draft_reply", END)
    return graph.compile()


agent_graph = build_agent_graph()