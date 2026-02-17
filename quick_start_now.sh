#!/bin/bash

# Quick start with your existing tunnel
# No DNS configuration needed!

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

clear
echo -e "${CYAN}╔══════════════════════════════════════════════════════════╗${NC}"
echo -e "${CYAN}║  🚀 Quick Start - Get Online NOW!                      ║${NC}"
echo -e "${CYAN}╚══════════════════════════════════════════════════════════╝${NC}"
echo ""

# Create simple tunnel config
cat > cloudflare-tunnel-quick.yml << 'EOF'
tunnel: 02739895-900b-4610-91b4-9883766d006a
credentials-file: ~/.cloudflared/02739895-900b-4610-91b4-9883766d006a.json

ingress:
  - service: http://localhost:5000
EOF

echo -e "${GREEN}✅ Created tunnel configuration${NC}"

# Update .env for development
cat > .env << 'EOF'
FLASK_ENV=production
SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
SESSION_COOKIE_SECURE=False
FORCE_HTTPS=False
DATABASE_URL=sqlite:///$(pwd)/quiz_platform.db
ENABLE_AI_GENERATION=true
ENABLE_IMAGE_GENERATION=true
ENABLE_BEHAVIOR_TRACKING=true
RATE_LIMIT_ENABLED=true
LOG_LEVEL=INFO
EOF

echo -e "${GREEN}✅ Updated environment config${NC}"
echo ""
echo -e "${BLUE}▶ Starting Flask app...${NC}"

# Start Flask in background
python3 app.py > app_output.log 2>&1 &
FLASK_PID=$!
sleep 3

if ! kill -0 $FLASK_PID 2>/dev/null; then
    echo -e "${RED}❌ Flask failed to start. Check app_output.log${NC}"
    exit 1
fi

echo -e "${GREEN}✅ Flask running (PID: $FLASK_PID)${NC}"
echo ""
echo -e "${BLUE}▶ Starting Cloudflare Tunnel...${NC}"
echo -e "${YELLOW}⏳ Connecting to Cloudflare...${NC}"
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

echo -e "${GREEN}╔══════════════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║  ✅ YOUR APP IS STARTING!                               ║${NC}"
echo -e "${GREEN}╚══════════════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "${CYAN}Look for your public URL below (starts with https://)${NC}"
echo -e "${CYAN}It will look like: https://random-words.trycloudflare.com${NC}"
echo ""
echo -e "${YELLOW}════════════════════════════════════════════════════════════${NC}"
echo ""

# Run tunnel
cloudflared tunnel --config cloudflare-tunnel-quick.yml run

cleanup
