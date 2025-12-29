# Architecture Documentation

## System Overview

The Enterprise Knowledge Assistant is a sophisticated RAG (Retrieval-Augmented Generation) system that combines multiple technologies to provide intelligent, permission-aware document search and question answering.

## Core Components

### 1. API Layer (FastAPI)

**Purpose**: HTTP interface for all client interactions

**Key Features**:
- RESTful API with OpenAPI documentation
- JWT-based authentication
- Request validation with Pydantic
- Middleware for logging and metrics
- Error handling and exception management

**Endpoints**:
- `/api/v1/auth/*` - Authentication
- `/api/v1/query` - Knowledge base queries
- `/api/v1/ingest/*` - Document ingestion (admin)
- `/api/v1/search/*` - Entity search
- `/api/v1/stats` - System statistics
- `/health` - Health check
- `/metrics` - Prometheus metrics

### 2. Hybrid RAG Engine

**Purpose**: Orchestrate intelligent document retrieval and answer generation

**Architecture**:

```python
Query Flow:
1. Vector Search (FAISS)
   - Convert query to embedding
   - Find top-k similar chunks
   - Return with similarity scores

2. Graph Reasoning (Neo4j)
   - Extract entity keywords
   - Search for matching entities
   - Multi-hop traversal for relationships

3. Permission Filtering
   - Check user department
   - Verify document access
   - Filter results (SECURITY-CRITICAL)

4. Context Pruning
   - Deduplicate sources
   - Sort by relevance
   - Truncate to token limit

5. LLM Generation (OpenAI)
   - Build context prompt
   - Generate answer
   - Extract sources
```

**Key Methods**:

- `query()`: Main query entry point
- `dependency_analysis()`: Analyze entity dependencies
- `_vector_search_step()`: Semantic search
- `_graph_reasoning_step()`: Relationship traversal
- `_apply_permissions()`: Security filtering
- `_prune_context()`: Context optimization

### 3. Vector Store (FAISS)

**Purpose**: Fast semantic similarity search over document chunks

**Implementation**:
- **Index Type**: FAISS IndexFlatL2 (exact L2 distance)
- **Embedding Model**: sentence-transformers/all-MiniLM-L6-v2 (384 dimensions)
- **Chunk Strategy**: 512 tokens with 50 token overlap
- **Storage**: Pickle for metadata, binary for FAISS index

**Operations**:
- `add_document()`: Chunk and embed document
- `search()`: Semantic similarity search
- `delete_document()`: Remove document chunks
- `save_index()`: Persist to disk

**Scaling Considerations**:
- For >1M vectors, consider FAISS IndexIVFFlat
- For production, migrate to Milvus or Weaviate
- Current implementation supports ~100K documents

### 4. Knowledge Graph (Neo4j)

**Purpose**: Store and query structured relationships between entities

**Schema**:

```cypher
// Node Types
(Document) - file metadata and content
(Project) - project entities
(System) - software systems
(Employee) - user entities
(Department) - organizational units

// Relationship Types
-[:BELONGS_TO]-> Department ownership
-[:AUTHORED_BY]-> Document authorship
-[:REFERENCES]-> Document/entity references
-[:DEPENDS_ON]-> System dependencies
```

**Key Operations**:

```cypher
// Add document with entities
MERGE (d:Document {id: $doc_id})
SET d.file_name = $file_name, ...
MERGE (dept:Department {name: $dept_name})
MERGE (d)-[:BELONGS_TO]->(dept)

// Multi-hop traversal
MATCH path = (start)-[*1..3]-(connected)
WHERE start.name = $entity
RETURN path

// Dependency analysis
MATCH (e:System {name: $name})
OPTIONAL MATCH (e)-[:DEPENDS_ON*]->(dep)
RETURN e, collect(dep) as dependencies
```

**Indexes**:
- Uniqueness constraints on IDs
- B-tree indexes on department, file_path
- Full-text indexes (optional, for text search)

### 5. Document Processing Pipeline

**Purpose**: Extract text and metadata from various document formats

**Supported Formats**:
- PDF (via PyMuPDF - fast and accurate)
- DOCX (via python-docx)
- XLSX (via openpyxl)
- TXT (raw text)
- Extensible for more formats

**Processing Steps**:

```python
1. File Validation
   - Check existence
   - Verify size limits
   - Calculate SHA-256 hash

2. Text Extraction
   - Format-specific extraction
   - Preserve text structure
   - Handle encoding issues

3. Metadata Extraction
   - File system metadata
   - Permission information
   - Department inference

4. Output
   - Extracted text
   - Document metadata dict
   - File hash for deduplication
```

**Performance**:
- Async processing with ThreadPoolExecutor
- Typical: 2-5 seconds per document
- Large PDFs: up to 30 seconds

### 6. Entity Extraction (NLP)

**Purpose**: Identify entities and relationships in documents

**Multi-Strategy Approach**:

**A. spaCy NER**:
```python
- PERSON → Employee entities
- ORG → Organization entities
- PRODUCT → System entities
```

**B. Regex Patterns**:
```python
- Project patterns: "Project Alpha", "Proj. Beta"
- System patterns: "Auth System", "API Platform"
- Department keywords: Finance, Engineering, etc.
```

**C. LLM Enhancement** (optional):
```python
- Send text sample to GPT-3.5/4
- Request structured JSON output
- Merge with other strategies
```

**Relationship Detection**:
- Co-occurrence analysis
- Keyword matching (authored by, depends on, etc.)
- Graph enrichment

### 7. Ingestion Service

**Purpose**: Orchestrate the complete document ingestion pipeline

**Workflow**:

```python
async def ingest_document(file_path):
    # 1. Process document
    doc_metadata = await document_processor.process_document(file_path)
    
    # 2. Extract entities
    entities = await entity_extractor.extract_entities(text, doc_metadata)
    
    # 3. Update knowledge graph
    node_id = await knowledge_graph.add_document(doc_metadata, entities)
    await knowledge_graph.add_relationships(relationships)
    
    # 4. Create vector embeddings
    chunk_ids = vector_store.add_document(doc_metadata, text)
    
    # 5. Save indexes
    vector_store.save_index()
    
    return result
```

**Error Handling**:
- Transactional semantics where possible
- Partial success handling
- Retry logic for transient failures
- Detailed error logging

### 8. Security & Permissions

**Purpose**: Enforce authentication, authorization, and access control

**Authentication Flow**:

```python
1. User submits credentials
2. LDAP authentication
3. Retrieve user groups and department
4. Generate JWT token with claims
5. Return token to client
```

**Authorization Checks**:

```python
def check_document_access(user, document):
    # Admin bypass
    if user.is_admin:
        return True
    
    # Department match
    if document.department == user.department:
        return True
    
    # Group membership
    if user.groups & document.allowed_groups:
        return True
    
    # Document owner
    if document.owner == user.username:
        return True
    
    return False
```

**Security Guarantees**:
- All permission checks at service layer
- LLM cannot bypass security logic
- Audit logging for all access
- No permission data in LLM context

### 9. Background Tasks (Celery)

**Purpose**: Asynchronous processing of long-running operations

**Task Types**:

**Immediate Tasks**:
- `ingest_single_document`: Process one document
- `batch_ingest_documents`: Process multiple documents
- `update_document`: Re-index updated document

**Periodic Tasks** (Celery Beat):
- `scan_and_ingest_documents`: Every 5 minutes (configurable)
- `cleanup_old_logs`: Daily at 2 AM

**Configuration**:
- Broker: Redis
- Result Backend: Redis
- Serializer: JSON
- Task time limit: 30 minutes
- Worker concurrency: 2-4 per worker

### 10. Database (PostgreSQL)

**Purpose**: Store metadata, audit logs, and user information

**Tables**:

```sql
-- Users table
users:
  - id, username, email, full_name
  - department, is_active, is_admin
  - ldap_dn, created_at, updated_at

-- Documents table
documents:
  - id, file_path, file_name, file_type
  - owner, department, permissions (JSON)
  - neo4j_node_id, vector_id
  - is_indexed, created_at, updated_at

-- Query audit logs
query_audit_logs:
  - id, user_id, query_text, query_type
  - results_count, response_time_ms
  - documents_accessed (JSON)
  - is_successful, error_message
  - created_at

-- Ingestion jobs
ingestion_jobs:
  - id, job_id, job_type, source_path
  - files_processed, files_failed
  - status, started_at, completed_at
```

## Data Flow Diagrams

### Query Execution

```
┌─────────┐
│  User   │
└────┬────┘
     │ 1. HTTP POST /query
     ▼
┌─────────────────┐
│   FastAPI       │
│   - Validate    │
│   - Authenticate│
└────┬────────────┘
     │ 2. Execute query
     ▼
┌─────────────────┐
│  Hybrid RAG     │
│  Engine         │
└─┬───────────┬───┘
  │           │
  │ 3a. Vector│ 3b. Graph
  ▼           ▼
┌──────┐   ┌────────┐
│FAISS │   │ Neo4j  │
└──┬───┘   └───┬────┘
   │           │
   │ 4a. Results│ 4b. Entities
   └─────┬─────┘
         ▼
   ┌─────────────┐
   │ Permission  │
   │ Filter      │
   └──────┬──────┘
          │ 5. Filtered results
          ▼
   ┌─────────────┐
   │ Context     │
   │ Pruning     │
   └──────┬──────┘
          │ 6. Optimized context
          ▼
   ┌─────────────┐
   │  LLM (GPT)  │
   └──────┬──────┘
          │ 7. Generated answer
          ▼
   ┌─────────────┐
   │  Response   │
   │  + Sources  │
   └─────────────┘
```

### Document Ingestion

```
┌──────────────┐
│ File Watcher │
│  or Manual   │
└──────┬───────┘
       │ 1. New/updated file
       ▼
┌──────────────┐
│ Celery Task  │
│ (Background) │
└──────┬───────┘
       │ 2. Async processing
       ▼
┌──────────────────┐
│ Document         │
│ Processor        │
│ - Extract text   │
│ - Get metadata   │
└────────┬─────────┘
         │ 3. Text + metadata
         ▼
┌──────────────────┐
│ Entity           │
│ Extractor        │
│ - spaCy NER      │
│ - Regex patterns │
│ - LLM (optional) │
└────┬─────────────┘
     │ 4. Entities + relationships
     ├───────────┬──────────┐
     ▼           ▼          ▼
┌────────┐ ┌──────────┐ ┌──────────┐
│ Neo4j  │ │  FAISS   │ │PostgreSQL│
│ Graph  │ │ Vectors  │ │ Metadata │
└────────┘ └──────────┘ └──────────┘
```

## Scaling Considerations

### Horizontal Scaling

**Web Tier**:
- Multiple FastAPI instances behind load balancer
- Stateless design enables easy scaling
- Session state in JWT tokens

**Worker Tier**:
- Scale Celery workers independently
- Autoscaling based on queue depth
- Workers on dedicated nodes

### Vertical Scaling

**Vector Search**:
- Current: FAISS in-memory (8GB RAM for 100K docs)
- Large scale: FAISS IVF index or Milvus cluster
- Consider GPU acceleration for embeddings

**Graph Database**:
- Neo4j can handle billions of nodes
- Current setup: 2GB heap suitable for 1M nodes
- Enterprise: Multi-node cluster with sharding

### Performance Optimization

**Caching**:
- Query result caching (Redis)
- Embedding caching for frequent queries
- Graph query result caching

**Indexing**:
- FAISS: Upgrade to IVFFlat for faster search
- Neo4j: Ensure all relationship types indexed
- PostgreSQL: Add indexes on query patterns

**Batch Processing**:
- Batch embedding generation (100-1000 docs)
- Bulk Neo4j inserts with transactions
- Parallel document processing

## Monitoring & Observability

### Key Metrics

**Application Metrics**:
- Request rate (req/sec)
- Request latency (p50, p95, p99)
- Error rate (4xx, 5xx)

**Business Metrics**:
- Queries per user per day
- Average confidence scores
- Document coverage (accessed vs total)

**System Metrics**:
- CPU/Memory utilization
- Database connection pool
- Celery queue depth

### Tracing

OpenTelemetry spans track:
- Full query execution
- Individual service calls
- Database queries
- LLM API calls

### Logging

Structured JSON logs include:
- Request ID for correlation
- User identity
- Execution time
- Error stack traces

## Security Architecture

### Defense in Depth

**Layer 1: Network**
- TLS/SSL for all connections
- Network segmentation
- Firewall rules

**Layer 2: Authentication**
- LDAP/AD integration
- JWT token validation
- Token expiration

**Layer 3: Authorization**
- Permission checks at service layer
- Document-level access control
- Admin privilege verification

**Layer 4: Data**
- No sensitive data in logs
- Encrypted data at rest
- Secure credential storage

### Threat Model

**Threats Addressed**:
- ✅ Unauthorized access
- ✅ Privilege escalation
- ✅ Data exfiltration
- ✅ Injection attacks
- ✅ Token theft

**Mitigations**:
- Mandatory authentication
- Service-layer authorization
- Audit logging
- Input validation
- Short-lived tokens

## Disaster Recovery

### Backup Strategy

**Critical Data**:
- PostgreSQL: Daily full + continuous WAL
- Neo4j: Daily snapshot
- Vector DB: Weekly backup (can rebuild)

**Recovery Procedures**:
- RTO: 4 hours
- RPO: 24 hours
- Automated restore scripts

### High Availability

**Database Tier**:
- PostgreSQL: Primary-replica setup
- Neo4j: Causal cluster (Enterprise)
- Redis: Sentinel or Cluster mode

**Application Tier**:
- Multiple replicas (K8s)
- Health checks and auto-restart
- Rolling updates

## Technology Choices

### Why These Technologies?

**FAISS**:
- ✅ Fast and accurate
- ✅ Open source
- ✅ Easy to deploy
- ❌ Limited distributed support (use Milvus for scale)

**Neo4j**:
- ✅ Best-in-class graph database
- ✅ Cypher query language
- ✅ ACID transactions
- ❌ Memory-intensive (optimize for production)

**FastAPI**:
- ✅ Modern async Python
- ✅ Auto-generated docs
- ✅ Fast performance
- ✅ Great type support

**Celery**:
- ✅ Mature task queue
- ✅ Wide adoption
- ✅ Rich ecosystem
- ❌ Some complexity (consider alternatives for simpler use cases)

**PostgreSQL**:
- ✅ Rock-solid reliability
- ✅ JSONB for semi-structured data
- ✅ Excellent tooling
- ✅ Strong consistency

## Future Enhancements

1. **Multi-modal Support**: Images, audio, video
2. **Advanced NER**: Fine-tuned models for domain entities
3. **Query Expansion**: Synonym expansion, query reformulation
4. **Federated Search**: Multiple knowledge bases
5. **Active Learning**: User feedback loop for improvements
6. **Graph Algorithms**: PageRank, community detection
7. **Real-time Updates**: Stream processing for live updates
8. **Multi-tenancy**: Isolated tenants with shared infrastructure

