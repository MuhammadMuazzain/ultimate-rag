# Enterprise Knowledge Assistant

A production-grade enterprise knowledge management system using hybrid RAG (Retrieval-Augmented Generation) with knowledge graphs, vector search, and advanced reasoning capabilities.

## 🚀 Features

### Core Capabilities
- **Hybrid RAG Architecture**: Combines vector search (FAISS) with graph traversal (Neo4j) for superior retrieval
- **Knowledge Graph**: Entities (Projects, Systems, Documents, Employees, Departments) with relationships
- **Multi-hop Reasoning**: Traverse relationships to answer complex queries
- **Dependency Analysis**: Impact analysis showing cascading dependencies
- **Context Pruning**: Intelligent context filtering to optimize LLM input

### Document Processing
- **Multi-format Support**: PDF, DOCX, XLSX, TXT, and more
- **Incremental Updates**: File watcher for real-time document changes
- **Batch Processing**: Efficient batch ingestion with Celery
- **Text Extraction**: Advanced extraction using PyMuPDF, python-docx, openpyxl

### Enterprise Security
- **LDAP/Active Directory Integration**: Enterprise authentication
- **Role-Based Access Control (RBAC)**: Department and group-based permissions
- **Permission-Aware Retrieval**: All queries filtered by user permissions
- **Audit Logging**: Complete audit trail of all queries and access

### Production Engineering
- **Containerization**: Docker and Kubernetes ready
- **Background Jobs**: Celery task queue for async processing
- **Monitoring**: Prometheus metrics and OpenTelemetry tracing
- **High Availability**: Scalable architecture with load balancing
- **Structured Logging**: JSON logs with trace correlation

## 📋 Prerequisites

- Python 3.10+
- PostgreSQL 15+
- Neo4j 5.14+
- Redis 7+
- Docker & Docker Compose (optional)

## 🛠️ Installation

### Quick Start with Docker Compose

```bash
# Clone the repository
git clone <repository-url>
cd rag-ultimate

# Start all services
docker-compose up -d

# Initialize database
docker-compose exec web python scripts/init_db.py

# Check service health
docker-compose ps
```

Access the application:
- API: http://localhost:8000
- API Docs: http://localhost:8000/docs
- Neo4j Browser: http://localhost:7474
- Flower (Celery Monitoring): http://localhost:5555

### Manual Installation

```bash
# Create and activate virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Download spaCy model
python -m spacy download en_core_web_sm

# Create directories
make setup

# Initialize database
python scripts/init_db.py

# Start services (separate terminals)
# Terminal 1: Web API
make dev

# Terminal 2: Celery Worker
make worker

# Terminal 3: Celery Beat (scheduler)
celery -A app.celery_app beat --loglevel=info

# Terminal 4: Flower (monitoring)
make flower
```

## 📁 Project Structure

```
rag-ultimate/
├── app/
│   ├── api/                    # API routes and dependencies
│   │   ├── deps.py            # Auth dependencies
│   │   └── routes.py          # API endpoints
│   ├── services/              # Core business logic
│   │   ├── document_processor.py    # Document extraction
│   │   ├── entity_extractor.py      # NLP entity extraction
│   │   ├── file_watcher.py          # File system monitoring
│   │   ├── hybrid_rag.py            # RAG query engine
│   │   ├── ingestion_service.py     # Ingestion orchestration
│   │   ├── knowledge_graph.py       # Neo4j integration
│   │   └── vector_store.py          # Vector database (FAISS)
│   ├── config.py              # Configuration management
│   ├── database.py            # PostgreSQL models
│   ├── logging.py             # Structured logging
│   ├── security.py            # Auth & permissions
│   ├── celery_app.py          # Celery configuration
│   ├── tasks.py               # Background tasks
│   └── main.py                # FastAPI application
├── k8s/                       # Kubernetes manifests
├── scripts/                   # Utility scripts
├── data/                      # Data storage
│   ├── shared_drives/         # Document source
│   └── vector_db/             # Vector embeddings
├── logs/                      # Application logs
├── docker-compose.yml         # Docker Compose config
├── Dockerfile                 # Container image
├── Makefile                   # Common commands
└── requirements.txt           # Python dependencies
```

## 🔧 Configuration

Configuration is managed through environment variables. Copy `.env.dev.example` to `.env.dev` and configure:

### Required Settings

```bash
# Security
SECRET_KEY=your-secure-secret-key
OPENAI_API_KEY=your-openai-api-key

# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-neo4j-password

# PostgreSQL
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/knowledge_assistant

# LDAP (for production)
LDAP_SERVER=ldap://your-ldap-server:389
LDAP_BASE_DN=dc=example,dc=com
LDAP_BIND_DN=cn=admin,dc=example,dc=com
LDAP_BIND_PASSWORD=your-ldap-password
```

See `.env.dev.example` for all available settings.

## 📚 Usage

### API Authentication

```bash
# Login with LDAP credentials
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "your-username", "password": "your-password"}'

# Returns: {"access_token": "eyJ...", "token_type": "bearer", "user": {...}}
```

### Querying the Knowledge Base

```bash
# Query with authentication
curl -X POST http://localhost:8000/api/v1/query \
  -H "Authorization: Bearer <your-token>" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What documents reference Project Alpha?",
    "query_type": "general",
    "max_hops": 2
  }'
```

### Dependency Analysis

```bash
# Analyze entity dependencies
curl -X POST http://localhost:8000/api/v1/query/dependency-analysis \
  -H "Authorization: Bearer <your-token>" \
  -H "Content-Type: application/json" \
  -d '{
    "entity_name": "Authentication System",
    "entity_type": "System"
  }'
```

### Document Ingestion (Admin)

```bash
# Ingest single document
curl -X POST http://localhost:8000/api/v1/ingest/document \
  -H "Authorization: Bearer <admin-token>" \
  -H "Content-Type: application/json" \
  -d '{"file_path": "/path/to/document.pdf"}'

# Trigger full scan
curl -X POST http://localhost:8000/api/v1/ingest/scan \
  -H "Authorization: Bearer <admin-token>"

# Check task status
curl http://localhost:8000/api/v1/ingest/task/<task-id> \
  -H "Authorization: Bearer <admin-token>"
```

## 🏗️ Architecture

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                          Client Applications                      │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                      FastAPI Application                          │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │     Auth     │  │    Query     │  │  Ingestion   │          │
│  │  (LDAP/JWT)  │  │   Engine     │  │   Service    │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
└─────────────────────────────────────────────────────────────────┘
                             │
            ┌────────────────┼────────────────┐
            ▼                ▼                ▼
┌──────────────────┐ ┌──────────────┐ ┌──────────────┐
│  Vector Store    │ │   Neo4j      │ │  PostgreSQL  │
│     (FAISS)      │ │  Knowledge   │ │   Metadata   │
│                  │ │    Graph     │ │  & Audit Log │
└──────────────────┘ └──────────────┘ └──────────────┘
            │                │                │
            └────────────────┼────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Celery Workers                               │
│  ┌──────────────────────────────────────────────────────┐       │
│  │  Background Tasks: Ingestion, Scanning, Maintenance  │       │
│  └──────────────────────────────────────────────────────┘       │
└─────────────────────────────────────────────────────────────────┘
```

### Query Flow

```
1. User Query
   ↓
2. Vector Search (Semantic Similarity)
   ↓
3. Graph Traversal (Relationships)
   ↓
4. Permission Filtering (Security)
   ↓
5. Context Pruning (Optimization)
   ↓
6. LLM Generation (Answer)
   ↓
7. Response with Sources
```

### Ingestion Pipeline

```
1. File Detection (Watcher/Scanner)
   ↓
2. Document Processing (Text Extraction)
   ↓
3. Entity Extraction (NLP + LLM)
   ↓
4. Knowledge Graph Update (Neo4j)
   ↓
5. Vector Embedding (Sentence Transformers)
   ↓
6. Metadata Storage (PostgreSQL)
```

## 🔒 Security Architecture

### Permission System

The system enforces multi-level security:

1. **LDAP Authentication**: All users must authenticate via LDAP/AD
2. **Department-Level Access**: Documents filtered by user's department
3. **Group-Based Permissions**: Access control via LDAP groups
4. **Document Ownership**: Owners have full access to their documents
5. **Admin Override**: Admin users can access all documents

**Critical**: Permission checks are enforced at the service layer and **cannot be bypassed by LLM logic**.

### Audit Logging

All queries are logged with:
- User identity
- Query text and parameters
- Documents accessed
- Response time
- Success/failure status

## 📊 Monitoring & Operations

### Health Checks

```bash
# Application health
curl http://localhost:8000/health

# Celery worker health
celery -A app.celery_app inspect ping
```

### Metrics

Prometheus metrics are exposed at `/metrics`:

```bash
curl http://localhost:8000/metrics
```

Key metrics:
- `http_requests_total`: Total HTTP requests
- `http_request_duration_seconds`: Request latency
- Custom business metrics via OpenTelemetry

### Logs

Structured JSON logs are written to `./logs/app.log`:

```bash
# View logs
tail -f logs/app.log | jq .

# Search for errors
cat logs/app.log | jq 'select(.level=="ERROR")'

# View specific user's queries
cat logs/app.log | jq 'select(.message | contains("username"))'
```

## 🚀 Deployment

### Docker Deployment

```bash
# Build and start
docker-compose up -d

# Scale workers
docker-compose up -d --scale celery_worker=5

# View logs
docker-compose logs -f web

# Stop all services
docker-compose down
```

### Kubernetes Deployment

```bash
# Apply manifests
kubectl apply -f k8s/

# Check status
kubectl get pods
kubectl get services

# Scale deployment
kubectl scale deployment knowledge-assistant-web --replicas=5

# View logs
kubectl logs -f deployment/knowledge-assistant-web
```

## 🧪 Testing

```bash
# Run test ingestion
python scripts/test_ingestion.py

# Test API endpoints (requires running services)
# See docs/API_TESTING.md for comprehensive examples
```

## 🔧 Maintenance

### Database Migrations

```bash
# Create migration
alembic revision --autogenerate -m "description"

# Apply migrations
alembic upgrade head

# Rollback
alembic downgrade -1
```

### Vector Index Rebuild

If you need to rebuild the vector index:

```bash
# Backup existing index
cp -r data/vector_db data/vector_db.backup

# Clear and rebuild (via API)
curl -X POST http://localhost:8000/api/v1/admin/rebuild-index \
  -H "Authorization: Bearer <admin-token>"
```

## 📖 Additional Documentation

- [Architecture Documentation](docs/ARCHITECTURE.md)
- [API Reference](docs/API_REFERENCE.md)
- [Deployment Guide](docs/DEPLOYMENT.md)
- [Security Guide](docs/SECURITY.md)
- [Development Guide](docs/DEVELOPMENT.md)

## 🤝 Contributing

1. Follow PEP 8 style guide
2. Add type hints to all functions
3. Write docstrings with contracts
4. Add tests for new features
5. Update documentation

## 📄 License

Proprietary - All Rights Reserved

## 🆘 Support

For issues and questions:
- Check documentation in `docs/`
- Review logs in `logs/app.log`
- Monitor Celery tasks in Flower: http://localhost:5555

## 🎯 Production Checklist

Before deploying to production:

- [ ] Change all default passwords
- [ ] Set strong `SECRET_KEY`
- [ ] Configure production LDAP server
- [ ] Set up SSL/TLS certificates
- [ ] Configure production database backups
- [ ] Set up log aggregation (ELK, Splunk, etc.)
- [ ] Configure alert monitoring
- [ ] Review and test security permissions
- [ ] Load test the API
- [ ] Set up disaster recovery plan
- [ ] Document operational runbooks

