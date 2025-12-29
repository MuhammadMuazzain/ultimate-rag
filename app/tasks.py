"""
Celery tasks for background processing.
"""

import asyncio
from typing import List, Dict, Any
from datetime import datetime, timedelta
from pathlib import Path

from app.celery_app import celery_app
from app.logging import logger
from app.services.file_watcher import file_watcher
from app.services.ingestion_service import ingestion_service
from app.config import settings


@celery_app.task(name="app.tasks.ingest_single_document")
def ingest_single_document(file_path: str) -> Dict[str, Any]:
    """
    Ingest a single document (background task).
    
    Args:
        file_path: Path to document
        
    Returns:
        Ingestion result
    """
    logger.info(f"Background task: Ingesting document {file_path}")
    
    # Run async ingestion in sync context
    loop = asyncio.get_event_loop()
    if loop.is_running():
        # If loop is running, create a new one
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    result = loop.run_until_complete(_async_ingest_document(file_path))
    return result


async def _async_ingest_document(file_path: str) -> Dict[str, Any]:
    """Async helper for document ingestion."""
    await ingestion_service.initialize()
    result = await ingestion_service.ingest_document(file_path)
    return result


@celery_app.task(name="app.tasks.batch_ingest_documents")
def batch_ingest_documents(file_paths: List[str]) -> Dict[str, Any]:
    """
    Ingest multiple documents in batch (background task).
    
    Args:
        file_paths: List of file paths
        
    Returns:
        Batch ingestion summary
    """
    logger.info(f"Background task: Batch ingesting {len(file_paths)} documents")
    
    loop = asyncio.get_event_loop()
    if loop.is_running():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    result = loop.run_until_complete(_async_batch_ingest(file_paths))
    return result


async def _async_batch_ingest(file_paths: List[str]) -> Dict[str, Any]:
    """Async helper for batch ingestion."""
    await ingestion_service.initialize()
    result = await ingestion_service.batch_ingest(file_paths)
    await ingestion_service.cleanup()
    return result


@celery_app.task(name="app.tasks.scan_and_ingest_documents")
def scan_and_ingest_documents() -> Dict[str, Any]:
    """
    Periodic task to scan shared drives and ingest new/updated documents.
    
    Returns:
        Scan and ingestion summary
    """
    logger.info("Background task: Scanning shared drives for new documents")
    
    loop = asyncio.get_event_loop()
    if loop.is_running():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    result = loop.run_until_complete(_async_scan_and_ingest())
    return result


async def _async_scan_and_ingest() -> Dict[str, Any]:
    """Async helper for scanning and ingestion."""
    start_time = datetime.utcnow()
    
    # Initialize services
    await ingestion_service.initialize()
    
    # Scan for files
    file_paths = await file_watcher.scan_initial_files()
    
    if not file_paths:
        logger.info("No files found during scan")
        return {
            "status": "success",
            "files_found": 0,
            "files_processed": 0,
        }
    
    # Ingest files in batches
    batch_size = settings.ingestion_batch_size
    all_results = []
    
    for i in range(0, len(file_paths), batch_size):
        batch = file_paths[i:i + batch_size]
        logger.info(f"Processing batch {i // batch_size + 1}: {len(batch)} files")
        
        batch_result = await ingestion_service.batch_ingest(batch)
        all_results.append(batch_result)
    
    # Cleanup
    await ingestion_service.cleanup()
    
    # Calculate totals
    total_successful = sum(r["successful"] for r in all_results)
    total_failed = sum(r["failed"] for r in all_results)
    total_skipped = sum(r["skipped"] for r in all_results)
    
    end_time = datetime.utcnow()
    processing_time = (end_time - start_time).total_seconds()
    
    summary = {
        "status": "success",
        "files_found": len(file_paths),
        "files_processed": total_successful + total_failed + total_skipped,
        "successful": total_successful,
        "failed": total_failed,
        "skipped": total_skipped,
        "processing_time_seconds": processing_time,
        "completed_at": end_time.isoformat(),
    }
    
    logger.info(f"Scan and ingest complete: {summary}")
    return summary


@celery_app.task(name="app.tasks.update_document")
def update_document(file_path: str) -> Dict[str, Any]:
    """
    Update a document (background task).
    
    Args:
        file_path: Path to document
        
    Returns:
        Update result
    """
    logger.info(f"Background task: Updating document {file_path}")
    
    loop = asyncio.get_event_loop()
    if loop.is_running():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    result = loop.run_until_complete(_async_update_document(file_path))
    return result


async def _async_update_document(file_path: str) -> Dict[str, Any]:
    """Async helper for document update."""
    await ingestion_service.initialize()
    result = await ingestion_service.update_document(file_path)
    await ingestion_service.cleanup()
    return result


@celery_app.task(name="app.tasks.cleanup_old_logs")
def cleanup_old_logs() -> Dict[str, Any]:
    """
    Cleanup old log files (periodic maintenance task).
    
    Returns:
        Cleanup summary
    """
    logger.info("Background task: Cleaning up old logs")
    
    try:
        log_path = Path(settings.log_file_path).parent
        retention_days = settings.log_retention_days
        cutoff_date = datetime.utcnow() - timedelta(days=retention_days)
        
        deleted_count = 0
        
        if log_path.exists():
            for log_file in log_path.glob("*.log*"):
                if log_file.is_file():
                    file_time = datetime.fromtimestamp(log_file.stat().st_mtime)
                    
                    if file_time < cutoff_date:
                        log_file.unlink()
                        deleted_count += 1
                        logger.info(f"Deleted old log file: {log_file}")
        
        return {
            "status": "success",
            "deleted_files": deleted_count,
            "retention_days": retention_days,
        }
        
    except Exception as e:
        logger.error(f"Error cleaning up logs: {e}")
        return {
            "status": "error",
            "error": str(e),
        }


@celery_app.task(name="app.tasks.health_check")
def health_check() -> Dict[str, Any]:
    """
    Health check task for monitoring.
    
    Returns:
        Health status
    """
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "worker": "celery",
    }

