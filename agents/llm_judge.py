"""
LLM as Judge Agent - Quality validation
"""

import json
from typing import Dict, Any
from agents.base import BaseAgent
from agents.json_utils import parse_llm_json


class LLMJudgeAgent(BaseAgent):
    """
    LLM as Judge for validating agent outputs
    
    Validates quality of each agent's execution before proceeding
    """
    
    def _process(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate agent output quality
        
        Args:
            context: Contains 'agent_name', 'agent_output', 'validation_criteria'
            
        Returns:
            Validation result
        """
        agent_name = context.get('agent_name')
        agent_output = context.get('agent_output', {})
        criteria = context.get('validation_criteria', {})
        
        if not agent_name:
            raise ValueError("Agent name not provided")
        
        # Build validation prompt
        prompt = self._build_validation_prompt(agent_name, agent_output, criteria)
        
        system_prompt = """You are a quality validator (LLM as Judge).
Evaluate if the agent output meets the validation criteria.
Return valid JSON only."""
        
        # Invoke LLM
        response = self.bedrock.invoke(
            prompt=prompt,
            system_prompt=system_prompt,
            max_tokens=400,
            temperature=0.0
        )
        
        # Parse response using utility
        fallback = {
            'valid': True,  # Default to valid if parsing fails
            'confidence': 0.5,
            'issues': ['Failed to parse validation'],
            'recommendation': 'approve'
        }
        
        result = parse_llm_json(response['text'], fallback)
        
        return {
            'valid': result.get('valid', True),
            'confidence': result.get('confidence', 0.5),
            'issues': result.get('issues', []),
            'recommendation': result.get('recommendation', 'approve'),
            'agent_validated': agent_name,
            'cost': response.get('cost', 0.0)
        }
    
    def _build_validation_prompt(
        self,
        agent_name: str,
        output: Dict[str, Any],
        criteria: Dict[str, Any]
    ) -> str:
        """Build validation prompt"""
        
        # Define validation criteria per agent
        agent_criteria = {
            'CoordinatorAgent': [
                'Classification is one of: bug, feature, question, documentation, security',
                'Confidence score between 0 and 1',
                'Reasoning is clear and specific',
                'Missing info identified if needed'
            ],
            'DuplicateDetectorAgent': [
                'Similar issues list provided (or explicitly none)',
                'Similarity scores in valid range (0-1)',
                'Relationship clearly defined',
                'Recommendation is actionable'
            ],
            'SentimentAnalyzerAgent': [
                'Priority is P0, P1, P2, P3, or P4',
                'Justification provided',
                'Sentiment score in range (-2 to +2)',
                'Impact assessment present'
            ],
            'DocumentationAgent': [
                'Verdict is valid option (IN_SCOPE/OUT_OF_SCOPE/etc)',
                'Documentation links have valid URLs',
                'Relevant to the issue',
                'Justification provided'
            ]
        }
        
        criteria_list = agent_criteria.get(agent_name, ['Output is reasonable'])
        
        prompt = f"""Evaluate the output from {agent_name}:

Agent Output:
{json.dumps(output, indent=2)}

Validation Criteria:
"""
        for i, criterion in enumerate(criteria_list, 1):
            prompt += f"{i}. {criterion}\n"
        
        prompt += """
Evaluate if the output meets ALL criteria.

Return JSON:
{
  "valid": true/false,
  "confidence": 0.0-1.0,
  "issues": ["list of problems found"],
  "recommendation": "approve|retry|escalate"
}

approve = output is good
retry = output needs improvement (agent should retry)
escalate = critical issue, needs human review"""
        
        return prompt
    
    def validate_agent_output(
        self,
        agent_name: str,
        agent_output: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Convenience method to validate an agent's output
        
        Args:
            agent_name: Name of the agent
            agent_output: Agent's output dictionary
            
        Returns:
            Validation result
        """
        context = {
            'agent_name': agent_name,
            'agent_output': agent_output,
            'validation_criteria': {}
        }
        
        return self.execute(context)
