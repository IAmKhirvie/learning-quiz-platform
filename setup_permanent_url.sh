#!/bin/bash

# One-time setup for permanent URL
# Run this AFTER you've set up DuckDNS

set -e

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

clear
echo -e "${CYAN}╔══════════════════════════════════════════════════════════╗${NC}"
echo -e "${CYAN}║  🎯 Permanent URL Setup (One-Time Configuration)       ║${NC}"
echo -e "${CYAN}╚══════════════════════════════════════════════════════════╝${NC}"
echo ""

TUNNEL_ID="02739895-900b-4610-91b4-9883766d006a"

echo -e "${GREEN}✅ Tunnel ID: $TUNNEL_ID${NC}"
echo ""

# Ask for DuckDNS subdomain
echo -e "${BLUE}Enter your DuckDNS subdomain:${NC}"
echo "  Example: ican-lqp.duckdns.org"
echo ""
read -p "Subdomain: " SUBDOMAIN

if [ -z "$SUBDOMAIN" ]; then
    echo -e "${RED}❌ Subdomain required${NC}"
    exit 1
fi

echo ""
echo -e "${YELLOW}⚠️  Make sure you updated DuckDNS:${NC}"
echo "  Current IP: $TUNNEL_ID.cfargotunnel.com"
echo ""
read -p "Have you updated DuckDNS? (y/n): " UPDATED

if [ "$UPDATED" != "y" ] && [ "$UPDATED" != "Y" ]; then
    echo ""
    echo -e "${YELLOW}Please update DuckDNS first:${NC}"
    echo "  1. Go to: https://www.duckdns.org"
    echo "  2. Find your domain: $SUBDOMAIN"
    echo "  3. In 'current ip' field, put: $TUNNEL_ID.cfargotunnel.com"
    echo "  4. Click 'update ip'"
    echo "  5. Wait 2 minutes"
    echo ""
    echo "Then run this script again!"
    exit 0
fi

echo ""
echo -e "${BLUE}🔧 Creating configuration files...${NC}"

# Create tunnel config
cat > cloudflare-tunnel.yml << EOF
tunnel: $TUNNEL_ID
credentials-file: ~/.cloudflared/$TUNNEL_ID.json

ingress:
  - hostname: $SUBDOMAIN
    service: http://localhost:5000
  - service: http_status:404
EOF

echo -e "${GREEN}✅ Created cloudflare-tunnel.yml${NC}"

# Create .env
cat > .env << EOF
# Production Configuration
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

echo -e "${GREEN}✅ Created .env${NC}"

# Create permanent startup script
cat > start.sh << 'EOFSCRIPT'
#!/bin/bash

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

echo -e "${CYAN}╔══════════════════════════════════════════════════════════╗${NC}"
echo -e "${CYAN}║  🚀 Starting ICAN Learning Quiz Platform                ║${NC}"
echo -e "${CYAN}╚══════════════════════════════════════════════════════════╝${NC}"
echo ""

# Start Flask
echo -e "${BLUE}▶ Starting Flask app...${NC}"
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
echo -e "${BLUE}▶ Starting Cloudflare Tunnel...${NC}"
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

# Get subdomain from config
SUBDOMAIN=$(grep "hostname:" cloudflare-tunnel.yml | awk '{print $3}')

echo -e "${GREEN}✅ Tunnel running (PID: $TUNNEL_PID)${NC}"
echo ""
echo -e "${GREEN}╔══════════════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║  🎉 YOUR APP IS LIVE!                                   ║${NC}"
echo -e "${GREEN}╚══════════════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "${CYAN}📱 Your permanent URL:${NC}"
echo -e "${GREEN}   https://$SUBDOMAIN${NC}"
echo ""
echo -e "${YELLOW}This URL will NEVER change - bookmark it!${NC}"
echo ""
echo -e "${CYAN}Press Ctrl+C to stop${NC}"
echo ""

wait $FLASK_PID $TUNNEL_PID
EOFSCRIPT

chmod +x start.sh

echo -e "${GREEN}✅ Created start.sh${NC}"
echo ""

# Summary
echo -e "${GREEN}╔══════════════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║  🎉 SETUP COMPLETE!                                     ║${NC}"
echo -e "${GREEN}╚══════════════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "${CYAN}Your permanent URL:${NC}"
echo -e "${GREEN}  https://$SUBDOMAIN${NC}"
echo ""
echo -e "${BLUE}To start your app (anytime):${NC}"
echo -e "  ${YELLOW}./start.sh${NC}"
echo ""
echo -e "${BLUE}To stop:${NC}"
echo -e "  Press ${YELLOW}Ctrl+C${NC}"
echo ""
echo -e "${CYAN}This URL is yours FOREVER - it never changes!${NC}"
echo ""
echo -e "${YELLOW}⏳ Wait 2-5 minutes for DNS, then test your URL${NC}"
echo ""
