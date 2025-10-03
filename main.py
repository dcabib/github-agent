#!/usr/bin/env python3
"""
Multi-Agent GitHub Issue Management System
Entry point for processing GitHub issues via URL input
"""

import argparse
import sys
import re
from pathlib import Path
from loguru import logger
from dotenv import load_dotenv
import os

# Load environment variables
load_dotenv()

def extract_issue_number(url: str) -> int:
    """
    Extract issue number from GitHub URL
    
    Args:
        url: GitHub issue URL (e.g., https://github.com/aws/aws-sam-cli/issues/8289)
    
    Returns:
        Issue number as integer
    
    Raises:
        ValueError: If URL format is invalid
    """
    pattern = r'github\.com/[\w-]+/[\w-]+/issues/(\d+)'
    match = re.search(pattern, url)
    
    if not match:
        raise ValueError(f"Invalid GitHub issue URL: {url}")
    
    return int(match.group(1))


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description='Multi-Agent GitHub Issue Management System',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Analyze issue (dry-run, output to terminal only)
  python main.py --url "https://github.com/aws/aws-sam-cli/issues/8289"
  
  # Analyze and post to GitHub
  python main.py --url "https://github.com/aws/aws-sam-cli/issues/8289" --update
  
  # Process by issue number
  python main.py --issue-number 8289
  
  # Post to GitHub
  python main.py --issue-number 8289 --update
  
  # Test configuration
  python main.py --test

Note: By default, the system runs in dry-run mode and shows output in terminal.
      Use --update flag to actually post comments and labels to GitHub.
        """
    )
    
    parser.add_argument(
        '--url',
        help='GitHub issue URL to process',
        type=str
    )
    
    parser.add_argument(
        '--issue-number',
        help='Issue number to process',
        type=int
    )
    
    parser.add_argument(
        '--batch',
        help='Process multiple issues',
        action='store_true'
    )
    
    parser.add_argument(
        '--limit',
        help='Limit for batch processing',
        type=int,
        default=10
    )
    
    parser.add_argument(
        '--test',
        help='Test configuration',
        action='store_true'
    )
    
    parser.add_argument(
        '--update',
        help='Actually post comment and add labels to GitHub (default: dry-run to terminal)',
        action='store_true'
    )
    
    args = parser.parse_args()
    
    # Configure logging
    log_level = os.getenv('LOG_LEVEL', 'INFO')
    logger.remove()
    logger.add(
        sys.stderr,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> | <level>{message}</level>",
        level=log_level
    )
    logger.add(
        "logs/github-agent.log",
        rotation="100 MB",
        retention="30 days",
        compression="gz",
        level="DEBUG"
    )
    
    logger.info("🚀 Starting Multi-Agent GitHub Issue Management System")
    
    # Test mode
    if args.test:
        logger.info("Running in TEST mode")
        test_configuration()
        return 0
    
    # Determine issue number
    issue_number = None
    if args.url:
        try:
            issue_number = extract_issue_number(args.url)
            logger.info(f"Extracted issue number {issue_number} from URL: {args.url}")
        except ValueError as e:
            logger.error(str(e))
            return 1
    elif args.issue_number:
        issue_number = args.issue_number
        logger.info(f"Processing issue number: {issue_number}")
    elif args.batch:
        logger.info(f"Batch processing mode: {args.limit} issues")
        # TODO: Implement batch processing
        logger.warning("Batch processing not yet implemented")
        return 0
    else:
        logger.error("Please provide --url or --issue-number")
        parser.print_help()
        return 1
    
    try:
        from orchestrator.agent_orchestrator import AgentOrchestrator
        from clients.github_client import GitHubClient
        
        # Initialize components
        logger.info("Initializing components...")
        github_client = GitHubClient()
        orchestrator = AgentOrchestrator()
        
        # Fetch issue data (will raise NotImplementedError with MCP instructions)
        logger.info(f"Fetching issue #{issue_number} from GitHub...")
        try:
            issue = github_client.get_issue(issue_number)
        except NotImplementedError as e:
            logger.error(f"GitHub client requires MCP integration: {e}")
            logger.info("Please ensure MCP GitHub server is configured and authenticated")
            return 1
        
        logger.info(f"Issue: {issue.title}")
        
        # Process through agents
        logger.info("Processing through AI agents...")
        result = orchestrator.process_issue(issue)
        
        # Display results
        logger.success(f"✅ Issue analysis completed!")
        logger.info(f"💰 Cost: ${result.cost:.2f}")
        logger.info(f"⏱️  Time: {result.duration:.1f}s")
        
        # Check if we should update GitHub or just show output
        if args.update:
            logger.info("--update flag provided: Posting to GitHub...")
            
            # Post comment to GitHub
            try:
                comment_url = github_client.post_comment(issue_number, result.comment)
                logger.success(f"📝 Comment posted: {comment_url}")
            except Exception as e:
                logger.error(f"Failed to post comment: {e}")
                comment_url = None
            
            # Add labels
            if result.labels_to_add:
                try:
                    github_client.add_labels(issue_number, result.labels_to_add)
                    logger.success(f"🏷️  Labels added: {', '.join(result.labels_to_add)}")
                except Exception as e:
                    logger.error(f"Failed to add labels: {e}")
        else:
            logger.info("Dry-run mode (use --update to post to GitHub)")
            logger.info("=" * 80)
            logger.info("ANALYSIS RESULT:")
            logger.info("=" * 80)
            logger.info(f"\n{result.comment}\n")
            logger.info("=" * 80)
            logger.info(f"Labels to add: {', '.join(result.labels_to_add)}")
            logger.info("=" * 80)
            
            # Display reasoning trace if available
            if result.reasoning_trace:
                logger.info("")
                logger.info("=" * 80)
                logger.info("ANALYSIS LOGIC (How the agent arrived at this conclusion):")
                logger.info("=" * 80)
                logger.info(f"\n{result.reasoning_trace}\n")
                logger.info("=" * 80)
            
            logger.info("\nTo post this to GitHub, run:")
            logger.info(f"  python main.py --url \"{issue.url}\" --update")
        
        return 0
        
    except Exception as e:
        logger.exception(f"❌ Error processing issue: {e}")
        return 1


def test_configuration():
    """Test system configuration"""
    logger.info("Testing configuration...")
    
    # Check environment variables (GitHub uses MCP, no token needed)
    optional_vars = [
        'AWS_REGION',
        'AWS_PROFILE',
        'BEDROCK_MODEL_ID',
        'GITHUB_REPO'
    ]
    
    missing_vars = []
    
    # Check optional
    for var in optional_vars:
        value = os.getenv(var)
        if value:
            logger.success(f"✅ {var}: {value}")
        else:
            logger.info(f"ℹ️  {var}: Using default")
    
    # Check AWS credentials via profile
    try:
        import boto3
        session = boto3.Session(profile_name=os.getenv('AWS_PROFILE', 'default'))
        credentials = session.get_credentials()
        if credentials:
            logger.success(f"✅ AWS Credentials: Loaded from profile")
        else:
            logger.warning(f"❌ AWS Credentials: Not found")
            logger.info("Run: aws configure --profile default")
            missing_vars.append('AWS_CREDENTIALS')
    except Exception as e:
        logger.warning(f"❌ AWS Credentials: {e}")
        missing_vars.append('AWS_CREDENTIALS')
    
    if missing_vars:
        logger.error(f"Missing configuration: {', '.join(missing_vars)}")
        logger.info("Setup instructions:")
        logger.info("  1. Configure AWS: aws configure")
        logger.info("  2. Set GITHUB_TOKEN in .env")
        return False
    
    # Check directories
    directories = [
        'data/vector_store',
        'data/cache',
        'logs',
        'agents',
        'clients',
        'orchestrator'
    ]
    
    for directory in directories:
        path = Path(directory)
        if path.exists():
            logger.success(f"✅ Directory exists: {directory}")
        else:
            logger.warning(f"❌ Directory missing: {directory}")
    
    logger.success("✅ Configuration test completed")
    return True


if __name__ == '__main__':
    sys.exit(main())
