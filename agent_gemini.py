"""Same agent, same tools, running on Gemini through its OpenAI-compatible API."""
import argparse
import json
import os, sys
from gate import PROPOSE, Gate


from openai import OpenAI

from agent import ALLOWED, MAX_STEPS, SYSTEM, TOOLS

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")


def run(namespace):
    llm = OpenAI(api_key=os.environ["GEMINI_API_KEY"],
                 base_url="https://generativelanguage.googleapis.com/v1beta/openai/")
    schema = [{"type": "function", "function": {
        "name": t["name"], "description": t["description"],
        "parameters": t["input_schema"]}} for t in TOOLS]
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Find what is broken in namespace {namespace}."}]
    
    gate, final = Gate(ALLOWED, namespace), False
    
    for step in range(1, MAX_STEPS + 1):
        msg = llm.chat.completions.create(
            model=MODEL, messages=messages,
              tools=[PROPOSE] if final else schema + [PROPOSE],
              tool_choice="required" if final else "auto").choices[0].message
        if not msg.tool_calls:
            if final:
                break
            print(msg.content)
            final = True  # code asks for a proposal, no extra prompt
            continue
            
        messages.append(msg.model_dump(exclude_none=True))
       
        for call in msg.tool_calls:
            print(f"[{step}] {call.function.name} {call.function.arguments}")
            try:
                content, code = gate.call(call.function.name, call.function.arguments)
            except Exception as err:
                content, code = f"Error: {err}", None
            if code is not None:
                sys.exit(code)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": content})
           
    print("No proposal.")
    sys.exit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--namespace", default="test")
    run(parser.parse_args().namespace)
