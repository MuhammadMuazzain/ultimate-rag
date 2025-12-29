"""
Vector database service for semantic search and embeddings.
Uses FAISS for efficient similarity search.
"""

import os
import pickle
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
import faiss
from sentence_transformers import SentenceTransformer
from opentelemetry import trace

from app.config import settings
from app.logging import logger

tracer = trace.get_tracer(__name__)


class VectorStore:
    """
    Manages vector embeddings and similarity search using FAISS.
    Chunks documents and stores embeddings for semantic retrieval.
    """
    
    def __init__(self):
        self.embedding_model_name = settings.embedding_model
        self.embedding_dim = settings.embedding_dimension
        self.vector_db_path = Path(settings.vector_db_path)
        self.chunk_size = 512
        self.chunk_overlap = 50
        
        # Initialize embedding model
        self.model: Optional[SentenceTransformer] = None
        self.index: Optional[faiss.IndexFlatL2] = None
        self.metadata: List[Dict[str, Any]] = []
        
        # Ensure directory exists
        self.vector_db_path.mkdir(parents=True, exist_ok=True)
        
    def initialize(self) -> None:
        """Initialize embedding model and load existing index."""
        if self.model is None:
            logger.info(f"Loading embedding model: {self.embedding_model_name}")
            self.model = SentenceTransformer(self.embedding_model_name)
            logger.info("Embedding model loaded successfully")
        
        # Load or create FAISS index
        index_path = self.vector_db_path / "faiss_index.bin"
        metadata_path = self.vector_db_path / "metadata.pkl"
        
        if index_path.exists():
            logger.info("Loading existing FAISS index")
            self.index = faiss.read_index(str(index_path))
            
            if metadata_path.exists():
                with open(metadata_path, "rb") as f:
                    self.metadata = pickle.load(f)
            
            logger.info(f"Loaded index with {self.index.ntotal} vectors")
        else:
            logger.info("Creating new FAISS index")
            self.index = faiss.IndexFlatL2(self.embedding_dim)
            self.metadata = []
    
    def save_index(self) -> None:
        """Save FAISS index and metadata to disk."""
        index_path = self.vector_db_path / "faiss_index.bin"
        metadata_path = self.vector_db_path / "metadata.pkl"
        
        faiss.write_index(self.index, str(index_path))
        
        with open(metadata_path, "wb") as f:
            pickle.dump(self.metadata, f)
        
        logger.info(f"Saved index with {self.index.ntotal} vectors")
    
    @tracer.start_as_current_span("vector.chunk_text")
    def chunk_text(self, text: str) -> List[str]:
        """
        Chunk text into overlapping segments.
        
        Args:
            text: Input text to chunk
            
        Returns:
            List of text chunks
        """
        words = text.split()
        chunks = []
        
        for i in range(0, len(words), self.chunk_size - self.chunk_overlap):
            chunk = " ".join(words[i:i + self.chunk_size])
            if chunk.strip():
                chunks.append(chunk)
        
        return chunks
    
    @tracer.start_as_current_span("vector.add_document")
    def add_document(self, document: Dict[str, Any], text: str) -> List[str]:
        """
        Add document to vector store.
        
        Args:
            document: Document metadata
            text: Document text content
            
        Returns:
            List of chunk IDs added
        """
        # Chunk the text
        chunks = self.chunk_text(text)
        
        if not chunks:
            logger.warning(f"No chunks generated for document: {document.get('file_name')}")
            return []
        
        # Generate embeddings
        embeddings = self.model.encode(chunks, convert_to_numpy=True, show_progress_bar=False)
        
        # Add to FAISS index
        chunk_ids = []
        start_idx = self.index.ntotal
        
        self.index.add(embeddings.astype('float32'))
        
        # Store metadata for each chunk
        for i, chunk in enumerate(chunks):
            chunk_id = f"{document['file_hash']}_{start_idx + i}"
            chunk_ids.append(chunk_id)
            
            self.metadata.append({
                "chunk_id": chunk_id,
                "document_id": document["file_hash"],
                "file_name": document["file_name"],
                "file_path": document["file_path"],
                "department": document.get("department"),
                "owner": document.get("owner"),
                "chunk_text": chunk,
                "chunk_index": i,
                "permissions": document.get("permissions", {}),
            })
        
        logger.info(f"Added {len(chunks)} chunks from document: {document.get('file_name')}")
        return chunk_ids
    
    @tracer.start_as_current_span("vector.search")
    def search(
        self,
        query: str,
        top_k: int = 10,
        filter_department: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Semantic search for relevant document chunks.
        
        Args:
            query: Search query
            top_k: Number of results to return
            filter_department: Optional department filter
            
        Returns:
            List of search results with metadata and scores
            
        Contract:
            Returns list of dicts with chunk_text, metadata, and similarity score.
            Results are sorted by relevance (lowest distance = highest similarity).
        """
        if self.index.ntotal == 0:
            logger.warning("Vector index is empty")
            return []
        
        # Generate query embedding
        query_embedding = self.model.encode([query], convert_to_numpy=True)
        
        # Search FAISS index (search more than needed for filtering)
        search_k = min(top_k * 3, self.index.ntotal)
        distances, indices = self.index.search(query_embedding.astype('float32'), search_k)
        
        # Collect results with metadata
        results = []
        for dist, idx in zip(distances[0], indices[0]):
            if idx < len(self.metadata):
                metadata = self.metadata[idx]
                
                # Apply department filter if specified
                if filter_department and metadata.get("department") != filter_department:
                    continue
                
                results.append({
                    "chunk_id": metadata["chunk_id"],
                    "document_id": metadata["document_id"],
                    "file_name": metadata["file_name"],
                    "file_path": metadata["file_path"],
                    "department": metadata.get("department"),
                    "chunk_text": metadata["chunk_text"],
                    "chunk_index": metadata["chunk_index"],
                    "permissions": metadata.get("permissions", {}),
                    "similarity_score": float(1.0 / (1.0 + dist)),  # Convert distance to similarity
                    "distance": float(dist),
                })
                
                if len(results) >= top_k:
                    break
        
        logger.info(f"Vector search returned {len(results)} results for query: {query[:50]}...")
        return results
    
    @tracer.start_as_current_span("vector.delete_document")
    def delete_document(self, document_id: str) -> int:
        """
        Delete document chunks from vector store.
        
        Args:
            document_id: Document hash/ID
            
        Returns:
            Number of chunks deleted
        """
        # Note: FAISS doesn't support efficient deletion, so we rebuild the index
        # In production, consider using Milvus or Weaviate for better delete support
        
        # Filter out metadata for this document
        new_metadata = [m for m in self.metadata if m["document_id"] != document_id]
        deleted_count = len(self.metadata) - len(new_metadata)
        
        if deleted_count > 0:
            # Rebuild index
            logger.info(f"Rebuilding index after deleting {deleted_count} chunks")
            
            chunk_texts = [m["chunk_text"] for m in new_metadata]
            if chunk_texts:
                embeddings = self.model.encode(chunk_texts, convert_to_numpy=True, show_progress_bar=False)
                
                # Create new index
                self.index = faiss.IndexFlatL2(self.embedding_dim)
                self.index.add(embeddings.astype('float32'))
            else:
                self.index = faiss.IndexFlatL2(self.embedding_dim)
            
            self.metadata = new_metadata
            self.save_index()
        
        return deleted_count
    
    def get_stats(self) -> Dict[str, Any]:
        """Get vector store statistics."""
        return {
            "total_vectors": self.index.ntotal if self.index else 0,
            "total_documents": len(set(m["document_id"] for m in self.metadata)),
            "embedding_dimension": self.embedding_dim,
            "model": self.embedding_model_name,
        }


# Global instance
vector_store = VectorStore()

