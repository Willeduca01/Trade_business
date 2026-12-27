from langgraph.graph import END, START, StateGraph

from agents import AgentState
from agents.analista import analista_node
from agents.leao import leao_node
from agents.radar import radar_node
from agents.rastreador import rastreador_node
from agents.reuniao import reuniao_node


def build_graph():
    workflow = StateGraph(AgentState)

    workflow.add_node("radar", radar_node)
    workflow.add_node("analista", analista_node)
    workflow.add_node("rastreador", rastreador_node)
    workflow.add_node("reuniao", reuniao_node)
    workflow.add_node("leao", leao_node)

    workflow.add_edge(START, "radar")
    workflow.add_edge("radar", "analista")
    workflow.add_edge("radar", "rastreador")
    workflow.add_edge(["analista", "rastreador"], "reuniao")
    workflow.add_edge("reuniao", "leao")
    workflow.add_edge("leao", END)

    return workflow.compile()
