"""
GitHub API client using direct REST API calls
"""

from typing import Optional, List
import requests
from loguru import logger
from config.settings import settings
from models.issue import Issue
from datetime import datetime


class GitHubClient:
    """GitHub API client using REST API"""
    
    def __init__(self):
        """Initialize GitHub client"""
        self.logger = logger.bind(client="GitHubClient")
        self.repo = settings.github_repo
        self.owner, self.repo_name = self.repo.split('/')
        self.base_url = "https://api.github.com"
        
        # Get token from environment or use empty for public repos
        self.token = settings.github_token
        self.headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28"
        }
        if self.token:
            self.headers["Authorization"] = f"Bearer {self.token}"
        
        self.logger.info(f"Initialized GitHub client for repo: {settings.github_repo}")
        self.logger.info(f"Authentication: {'✅ Token' if self.token else '❌ No token (public access only)'}")
    
    def get_issue(self, issue_number: int) -> Issue:
        """
        Fetch issue details from GitHub REST API
        
        Args:
            issue_number: Issue number
            
        Returns:
            Issue model
        """
        try:
            self.logger.info(f"Fetching issue #{issue_number} from GitHub API")
            
            url = f"{self.base_url}/repos/{self.owner}/{self.repo_name}/issues/{issue_number}"
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            
            data = response.json()
            
            issue = Issue(
                number=data['number'],
                title=data['title'],
                body=data.get('body', ''),
                author=data['user']['login'],
                labels=[label['name'] for label in data.get('labels', [])],
                state=data['state'],
                created_at=datetime.fromisoformat(data['created_at'].replace('Z', '+00:00')),
                updated_at=datetime.fromisoformat(data['updated_at'].replace('Z', '+00:00')),
                assignees=[assignee['login'] for assignee in data.get('assignees', [])],
                url=data['html_url']
            )
            
            self.logger.success(f"Fetched issue #{issue_number}: {issue.title}")
            return issue
            
        except requests.exceptions.HTTPError as e:
            self.logger.error(f"HTTP error: {e.response.status_code} - {e.response.text}")
            raise
        except Exception as e:
            self.logger.exception(f"Error fetching issue: {e}")
            raise
    
    def post_comment(self, issue_number: int, comment: str) -> str:
        """
        Post comment to GitHub issue via REST API
        
        Args:
            issue_number: Issue number
            comment: Comment text (markdown)
            
        Returns:
            Comment URL
        """
        try:
            if not self.token:
                self.logger.warning("No GitHub token - cannot post comments")
                self.logger.info(f"Would have posted comment (length: {len(comment)} chars)")
                return f"https://github.com/{self.owner}/{self.repo_name}/issues/{issue_number}#no-token"
            
            self.logger.info(f"Posting comment to issue #{issue_number}")
            
            url = f"{self.base_url}/repos/{self.owner}/{self.repo_name}/issues/{issue_number}/comments"
            response = requests.post(url, headers=self.headers, json={"body": comment})
            response.raise_for_status()
            
            data = response.json()
            comment_url = data['html_url']
            
            self.logger.success(f"Posted comment: {comment_url}")
            return comment_url
            
        except requests.exceptions.HTTPError as e:
            self.logger.error(f"HTTP error: {e.response.status_code} - {e.response.text}")
            raise
        except Exception as e:
            self.logger.exception(f"Error posting comment: {e}")
            raise
    
    def add_labels(self, issue_number: int, labels: List[str]) -> None:
        """
        Add labels to GitHub issue via REST API
        
        Args:
            issue_number: Issue number
            labels: List of label names to add
        """
        try:
            if not self.token:
                self.logger.warning("No GitHub token - cannot add labels")
                self.logger.info(f"Would have added labels: {labels}")
                return
            
            self.logger.info(f"Adding labels to issue #{issue_number}: {labels}")
            
            url = f"{self.base_url}/repos/{self.owner}/{self.repo_name}/issues/{issue_number}/labels"
            response = requests.post(url, headers=self.headers, json={"labels": labels})
            response.raise_for_status()
            
            self.logger.success(f"Added labels: {labels}")
            
        except requests.exceptions.HTTPError as e:
            self.logger.error(f"HTTP error: {e.response.status_code} - {e.response.text}")
            if e.response.status_code == 422:
                self.logger.error("Labels may not exist in repository - create them first")
            raise
        except Exception as e:
            self.logger.exception(f"Error adding labels: {e}")
            raise
    
    def search_issues(
        self,
        query: str,
        state: str = "all",
        limit: int = 10
    ) -> List[Issue]:
        """
        Search issues in repository using MCP
        
        Note: This method requires Cline to call use_mcp_tool:
        - Server: github.com/github/github-mcp-server
        - Tool: search_issues
        - Args: {query, owner, repo}
        
        Args:
            query: Search query
            state: Issue state filter (all/open/closed)
            limit: Maximum results
            
        Returns:
            List of Issue models
            
        Raises:
            NotImplementedError: MCP integration must be handled by Cline
        """
        self.logger.info(f"Searching issues: {query}")
        
        search_query = f"repo:{self.owner}/{self.repo_name} {query}"
        if state != "all":
            search_query += f" state:{state}"
        
        raise NotImplementedError(
            "MCP tool call required. Cline should use: "
            "use_mcp_tool(server_name='github.com/github/github-mcp-server', "
            f"tool_name='search_issues', arguments={{query: '{search_query}'}})"
        )
