"""
Coordinator Agent - Issue classification and orchestration
"""

import json
from typing import Dict, Any
from agents.base import BaseAgent
from agents.json_utils import parse_llm_json


class CoordinatorAgent(BaseAgent):
    """
    Coordinator agent for issue classification
    
    Classifies issues into: bug, feature, question, documentation, security
    """
    
    def _process(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Classify issue type
        
        Args:
            context: Contains 'issue' with Issue model
            
        Returns:
            Classification result
        """
        issue = context.get('issue')
        if not issue:
            raise ValueError("Issue not provided in context")
        
        # Prepare prompt
        prompt = self._build_prompt(issue)
        system_prompt = """You are an expert issue triager for the AWS SAM CLI project.
Classify issues accurately into one of: bug, feature, question, documentation, security.
Return valid JSON only."""
        
        # Invoke LLM
        response = self.bedrock.invoke(
            prompt=prompt,
            system_prompt=system_prompt,
            max_tokens=500,
            temperature=0.0
        )
        
        # Parse response using utility function
        fallback = {
            'type': 'question',
            'confidence': 0.5,
            'reasoning': 'Failed to classify accurately',
            'requires_more_info': False
        }
        
        result = parse_llm_json(response['text'], fallback)
        
        if result != fallback:
            self.logger.info(f"Successfully parsed classification: {result.get('type')}")
        else:
            self.logger.warning("Failed to parse JSON, using fallback")
        
        return {
            'classification': result.get('type', 'question'),
            'confidence': result.get('confidence', 0.5),
            'reasoning': result.get('reasoning', ''),
            'requires_more_info': result.get('requires_more_info', False),
            'missing_info': result.get('missing_info', []),
            'cost': response.get('cost', 0.0),
            'tokens': {
                'input': response.get('input_tokens', 0),
                'output': response.get('output_tokens', 0)
            }
        }
    
    def _build_prompt(self, issue) -> str:
        """Build classification prompt with few-shot examples"""
        
        # Prepare issue text
        issue_text = issue.body[:2000] if issue.body else 'No description provided'
        
        prompt = f"""Classify this AWS SAM CLI GitHub issue. Respond with ONLY valid JSON, no other text.

ISSUE:
Title: {issue.title}
Body: {issue_text}
Author: {issue.author}

CLASSIFICATION TYPES:
- "feature": New functionality, enhancement, or improvement request
- "bug": Something broken, error, or not working as expected  
- "question": User needs help, clarification, or guidance
- "documentation": Docs issue (missing, unclear, or incorrect)
- "security": Security vulnerability or concern

RESPOND WITH ONLY THIS JSON (no markdown, no explanation):
{{
  "type": "feature",
  "confidence": 0.95,
  "reasoning": "This is clearly requesting new functionality for ARN support",
  "requires_more_info": false,
  "missing_info": []
}}"""
        
        return prompt
