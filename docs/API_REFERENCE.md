# API Reference

Complete API documentation for the Enterprise Knowledge Assistant.

Base URL: `http://localhost:8000/api/v1`

## Authentication

All endpoints (except `/auth/login`) require authentication via Bearer token.

### POST /auth/login

Authenticate user and receive JWT token.

**Request**:
```json
{
  "username": "john.doe",
  "password": "securepassword"
}
```

**Response** (200 OK):
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "user": {
    "username": "john.doe",
    "email": "john.doe@example.com",
    "full_name": "John Doe",
    "department": "Engineering",
    "ldap_dn": "cn=john.doe,ou=users,dc=example,dc=com",
    "groups": ["cn=engineers,ou=groups,dc=example,dc=com"]
  }
}
```

**Errors**:
- `401 Unauthorized`: Invalid credentials

**Example**:
```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "john.doe", "password": "password123"}'
```

### GET /auth/me

Get current authenticated user information.

**Headers**:
```
Authorization: Bearer <token>
```

**Response** (200 OK):
```json
{
  "username": "john.doe",
  "email": "john.doe@example.com",
  "full_name": "John Doe",
  "department": "Engineering",
  "is_admin": false,
  "groups": ["cn=engineers,ou=groups,dc=example,dc=com"]
}
```

**Example**:
```bash
curl http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer <your-token>"
```

## Query Endpoints

### POST /query

Execute hybrid RAG query against knowledge base.

**Headers**:
```
Authorization: Bearer <token>
Content-Type: application/json
```

**Request**:
```json
{
  "query": "What documents reference Project Alpha?",
  "query_type": "general",
  "max_hops": 2
}
```

**Parameters**:
- `query` (string, required): Natural language query
- `query_type` (string, optional): Query type - "general", "dependency", "multi_hop" (default: "general")
- `max_hops` (integer, optional): Maximum graph traversal hops (default: 2, max: 5)

**Response** (200 OK):
```json
{
  "answer": "Based on the available documents, Project Alpha is referenced in...",
  "sources": [
    {
      "file_name": "project_overview.pdf",
      "file_path": "/shared/Engineering/project_overview.pdf",
      "department": "Engineering"
    }
  ],
  "reasoning": [
    "1. Vector search found 5 semantically similar chunks",
    "2. Graph search found 3 related entities",
    "3. Permission filtering reduced results to 4 accessible items",
    "4. Context pruning selected top 4 most relevant chunks",
    "5. Generated answer using LLM with pruned context"
  ],
  "graph_context": {
    "entities": [...],
    "relationships": [...],
    "paths": [...]
  },
  "confidence": 0.87,
  "query_id": 123
}
```

**Response Fields**:
- `answer`: Generated answer to the query
- `sources`: List of source documents used
- `reasoning`: Step-by-step reasoning trace
- `graph_context`: Related entities and relationships
- `confidence`: Confidence score (0-1)
- `query_id`: Audit log ID for this query

**Errors**:
- `401 Unauthorized`: Invalid or missing token
- `500 Internal Server Error`: Query processing error

**Example**:
```bash
curl -X POST http://localhost:8000/api/v1/query \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Which Finance documents reference the Payment System?",
    "query_type": "general",
    "max_hops": 2
  }'
```

**Advanced Queries**:

```bash
# Multi-hop relationship query
curl -X POST http://localhost:8000/api/v1/query \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Show all projects that depend on the Auth System",
    "query_type": "multi_hop",
    "max_hops": 3
  }'

# Dependency analysis query
curl -X POST http://localhost:8000/api/v1/query \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What would be affected if we update the Database System?",
    "query_type": "dependency",
    "max_hops": 3
  }'
```

### POST /query/dependency-analysis

Analyze dependencies and impact for a specific entity.

**Headers**:
```
Authorization: Bearer <token>
Content-Type: application/json
```

**Request**:
```json
{
  "entity_name": "Authentication System",
  "entity_type": "System"
}
```

**Parameters**:
- `entity_name` (string, required): Name of the entity
- `entity_type` (string, required): Type of entity - "Project", "System", "Document", "Employee", "Department"

**Response** (200 OK):
```json
{
  "entity": {
    "name": "Authentication System",
    "type": "System",
    "properties": {...}
  },
  "dependencies": [
    {
      "name": "Database System",
      "type": "System"
    },
    {
      "name": "Email Service",
      "type": "System"
    }
  ],
  "references": [
    {
      "name": "Project Beta",
      "type": "Project"
    }
  ],
  "related_documents": [
    {
      "name": "auth_architecture.pdf",
      "department": "Engineering"
    }
  ],
  "impact_score": 0.75,
  "affected_count": 12
}
```

**Response Fields**:
- `entity`: Entity information
- `dependencies`: Direct dependencies
- `references`: Entities that reference this one
- `related_documents`: Documents mentioning the entity
- `impact_score`: Impact score (0-1, higher = more impact)
- `affected_count`: Total number of affected entities/documents

**Example**:
```bash
curl -X POST http://localhost:8000/api/v1/query/dependency-analysis \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "entity_name": "Payment System",
    "entity_type": "System"
  }'
```

## Ingestion Endpoints

**Note**: All ingestion endpoints require admin privileges.

### POST /ingest/document

Ingest a single document (async task).

**Headers**:
```
Authorization: Bearer <admin-token>
Content-Type: application/json
```

**Request**:
```json
{
  "file_path": "/shared/Engineering/new_document.pdf"
}
```

**Response** (200 OK):
```json
{
  "status": "submitted",
  "task_id": "a3f5e8d2-1b4c-4a9e-8f7d-2c6b1a9e5f8d",
  "file_path": "/shared/Engineering/new_document.pdf"
}
```

**Example**:
```bash
curl -X POST http://localhost:8000/api/v1/ingest/document \
  -H "Authorization: Bearer <admin-token>" \
  -H "Content-Type: application/json" \
  -d '{"file_path": "/shared/Engineering/spec.pdf"}'
```

### POST /ingest/batch

Ingest multiple documents in batch (async task).

**Request**:
```json
{
  "file_paths": [
    "/shared/Engineering/doc1.pdf",
    "/shared/Engineering/doc2.docx",
    "/shared/Finance/report.xlsx"
  ]
}
```

**Response** (200 OK):
```json
{
  "status": "submitted",
  "task_id": "b7c9f2e4-3d5a-4b8e-9f6c-1a8d2e7b4f9c",
  "file_count": 3
}
```

**Example**:
```bash
curl -X POST http://localhost:8000/api/v1/ingest/batch \
  -H "Authorization: Bearer <admin-token>" \
  -H "Content-Type: application/json" \
  -d '{
    "file_paths": [
      "/shared/Engineering/doc1.pdf",
      "/shared/Engineering/doc2.pdf"
    ]
  }'
```

### POST /ingest/scan

Scan shared drives and ingest new/updated documents (async task).

**Response** (200 OK):
```json
{
  "status": "submitted",
  "task_id": "c8d1e3f5-4a6b-5c9d-1e7f-2b9c3d8e6f1a"
}
```

**Example**:
```bash
curl -X POST http://localhost:8000/api/v1/ingest/scan \
  -H "Authorization: Bearer <admin-token>"
```

### GET /ingest/task/{task_id}

Get status of an ingestion task.

**Response** (200 OK - Pending):
```json
{
  "task_id": "a3f5e8d2-1b4c-4a9e-8f7d-2c6b1a9e5f8d",
  "status": "PENDING",
  "ready": false
}
```

**Response** (200 OK - Completed):
```json
{
  "task_id": "a3f5e8d2-1b4c-4a9e-8f7d-2c6b1a9e5f8d",
  "status": "SUCCESS",
  "ready": true,
  "result": {
    "status": "success",
    "file_name": "new_document.pdf",
    "entities_count": 15,
    "chunks_created": 23,
    "processing_time_seconds": 4.2
  }
}
```

**Response** (200 OK - Failed):
```json
{
  "task_id": "a3f5e8d2-1b4c-4a9e-8f7d-2c6b1a9e5f8d",
  "status": "FAILURE",
  "ready": true,
  "error": "File not found: /shared/Engineering/missing.pdf"
}
```

**Task States**:
- `PENDING`: Task queued, not started
- `STARTED`: Task is running
- `SUCCESS`: Task completed successfully
- `FAILURE`: Task failed with error
- `RETRY`: Task is being retried

**Example**:
```bash
curl http://localhost:8000/api/v1/ingest/task/a3f5e8d2-1b4c-4a9e-8f7d-2c6b1a9e5f8d \
  -H "Authorization: Bearer <admin-token>"
```

## Search Endpoints

### GET /search/entities

Search for entities in the knowledge graph.

**Headers**:
```
Authorization: Bearer <token>
```

**Query Parameters**:
- `query` (string, required): Search query string
- `entity_type` (string, optional): Filter by entity type - "Project", "System", "Document", etc.

**Response** (200 OK):
```json
[
  {
    "id": 123,
    "labels": ["System"],
    "properties": {
      "name": "Authentication System",
      "created_at": "2024-01-15T10:30:00Z"
    }
  },
  {
    "id": 456,
    "labels": ["Project"],
    "properties": {
      "name": "Project Alpha",
      "department": "Engineering"
    }
  }
]
```

**Example**:
```bash
# Search all entities
curl "http://localhost:8000/api/v1/search/entities?query=Auth" \
  -H "Authorization: Bearer <token>"

# Search specific entity type
curl "http://localhost:8000/api/v1/search/entities?query=Alpha&entity_type=Project" \
  -H "Authorization: Bearer <token>"
```

## Statistics Endpoints

### GET /stats

Get system statistics and metrics.

**Headers**:
```
Authorization: Bearer <token>
```

**Response** (200 OK):
```json
{
  "vector_store": {
    "total_vectors": 15234,
    "total_documents": 523,
    "embedding_dimension": 384,
    "model": "sentence-transformers/all-MiniLM-L6-v2"
  },
  "user": {
    "username": "john.doe",
    "department": "Engineering"
  }
}
```

**Example**:
```bash
curl http://localhost:8000/api/v1/stats \
  -H "Authorization: Bearer <token>"
```

## Health & Monitoring

### GET /health

Health check endpoint (no authentication required).

**Response** (200 OK):
```json
{
  "status": "healthy",
  "timestamp": "2024-01-15T12:34:56.789Z"
}
```

**Example**:
```bash
curl http://localhost:8000/health
```

### GET /metrics

Prometheus metrics endpoint (requires metrics enabled).

**Response** (200 OK):
```
# HELP http_requests_total Total HTTP requests
# TYPE http_requests_total counter
http_requests_total{method="POST",endpoint="/api/v1/query",status="200"} 1234.0

# HELP http_request_duration_seconds HTTP request duration
# TYPE http_request_duration_seconds histogram
http_request_duration_seconds_bucket{method="POST",endpoint="/api/v1/query",le="0.1"} 890.0
...
```

**Example**:
```bash
curl http://localhost:8000/metrics
```

## Error Responses

All endpoints may return the following error responses:

### 400 Bad Request
```json
{
  "detail": "Invalid request parameters"
}
```

### 401 Unauthorized
```json
{
  "detail": "Invalid or expired token"
}
```

### 403 Forbidden
```json
{
  "detail": "Admin privileges required"
}
```

### 404 Not Found
```json
{
  "detail": "Resource not found"
}
```

### 422 Unprocessable Entity
```json
{
  "detail": [
    {
      "loc": ["body", "query"],
      "msg": "field required",
      "type": "value_error.missing"
    }
  ]
}
```

### 500 Internal Server Error
```json
{
  "detail": "Internal server error",
  "error": "Error details (debug mode only)"
}
```

## Rate Limiting

Currently not implemented. For production, consider:
- Rate limiting per user/IP
- Query complexity limits
- Concurrent request limits

## Pagination

Currently not implemented for list endpoints. For large result sets, consider:
- Cursor-based pagination
- Limit/offset parameters
- Total count in response headers

## Webhooks

Not currently supported. For event notifications, consider:
- Webhook registration endpoints
- Event types: document_ingested, query_completed, etc.
- Retry logic and dead letter queues

## SDKs & Client Libraries

Python client example:

```python
import requests

class KnowledgeAssistantClient:
    def __init__(self, base_url, token):
        self.base_url = base_url
        self.headers = {"Authorization": f"Bearer {token}"}
    
    def query(self, query_text, query_type="general", max_hops=2):
        response = requests.post(
            f"{self.base_url}/api/v1/query",
            headers=self.headers,
            json={
                "query": query_text,
                "query_type": query_type,
                "max_hops": max_hops
            }
        )
        response.raise_for_status()
        return response.json()

# Usage
client = KnowledgeAssistantClient("http://localhost:8000", "your-token")
result = client.query("What is Project Alpha?")
print(result["answer"])
```

## API Versioning

Current version: `v1`

Breaking changes will use new version prefix (e.g., `/api/v2/`).

## OpenAPI Documentation

Interactive API documentation available at:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

(Only available in development mode)

