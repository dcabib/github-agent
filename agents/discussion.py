"""
Discussion Consolidation Agent - Summarizes issue conversation
"""

import re
import requests
from typing import Dict, Any, List
from agents.base import BaseAgent
from agents.json_utils import parse_llm_json


class DiscussionConsolidationAgent(BaseAgent):
    """
    Discussion consolidation for understanding conversation context
    
    Fetches and analyzes all comments to understand:
    - What's been discussed
    - What questions were asked/answered
    - If PRs exist
    - Current conversation state
    """
    
    def __init__(self, bedrock_client, config: Dict[str, Any], github_client):
        """
        Initialize discussion consolidation agent
        
        Args:
            bedrock_client: Bedrock client
            config: Agent config
            github_client: GitHub client for fetching comments
        """
        super().__init__(bedrock_client, config)
        self.github = github_client
    
    def _process(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Consolidate discussion from issue comments
        
        Args:
            context: Contains 'issue' with Issue model
            
        Returns:
            Discussion summary
        """
        issue = context.get('issue')
        if not issue:
            raise ValueError("Issue not provided in context")
        
        # Fetch comments from GitHub
        self.logger.info(f"Fetching comments for issue #{issue.number}")
        try:
            comments = self._fetch_comments(issue.number)
            self.logger.info(f"Found {len(comments)} comments")
        except Exception as e:
            self.logger.warning(f"Failed to fetch comments: {e}")
            comments = []
        
        # Check for linked PRs
        linked_prs = self._detect_linked_prs(issue, comments)
        if linked_prs:
            self.logger.info(f"Detected {len(linked_prs)} linked PRs: {', '.join(linked_prs)}")
        
        # If no comments, return early
        if not comments and not linked_prs:
            return {
                'has_discussion': False,
                'comment_count': 0,
                'participants': [],
                'summary': None,
                'linked_prs': [],
                'state': 'fresh',
                'cost': 0.0
            }
        
        # Summarize discussion with LLM
        self.logger.info("Analyzing discussion with LLM")
        summary = self._summarize_discussion(issue, comments, linked_prs)
        
        return {
            'has_discussion': True,
            'comment_count': len(comments),
            'participants': list(set([c['author'] for c in comments])),
            'summary': summary.get('summary'),
            'key_points': summary.get('key_points', []),
            'questions_asked': summary.get('questions_asked', []),
            'questions_answered': summary.get('questions_answered', []),
            'linked_prs': linked_prs,
            'state': summary.get('state', 'under_discussion'),
            'cost': summary.get('cost', 0.0)
        }
    
    def _fetch_comments(self, issue_number: int) -> List[Dict]:
        """
        Fetch comments from GitHub API
        
        Args:
            issue_number: Issue number
            
        Returns:
            List of comment dicts with author, body, created_at
        """
        try:
            # Use GitHub REST API
            url = f"{self.github.base_url}/repos/{self.github.owner}/{self.github.repo_name}/issues/{issue_number}/comments"
            response = requests.get(url, headers=self.github.headers)
            response.raise_for_status()
            
            comments_data = response.json()
            
            comments = []
            for comment in comments_data:
                comments.append({
                    'author': comment['user']['login'],
                    'body': comment['body'],
                    'created_at': comment['created_at'],
                    'id': comment['id']
                })
            
            return comments
            
        except Exception as e:
            self.logger.error(f"Error fetching comments: {e}")
            return []
    
    def _detect_linked_prs(self, issue, comments: List[Dict]) -> List[str]:
        """
        Detect linked pull requests from issue body and comments
        
        Args:
            issue: Issue model
            comments: List of comments
            
        Returns:
            List of PR numbers (e.g., ['#8295'])
        """
        import re
        
        prs = set()
        
        # Check issue body
        if issue.body:
            pr_matches = re.findall(r'#(\d+)', issue.body)
            prs.update([f"#{pr}" for pr in pr_matches])
        
        # Check comments
        for comment in comments:
            pr_matches = re.findall(r'#(\d+)', comment['body'])
            prs.update([f"#{pr}" for pr in pr_matches])
        
        return list(prs)
    
    def _summarize_discussion(self, issue, comments: List[Dict], linked_prs: List[str]) -> Dict[str, Any]:
        """
        Use LLM to summarize discussion
        
        Args:
            issue: Issue model
            comments: List of comments
            linked_prs: List of linked PR numbers
            
        Returns:
            Summary dict
        """
        # Build discussion text
        discussion_text = f"Issue: {issue.title}\n\n"
        for comment in comments[:5]:  # Last 5 comments
            discussion_text += f"{comment['author']}: {comment['body'][:300]}\n\n"
        
        if linked_prs:
            discussion_text += f"\nLinked PRs: {', '.join(linked_prs)}\n"
        
        prompt = f"""Summarize this GitHub issue discussion. Be concise like you're briefing the team.

{discussion_text}

What's the current state?
- fresh: Just opened, no discussion yet
- questioning: Maintainers asking for clarification
- clarified: User answered questions
- pr_submitted: Code is ready for review
- under_review: PR being reviewed
- resolved: Issue closed with solution

Return JSON:
{{
  "summary": "Brief summary of what's been discussed",
  "key_points": ["Maintainer questioned use case", "User clarified need", "PR submitted"],
  "questions_asked": ["What's the use case?"],
  "questions_answered": ["Testing external system with ARNs"],
  "state": "pr_submitted",
  "next_action": "Review PR #8295"
}}"""
        
        response = self.bedrock.invoke(prompt, max_tokens=500, temperature=0.0)
        
        fallback = {
            'summary': 'Discussion in progress',
            'key_points': [],
            'state': 'under_discussion'
        }
        
        result = parse_llm_json(response['text'], fallback)
        result['cost'] = response.get('cost', 0.0)
        
        return result
