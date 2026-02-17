from google import genai
import json
import random
import os
import re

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

def clean_llm_json(raw_text: str) -> str:
    """
    Cleans LLM output by removing markdown code fences and extracting JSON.
    Handles cases like:
    ```json
    {"key": "value"}
    ```
    """
    # Remove markdown code fences
    text = re.sub(r'^```(?:json)?\s*', '', raw_text.strip(), flags=re.MULTILINE)
    text = re.sub(r'\s*```$', '', text.strip(), flags=re.MULTILINE)
    
    # Try to find JSON object in the text
    match = re.search(r'\{.*\}', text, re.DOTALL)
    if match:
        return match.group(0)
    
    return text.strip()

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

    # Clean the response before returning
    return clean_llm_json(response.text)
