"""
Document processing and text extraction service.
Handles PDF, DOCX, XLSX, and other document formats.
"""

import os
import hashlib
from pathlib import Path
from typing import Dict, Any, Optional, List
from datetime import datetime
import asyncio
from concurrent.futures import ThreadPoolExecutor

import PyPDF2
import fitz  # PyMuPDF
from docx import Document as DocxDocument
import openpyxl
from opentelemetry import trace

from app.config import settings
from app.logging import logger

tracer = trace.get_tracer(__name__)


class DocumentProcessor:
    """
    Extracts text and metadata from various document formats.
    Supports PDF, DOCX, XLSX, TXT, and more.
    """
    
    def __init__(self):
        self.max_file_size = settings.max_file_size_mb * 1024 * 1024
        self.executor = ThreadPoolExecutor(max_workers=4)
        
    @tracer.start_as_current_span("document.process")
    async def process_document(self, file_path: str) -> Dict[str, Any]:
        """
        Process a document and extract text, metadata, and permissions.
        
        Args:
            file_path: Path to the document file
            
        Returns:
            Document metadata dict containing:
                - file_path: Full path to file
                - file_name: Name of file
                - file_type: Extension
                - file_size: Size in bytes
                - file_hash: SHA-256 hash
                - owner: File owner
                - department: Department (extracted from path or metadata)
                - permissions: Permission dict
                - extracted_text: Full text content
                - metadata: Additional metadata
                - created_at: File creation timestamp
                - modified_at: File modification timestamp
        """
        try:
            path = Path(file_path)
            
            # Check if file exists
            if not path.exists():
                raise FileNotFoundError(f"File not found: {file_path}")
            
            # Check file size
            file_size = path.stat().st_size
            if file_size > self.max_file_size:
                logger.warning(f"File too large: {file_path} ({file_size} bytes)")
                raise ValueError(f"File size exceeds maximum allowed size")
            
            # Extract basic metadata
            file_stats = path.stat()
            file_hash = await self._calculate_file_hash(file_path)
            
            # Extract text based on file type
            file_type = path.suffix.lower()
            extracted_text = await self._extract_text(file_path, file_type)
            
            # Extract permissions from file system
            permissions = self._extract_permissions(path)
            
            # Extract department from path (assumes path structure like /shared/Department/...)
            department = self._extract_department_from_path(file_path)
            
            document_metadata = {
                "file_path": str(path.absolute()),
                "file_name": path.name,
                "file_type": file_type,
                "file_size": file_size,
                "file_hash": file_hash,
                "owner": self._get_file_owner(path),
                "department": department,
                "permissions": permissions,
                "extracted_text": extracted_text,
                "metadata": {
                    "created_at": datetime.fromtimestamp(file_stats.st_ctime).isoformat(),
                    "modified_at": datetime.fromtimestamp(file_stats.st_mtime).isoformat(),
                    "accessed_at": datetime.fromtimestamp(file_stats.st_atime).isoformat(),
                },
                "processed_at": datetime.utcnow().isoformat(),
            }
            
            logger.info(f"Successfully processed document: {file_path}")
            return document_metadata
            
        except Exception as e:
            logger.error(f"Error processing document {file_path}: {e}")
            raise
    
    async def _calculate_file_hash(self, file_path: str) -> str:
        """Calculate SHA-256 hash of file."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(self.executor, self._hash_file, file_path)
    
    def _hash_file(self, file_path: str) -> str:
        """Synchronous file hashing."""
        hasher = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hasher.update(chunk)
        return hasher.hexdigest()
    
    async def _extract_text(self, file_path: str, file_type: str) -> str:
        """
        Extract text from document based on file type.
        
        Args:
            file_path: Path to file
            file_type: File extension
            
        Returns:
            Extracted text content
        """
        loop = asyncio.get_event_loop()
        
        if file_type == ".pdf":
            return await loop.run_in_executor(self.executor, self._extract_pdf_text, file_path)
        elif file_type in [".docx", ".doc"]:
            return await loop.run_in_executor(self.executor, self._extract_docx_text, file_path)
        elif file_type in [".xlsx", ".xls"]:
            return await loop.run_in_executor(self.executor, self._extract_xlsx_text, file_path)
        elif file_type == ".txt":
            return await loop.run_in_executor(self.executor, self._extract_txt_text, file_path)
        else:
            logger.warning(f"Unsupported file type: {file_type}")
            return ""
    
    def _extract_pdf_text(self, file_path: str) -> str:
        """Extract text from PDF using PyMuPDF (faster and more accurate)."""
        try:
            text_content = []
            with fitz.open(file_path) as doc:
                for page in doc:
                    text_content.append(page.get_text())
            return "\n".join(text_content)
        except Exception as e:
            logger.error(f"Error extracting PDF text: {e}")
            return ""
    
    def _extract_docx_text(self, file_path: str) -> str:
        """Extract text from DOCX file."""
        try:
            doc = DocxDocument(file_path)
            return "\n".join([para.text for para in doc.paragraphs])
        except Exception as e:
            logger.error(f"Error extracting DOCX text: {e}")
            return ""
    
    def _extract_xlsx_text(self, file_path: str) -> str:
        """Extract text from XLSX file."""
        try:
            workbook = openpyxl.load_workbook(file_path, read_only=True)
            text_content = []
            
            for sheet in workbook.worksheets:
                for row in sheet.iter_rows(values_only=True):
                    row_text = " | ".join([str(cell) if cell else "" for cell in row])
                    if row_text.strip():
                        text_content.append(row_text)
            
            return "\n".join(text_content)
        except Exception as e:
            logger.error(f"Error extracting XLSX text: {e}")
            return ""
    
    def _extract_txt_text(self, file_path: str) -> str:
        """Extract text from TXT file."""
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
        except Exception as e:
            logger.error(f"Error extracting TXT text: {e}")
            return ""
    
    def _extract_permissions(self, path: Path) -> Dict[str, Any]:
        """
        Extract permissions from file system.
        
        Returns:
            Permission dict with users, groups, departments that have access
        """
        # In a real implementation, this would query Windows ACL or Linux permissions
        # For now, we'll use a simplified approach
        
        # Extract from path structure (e.g., /shared/Finance/...)
        path_parts = path.parts
        
        permissions = {
            "users": [],
            "groups": [],
            "departments": [],
            "is_public": False,
        }
        
        # Check if in department-specific folder
        for part in path_parts:
            if part.lower() in ["finance", "engineering", "hr", "sales", "marketing"]:
                permissions["departments"].append(part.capitalize())
        
        return permissions
    
    def _extract_department_from_path(self, file_path: str) -> Optional[str]:
        """Extract department from file path."""
        path_parts = Path(file_path).parts
        departments = ["finance", "engineering", "hr", "sales", "marketing", "operations"]
        
        for part in path_parts:
            if part.lower() in departments:
                return part.capitalize()
        
        return None
    
    def _get_file_owner(self, path: Path) -> str:
        """Get file owner (simplified for cross-platform)."""
        try:
            # On Windows, this would use win32security
            # On Linux, use pwd module
            return os.getlogin() if hasattr(os, 'getlogin') else "system"
        except Exception:
            return "unknown"


# Global instance
document_processor = DocumentProcessor()

