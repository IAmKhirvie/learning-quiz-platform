#!/bin/bash

# Production startup script with Cloudflare tunnel support
export FLASK_ENV=production
export SERVER_NAME="ican-lqp.com"

echo "🌐 Starting ICAN Learning Quiz Platform for Cloudflare Tunnel..."
echo "   Domain: $SERVER_NAME"
echo "   Environment: $FLASK_ENV"

# Start the Flask app
python3 app.py
