# Multi-Agent Architecture - AWS SAM CLI

Architecture running **locally** with **AWS Bedrock** and **Python**.

---

## 1. Proposal Analysis

### Original Proposal

| # | Agent | Evaluation |
|---|--------|-----------|
| 1 | Coordinator/Supervisor | ✅ **ESSENTIAL** |
| 2 | Documentation Analysis (RAG) | ✅ **CRITICAL** |
| 3 | Reproduction | ⚠️ **OPTIONAL** - doesn't apply to features |
| 4 | Code Investigation | ✅ **HIGH PRIORITY** |
| 5 | Summarizer | ❌ **REMOVE** - integrate into Coordinator |

### Missing Agents Identified

| # | Agent | Priority | Justification |
|---|--------|------------|---------------|
| 6 | **Duplicate Detector** | 🔴 CRITICAL | 30-40% of issues are duplicates |
| 7 | **Sentiment Analysis** | 🔴 CRITICAL | Correct prioritization |
| 8 | **Lifecycle Management** | 🟡 HIGH | Prevents abandoned issues |
| 9 | **Trend Analysis** | 🟢 MEDIUM | Systemic patterns |
| 10 | **LLM as Judge** | 🔴 CRITICAL | Validates execution |

### Final Architecture: 8 Agents

```mermaid
graph TB
    GH[GitHub Issues]
    
    subgraph LOCAL[Local Python Execution]
        COORD[1. Coordinator]
        DUP[2. Duplicate Detector]
        SENT[3. Sentiment Analysis]
        DOC[4. Documentation Analysis]
        CODE[5. Code Investigation]
        LIFE[6. Lifecycle Management]
        TREND[7. Trend Analysis]
        JUDGE[8. LLM as Judge]
    end
    
    BEDROCK[AWS Bedrock<br/>Claude 3.5]
    
    GH --> COORD
    COORD --> DUP
    COORD --> SENT
    COORD --> DOC
    COORD --> CODE
    COORD --> LIFE
    COORD --> TREND
    
    DUP --> JUDGE
    SENT --> JUDGE
    DOC --> JUDGE
    CODE --> JUDGE
    LIFE --> JUDGE
    TREND --> JUDGE
    
    COORD -.-> BEDROCK
    DUP -.-> BEDROCK
    SENT -.-> BEDROCK
    DOC -.-> BEDROCK
    CODE -.-> BEDROCK
    LIFE -.-> BEDROCK
    TREND -.-> BEDROCK
    JUDGE -.-> BEDROCK
    
    JUDGE --> GH
    
    style LOCAL fill:#424242,stroke:#e0e0e0,stroke-width:3px
    style COORD fill:#ff6b6b,stroke:#333,stroke-width:2px
    style JUDGE fill:#f38181,stroke:#333,stroke-width:2px
    style BEDROCK fill:#ff9800,stroke:#333,stroke-width:2px
```

---

## 2. Workflows

### 2.1 Bug Report Flow

```mermaid
flowchart TD
    START([Bug Issue]) --> COORD[Coordinator<br/>Classifies]
    
    COORD --> DUP{Duplicates<br/>Similar?}
    DUP -->|Yes| JUDGE1[Judge Validates]
    JUDGE1 -->|✓| CLOSE[Link + Close]
    JUDGE1 -->|✗| DUP
    
    DUP -->|No| SENT[Sentiment<br/>Priority]
    SENT --> JUDGE2[Judge Validates]
    JUDGE2 -->|✗| SENT
    JUDGE2 -->|✓| INFO{Sufficient Info?}
    
    INFO -->|No| ASK[Request Data]
    ASK --> INFO
    
    INFO -->|Yes| DOC[Documentation<br/>Scope]
    DOC --> JUDGE3[Judge Validates]
    JUDGE3 -->|✗| DOC
    JUDGE3 -->|✓| SCOPE{In Scope?}
    
    SCOPE -->|No| EXPLAIN[Explain + Close]
    SCOPE -->|Yes| CODE[Code<br/>Investigate]
    
    CODE --> JUDGE4[Judge Validates]
    JUDGE4 -->|✗| CODE
    JUDGE4 -->|✓| RESP[Respond to Issue]
    
    RESP --> LIFE[Lifecycle<br/>Track]
    LIFE --> END([Completed])
    CLOSE --> END
    EXPLAIN --> END
    
    style JUDGE1 fill:#f38181
    style JUDGE2 fill:#f38181
    style JUDGE3 fill:#f38181
    style JUDGE4 fill:#f38181
```

### 2.2 Feature Request Flow

```mermaid
flowchart TD
    START([Feature Request]) --> COORD[Coordinator]
    COORD --> DUP{Duplicates}
    
    DUP -->|Exists| LINK[Link Existing]
    DUP -->|New| DOC[Documentation<br/>Alignment]
    
    DOC --> JUDGE1[Judge Validates]
    JUDGE1 -->|✗| DOC
    JUDGE1 -->|✓| ALIGN{Aligned?}
    
    ALIGN -->|Already Exists| GUIDE[Explain Usage]
    ALIGN -->|Out of Scope| EXPLAIN[Explain Reason]
    ALIGN -->|Valid| TREND[Trends<br/>Demand]
    
    TREND --> CODE[Code<br/>Feasibility]
    CODE --> JUDGE2[Judge Validates]
    JUDGE2 -->|✗| CODE
    JUDGE2 -->|✓| COMPLEX{Complexity?}
    
    COMPLEX -->|High| TEAM[Mark Core Team]
    COMPLEX -->|Low| GOOD[Good First Issue]
    
    TEAM --> RESP[Respond]
    GOOD --> RESP
    RESP --> LIFE[Lifecycle]
    
    LIFE --> END([Completed])
    LINK --> END
    GUIDE --> END
    EXPLAIN --> END
    
    style JUDGE1 fill:#f38181
    style JUDGE2 fill:#f38181
```

---

## 3. Agent Specifications

### 3.1 Coordinator

**Responsibilities:**
- Receive issues from GitHub
- Classify: bug|feature|question|docs
- Orchestrate other agents
- Generate final response
- Limit conversation (max 3 rounds)

**Input:**
```python
{
    "issue_number": int,
    "title": str,
    "body": str,
    "author": str,
    "labels": List[str]
}
```

**Output:**
```python
{
    "classification": str,  # bug|feature|question|docs
    "action": str,          # respond|invoke_agent|escalate
    "next_agent": str,
    "response": str
}
```

---

### 3.2 Duplicate Detector

**Responsibilities:**
- Generate issue embeddings
- Search similarity (local FAISS)
- Threshold: 85% for duplicate
- Return top 5 similar

**Technology:**
- Embeddings: Amazon Titan via Bedrock
- Vector Store: FAISS (local)
- Similarity: Cosine

**Output:**
```python
{
    "is_duplicate": bool,
    "similar_issues": [
        {
            "number": int,
            "title": str,
            "similarity": float,  # 0-1
            "relationship": str   # duplicate|related|similar
        }
    ]
}
```

---

### 3.3 Sentiment Analysis

**Responsibilities:**
- Analyze urgency
- Estimate impact
- Assign priority P0-P4
- Detect spam

**Prioritization Matrix:**
```
P0: Production broken, Security, Data loss
P1: Core functionality broken, Difficult workaround
P2: Important functionality, Requested feature
P3: Minor bug, Simple workaround
P4: Cosmetic improvements
```

**Output:**
```python
{
    "priority": str,      # P0|P1|P2|P3|P4
    "urgency": str,       # blocker|critical|normal|low
    "sentiment": float,   # -2.0 to +2.0
    "impact": str         # widespread|common|limited|rare
}
```

---

### 3.4 Documentation Analysis (RAG)

**Responsibilities:**
- Search in Knowledge Base (Bedrock)
- Validate SAM CLI scope
- Identify if documented
- Return relevant links

**Knowledge Base:**
- Official AWS SAM docs
- GitHub README and guides
- Release notes
- Known limitations

**Output:**
```python
{
    "verdict": str,                # IN_SCOPE|OUT_OF_SCOPE|DOCUMENTED
    "documentation_links": List[str],
    "citations": List[dict],
    "recommendations": List[str]
}
```

---

### 3.5 Code Investigation

**Responsibilities:**
- Analyze codebase
- Identify relevant files
- Propose solution
- Estimate complexity (XS|S|M|L|XL)

**Output:**
```python
{
    "files_to_modify": List[dict],
    "complexity": str,           # XS|S|M|L|XL
    "approach": str,
    "tests_needed": List[str],
    "side_effects": List[str],
    "good_first_issue": bool
}
```

---

### 3.6 Lifecycle Management

**Responsibilities:**
- Monitor stale issues
- Follow-up without response
- Suggest closing
- Celebrate resolutions

**Policies:**
```python
{
    "no_response": 7,      # days to ping
    "stale": 30,           # days to mark stale
    "stale_warning": 60,   # days to warn
    "auto_close": 90       # days to close
}
```

---

### 3.7 Trend Analysis

**Responsibilities:**
- Identify recurring issues
- Detect patterns
- Generate reports
- Alert spikes

**Analyses:**
```python
{
    "recurring_issues": {
        "window": "7 days",
        "threshold": 3  # 3+ similar issues
    },
    "pain_points": {
        "categories": ["deployment", "testing", "build"]
    },
    "feature_demand": {
        "min_requests": 5
    }
}
```

---

### 3.8 LLM as Judge

**Role:** Validate each agent's execution before proceeding

**How it works:**
1. Receives agent output
2. Validates against criteria
3. Returns: ✓ Valid | ✗ Invalid | ⚠️ Escalate

**Criteria per Agent:**

**Duplicates:**
- Non-empty returned list
- Valid scores (0-1)
- Clear recommendation

**Sentiment:**
- Priority P0-P4
- Justification present
- Quantified sentiment

**Documentation:**
- Clear verdict
- Valid links
- Relevant citations

**Code:**
- Identified files
- Estimated complexity
- Detailed approach

**Judge Prompt:**
```
You are a quality validator (LLM as Judge).

Evaluate the output from agent {agent_name}:
{agent_output}

Validation criteria:
{validation_criteria}

Return JSON:
{
  "valid": bool,
  "confidence": float,
  "issues": List[str],
  "recommendation": "approve|retry|escalate"
}
```

---

## 4. Local Implementation

### 4.1 Tech Stack

```
Language:    Python 3.11+
LLM:         AWS Bedrock (Claude 3.5 Sonnet)
Vector DB:   FAISS (local)
GitHub API:  PyGithub
AWS SDK:     boto3
Validation:  Pydantic
```

### 4.2 Data Flow

```mermaid
sequenceDiagram
    participant USER as Developer
    participant LOCAL as Local Machine
    participant APP as Python App
    participant BEDROCK as AWS Bedrock
    participant GH as GitHub
    
    USER->>LOCAL: python main.py --issue 8289
    LOCAL->>APP: Start Orchestrator
    APP->>GH: Fetch Issue #8289
    GH-->>APP: Issue Data
    
    loop For each agent
        APP->>BEDROCK: Invoke Agent via boto3
        BEDROCK-->>APP: Agent Response
        APP->>BEDROCK: Invoke Judge
        BEDROCK-->>APP: Validation ✓/✗
        
        alt Valid
            APP->>APP: Next Agent
        else Invalid
            APP->>BEDROCK: Retry Agent
        end
    end
    
    APP->>GH: Post Response
    GH-->>USER: Comment on Issue
```

### 4.3 File Structure

```
github-agent/
├── main.py                    # Entry point
├── orchestrator/
│   └── agent_orchestrator.py  # Orchestrator
├── agents/
│   ├── base.py
│   ├── coordinator.py
│   ├── duplicates.py
│   ├── sentiment.py
│   ├── documentation.py
│   ├── code_investigator.py
│   ├── lifecycle.py
│   ├── trends.py
│   └── llm_judge.py          # ← NEW
├── clients/
│   ├── bedrock_client.py     # boto3
│   ├── github_client.py      # PyGithub
│   └── vector_store.py       # FAISS
├── models/
│   ├── issue.py
│   └── response.py
├── config/
│   └── settings.py
├── prompts/
│   ├── coordinator.txt
│   ├── duplicates.txt
│   ├── sentiment.txt
│   ├── documentation.txt
│   ├── code_investigator.txt
│   ├── lifecycle.txt
│   ├── trends.txt
│   └── llm_judge.txt         # ← NEW
└── data/
    ├── vector_store/         # FAISS index
    └── cache/
```

---

## 5. Execution

### 5.1 Setup

```bash
# 1. Install dependencies
pip install boto3 PyGithub faiss-cpu pydantic python-dotenv loguru

# 2. Configure .env
AWS_REGION=us-east-1
AWS_ACCESS_KEY_ID=xxx
AWS_SECRET_ACCESS_KEY=xxx
BEDROCK_MODEL_ID=anthropic.claude-3-5-sonnet-20250219-v2:0
GITHUB_TOKEN=xxx
```

### 5.2 Run

```bash
# Process single issue
python main.py --issue-number 8289

# Process multiple
python main.py --batch --state open --limit 10

# Monitor stale issues
python main.py --lifecycle-check
```

---

## 6. Deployment Diagram

```mermaid
graph TB
    subgraph "Local Developer Machine"
        CLI[Terminal<br/>python main.py]
        APP[Python Application]
        
        subgraph "Local Components"
            ORCH[Orchestrator]
            AG[8 Agents]
            FAISS[(FAISS<br/>Vector Store)]
            CACHE[(Cache<br/>SQLite)]
        end
    end
    
    subgraph "AWS Cloud"
        BEDROCK[Amazon Bedrock<br/>Claude 3.5 Sonnet]
        KB[Knowledge Base<br/>RAG]
        TITAN[Titan Embeddings]
    end
    
    subgraph "GitHub"
        API[GitHub API]
        REPO[aws/aws-sam-cli]
    end
    
    CLI --> APP
    APP --> ORCH
    ORCH --> AG
    AG --> FAISS
    AG --> CACHE
    
    AG -.boto3.-> BEDROCK
    AG -.boto3.-> KB
    AG -.boto3.-> TITAN
    
    AG -.PyGithub.-> API
    API -.-> REPO
    
    style CLI fill:#ff6b6b,stroke:#333,stroke-width:2px
    style BEDROCK fill:#ff9800,stroke:#333,stroke-width:2px
    style FAISS fill:#9c27b0
    style AG fill:#e0e0e0,color:#000
```

---

**Execution:** Local (Python)  
**LLM:** AWS Bedrock (Claude 3.5)  
**Storage:** FAISS + Local cache  
**No Lambda/API Gateway/Serverless**
