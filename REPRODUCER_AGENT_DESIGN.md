# Reproducer Agent - Detailed Implementation Design

**Purpose:** Automatically reproduce GitHub issues in isolated Docker environments  
**Status:** Design Phase - Ready for Implementation  
**Complexity:** High - Estimated 2-3 weeks development  
**Date:** October 3, 2025

---

## 1. Executive Summary

### Vision
An intelligent agent that can automatically reproduce SAM CLI bugs by:
1. Validating completeness of reproduction information
2. Creating isolated Docker environments
3. Executing reproduction steps
4. Comparing actual vs reported errors
5. Confirming reproduction with high confidence

### Value Proposition
- **For Users:** Faster bug confirmation and fixes
- **For Maintainers:** Automatic verification before investigation
- **For the Project:** Higher quality bug reports, faster resolution

---

## 2. Architecture Overview

```
GitHub Issue
    ↓
Validation Agent: Check completeness
    ↓
Information Extractor: Parse template, code, versions
    ↓
Docker Builder: Create reproduction environment
    ↓
Execution Engine: Run SAM commands
    ↓
Output Capture: Collect stdout, stderr, exit codes
    ↓
Error Matcher (LLM): Compare actual vs reported
    ↓
Response Generator: Report results
```

---

## 3. Phase 1: Information Validation

### 3.1 Required Information Matrix

| Component | Required | How to Extract | Validation |
|-----------|----------|----------------|------------|
| SAM Template | ✅ Critical | Parse ```yaml blocks with "AWSTemplateFormatVersion" | Valid YAML, has Resources |
| SAM Version | ✅ Critical | Extract from "SAM CLI, version X.X.X" | Matches format X.X.X |
| Runtime | ✅ Critical | From template: `Runtime: python3.13` | Supported runtime |
| Command | ✅ Critical | Look for: `$ sam build`, `sam local invoke` | Valid SAM command |
| Error Output | ✅ Critical | Parse ```text blocks with error messages | Has exception/error |
| OS | ⚠️ Nice to have | From "OS: macOS" or sam --info output | Known OS |
| Lambda Code | ⚠️ Conditional | Parse ```python or ```javascript blocks | If template references CodeUri |
| Dependencies | ⚠️ Conditional | requirements.txt or package.json blocks | If code provided |

### 3.2 Validation Logic

```python
class ReproductionValidator:
    """Validates if issue has complete reproduction info"""
    
    def validate(self, issue: Issue) -> ValidationResult:
        """
        Returns detailed validation result
        """
        body = issue.body or ''
        
        result = ValidationResult(
            is_complete=False,
            completeness_score=0.0,
            has_template=self._check_template(body),
            has_sam_version=self._check_sam_version(body),
            has_runtime=self._check_runtime(body),
            has_command=self._check_command(body),
            has_error=self._check_error(body),
            has_lambda_code=self._check_lambda_code(body),
            missing_items=[],
            can_attempt_reproduction=False
        )
        
        # Calculate score
        required = ['has_template', 'has_sam_version', 'has_command', 'has_error']
        score = sum([getattr(result, field) for field in required]) / len(required)
        result.completeness_score = score
        
        # Determine if we can attempt
        result.can_attempt_reproduction = score >= 0.75
        
        # List missing items
        if not result.has_template:
            result.missing_items.append('template.yaml')
        if not result.has_sam_version:
            result.missing_items.append('SAM CLI version')
        # ... etc
        
        result.is_complete = score == 1.0
        
        return result
```

### 3.3 Information Extraction

```python
class ReproductionExtractor:
    """Extracts reproduction assets from issue body"""
    
    def extract_template(self, body: str) -> Optional[str]:
        """
        Extract template.yaml content from code blocks
        
        Looks for:
        - ```yaml blocks with AWSTemplateFormatVersion
        - ```text blocks labeled as template.yaml
        """
        # Find all YAML code blocks
        yaml_blocks = re.findall(r'```ya?ml\n(.*?)\n```', body, re.DOTALL)
        
        for block in yaml_blocks:
            if 'AWSTemplateFormatVersion' in block or 'Transform: AWS::Serverless' in block:
                return block.strip()
        
        return None
    
    def extract_sam_version(self, body: str) -> Optional[str]:
        """
        Extract SAM CLI version
        
        Patterns:
        - "SAM CLI, version 1.143.0"
        - '"version": "1.143.0"' (from sam --info)
        """
        patterns = [
            r'SAM CLI,?\s*version\s+(\d+\.\d+\.\d+)',
            r'"version":\s*"(\d+\.\d+\.\d+)"',
            r'sam\s+--version.*?(\d+\.\d+\.\d+)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, body, re.IGNORECASE)
            if match:
                return match.group(1)
        
        return None
    
    def extract_runtime(self, template: str) -> Optional[str]:
        """
        Extract runtime from template
        
        Looks for:
        - Globals.Function.Runtime
        - Individual function Runtime property
        """
        if 'Runtime:' in template:
            match = re.search(r'Runtime:\s+(python\d+\.\d+|nodejs\d+\.x|go\d+\.x|java\d+|dotnet\d+|ruby\d+\.\d+)', template)
            if match:
                return match.group(1)
        
        return None
    
    def extract_command(self, body: str) -> Optional[str]:
        """
        Extract SAM command to run
        
        Looks for:
        - $ sam build
        - sam local start-api
        - sam deploy --guided
        """
        patterns = [
            r'\$\s+(sam\s+[^\n]+)',
            r'`(sam\s+[^`]+)`',
            r'Running:\s+(sam\s+[^\n]+)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, body, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        
        return None
    
    def extract_lambda_code(self, body: str) -> Dict[str, str]:
        """
        Extract Lambda function code
        
        Returns: {filename: content}
        """
        code_files = {}
        
        # Find Python code blocks
        python_blocks = re.findall(r'```python\n(.*?)\n```', body, re.DOTALL)
        if python_blocks:
            code_files['lambda_function.py'] = python_blocks[0]
        
        # Find JavaScript code blocks
        js_blocks = re.findall(r'```(?:javascript|js)\n(.*?)\n```', body, re.DOTALL)
        if js_blocks:
            code_files['index.js'] = js_blocks[0]
        
        return code_files
```

---

## 4. Phase 2: Docker Environment Strategy

### 4.1 Base Image Selection

**AWS Official SAM Build Images:**
```
public.ecr.aws/sam/build-python3.13:latest
public.ecr.aws/sam/build-python3.12:latest
public.ecr.aws/sam/build-python3.11:latest
public.ecr.aws/sam/build-nodejs20.x:latest
public.ecr.aws/sam/build-nodejs18.x:latest
```

**Advantages:**
- Pre-installed SAM CLI
- Correct runtime environment
- AWS SDK included
- Optimized for SAM builds

### 4.2 Dynamic Dockerfile Generation

```python
def generate_dockerfile(assets: ReproductionAssets) -> str:
    """
    Generate Dockerfile based on runtime and SAM version
    
    Args:
        assets: Extracted information from issue
        
    Returns:
        Dockerfile content as string
    """
    # Select base image
    runtime = assets.runtime  # e.g., "python3.13"
    base_image = f"public.ecr.aws/sam/build-{runtime}:latest"
    
    dockerfile = f"""
FROM {base_image}

# Install specific SAM CLI version if different from base
RUN if [ "$(sam --version | grep -oP '\d+\.\d+\.\d+')" != "{assets.sam_version}" ]; then \\
    pip install aws-sam-cli=={assets.sam_version}; \\
fi

# Create workspace
WORKDIR /workspace

# Copy template
COPY template.yaml /workspace/

# Copy Lambda code (if provided)
"""
    
    if assets.lambda_code:
        for filename in assets.lambda_code.keys():
            dockerfile += f"COPY {filename} /workspace/\n"
    
    dockerfile += f"""
# Copy dependencies (if provided)
"""
    
    if assets.dependencies:
        for dep_file in assets.dependencies.keys():
            dockerfile += f"COPY {dep_file} /workspace/\n"
    
    dockerfile += f"""
# Set up AWS credentials (mock for local testing)
ENV AWS_ACCESS_KEY_ID=mock
ENV AWS_SECRET_ACCESS_KEY=mock
ENV AWS_DEFAULT_REGION=us-east-1

# Default command (will be overridden)
CMD {assets.command.split()}
"""
    
    return dockerfile
```

### 4.3 Working Directory Structure

```
/tmp/sam-reproducer-{issue_number}/
├── Dockerfile
├── template.yaml
├── lambda_function.py (if provided)
├── requirements.txt (if provided)
├── package.json (if provided)
└── output/
    ├── stdout.log
    ├── stderr.log
    └── exit_code.txt
```

---

## 5. Phase 3: Execution Engine

### 5.1 Docker Execution

```python
class DockerExecutor:
    """Handles Docker container execution"""
    
    def __init__(self):
        self.client = docker.from_env()
        self.logger = logger.bind(agent="DockerExecutor")
    
    def build_image(self, working_dir: Path, image_name: str) -> bool:
        """
        Build Docker image from Dockerfile
        
        Returns:
            True if build succeeded
        """
        try:
            self.logger.info(f"Building Docker image: {image_name}")
            
            image, logs = self.client.images.build(
                path=str(working_dir),
                tag=image_name,
                rm=True,  # Remove intermediate containers
                pull=False  # Use cached base images
            )
            
            self.logger.success(f"Built image: {image.id[:12]}")
            return True
            
        except docker.errors.BuildError as e:
            self.logger.error(f"Build failed: {e}")
            return False
    
    def run_reproduction(
        self,
        image_name: str,
        command: str,
        timeout: int = 300
    ) -> ExecutionResult:
        """
        Run SAM command in container
        
        Args:
            image_name: Docker image to use
            command: SAM command to run
            timeout: Max execution time in seconds
            
        Returns:
            ExecutionResult with output and status
        """
        try:
            self.logger.info(f"Running: {command}")
            
            container = self.client.containers.run(
                image=image_name,
                command=command,
                detach=True,
                mem_limit='2g',
                cpu_count=2,
                network_mode='bridge',  # Allow package downloads
                environment={
                    'AWS_ACCESS_KEY_ID': 'mock',
                    'AWS_SECRET_ACCESS_KEY': 'mock',
                    'AWS_DEFAULT_REGION': 'us-east-1'
                }
            )
            
            # Wait with timeout
            try:
                result = container.wait(timeout=timeout)
                exit_code = result['StatusCode']
                
                # Get logs
                logs = container.logs().decode('utf-8', errors='replace')
                
                # Split stdout/stderr (Docker combines them)
                stdout = logs
                stderr = ""  # Docker doesn't separate by default
                
                self.logger.info(f"Execution completed: exit code {exit_code}")
                
                return ExecutionResult(
                    success=(exit_code == 0),
                    exit_code=exit_code,
                    stdout=stdout,
                    stderr=stderr,
                    timed_out=False,
                    duration=timeout  # TODO: Track actual duration
                )
                
            except docker.errors.ContainerError as e:
                self.logger.warning(f"Container error: {e.exit_status}")
                return ExecutionResult(
                    success=False,
                    exit_code=e.exit_status,
                    stdout="",
                    stderr=str(e),
                    timed_out=False
                )
            
            finally:
                # Cleanup container
                try:
                    container.remove(force=True)
                except:
                    pass
                    
        except TimeoutError:
            self.logger.error(f"Execution timed out after {timeout}s")
            try:
                container.kill()
                container.remove(force=True)
            except:
                pass
            
            return ExecutionResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=f"Execution timed out after {timeout}s",
                timed_out=True
            )
```

### 5.2 Execution Result Model

```python
from pydantic import BaseModel
from typing import Optional

class ExecutionResult(BaseModel):
    """Result from Docker execution"""
    
    success: bool
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool
    duration: Optional[float] = None
    error_type: Optional[str] = None  # Extracted from output
    error_message: Optional[str] = None
```

---

## 6. Phase 4: Intelligent Error Matching

### 6.1 LLM-Based Comparison

**Challenge:** Determine if reproduced error matches reported error

**Approach:** Use LLM to compare errors semantically

```python
class ErrorMatcher:
    """Compares reported vs reproduced errors using LLM"""
    
    def compare_errors(
        self,
        reported_error: str,
        reproduced_output: str
    ) -> ErrorMatchResult:
        """
        Use LLM to determine if errors match
        
        Returns:
            ErrorMatchResult with confidence and reasoning
        """
        prompt = f"""Compare these two errors to determine if they're the same issue.

**REPORTED ERROR (from GitHub issue):**
```
{reported_error[:1000]}
```

**REPRODUCED OUTPUT (from Docker execution):**
```
{reproduced_output[:1000]}
```

Analyze:
1. Is this the SAME error? (YES/NO/PARTIAL)
2. What elements match?
   - Error type (PermissionError, ValueError, etc.)
   - Error message similarity
   - Stack trace patterns
   - Affected component (sam build, sam local, etc.)
3. What's different?
   - File paths (expected - different environments)
   - Versions (note if significant)
   - Timestamps (ignore)
4. Confidence that this is the same bug (0-100%)

Return JSON:
{{
  "match_status": "YES|NO|PARTIAL",
  "confidence": 0.95,
  "error_type_match": true,
  "message_match": true,
  "component_match": true,
  "key_differences": ["path: /Users/x vs /workspace"],
  "reasoning": "Both show PermissionError on .aws-sam/build with errno 13...",
  "reproduction_confirmed": true
}}

IMPORTANT: Different file paths or timestamps are OK - focus on error TYPE and CONTEXT.
"""
        
        response = self.bedrock.invoke(
            prompt=prompt,
            max_tokens=400,
            temperature=0.0
        )
        
        result = parse_llm_json(response['text'], {
            'match_status': 'UNKNOWN',
            'confidence': 0.5,
            'reproduction_confirmed': False
        })
        
        return ErrorMatchResult(**result)
```

### 6.2 Matching Criteria

**Strong Match (confidence > 90%):**
- Same error type (PermissionError, ValueError, KeyError, etc.)
- Similar error message (ignore paths, versions)
- Same SAM component failing
- Similar stack trace structure

**Partial Match (confidence 60-90%):**
- Related error type (both permission issues)
- Same component failing
- Different specific message

**No Match (confidence < 60%):**
- Different error type
- Different component
- Unrelated failure

---

## 7. Phase 5: Docker Resource Management

### 7.1 Resource Limits

```python
DOCKER_LIMITS = {
    'memory': '2g',           # 2GB RAM
    'cpu_count': 2,           # 2 CPUs
    'timeout_seconds': 300,   # 5 minutes
    'network': 'bridge',      # Allow downloads
    'disk_size': '10g'        # 10GB storage
}
```

### 7.2 Cleanup Strategy

```python
class ResourceManager:
    """Manages Docker resources and cleanup"""
    
    def __init__(self):
        self.active_containers = set()
        self.active_images = set()
        self.working_dirs = set()
    
    def register_resources(self, container_id, image_name, working_dir):
        """Track resources for cleanup"""
        self.active_containers.add(container_id)
        self.active_images.add(image_name)
        self.working_dirs.add(working_dir)
    
    def cleanup_all(self):
        """Clean up all tracked resources"""
        # Stop containers
        for container_id in self.active_containers:
            try:
                container = docker_client.containers.get(container_id)
                container.stop(timeout=10)
                container.remove(force=True)
            except:
                pass
        
        # Remove images
        for image_name in self.active_images:
            try:
                docker_client.images.remove(image_name, force=True)
            except:
                pass
        
        # Delete directories
        for working_dir in self.working_dirs:
            try:
                shutil.rmtree(working_dir)
            except:
                pass
        
        # Clear sets
        self.active_containers.clear()
        self.active_images.clear()
        self.working_dirs.clear()
    
    def __del__(self):
        """Ensure cleanup on agent destruction"""
        self.cleanup_all()
```

---

## 8. Phase 6: Reproducer Agent Implementation

### 8.1 Agent Structure

```python
class ReproducerAgent(BaseAgent):
    """
    Reproducer Agent - Automatically reproduces bugs in Docker
    
    Workflow:
    1. Validate reproduction info is complete
    2. Extract template, code, versions
    3. Build Docker environment
    4. Execute reproduction
    5. Compare errors
    6. Generate report
    """
    
    def __init__(self, bedrock_client, config):
        super().__init__(bedrock_client, config)
        self.validator = ReproductionValidator()
        self.extractor = ReproductionExtractor()
        self.executor = DockerExecutor()
        self.error_matcher = ErrorMatcher(bedrock_client)
        self.resource_manager = ResourceManager()
    
    def _process(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main reproduction logic
        
        Args:
            context: Contains 'issue', 'classification', 'priority'
            
        Returns:
            Reproduction result
        """
        issue = context.get('issue')
        
        # Step 1: Validate
        validation = self.validator.validate(issue)
        
        if not validation.can_attempt_reproduction:
            return {
                'reproduction_attempted': False,
                'reason': 'Incomplete information',
                'missing_items': validation.missing_items,
                'completeness_score': validation.completeness_score
            }
        
        # Step 2: Extract assets
        assets = self.extractor.extract_all(issue)
        
        if not assets.template:
            return {
                'reproduction_attempted': False,
                'reason': 'Failed to extract template'
            }
        
        # Step 3: Create working directory
        working_dir = self._create_working_dir(issue.number, assets)
        self.resource_manager.working_dirs.add(working_dir)
        
        # Step 4: Build Docker image
        image_name = f"sam-reproducer-{issue.number}"
        dockerfile = generate_dockerfile(assets)
        
        # Write Dockerfile
        (working_dir / 'Dockerfile').write_text(dockerfile)
        
        build_success = self.executor.build_image(working_dir, image_name)
        if not build_success:
            return {
                'reproduction_attempted': True,
                'reproduction_success': False,
                'reason': 'Docker build failed'
            }
        
        self.resource_manager.active_images.add(image_name)
        
        # Step 5: Execute reproduction
        exec_result = self.executor.run_reproduction(
            image_name=image_name,
            command=assets.command,
            timeout=300
        )
        
        # Step 6: Extract error from output
        reproduced_error = self._extract_error_from_output(
            exec_result.stdout + exec_result.stderr
        )
        
        # Step 7: Compare errors with LLM
        reported_error = self._extract_reported_error(issue.body)
        
        match_result = self.error_matcher.compare_errors(
            reported_error=reported_error,
            reproduced_output=reproduced_error or exec_result.stdout
        )
        
        # Step 8: Cleanup
        self.resource_manager.cleanup_all()
        
        # Step 9: Return result
        return {
            'reproduction_attempted': True,
            'reproduction_success': match_result.reproduction_confirmed,
            'match_status': match_result.match_status,
            'confidence': match_result.confidence,
            'error_type_match': match_result.error_type_match,
            'reasoning': match_result.reasoning,
            'execution_result': {
                'exit_code': exec_result.exit_code,
                'duration': exec_result.duration,
                'timed_out': exec_result.timed_out
            },
            'reproduced_error': reproduced_error,
            'reported_error': reported_error[:500]
        }
```

---

## 9. Phase 7: Integration with Orchestrator

### 9.1 When to Run Reproducer

**Criteria:**
- Priority: P0 or P1 (critical bugs only)
- Has complete reproduction info (validation score >= 0.75)
- Classification: bug (not feature/question)
- Not a duplicate

**Orchestrator Integration:**

```python
# In agent_orchestrator.py

def process_issue(self, issue: Issue):
    # ... existing agents ...
    
    # After Code Investigator
    if (priority in ['P0', 'P1'] and 
        classification == 'bug' and 
        not is_duplicate):
        
        # Check if reproduction is feasible
        validation = self.reproducer.validator.validate(issue)
        
        if validation.can_attempt_reproduction:
            self.logger.info("🐳 [AGENT: Reproducer]")
            self.logger.info("├── Task: Reproduce issue in Docker")
            self.logger.info(f"├── Completeness: {validation.completeness_score:.0%}")
            
            try:
                repro_result = self.reproducer.execute(context)
                
                if repro_result.get('reproduction_success'):
                    self.logger.success("├── Result: ✓ Successfully reproduced")
                    self.logger.info(f"│   - Confidence: {repro_result['confidence']:.0%}")
                    self.logger.info(f"│   - Match: {repro_result['match_status']}")
                elif repro_result.get('reproduction_attempted'):
                    self.logger.warning("├── Result: ✗ Could not reproduce")
                    self.logger.info(f"│   - Reason: {repro_result.get('reason')}")
                else:
                    self.logger.info("├── Result: ⊘ Reproduction skipped")
                    self.logger.info(f"│   - Reason: {repro_result.get('reason')}")
                
                # Update context with reproduction data
                context['reproduction'] = repro_result
                
            except Exception as e:
                self.logger.error(f"├── Result: ❌ Reproduction failed: {e}")
```

---

## 10. Phase 8: Response Generation

### 10.1 Response Templates

**A. Successfully Reproduced:**
```markdown
## 🐳 Reproduction Verified

I successfully reproduced this issue in a clean Docker environment.

**Environment:**
- SAM CLI: 1.143.0
- Runtime: Python 3.13
- OS: Ubuntu 22.04 (Docker)
- Command: `sam build`

**Reproduced Error:**
```
PermissionError: [Errno 13] Permission denied: '/.aws-sam/build'
```

**Match Confidence:** 95%

**What Matched:**
- ✅ Error type: PermissionError
- ✅ Error code: Errno 13
- ✅ Component: sam build
- ✅ Path pattern: .aws-sam/build

**Root Cause Confirmed:**
Based on successful reproduction, the issue is in SAM CLI's build directory permissions handling...

[Technical analysis]
```

**B. Partial Reproduction:**
```markdown
## 🐳 Reproduction Attempted - Partial Match

I attempted reproduction and got a related but not identical error.

**Environment:**
- SAM CLI: 1.143.0
- Runtime: Python 3.13
- Command: `sam build`

**My Error:**
```
PermissionError: [Errno 13] Permission denied: '/.aws-sam/cache'
```

**Your Error:**
```
PermissionError: [Errno 13] Permission denied: '/.aws-sam/build'
```

**Match Confidence:** 75%

**Analysis:**
Same root cause (permission issue in .aws-sam directory) but different subdirectory. Likely same bug manifesting slightly differently based on...

[Analysis]
```

**C. Could Not Reproduce:**
```markdown
## 🐳 Reproduction Attempted - Could Not Replicate

I tried reproducing this in a clean Docker environment but couldn't replicate the error.

**Reproduction Attempt:**
- SAM CLI: 1.143.0
- Runtime: Python 3.13
- Command: `sam build`
- Result: ✅ Success (no error)

**Possible Reasons:**
1. Environment-specific (macOS vs Linux difference)
2. Fixed in SAM CLI 1.143.0 (if your version was older)
3. Missing configuration or dependency
4. Race condition or timing issue

**Questions:**
[Specific follow-up questions]
```

---

## 11. Phase 9: Error Handling & Edge Cases

### 11.1 Common Failure Scenarios

**1. Docker Build Fails**
```
Reason: Invalid base image, dependency issues
Response: Skip reproduction, report build failure
Action: Fall back to manual analysis
```

**2. Timeout**
```
Reason: `sam build` taking >5 minutes
Response: Report timeout, suggest optimization
Action: Don't mark as failed reproduction
```

**3. Different Error**
```
Reason: Environment differences
Response: Report what we got vs what was expected
Action: Provide both errors for comparison
```

**4. Success When Should Fail**
```
Reason: Bug might be fixed, or environment difference
Response: Report success, ask for clarification
Action: Request user to verify with their setup
```

**5. Missing Dependencies**
```
Reason: Issue doesn't include all required files
Response: List what's missing
Action: Request additional files
```

### 11.2 Safety Measures

```python
SAFETY_CONFIG = {
    # Timeouts
    'docker_build_timeout': 600,    # 10 minutes max for build
    'execution_timeout': 300,        # 5 minutes max for execution
    'total_agent_timeout': 900,      # 15 minutes total
    
    # Resource limits
    'max_memory': '2g',
    'max_cpus': 2,
    'max_disk': '10g',
    
    # Network
    'network_mode': 'bridge',        # Allow package downloads
    'dns': ['8.8.8.8'],             # Use Google DNS
    'no_internet_for_invoke': True,  # Disable for sam local invoke
    
    # Security
    'read_only_root': False,         # Need write for sam build
    'drop_capabilities': ['ALL'],    # Drop all Linux capabilities
    'security_opt': ['no-new-privileges'],
    
    # Cleanup
    'auto_cleanup': True,
    'max_failed_containers': 5,      # Stop if too many failures
}
```

---

## 12. Phase 10: Cost & Performance Analysis

### 12.1 Estimated Costs

**Time Costs:**
```
Docker build: 1-3 minutes
SAM execution: 0.5-2 minutes
Error matching: 3-5 seconds
Total: 2-6 minutes per reproduction
```

**Financial Costs:**
```
LLM calls:
- Error extraction: $0.002
- Error matching: $0.005
- Total: ~$0.007 per reproduction

Docker:
- No cost (runs locally)
- Uses local disk/CPU

Total: <$0.01 per reproduction
```

### 12.2 Performance Optimization

**Caching Strategy:**
```python
# Cache Docker base images
docker pull public.ecr.aws/sam/build-python3.13:latest

# Reuse images for same runtime/version combo
image_cache_key = f"{runtime}-{sam_version}"
if image_cache_key in cached_images:
    use_cached_image()
else:
    build_new_image()
```

**Parallel Execution:**
```
For batch processing:
- Build multiple Docker images in parallel
- Run reproductions concurrently
- Limit: 3 concurrent reproductions
```

---

## 13. Implementation Phases

### Phase 1: MVP (Week 1)
- [ ] Basic validation logic
- [ ] Template extraction
- [ ] Simple Dockerfile generation (Python only)
- [ ] Docker build and run
- [ ] Basic output capture
- [ ] Simple error matching (string comparison)

### Phase 2: Enhanced Matching (Week 2)
- [ ] LLM-based error comparison
- [ ] Confidence scoring
- [ ] Support for Node.js runtimes
- [ ] Lambda code extraction
- [ ] Dependency management
- [ ] Resource cleanup

### Phase 3: Advanced Features (Week 3)
- [ ] Support for `sam local invoke`
- [ ] Support for `sam local start-api`
- [ ] Multi-step reproductions
- [ ] Environment variable handling
- [ ] Orchestrator integration
- [ ] Comprehensive testing

---

## 14. Key Implementation Decisions

### 14.1 When to Run

**Automatic Trigger:**
- Priority: P0 or P1
- Classification: bug
- Completeness score: >= 75%
- Not duplicate

**Manual Trigger:**
- CLI flag: `--reproduce`
- Comment on issue: `/reproduce`
- For testing and validation

### 14.2 Security Considerations

**Docker Isolation:**
- No host filesystem access (except working dir)
- Limited network (only package downloads)
- No privileged mode
- Resource limits enforced
- Auto-cleanup after execution

**Code Execution Safety:**
- Only run SAM CLI commands (vetted)
- No arbitrary code execution
- No system modifications
- Isolated from host

### 14.3 Error Cases to Handle

1. **Template Parse Error:**
   - Invalid YAML syntax
   - Action: Report parsing error, request valid template

2. **Runtime Not Found:**
   - Unsupported runtime version
   - Action: Report unsupported runtime, list supported versions

3. **Docker Daemon Not Available:**
   - Docker not running
   - Action: Skip reproduction, log warning

4. **Build Timeout:**
   - Slow dependencies, large project
   - Action: Report timeout, don't mark as failure

5. **Network Issues:**
   - Can't download packages
   - Action: Report network error, suggest retry

---

## 15. Testing Strategy

### 15.1 Unit Tests

```python
# tests/test_reproducer.py

def test_validation():
    """Test information validation"""
    # Test with complete info
    # Test with missing template
    # Test with missing version
    # Test scoring logic

def test_extraction():
    """Test asset extraction"""
    # Test template extraction
    # Test version extraction
    # Test command extraction
    # Test code extraction

def test_error_matching():
    """Test LLM error matching"""
    # Test exact match
    # Test partial match
    # Test no match
    # Test with path differences
```

### 15.2 Integration Tests

```python
def test_full_reproduction():
    """Test end-to-end reproduction"""
    # Use known reproducible issue
    # Verify Docker build
    # Verify execution
    # Verify error matching
    # Verify cleanup

def test_resource_cleanup():
    """Test cleanup on success and failure"""
    # Verify containers removed
    # Verify images cleaned
    # Verify directories deleted
```

---

## 16. Monitoring & Observability

### 16.1 Metrics to Track

```python
REPRODUCER_METRICS = {
    'total_attempts': 0,
    'successful_reproductions': 0,
    'partial_reproductions': 0,
    'failed_reproductions': 0,
    'docker_build_failures': 0,
    'execution_timeouts': 0,
    'average_duration': 0.0,
    'average_confidence': 0.0,
    'cache_hit_rate': 0.0
}
```

### 16.2 Logging Strategy

```
INFO: Reproduction attempt started
INFO: Validation result (score: 85%)
INFO: Extracted template (120 lines)
INFO: Building Docker image
INFO: Executing: sam build
INFO: Exit code: 1
INFO: Error matching confidence: 95%
SUCCESS: Reproduction verified
```

---

## 17. Future Enhancements

### Phase 4 (Future)
- [ ] Screenshot capture for UI issues
- [ ] Performance benchmarking
- [ ] Automatic fix suggestions based on reproduction
- [ ] PR creation with fix
- [ ] Regression testing (verify fixes)

### Phase 5 (Advanced)
- [ ] Support for AWS resource requirements (S3, DynamoDB)
- [ ] Multi-environment reproduction (Linux, macOS, Windows)
- [ ] Bisect SAM versions to find regression
- [ ] Automatic minimal reproduction case generation

---

## 18. Dependencies

### New Dependencies to Add

```python
# requirements.txt additions
docker==7.0.0          # Docker SDK for Python
pyyaml==6.0.1         # YAML parsing
python-multipart==0.0.9  # For multipart data handling
```

---

## 19. Configuration

### 19.1 Environment Variables

```bash
# .env additions
DOCKER_HOST=unix:///var/run/docker.sock
REPRODUCER_ENABLED=true
REPRODUCER_MAX_DURATION=900
REPRODUCER_CLEANUP=true
REPRODUCER_CACHE_IMAGES=true
```

### 19.2 Agent Configuration

```python
# config/settings.py additions
REPRODUCER_CONFIG = {
    'enabled': True,
    'priorities': ['P0', 'P1'],  # Only run for critical issues
    'completeness_threshold': 0.75,
    'docker_timeout': 300,
    'max_concurrent': 1,  # Start with sequential
    'cache_images': True,
    'auto_cleanup': True
}
```

---

## 20. Success Criteria

### Minimum Viable Product (MVP)

**Must Have:**
- ✅ Validate reproduction completeness (>=75% score)
- ✅ Extract template.yaml from issues
- ✅ Build Docker environment (Python runtimes)
- ✅ Execute `sam build` command
- ✅ Capture output (stdout/stderr/exit code)
- ✅ Compare errors with LLM (>90% confidence)
- ✅ Clean up resources automatically

**Success Metrics:**
- 80%+ successful builds (when info is complete)
- 90%+ accurate error matching
- <5 minutes average execution time
- Zero resource leaks
- <$0.01 cost per reproduction

---

## 21. Risks & Mitigation

### Technical Risks

| Risk | Impact | Probability | Mitigation |
|------|--------|-------------|------------|
| Docker daemon unavailable | High | Low | Graceful fallback, clear error message |
| Resource exhaustion | Medium | Medium | Strict limits, cleanup, monitoring |
| Incompatible environments | Medium | High | Document limitations, support common cases |
| Long execution times | Low | Medium | Timeouts, async execution |
| False positives | Medium | Medium | High confidence threshold (>90%) |

### Operational Risks

| Risk | Impact | Probability | Mitigation |
|------|--------|-------------|------------|
| Disk space usage | Medium | Medium | Auto-cleanup, monitoring, limits |
| CPU/Memory usage | Low | Low | Resource limits per container |
| Network bandwidth | Low | Low | Cache base images, limit concurrent |

---

## 22. Rollout Strategy

### Stage 1: Internal Testing (Week 1)
- Test with 10 known reproducible issues
- Validate accuracy of error matching
- Tune timeout and resource limits
- Fix bugs

### Stage 2: Limited Release (Week 2)
- Enable for P0 issues only
- Manual trigger required
- Monitor closely
- Gather feedback

### Stage 3: Automatic (Week 3)
- Enable for P0 and P1 issues
- Automatic execution
- Full monitoring
- Performance optimization

---

## 23. Documentation Requirements

### For Users
- How reproduction works
- What information is needed
- How to interpret results
- Limitations and known issues

### For Maintainers
- How to enable/disable reproducer
- How to debug failed reproductions
- How to add support for new runtimes
- Resource management guide

---

## 24. Conclusion

The Reproducer Agent is a complex but high-value addition that will:

**Benefits:**
- ✅ Automatic verification of bug reports
- ✅ Faster issue confirmation
- ✅ Higher confidence in analysis
- ✅ Better quality control
- ✅ Reduced manual reproduction effort

**Challenges:**
- ⚠️ Docker dependency
- ⚠️ Environment differences
- ⚠️ Execution time (adds 2-6 minutes)
- ⚠️ Resource management complexity

**Recommendation:**
Proceed with phased implementation starting with MVP for Python runtimes and `sam build` command. Expand based on success and feedback.

**Estimated Timeline:**
- Week 1: MVP implementation and testing
- Week 2: Enhanced error matching and Node.js support
- Week 3: Orchestrator integration and deployment

**Total Effort:** 2-3 weeks full development + testing

---

**Status:** ✅ Design Complete - Ready for Implementation Approval  
**Next Step:** Review design, approve, then begin Phase 1 implementation
