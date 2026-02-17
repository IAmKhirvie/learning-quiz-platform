#!/bin/bash

# Setup script for afraid.org subdomain with Cloudflare Tunnel
# Run this AFTER you've created your tunnel and updated DNS at afraid.org

set -e

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m'

clear
echo -e "${CYAN}╔══════════════════════════════════════════════════════════╗${NC}"
echo -e "${CYAN}║  🔧 Cloudflare Tunnel Setup for afraid.org Subdomain   ║${NC}"
echo -e "${CYAN}╚══════════════════════════════════════════════════════════╝${NC}"
echo ""

# Check if cloudflared is installed
if ! command -v cloudflared &> /dev/null; then
    echo -e "${RED}❌ cloudflared not installed${NC}"
    exit 1
fi

echo -e "${GREEN}✅ cloudflared is installed${NC}"
echo ""

# Check if authenticated
if [ ! -f ~/.cloudflared/cert.pem ]; then
    echo -e "${YELLOW}⚠️  Not authenticated with Cloudflare${NC}"
    echo ""
    echo "Run this first:"
    echo "  cloudflared tunnel login"
    echo ""
    exit 1
fi

echo -e "${GREEN}✅ Authenticated with Cloudflare${NC}"
echo ""

# Ask for tunnel ID
echo -e "${BLUE}📋 Tunnel Information${NC}"
echo ""
echo "If you haven't created a tunnel yet, run:"
echo "  cloudflared tunnel create ican-lqp"
echo ""
echo "Existing tunnels:"
cloudflared tunnel list 2>/dev/null || echo "  (none)"
echo ""

read -p "Enter your Tunnel ID (long UUID): " TUNNEL_ID

if [ -z "$TUNNEL_ID" ]; then
    echo -e "${RED}❌ Tunnel ID required${NC}"
    exit 1
fi

# Verify tunnel exists
if ! cloudflared tunnel info "$TUNNEL_ID" &>/dev/null; then
    echo -e "${RED}❌ Tunnel '$TUNNEL_ID' not found${NC}"
    echo "Available tunnels:"
    cloudflared tunnel list
    exit 1
fi

echo -e "${GREEN}✅ Tunnel verified${NC}"
echo ""

# Ask for subdomain
echo -e "${BLUE}🌐 Domain Configuration${NC}"
echo ""
read -p "Enter your afraid.org subdomain (e.g., ican-lqp.mooo.com): " SUBDOMAIN

if [ -z "$SUBDOMAIN" ]; then
    echo -e "${RED}❌ Subdomain required${NC}"
    exit 1
fi

echo ""
echo -e "${YELLOW}⚠️  Make sure you've updated DNS at afraid.org:${NC}"
echo "  Type: CNAME"
echo "  Destination: $TUNNEL_ID.cfargotunnel.com"
echo ""
read -p "Have you updated DNS? (y/n): " DNS_UPDATED

if [ "$DNS_UPDATED" != "y" ] && [ "$DNS_UPDATED" != "Y" ]; then
    echo ""
    echo -e "${YELLOW}📋 Update DNS at afraid.org first:${NC}"
    echo "  1. Go to: https://freedns.afraid.org"
    echo "  2. Click 'Subdomains' → Edit your subdomain"
    echo "  3. Change Type to: CNAME"
    echo "  4. Destination: $TUNNEL_ID.cfargotunnel.com"
    echo "  5. Save and wait 5 minutes"
    echo ""
    echo "Then run this script again!"
    exit 0
fi

# Create tunnel config
echo ""
echo -e "${BLUE}📝 Creating tunnel configuration...${NC}"

cat > cloudflare-tunnel.yml << EOF
tunnel: $TUNNEL_ID
credentials-file: ~/.cloudflared/$TUNNEL_ID.json

ingress:
  - hostname: $SUBDOMAIN
    service: http://localhost:5000
  - service: http_status:404
EOF

echo -e "${GREEN}✅ Created cloudflare-tunnel.yml${NC}"

# Create .env file
cat > .env << EOF
# Cloudflare Tunnel Configuration
FLASK_ENV=production
SERVER_NAME=$SUBDOMAIN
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

echo -e "${GREEN}✅ Created .env file${NC}"

# Create startup script
cat > start_tunnel.sh << 'EOFSCRIPT'
#!/bin/bash

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${BLUE}🚀 Starting ICAN Learning Quiz Platform${NC}"
echo ""

# Start Flask
echo -e "${GREEN}▶ Starting Flask app...${NC}"
python3 app.py > app_output.log 2>&1 &
FLASK_PID=$!
sleep 3

if ! kill -0 $FLASK_PID 2>/dev/null; then
    echo -e "${RED}❌ Flask failed to start${NC}"
    echo "Check app_output.log for errors"
    exit 1
fi

echo -e "${GREEN}✅ Flask running (PID: $FLASK_PID)${NC}"

# Start Tunnel
echo -e "${GREEN}▶ Starting Cloudflare Tunnel...${NC}"
cloudflared tunnel --config cloudflare-tunnel.yml run &
TUNNEL_PID=$!

cleanup() {
    echo ""
    echo -e "${YELLOW}🛑 Stopping services...${NC}"
    kill $FLASK_PID $TUNNEL_PID 2>/dev/null || true
    echo -e "${GREEN}✅ Stopped${NC}"
    exit 0
}

trap cleanup SIGINT SIGTERM

sleep 2
echo -e "${GREEN}✅ Tunnel running (PID: $TUNNEL_PID)${NC}"
echo ""
echo -e "${CYAN}╔══════════════════════════════════════════════════════╗${NC}"
echo -e "${CYAN}║  🌐 Your app is LIVE!                               ║${NC}"
echo -e "${CYAN}╚══════════════════════════════════════════════════════╝${NC}"
echo ""
SUBDOMAIN_LINE=$(grep "hostname:" cloudflare-tunnel.yml | head -1 | awk '{print $3}')
echo -e "${GREEN}✅ URL: https://$SUBDOMAIN_LINE${NC}"
echo ""
echo "Press Ctrl+C to stop all services"
echo ""

wait $FLASK_PID $TUNNEL_PID
EOFSCRIPT

chmod +x start_tunnel.sh

echo -e "${GREEN}✅ Created start_tunnel.sh${NC}"
echo ""

# Summary
echo -e "${GREEN}╔══════════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║  🎉 Setup Complete!                                 ║${NC}"
echo -e "${GREEN}╚══════════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "${BLUE}📋 Configuration Summary:${NC}"
echo "  Tunnel ID: $TUNNEL_ID"
echo "  Domain: $SUBDOMAIN"
echo "  Config: cloudflare-tunnel.yml"
echo ""
echo -e "${BLUE}🚀 To start your app:${NC}"
echo "  ./start_tunnel.sh"
echo ""
echo -e "${BLUE}🌐 Your app will be at:${NC}"
echo "  https://$SUBDOMAIN"
echo ""
echo -e "${YELLOW}⏳ If DNS was just updated, wait 5-10 minutes before testing${NC}"
echo ""
echo -e "${GREEN}✨ Ready to go!${NC}"
