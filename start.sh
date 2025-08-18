#!/bin/bash

# Log Ingestion Microservice Startup Script

echo "🚀 Starting Log Ingestion Microservice"
echo "======================================"

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 is not installed. Please install Python 3.8 or higher."
    exit 1
fi

# Check if pip is installed
if ! command -v pip &> /dev/null; then
    echo "❌ pip is not installed. Please install pip."
    exit 1
fi

# Install dependencies
echo "📦 Installing dependencies..."
pip install -r requirements.txt

if [ $? -ne 0 ]; then
    echo "❌ Failed to install dependencies."
    exit 1
fi

echo "✅ Dependencies installed successfully."

# Start the service
echo "🌟 Starting the service on http://localhost:8000"
echo "📚 API documentation will be available at http://localhost:8000/docs"
echo "🔄 Press Ctrl+C to stop the service"
echo ""

python main.py