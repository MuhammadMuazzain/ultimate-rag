"""
Test script for document ingestion pipeline.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.ingestion_service import ingestion_service
from app.logging import logger


async def main():
    """Test document ingestion."""
    try:
        # Initialize services
        logger.info("Initializing services...")
        await ingestion_service.initialize()
        
        # Test with a sample file
        test_file = "data/shared_drives/test_document.txt"
        
        # Create test file if it doesn't exist
        test_path = Path(test_file)
        test_path.parent.mkdir(parents=True, exist_ok=True)
        
        if not test_path.exists():
            with open(test_path, "w") as f:
                f.write("""
# Test Document

This is a test document for Project Alpha.
It references the Authentication System and the Payment Platform.

The project is managed by the Engineering Department.
It depends on the Database System and integrates with the API Gateway.

This document was created for testing the ingestion pipeline.
                """)
            logger.info(f"Created test file: {test_file}")
        
        # Ingest the document
        logger.info(f"Ingesting document: {test_file}")
        result = await ingestion_service.ingest_document(test_file)
        
        logger.info("Ingestion result:")
        logger.info(f"  Status: {result['status']}")
        logger.info(f"  File: {result.get('file_name')}")
        logger.info(f"  Entities: {result.get('entities_count')}")
        logger.info(f"  Chunks: {result.get('chunks_created')}")
        logger.info(f"  Processing time: {result.get('processing_time_seconds')}s")
        
        # Cleanup
        await ingestion_service.cleanup()
        logger.info("Test complete!")
        
    except Exception as e:
        logger.error(f"Error in test: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())

