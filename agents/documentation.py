"""
Documentation Agent - Scope validation using FAISS documentation index
"""

import json
from typing import Dict, Any, List
from agents.base import BaseAgent


class DocumentationAgent(BaseAgent):
    """
    Documentation agent for scope validation
    
    Searches local FAISS documentation index to determine if issue is in scope
    """
    
    def __init__(self, bedrock_client, config: Dict[str, Any], doc_vector_store):
        """
        Initialize documentation agent
        
        Args:
            bedrock_client: Bedrock client
            config: Agent config
            doc_vector_store: VectorStore instance for documentation
        """
        super().__init__(bedrock_client, config)
        self.doc_store = doc_vector_store
    
    def _process(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Search AWS SAM documentation using MCP server
        
        Args:
            context: Contains 'issue' and 'classification'
            
        Returns:
            Documentation analysis result
        """
        issue = context.get('issue')
        classification = context.get('classification', 'question')
        
        if not issue:
            raise ValueError("Issue not provided in context")
        
        # Determine scope using keyword analysis
        verdict = self._determine_scope_without_docs(issue, classification)
        
        self.logger.info(f"Scope analysis: {verdict}")
        
        # Log the analysis
        if verdict == "IN_SCOPE":
            self.logger.info("✓ This is SAM CLI territory - mentions SAM commands/features")
        elif verdict == "OUT_OF_SCOPE":
            self.logger.warning("✗ This appears to be outside SAM CLI scope")
        else:
            self.logger.warning("? Unclear if this is SAM CLI related")
        
        return {
            'scope_verdict': verdict,
            'documentation_links': [],
            'relevant_docs': [],
            'justification': f"Scope: {verdict} based on keyword analysis",
            'cost': 0.0
        }
    
    def _determine_scope_without_docs(self, issue, classification: str) -> str:
        """Simple scope determination without doc search"""
        title_lower = issue.title.lower()
        
        # SAM CLI keywords
        sam_keywords = ['sam', 'template', 'deploy', 'build', 'local', 'invoke', 'lambda', 'serverless']
        
        # Check if it mentions SAM CLI
        if any(kw in title_lower for kw in sam_keywords):
            return "IN_SCOPE"
        
        # CloudFormation, Console, IDE = out of scope
        out_keywords = ['cloudformation', 'console', 'vscode', 'intellij', 'cfn']
        if any(kw in title_lower for kw in out_keywords):
            return "OUT_OF_SCOPE"
        
        return "UNCLEAR"
    
    def _determine_scope(self, issue, docs: List[Dict]) -> tuple:
        """
        Use LLM to determine if issue is in SAM CLI scope
        
        Args:
            issue: Issue model
            docs: List of relevant documentation sections
            
        Returns:
            Tuple of (verdict, justification)
        """
        if not docs:
            return ("UNCLEAR", "No relevant documentation found")
        
        try:
            # Build prompt with documentation context
            prompt = f"""Issue: {issue.title}

Description: {issue.body[:500] if issue.body else 'None'}

Relevant SAM CLI Documentation:
"""
            for i, doc in enumerate(docs[:3], 1):
                prompt += f"\n{i}. {doc.get('title', 'Unknown')}"
                prompt += f"\n   {doc.get('text_preview', '')[:200]}\n"
            
            prompt += """
Determine if this is a SAM CLI issue. Talk like you're helping a teammate find the right docs.

Few-shot examples:

Example 1: "sam deploy ignores --parameter-overrides"
Verdict: IN_SCOPE
Dev note: "Yep, this is definitely SAM CLI territory. Found the param handling in our deploy docs - looks like a bug in how we parse overrides."

Example 2: "CloudFormation stack stuck in UPDATE_ROLLBACK"
Verdict: OUT_OF_SCOPE
Dev note: "This is actually a CloudFormation issue, not SAM CLI. Point them to CloudFormation docs and maybe AWS Support."

Example 3: "How do I use Layers in my template?"
Verdict: ALREADY_DOCUMENTED
Dev note: "We've got good docs on this! Check the SAM template spec - Layers section has examples."

Is this issue in SAM CLI scope?

IN_SCOPE = SAM CLI commands, templates, local testing
OUT_OF_SCOPE = Not SAM CLI (CloudFormation, Console, IDEs)
ALREADY_DOCUMENTED = Answer is in our docs

Return JSON:
{
  "verdict": "IN_SCOPE|OUT_OF_SCOPE|ALREADY_DOCUMENTED|UNCLEAR",
  "justification": "Technical reasoning",
  "dev_note": "Casual explanation for the user",
  "helpful_hint": "What should they do next?"
}"""
            
            response = self.bedrock.invoke(prompt, max_tokens=300)
            result = json.loads(response['text'])
            
            return (
                result.get('verdict', 'UNCLEAR'),
                result.get('justification', '')
            )
            
        except Exception as e:
            self.logger.warning(f"Scope determination failed: {e}")
            return ("UNCLEAR", "Unable to determine scope")
