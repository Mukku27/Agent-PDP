#!/bin/bash
set -e

echo "=== ArmorIQ-mini Setup ==="

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example — add your GEMINI_API_KEY"
fi

echo "Installing backend dependencies..."
cd agent-backend
pip install -e ".[dev]" -q
cd ..

echo "Installing custom MCP server dependencies..."
cd custom-mcp-server
pip install mcp fastmcp -q
cd ..

echo "Installing dashboard dependencies..."
cd dashboard
npm install --silent
cd ..

echo "Running tests..."
cd agent-backend
pytest tests/ -v
cd ..

echo ""
echo "=== Ready! ==="
echo "Terminal 1: cd agent-backend && uvicorn app.main:app --reload --port 8000"
echo "Terminal 2: cd dashboard && npm run dev"
echo "Open: http://localhost:3000"
