#!/usr/bin/env python3
"""
Index AWS SAM CLI Documentation into FAISS
One-time setup script to create documentation search index
"""

import sys
import os
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from loguru import logger
from clients.bedrock_client import BedrockClient
from clients.vector_store import VectorStore

# TODO: Add web scraping library
# import requests
# from bs4 import BeautifulSoup


def scrape_aws_sam_docs():
    """
    Scrape AWS SAM CLI documentation
    
    Sources:
    1. https://docs.aws.amazon.com/serverless-application-model/
    2. https://github.com/aws/aws-sam-cli/tree/develop/docs
    
    Returns:
        List of document sections with text and metadata
    """
    logger.info("Scraping AWS SAM CLI documentation...")
    
    docs = []
    
    # TODO: Implement scraping
    # Example structure:
    # docs = [
    #     {
    #         'title': 'SAM CLI Installation',
    #         'url': 'https://docs.aws.amazon.com/...',
    #         'text': 'To install SAM CLI...',
    #         'section': 'Getting Started'
    #     },
    #     ...
    # ]
    
    logger.warning("⚠️  Scraping not yet implemented - using placeholder")
    
    # Placeholder docs
    docs = [
        {
            'title': 'SAM CLI Commands',
            'url': 'https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/serverless-sam-cli-command-reference.html',
            'text': 'SAM CLI commands: init, build, deploy, local, validate, delete',
            'section': 'Command Reference'
        },
        {
            'title': 'SAM Template Specification',
            'url': 'https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-specification.html',
            'text': 'SAM template format and syntax for serverless applications',
            'section': 'Template Specification'
        }
    ]
    
    logger.info(f"Collected {len(docs)} documentation sections")
    return docs


def index_documentation():
    """Index documentation into FAISS"""
    logger.info("Starting documentation indexing...")
    
    # Initialize clients
    bedrock = BedrockClient()
    doc_store = VectorStore(store_path="data/documentation_index")
    
    # Scrape docs
    docs = scrape_aws_sam_docs()
    
    # Generate embeddings and add to index
    for i, doc in enumerate(docs):
        logger.info(f"Indexing {i+1}/{len(docs)}: {doc['title']}")
        
        # Generate embedding
        text = f"{doc['title']}\n\n{doc['text']}"
        embedding = bedrock.embed_text(text)
        
        # Add to vector store
        doc_store.add(
            issue_number=i,  # Use index as ID
            embedding=embedding,
            metadata={
                'title': doc['title'],
                'url': doc['url'],
                'section': doc['section'],
                'text_preview': doc['text'][:200]
            }
        )
    
    # Save index
    doc_store.save()
    
    logger.success(f"✅ Indexed {len(docs)} documentation sections")
    logger.info(f"Index saved to: data/documentation_index/")
    
    # Print stats
    stats = doc_store.get_stats()
    logger.info(f"Stats: {stats}")


def main():
    """Main entry point"""
    logger.add(sys.stderr, level="INFO")
    
    try:
        index_documentation()
        logger.success("✅ Documentation indexing completed!")
        return 0
    except Exception as e:
        logger.exception(f"❌ Error: {e}")
        return 1


if __name__ == '__main__':
    sys.exit(main())
