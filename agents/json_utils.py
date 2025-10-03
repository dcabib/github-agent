"""
JSON parsing utilities for handling LLM responses
"""

import json
from typing import Any, Dict
from loguru import logger


def parse_llm_json(response_text: str, fallback: Dict[str, Any] = None) -> Dict[str, Any]:
    """
    Parse JSON from LLM response, handling markdown code blocks
    
    Args:
        response_text: Raw LLM response text
        fallback: Default dict to return if parsing fails
        
    Returns:
        Parsed JSON dict or fallback
    """
    text = response_text.strip()
    
    # Try to extract JSON from markdown code blocks
    if '```json' in text:
        # Extract content between ```json and ```
        start = text.find('```json') + 7
        end = text.find('```', start)
        if end > start:
            text = text[start:end].strip()
    elif '```' in text:
        # Extract content between ``` and ```
        start = text.find('```') + 3
        end = text.find('```', start)
        if end > start:
            text = text[start:end].strip()
    
    try:
        result = json.loads(text)
        return result
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse JSON: {e}")
        logger.error(f"Response excerpt: {response_text[:200]}")
        
        if fallback is None:
            fallback = {}
        return fallback
