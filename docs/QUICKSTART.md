# Quick Start Guide

Get the Enterprise Knowledge Assistant up and running in 15 minutes.

## Prerequisites

- Docker Desktop installed
- 16GB RAM minimum
- 20GB free disk space
- Internet connection (for Docker images and Python packages)

## Step 1: Clone and Setup

```bash
# Navigate to project directory
cd rag-ultimate

# Create data directories
mkdir -p data/shared_drives data/vector_db logs
```

## Step 2: Start Services

```bash
# Start all services with Docker Compose
docker-compose up -d

# Wait for services to be healthy (2-3 minutes)
docker-compose ps
```

You should see all services as "healthy":
- `knowledge_assistant_web`
- `knowledge_assistant_celery_worker`
- `knowledge_assistant_postgres`
- `knowledge_assistant_neo4j`
- `knowledge_assistant_redis`

## Step 3: Initialize Database

```bash
# Initialize PostgreSQL tables
docker-compose exec web python scripts/init_db.py
```

## Step 4: Add Test Documents

```bash
# Create a test document
cat > data/shared_drives/test_document.txt << 'EOF'
# Project Alpha Overview

Project Alpha is an authentication system for the Finance department.
It integrates with the Payment System and the User Database.

The project is managed by John Doe (john.doe@example.com).
Key systems involved:
- Authentication Service
- Payment Gateway
- Database System

This document describes the architecture and dependencies.
EOF

# Ingest the test document
docker-compose exec web python scripts/test_ingestion.py
```

Expected output:
```
Ingestion result:
  Status: success
  File: test_document.txt
  Entities: 8
  Chunks: 3
  Processing time: 2.5s
```

## Step 5: Access the Application

**API Swagger UI**: http://localhost:8000/docs

**Neo4j Browser**: http://localhost:7474
- Username: `neo4j`
- Password: `devpassword123`

**Flower (Celery Monitor)**: http://localhost:5555

## Step 6: Test the API

### 1. Login (for LDAP testing, use mock mode)

For testing without LDAP, you can create a test token:

```python
# In Python shell
from app.security import security_manager

token = security_manager.create_access_token({
    "sub": "test_user",
    "email": "test@example.com",
    "full_name": "Test User",
    "department": "Engineering",
    "is_admin": True,
    "groups": []
})
print(f"Test token: {token}")
```

### 2. Query the Knowledge Base

```bash
# Set your token
TOKEN="your-token-from-above"

# Query
curl -X POST http://localhost:8000/api/v1/query \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What is Project Alpha?",
    "query_type": "general",
    "max_hops": 2
  }'
```

Expected response:
```json
{
  "answer": "Project Alpha is an authentication system for the Finance department...",
  "sources": [
    {
      "file_name": "test_document.txt",
      "file_path": "/app/data/shared_drives/test_document.txt",
      "department": null
    }
  ],
  "reasoning": [
    "1. Vector search found 3 semantically similar chunks",
    "2. Graph search found 5 related entities",
    "3. Permission filtering reduced results to 3 accessible items",
    "4. Context pruning selected top 3 most relevant chunks",
    "5. Generated answer using LLM with pruned context"
  ],
  "confidence": 0.85
}
```

### 3. Search Entities

```bash
curl "http://localhost:8000/api/v1/search/entities?query=Alpha" \
  -H "Authorization: Bearer $TOKEN"
```

### 4. Check Statistics

```bash
curl http://localhost:8000/api/v1/stats \
  -H "Authorization: Bearer $TOKEN"
```

## Step 7: Add More Documents

```bash
# Copy your documents to the shared drives folder
cp /path/to/your/documents/*.pdf data/shared_drives/

# Trigger ingestion scan
curl -X POST http://localhost:8000/api/v1/ingest/scan \
  -H "Authorization: Bearer $TOKEN"

# Check task status (get task_id from previous response)
curl http://localhost:8000/api/v1/ingest/task/<task-id> \
  -H "Authorization: Bearer $TOKEN"
```

## Common Commands

```bash
# View logs
docker-compose logs -f web

# Restart a service
docker-compose restart web

# Stop all services
docker-compose down

# Start all services
docker-compose up -d

# Execute command in container
docker-compose exec web python scripts/your_script.py

# View Neo4j data
# Open http://localhost:7474 and run:
MATCH (n) RETURN n LIMIT 25

# Check Celery tasks
# Open http://localhost:5555
```

## Troubleshooting

### Services Not Starting

```bash
# Check service status
docker-compose ps

# View logs for specific service
docker-compose logs postgres
docker-compose logs neo4j
docker-compose logs web

# Restart services
docker-compose restart
```

### Neo4j Connection Issues

```bash
# Check Neo4j logs
docker-compose logs neo4j

# Verify Neo4j is accessible
curl http://localhost:7474

# Reset Neo4j password
docker-compose exec neo4j cypher-shell -u neo4j -p neo4j
# Then change password
```

### "No module named 'app'" Error

```bash
# Rebuild the image
docker-compose build web

# Restart the service
docker-compose up -d web
```

### Out of Memory

```bash
# Check Docker resources
docker stats

# Increase Docker memory in Docker Desktop settings
# Recommended: 8GB minimum, 16GB preferred
```

### Vector Index Empty

```bash
# Re-run ingestion
docker-compose exec web python scripts/test_ingestion.py

# Or trigger full scan
curl -X POST http://localhost:8000/api/v1/ingest/scan \
  -H "Authorization: Bearer $TOKEN"
```

## Next Steps

1. **Configure LDAP**: Edit `docker-compose.yml` or `.env.dev` with your LDAP server details
2. **Add Real Documents**: Copy documents to `data/shared_drives/`
3. **Set Up Production**: See [DEPLOYMENT.md](DEPLOYMENT.md) for production setup
4. **Customize Entities**: Modify entity extraction patterns in `app/services/entity_extractor.py`
5. **Tune Performance**: Adjust chunk sizes, embedding models, and resource limits

## Learning Resources

- **API Documentation**: http://localhost:8000/docs
- **Architecture**: [docs/ARCHITECTURE.md](ARCHITECTURE.md)
- **Deployment**: [docs/DEPLOYMENT.md](DEPLOYMENT.md)
- **API Reference**: [docs/API_REFERENCE.md](API_REFERENCE.md)

## Getting Help

If you encounter issues:

1. Check logs: `docker-compose logs -f web`
2. Verify services: `docker-compose ps`
3. Check disk space: `df -h`
4. Review documentation in `docs/`
5. Search logs for errors: `docker-compose logs web | grep ERROR`

## Cleanup

To completely remove all data and start fresh:

```bash
# Stop and remove all containers
docker-compose down -v

# Remove data directories
rm -rf data logs

# Recreate directories
mkdir -p data/shared_drives data/vector_db logs

# Start fresh
docker-compose up -d
docker-compose exec web python scripts/init_db.py
```

## What's Next?

Now that you have the system running:

1. **Ingest Your Documents**: Copy your company documents to `data/shared_drives/`
2. **Test Queries**: Try various natural language queries
3. **Explore Neo4j**: Visualize the knowledge graph at http://localhost:7474
4. **Monitor Performance**: Check Flower dashboard at http://localhost:5555
5. **Configure for Production**: Follow the [Deployment Guide](DEPLOYMENT.md)

Enjoy using the Enterprise Knowledge Assistant! 🚀

