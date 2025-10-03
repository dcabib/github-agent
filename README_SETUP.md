# Multi-Agent GitHub Issue Management System - Setup Guide

## Quick Start

### 1. Prerequisites
- Python 3.13+
- AWS Account with Bedrock access
- GitHub Personal Access Token
- Git

### 2. Installation

```bash
# Clone repository
git clone https://github.com/aws/github-agent.git
cd github-agent

# Create virtual environment
python3.13 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configuration

**AWS Credentials (via AWS CLI):**
```bash
# Configure AWS credentials using AWS CLI
aws configure --profile default

# Ensure IAM user/role has permissions:
# - bedrock:InvokeModel
# - bedrock:InvokeModelWithResponseStream
```

**GitHub Token:**
```bash
# Copy environment template
cp .env.example .env

# Edit .env and set GITHUB_TOKEN
```

1. Go to https://github.com/settings/tokens
2. Generate new token (classic)
3. Select scopes: `repo`, `read:org`
4. Add to `.env`:
   ```
   GITHUB_TOKEN=ghp_your_token_here
   GITHUB_REPO=aws/aws-sam-cli
   ```

**Note:** AWS credentials are managed via AWS CLI profile, not .env file

### 4. Test Configuration

```bash
python main.py --test
```

Expected output:
```
✅ AWS_REGION: Configured
✅ GITHUB_TOKEN: Configured
✅ All directories exist
✅ Configuration test completed
```

### 5. Usage

**Process single issue by URL:**
```bash
python main.py --url "https://github.com/aws/aws-sam-cli/issues/8289"
```

**Process by issue number:**
```bash
python main.py --issue-number 8289
```

**Batch processing:**
```bash
python main.py --batch --limit 10
```

## What Happens

**Input:** GitHub issue URL  
**Processing:** 8 AI agents analyze the issue  
**Output:** Comprehensive comment posted to the same GitHub issue

### Output Example

The system posts a comment like this to the issue:

```markdown
## 🤖 AI Issue Analysis

### Classification
**Type:** Bug
**Confidence:** 0.95
**Priority:** P1 - Critical

### Duplicate Detection
**Status:** No duplicates found
**Related Issues:**
- #8145 - Similar deployment issue (85% match)

### Documentation
**Scope:** IN_SCOPE
**Relevant Docs:**
- [SAM CLI Deployment Guide](...)

### Technical Analysis
**Root Cause:** Configuration parsing error
**Affected Files:**
- `samcli/commands/deploy/deploy_context.py`

**Proposed Solution:**
Add validation for CloudFormation stack names

**Complexity:** S (4-8 hours)

### Labels Added
- `type:bug`
- `priority:p1`
- `status:triaged`
```

## Project Structure

```
github-agent/
├── agents/              # 8 specialized agents
│   ├── base.py         # Base agent class
│   ├── coordinator.py
│   ├── duplicates.py
│   └── ...
├── clients/            # API clients
│   ├── bedrock_client.py
│   ├── github_client.py
│   └── vector_store.py
├── orchestrator/       # Agent orchestration
│   └── agent_orchestrator.py
├── models/             # Data models
│   ├── issue.py
│   └── response.py
├── config/             # Configuration
│   └── settings.py
├── data/               # Local data
│   ├── vector_store/
│   └── cache/
├── prompts/            # Agent prompts
├── logs/               # Log files
├── main.py             # Entry point
└── requirements.txt    # Dependencies
```

## Development Status

**✅ Completed:**
- Project structure
- Configuration management
- Data models
- Base agent class
- Bedrock client (boto3 wrapper)
- GitHub client

**🚧 In Progress:**
- Agent implementations
- Orchestrator
- AWS Strands SDK full integration
- FAISS vector store
- Testing

## Next Steps

1. Implement Coordinator agent
2. Implement Duplicate Detector with FAISS
3. Implement remaining 6 agents
4. Add comprehensive tests
5. Deploy to production

## Cost Estimate

- **Per issue:** $0.50-2.00
- **Monthly (100 issues):** ~$100-200
- **AWS Bedrock:** Pay-per-use
- **Storage:** Free (local)

## Support

For issues or questions, please refer to the complete documentation:
- `SOLUTION_ARCHITECTURE_AND_TECH_STACK.md` - Complete architecture
- `ARCHITECTURE.md` - System diagrams
- `MARKET_BENCHMARK.md` - Market analysis
