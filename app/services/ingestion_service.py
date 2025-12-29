"""
Document ingestion service coordinating all ingestion steps.
Orchestrates document processing, entity extraction, graph updates, and vector indexing.
"""

from typing import Dict, Any, List
from datetime import datetime
from opentelemetry import trace

from app.logging import logger
from app.services.document_processor import document_processor
from app.services.entity_extractor import entity_extractor
from app.services.knowledge_graph import knowledge_graph
from app.services.vector_store import vector_store

tracer = trace.get_tracer(__name__)


class IngestionService:
    """
    Coordinates the complete document ingestion pipeline:
    1. Process document and extract text
    2. Extract entities and relationships
    3. Add to knowledge graph
    4. Create vector embeddings
    5. Store metadata
    """
    
    def __init__(self):
        self.is_initialized = False
        
    async def initialize(self) -> None:
        """Initialize all services."""
        if self.is_initialized:
            return
        
        logger.info("Initializing ingestion service")
        
        # Initialize vector store
        vector_store.initialize()
        
        # Connect to knowledge graph
        await knowledge_graph.connect()
        
        self.is_initialized = True
        logger.info("Ingestion service initialized successfully")
    
    async def cleanup(self) -> None:
        """Cleanup and close connections."""
        await knowledge_graph.close()
        vector_store.save_index()
        logger.info("Ingestion service cleaned up")
    
    @tracer.start_as_current_span("ingestion.process_document")
    async def ingest_document(self, file_path: str) -> Dict[str, Any]:
        """
        Ingest a single document through the complete pipeline.
        
        Args:
            file_path: Path to document file
            
        Returns:
            Ingestion result with metadata and status
        """
        start_time = datetime.utcnow()
        
        try:
            logger.info(f"Starting ingestion for: {file_path}")
            
            # Step 1: Process document and extract text
            document_metadata = await document_processor.process_document(file_path)
            extracted_text = document_metadata["extracted_text"]
            
            if not extracted_text or len(extracted_text) < 50:
                logger.warning(f"Insufficient text extracted from: {file_path}")
                return {
                    "status": "skipped",
                    "reason": "Insufficient text content",
                    "file_path": file_path,
                }
            
            # Step 2: Extract entities and relationships
            entity_data = await entity_extractor.extract_entities(extracted_text, document_metadata)
            entities = entity_data["entities"]
            relationships = entity_data["relationships"]
            
            logger.info(f"Extracted {entity_data['entity_count']} entities from {file_path}")
            
            # Step 3: Add to knowledge graph
            neo4j_node_id = await knowledge_graph.add_document(document_metadata, entities)
            
            if relationships:
                await knowledge_graph.add_relationships(relationships)
            
            # Step 4: Create vector embeddings
            chunk_ids = vector_store.add_document(document_metadata, extracted_text)
            
            # Step 5: Save vector index periodically
            vector_store.save_index()
            
            # Calculate processing time
            end_time = datetime.utcnow()
            processing_time = (end_time - start_time).total_seconds()
            
            result = {
                "status": "success",
                "file_path": file_path,
                "file_name": document_metadata["file_name"],
                "file_hash": document_metadata["file_hash"],
                "neo4j_node_id": neo4j_node_id,
                "entities_count": entity_data["entity_count"],
                "entities": entities,
                "relationships_count": len(relationships),
                "chunks_created": len(chunk_ids),
                "processing_time_seconds": processing_time,
                "ingested_at": end_time.isoformat(),
            }
            
            logger.info(f"Successfully ingested: {file_path} in {processing_time:.2f}s")
            return result
            
        except Exception as e:
            logger.error(f"Error ingesting document {file_path}: {e}")
            return {
                "status": "error",
                "file_path": file_path,
                "error": str(e),
                "ingested_at": datetime.utcnow().isoformat(),
            }
    
    @tracer.start_as_current_span("ingestion.batch_ingest")
    async def batch_ingest(self, file_paths: List[str]) -> Dict[str, Any]:
        """
        Ingest multiple documents in batch.
        
        Args:
            file_paths: List of file paths to ingest
            
        Returns:
            Batch ingestion summary
        """
        logger.info(f"Starting batch ingestion for {len(file_paths)} files")
        
        results = []
        successful = 0
        failed = 0
        skipped = 0
        
        for file_path in file_paths:
            result = await self.ingest_document(file_path)
            results.append(result)
            
            if result["status"] == "success":
                successful += 1
            elif result["status"] == "error":
                failed += 1
            elif result["status"] == "skipped":
                skipped += 1
        
        summary = {
            "total_files": len(file_paths),
            "successful": successful,
            "failed": failed,
            "skipped": skipped,
            "results": results,
        }
        
        logger.info(f"Batch ingestion complete: {successful} successful, {failed} failed, {skipped} skipped")
        return summary
    
    @tracer.start_as_current_span("ingestion.update_document")
    async def update_document(self, file_path: str) -> Dict[str, Any]:
        """
        Update an existing document (re-index with new content).
        
        Args:
            file_path: Path to document file
            
        Returns:
            Update result
        """
        logger.info(f"Updating document: {file_path}")
        
        try:
            # Get updated document metadata
            document_metadata = await document_processor.process_document(file_path)
            document_id = document_metadata["file_hash"]
            
            # Delete old vectors
            deleted_chunks = vector_store.delete_document(document_id)
            logger.info(f"Deleted {deleted_chunks} old chunks for document: {file_path}")
            
            # Re-ingest
            result = await self.ingest_document(file_path)
            result["update"] = True
            result["deleted_chunks"] = deleted_chunks
            
            return result
            
        except Exception as e:
            logger.error(f"Error updating document {file_path}: {e}")
            return {
                "status": "error",
                "file_path": file_path,
                "error": str(e),
            }
    
    @tracer.start_as_current_span("ingestion.delete_document")
    async def delete_document(self, document_id: str) -> Dict[str, Any]:
        """
        Delete document from all indexes.
        
        Args:
            document_id: Document hash/ID
            
        Returns:
            Deletion result
        """
        logger.info(f"Deleting document: {document_id}")
        
        try:
            # Delete from vector store
            deleted_chunks = vector_store.delete_document(document_id)
            
            # Note: Neo4j deletion would require additional implementation
            # to mark nodes as deleted or remove them
            
            return {
                "status": "success",
                "document_id": document_id,
                "deleted_chunks": deleted_chunks,
            }
            
        except Exception as e:
            logger.error(f"Error deleting document {document_id}: {e}")
            return {
                "status": "error",
                "document_id": document_id,
                "error": str(e),
            }


# Global instance
ingestion_service = IngestionService()

