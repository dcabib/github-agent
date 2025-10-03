"""
Base Agent class for all agents
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from loguru import logger
import time


class BaseAgent(ABC):
    """Base class for all agents"""
    
    def __init__(self, bedrock_client, config: Dict[str, Any]):
        """
        Initialize base agent
        
        Args:
            bedrock_client: Bedrock client instance (via Strands SDK)
            config: Agent configuration dictionary
        """
        self.bedrock = bedrock_client
        self.config = config
        self.logger = logger.bind(agent=self.__class__.__name__)
        self._cache: Dict[str, Any] = {}
    
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Main execution method
        
        Args:
            context: Input context with issue data
            
        Returns:
            Dictionary with agent output and metadata
        """
        start_time = time.time()
        
        try:
            self.logger.info(f"Starting {self.__class__.__name__} execution")
            
            # 1. Validate input
            self._validate_input(context)
            
            # 2. Check cache
            cache_key = self._get_cache_key(context)
            if cache_key in self._cache:
                self.logger.info("Cache hit - returning cached result")
                return self._cache[cache_key]
            
            # 3. Execute agent logic
            result = self._process(context)
            
            # 4. Validate output
            self._validate_output(result)
            
            # 5. Cache result
            if cache_key:
                self._cache[cache_key] = result
            
            # Add metadata
            result['agent_name'] = self.__class__.__name__
            result['success'] = True
            result['duration'] = time.time() - start_time
            result['cost'] = result.get('cost', 0.0)
            
            self.logger.success(
                f"{self.__class__.__name__} completed in {result['duration']:.2f}s"
            )
            
            return result
            
        except Exception as e:
            duration = time.time() - start_time
            self.logger.exception(f"{self.__class__.__name__} failed: {e}")
            return {
                'agent_name': self.__class__.__name__,
                'success': False,
                'error': str(e),
                'duration': duration,
                'cost': 0.0,
                'output': {}
            }
    
    def _validate_input(self, context: Dict[str, Any]) -> None:
        """
        Validate input context
        
        Args:
            context: Input context
            
        Raises:
            ValueError: If input is invalid
        """
        if not context:
            raise ValueError("Context cannot be empty")
        
        # Subclasses can override for specific validation
    
    def _validate_output(self, result: Dict[str, Any]) -> None:
        """
        Validate output result
        
        Args:
            result: Output result
            
        Raises:
            ValueError: If output is invalid
        """
        if not isinstance(result, dict):
            raise ValueError("Result must be a dictionary")
        
        # Subclasses can override for specific validation
    
    def _get_cache_key(self, context: Dict[str, Any]) -> Optional[str]:
        """
        Generate cache key from context
        
        Args:
            context: Input context
            
        Returns:
            Cache key string or None to disable caching
        """
        # Default: use issue number as cache key
        issue_number = context.get('issue_number')
        if issue_number:
            return f"{self.__class__.__name__}:{issue_number}"
        return None
    
    @abstractmethod
    def _process(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Agent-specific processing logic
        
        Args:
            context: Input context with issue data
            
        Returns:
            Dictionary with processing results
        """
        pass
