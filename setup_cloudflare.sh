#!/bin/bash

# Cloudflare Tunnel Setup Script for ICAN-LQP.com
# This script configures the Flask app for Cloudflare tunneling

echo "🚀 Setting up Cloudflare Tunnel for ICAN-LQP.com..."

# Set environment variables for production
export FLASK_ENV=production
export SERVER_NAME="ican-lqp.com"
export SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"

echo "✅ Environment configured for production"
echo "   - Server Name: $SERVER_NAME"
echo "   - Flask Env: $FLASK_ENV"

# Create production startup script
cat > start_production.sh << 'EOF'
#!/bin/bash

# Production startup script with Cloudflare tunnel support
export FLASK_ENV=production
export SERVER_NAME="ican-lqp.com"

echo "🌐 Starting ICAN Learning Quiz Platform for Cloudflare Tunnel..."
echo "   Domain: $SERVER_NAME"
echo "   Environment: $FLASK_ENV"

# Start the Flask app
python3 app.py
EOF

chmod +x start_production.sh

echo "✅ Created start_production.sh script"

# Create Cloudflare tunnel configuration file
cat > cloudflare-tunnel.yml << 'EOF'
tunnel: ICAN-LQP-Tunnel
credentials-file: ~/.cloudflared/credentials.json

ingress:
  - hostname: ican-lqp.com
    service: http://localhost:5000
  - hostname: www.ican-lqp.com
    service: http://localhost:5000
  - service: http_status:404
EOF

echo "✅ Created cloudflare-tunnel.yml configuration"

# Create .env file for production
cat > .env << EOF
# Production Configuration
FLASK_ENV=production
SERVER_NAME=ican-lqp.com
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

echo "✅ Created .env file with production settings"

# Instructions for Cloudflare setup
echo ""
echo "📋 Next Steps for Cloudflare Tunnel Setup:"
echo ""
echo "1. Install cloudflared:"
echo "   brew install cloudflared  # macOS"
echo "   # or download from https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/installing-and-running/"
echo ""
echo "2. Authenticate with Cloudflare:"
echo "   cloudflared tunnel login"
echo ""
echo "3. Create the tunnel:"
echo "   cloudflared tunnel create ICAN-LQP-Tunnel"
echo ""
echo "4. Start the tunnel:"
echo "   cloudflared tunnel run ICAN-LQP-Tunnel"
echo ""
echo "5. In Cloudflare dashboard, add CNAME records:"
echo "   ican-lqp.com -> ICAN-LQP-Tunnel.your-account.cloudflareaccess.com"
echo "   www.ican-lqp.com -> ICAN-LQP-Tunnel.your-account.cloudflareaccess.com"
echo ""
echo "🎯 Your app will be accessible at: https://ican-lqp.com"
echo ""
echo "🚀 Quick Start:"
echo "   1. ./start_production.sh"
echo "   2. cloudflared tunnel run ICAN-LQP-Tunnel"