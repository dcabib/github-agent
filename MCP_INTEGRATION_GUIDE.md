# MCP Integration Guide for GitHub Agent

## Overview

This Multi-Agent GitHub Issue Management System is designed to work with **Cline's MCP (Model Context Protocol) integration**. All GitHub operations are performed through MCP tools rather than direct API calls or CLI commands.

## Architecture

```
User Request → Cline (AI Assistant) → MCP GitHub Server → GitHub API
                ↓
         Agent Pipeline Processing
                ↓
         Generate Analysis Comment
                ↓
         Post via MCP Tool
```

## Why MCP Instead of Direct Implementation?

1. **Security**: No need to store GitHub tokens in code or environment variables
2. **Simplicity**: Cline handles authentication and API calls
3. **Flexibility**: Easy to extend with other MCP servers
4. **Reliability**: Built-in error handling and retry logic

## How It Works

### Step 1: Fetch Issue Data

When processing an issue, Cline makes this MCP tool call:

```python
use_mcp_tool(
    server_name='github.com/github/github-mcp-server',
    tool_name='get_issue',
    arguments={
        'owner': 'aws',
        'repo': 'aws-sam-cli',
        'issue_number': 8289
    }
)
```

**Response**: JSON with issue data (title, body, labels, etc.)

### Step 2: Process Through Agents

The agent orchestrator runs 6 AI agents:
1. **CoordinatorAgent**: Classifies issue type
2. **DuplicateDetector**: Finds similar issues  
3. **SentimentAnalyzer**: Determines priority
4. **DocumentationAgent**: Searches docs
5. **CodeInvestigator**: Technical analysis
6. **LLMJudge**: Quality validation

### Step 3: Post Analysis Comment

Cline posts the generated comment:

```python
use_mcp_tool(
    server_name='github.com/github/github-mcp-server',
    tool_name='add_issue_comment',
    arguments={
        'owner': 'aws',
        'repo': 'aws-sam-cli',
        'issue_number': 8289,
        'body': '... generated markdown comment ...'
    }
)
```

### Step 4: Add Labels (Optional)

```python
use_mcp_tool(
    server_name='github.com/github/github-mcp-server',
    tool_name='update_issue',
    arguments={
        'owner': 'aws',
        'repo': 'aws-sam-cli',
        'issue_number': 8289,
        'labels': ['type:question', 'priority:p3', 'status:triaged']
    }
)
```

**Note**: Labels must already exist in the repository.

## MCP Server Configuration

The system requires the GitHub MCP server configured in Cline's settings:

```json
{
  "mcpServers": {
    "github.com/github/github-mcp-server": {
      "command": "docker",
      "args": [
        "run", "-i", "--rm",
        "-e", "GITHUB_PERSONAL_ACCESS_TOKEN",
        "ghcr.io/github/github-mcp-server"
      ],
      "env": {
        "GITHUB_PERSONAL_ACCESS_TOKEN": "your_token_here"
      }
    }
  }
}
```

## Usage Flow

### For Cline (AI Assistant):

1. User provides issue URL
2. Extract issue number
3. Call `get_issue` MCP tool
4. Convert response to Issue model
5. Process through agent orchestrator
6. Call `add_issue_comment` MCP tool with generated comment
7. Call `update_issue` MCP tool to add labels
8. Report results to user

### Example Cline Workflow:

```python
# 1. Get issue
issue_data = use_mcp_tool('github.com/github/github-mcp-server', 'get_issue', {...})

# 2. Create Issue model
from models.issue import Issue
issue = Issue(
    number=issue_data['number'],
    title=issue_data['title'],
    body=issue_data['body'],
    ...
)

# 3. Process through agents
from orchestrator.agent_orchestrator import AgentOrchestrator
orchestrator = AgentOrchestrator()
result = orchestrator.process_issue(issue)

# 4. Post comment
use_mcp_tool('github.com/github/github-mcp-server', 'add_issue_comment', {
    'owner': 'aws',
    'repo': 'aws-sam-cli', 
    'issue_number': 8289,
    'body': result.comment
})

# 5. Add labels
use_mcp_tool('github.com/github/github-mcp-server', 'update_issue', {
    'owner': 'aws',
    'repo': 'aws-sam-cli',
    'issue_number': 8289,
    'labels': result.labels_to_add
})
```

## Error Handling

### Label Not Found Error

```
Error: 'type:question' not found
```

**Solution**: Create the label first in the repository settings, or skip label addition.

### Authentication Error

```
Error: 401 Bad credentials
```

**Solution**: 
1. Generate token: `gh auth token`
2. Update MCP server configuration with valid token
3. Restart Cline/VSCode

## Benefits

- ✅ No CLI dependencies (gh, git commands)
- ✅ No GitHub token in code
- ✅ Cline handles all API interactions
- ✅ Built-in rate limiting and retries
- ✅ Secure token management
- ✅ Easy to extend with more MCP servers

## Supported MCP Tools

### github.com/github/github-mcp-server

- `get_issue` - Fetch issue details
- `list_issues` - List repository issues
- `search_issues` - Search across GitHub
- `add_issue_comment` - Post comment to issue
- `update_issue` - Update issue (labels, state, etc.)
- `get_pull_request` - Fetch PR details
- And 100+ more tools...

### Other Available MCP Servers

- **AWS Documentation** - Search AWS docs
- **Time Server** - Get current time, convert timezones
- **Strands Agents** - Additional agent capabilities

## Future Enhancements

1. **Batch Processing**: Process multiple issues at once
2. **Workflow Automation**: Trigger on new issues via webhooks
3. **Custom Rules**: User-defined triage rules
4. **Metrics Dashboard**: Track agent performance
5. **Multi-repo Support**: Handle multiple repositories

## Troubleshooting

### Issue: "MCP tool call required"

This means the code reached a point where it needs Cline to make an MCP call. The system is designed to work within Cline's environment.

### Issue: Labels not added

Check if labels exist in the repository. Create them via GitHub Settings → Labels.

### Issue: Rate limiting

The system includes exponential backoff retry logic. If you hit rate limits frequently, consider:
- Reducing batch sizes
- Adding delays between operations
- Using a higher rate limit token

## Summary

This system is a **Cline-integrated solution** that leverages MCP tools for all GitHub operations. It does not use gh CLI, direct API calls, or require GitHub tokens in code. All interactions are mediated through Cline's MCP tool integration.
