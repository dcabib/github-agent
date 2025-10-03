"""
Configuration settings for the Multi-Agent System
"""

import os
from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings"""
    
    # AWS Configuration (uses AWS profile/credential chain)
    aws_region: str = Field(default="us-east-1", env="AWS_REGION")
    aws_profile: Optional[str] = Field(default=None, env="AWS_PROFILE")
    bedrock_model_id: str = Field(
        default="global.anthropic.claude-sonnet-4-5-20250929-v1:0",
        env="BEDROCK_MODEL_ID"
    )
    
    # GitHub Configuration (uses MCP GitHub tool - no token needed)
    github_repo: str = Field(default="aws/aws-sam-cli", env="GITHUB_REPO")
    github_token: Optional[str] = Field(default=None, env="GITHUB_TOKEN")  # Optional, for fallback
    
    # Application Configuration
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    cache_ttl_seconds: int = Field(default=3600, env="CACHE_TTL_SECONDS")
    max_retries: int = Field(default=3, env="MAX_RETRIES")
    cost_limit_usd: float = Field(default=100.0, env="COST_LIMIT_USD")
    
    # Agent Configuration
    duplicate_threshold: float = Field(default=0.70, env="DUPLICATE_THRESHOLD")
    max_similar_issues: int = Field(default=5, env="MAX_SIMILAR_ISSUES")
    stale_days: int = Field(default=30, env="STALE_DAYS")
    auto_close_days: int = Field(default=90, env="AUTO_CLOSE_DAYS")
    
    class Config:
        env_file = ".env"
        case_sensitive = False


# Global settings instance
settings = Settings()
