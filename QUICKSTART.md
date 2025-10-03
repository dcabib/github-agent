# Quick Start Guide

## 🚀 Get Started in 5 Minutes

### 1. Setup AWS
```bash
aws configure --profile default
```

### 2. Setup GitHub Token
```bash
cp .env.example .env
```

Edit `.env`:
```bash
GITHUB_TOKEN=ghp_your_token_here
GITHUB_REPO=aws/aws-sam-cli
```

### 3. Install
```bash
pip install -r requirements.txt
```

### 4. Test
```bash
python main.py --test
```

### 5. Run
```bash
python main.py --url "https://github.com/aws/aws-sam-cli/issues/8289"
```

## What Happens

**INPUT:** `https://github.com/aws/aws-sam-cli/issues/8289`

**PROCESSING:**
1. Fetches issue from GitHub
2. Classifies as bug/feature/question (AI)
3. Searches for duplicates (FAISS)
4. Generates analysis

**OUTPUT:** Comment posted to the same GitHub issue:

```markdown
## 🤖 AI Issue Analysis

### Classification
**Type:** Bug
**Confidence:** 0.95
**Priority:** P3

### 🔗 Related Issues
- #8145 - Similar issue (85% match)

### 🏷️ Labels Added
- `type:bug`
- `status:triaged`

---
*Processing time: 12s | Cost: $0.15*
```

## Current Status

✅ **Working:** Classification + Duplicate Detection  
🚧 **Todo:** Priority assignment, Documentation search, Code analysis

See `PROJECT_STATUS.md` for complete status.
