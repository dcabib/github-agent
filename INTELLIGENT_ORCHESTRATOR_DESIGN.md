# Intelligent Orchestrator Design

## Core Problem

Current orchestrator is rule-based (IF duplicate THEN stop). Not intelligent.

## What Intelligence Means

**After each agent:**
1. Look at ALL the data (not just flags)
2. Identify patterns
3. Make contextual decisions
4. Adapt the response strategy

## Examples of Intelligence

### Example 1: Related Issues Pattern
**Agent output:**
- 5 related issues (80-84%)
- ALL are "Bug: sam build -" errors

**Dumb response:** "Not duplicates, continue"

**Intelligent response:**
- "5 related sam build errors detected"
- "Pattern suggests systemic issue with build system"
- "Change plan: Investigate if these share root cause"
- "Response should mention this pattern to user"

### Example 2: Discussion State
**Agent output:**
- 6 comments
- Maintainer asked for reproduction
- User never responded
- State: "questioning"

**Dumb response:** "Continue normal analysis"

**Intelligent response:**
- "User ghosted after request for reproduction"
- "Change plan: Don't analyze deeply"
- "Response: Reminder to provide reproduction steps"

### Example 3: Classification + Priority
**Coordinator:** "question"
**Sentiment:** "P4"

**Dumb:** Run all agents

**Intelligent:**
- "Low priority question"
- "Skip code investigation"
- "Just point to docs/examples"
- "Don't waste Claude calls"

## Implementation

Make orchestrator use LLM to make decisions:

After each agent, ask Claude:
```
Agent: DuplicateDetector
Output: Found 5 related "Bug: sam build" errors (80-84%)

Given this output, what should I do next?
- Continue normal flow?
- Change approach?
- What pattern do you see?
- How should this affect the response?

Return decision with reasoning.
```

This makes the orchestrator truly intelligent, not just rule-based.
