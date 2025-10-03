#!/usr/bin/env python3
"""
Populate FAISS vector store with GitHub issues
Run this script daily/weekly to keep the index updated
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests
import time
from loguru import logger
from clients.bedrock_client import BedrockClient
from clients.vector_store import VectorStore
from config.settings import settings


def fetch_all_issues(limit=1000):
    """Fetch recent open issues from GitHub"""
    logger.info(f"Fetching up to {limit} recent issues from GitHub...")
    
    issues = []
    base_url = f"https://api.github.com/repos/{settings.github_repo}/issues"
    
    params = {
        'state': 'open',
        'per_page': 100,
        'sort': 'updated',
        'direction': 'desc'
    }
    
    pages_needed = (limit // 100) + 1
    
    for page in range(1, pages_needed + 1):
        params['page'] = page
        logger.info(f"  Fetching page {page}/{pages_needed}...")
        
        try:
            response = requests.get(base_url, params=params)
            response.raise_for_status()
            
            page_issues = response.json()
            if not page_issues:
                break
            
            for item in page_issues:
                # Skip pull requests
                if 'pull_request' in item:
                    continue
                
                issues.append({
                    'number': item['number'],
                    'title': item['title'],
                    'body': item.get('body', ''),
                    'state': item['state'],
                    'created_at': item['created_at']
                })
                
                if len(issues) >= limit:
                    break
            
            if len(issues) >= limit:
                break
                
        except Exception as e:
            logger.error(f"Error fetching page {page}: {e}")
            break
    
    logger.success(f"Downloaded {len(issues)} issues from GitHub")
    return issues


def populate_vector_store(issues, vector_store, bedrock):
    """Generate embeddings and populate vector store"""
    logger.info(f"Generating embeddings for {len(issues)} issues...")
    logger.warning("This will take approximately 30-90 seconds...")
    
    start_time = time.time()
    
    for i, issue_data in enumerate(issues):
        if i % 50 == 0:
            elapsed = time.time() - start_time
            rate = i / elapsed if elapsed > 0 else 0
            remaining = (len(issues) - i) / rate if rate > 0 else 0
            logger.info(f"  Progress: {i}/{len(issues)} ({i/len(issues)*100:.0f}%) - ETA: {remaining/60:.1f} min")
        
        # Create text for embedding
        text = f"{issue_data['title']}\n\n{issue_data['body'][:500]}"
        
        try:
            # Generate embedding
            embedding = bedrock.embed_text(text)
            
            # Add to vector store
            vector_store.add(
                issue_data['number'],
                embedding,
                {
                    'title': issue_data['title'],
                    'state': issue_data['state'],
                    'created_at': issue_data['created_at'],
                    'repo': settings.github_repo
                }
            )
        except Exception as e:
            logger.error(f"Failed to embed issue #{issue_data['number']}: {e}")
            continue
    
    # Save to disk
    vector_store.save()
    
    elapsed = time.time() - start_time
    logger.success(f"✅ Populated vector store with {len(issues)} issues in {elapsed/60:.1f} minutes")
    logger.success(f"💾 Saved to: {vector_store.store_path}")


def main():
    """Main entry point"""
    logger.info("=" * 80)
    logger.info("GitHub Issues Vector Store Population Script")
    logger.info("=" * 80)
    
    # Initialize clients
    logger.info("Initializing clients...")
    bedrock = BedrockClient()
    vector_store = VectorStore()
    
    # Clear existing index to start fresh
    logger.warning("Clearing existing index...")
    vector_store.index.reset()
    vector_store.metadata = {}
    vector_store.index_to_issue = []
    
    # Fetch issues
    issues = fetch_all_issues(limit=1000)
    
    if not issues:
        logger.error("No issues fetched. Exiting.")
        return 1
    
    # Populate vector store
    populate_vector_store(issues, vector_store, bedrock)
    
    # Show stats
    stats = vector_store.get_stats()
    logger.info("")
    logger.info("📊 Final Stats:")
    logger.info(f"  Total vectors: {stats['total_vectors']}")
    logger.info(f"  Metadata entries: {stats['metadata_count']}")
    logger.info(f"  Index file: {stats['index_file']}")
    logger.info("")
    logger.success("✅ Vector store is ready for duplicate detection!")
    
    return 0


if __name__ == '__main__':
    sys.exit(main())
