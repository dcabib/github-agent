"""
Agent Orchestrator - Coordinates all agents
"""

import time
import json
from datetime import datetime
from typing import Dict, Any
from loguru import logger
from agents.json_utils import parse_llm_json

from models.issue import Issue
from models.response import AnalysisResult, CommentTemplate
from clients.bedrock_client import BedrockClient
from clients.github_client import GitHubClient
from clients.vector_store import VectorStore
from agents.coordinator import CoordinatorAgent
from agents.duplicates import DuplicateDetectorAgent
from agents.sentiment import SentimentAnalyzerAgent
from agents.documentation import DocumentationAgent
from agents.code_investigator import CodeInvestigatorAgent
from agents.llm_judge import LLMJudgeAgent
from agents.discussion import DiscussionConsolidationAgent
from agents.reproducer import ReproducerAgent


class AgentOrchestrator:
    """Orchestrates all agents for issue processing"""
    
    def __init__(self):
        """Initialize orchestrator and all agents"""
        self.logger = logger.bind(orchestrator="AgentOrchestrator")
        self.logger.info("Initializing Agent Orchestrator...")
        
        # Initialize clients
        self.bedrock = BedrockClient()
        self.vector_store = VectorStore()
        self.doc_vector_store = VectorStore(store_path="data/documentation_index")
        
        # Initialize GitHub client for discussion agent
        self.github = GitHubClient()
        
        # Initialize agents
        agent_config = {}
        self.coordinator = CoordinatorAgent(self.bedrock, agent_config)
        self.duplicate_detector = DuplicateDetectorAgent(
            self.bedrock,
            agent_config,
            self.vector_store
        )
        self.discussion = DiscussionConsolidationAgent(self.bedrock, agent_config, self.github)
        self.sentiment = SentimentAnalyzerAgent(self.bedrock, agent_config)
        self.documentation = DocumentationAgent(
            self.bedrock,
            agent_config,
            self.doc_vector_store
        )
        self.code_investigator = CodeInvestigatorAgent(self.bedrock, agent_config)
        self.llm_judge = LLMJudgeAgent(self.bedrock, agent_config)
        self.reproducer = ReproducerAgent(self.bedrock, agent_config)
        
        # TODO: Initialize remaining agents
        # self.lifecycle = LifecycleManagerAgent(self.bedrock, agent_config)
        # self.trends = TrendAnalyzerAgent(self.bedrock, agent_config)
        
        self.logger.success("Agent Orchestrator initialized with 8 agents (7 active + 1 reproducer)")
    
    def _make_decision(self, agent_name: str, result: Dict, context: Dict) -> Dict[str, Any]:
        """
        Intelligent decision engine using LLM - analyzes patterns and adapts
        
        Args:
            agent_name: Name of agent that just executed
            result: Agent output
            context: Current context
            
        Returns:
            Decision dict with action, reasoning, and strategy changes
        """
        self.logger.info(f"\n🧠 [INTELLIGENT DECISION ENGINE - Analyzing {agent_name} output]")
        
        # Build decision prompt for LLM
        prompt = f"""You are the orchestrator for a GitHub issue triage system.

Agent just finished: {agent_name}

Agent Output:
{self._summarize_result(agent_name, result)}

Context:
- Issue #{context['issue'].number}: {context['issue'].title}
- Classification: {context.get('classification', 'unknown')}
- Discussion: {context.get('discussion', {}).get('state', 'fresh')}

IMPORTANT: Do NOT skip agents based on priority or classification alone. ONLY skip if:
1. DUPLICATE found (info already exists in other issue)
2. ALREADY DOCUMENTED (solution exists in docs)
3. OUT OF SCOPE (not SAM CLI issue)
4. USER GHOSTED (waiting for their response)
5. PR SUBMITTED (shift to PR review)

Otherwise, continue ALL agents - even P4 questions need analysis.

Based on this output, decide:
1. Should I STOP execution now? (only if one of the 5 valid reasons above)
2. What patterns do you see in the data?
3. How should this context affect the final RESPONSE strategy?

Return JSON:
{{
  "action": "continue|stop_duplicate|stop_documented|stop_out_of_scope|stop_blocked",
  "reasoning": "What pattern/context you identified",
  "response_strategy": "How final response should adapt based on this",
  "key_insight": "Main takeaway from this agent's output"
}}

NEVER stop just because priority is low. ONLY stop for the 5 valid reasons."""
        
        # Ask LLM for decision
        try:
            response = self.bedrock.invoke(prompt, max_tokens=400, temperature=0.0)
            
            # Parse using utility (handles markdown)
            fallback = {'action': 'continue', 'reasoning': 'Parsing failed'}
            decision = parse_llm_json(response['text'], fallback)
            
            if decision == fallback:
                self.logger.error("├── Failed to parse decision JSON")
                self.logger.error(f"├── Response was: {response['text'][:100]}")
                self.logger.info("└── Falling back to continue\n")
                return decision
            
            self.logger.info(f"├── Analysis: {decision.get('reasoning', 'No reasoning')[:100]}...")
            self.logger.info(f"├── Action: {decision.get('action', 'continue').upper()}")
            if decision.get('strategy_change'):
                self.logger.warning(f"├── Strategy Change: {decision.get('strategy_change')}")
            if decision.get('response_guidance'):
                self.logger.info(f"├── Response Guidance: {decision.get('response_guidance')[:80]}...")
            self.logger.info(f"└── Decision complete\n")
            
            return decision
            
        except Exception as e:
            self.logger.error(f"Decision engine failed: {e}")
            # Fallback to simple rules
            return {'action': 'continue', 'reasoning': 'Fallback mode'}
    
    def _summarize_result(self, agent_name: str, result: Dict) -> str:
        """Summarize agent result for decision making"""
        import json
        
        # Extract key info based on agent
        if agent_name == 'DuplicateDetectorAgent':
            similar = result.get('similar_issues', [])
            if similar:
                titles = [f"#{s['issue_number']} ({s['similarity']:.0%}): {s['title']}" for s in similar[:5]]
                return f"Found {len(similar)} related issues:\n" + "\n".join(titles)
            return "No similar issues found"
        
        elif agent_name == 'CoordinatorAgent':
            return f"Classification: {result.get('classification')} ({result.get('confidence', 0):.0%} confident)"
        
        elif agent_name == 'SentimentAnalyzerAgent':
            return f"Priority: {result.get('priority')}, Urgency: {result.get('urgency')}"
        
        elif agent_name == 'DocumentationAgent':
            return f"Scope: {result.get('scope_verdict')}, Docs found: {len(result.get('documentation_links', []))}"
        
        elif agent_name == 'CodeInvestigatorAgent':
            return f"Root cause: {result.get('root_cause', 'Unknown')}, Complexity: {result.get('complexity')}"
        
        # Default: full JSON
        return json.dumps(result, indent=2)[:500]
    
    def _build_execution_plan(self, issue: Issue, has_comments: bool, has_pr: bool, is_fresh: bool) -> list:
        """
        Build execution plan based on issue state
        
        Args:
            issue: Issue model
            has_comments: Whether issue has comments
            has_pr: Whether issue has linked PR
            is_fresh: Whether issue is less than 24 hours old
            
        Returns:
            List of planned steps with names and reasons
        """
        plan = []
        
        # Always classify first
        plan.append({
            'name': 'Classification',
            'agent': 'coordinator',
            'reason': 'Determine if bug/feature/question'
        })
        
        # Check for duplicates
        plan.append({
            'name': 'Duplicate Detection',
            'agent': 'duplicates',
            'reason': 'Search 1000+ issues for similar problems'
        })
        
        # If has PR, focus on PR review instead of triage
        if has_pr:
            plan.append({
                'name': 'PR Review',
                'agent': 'code_investigator',
                'reason': 'PR #XXXX exists - review implementation'
            })
        else:
            # Normal triage flow
            plan.append({
                'name': 'Priority Assignment',
                'agent': 'sentiment',
                'reason': 'Assign P0-P4 based on urgency'
            })
            
            plan.append({
                'name': 'Documentation Search',
                'agent': 'documentation',
                'reason': 'Check if already documented or out of scope'
            })
            
            plan.append({
                'name': 'Code Investigation',
                'agent': 'code_investigator',
                'reason': 'Technical analysis and solution proposal'
            })
        
        # If has comments, add discussion consolidation
        if has_comments:
            plan.insert(1, {
                'name': 'Discussion Consolidation',
                'agent': 'discussion',
                'reason': f'Summarize {len("TODO")} existing comments'
            })
        
        # Always validate with judge
        plan.append({
            'name': 'Quality Validation',
            'agent': 'judge',
            'reason': 'LLM Judge reviews all agent outputs'
        })
        
        return plan
    
    def process_issue(self, issue: Issue) -> AnalysisResult:
        """
        Process issue through all agents with visible planning
        
        Args:
            issue: Issue model
            
        Returns:
            AnalysisResult with complete analysis
        """
        start_time = time.time()
        total_cost = 0.0
        
        try:
            self.logger.info("=" * 80)
            self.logger.info(f"[ORCHESTRATOR] Starting Analysis: Issue #{issue.number}")
            self.logger.info(f"Title: {issue.title}")
            self.logger.info("=" * 80)
            
            # PLANNING PHASE
            self.logger.info("")
            self.logger.info("🎯 [PLANNING PHASE]")
            self.logger.info("├── Analyzing issue state...")
            
            # Prepare initial context
            context = {
                'issue': issue,
                'issue_number': issue.number
            }
            
            # Fetch discussion data first
            self.logger.info("├── Fetching discussion data...")
            disc_result = self.discussion.execute(context)
            total_cost += disc_result.get('cost', 0.0)
            
            has_comments = disc_result.get('comment_count', 0) > 0
            has_pr = len(disc_result.get('linked_prs', [])) > 0
            discussion_state = disc_result.get('state', 'fresh')
            participants = disc_result.get('participants', [])
            
            self.logger.info(f"├── Comments: {disc_result.get('comment_count', 0)}")
            if participants:
                self.logger.info(f"├── Participants: {', '.join(['@' + p for p in participants])}")
            if has_pr:
                self.logger.info(f"├── Linked PRs: {', '.join(disc_result.get('linked_prs', []))}")
            self.logger.info(f"├── State: {discussion_state}")
            
            # Build execution plan based on discussion state
            plan = self._build_execution_plan(issue, has_comments, has_pr, discussion_state == 'fresh')
            
            self.logger.info("├── Execution Plan:")
            for i, step in enumerate(plan, 1):
                status = "⏳" if i == 1 else "⏸️"
                self.logger.info(f"│   {i}. {status}   {step['name']}")
                self.logger.info(f"│      → {step['reason']}")
            self.logger.info("└── Starting execution...\n")
            
            # Update context with plan, discussion, and participants
            context['plan'] = plan
            context['discussion'] = disc_result
            context['participants'] = participants
            context['issue_author'] = issue.author
            
            # EXECUTION PHASE
            self.logger.info("🚀 [EXECUTION PHASE]\n")
            
            # 1. Coordinator - Classification
            self.logger.info("📋 [AGENT: Coordinator]")
            self.logger.info("├── Task: Classify issue type")
            self.logger.info("├── Input: Issue #" + str(issue.number))
            coord_result = self.coordinator.execute(context)
            total_cost += coord_result.get('cost', 0.0)
            
            classification = coord_result.get('classification', 'question')
            confidence = coord_result.get('confidence', 0.5)
            
            self.logger.info(f"├── Result: {classification.upper()} ({confidence:.0%} confident)")
            self.logger.info(f"└── Status: ✓ Complete (${coord_result.get('cost', 0.0):.4f})")
            
            # JUDGE VALIDATION
            self.logger.info("   ⚖️  [JUDGE] Validating classification...")
            judge_result = self.llm_judge.validate_agent_output('CoordinatorAgent', coord_result)
            total_cost += judge_result.get('cost', 0.0)
            
            if judge_result.get('recommendation') == 'approve':
                self.logger.info("   └── ✓ APPROVED - Classification is valid\n")
            elif judge_result.get('recommendation') == 'retry':
                issues = judge_result.get('issues', [])
                self.logger.warning(f"   └── ⚠️ REJECTED - Issues: {', '.join(issues)}")
                self.logger.warning("   └── Re-running coordinator with feedback...\n")
                # TODO: Implement retry logic
            else:
                self.logger.error("   └── ❌ ESCALATE - Critical validation failure\n")
            
            # DECISION POINT
            decision = self._make_decision('CoordinatorAgent', coord_result, context)
            if decision['action'] == 'escalate':
                # Handle security escalation
                pass
            
            # 2. Duplicate Detector
            self.logger.info("🔍 [AGENT: Duplicate Detector]")
            self.logger.info("├── Task: Search for similar issues")
            total_vectors = self.vector_store.index.ntotal if hasattr(self.vector_store.index, 'ntotal') else 0
            self.logger.info(f"├── Searching: {total_vectors} issues in vector store")
            
            dup_result = self.duplicate_detector.execute(context)
            total_cost += dup_result.get('cost', 0.0)
            
            is_duplicate = dup_result.get('is_duplicate', False)
            similar_issues = dup_result.get('similar_issues', [])
            
            if is_duplicate:
                self.logger.warning(f"├── Result: DUPLICATE FOUND ({len(similar_issues)} matches)")
                for sim in similar_issues[:2]:
                    self.logger.warning(f"│   - #{sim.get('issue_number')}: {sim.get('similarity', 0):.0%} similar")
                self.logger.warning("└── Status: ⚠️ STOP - Duplicate detected\n")
                
                # ORCHESTRATOR DECISION: Stop here, skip remaining agents
                self.logger.warning("🎯 [ORCHESTRATOR DECISION]")
                self.logger.warning("├── Duplicate detected - changing plan")
                self.logger.warning("├── Skipping: Priority, Documentation, Code Investigation")
                self.logger.warning("└── Action: Generate duplicate-only response\n")
                
                # Create result for duplicate
                result = AnalysisResult(
                    issue_number=issue.number,
                    classification=classification,
                    priority='P3',
                    confidence=confidence,
                    is_duplicate=True,
                    similar_issues=similar_issues,
                    scope_verdict='IN_SCOPE',
                    documentation_links=[],
                    root_cause=None,
                    affected_files=[],
                    proposed_solution=None,
                    complexity=None,
                    questions_for_author=[],
                    existing_alternatives=[],
                    labels_to_add=[f"type:{classification}", "duplicate"],
                    participants=participants,
                    issue_author=context.get('issue_author'),
                    comment="",
                    cost=total_cost,
                    duration=time.time() - start_time,
                    timestamp=datetime.utcnow().isoformat()
                )
                
                # Generate duplicate-specific comment
                result.comment = CommentTemplate.generate(result)
                
                self.logger.success(f"Issue processing completed in {result.duration:.1f}s, cost: ${result.cost:.2f}")
                return result
            else:
                if similar_issues:
                    self.logger.info(f"├── Result: No duplicates, {len(similar_issues)} related")
                    for sim in similar_issues[:2]:
                        self.logger.info(f"│   - #{sim.get('issue_number')}: {sim.get('similarity', 0):.0%} similar")
                else:
                    self.logger.info("├── Result: No similar issues found")
                self.logger.info("└── Status: ✓ Unique issue\n")
            
            # 3. Sentiment Analysis (Priority)
            self.logger.info("⚡ [AGENT: Sentiment Analyzer]")
            self.logger.info("├── Task: Assign priority based on urgency")
            self.logger.info(f"├── Input: {classification} issue")
            context['classification'] = classification
            
            sent_result = self.sentiment.execute(context)
            total_cost += sent_result.get('cost', 0.0)
            
            priority = sent_result.get('priority', 'P3')
            urgency = sent_result.get('urgency', 'normal')
            
            self.logger.info(f"├── Result: {priority} ({urgency} urgency)")
            self.logger.info(f"└── Status: ✓ Complete\n")
            
            # DECISION POINT
            decision = self._make_decision('SentimentAnalyzerAgent', sent_result, context)
            context['priority_decision'] = decision
            
            # 4. Documentation Analysis
            self.logger.info("📚 [AGENT: Documentation]")
            self.logger.info("├── Task: Search documentation for relevance")
            
            doc_result = self.documentation.execute(context)
            total_cost += doc_result.get('cost', 0.0)
            
            scope_verdict = doc_result.get('scope_verdict', 'IN_SCOPE')
            documentation_links = doc_result.get('documentation_links', [])
            
            if documentation_links:
                self.logger.info(f"├── Result: {scope_verdict}, found {len(documentation_links)} docs")
                for doc in documentation_links[:2]:
                    self.logger.info(f"│   - {doc.get('title', 'Unknown')}")
            else:
                self.logger.warning("├── Result: No docs found (index empty or no matches)")
            self.logger.info("└── Status: ✓ Complete\n")
            
            # DECISION POINT
            decision = self._make_decision('DocumentationAgent', doc_result, context)
            if decision['action'] == 'stop_documented':
                # Stop and generate docs-only response
                result = AnalysisResult(
                    issue_number=issue.number,
                    classification=classification,
                    priority=priority,
                    confidence=confidence,
                    is_duplicate=False,
                    similar_issues=similar_issues,
                    scope_verdict=scope_verdict,
                    documentation_links=documentation_links,
                    root_cause=None,
                    affected_files=[],
                    proposed_solution="See documentation",
                    complexity=None,
                    questions_for_author=[],
                    existing_alternatives=[],
                    labels_to_add=[f"type:{classification}", "documentation"],
                    comment="",
                    cost=total_cost,
                    duration=time.time() - start_time,
                    timestamp=datetime.utcnow().isoformat()
                )
                result.comment = CommentTemplate.generate(result)
                self.logger.success(f"Issue processing completed in {result.duration:.1f}s, cost: ${result.cost:.2f}")
                return result
            elif decision['action'] == 'stop_out_of_scope':
                # Generate out-of-scope response
                pass  # Similar handling
            
            # 5. Code Investigation
            self.logger.info("🔬 [AGENT: Code Investigator]")
            self.logger.info("├── Task: Technical analysis and solution proposal")
            self.logger.info(f"├── Input: {priority} {classification}")
            
            context['priority'] = priority
            code_result = self.code_investigator.execute(context)
            total_cost += code_result.get('cost', 0.0)
            
            root_cause = code_result.get('root_cause')
            affected_files = code_result.get('affected_files', [])
            proposed_solution = code_result.get('proposed_solution')
            complexity = code_result.get('complexity')
            reasoning_trace = code_result.get('reasoning_trace')
            
            if root_cause and root_cause != 'Unable to determine':
                self.logger.info(f"├── Root Cause: {root_cause[:80]}...")
                if affected_files:
                    self.logger.info(f"├── Affected Files: {len(affected_files)}")
                    for f in affected_files[:2]:
                        self.logger.info(f"│   - {f.get('path', 'unknown')}")
                self.logger.info(f"├── Complexity: {complexity}")
                if reasoning_trace:
                    self.logger.info(f"├── Reasoning: Captured ({len(reasoning_trace)} chars)")
                self.logger.info("└── Status: ✓ Analysis complete\n")
            else:
                self.logger.warning("├── Result: Unable to provide technical analysis")
                self.logger.warning("└── Status: ⚠️ Needs more info\n")
            
            # 6. Reproducer (for P0/P1 bugs with complete info)
            reproduction_result = None
            if classification == 'bug' and priority in ['P0', 'P1']:
                self.logger.info("🐳 [AGENT: Reproducer]")
                self.logger.info("├── Task: Attempt automatic reproduction in Docker")
                self.logger.info(f"├── Enabled for: {priority} bugs")
                
                try:
                    reproduction_result = self.reproducer.execute(context)
                    total_cost += reproduction_result.get('cost', 0.0)
                    
                    if reproduction_result.get('reproduction_attempted'):
                        if reproduction_result.get('reproduction_success'):
                            self.logger.success("├── Result: ✓ Successfully reproduced")
                            self.logger.info(f"│   - Confidence: {reproduction_result['confidence']:.0%}")
                            self.logger.info(f"│   - Match: {reproduction_result['match_status']}")
                        else:
                            self.logger.warning("├── Result: ✗ Could not reproduce")
                            self.logger.info(f"│   - Reason: {reproduction_result.get('reasoning', 'Unknown')[:60]}...")
                    else:
                        self.logger.info("├── Result: ⊘ Reproduction skipped")
                        self.logger.info(f"│   - Reason: {reproduction_result.get('reason', 'Unknown')}")
                    
                    self.logger.info(f"└── Status: ✓ Complete (${reproduction_result.get('cost', 0.0):.4f})\n")
                    
                except Exception as e:
                    self.logger.error(f"├── Result: ❌ Reproduction failed: {e}")
                    self.logger.info("└── Status: ✗ Error (continuing without reproduction)\n")
                    reproduction_result = None
            
            # Build labels
            labels_to_add = [f"type:{classification}"]
            if priority:
                labels_to_add.append(f"priority:{priority.lower()}")
            labels_to_add.append("status:triaged")
            
            # Add reproduction verified label if successful
            if reproduction_result and reproduction_result.get('reproduction_success'):
                labels_to_add.append("reproduction:verified")
            
            # Create result
            result = AnalysisResult(
                issue_number=issue.number,
                classification=classification,
                priority=priority,
                confidence=confidence,
                is_duplicate=is_duplicate,
                similar_issues=similar_issues,
                scope_verdict=scope_verdict,
                documentation_links=documentation_links,
                root_cause=root_cause,
                affected_files=affected_files,
                proposed_solution=proposed_solution,
                complexity=complexity,
                questions_for_author=code_result.get('questions_for_author', []),
                existing_alternatives=code_result.get('existing_alternatives', []),
                reasoning_trace=reasoning_trace,
                labels_to_add=labels_to_add,
                participants=participants,
                issue_author=context.get('issue_author'),
                comment="",  # Will be generated
                cost=total_cost,
                duration=time.time() - start_time,
                timestamp=datetime.utcnow().isoformat()
            )
            
            # Generate comment
            result.comment = CommentTemplate.generate(result)
            
            # Store embedding for future searches
            if 'embedding' in dup_result:
                self.vector_store.add(
                    issue.number,
                    dup_result['embedding'],
                    {
                        'title': issue.title,
                        'state': issue.state,
                        'created_at': issue.created_at.isoformat(),
                        'repo': 'aws/aws-sam-cli'
                    }
                )
                self.vector_store.save()
            
            self.logger.success(
                f"Issue processing completed in {result.duration:.1f}s, cost: ${result.cost:.2f}"
            )
            
            return result
            
        except Exception as e:
            self.logger.exception(f"Error processing issue: {e}")
            raise
