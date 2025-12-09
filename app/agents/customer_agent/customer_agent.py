from langchain_core.messages import AIMessage

def process_customer_agent(state):
    """
    Main logic for the Customer Agent.
    Just prints and returns.
    """
    print("--- Executing Customer Agent ---")
    print("Customer Agent is triggered.")
    
    return {
        "next_action": "end",
        "current_agent": "customer_agent",
        "messages": [AIMessage(content="Customer Agent task completed.")]
    }
