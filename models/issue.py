"""
Issue data models
"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class Issue(BaseModel):
    """GitHub Issue data model"""
    
    number: int = Field(description="Issue number")
    title: str = Field(description="Issue title")
    body: Optional[str] = Field(default=None, description="Issue body/description")
    author: str = Field(description="Issue author username")
    labels: List[str] = Field(default_factory=list, description="Issue labels")
    state: str = Field(default="open", description="Issue state (open/closed)")
    created_at: datetime = Field(description="Issue creation timestamp")
    updated_at: datetime = Field(description="Last update timestamp")
    assignees: List[str] = Field(default_factory=list, description="Assigned users")
    url: str = Field(description="Issue URL")
    
    class Config:
        json_schema_extra = {
            "example": {
                "number": 8289,
                "title": "sam deploy fails with invalid stack name",
                "body": "When I run sam deploy...",
                "author": "user123",
                "labels": ["bug", "deployment"],
                "state": "open",
                "created_at": "2025-01-10T10:00:00Z",
                "updated_at": "2025-01-10T10:00:00Z",
                "assignees": [],
                "url": "https://github.com/aws/aws-sam-cli/issues/8289"
            }
        }
