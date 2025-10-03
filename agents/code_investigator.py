"""
Code Investigator Agent - Technical analysis
"""

import json
from typing import Dict, Any
from agents.base import BaseAgent
from agents.json_utils import parse_llm_json


class CodeInvestigatorAgent(BaseAgent):
    """
    Code investigator for technical analysis
    
    Analyzes codebase and proposes solutions (for P0/P1 issues)
    """
    
    def _process(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Investigate code and propose solutions
        
        Args:
            context: Contains 'issue', 'classification', 'priority'
            
        Returns:
            Technical analysis result
        """
        issue = context.get('issue')
        classification = context.get('classification', 'question')
        priority = context.get('priority', 'P3')
        
        if not issue:
            raise ValueError("Issue not provided in context")
        
        self.logger.info(f"Investigating {priority} {classification} issue")
        
        # Build investigation prompt
        prompt = self._build_prompt(issue, classification, context)
        
        system_prompt = """You write GitHub comments as a developer.

First: Write your natural paragraph response (with @mentions)
Then: Return JSON with the technical data

Your paragraph should sound human - varied, conversational, direct."""
        
        # TWO-CALL APPROACH: 
        # Call 1: Generate natural text (no JSON requirement)
        # Call 2: Extract technical data from the text
        
        natural_prompt = prompt.split("Then JSON")[0] if "Then JSON" in prompt else prompt
        natural_prompt += "\n\nWrite your full natural response now. Just the paragraph(s). No JSON."
        
        natural_system = """You write GitHub comments. Write ONLY the natural paragraph response.
Start with @mention. Be conversational. NO JSON. NO summaries. Just write the comment."""
        
        # Call 1: Generate natural response
        response1 = self.bedrock.invoke(
            prompt=natural_prompt,
            system_prompt=natural_system,
            max_tokens=800,
            temperature=0.3  # Add variety
        )
        
        natural_response = response1['text'].strip()
        self.logger.info(f"Generated natural response ({len(natural_response)} chars)")
        
        # Call 2: Extract technical fields for logging
        extract_prompt = f"""Extract technical fields from this response:

{natural_response}

Return JSON:
{{
  "root_cause": "brief summary",
  "complexity": "S|M|L"
}}"""
        
        response2 = self.bedrock.invoke(
            prompt=extract_prompt,
            system_prompt="Extract technical data. Return JSON only.",
            max_tokens=200,
            temperature=0.0
        )
        
        result = parse_llm_json(response2['text'], {
            'root_cause': 'See natural response',
            'complexity': 'M'
        })
        
        # Call 3: Capture reasoning trace (thinking steps)
        reasoning_prompt = f"""You analyzed this issue and provided this response:

ISSUE: {issue.title}
BODY: {issue.body[:800] if issue.body else ''}

YOUR RESPONSE: {natural_response}

Now explain YOUR THINKING PROCESS step-by-step. How did you arrive at this analysis?

Consider:
1. What patterns did you identify in the issue description?
2. What code examples did you analyze from the issue?
3. What hypotheses did you form about the root cause?
4. How did you validate your hypothesis?
5. What specific code paths or files did you reason about?
6. What external knowledge did you apply (CloudFormation, SAM CLI architecture)?
7. What specific fixes did you propose?

Write your reasoning as a numbered list showing your logical flow.
Be specific about what evidence from the issue led to each conclusion.

Example format:
1. Observed: Function1 works, Function2 fails (from reproduction example)
2. Hypothesis: Difference is presence of local Environment.Variables
3. Deduction: Globals merge logic treats conditionals incorrectly
4. Evidence: Function2 has own env vars, triggering merge path
5. Root cause: SAM translator doesn't preserve !If during merge
6. Solution: Fix the merge logic in samtranslator package"""
        
        response3 = self.bedrock.invoke(
            prompt=reasoning_prompt,
            system_prompt="Explain your reasoning process step-by-step. Be specific and detailed.",
            max_tokens=600,
            temperature=0.0
        )
        
        reasoning_trace = response3['text'].strip()
        self.logger.info(f"Captured reasoning trace ({len(reasoning_trace)} chars)")
        
        # Use natural response as the proposed_solution
        result['proposed_solution'] = natural_response
        result['reasoning_trace'] = reasoning_trace
        
        total_cost = response1.get('cost', 0.0) + response2.get('cost', 0.0) + response3.get('cost', 0.0)
        
        return {
            'root_cause': result.get('root_cause'),
            'affected_files': result.get('affected_files', []),
            'proposed_solution': result.get('proposed_solution'),
            'complexity': result.get('complexity'),
            'estimated_hours': result.get('estimated_hours', 0),
            'breaking_change': result.get('breaking_change', False),
            'good_first_issue': result.get('good_first_issue', False),
            'implementation_plan': result.get('implementation_plan', []),
            'questions_for_author': result.get('questions_for_author', []),
            'existing_alternatives': result.get('existing_alternatives', []),
            'reasoning_trace': reasoning_trace,
            'cost': total_cost,
            'tokens': {
                'input': response1.get('input_tokens', 0) + response2.get('input_tokens', 0) + response3.get('input_tokens', 0),
                'output': response1.get('output_tokens', 0) + response2.get('output_tokens', 0) + response3.get('output_tokens', 0)
            }
        }
    
    def _build_prompt(self, issue, classification: str, context: Dict) -> str:
        """Build prompt for natural conversation"""
        
        # Get participant info from context
        issue_author = context.get('issue_author', issue.author)
        participants = context.get('participants', [])
        
        # Build @mention for author
        author_mention = f"@{issue_author}"
        
        if classification == 'bug':
            # First, check if bug has reproduction info
            has_reproduction = self._check_reproduction_info(issue)
            
            if not has_reproduction:
                prompt = f"""Request reproduction for bug from {author_mention}. Write naturally.

Bug: {issue.title}
{issue.body[:400] if issue.body else ''}

Few-shot examples (vary your style):

Example 1 (direct/technical):
"Hey {author_mention}, I'm trying to set this up but I'm missing the CDK code. Can you share how you're defining both Lambda functions with the same ID? Want to see the construct definitions and the synthesized CloudFormation template. What command are you running when this breaks? And what's the actual behavior - wrong function invoked or error?"

Example 2 (friendly/thorough):
"Hey {author_mention}, interesting bug. To reproduce I'll need your CDK code - specifically the parts that create the duplicate IDs. Also the cdk.out template would help. What happens exactly when you hit the API - does SAM invoke the wrong function silently or throw an error? Versions?"

Example 3 (skeptical/questioning):
"Hey {author_mention}, trying to understand the setup. You've got two functions both with 'Lambda' as the ID? How's that even possible in CDK - doesn't it prevent duplicate construct IDs? Need to see your code to understand what's happening. Also the command and error output."

Example 4 (brief/focused):
"Hey {author_mention}, need your CDK code to reproduce. Also the command you're running and error message. Versions help too."

Example 5 (analytical):
"Hey {author_mention}, this sounds like a metadata extraction issue. Can you show me the CDK construct tree and the resulting CloudFormation template? Want to trace how get_resource_id is picking the wrong one. Command + error output + versions please."

Write YOUR request. Vary the style. Start with "Hey {author_mention},". Be natural and specific.

First write your paragraph, then JSON:
{{
  "root_cause": "Cannot determine - need reproduction",
  "proposed_solution": "your paragraph",
  "complexity": "M"
}}"""
            else:
                # For bugs with reproduction, pass MORE of the body (templates can be 5000+ chars)
                body_preview = issue.body[:5000] if issue.body else ''
                
                prompt = f"""Analyze this bug from {author_mention} (has complete reproduction info).

Bug: {issue.title}

Full Issue Body (READ CAREFULLY - includes template.yaml and code):
{body_preview}

CRITICAL ANALYSIS INSTRUCTIONS:
1. READ the ENTIRE issue body above carefully
2. CHECK if template.yaml or configuration is already provided
3. CHECK if error messages are already shown
4. CHECK if version info is already provided
5. EXAMINE any code snippets or configurations shared
6. LOOK for existing CORS, BinaryMediaTypes, or other relevant configs

BEFORE suggesting to add configuration:
- Search the template for existing configuration
- Look for Globals section, API properties, binary media types
- Check if CORS is already configured
- Verify if the issue is with EXISTING config, not missing config

ONLY ask for information that is genuinely not in the issue above.

Analyze the root cause based on what's PROVIDED. Point to likely code areas. Focus on the ACTUAL FIX needed, not workarounds.

Write naturally to {author_mention}.

Then JSON:
{{
  "root_cause": "technical analysis based on provided template/code",
  "affected_files": [{{"path": "file.py"}}],
  "proposed_solution": "your analysis",
  "complexity": "M",
  "reproduction_available": true
}}"""
        else:
            # Feature request
            prompt = f"""Respond to this feature request naturally.

Feature: {issue.title}
{issue.body[:1000] if issue.body else ''}

Write 2-3 paragraphs being skeptical. Question the use case. Point out alternatives.

Example:
"I'm confused why you need this. Local dev means you control everything - why not just use names? The only reason I can think of is testing code with hardcoded ARNs, but that seems like the wrong solution. Can you explain your actual setup?"

Write YOUR response.

Then JSON:
{{
  "root_cause": "what they want",
  "proposed_solution": "your response",
  "complexity": "S"
}}"""
        
        return prompt
    
    def _check_reproduction_info(self, issue) -> bool:
        """
        Strict check: bug needs COMPLETE reproduction info
        
        Required:
        - Error messages OR detailed code/config
        - Version info OR substantial template/code
        - Either numbered steps OR complete template/configuration
        """
        body = issue.body or ''
        body_lower = body.lower()
        
        # Check for error messages or detailed output
        has_code_blocks = body.count('```') >= 1
        has_error_message = ('error' in body_lower or 'exception' in body_lower or 'traceback' in body_lower)
        has_detailed_output = has_code_blocks and len(body) > 500
        
        has_output_details = has_error_message or has_detailed_output
        
        # Check for version info
        has_version = 'sam cli' in body_lower and 'version' in body_lower
        
        # Check for reproduction STEPS (numbered steps OR substantial template/config)
        has_numbered_steps = (('1.' in body and '2.' in body) or 
                             ('step 1' in body_lower and 'step 2' in body_lower))
        
        # Alternative: Substantial template or configuration code (indicates complete setup)
        has_template_yaml = 'template.yaml' in body_lower or 'awstemplateformatversion' in body_lower
        has_substantial_code = has_code_blocks and len(body) > 1000  # Very detailed code provided
        
        has_reproduction = has_numbered_steps or (has_template_yaml and has_substantial_code)
        
        # Need either: (error + steps) OR (error + template + version)
        basic_requirement = has_output_details and (has_reproduction or has_version)
        
        return basic_requirement
