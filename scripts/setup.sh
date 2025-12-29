#!/bin/bash

# Setup script for Enterprise Knowledge Assistant
# This script sets up the development environment

set -e  # Exit on error

echo "🚀 Enterprise Knowledge Assistant - Setup Script"
echo "================================================="
echo ""

# Check if Python 3.10+ is installed
echo "Checking Python version..."
python_version=$(python --version 2>&1 | awk '{print $2}')
required_version="3.10"

if [[ "$(printf '%s\n' "$required_version" "$python_version" | sort -V | head -n1)" != "$required_version" ]]; then
    echo "❌ Error: Python 3.10+ is required. Found: $python_version"
    exit 1
fi
echo "✅ Python version: $python_version"

# Check if venv exists
if [ ! -d "venv" ]; then
    echo "❌ Virtual environment not found"
    echo "Please create and activate a virtual environment first:"
    echo "  python -m venv venv"
    echo "  source venv/bin/activate  # On Windows: venv\\Scripts\\activate"
    exit 1
fi

echo "✅ Virtual environment found"

# Install dependencies
echo ""
echo "📦 Installing Python dependencies..."
pip install -r requirements.txt

# Download spaCy model
echo ""
echo "📥 Downloading spaCy language model..."
python -m spacy download en_core_web_sm

# Create directories
echo ""
echo "📁 Creating data directories..."
mkdir -p data/shared_drives
mkdir -p data/vector_db
mkdir -p logs

echo "✅ Directories created"

# Check if Docker is installed
echo ""
echo "🐳 Checking Docker..."
if command -v docker &> /dev/null; then
    echo "✅ Docker is installed"
    docker_version=$(docker --version)
    echo "   Version: $docker_version"
else
    echo "⚠️  Docker not found. Install Docker to run services with docker-compose"
fi

# Check if docker-compose is installed
if command -v docker-compose &> /dev/null; then
    echo "✅ Docker Compose is installed"
    compose_version=$(docker-compose --version)
    echo "   Version: $compose_version"
else
    echo "⚠️  Docker Compose not found"
fi

echo ""
echo "=========================================="
echo "✅ Setup complete!"
echo "=========================================="
echo ""
echo "Next steps:"
echo ""
echo "1. Configure environment variables:"
echo "   - Review and edit .env.dev with your settings"
echo "   - Set OPENAI_API_KEY if you want LLM features"
echo ""
echo "2. Start services with Docker Compose:"
echo "   docker-compose up -d"
echo ""
echo "3. Initialize database:"
echo "   docker-compose exec web python scripts/init_db.py"
echo ""
echo "4. Test ingestion:"
echo "   docker-compose exec web python scripts/test_ingestion.py"
echo ""
echo "5. Access the API:"
echo "   - API Docs: http://localhost:8000/docs"
echo "   - Neo4j Browser: http://localhost:7474"
echo "   - Flower: http://localhost:5555"
echo ""
echo "For more information, see:"
echo "  - README.md"
echo "  - docs/QUICKSTART.md"
echo "  - docs/ARCHITECTURE.md"
echo ""
echo "Happy coding! 🎉"

