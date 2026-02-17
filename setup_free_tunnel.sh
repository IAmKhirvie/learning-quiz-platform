#!/bin/bash

# 100% Free Cloudflare Tunnel Setup
# No domain purchase required!

set -e

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m'

clear
echo -e "${CYAN}╔═══════════════════════════════════════════════════════════╗${NC}"
echo -e "${CYAN}║     🚀 100% FREE Cloudflare Tunnel Setup                 ║${NC}"
echo -e "${CYAN}║     ICAN Learning Quiz Platform                          ║${NC}"
echo -e "${CYAN}╚═══════════════════════════════════════════════════════════╝${NC}"
echo ""

# Check cloudflared
if ! command -v cloudflared &> /dev/null; then
    echo -e "${RED}❌ cloudflared not installed${NC}"
    echo ""
    echo "Install with: brew install cloudflared"
    exit 1
fi

echo -e "${GREEN}✅ cloudflared is installed${NC}"
echo ""

# Explain the free options
echo -e "${BLUE}📋 Free Cloudflare Tunnel Options:${NC}"
echo ""
echo -e "${YELLOW}Option 1: Quick Tunnel (Truly Free, No Setup)${NC}"
echo "  ✓ No authentication needed"
echo "  ✓ No configuration files"
echo "  ✓ Get instant URL like: https://random-name.trycloudflare.com"
echo "  ✗ URL changes each restart (random subdomain)"
echo "  ✗ Not suitable for production"
echo ""
echo -e "${YELLOW}Option 2: Named Tunnel (Free, Requires Free Domain)${NC}"
echo "  ✓ Persistent custom URL"
echo "  ✓ Professional looking"
echo "  ✓ Tunnel setup is 100% free"
echo "  ✗ Requires a domain (can get free domains from Freenom.com)"
echo "  ✗ Or cheap domains (~$10/year from Namecheap, Cloudflare Registrar)"
echo ""
echo -e "${CYAN}💡 For testing/demo: Use Option 1${NC}"
echo -e "${CYAN}💡 For production: Use Option 2 with free/cheap domain${NC}"
echo ""

read -p "Choose option (1 or 2): " CHOICE

if [ "$CHOICE" = "1" ]; then
    # Quick Tunnel Setup
    echo ""
    echo -e "${GREEN}Setting up Quick Tunnel...${NC}"

    # Update .env for quick tunnel
    cat > .env << EOF
# Quick Tunnel Configuration (Free)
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

    # Create startup script for quick tunnel
    cat > start_quick_tunnel.sh << 'EOFSCRIPT'
#!/bin/bash

# Quick Tunnel Startup (100% Free)

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

echo -e "${CYAN}🚀 Starting ICAN Learning Quiz Platform${NC}"
echo -e "${CYAN}   with Cloudflare Quick Tunnel${NC}"
echo ""

# Start Flask in background
echo -e "${GREEN}▶ Starting Flask application...${NC}"
python3 app.py > app_output.log 2>&1 &
FLASK_PID=$!

# Wait for Flask
sleep 3

# Check if Flask started
if ! kill -0 $FLASK_PID 2>/dev/null; then
    echo -e "${RED}❌ Flask failed to start${NC}"
    echo "Check app_output.log for errors"
    exit 1
fi

echo -e "${GREEN}✅ Flask running (PID: $FLASK_PID)${NC}"
echo ""

# Start Quick Tunnel
echo -e "${BLUE}▶ Starting Cloudflare Quick Tunnel...${NC}"
echo -e "${YELLOW}⏳ Getting your public URL...${NC}"
echo ""

# Cleanup function
cleanup() {
    echo ""
    echo -e "${YELLOW}🛑 Stopping services...${NC}"
    kill $FLASK_PID 2>/dev/null || true
    pkill -f "cloudflared tunnel" 2>/dev/null || true
    echo -e "${GREEN}✅ Stopped${NC}"
    exit 0
}

trap cleanup SIGINT SIGTERM

# Run cloudflared (will show URL in terminal)
cloudflared tunnel --url http://localhost:5000

EOFSCRIPT

    chmod +x start_quick_tunnel.sh

    echo ""
    echo -e "${GREEN}✅ Quick Tunnel Setup Complete!${NC}"
    echo ""
    echo -e "${BLUE}📋 To Start:${NC}"
    echo "  ./start_quick_tunnel.sh"
    echo ""
    echo -e "${CYAN}You'll see a URL like: https://random-name.trycloudflare.com${NC}"
    echo -e "${CYAN}Share that URL with anyone to access your app!${NC}"
    echo ""
    echo -e "${YELLOW}⚠️  Note: URL changes each restart${NC}"
    echo ""

elif [ "$CHOICE" = "2" ]; then
    # Named Tunnel Setup
    echo ""
    echo -e "${YELLOW}📝 Named Tunnel Setup${NC}"
    echo ""

    # Check authentication
    if [ ! -f ~/.cloudflared/cert.pem ]; then
        echo -e "${BLUE}🔐 Authenticating with Cloudflare...${NC}"
        echo "This will open your browser."
        echo ""
        read -p "Press Enter to continue..."

        cloudflared tunnel login

        if [ ! -f ~/.cloudflared/cert.pem ]; then
            echo -e "${RED}❌ Authentication failed${NC}"
            exit 1
        fi
    fi

    echo -e "${GREEN}✅ Authenticated with Cloudflare${NC}"
    echo ""

    # Get tunnel name
    read -p "Enter tunnel name (default: ican-lqp): " TUNNEL_NAME
    TUNNEL_NAME=${TUNNEL_NAME:-ican-lqp}

    # Check if tunnel exists
    if cloudflared tunnel list 2>/dev/null | grep -q "$TUNNEL_NAME"; then
        echo -e "${YELLOW}⚠️  Tunnel '$TUNNEL_NAME' already exists${NC}"
        TUNNEL_ID=$(cloudflared tunnel list | grep "$TUNNEL_NAME" | awk '{print $1}')
    else
        echo -e "${BLUE}Creating tunnel '$TUNNEL_NAME'...${NC}"
        cloudflared tunnel create "$TUNNEL_NAME"
        TUNNEL_ID=$(cloudflared tunnel list | grep "$TUNNEL_NAME" | awk '{print $1}')
    fi

    echo -e "${GREEN}✅ Tunnel ID: $TUNNEL_ID${NC}"
    echo ""

    # Ask for domain
    echo -e "${CYAN}════════════════════════════════════════════════${NC}"
    echo -e "${YELLOW}📌 You need a domain for custom URL${NC}"
    echo ""
    echo "Free domain options:"
    echo "  • Freenom.com - Free .tk, .ml, .ga domains"
    echo "  • eu.org - Free subdomains"
    echo "  • afraid.org - Free DNS and subdomains"
    echo ""
    echo "Cheap domain options:"
    echo "  • Namecheap - ~$8-15/year for .com"
    echo "  • Cloudflare Registrar - At-cost pricing"
    echo "  • Porkbun - Often has .com for $9/year"
    echo ""
    echo -e "${CYAN}════════════════════════════════════════════════${NC}"
    echo ""

    read -p "Enter your domain (e.g., ican-lqp.tk or yourdomain.com): " DOMAIN

    if [ -z "$DOMAIN" ]; then
        echo -e "${RED}❌ Domain is required for named tunnel${NC}"
        exit 1
    fi

    # Create tunnel config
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

    # Update .env
    cat > .env << EOF
# Named Tunnel Configuration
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

    # Create startup script
    cat > start_named_tunnel.sh << 'EOFSCRIPT'
#!/bin/bash

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${BLUE}🚀 Starting ICAN Learning Quiz Platform${NC}"
echo ""

# Start Flask
echo -e "${GREEN}▶ Starting Flask...${NC}"
python3 app.py > app_output.log 2>&1 &
FLASK_PID=$!
sleep 3

echo -e "${GREEN}✅ Flask running (PID: $FLASK_PID)${NC}"

# Start named tunnel
echo -e "${GREEN}▶ Starting Cloudflare Tunnel...${NC}"
cloudflared tunnel --config cloudflare-tunnel.yml run &
TUNNEL_PID=$!

cleanup() {
    echo ""
    echo -e "${YELLOW}🛑 Stopping...${NC}"
    kill $FLASK_PID $TUNNEL_PID 2>/dev/null || true
    echo -e "${GREEN}✅ Stopped${NC}"
    exit 0
}

trap cleanup SIGINT SIGTERM

echo -e "${GREEN}✅ Tunnel running${NC}"
echo ""
echo -e "${CYAN}🌐 Your app is live at: https://$DOMAIN${NC}"
echo ""
echo "Press Ctrl+C to stop"
echo ""

wait $FLASK_PID $TUNNEL_PID
EOFSCRIPT

    chmod +x start_named_tunnel.sh

    # DNS Instructions
    echo ""
    echo -e "${GREEN}✅ Named Tunnel Created!${NC}"
    echo ""
    echo -e "${RED}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${YELLOW}⚠️  IMPORTANT: DNS Configuration Required${NC}"
    echo -e "${RED}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo ""
    echo "1. Add your domain to Cloudflare:"
    echo "   https://dash.cloudflare.com/"
    echo ""
    echo "2. Add these DNS records:"
    echo ""
    echo -e "   ${CYAN}Type: CNAME${NC}"
    echo "   Name: @"
    echo "   Target: $TUNNEL_ID.cfargotunnel.com"
    echo "   Proxy: ON (orange cloud)"
    echo ""
    echo -e "   ${CYAN}Type: CNAME${NC}"
    echo "   Name: www"
    echo "   Target: $TUNNEL_ID.cfargotunnel.com"
    echo "   Proxy: ON (orange cloud)"
    echo ""
    echo -e "${BLUE}📋 After DNS setup, start with:${NC}"
    echo "  ./start_named_tunnel.sh"
    echo ""
    echo -e "${CYAN}🌐 URL: https://$DOMAIN${NC}"
    echo ""

else
    echo -e "${RED}Invalid choice${NC}"
    exit 1
fi

echo -e "${GREEN}✨ Setup complete!${NC}"
