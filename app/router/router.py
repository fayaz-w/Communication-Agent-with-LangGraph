import json
import os
import operator
from typing import Annotated, Any, Dict, List, TypedDict

from langchain_core.messages import AIMessage, BaseMessage
from langgraph.graph import END, StateGraph

# Import specific agents
from app.agents.customer_agent.customer_agent import process_customer_agent
from app.agents.email_agent.email_agent import process_email_agent

# Try to import Gemini, handle if missing
try:
    from langchain_google_genai import ChatGoogleGenerativeAI

    HAS_GEMINI = True
except ImportError:
    HAS_GEMINI = False

# Define the State
class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], operator.add]
    context: Dict[str, Any]
    payload: Dict[str, Any]  # The detailed input payload
    current_agent: str
    next_action: str


def _gemini_validate_and_classify(payload: Dict[str, Any]):
    """
    Use Gemini to validate the incoming payload schema and classify the
    campaign type into the target agent. Returns a dict:
    { "valid": bool, "agent": str|None, "reason": str }
    """
    if not (HAS_GEMINI and os.getenv("GOOGLE_API_KEY")):
        return None

    try:
        llm = ChatGoogleGenerativeAI(model="gemini-pro")
        prompt = (
            "You are an API gateway validator. "
            "Given JSON from an external API, verify it matches the schema "
            "{payload:{id:str, campaign_type:str, day:str?}}. "
            "Respond ONLY with JSON containing keys valid (bool), "
            "agent (one of 'email_agent','customer_agent','unknown'), "
            "and reason (string). "
            "Classification: "
            "- email_agent if campaign_type mentions 'new' or 'campaign'. "
            "- customer_agent if it mentions 'reply' or 'negative'. "
            "If required fields are missing, set valid false and agent 'unknown'.\n"
            f"Input:\n{json.dumps(payload)}"
        )
        response = llm.invoke(prompt)
        parsed = json.loads(response.content)

        if not isinstance(parsed, dict):
            return None

        valid = bool(parsed.get("valid"))
        agent = parsed.get("agent")
        reason = parsed.get("reason", "")

        if agent not in {"email_agent", "customer_agent", "unknown"}:
            agent = "unknown"

        return {"valid": valid, "agent": agent, "reason": reason}
    except Exception as exc:
        print(f"Gemini validation error: {exc}")
        return None

def router_node(state: AgentState):
    """
    Analyzes the input payload and decides which agent to route to.
    Uses Gemini if available, otherwise mock logic.
    """
    # Check if we are re-entering with DB data
    context = state.get("context", {})
    if "db_injected" in context:
        requester = state.get("current_agent")
        if requester and requester != "router":
            return {
                "next_action": requester,
                "messages": [
                    AIMessage(content=f"Routing DB data back to {requester}")
                ],
            }

    payload = state.get("payload", {})
    campaign_type = payload.get("campaign_type", "").lower()

    print(f"Router Analysis: Campaign Type = {campaign_type}")

    # 1) Try Gemini-first validation & classification.
    gemini_eval = _gemini_validate_and_classify({"payload": payload})
    classification = None

    if gemini_eval:
        if not gemini_eval.get("valid", False):
            # Invalid payload, stop the graph and surface reason.
            reason = gemini_eval.get("reason", "Invalid payload.")
            return {
                "next_action": "end",
                "current_agent": "router",
                "messages": [AIMessage(content=f"Payload invalid: {reason}")],
            }
        classification = gemini_eval.get("agent")

    # 2) Fallback validation & rule-based classification
    if not classification or classification == "unknown":
        missing_fields = [
            field for field in ("id", "campaign_type") if field not in payload
        ]
        if missing_fields:
            return {
                "next_action": "end",
                "current_agent": "router",
                "messages": [
                    AIMessage(
                        content=f"Payload invalid: missing {', '.join(missing_fields)}"
                    )
                ],
            }

        if "new" in campaign_type or "campaign" in campaign_type:
            classification = "email_agent"
        elif "reply" in campaign_type or "negative" in campaign_type:
            classification = "customer_agent"
        else:
            classification = "end"

    if classification == "email_agent":
        return {
            "next_action": "email_agent",
            "current_agent": "router",
            "messages": [AIMessage(content="Routing to Email Agent")],
        }
    elif classification == "customer_agent":
        return {
            "next_action": "customer_agent",
            "current_agent": "router",
            "messages": [AIMessage(content="Routing to Customer Agent")],
        }
    else:
        return {
            "next_action": "end",
            "current_agent": "router",
            "messages": [AIMessage(content="Could not determine agent.")],
        }

# Note: We are now using the imported functions for agents

# --- Graph Construction ---

workflow = StateGraph(AgentState)

workflow.add_node("router", router_node)
workflow.add_node("email_agent", process_email_agent)
workflow.add_node("customer_agent", process_customer_agent)

workflow.set_entry_point("router")

# Conditional edges
def route_decision(state: AgentState):
    return state["next_action"]

workflow.add_conditional_edges(
    "router",
    route_decision,
    {
        "email_agent": "email_agent",
        "customer_agent": "customer_agent",
        "end": END
    }
)

workflow.add_conditional_edges(
    "email_agent",
    route_decision,
    {"db_request": END, "end": END}
)

workflow.add_conditional_edges(
    "customer_agent",
    route_decision,
    {"db_request": END, "end": END}
)

graph = workflow.compile()
