# Installation Instructions

## Quick Installation Guide

### Step 1: Prerequisites

Ensure you have Python 3.10 in your virtual environment:

```bash
python --version
# Should show Python 3.10.x
```

### Step 2: Install Dependencies

```bash
# Install all Python packages
pip install -r requirements.txt

# Download spaCy language model
python -m spacy download en_core_web_sm
```

### Step 3: Create Environment File

Since `.env.dev` file creation is restricted, copy the example file:

```bash
# On Windows PowerShell:
Copy-Item env.example .env.dev

# On Linux/Mac:
cp env.example .env.dev
```

Then edit `.env.dev` with your configuration:
- Set `OPENAI_API_KEY` if you have one
- Update database URLs if using external databases
- Configure LDAP settings for your organization

### Step 4: Create Data Directories

```bash
# Windows PowerShell:
New-Item -ItemType Directory -Force -Path data\shared_drives
New-Item -ItemType Directory -Force -Path data\vector_db
New-Item -ItemType Directory -Force -Path logs

# Linux/Mac:
mkdir -p data/shared_drives data/vector_db logs
```

### Step 5: Start Services with Docker

```bash
# Build and start all services
docker-compose up -d

# Wait for services to be healthy (check status)
docker-compose ps

# Initialize the database
docker-compose exec web python scripts/init_db.py
```

### Step 6: Verify Installation

```bash
# Check API health
curl http://localhost:8000/health

# Access API documentation
# Open browser: http://localhost:8000/docs
```

### Step 7: Test Document Ingestion

```bash
# Run test ingestion
docker-compose exec web python scripts/test_ingestion.py
```

## Troubleshooting

### Issue: "Cannot create .env.dev file"

**Solution**: Use `env.example` as a template and manually create the file, or use the environment variables directly in `docker-compose.yml`.

### Issue: "Docker services not starting"

**Solution**: 
```bash
# Check logs
docker-compose logs

# Restart services
docker-compose restart

# If issues persist, rebuild
docker-compose down
docker-compose build --no-cache
docker-compose up -d
```

### Issue: "Neo4j connection refused"

**Solution**: 
```bash
# Wait for Neo4j to fully start (can take 30-60 seconds)
docker-compose logs neo4j

# Verify Neo4j is running
curl http://localhost:7474
```

### Issue: "Module not found errors"

**Solution**:
```bash
# Ensure virtual environment is activated
# Windows:
.\venv\Scripts\activate

# Linux/Mac:
source venv/bin/activate

# Reinstall dependencies
pip install -r requirements.txt
```

## Next Steps

1. **Configure LDAP**: Update LDAP settings in your environment file
2. **Add Documents**: Copy documents to `data/shared_drives/`
3. **Start Ingestion**: Trigger document scanning via API
4. **Query the System**: Use the API to query your knowledge base

See `docs/QUICKSTART.md` for a complete tutorial.

## Support

- Documentation: `docs/` directory
- Logs: `docker-compose logs -f web`
- Issues: Check logs and documentation first

