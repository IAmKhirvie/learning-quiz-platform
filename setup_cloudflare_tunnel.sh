#!/bin/bash

# Comprehensive Cloudflare Tunnel Setup Script
# This script will guide you through setting up Cloudflare Tunnel for your quiz platform

set -e

echo "🚀 Cloudflare Tunnel Setup for ICAN Learning Quiz Platform"
echo "============================================================"
echo ""

# Colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Check if cloudflared is installed
if ! command -v cloudflared &> /dev/null; then
    echo -e "${RED}❌ cloudflared is not installed${NC}"
    echo ""
    echo "Install it with:"
    echo "  brew install cloudflared  # macOS"
    echo "  # or download from https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/install-and-setup/"
    exit 1
fi

echo -e "${GREEN}✅ cloudflared is installed${NC}"
echo ""

# Check if user is authenticated
if [ ! -f ~/.cloudflared/cert.pem ]; then
    echo -e "${YELLOW}⚠️  You need to authenticate with Cloudflare first${NC}"
    echo ""
    echo "This will open your browser to authenticate with Cloudflare."
    echo "You'll need a Cloudflare account (free tier works fine)."
    echo ""
    read -p "Press Enter to authenticate with Cloudflare..."

    cloudflared tunnel login

    if [ ! -f ~/.cloudflared/cert.pem ]; then
        echo -e "${RED}❌ Authentication failed${NC}"
        exit 1
    fi
    echo -e "${GREEN}✅ Successfully authenticated with Cloudflare${NC}"
else
    echo -e "${GREEN}✅ Already authenticated with Cloudflare${NC}"
fi
echo ""

# Ask for tunnel name
echo -e "${BLUE}🔧 Tunnel Configuration${NC}"
read -p "Enter tunnel name (default: ican-lqp-tunnel): " TUNNEL_NAME
TUNNEL_NAME=${TUNNEL_NAME:-ican-lqp-tunnel}

# Check if tunnel already exists
EXISTING_TUNNEL=$(cloudflared tunnel list | grep "$TUNNEL_NAME" || true)

if [ -z "$EXISTING_TUNNEL" ]; then
    echo ""
    echo "Creating new tunnel: $TUNNEL_NAME"
    cloudflared tunnel create "$TUNNEL_NAME"
    echo -e "${GREEN}✅ Tunnel created successfully${NC}"
else
    echo -e "${YELLOW}⚠️  Tunnel '$TUNNEL_NAME' already exists${NC}"
fi
echo ""

# Get tunnel ID
TUNNEL_ID=$(cloudflared tunnel list | grep "$TUNNEL_NAME" | awk '{print $1}')
echo -e "${GREEN}Tunnel ID: $TUNNEL_ID${NC}"
echo ""

# Ask for domain or use trycloudflare
echo -e "${BLUE}🌐 Domain Configuration${NC}"
echo ""
echo "Choose your setup:"
echo "  1) Use a custom domain (requires Cloudflare-managed DNS)"
echo "  2) Use trycloudflare.com (free, random subdomain, no DNS setup needed)"
echo ""
read -p "Enter choice (1 or 2): " DOMAIN_CHOICE

if [ "$DOMAIN_CHOICE" = "1" ]; then
    read -p "Enter your domain (e.g., example.com): " DOMAIN

    # Create tunnel config with custom domain
    cat > cloudflare-tunnel.yml << EOF
tunnel: $TUNNEL_ID
credentials-file: ~/.cloudflared/$TUNNEL_ID.json

ingress:
  - hostname: $DOMAIN
    service: http://localhost:5000
  - hostname: www.$DOMAIN
    service: http://localhost:5000
  - service: http_status:404
EOF

    echo ""
    echo -e "${YELLOW}📋 DNS Configuration Required:${NC}"
    echo ""
    echo "In your Cloudflare dashboard, add these DNS records:"
    echo "  Type: CNAME"
    echo "  Name: $DOMAIN"
    echo "  Target: $TUNNEL_ID.cfargotunnel.com"
    echo "  Proxy: Enabled (orange cloud)"
    echo ""
    echo "  Type: CNAME"
    echo "  Name: www"
    echo "  Target: $TUNNEL_ID.cfargotunnel.com"
    echo "  Proxy: Enabled (orange cloud)"
    echo ""

    # Update .env
    cat > .env << EOF
# Cloudflare Tunnel Configuration
FLASK_ENV=production
SERVER_NAME=$DOMAIN
SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
SESSION_COOKIE_SECURE=True
FORCE_HTTPS=True

# Database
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

    echo -e "${GREEN}✅ Configuration created for custom domain${NC}"
    TUNNEL_URL="https://$DOMAIN"
    USE_CONFIG=true

elif [ "$DOMAIN_CHOICE" = "2" ]; then
    # For trycloudflare, we don't need a config file
    echo -e "${GREEN}✅ Will use trycloudflare.com (no DNS setup needed)${NC}"

    # Update .env for development
    cat > .env << EOF
# Cloudflare Tunnel Configuration (trycloudflare)
FLASK_ENV=production
SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
SESSION_COOKIE_SECURE=False
FORCE_HTTPS=False

# Database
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

    TUNNEL_URL="https://<random>.trycloudflare.com"
    USE_CONFIG=false
else
    echo -e "${RED}Invalid choice${NC}"
    exit 1
fi

echo ""

# Create startup script
if [ "$USE_CONFIG" = true ]; then
    cat > start_with_tunnel.sh << 'EOF'
#!/bin/bash

# Start Flask app and Cloudflare Tunnel
# Press Ctrl+C to stop both

set -e

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${BLUE}🚀 Starting ICAN Learning Quiz Platform with Cloudflare Tunnel${NC}"
echo ""

# Start Flask app in background
echo -e "${GREEN}Starting Flask application...${NC}"
python3 app.py > app_output.log 2>&1 &
FLASK_PID=$!
echo -e "${GREEN}✅ Flask app started (PID: $FLASK_PID)${NC}"

# Wait for Flask to be ready
sleep 3

# Start Cloudflare tunnel
echo -e "${GREEN}Starting Cloudflare Tunnel...${NC}"
cloudflared tunnel --config cloudflare-tunnel.yml run &
TUNNEL_PID=$!
echo -e "${GREEN}✅ Tunnel started (PID: $TUNNEL_PID)${NC}"

# Cleanup function
cleanup() {
    echo ""
    echo -e "${YELLOW}Stopping services...${NC}"
    kill $FLASK_PID 2>/dev/null || true
    kill $TUNNEL_PID 2>/dev/null || true
    echo -e "${GREEN}✅ Services stopped${NC}"
    exit 0
}

trap cleanup SIGINT SIGTERM

echo ""
echo -e "${GREEN}✅ Services are running!${NC}"
echo -e "${BLUE}Your app is accessible via Cloudflare Tunnel${NC}"
echo ""
echo "Press Ctrl+C to stop all services"
echo ""

# Wait for processes
wait $FLASK_PID $TUNNEL_PID
EOF
else
    cat > start_with_tunnel.sh << 'EOF'
#!/bin/bash

# Start Flask app and Cloudflare Tunnel (trycloudflare)
# Press Ctrl+C to stop both

set -e

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${BLUE}🚀 Starting ICAN Learning Quiz Platform with Cloudflare Tunnel${NC}"
echo ""

# Start Flask app in background
echo -e "${GREEN}Starting Flask application...${NC}"
python3 app.py > app_output.log 2>&1 &
FLASK_PID=$!
echo -e "${GREEN}✅ Flask app started (PID: $FLASK_PID)${NC}"

# Wait for Flask to be ready
sleep 3

# Start Cloudflare tunnel with trycloudflare
echo -e "${GREEN}Starting Cloudflare Tunnel...${NC}"
cloudflared tunnel --url http://localhost:5000 &
TUNNEL_PID=$!
echo -e "${GREEN}✅ Tunnel started (PID: $TUNNEL_PID)${NC}"

# Cleanup function
cleanup() {
    echo ""
    echo -e "${YELLOW}Stopping services...${NC}"
    kill $FLASK_PID 2>/dev/null || true
    kill $TUNNEL_PID 2>/dev/null || true
    echo -e "${GREEN}✅ Services stopped${NC}"
    exit 0
}

trap cleanup SIGINT SIGTERM

echo ""
echo -e "${GREEN}✅ Services are running!${NC}"
echo -e "${BLUE}Check terminal output above for your trycloudflare.com URL${NC}"
echo ""
echo "Press Ctrl+C to stop all services"
echo ""

# Wait for processes
wait $FLASK_PID $TUNNEL_PID
EOF
fi

chmod +x start_with_tunnel.sh

echo -e "${GREEN}✅ Created start_with_tunnel.sh${NC}"
echo ""

# Final instructions
echo -e "${GREEN}🎉 Setup Complete!${NC}"
echo ""
echo -e "${BLUE}📋 To start your application:${NC}"
echo "  ./start_with_tunnel.sh"
echo ""
echo -e "${BLUE}🌐 Your app will be accessible at:${NC}"
echo "  $TUNNEL_URL"
echo ""

if [ "$USE_CONFIG" = true ]; then
    echo -e "${YELLOW}⚠️  Don't forget to configure DNS records in Cloudflare dashboard!${NC}"
    echo ""
fi

echo -e "${GREEN}✨ Happy learning!${NC}"
