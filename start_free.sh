#!/bin/bash

# Free startup script with Cloudflare Workers tunnel
export FLASK_ENV=production
export SERVER_NAME="ican-lqp.workers.dev"

echo "🌐 Starting ICAN Learning Quiz Platform (FREE)..."
echo "   Domain: $SERVER_NAME"
echo "   Environment: $FLASK_ENV"

# Start the Flask app
python3 app.py
