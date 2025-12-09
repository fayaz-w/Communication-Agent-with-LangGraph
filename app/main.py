import json
from typing import Any, Dict, Optional, Tuple

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.router.router import graph

load_dotenv()

app = FastAPI(title="LangChain Multi-Agent Router")


# -----------------------------
# Schemas
# -----------------------------
class RequestPayload(BaseModel):
    id: str
    campaign_type: str
    day: Optional[str] = "day1"


class RequestSchema(BaseModel):
    payload: RequestPayload


class DbResponseSchema(BaseModel):
    payload: RequestPayload
    db_data: Dict[str, Any]


# -----------------------------
# Helpers
# -----------------------------
def _initial_state(payload: Dict[str, Any], context: Optional[Dict[str, Any]] = None, current_agent: str = "router"):
    return {
        "messages": [("user", f"Process campaign: {payload.get('campaign_type')}")],
        "context": context or {},
        "payload": payload,
        "current_agent": current_agent,
    }


def _extract_email_from_messages(messages) -> Optional[Dict[str, Any]]:
    """
    Find the last AI message that contains JSON for the email.
    """
    for msg in reversed(messages):
        if isinstance(msg, tuple):
            # tuples are (role, content)
            content = msg[1]
        else:
            content = getattr(msg, "content", None)

        if not content or not isinstance(content, str):
            continue
        if '"subject"' in content and '"body"' in content:
            try:
                return json.loads(content)
            except Exception:
                continue
    return None


# -----------------------------
# Endpoints
# -----------------------------
@app.get("/")
def read_root():
    return {"message": "LangChain Multi-Agent Router System is Running"}


@app.post("/process/start")
async def process_start(request: RequestSchema):
    """
    Step 1: run router -> agent until we hit a DB request or finish.
    Returns api_request if DB is needed so the caller can fulfill it.
    """
    try:
        payload = request.payload.dict()
        state = _initial_state(payload)
        result = await graph.ainvoke(state)

        if result.get("next_action") == "db_request":
            api_request = result.get("context", {}).get("api_request", {})
            return {
                "status": "db_request",
                "api_request": api_request,
                "payload": payload,
            }

        # Completed without needing DB
        email = _extract_email_from_messages(result.get("messages", []))
        return {"status": "success", "email": email, "final_state": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/process/complete")
async def process_complete(request: DbResponseSchema):
    """
    Step 2: caller provides the DB data. We inject and let the graph finish.
    """
    try:
        payload = request.payload.dict()
        db_data = request.db_data

        state = _initial_state(
            payload,
            context={"db_injected": db_data},
            current_agent="email_agent",  # routes DB back to email agent
        )

        result = await graph.ainvoke(state)
        email = _extract_email_from_messages(result.get("messages", []))

        return {"status": "success", "email": email, "final_state": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/process")  # legacy one-shot flow with mock DB
async def process_request(request: RequestSchema):
    """
    Legacy: one-shot flow that mocks DB fetch internally.
    """
    try:
        payload = request.payload.dict()
        initial_state = _initial_state(payload)

        final_state = await graph.ainvoke(initial_state)

        if final_state.get("next_action") == "db_request":
            api_request = final_state.get("context", {}).get("api_request", {})
            print(f"API received DB Request: {api_request}")

            req_id = api_request.get("id")
            mock_db_data = {
                "Name": "John Doe",
                "Company": "Acme Corp",
                "Industry": "SaaS",
                "id": req_id,
            }

            print(f"API Fetched Data: {mock_db_data}")

            new_state = {
                "messages": final_state["messages"],
                "context": {**final_state["context"], "db_injected": mock_db_data},
                "payload": final_state["payload"],
                "current_agent": final_state["current_agent"],
                "next_action": "resume",  # Signal to resume
            }

            print("API passing data back to Router...")
            final_state = await graph.ainvoke(new_state)

        email = _extract_email_from_messages(final_state.get("messages", []))

        return {"status": "success", "email": email, "final_state": final_state}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
