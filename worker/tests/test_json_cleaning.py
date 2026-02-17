import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from llm_client import clean_llm_json
import json

def test_json_cleaning():
    """Test that markdown-wrapped JSON is properly cleaned"""
    print("Running JSON cleaning tests...\n")
    
    # Test 1: Plain JSON (no cleaning needed)
    plain = '{"key": "value"}'
    result = clean_llm_json(plain)
    assert json.loads(result) == {"key": "value"}
    print("✓ Test 1 passed: Plain JSON unchanged")
    
    # Test 2: JSON wrapped in markdown fences
    markdown = '''```json
{"key": "value"}
```'''
    result = clean_llm_json(markdown)
    assert json.loads(result) == {"key": "value"}
    print("✓ Test 2 passed: Markdown fences removed")
    
    # Test 3: JSON with text before/after
    mixed = '''Here is the JSON:
{"key": "value"}
That was the JSON.'''
    result = clean_llm_json(mixed)
    assert json.loads(result) == {"key": "value"}
    print("✓ Test 3 passed: Extracted JSON from mixed text")
    
    # Test 4: Complex nested JSON
    complex_json = '{"a": {"b": [1, 2, 3]}, "c": "test"}'
    result = clean_llm_json(f"```\n{complex_json}\n```")
    assert json.loads(result) == json.loads(complex_json)
    print("✓ Test 4 passed: Complex JSON preserved")
    
    print("\n✅ All JSON cleaning tests passed!")

if __name__ == "__main__":
    test_json_cleaning()
