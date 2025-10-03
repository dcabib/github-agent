"""
Response data models
"""

from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class AgentResult(BaseModel):
    """Result from an agent execution"""
    
    agent_name: str = Field(description="Name of the agent")
    success: bool = Field(description="Whether execution was successful")
    output: Dict[str, Any] = Field(description="Agent output data")
    cost: float = Field(default=0.0, description="Cost in USD")
    duration: float = Field(default=0.0, description="Duration in seconds")
    error: Optional[str] = Field(default=None, description="Error message if failed")


class AnalysisResult(BaseModel):
    """Complete analysis result for an issue"""
    
    issue_number: int = Field(description="Issue number")
    classification: str = Field(description="Issue type (bug/feature/question/etc)")
    priority: str = Field(description="Priority (P0-P4)")
    confidence: float = Field(description="Confidence score (0-1)")
    
    # Duplicate detection
    is_duplicate: bool = Field(default=False)
    similar_issues: List[Dict[str, Any]] = Field(default_factory=list)
    
    # Documentation
    scope_verdict: str = Field(description="IN_SCOPE/OUT_OF_SCOPE/etc")
    documentation_links: List[Dict[str, str]] = Field(default_factory=list)
    
    # Technical analysis
    root_cause: Optional[str] = Field(default=None)
    affected_files: List[Dict[str, str]] = Field(default_factory=list)
    proposed_solution: Optional[str] = Field(default=None)
    complexity: Optional[str] = Field(default=None)
    questions_for_author: List[str] = Field(default_factory=list)
    existing_alternatives: List[str] = Field(default_factory=list)
    reasoning_trace: Optional[str] = Field(default=None, description="Step-by-step reasoning process")
    
    # Labels to add
    labels_to_add: List[str] = Field(default_factory=list)
    
    # Participants & author
    participants: List[str] = Field(default_factory=list, description="Discussion participants")
    issue_author: Optional[str] = Field(default=None, description="Issue author username")
    
    # Generated comment
    comment: str = Field(description="Markdown comment to post")
    
    # Metadata
    cost: float = Field(description="Total cost in USD")
    duration: float = Field(description="Total duration in seconds")
    timestamp: str = Field(description="Analysis timestamp")


class CommentTemplate:
    """Template for generating GitHub comments that sound like a real developer"""
    
    @staticmethod
    def generate(result: AnalysisResult) -> str:
        """Generate comment that sounds like a developer review, not an AI"""
        
        comment = ""
        
        # Handle duplicates immediately
        if result.is_duplicate:
            # Add @mention for issue author if available
            if result.issue_author:
                comment += f"@{result.issue_author} "
            
            comment += "Looks like this might be a duplicate of:\n\n"
            for issue in result.similar_issues[:3]:
                # Extract repo info from issue or use default (aws-sam-cli for current index)
                repo_url = issue.get('repo_url', 'https://github.com/aws/aws-sam-cli')
                issue_url = f"{repo_url}/issues/{issue['issue_number']}"
                comment += f"- [#{issue['issue_number']}]({issue_url}) - {issue['title']}\n"
            comment += "\nCan you check if those cover your case? If not, explain what's different.\n\n"
            return comment
        
        # For features - just output what code investigator said (no template)
        if result.classification == 'feature':
            if result.proposed_solution:
                comment += result.proposed_solution
            else:
                comment += "Need more details about what you're trying to do."
            return comment
        
        # For bugs - just output natural analysis
        elif result.classification == 'bug':
            if result.proposed_solution:
                comment += result.proposed_solution
            else:
                comment += "Can't figure out what's causing this without more info. Need the full error trace."
            return comment
        
        # For questions
        elif result.classification == 'question':
            if result.proposed_solution:
                comment += result.proposed_solution
            else:
                comment += "What are you trying to do exactly? Need more context."
            return comment
        
        return comment
