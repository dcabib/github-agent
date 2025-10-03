"""
Duplicate Detector Agent - Semantic similarity search
"""

import json
from typing import Dict, Any, List
from agents.base import BaseAgent
from config.settings import settings


class DuplicateDetectorAgent(BaseAgent):
    """
    Duplicate detector using FAISS semantic search
    
    Identifies similar/duplicate issues based on semantic similarity
    """
    
    def __init__(self, bedrock_client, config: Dict[str, Any], vector_store):
        """
        Initialize duplicate detector
        
        Args:
            bedrock_client: Bedrock client
            config: Agent config
            vector_store: VectorStore instance
        """
        super().__init__(bedrock_client, config)
        self.vector_store = vector_store
        self.threshold_duplicate = settings.duplicate_threshold
        self.max_results = settings.max_similar_issues
    
    def _process(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Search for duplicate/similar issues using local FAISS store
        
        Args:
            context: Contains 'issue' with Issue model
            
        Returns:
            Duplicate detection result
        """
        issue = context.get('issue')
        if not issue:
            raise ValueError("Issue not provided in context")
        
        # Check vector store status
        total_issues = self.vector_store.index.ntotal if hasattr(self.vector_store.index, 'ntotal') else 0
        self.logger.info(f"Vector store contains {total_issues} issues")
        
        if total_issues == 0:
            self.logger.warning("Vector store is empty! Run: python scripts/populate_issues_index.py")
            return {
                'is_duplicate': False,
                'similar_issues': [],
                'duplicates': [],
                'related': [],
                'recommendation': 'mark_unique',
                'cost': 0.0,
                'embedding': []
            }
        
        # Combine title and body for embedding
        text = f"{issue.title}\n\n{issue.body or ''}"
        
        # Generate embedding
        self.logger.info(f"Generating embedding for issue #{issue.number}")
        embedding = self.bedrock.embed_text(text[:2000])
        
        # Search vector store
        self.logger.info(f"Searching {total_issues} issues in vector store...")
        all_results = self.vector_store.search(embedding, k=10)
        
        # DEBUG: Show what vector store actually returned
        self.logger.info(f"DEBUG: Vector store returned {len(all_results)} results:")
        for r in all_results:
            self.logger.info(f"  - #{r.get('issue_number', 'N/A')}: similarity={r.get('similarity', 0):.3f}, title='{r.get('title', 'N/A')[:50]}'")
        
        # Filter out current issue
        similar = [s for s in all_results if s.get('issue_number') != issue.number][:self.max_results]
        
        self.logger.info(f"After filtering current issue: {len(similar)} remaining")
        
        # Filter by threshold
        above_threshold = [s for s in similar if s.get('similarity', 0) >= 0.70]
        
        self.logger.info(f"After 70% threshold: {len(above_threshold)} relevant")
        
        # Log search evidence
        if above_threshold:
            self.logger.info(f"Search Evidence: Found {len(above_threshold)} relevant issues")
            for i, result in enumerate(above_threshold[:5], 1):
                self.logger.info(f"  {i}. #{result['issue_number']} ({result['similarity']:.0%}) - '{result['title'][:60]}'")
        else:
            self.logger.warning("No issues above 70% similarity threshold")
        
        similar = above_threshold
        
        # Classify relationships
        duplicates = [s for s in similar if s['similarity'] >= 0.85]
        related = [s for s in similar if 0.70 <= s['similarity'] < 0.85]
        
        if duplicates:
            self.logger.warning(f"Duplicates found: {len(duplicates)} issues above 85% threshold")
        elif related:
            self.logger.info(f"Related issues: {len(related)} between 70-85% similarity")
        else:
            self.logger.info("No similar issues above 70% threshold")
        
        # Determine if this is a duplicate
        is_duplicate = len(duplicates) > 0
        
        # LLM validation for high-confidence duplicates
        if duplicates:
            validated = self._validate_duplicates(issue, duplicates)
            is_duplicate = validated['is_duplicate']
        
        return {
            'is_duplicate': is_duplicate,
            'similar_issues': similar,
            'duplicates': duplicates,
            'related': related,
            'recommendation': self._get_recommendation(is_duplicate, duplicates, related),
            'cost': 0.00002,  # Embedding cost negligible
            'embedding': embedding  # Store for later indexing
        }
    
    def _validate_duplicates(self, issue, duplicates: List[Dict]) -> Dict[str, Any]:
        """
        Use LLM to validate if issues are true duplicates
        
        Args:
            issue: Current issue
            duplicates: List of potential duplicates
            
        Returns:
            Validation result
        """
        try:
            # Build validation prompt with few-shot examples
            prompt = f"""Check if this is a duplicate. Be honest like you're doing issue triage with the team.

Few-shot examples:

Example 1:
Current: "sam deploy fails with InvalidParameterException"
Similar: "sam deploy throws InvalidParameter on template"
→ True duplicate: "Yeah, these are the same issue - both hitting that InvalidParameter bug in deploy."

Example 2:
Current: "Add TypeScript support"
Similar: "Feature request: Node.js 18 runtime"
→ Not duplicate: "Related but different - one wants TypeScript, other wants Node 18. Close but not the same ask."

Example 3:
Current: "sam local crashes on Windows"
Similar: "Local invoke not working on Windows"
→ True duplicate: "Definitely the same issue - both about sam local failing on Windows. Should close as dup."

Now check this one:

Current Issue #{issue.number}: {issue.title}
Description: {issue.body[:500] if issue.body else 'None'}

Potential duplicates:
"""
            for dup in duplicates[:3]:
                prompt += f"\n- #{dup['issue_number']}: {dup['title']} ({dup['similarity']:.0%} match)"
            
            prompt += """

Are any true duplicates (same underlying issue)?

Return JSON:
{
  "is_duplicate": true/false,
  "reason": "Technical reasoning",
  "dev_note": "Casual take - are they really the same or just similar?"
}"""
            
            response = self.bedrock.invoke(prompt, max_tokens=200)
            result = json.loads(response['text'])
            
            return result
            
        except Exception as e:
            self.logger.warning(f"LLM validation failed: {e}, using similarity threshold")
            return {'is_duplicate': True, 'reason': 'High similarity score', 'dev_note': 'Auto-detected based on similarity'}
    
    def _build_runtime_index(self, current_issue) -> Dict[str, Any]:
        """
        Build FAISS index at runtime by fetching recent issues
        
        Args:
            current_issue: Current issue being analyzed
            
        Returns:
            Dict with faiss_index, issues list, and embeddings
        """
        import requests
        import faiss
        import numpy as np
        
        try:
            self.logger.info("Fetching recent issues from GitHub API...")
            
            issues = []
            embeddings = []
            
            # Fetch 1000 most recent open issues
            base_url = "https://api.github.com/repos/aws/aws-sam-cli/issues"
            params = {
                'state': 'open',
                'per_page': 100,  # Max per page
                'sort': 'updated',
                'direction': 'desc'
            }
            
            # Fetch 10 pages = 1000 issues
            for page in range(1, 11):
                params['page'] = page
                self.logger.info(f"  Fetching page {page}/10...")
                
                response = requests.get(base_url, params=params)
                response.raise_for_status()
                
                page_issues = response.json()
                if not page_issues:
                    break
                
                for item in page_issues:
                    # Skip pull requests (they appear in issues API)
                    if 'pull_request' in item:
                        continue
                    
                    issues.append({
                        'number': item['number'],
                        'title': item['title'],
                        'body': item.get('body', ''),
                        'state': item['state']
                    })
            
            self.logger.info(f"Downloaded {len(issues)} issues from GitHub")
            
            # Generate embeddings for all issues
            self.logger.info("Generating embeddings (this may take 30-60 seconds)...")
            for i, issue_data in enumerate(issues):
                if i % 100 == 0 and i > 0:
                    self.logger.info(f"  Embedded {i}/{len(issues)} issues...")
                
                text = f"{issue_data['title']}\n\n{issue_data['body'][:500]}"
                emb = self.bedrock.embed_text(text)
                embeddings.append(emb)
            
            self.logger.info(f"Generated {len(embeddings)} embeddings")
            
            # Build FAISS index
            if embeddings:
                dimension = len(embeddings[0])
                faiss_index = faiss.IndexFlatIP(dimension)
                
                # Add all vectors
                vectors = np.array(embeddings, dtype=np.float32)
                faiss.normalize_L2(vectors)  # Normalize for cosine similarity
                faiss_index.add(vectors)
                
                self.logger.info(f"Built FAISS index with {faiss_index.ntotal} vectors")
            else:
                faiss_index = None
            
            return {
                'faiss_index': faiss_index,
                'issues': issues,
                'embeddings': embeddings
            }
            
        except Exception as e:
            self.logger.error(f"Failed to build runtime index: {e}")
            return {
                'faiss_index': None,
                'issues': [],
                'embeddings': []
            }
    
    def _search_faiss_index(self, faiss_index, issues_list, query_embedding, current_issue_number) -> List[Dict]:
        """
        Search FAISS index for similar issues
        
        Args:
            faiss_index: FAISS index object
            issues_list: List of issue dicts
            query_embedding: Query vector
            current_issue_number: Current issue number to exclude
            
        Returns:
            List of similar issues with scores
        """
        import numpy as np
        import faiss as faiss_lib
        
        try:
            if not faiss_index or faiss_index.ntotal == 0:
                self.logger.warning("FAISS index is empty")
                return []
            
            # Prepare query
            query_vector = np.array([query_embedding], dtype=np.float32)
            faiss_lib.normalize_L2(query_vector)
            
            # Search
            k = min(10, faiss_index.ntotal)
            distances, indices = faiss_index.search(query_vector, k)
            
            # Convert to results
            results = []
            for idx, similarity in zip(indices[0], distances[0]):
                if idx >= 0 and idx < len(issues_list):
                    issue_data = issues_list[idx]
                    
                    # Skip current issue
                    if issue_data['number'] == current_issue_number:
                        continue
                    
                    results.append({
                        'issue_number': issue_data['number'],
                        'title': issue_data['title'],
                        'similarity': float(similarity),
                        'state': issue_data['state'],
                        'url': f"https://github.com/aws/aws-sam-cli/issues/{issue_data['number']}"
                    })
            
            # Log evidence
            self.logger.info(f"Search Evidence: Found {len(results)} similar issues")
            for i, result in enumerate(results[:5], 1):
                self.logger.info(f"  {i}. #{result['issue_number']} ({result['similarity']:.0%}) - '{result['title'][:50]}'")
            
            return results[:self.max_results]
            
        except Exception as e:
            self.logger.error(f"FAISS search failed: {e}")
            return []
    
    def _get_recommendation(
        self,
        is_duplicate: bool,
        duplicates: List,
        related: List
    ) -> str:
        """Get recommendation action"""
        if is_duplicate and duplicates:
            return "close_as_duplicate"
        elif related:
            return "link_related"
        else:
            return "mark_unique"
