from pathlib import Path
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from radar_cmf.agent.citations import GRAPH_SECTION_LABEL, NO_EVIDENCE_MESSAGE, Answer, Citation, validate_citations, with_disclaimer
from radar_cmf.agent.graph_repo import GraphFact, GraphRepo
from radar_cmf.agent.router import route_question
from radar_cmf.llm.client import LlmClient
from radar_cmf.models import NormaRef, ScoredChunk
from radar_cmf.retrieval.hybrid import HybridRetriever

PROMPT = (Path(__file__).parent.parent / "prompts" / "responder.md").read_text(encoding="utf-8")
CONTEXT_CHARS = 1500
TOP_K = 6


class AgentState(TypedDict, total=False):
    question: str
    route: Literal["grafo", "contenido"]
    refs: list[NormaRef]
    contexts: list[ScoredChunk]
    facts: list[GraphFact]
    answer: Answer


def _evidence_from_chunks(contexts: list[ScoredChunk]) -> str:
    return "\n\n".join(f"[norma_id={c.norma_id} | section_label={c.section_label}]\n{c.text[:CONTEXT_CHARS]}" for c in contexts)


def _evidence_from_facts(facts: list[GraphFact]) -> str:
    def line(f: GraphFact) -> str:
        if not f.in_corpus:
            return f"[norma_id={f.norma_id} | section_label={GRAPH_SECTION_LABEL}] No está indexada en el corpus."
        vigencia = "Vigente" if f.vigente_fuente else "No Vigente"
        return (
            f"[norma_id={f.norma_id} | section_label={GRAPH_SECTION_LABEL}] Estado: {vigencia}. "
            f"Modifica: {', '.join(f.modifica) or 'ninguna'}. "
            f"Modificada por: {', '.join(f.modificada_por) or 'ninguna'}. Deroga: {', '.join(f.deroga) or 'ninguna'}. "
            f"Derogada por: {', '.join(f.derogada_por) or 'ninguna'}."
        )

    return "\n".join(line(f) for f in facts)


def build_agent(retriever: HybridRetriever, llm: LlmClient, graph_repo: GraphRepo):
    def route(state: AgentState) -> AgentState:
        kind, refs = route_question(state["question"])
        return {"route": kind, "refs": refs}

    def graph_lookup(state: AgentState) -> AgentState:
        return {"facts": graph_repo.facts(state["refs"]), "contexts": []}

    def retrieve(state: AgentState) -> AgentState:
        return {"contexts": retriever.search(state["question"], TOP_K), "facts": []}

    def answer(state: AgentState) -> AgentState:
        facts, contexts = state["facts"], state["contexts"]
        if state["route"] == "grafo" and not any(f.in_corpus for f in facts):
            names = ", ".join(f.norma_id for f in facts)
            return {"answer": Answer(text=f"La norma consultada ({names}) no está indexada en el corpus.", citations=[])}
        evidence = _evidence_from_facts(facts) if state["route"] == "grafo" else _evidence_from_chunks(contexts)
        if not evidence:
            return {"answer": Answer(text=NO_EVIDENCE_MESSAGE, citations=[])}
        generated = llm.generate_json(PROMPT.format(pregunta=state["question"], evidencia=evidence), Answer)
        if state["route"] == "grafo":
            generated = generated.model_copy(
                update={"citations": [Citation(norma_id=f.norma_id, section_label=GRAPH_SECTION_LABEL) for f in facts if f.in_corpus]}
            )
        return {"answer": generated}

    def validate(state: AgentState) -> AgentState:
        current = state["answer"]
        if current.text.startswith("La norma consultada"):
            validated = current
        else:
            validated = validate_citations(current, state["contexts"], state["facts"])
        return {"answer": validated.model_copy(update={"text": with_disclaimer(validated.text)})}

    workflow = StateGraph(AgentState)
    workflow.add_node("route", route)
    workflow.add_node("graph_lookup", graph_lookup)
    workflow.add_node("retrieve", retrieve)
    workflow.add_node("answer", answer)
    workflow.add_node("validate", validate)
    workflow.add_edge(START, "route")
    workflow.add_conditional_edges("route", lambda s: "graph_lookup" if s["route"] == "grafo" else "retrieve")
    workflow.add_edge("graph_lookup", "answer")
    workflow.add_edge("retrieve", "answer")
    workflow.add_edge("answer", "validate")
    workflow.add_edge("validate", END)
    return workflow.compile()
