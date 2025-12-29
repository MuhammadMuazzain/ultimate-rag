"""
File system watcher for monitoring shared drives and detecting changes.
Implements incremental updates and batch processing.
"""

import asyncio
from pathlib import Path
from typing import List, Callable, Set
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileSystemEvent
from opentelemetry import trace

from app.config import settings
from app.logging import logger

tracer = trace.get_tracer(__name__)


class DocumentEventHandler(FileSystemEventHandler):
    """Handles file system events for document changes."""
    
    def __init__(self, callback: Callable, supported_extensions: Set[str]):
        """
        Initialize event handler.
        
        Args:
            callback: Async callback function to process file changes
            supported_extensions: Set of supported file extensions
        """
        super().__init__()
        self.callback = callback
        self.supported_extensions = supported_extensions
        self.processing_queue = asyncio.Queue()
        
    def _is_supported_file(self, file_path: str) -> bool:
        """Check if file extension is supported."""
        return Path(file_path).suffix.lower() in self.supported_extensions
    
    def on_created(self, event: FileSystemEvent) -> None:
        """Handle file creation events."""
        if not event.is_directory and self._is_supported_file(event.src_path):
            logger.info(f"File created: {event.src_path}")
            asyncio.create_task(self.callback(event.src_path, "created"))
    
    def on_modified(self, event: FileSystemEvent) -> None:
        """Handle file modification events."""
        if not event.is_directory and self._is_supported_file(event.src_path):
            logger.info(f"File modified: {event.src_path}")
            asyncio.create_task(self.callback(event.src_path, "modified"))
    
    def on_deleted(self, event: FileSystemEvent) -> None:
        """Handle file deletion events."""
        if not event.is_directory and self._is_supported_file(event.src_path):
            logger.info(f"File deleted: {event.src_path}")
            asyncio.create_task(self.callback(event.src_path, "deleted"))


class FileWatcher:
    """
    Monitors shared drives for document changes.
    Implements incremental updates and batch processing.
    """
    
    def __init__(self):
        self.watched_paths: List[str] = [settings.shared_drives_path]
        self.supported_extensions = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".txt"}
        self.observers: List[Observer] = []
        self.is_running = False
        
    @tracer.start_as_current_span("filewatcher.start")
    async def start_watching(self, callback: Callable) -> None:
        """
        Start watching configured paths.
        
        Args:
            callback: Async callback function for processing file changes
        """
        if self.is_running:
            logger.warning("File watcher already running")
            return
        
        logger.info(f"Starting file watcher on paths: {self.watched_paths}")
        
        event_handler = DocumentEventHandler(callback, self.supported_extensions)
        
        for path in self.watched_paths:
            path_obj = Path(path)
            
            # Create directory if it doesn't exist
            path_obj.mkdir(parents=True, exist_ok=True)
            
            observer = Observer()
            observer.schedule(event_handler, str(path_obj), recursive=True)
            observer.start()
            self.observers.append(observer)
            
            logger.info(f"Watching directory: {path}")
        
        self.is_running = True
        logger.info("File watcher started successfully")
    
    def stop_watching(self) -> None:
        """Stop all file watchers."""
        if not self.is_running:
            return
        
        logger.info("Stopping file watchers")
        
        for observer in self.observers:
            observer.stop()
            observer.join()
        
        self.observers.clear()
        self.is_running = False
        
        logger.info("File watchers stopped")
    
    @tracer.start_as_current_span("filewatcher.scan_initial")
    async def scan_initial_files(self) -> List[str]:
        """
        Perform initial scan of all files in watched directories.
        
        Returns:
            List of file paths found
        """
        logger.info("Starting initial file scan")
        found_files = []
        
        for base_path in self.watched_paths:
            path_obj = Path(base_path)
            
            if not path_obj.exists():
                logger.warning(f"Path does not exist: {base_path}")
                continue
            
            for ext in self.supported_extensions:
                pattern = f"**/*{ext}"
                files = list(path_obj.glob(pattern))
                found_files.extend([str(f) for f in files])
        
        logger.info(f"Initial scan complete. Found {len(found_files)} files")
        return found_files


# Global instance
file_watcher = FileWatcher()

