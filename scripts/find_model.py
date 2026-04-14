"""Quick test to find a working free model on OpenRouter."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv
load_dotenv()

from openai import OpenAI

key = os.getenv("OPENROUTER_API_KEY", "")
client = OpenAI(api_key=key, base_url="https://openrouter.ai/api/v1")

# Try several known free/cheap models
candidates = [
    "meta-llama/llama-3.3-70b-instruct:free",
    "google/gemma-3-4b-it:free",
    "deepseek/deepseek-r1:free",
    "qwen/qwen3-4b:free",
    "google/gemma-3-27b-it:free",
    "mistralai/mistral-small-3.1-24b-instruct:free",
    "nvidia/llama-3.1-nemotron-70b-instruct:free",
]

for model in candidates:
    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "Say hello in one word."}],
            max_tokens=10,
        )
        reply = resp.choices[0].message.content.strip()
        print(f"[OK] {model} -> {reply}")
    except Exception as e:
        err = str(e)[:80]
        print(f"[--] {model} -> {err}")
