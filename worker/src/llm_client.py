from google import genai
import json
import random
import os

def mock_llm_response():
    return {
        "title": "Mock Enriched Document",
        "summary": "This summary is generated using mock mode without any external LLM.",
        "keywords": ["mock", "document", "enrichment", "worker"],
        "entities": {
            "people": [],
            "organizations": [],
            "locations": []
        },
        "category": "general",
        "confidence": round(random.uniform(0.7, 0.95), 2)
    }

def call_llm(prompt: str, mock=True):
    if mock:
        # To Test Retry Logic
        if random.random() < 0.2:
            return "INVALID JSON RESPONSE"
        return json.dumps(mock_llm_response())
    
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise Exception("GEMINI_API_KEY missing in .env")

    client = genai.Client(api_key=api_key)

    response = client.models.generate_content(
        model="gemini-3-flash-preview",
        contents=prompt
    )

    return response.text
