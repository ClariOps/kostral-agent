"""Same agent, same tools, running on Gemini through its OpenAI-compatible API."""
import argparse
import json
import os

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

    for step in range(1, MAX_STEPS + 1):
        msg = llm.chat.completions.create(
            model=MODEL, messages=messages, tools=schema).choices[0].message
        messages.append(msg.model_dump(exclude_none=True))

        if not msg.tool_calls:
            print("\n" + (msg.content or "No answer returned."))
            return

        for call in msg.tool_calls:
            print(f"[{step}] {call.function.name} {call.function.arguments}")
            try:
                args = json.loads(call.function.arguments or "{}")
                output = ALLOWED[call.function.name](namespace, **args)
                content = json.dumps(output, default=str)
            except Exception as err:
                content = f"Error: {err}"
            messages.append({"role": "tool", "tool_call_id": call.id, "content": content})

    print("Step limit reached without a diagnosis.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--namespace", default="test")
    run(parser.parse_args().namespace)
