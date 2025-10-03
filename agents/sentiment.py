"""
Sentiment Analyzer Agent - Priority assignment
"""

import json
from typing import Dict, Any
from agents.base import BaseAgent
from agents.json_utils import parse_llm_json


class SentimentAnalyzerAgent(BaseAgent):
    """
    Sentiment analyzer for priority assignment
    
    Assigns priority P0-P4 based on urgency and impact
    """
    
    def _process(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analyze issue urgency and assign priority
        
        Args:
            context: Contains 'issue' and 'classification'
            
        Returns:
            Priority analysis result
        """
        issue = context.get('issue')
        classification = context.get('classification', 'question')
        
        if not issue:
            raise ValueError("Issue not provided in context")
        
        # Build prompt
        prompt = self._build_prompt(issue, classification)
        
        system_prompt = """You are an expert at prioritizing software issues.
Assign priority P0-P4 based on urgency, impact, and user sentiment.
Return valid JSON only."""
        
        # Invoke LLM
        response = self.bedrock.invoke(
            prompt=prompt,
            system_prompt=system_prompt,
            max_tokens=400,
            temperature=0.0
        )
        
        # Parse response using utility function
        fallback = {
            'priority': 'P3',
            'urgency': 'normal',
            'sentiment': 0.0,
            'impact': 'limited',
            'justification': 'Unable to determine priority accurately'
        }
        
        result = parse_llm_json(response['text'], fallback)
        
        if result != fallback:
            self.logger.info(f"Successfully parsed priority: {result.get('priority')}")
        else:
            self.logger.warning("Failed to parse JSON, using default priority")
        
        return {
            'priority': result.get('priority', 'P3'),
            'urgency': result.get('urgency', 'normal'),
            'sentiment': result.get('sentiment', 0.0),
            'impact': result.get('impact', 'limited'),
            'justification': result.get('justification', ''),
            'cost': response.get('cost', 0.0),
            'tokens': {
                'input': response.get('input_tokens', 0),
                'output': response.get('output_tokens', 0)
            }
        }
    
    def _build_prompt(self, issue, classification: str) -> str:
        """Build priority assignment prompt with few-shot examples"""
        
        prompt = f"""Analyze this {classification} like you're triaging with your team. Be direct and helpful.

Few-shot examples:

Example 1:
Issue: "All deployments failing in prod with 500 error"
Priority: P0
Dev note: "Yikes! Production's down, everyone's blocked. Drop everything and fix this ASAP."

Example 2:
Issue: "sam local start-api doesn't hot-reload"
Priority: P2
Dev note: "Annoying for local dev but there's a workaround (restart manually). Important UX improvement though."

Example 3:
Issue: "Add --quiet flag to suppress output"
Priority: P4
Dev note: "Nice-to-have feature. Would be convenient but nobody's blocked without it."

Now analyze this one:

Type: {classification}
Title: {issue.title}
Description: {issue.body[:800] if issue.body else 'No description'}
Author: {issue.author}
Labels: {', '.join(issue.labels) if issue.labels else 'None'}

Quick triage questions:
- Users blocked? Production impact?
- Workaround exists?
- Data/security at risk?
- How widespread is this?

RESPOND WITH ONLY THIS JSON (no markdown, no explanation):
{{
  "priority": "P3",
  "urgency": "normal",
  "sentiment": 0.5,
  "impact": "limited",
  "justification": "Feature request with clear use case but not urgent"
}}"""
        
        return prompt
