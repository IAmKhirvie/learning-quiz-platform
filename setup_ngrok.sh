#!/bin/bash

# Alternative: FREE ngrok setup (simpler than Cloudflare)
echo "🚀 Setting up FREE ngrok tunnel (simpler alternative)..."

# Install ngrok if not present
if ! command -v ngrok &> /dev/null; then
    echo "📦 Installing ngrok..."
    if [[ "$OSTYPE" == "darwin"* ]]; then
        brew install ngrok/ngrok/ngrok
    else
        curl -s https://ngrok-agent.s3.amazonaws.com/ngrok.asc | sudo tee /etc/apt/trusted.gpg.d/ngrok.asc >/dev/null
        echo "deb https://ngrok-agent.s3.amazonaws.com buster main" | sudo tee /etc/apt/sources.list.d/ngrok.list
        sudo apt update && sudo apt install ngrok
    fi
fi

# Configure ngrok
echo "🔧 Configuring ngrok..."

cat > ngrok.yml << 'EOF'
tunnels:
  web:
    proto: http
    addr: 5000
    bind_tls: true
    hostname: icann-lpq-ngrok-free
    inspect: false
EOF

echo "✅ ngrok configuration created"

echo ""
echo "🎯 ngrok Instructions:"
echo ""
echo "1. Start your Flask app:"
echo "   python3 app.py"
echo ""
echo "2. In a NEW terminal, start ngrok:"
echo "   ngrok http 5000"
echo ""
echo "3. You'll get a FREE URL like:"
echo "   https://random-chars.ngrok-free.app"
echo ""
echo "🌐 This URL is accessible from ANY device worldwide!"
echo ""
echo "🚀 Quick Start:"
echo "   Terminal 1: python3 app.py"
echo "   Terminal 2: ngrok http 5000"