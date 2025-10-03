"""
FAISS Vector Store client for duplicate detection
"""

import faiss
import numpy as np
import pickle
from pathlib import Path
from typing import List, Dict, Any, Tuple
from loguru import logger


class VectorStore:
    """FAISS-based vector store for issue similarity search"""
    
    def __init__(self, store_path: str = "data/vector_store"):
        """
        Initialize vector store
        
        Args:
            store_path: Path to store FAISS index and metadata
        """
        self.logger = logger.bind(client="VectorStore")
        self.store_path = Path(store_path)
        self.store_path.mkdir(parents=True, exist_ok=True)
        
        self.index_file = self.store_path / "index.faiss"
        self.metadata_file = self.store_path / "metadata.pkl"
        
        self.dimension = 1536  # Titan embeddings v1 dimension
        self.index = None
        self.metadata = {}  # issue_number -> {title, created_at, state}
        self.index_to_issue = []  # Maps FAISS index position to issue_number
        
        self._load_or_create()
    
    def _load_or_create(self):
        """Load existing index or create new one"""
        if self.index_file.exists():
            self.logger.info("Loading existing FAISS index")
            self.index = faiss.read_index(str(self.index_file))
            
            if self.metadata_file.exists():
                with open(self.metadata_file, 'rb') as f:
                    data = pickle.load(f)
                    self.metadata = data.get('metadata', {})
                    self.index_to_issue = data.get('index_to_issue', [])
            
            # Check for sync issues
            if self.index.ntotal != len(self.index_to_issue):
                self.logger.warning(f"SYNC ERROR: FAISS has {self.index.ntotal} vectors but mapping has {len(self.index_to_issue)} entries")
                self.logger.warning("Rebuilding index to fix sync...")
                self._rebuild_index()
            else:
                self.logger.info(f"Loaded {self.index.ntotal} vectors")
        else:
            self.logger.info("Creating new FAISS index")
            # Using IndexFlatIP for cosine similarity
            self.index = faiss.IndexFlatIP(self.dimension)
    
    def _rebuild_index(self):
        """Rebuild index from scratch when corrupted"""
        self.logger.warning("Rebuilding corrupted index...")
        
        # Clear corrupted data
        self.index = faiss.IndexFlatIP(self.dimension)
        self.index_to_issue = []
        
        # We've lost the vectors, so we can't rebuild
        # User will need to repopulate by re-running on issues
        self.logger.error("Cannot rebuild - vectors are lost. Index cleared.")
        self.logger.info("Re-run analysis on issues to repopulate the index")
        
        # Save empty but valid index
        self.save()
    
    def add(self, issue_number: int, embedding: List[float], metadata: Dict[str, Any]):
        """
        Add issue embedding to index
        
        Args:
            issue_number: Issue number
            embedding: 768-dimensional embedding vector
            metadata: Issue metadata (title, created_at, etc.)
        """
        try:
            # Convert to numpy array
            vector = np.array([embedding], dtype=np.float32)
            
            # Normalize for cosine similarity
            faiss.normalize_L2(vector)
            
            # Add to index
            self.index.add(vector)
            
            # Store metadata AND mapping
            self.metadata[issue_number] = metadata
            self.index_to_issue.append(issue_number)
            
            self.logger.debug(f"Added issue #{issue_number} to vector store")
            
            # Auto-save every 10 additions
            if len(self.metadata) % 10 == 0:
                self.save()
                
        except Exception as e:
            self.logger.exception(f"Error adding vector: {e}")
            raise
    
    def search(
        self,
        query_embedding: List[float],
        k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Search for similar issues
        
        Args:
            query_embedding: Query embedding vector
            k: Number of results to return
            
        Returns:
            List of similar issues with similarity scores
        """
        try:
            if self.index.ntotal == 0:
                self.logger.info("Index is empty, no results")
                return []
            
            # Convert and normalize
            query_vector = np.array([query_embedding], dtype=np.float32)
            faiss.normalize_L2(query_vector)
            
            # Search
            k = min(k, self.index.ntotal)
            distances, indices = self.index.search(query_vector, k)
            
            # Convert distances to similarity scores (0-1)
            # Inner product distance -> similarity
            similarities = distances[0]
            
            # Build results using proper mapping
            results = []
            for i, (idx, similarity) in enumerate(zip(indices[0], similarities)):
                if idx == -1:  # FAISS returns -1 for empty slots
                    continue
                
                # Map FAISS index to issue number
                if idx < len(self.index_to_issue):
                    issue_number = self.index_to_issue[idx]
                    meta = self.metadata.get(issue_number, {})
                    
                    results.append({
                        'issue_number': issue_number,
                        'similarity': float(similarity),
                        'title': meta.get('title', ''),
                        'state': meta.get('state', ''),
                        'url': f"https://github.com/{meta.get('repo', '')}/issues/{issue_number}"
                    })
                else:
                    self.logger.warning(f"Index {idx} out of range (have {len(self.index_to_issue)} mappings)")
            
            self.logger.info(f"Found {len(results)} similar issues")
            return results
            
        except Exception as e:
            self.logger.exception(f"Error searching: {e}")
            raise
    
    def save(self):
        """Save index and metadata to disk"""
        try:
            faiss.write_index(self.index, str(self.index_file))
            
            # Save both metadata and mapping
            with open(self.metadata_file, 'wb') as f:
                pickle.dump({
                    'metadata': self.metadata,
                    'index_to_issue': self.index_to_issue
                }, f)
            
            self.logger.debug(f"Saved index with {self.index.ntotal} vectors")
            
        except Exception as e:
            self.logger.exception(f"Error saving index: {e}")
            raise
    
    def get_stats(self) -> Dict[str, Any]:
        """Get vector store statistics"""
        return {
            'total_vectors': self.index.ntotal if self.index else 0,
            'dimension': self.dimension,
            'index_file': str(self.index_file),
            'metadata_count': len(self.metadata)
        }
