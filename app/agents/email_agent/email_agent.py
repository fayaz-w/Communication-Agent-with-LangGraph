import os
import json
from langchain_core.messages import AIMessage

TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../templates/email")

def process_email_agent(state):
    """
    Main logic for the Email Agent.
    """
    print("--- Executing Email Agent ---")
    context = state.get("context", {})
    payload = state.get("payload", {})
    
    # 1. Check if we have the DB data required
    # We expect 'db_injected' to contain the fields Name, Company, Industry
    db_data = context.get("db_injected")
    
    if not db_data:
        # We need data. Formulate the request.
        # User said: "request the db data with the id and the required data is Name, Company and industry"
        print("Email Agent: Data missing. Requesting from DB/API...")
        request_id = payload.get("id")
        
        api_request = {
            "request_type": "db_query",
            "id": request_id, 
            "fields": ["Name", "Company", "Industry"]
        }
        
        return {
            "next_action": "db_request",
            "current_agent": "email_agent",
            "context": {**context, "api_request": api_request},
            "messages": [AIMessage(content="Requesting data from DB")]
        }
        
    # 2. We have data. Generate the email.
    print(f"Email Agent: Data received: {db_data}")
    
    day = payload.get("day", "day1") # Default to day1
    template_filename = f"{day}.j2"
    template_path = os.path.join(TEMPLATE_DIR, template_filename)
    
    # Read Template
    try:
        with open(template_path, "r", encoding="utf-8") as f:
            template_content = f.read()
    except FileNotFoundError:
        return {
            "next_action": "end",
            "messages": [AIMessage(content=f"Error: Template {template_filename} not found.")]
        }
    
    # It seems the template file content provided by the user is a JSON string *containing* the placeholder text.
    # Example: { "subject": ..., "body": "Hi {{ Name }}..." }
    # We should parse this JSON first, then replace placeholders in the body/subject.
    
    try:
        template_json = json.loads(template_content)
        subject_tmpl = template_json.get("subject", "")
        body_tmpl = template_json.get("body", "")
    except json.JSONDecodeError:
        # Fallback if it's just raw text
        subject_tmpl = "No Subject"
        body_tmpl = template_content

    # Replace Placeholders
    # Data is in db_data e.g. {"Name": "...", "Company": "...", "Industry": "..."}
    name = db_data.get("Name", "there")
    company = db_data.get("Company", "your company")
    industry = db_data.get("Industry", "your industry")
    
    final_subject = subject_tmpl.replace("{{ Name }}", name).replace("{{ Company }}", company).replace("{{ Industry }}", industry)
    final_body = body_tmpl.replace("{{ Name }}", name).replace("{{ Company }}", company).replace("{{ Industry }}", industry)
    
    result = {
        "subject": final_subject,
        "body": final_body
    }
    
    return {
        "next_action": "end",
        "current_agent": "email_agent",
        "messages": [AIMessage(content=json.dumps(result, indent=2))]
    }
