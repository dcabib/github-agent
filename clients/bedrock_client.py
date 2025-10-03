"""
Bedrock client using AWS Strands Agents SDK
"""

from typing import Dict, Any, Optional
import boto3
import time
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from botocore.exceptions import ClientError
from config.settings import settings


class BedrockClient:
    """
    Bedrock client wrapper using AWS Strands Agents SDK
    
    Note: This is a placeholder for Strands SDK integration.
    Full implementation will use: from strands_agents_sdk import Agent, BedrockModel
    """
    
    def __init__(self):
        """Initialize Bedrock client"""
        self.logger = logger.bind(client="BedrockClient")
        
        # Initialize boto3 client using AWS credential chain
        # This automatically uses AWS CLI profile configuration
        session_kwargs = {'region_name': settings.aws_region}
        if settings.aws_profile:
            session_kwargs['profile_name'] = settings.aws_profile
        
        try:
            session = boto3.Session(**session_kwargs)
            self.client = session.client('bedrock-runtime')
        except Exception as e:
            self.logger.error(f"Failed to initialize AWS session: {e}")
            self.logger.info(f"Attempted profile: {session_kwargs.get('profile_name', 'default')}")
            self.logger.info("Available profiles: Check ~/.aws/config")
            raise
        
        self.model_id = settings.bedrock_model_id
        self.logger.info(f"Initialized Bedrock client with model: {self.model_id}")
        self.logger.info(f"Using AWS profile: {settings.aws_profile or 'default'}")
    
    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type(ClientError),
        reraise=True
    )
    def invoke(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 2000,
        temperature: float = 0.0
    ) -> Dict[str, Any]:
        """
        Invoke Bedrock model with exponential backoff retry
        
        Automatically retries on ClientError (including ThrottlingException):
        - Up to 5 attempts
        - Exponential backoff: 2s, 4s, 8s, 16s, 30s
        
        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            max_tokens: Maximum tokens to generate
            temperature: Temperature for generation (0.0 = deterministic)
            
        Returns:
            Dictionary with response text and metadata
        """
        try:
            self.logger.debug(f"Invoking model with prompt length: {len(prompt)}")
            
            # Construct messages
            messages = [{"role": "user", "content": prompt}]
            
            # Prepare request
            import json
            request_body = {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": messages
            }
            
            if system_prompt:
                request_body["system"] = system_prompt
            
            # Invoke model
            response = self.client.invoke_model(
                modelId=self.model_id,
                body=json.dumps(request_body)
            )
            
            # Parse response
            response_body = json.loads(response['body'].read())
            
            # Calculate cost (approximate)
            input_tokens = response_body.get('usage', {}).get('input_tokens', 0)
            output_tokens = response_body.get('usage', {}).get('output_tokens', 0)
            
            # Claude Sonnet 4.5 pricing: $3/1M input, $15/1M output
            cost = (input_tokens / 1_000_000 * 3.0) + (output_tokens / 1_000_000 * 15.0)
            
            result = {
                'text': response_body['content'][0]['text'],
                'input_tokens': input_tokens,
                'output_tokens': output_tokens,
                'cost': cost,
                'model_id': self.model_id
            }
            
            self.logger.debug(
                f"Response received: {output_tokens} tokens, cost: ${cost:.4f}"
            )
            
            return result
            
        except Exception as e:
            # Log error without full traceback (use debug for traceback)
            self.logger.error(f"Bedrock invocation failed: {e}")
            self.logger.debug(f"Full traceback:", exc_info=True)
            raise
    
    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type(ClientError),
        reraise=True
    )
    def embed_text(self, text: str) -> list:
        """
        Generate embeddings for text using Titan with exponential backoff retry
        
        Automatically retries on ClientError (including ThrottlingException):
        - Up to 5 attempts
        - Exponential backoff: 2s, 4s, 8s, 16s, 30s
        
        Args:
            text: Text to embed
            
        Returns:
            List of embedding values (1536 dimensions)
        """
        try:
            self.logger.debug(f"Generating embedding for text length: {len(text)}")
            
            # Use Titan Embeddings
            import json
            request_body = {'inputText': text}
            
            response = self.client.invoke_model(
                modelId='amazon.titan-embed-text-v1',
                body=json.dumps(request_body)
            )
            
            response_body = json.loads(response['body'].read())
            embedding = response_body['embedding']
            
            self.logger.debug(f"Generated {len(embedding)}-dimensional embedding")
            
            return embedding
            
        except Exception as e:
            # Log error without full traceback (use debug for traceback)
            self.logger.error(f"Embedding generation failed: {e}")
            self.logger.debug(f"Full traceback:", exc_info=True)
            raise


# TODO: Full Strands SDK integration
# from strands_agents_sdk import Agent, BedrockModel
#
# class StrandsBedrockClient:
#     """Bedrock client using Strands SDK"""
#     
#     def __init__(self):
#         self.model = BedrockModel(
#             model_id=settings.bedrock_model_id,
#             region=settings.aws_region
#         )
#     
#     def create_agent(self, name: str, instructions: str):
#         return Agent(
#             name=name,
#             model=self.model,
#             instructions=instructions
#         )
