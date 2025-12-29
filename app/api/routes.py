"""
API routes for Enterprise Knowledge Assistant.
Provides endpoints for authentication, queries, ingestion, and administration.
"""

from typing import Dict, Any, List, Optional
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTask
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, get_current_admin_user
from app.security import ldap_authenticator, security_manager
from app.services.hybrid_rag import hybrid_rag_engine
from app.services.vector_store import vector_store
from app.services.knowledge_graph import knowledge_graph
from app.tasks import ingest_single_document, batch_ingest_documents, scan_and_ingest_documents
from app.logging import logger
from app.database import get_db, QueryAuditLog
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime

router = APIRouter()


# ============================================================================
# Request/Response Models
# ============================================================================

class LoginRequest(BaseModel):
    """Login request model."""
    username: str = Field(..., description="Username or email")
    password: str = Field(..., description="User password")


class LoginResponse(BaseModel):
    """Login response model."""
    access_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]


class QueryRequest(BaseModel):
    """Query request model."""
    query: str = Field(..., description="Natural language query")
    query_type: str = Field(default="general", description="Query type: general, dependency, multi_hop")
    max_hops: int = Field(default=2, description="Maximum graph hops for relationship queries")


class QueryResponse(BaseModel):
    """Query response model."""
    answer: str
    sources: List[Dict[str, str]]
    reasoning: List[str]
    graph_context: Dict[str, Any]
    confidence: float
    query_id: Optional[int] = None


class DependencyAnalysisRequest(BaseModel):
    """Dependency analysis request model."""
    entity_name: str = Field(..., description="Entity name to analyze")
    entity_type: str = Field(..., description="Entity type: Project, System, Document, etc.")


class IngestionRequest(BaseModel):
    """Document ingestion request model."""
    file_path: str = Field(..., description="Path to document file")


class BatchIngestionRequest(BaseModel):
    """Batch ingestion request model."""
    file_paths: List[str] = Field(..., description="List of file paths to ingest")


# ============================================================================
# Authentication Endpoints
# ============================================================================

@router.post("/auth/login", response_model=LoginResponse, tags=["Authentication"])
async def login(request: LoginRequest) -> LoginResponse:
    """
    Authenticate user with LDAP and return JWT token.
    
    This endpoint enforces LDAP authentication. Security rules cannot be bypassed.
    """
    # Authenticate with LDAP
    user_info = ldap_authenticator.authenticate(request.username, request.password)
    
    if not user_info:
        logger.warning(f"Failed login attempt for user: {request.username}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Create JWT token
    token_data = {
        "sub": user_info["username"],
        "email": user_info["email"],
        "full_name": user_info["full_name"],
        "department": user_info["department"],
        "is_admin": False,  # Set based on LDAP groups
        "groups": user_info["groups"],
    }
    
    access_token = security_manager.create_access_token(
        data=token_data,
        expires_delta=timedelta(minutes=security_manager.access_token_expire_minutes)
    )
    
    logger.info(f"Successful login for user: {request.username}")
    
    return LoginResponse(
        access_token=access_token,
        user=user_info,
    )


@router.get("/auth/me", response_model=Dict[str, Any], tags=["Authentication"])
async def get_current_user_info(
    current_user: Dict[str, Any] = Depends(get_current_user)
) -> Dict[str, Any]:
    """Get current authenticated user information."""
    return current_user


# ============================================================================
# Query Endpoints
# ============================================================================

@router.post("/query", response_model=QueryResponse, tags=["Query"])
async def query_knowledge_base(
    request: QueryRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> QueryResponse:
    """
    Query the knowledge base using hybrid RAG.
    
    Combines vector search, graph reasoning, and LLM generation.
    All results are filtered by user permissions.
    """
    start_time = datetime.utcnow()
    
    try:
        # Execute hybrid RAG query
        result = await hybrid_rag_engine.query(
            query_text=request.query,
            user=current_user,
            query_type=request.query_type,
            max_hops=request.max_hops,
        )
        
        # Calculate response time
        end_time = datetime.utcnow()
        response_time_ms = int((end_time - start_time).total_seconds() * 1000)
        
        # Log query to audit table
        audit_log = QueryAuditLog(
            user_id=1,  # TODO: Get from user lookup
            query_text=request.query,
            query_type=request.query_type,
            results_count=len(result["sources"]),
            response_time_ms=response_time_ms,
            documents_accessed=[s["file_path"] for s in result["sources"]],
            graph_hops=request.max_hops,
            is_successful=True,
        )
        db.add(audit_log)
        await db.commit()
        await db.refresh(audit_log)
        
        response = QueryResponse(
            answer=result["answer"],
            sources=result["sources"],
            reasoning=result["reasoning"],
            graph_context=result["graph_context"],
            confidence=result["confidence"],
            query_id=audit_log.id,
        )
        
        logger.info(f"Query completed for user {current_user['username']} in {response_time_ms}ms")
        return response
        
    except Exception as e:
        logger.error(f"Error processing query: {e}")
        
        # Log failed query
        audit_log = QueryAuditLog(
            user_id=1,
            query_text=request.query,
            query_type=request.query_type,
            is_successful=False,
            error_message=str(e),
        )
        db.add(audit_log)
        await db.commit()
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing query: {str(e)}",
        )


@router.post("/query/dependency-analysis", response_model=Dict[str, Any], tags=["Query"])
async def analyze_dependencies(
    request: DependencyAnalysisRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Analyze dependencies and impact for an entity.
    
    Performs graph-based dependency analysis to show affected documents and systems.
    """
    try:
        result = await hybrid_rag_engine.dependency_analysis(
            entity_name=request.entity_name,
            entity_type=request.entity_type,
            user=current_user,
        )
        
        logger.info(f"Dependency analysis completed for {request.entity_name}")
        return result
        
    except Exception as e:
        logger.error(f"Error in dependency analysis: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error analyzing dependencies: {str(e)}",
        )


# ============================================================================
# Ingestion Endpoints (Admin Only)
# ============================================================================

@router.post("/ingest/document", response_model=Dict[str, Any], tags=["Ingestion"])
async def ingest_document(
    request: IngestionRequest,
    current_user: Dict[str, Any] = Depends(get_current_admin_user),
) -> Dict[str, Any]:
    """
    Ingest a single document (admin only).
    
    Submits document ingestion as a background task.
    """
    task = ingest_single_document.delay(request.file_path)
    
    logger.info(f"Submitted ingestion task for {request.file_path}, task_id: {task.id}")
    
    return {
        "status": "submitted",
        "task_id": task.id,
        "file_path": request.file_path,
    }


@router.post("/ingest/batch", response_model=Dict[str, Any], tags=["Ingestion"])
async def ingest_batch(
    request: BatchIngestionRequest,
    current_user: Dict[str, Any] = Depends(get_current_admin_user),
) -> Dict[str, Any]:
    """
    Ingest multiple documents in batch (admin only).
    
    Submits batch ingestion as a background task.
    """
    task = batch_ingest_documents.delay(request.file_paths)
    
    logger.info(f"Submitted batch ingestion task for {len(request.file_paths)} files, task_id: {task.id}")
    
    return {
        "status": "submitted",
        "task_id": task.id,
        "file_count": len(request.file_paths),
    }


@router.post("/ingest/scan", response_model=Dict[str, Any], tags=["Ingestion"])
async def scan_and_ingest(
    current_user: Dict[str, Any] = Depends(get_current_admin_user),
) -> Dict[str, Any]:
    """
    Scan shared drives and ingest new documents (admin only).
    
    Submits scan and ingestion as a background task.
    """
    task = scan_and_ingest_documents.delay()
    
    logger.info(f"Submitted scan and ingest task, task_id: {task.id}")
    
    return {
        "status": "submitted",
        "task_id": task.id,
    }


@router.get("/ingest/task/{task_id}", response_model=Dict[str, Any], tags=["Ingestion"])
async def get_task_status(
    task_id: str,
    current_user: Dict[str, Any] = Depends(get_current_admin_user),
) -> Dict[str, Any]:
    """
    Get status of an ingestion task (admin only).
    """
    from celery.result import AsyncResult
    
    task = AsyncResult(task_id)
    
    response = {
        "task_id": task_id,
        "status": task.state,
        "ready": task.ready(),
    }
    
    if task.ready():
        if task.successful():
            response["result"] = task.result
        else:
            response["error"] = str(task.info)
    
    return response


# ============================================================================
# Search & Discovery Endpoints
# ============================================================================

@router.get("/search/entities", response_model=List[Dict[str, Any]], tags=["Search"])
async def search_entities(
    query: str,
    entity_type: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    """
    Search for entities in the knowledge graph.
    
    Args:
        query: Search query string
        entity_type: Optional filter by entity type
    """
    try:
        results = await knowledge_graph.search_entities(query, entity_type)
        
        logger.info(f"Entity search for '{query}' returned {len(results)} results")
        return results
        
    except Exception as e:
        logger.error(f"Error searching entities: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error searching entities: {str(e)}",
        )


# ============================================================================
# Statistics & Monitoring Endpoints
# ============================================================================

@router.get("/stats", response_model=Dict[str, Any], tags=["Statistics"])
async def get_statistics(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Get knowledge base statistics.
    """
    try:
        vector_stats = vector_store.get_stats()
        
        stats = {
            "vector_store": vector_stats,
            "user": {
                "username": current_user["username"],
                "department": current_user.get("department"),
            },
        }
        
        return stats
        
    except Exception as e:
        logger.error(f"Error getting statistics: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error getting statistics: {str(e)}",
        )


@router.get("/health", response_model=Dict[str, str], tags=["Health"])
async def health_check() -> Dict[str, str]:
    """Health check endpoint."""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
    }

