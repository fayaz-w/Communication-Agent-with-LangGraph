import requests
import json
import time

URL = "http://127.0.0.1:8010/process"

def test_router():
    # Test 1: Email Agent (New Campaign) -> Expect Template Filled
    print("Testing Email Agent (New Campaign)...")
    payload1 = {
        "payload": {
            "id": "1001",
            "campaign_type": "New Campaign",
            "day": "day1"
        }
    }
    try:
        response = requests.post(URL, json=payload1)
        print(f"Status: {response.status_code}")
        # Parse output for readability
        res_json = response.json()
        if res_json.get("status") == "success":
             msgs = res_json["final_state"]["messages"]
             last_msg = msgs[-1]
             content = last_msg["content"] if isinstance(last_msg, dict) else str(last_msg)
             print(f"Result Content:\n{content}")
        else:
             print(f"Response: {json.dumps(res_json, indent=2)}")
    except Exception as e:
        print(f"Error: {e}")

    print("\n----------------\n")

    # Test 2: Customer Agent (Reply)
    print("Testing Customer Agent (Reply)...")
    payload2 = {
        "payload": {
            "id": "1002",
            "campaign_type": "Reply negative",
            "day": "day1"
        }
    }
    try:
        response = requests.post(URL, json=payload2)
        print(f"Status: {response.status_code}")
        res_json = response.json()
        if res_json.get("status") == "success":
             msgs = res_json["final_state"]["messages"]
             last_msg = msgs[-1]
             content = last_msg["content"] if isinstance(last_msg, dict) else str(last_msg)
             print(f"Result Content:\n{content}")
        else:
             print(f"Response: {json.dumps(res_json, indent=2)}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    time.sleep(2)
    test_router()
