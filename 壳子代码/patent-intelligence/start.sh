#!/bin/bash
# Start patent intelligence analysis system
# Usage: ./start.sh [port]

PORT=${1:-8000}

echo "=== Patent Intelligence Analysis System ==="
echo "Starting on port $PORT..."

# Install dependencies if needed
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
else
    source venv/bin/activate
fi

# Check .env
if [ ! -f ".env" ]; then
    echo "WARNING: .env not found. Copy .env.example to .env and add your API token."
    echo "cp .env.example .env"
fi

# Start server
python -m uvicorn app:app --app-dir backend --host "${HOST:-0.0.0.0}" --port "$PORT"
