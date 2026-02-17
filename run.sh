#!/bin/bash

# Learning Quiz Platform - Run Script
# This script sets up and runs the Flask application

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo -e "${BLUE}======================================${NC}"
echo -e "${BLUE}   Learning Quiz Platform${NC}"
echo -e "${BLUE}======================================${NC}"
echo ""

# Check for Python 3
echo -e "${YELLOW}Checking Python installation...${NC}"
if command -v python3 &> /dev/null; then
    PYTHON_CMD="python3"
    PIP_CMD="pip3"
elif command -v python &> /dev/null; then
    PYTHON_CMD="python"
    PIP_CMD="pip"
else
    echo -e "${RED}Error: Python is not installed. Please install Python 3.8 or higher.${NC}"
    exit 1
fi

PYTHON_VERSION=$($PYTHON_CMD --version 2>&1 | cut -d' ' -f2)
echo -e "${GREEN}Found Python $PYTHON_VERSION${NC}"

# Create virtual environment if it doesn't exist
VENV_DIR="$SCRIPT_DIR/venv"
if [ ! -d "$VENV_DIR" ]; then
    echo ""
    echo -e "${YELLOW}Creating virtual environment...${NC}"
    $PYTHON_CMD -m venv "$VENV_DIR"
    echo -e "${GREEN}Virtual environment created.${NC}"
fi

# Activate virtual environment
echo ""
echo -e "${YELLOW}Activating virtual environment...${NC}"
source "$VENV_DIR/bin/activate"
echo -e "${GREEN}Virtual environment activated.${NC}"

# Upgrade pip
echo ""
echo -e "${YELLOW}Upgrading pip...${NC}"
pip install --upgrade pip --quiet

# Install dependencies
echo ""
echo -e "${YELLOW}Installing dependencies...${NC}"
pip install -r requirements.txt --quiet

# Install additional dependencies that may be missing from requirements.txt
pip install pdfplumber openpyxl --quiet 2>/dev/null || true

echo -e "${GREEN}Dependencies installed.${NC}"

# Set environment variables
export FLASK_ENV=development
export FLASK_DEBUG=true
export PORT=${PORT:-5002}

# Run database migrations if database exists
if [ -f "$SCRIPT_DIR/instance/database.db" ]; then
    echo ""
    echo -e "${YELLOW}Running database migrations...${NC}"
    $PYTHON_CMD migrate_db.py
    echo -e "${GREEN}Migrations complete.${NC}"
fi

echo ""
echo -e "${YELLOW}Starting the application...${NC}"
echo ""
echo -e "${GREEN}======================================${NC}"
echo -e "${GREEN}   Server running at:${NC}"
echo -e "${GREEN}   http://localhost:$PORT${NC}"
echo -e "${GREEN}======================================${NC}"
echo ""
echo -e "${BLUE}Press Ctrl+C to stop the server${NC}"
echo ""

# Run the application
$PYTHON_CMD app.py
