from pathlib import Path
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from radar_cmf.agent.citations import GRAPH_SECTION_LABEL, NO_EVIDENCE_MESSAGE, Answer, Citation, validate_citations, with_disclaimer
from radar_cmf.agent.graph_repo import GraphFact, GraphRepo
from radar_cmf.agent.obligation_repo import InMemoryObligationRepo
from radar_cmf.agent.router import route_question
from radar_cmf.llm.client import LlmClient
from radar_cmf.models import NormaRef, Obligacion, ScoredChunk
from radar_cmf.retrieval.hybrid import HybridRetriever

PROMPT = (Path(__file__).parent.parent / "prompts" / "responder.md").read_text(encoding="utf-8")
CONTEXT_CHARS = 1500
TOP_K = 6


class AgentState(TypedDict, total=False):
    question: str
    route: Literal["grafo", "obligaciones", "contenido"]
    refs: list[NormaRef]
    contexts: list[ScoredChunk]
    facts: list[GraphFact]
    answer: Answer


def _evidence_from_chunks(contexts: list[ScoredChunk]) -> str:
    return "\n\n".join(f"[norma_id={c.norma_id} | section_label={c.section_label}]\n{c.text[:CONTEXT_CHARS]}" for c in contexts)


def _answer_from_facts(facts: list[GraphFact]) -> Answer:
    lines, citations = [], []
    for fact in facts:
        if not fact.in_corpus:
            lines.append(f"La norma consultada ({fact.norma_id}) no está indexada en el corpus.")
            continue
        vigencia = "Vigente" if fact.vigente_fuente else "No Vigente"
        derogada = f" Derogada por: {', '.join(fact.derogada_por)}." if fact.derogada_por else ""
        lines.append(
            f"{fact.norma_id} está {vigencia}.{derogada} "
            f"Modifica: {', '.join(fact.modifica) or 'ninguna'}. "
            f"Modificada por: {', '.join(fact.modificada_por) or 'ninguna'}. "
            f"Deroga: {', '.join(fact.deroga) or 'ninguna'}."
        )
        citations.append(Citation(norma_id=fact.norma_id, section_label=GRAPH_SECTION_LABEL))
    return Answer(text=" ".join(lines), citations=citations)


_CMF_PREFIXES = ("ncg_", "cir_", "ofc_", "ofo_")


def _answer_from_obligaciones(items: list[Obligacion]) -> Answer:
    lines, citations = [], []
    for item in items:
        plazo = f" Plazo: {item.plazo}." if item.plazo else ""
        lines.append(f"{item.sujeto} debe {item.deber}.{plazo} ({item.norma_id}, {item.section_label})")
        citations.append(Citation(norma_id=item.norma_id, section_label=item.section_label))
    return Answer(text=" ".join(lines), citations=citations)


def _needs_graph_reply(route: str, facts: list[GraphFact]) -> bool:
    if route == "grafo":
        return True
    return any(
        (not fact.in_corpus and fact.norma_id.startswith(_CMF_PREFIXES)) or (fact.in_corpus and fact.vigente_fuente is False)
        for fact in facts
    )


def build_agent(
    retriever: HybridRetriever,
    llm: LlmClient,
    graph_repo: GraphRepo,
    obligation_repo: InMemoryObligationRepo | None = None,
):
    obligations = obligation_repo or InMemoryObligationRepo([])
    def route(state: AgentState) -> AgentState:
        kind, refs = route_question(state["question"])
        return {"route": kind, "refs": refs}

    def graph_lookup(state: AgentState) -> AgentState:
        refs = state.get("refs") or []
        return {"facts": graph_repo.facts(refs) if refs else []}

    def retrieve(state: AgentState) -> AgentState:
        return {"contexts": retriever.search(state["question"], TOP_K)}

    def answer(state: AgentState) -> AgentState:
        facts, contexts = state.get("facts") or [], state.get("contexts") or []
        if _needs_graph_reply(state["route"], facts):
            if not any(fact.in_corpus for fact in facts):
                names = ", ".join(fact.norma_id for fact in facts)
                return {"answer": Answer(text=f"La norma consultada ({names}) no está indexada en el corpus.", citations=[])}
            return {"answer": _answer_from_facts(facts)}
        if state["route"] == "obligaciones":
            items = obligations.for_refs(state.get("refs") or [])
            if items:
                return {"answer": _answer_from_obligaciones(items)}
            if state.get("refs"):
                return {"answer": Answer(text=NO_EVIDENCE_MESSAGE, citations=[])}
        evidence = _evidence_from_chunks(contexts)
        if not evidence:
            return {"answer": Answer(text=NO_EVIDENCE_MESSAGE, citations=[])}
        return {"answer": llm.generate_json(PROMPT.format(pregunta=state["question"], evidencia=evidence), Answer)}

    def validate(state: AgentState) -> AgentState:
        current = state["answer"]
        if current.text.startswith("La norma consultada") or state.get("route") == "obligaciones":
            validated = current
        else:
            validated = validate_citations(current, state.get("contexts") or [], state.get("facts") or [])
        return {"answer": validated.model_copy(update={"text": with_disclaimer(validated.text)})}

    workflow = StateGraph(AgentState)
    workflow.add_node("route", route)
    workflow.add_node("graph_lookup", graph_lookup)
    workflow.add_node("retrieve", retrieve)
    workflow.add_node("answer", answer)
    workflow.add_node("validate", validate)
    workflow.add_edge(START, "route")
    workflow.add_edge("route", "graph_lookup")
    def after_lookup(state: AgentState) -> str:
        if _needs_graph_reply(state["route"], state.get("facts") or []):
            return "answer"
        if state["route"] == "obligaciones" and state.get("refs"):
            return "answer"
        return "retrieve"

    workflow.add_conditional_edges("graph_lookup", after_lookup)
    workflow.add_edge("retrieve", "answer")
    workflow.add_edge("answer", "validate")
    workflow.add_edge("validate", END)
    return workflow.compile()
