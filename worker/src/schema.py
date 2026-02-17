ENRICH_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "summary": {"type": "string"},
        "keywords": {"type": "array", "items": {"type": "string"}},
        "entities": {
            "type": "object",
            "properties": {
                "people": {"type": "array", "items": {"type": "string"}},
                "organizations": {"type": "array", "items": {"type": "string"}},
                "locations": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["people", "organizations", "locations"]
        },
        "category": {"type": "string"},
        "confidence": {"type": "number"}
    },
    "required": ["title", "summary", "keywords", "entities", "category", "confidence"]
}
