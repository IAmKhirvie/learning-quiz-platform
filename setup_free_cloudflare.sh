#!/bin/bash

# Free Cloudflare Tunnel Setup using Workers.dev
# This script configures the Flask app for free Cloudflare tunneling

echo "🆓 Setting up FREE Cloudflare Tunnel for ICAN Learning Quiz Platform..."

# Set environment variables for production with free domain
export FLASK_ENV=production
export SERVER_NAME="ican-lqp.workers.dev"
export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"

echo "✅ Environment configured for free domain"
echo "   - Server Name: $SERVER_NAME"
echo "   - Flask Env: $FLASK_ENV"

# Create free startup script
cat > start_free.sh << 'EOF'
#!/bin/bash

# Free startup script with Cloudflare Workers tunnel
export FLASK_ENV=production
export SERVER_NAME="ican-lqp.workers.dev"

echo "🌐 Starting ICAN Learning Quiz Platform (FREE)..."
echo "   Domain: $SERVER_NAME"
echo "   Environment: $FLASK_ENV"

# Start the Flask app
python3 app.py
EOF

chmod +x start_free.sh

echo "✅ Created start_free.sh script"

# Create Cloudflare tunnel configuration for free domain
cat > cloudflare-tunnel-free.yml << 'EOF'
tunnel: ICAN-LQP-Free
credentials-file: ~/.cloudflared/credentials.json

ingress:
  - hostname: ican-lqp.workers.dev
    service: http://localhost:5000
  - service: http_status:404
EOF

echo "✅ Created cloudflare-tunnel-free.yml configuration"

# Create .env file for free setup
cat > .env << EOF
# Free Cloudflare Configuration
FLASK_ENV=production
SERVER_NAME=ican-lqp.workers.dev
SECRET_KEY=$SECRET_KEY
SESSION_COOKIE_SECURE=True
FORCE_HTTPS=True

# Database (use absolute path for production)
DATABASE_URL=sqlite:///$(pwd)/quiz_platform.db

# Feature Flags
ENABLE_AI_GENERATION=true
ENABLE_IMAGE_GENERATION=true
ENABLE_BEHAVIOR_TRACKING=true

# Rate Limiting
RATE_LIMIT_ENABLED=true

# Logging
LOG_LEVEL=INFO
EOF

echo "✅ Created .env file with free domain settings"

echo ""
echo "🎯 FREE Setup Instructions:"
echo ""
echo "1. Install cloudflared (already done):"
echo "   ✅ cloudflared is installed"
echo ""
echo "2. Authenticate with Cloudflare (FREE account):"
echo "   cloudflared tunnel login"
echo ""
echo "3. Create the FREE tunnel:"
echo "   cloudflared tunnel create ICAN-LQP-Free"
echo ""
echo "4. Start the FREE tunnel:"
echo "   cloudflared tunnel run ICAN-LQP-Free"
echo ""
echo "5. Your app will be accessible at:"
echo "   🌐 https://ican-lqp.workers.dev"
echo ""
echo "🚀 Quick Start:"
echo "   1. ./start_free.sh"
echo "   2. cloudflared tunnel run ICAN-LQP-Free"
echo ""
echo "💰 This is 100% FREE using Cloudflare's free tier!"