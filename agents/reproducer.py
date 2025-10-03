"""
Reproducer Agent - Automatic bug reproduction in Docker
"""

import re
import json
import tempfile
import shutil
from pathlib import Path
from typing import Dict, Any, Optional, List
from pydantic import BaseModel
import docker
from agents.base import BaseAgent
from agents.json_utils import parse_llm_json


class ValidationResult(BaseModel):
    """Result from reproduction validation"""
    is_complete: bool
    completeness_score: float
    has_template: bool
    has_sam_version: bool
    has_runtime: bool
    has_command: bool
    has_error: bool
    has_lambda_code: bool
    missing_items: List[str]
    can_attempt_reproduction: bool


class ReproductionAssets(BaseModel):
    """Extracted assets for reproduction"""
    template: Optional[str] = None
    sam_version: Optional[str] = None
    runtime: Optional[str] = None
    command: Optional[str] = None
    lambda_code: Dict[str, str] = {}
    dependencies: Dict[str, str] = {}
    reported_error: Optional[str] = None


class ExecutionResult(BaseModel):
    """Result from Docker execution"""
    success: bool
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool
    duration: Optional[float] = None


class ErrorMatchResult(BaseModel):
    """Result from error matching"""
    match_status: str  # YES, NO, PARTIAL
    confidence: float
    error_type_match: bool
    message_match: bool
    component_match: bool
    key_differences: List[str]
    reasoning: str
    reproduction_confirmed: bool


class ReproductionValidator:
    """Validates if issue has complete reproduction info"""
    
    def validate(self, issue) -> ValidationResult:
        """Validate if issue has enough info for reproduction"""
        body = issue.body or ''
        
        has_template = self._check_template(body)
        has_sam_version = self._check_sam_version(body)
        has_runtime = self._check_runtime(body)
        has_command = self._check_command(body)
        has_error = self._check_error(body)
        has_lambda_code = self._check_lambda_code(body)
        
        # Calculate completeness score
        required = [has_template, has_sam_version, has_command, has_error]
        score = sum(required) / len(required)
        
        # Determine missing items
        missing = []
        if not has_template:
            missing.append('template.yaml')
        if not has_sam_version:
            missing.append('SAM CLI version')
        if not has_command:
            missing.append('SAM command to run')
        if not has_error:
            missing.append('Error output')
        
        return ValidationResult(
            is_complete=(score == 1.0),
            completeness_score=score,
            has_template=has_template,
            has_sam_version=has_sam_version,
            has_runtime=has_runtime,
            has_command=has_command,
            has_error=has_error,
            has_lambda_code=has_lambda_code,
            missing_items=missing,
            can_attempt_reproduction=(score >= 0.75)
        )
    
    def _check_template(self, body: str) -> bool:
        """Check if template.yaml is provided"""
        return 'AWSTemplateFormatVersion' in body or 'template.yaml' in body.lower()
    
    def _check_sam_version(self, body: str) -> bool:
        """Check if SAM version is provided"""
        patterns = [
            r'SAM CLI,?\s*version\s+\d+\.\d+\.\d+',
            r'"version":\s*"\d+\.\d+\.\d+"'
        ]
        return any(re.search(p, body, re.IGNORECASE) for p in patterns)
    
    def _check_runtime(self, body: str) -> bool:
        """Check if runtime is mentioned"""
        runtimes = ['python3', 'nodejs', 'java', 'go', 'dotnet', 'ruby']
        return any(runtime in body.lower() for runtime in runtimes)
    
    def _check_command(self, body: str) -> bool:
        """Check if SAM command is provided"""
        sam_commands = ['sam build', 'sam local', 'sam deploy', 'sam validate']
        return any(cmd in body.lower() for cmd in sam_commands)
    
    def _check_error(self, body: str) -> bool:
        """Check if error output is provided"""
        error_indicators = ['error', 'exception', 'traceback', 'failed']
        return any(indicator in body.lower() for indicator in error_indicators)
    
    def _check_lambda_code(self, body: str) -> bool:
        """Check if Lambda code is provided"""
        return '```python' in body or '```javascript' in body or '```js' in body


class ReproductionExtractor:
    """Extracts reproduction assets from issue body"""
    
    def extract_all(self, issue) -> ReproductionAssets:
        """Extract all reproduction assets"""
        body = issue.body or ''
        
        return ReproductionAssets(
            template=self.extract_template(body),
            sam_version=self.extract_sam_version(body),
            runtime=self.extract_runtime(body),
            command=self.extract_command(body),
            lambda_code=self.extract_lambda_code(body),
            dependencies=self.extract_dependencies(body),
            reported_error=self.extract_reported_error(body)
        )
    
    def extract_template(self, body: str) -> Optional[str]:
        """Extract template.yaml from code blocks"""
        # Try YAML blocks
        yaml_blocks = re.findall(r'```ya?ml\n(.*?)\n```', body, re.DOTALL)
        for block in yaml_blocks:
            if 'AWSTemplateFormatVersion' in block or 'AWS::Serverless' in block:
                return block.strip()
        
        # Try text blocks labeled as template
        if 'template.yaml' in body.lower():
            text_blocks = re.findall(r'```\n(.*?)\n```', body, re.DOTALL)
            for block in text_blocks:
                if 'AWSTemplateFormatVersion' in block:
                    return block.strip()
        
        return None
    
    def extract_sam_version(self, body: str) -> Optional[str]:
        """Extract SAM CLI version"""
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
    
    def extract_runtime(self, body: str) -> Optional[str]:
        """Extract runtime from body or template"""
        # Common patterns
        patterns = [
            r'Runtime:\s+(python\d+\.\d+|nodejs\d+\.x|go\d+\.x|java\d+)',
            r'runtime:\s+(python\d+\.\d+|nodejs\d+\.x)',
            r'Python\s+(\d+\.\d+\.\d+)',
            r'Node\.js\s+(\d+\.x)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, body, re.IGNORECASE)
            if match:
                version = match.group(1)
                # Normalize
                if version.startswith('3.'):
                    return f'python{version}'
                return version.lower()
        
        return 'python3.13'  # Default
    
    def extract_command(self, body: str) -> Optional[str]:
        """Extract SAM command to run"""
        patterns = [
            r'\$\s+(sam\s+[^\n]+)',
            r'`(sam\s+[^`]+)`',
            r'Command:\s*(sam\s+[^\n]+)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, body, re.IGNORECASE)
            if match:
                cmd = match.group(1).strip()
                # Clean up command
                cmd = cmd.replace('\\', '')
                return cmd
        
        return 'sam build'  # Default
    
    def extract_lambda_code(self, body: str) -> Dict[str, str]:
        """Extract Lambda code from code blocks"""
        code_files = {}
        
        # Python
        python_blocks = re.findall(r'```python\n(.*?)\n```', body, re.DOTALL)
        if python_blocks:
            code_files['lambda_function.py'] = python_blocks[0]
        
        # JavaScript
        js_blocks = re.findall(r'```(?:javascript|js)\n(.*?)\n```', body, re.DOTALL)
        if js_blocks:
            code_files['index.js'] = js_blocks[0]
        
        return code_files
    
    def extract_dependencies(self, body: str) -> Dict[str, str]:
        """Extract dependency files"""
        deps = {}
        
        # requirements.txt
        if 'requirements.txt' in body.lower():
            req_match = re.search(r'```(?:txt)?\n([^`]*?(?:requests|boto3|flask)[^`]*?)\n```', body, re.DOTALL)
            if req_match:
                deps['requirements.txt'] = req_match.group(1).strip()
        
        # package.json
        if 'package.json' in body.lower():
            pkg_match = re.search(r'```json\n(\{[^`]*?"dependencies"[^`]*?\})\n```', body, re.DOTALL)
            if pkg_match:
                deps['package.json'] = pkg_match.group(1).strip()
        
        return deps
    
    def extract_reported_error(self, body: str) -> Optional[str]:
        """Extract the reported error message"""
        # Look for error in code blocks
        error_blocks = re.findall(r'```[^\n]*\n(.*?(?:Error|Exception|Traceback).*?)\n```', body, re.DOTALL)
        if error_blocks:
            return error_blocks[0][:1000]
        
        # Look for error in plain text
        error_lines = []
        for line in body.split('\n'):
            if any(word in line.lower() for word in ['error', 'exception', 'failed', 'traceback']):
                error_lines.append(line)
        
        if error_lines:
            return '\n'.join(error_lines[:10])
        
        return None


class DockerExecutor:
    """Handles Docker container execution"""
    
    def __init__(self):
        try:
            self.client = docker.from_env()
            self.available = True
        except Exception as e:
            self.client = None
            self.available = False
    
    def build_image(self, working_dir: Path, image_name: str) -> bool:
        """Build Docker image"""
        if not self.available:
            return False
        
        try:
            self.client.images.build(
                path=str(working_dir),
                tag=image_name,
                rm=True,
                forcerm=True
            )
            return True
        except Exception as e:
            return False
    
    def run_reproduction(
        self,
        image_name: str,
        command: str,
        timeout: int = 300
    ) -> ExecutionResult:
        """Run SAM command in container"""
        if not self.available:
            return ExecutionResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr="Docker not available",
                timed_out=False
            )
        
        try:
            container = self.client.containers.run(
                image=image_name,
                command=command,
                detach=True,
                mem_limit='2g',
                cpu_count=2,
                environment={
                    'AWS_ACCESS_KEY_ID': 'mock',
                    'AWS_SECRET_ACCESS_KEY': 'mock',
                    'AWS_DEFAULT_REGION': 'us-east-1'
                },
                remove=True
            )
            
            # Wait with timeout
            result = container.wait(timeout=timeout)
            logs = container.logs().decode('utf-8', errors='replace')
            
            return ExecutionResult(
                success=(result['StatusCode'] == 0),
                exit_code=result['StatusCode'],
                stdout=logs,
                stderr="",
                timed_out=False
            )
            
        except Exception as e:
            return ExecutionResult(
                success=False,
                exit_code=-1,
                stdout="",
                stderr=str(e),
                timed_out='timeout' in str(e).lower()
            )


class ErrorMatcher:
    """Compares reported vs reproduced errors using LLM"""
    
    def __init__(self, bedrock_client):
        self.bedrock = bedrock_client
    
    def compare_errors(
        self,
        reported_error: str,
        reproduced_output: str
    ) -> ErrorMatchResult:
        """Use LLM to compare errors"""
        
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
4. Confidence that this is the same bug (0-1.0)

Return JSON:
{{
  "match_status": "YES|NO|PARTIAL",
  "confidence": 0.95,
  "error_type_match": true,
  "message_match": true,
  "component_match": true,
  "key_differences": ["path differences"],
  "reasoning": "Both show PermissionError...",
  "reproduction_confirmed": true
}}

IMPORTANT: Different file paths or timestamps are OK - focus on error TYPE and CONTEXT.
"""
        
        try:
            response = self.bedrock.invoke(
                prompt=prompt,
                max_tokens=400,
                temperature=0.0
            )
            
            result = parse_llm_json(response['text'], {
                'match_status': 'UNKNOWN',
                'confidence': 0.5,
                'error_type_match': False,
                'message_match': False,
                'component_match': False,
                'key_differences': [],
                'reasoning': 'Failed to parse LLM response',
                'reproduction_confirmed': False
            })
            
            return ErrorMatchResult(**result)
            
        except Exception as e:
            return ErrorMatchResult(
                match_status='ERROR',
                confidence=0.0,
                error_type_match=False,
                message_match=False,
                component_match=False,
                key_differences=[],
                reasoning=f'Error matching failed: {e}',
                reproduction_confirmed=False
            )


class ResourceManager:
    """Manages Docker resources and cleanup"""
    
    def __init__(self):
        self.active_images = set()
        self.working_dirs = set()
        try:
            self.docker_client = docker.from_env()
            self.available = True
        except:
            self.docker_client = None
            self.available = False
    
    def register_image(self, image_name: str):
        """Track image for cleanup"""
        self.active_images.add(image_name)
    
    def register_workdir(self, path: Path):
        """Track working directory for cleanup"""
        self.working_dirs.add(path)
    
    def cleanup_all(self):
        """Clean up all resources"""
        # Remove images
        if self.available:
            for image_name in list(self.active_images):
                try:
                    self.docker_client.images.remove(image_name, force=True)
                    self.active_images.remove(image_name)
                except:
                    pass
        
        # Remove directories
        for working_dir in list(self.working_dirs):
            try:
                if working_dir.exists():
                    shutil.rmtree(working_dir)
                self.working_dirs.remove(working_dir)
            except:
                pass


class ReproducerAgent(BaseAgent):
    """
    Reproducer Agent - Automatically reproduces bugs in Docker
    
    MVP Features:
    - Validates reproduction completeness
    - Extracts template and code
    - Builds Docker environment
    - Executes SAM commands
    - Compares errors with LLM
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
        
        if not issue:
            raise ValueError("Issue not provided in context")
        
        self.logger.info("Starting reproduction attempt...")
        
        # Step 1: Validate completeness
        self.logger.info("Step 1: Validating reproduction information...")
        validation = self.validator.validate(issue)
        
        self.logger.info(f"  Completeness score: {validation.completeness_score:.0%}")
        
        if not validation.can_attempt_reproduction:
            self.logger.warning(f"  Cannot attempt: Missing {', '.join(validation.missing_items)}")
            return {
                'reproduction_attempted': False,
                'reason': 'Incomplete information',
                'missing_items': validation.missing_items,
                'completeness_score': validation.completeness_score,
                'cost': 0.0
            }
        
        # Step 2: Check Docker availability
        if not self.executor.available:
            self.logger.warning("  Docker not available - skipping reproduction")
            return {
                'reproduction_attempted': False,
                'reason': 'Docker daemon not available',
                'completeness_score': validation.completeness_score,
                'cost': 0.0
            }
        
        # Step 3: Extract assets
        self.logger.info("Step 2: Extracting reproduction assets...")
        assets = self.extractor.extract_all(issue)
        
        if not assets.template:
            self.logger.error("  Failed to extract template")
            return {
                'reproduction_attempted': False,
                'reason': 'Could not extract template from issue',
                'cost': 0.0
            }
        
        self.logger.info(f"  Template: {len(assets.template)} chars")
        self.logger.info(f"  SAM version: {assets.sam_version}")
        self.logger.info(f"  Runtime: {assets.runtime}")
        self.logger.info(f"  Command: {assets.command}")
        
        # Step 4: Create working directory
        self.logger.info("Step 3: Creating working directory...")
        working_dir = Path(tempfile.mkdtemp(prefix=f'sam-reproducer-{issue.number}-'))
        self.resource_manager.register_workdir(working_dir)
        
        # Write template
        (working_dir / 'template.yaml').write_text(assets.template)
        
        # Write Lambda code if provided
        for filename, content in assets.lambda_code.items():
            (working_dir / filename).write_text(content)
        
        # Write dependencies if provided
        for filename, content in assets.dependencies.items():
            (working_dir / filename).write_text(content)
        
        # Generate Dockerfile
        dockerfile = self._generate_dockerfile(assets)
        (working_dir / 'Dockerfile').write_text(dockerfile)
        
        self.logger.info(f"  Working dir: {working_dir}")
        
        # Step 5: Build Docker image
        self.logger.info("Step 4: Building Docker image...")
        image_name = f"sam-reproducer-{issue.number}"
        self.resource_manager.register_image(image_name)
        
        build_success = self.executor.build_image(working_dir, image_name)
        
        if not build_success:
            self.logger.error("  Docker build failed")
            self.resource_manager.cleanup_all()
            return {
                'reproduction_attempted': True,
                'reproduction_success': False,
                'reason': 'Docker build failed',
                'cost': 0.0
            }
        
        self.logger.success("  Docker image built successfully")
        
        # Step 6: Execute reproduction
        self.logger.info(f"Step 5: Executing: {assets.command}")
        exec_result = self.executor.run_reproduction(
            image_name=image_name,
            command=assets.command,
            timeout=300
        )
        
        self.logger.info(f"  Exit code: {exec_result.exit_code}")
        self.logger.info(f"  Output: {len(exec_result.stdout)} chars")
        
        # Step 7: Compare errors
        self.logger.info("Step 6: Comparing errors...")
        
        match_result = self.error_matcher.compare_errors(
            reported_error=assets.reported_error or "No error extracted",
            reproduced_output=exec_result.stdout + exec_result.stderr
        )
        
        self.logger.info(f"  Match status: {match_result.match_status}")
        self.logger.info(f"  Confidence: {match_result.confidence:.0%}")
        
        # Step 8: Cleanup
        self.logger.info("Step 7: Cleaning up resources...")
        self.resource_manager.cleanup_all()
        
        # Return result
        return {
            'reproduction_attempted': True,
            'reproduction_success': match_result.reproduction_confirmed,
            'match_status': match_result.match_status,
            'confidence': match_result.confidence,
            'error_type_match': match_result.error_type_match,
            'message_match': match_result.message_match,
            'reasoning': match_result.reasoning,
            'execution_result': {
                'exit_code': exec_result.exit_code,
                'success': exec_result.success,
                'timed_out': exec_result.timed_out,
                'output_length': len(exec_result.stdout)
            },
            'reproduced_error': exec_result.stdout[:500],
            'reported_error': assets.reported_error[:500] if assets.reported_error else None,
            'cost': 0.007  # Estimated cost for error matching
        }
    
    def _generate_dockerfile(self, assets: ReproductionAssets) -> str:
        """Generate Dockerfile based on assets"""
        
        # Determine base image
        runtime = assets.runtime or 'python3.13'
        
        # Normalize runtime for Docker image
        if runtime.startswith('python'):
            base_image = f"public.ecr.aws/sam/build-{runtime}:latest"
        elif runtime.startswith('nodejs'):
            base_image = f"public.ecr.aws/sam/build-{runtime}:latest"
        else:
            base_image = "public.ecr.aws/sam/build-python3.13:latest"
        
        dockerfile = f"""FROM {base_image}

WORKDIR /workspace

# Copy all files
COPY . /workspace/

# Set mock AWS credentials
ENV AWS_ACCESS_KEY_ID=mock
ENV AWS_SECRET_ACCESS_KEY=mock
ENV AWS_DEFAULT_REGION=us-east-1

# Default command
CMD ["{assets.command}"]
"""
        
        return dockerfile


class ReproducerAgentV1(ReproducerAgent):
    """
    MVP implementation of Reproducer Agent
    
    Limitations:
    - Python runtimes only
    - sam build command only
    - Basic error matching
    - No network isolation
    """
    pass
