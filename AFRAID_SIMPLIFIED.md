# 🚀 Simplified afraid.org Setup (No Cloudflare Site Needed!)

**Important**: With afraid.org subdomains, we DON'T add the domain to Cloudflare as a site. We just manage DNS at afraid.org directly!

---

## ✅ CORRECT 4-STEP PROCESS

### STEP 1: Register & Get Subdomain at afraid.org (5 min)

1. **Go to**: https://freedns.afraid.org/signup/
   - Create account with email + password
   - Check email and activate
   - Login

2. **Get your subdomain**:
   - Click **"Subdomains"** → **"Add"**
   - **Subdomain**: `ican-lqp`
   - **Domain**: `mooo.com` (or zapto.org, hopto.org, linkpc.net)
   - **Type**: `A` (we'll change to CNAME later)
   - **Destination**: `1.1.1.1` (temporary)
   - Click **"Save!"**

3. **You now have**: `ican-lqp.mooo.com` ✅

---

### STEP 2: Authenticate with Cloudflare (1 min)

We need to authenticate cloudflared, but we're NOT adding a site to Cloudflare.

```bash
cloudflared tunnel login
```

- Browser will open
- Login to Cloudflare
- Authorize (it will ask you to pick a domain - just pick any domain you have, or create a temporary one)
- You'll get a certificate at `~/.cloudflared/cert.pem`

✅ **Authenticated!**

---

### STEP 3: Create Tunnel (2 min)

```bash
cloudflared tunnel create ican-lqp
```

This creates your tunnel and gives you a **Tunnel ID**.

**Copy the Tunnel ID** - it looks like:
```
abc12345-1234-5678-90ab-cdef12345678
```

You'll also see the tunnel credentials saved at:
```
~/.cloudflared/<tunnel-id>.json
```

✅ **Tunnel created!**

---

### STEP 4: Update DNS at afraid.org (2 min)

1. **Go back to afraid.org**: https://freedns.afraid.org

2. **Click "Subdomains"**

3. **Find your subdomain** (`ican-lqp.mooo.com`)

4. **Click the edit icon** (pencil)

5. **Update these fields**:
   - **Type**: Change from `A` to `CNAME`
   - **Destination**: `<your-tunnel-id>.cfargotunnel.com`

     Example: `abc12345-1234-5678-90ab-cdef12345678.cfargotunnel.com`

6. **Click "Save!"**

7. **Wait 2-5 minutes** for DNS to propagate

✅ **DNS configured!**

---

### STEP 5: Create Tunnel Config File (1 min)

Create the tunnel configuration file:

```bash
cat > cloudflare-tunnel.yml << 'EOF'
tunnel: <YOUR-TUNNEL-ID>
credentials-file: ~/.cloudflared/<YOUR-TUNNEL-ID>.json

ingress:
  - hostname: ican-lqp.mooo.com
    service: http://localhost:5000
  - service: http_status:404
EOF
```

**Replace `<YOUR-TUNNEL-ID>`** with your actual tunnel ID (twice in the file)!

**Or use this command** (replace the ID):
```bash
TUNNEL_ID="abc12345-1234-5678-90ab-cdef12345678"  # PUT YOUR ID HERE
cat > cloudflare-tunnel.yml << EOF
tunnel: $TUNNEL_ID
credentials-file: ~/.cloudflared/$TUNNEL_ID.json

ingress:
  - hostname: ican-lqp.mooo.com
    service: http://localhost:5000
  - service: http_status:404
EOF
```

---

### STEP 6: Create Startup Script (1 min)

```bash
cat > start_tunnel.sh << 'EOF'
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

echo -e "${GREEN}✅ Tunnel running (PID: $TUNNEL_PID)${NC}"
echo ""
echo -e "${BLUE}🌐 Your app is live at: https://ican-lqp.mooo.com${NC}"
echo ""
echo "Press Ctrl+C to stop"
echo ""

wait $FLASK_PID $TUNNEL_PID
EOF

chmod +x start_tunnel.sh
```

---

### STEP 7: Start Your App! (30 sec)

```bash
./start_tunnel.sh
```

**Wait a minute, then visit**:
```
https://ican-lqp.mooo.com
```

🎉 **YOU'RE LIVE!**

---

## 🔧 Troubleshooting

### "Certificate error" or "SSL error"
- Wait 5 minutes for DNS to fully propagate
- Try `http://ican-lqp.mooo.com` first (will redirect to https)

### "DNS_PROBE_FINISHED_NXDOMAIN"
- Check DNS: `nslookup ican-lqp.mooo.com`
- Should show: `ican-lqp.mooo.com canonical name = <tunnel-id>.cfargotunnel.com`
- Wait 5-10 minutes if not

### "502 Bad Gateway"
- Check Flask is running: `lsof -i :5000`
- Check tunnel is running: `ps aux | grep cloudflared`
- Restart: `./start_tunnel.sh`

### "Tunnel not found"
- Check tunnel exists: `cloudflared tunnel list`
- Verify tunnel ID in `cloudflare-tunnel.yml` matches

---

## 📋 Quick Reference

**Check tunnel status:**
```bash
cloudflared tunnel list
```

**Check tunnel info:**
```bash
cloudflared tunnel info ican-lqp
```

**Test DNS:**
```bash
nslookup ican-lqp.mooo.com
```

**View logs:**
```bash
tail -f app_output.log
```

**Stop everything:**
Press `Ctrl+C` in terminal where script is running

---

## ✅ Summary

| Step | Command/Action | Time |
|------|----------------|------|
| 1 | Register at afraid.org + get subdomain | 5 min |
| 2 | `cloudflared tunnel login` | 1 min |
| 3 | `cloudflared tunnel create ican-lqp` | 1 min |
| 4 | Update DNS at afraid.org to CNAME | 2 min |
| 5 | Create `cloudflare-tunnel.yml` | 1 min |
| 6 | Create `start_tunnel.sh` | 1 min |
| 7 | `./start_tunnel.sh` | 30 sec |

**Total**: ~12 minutes
**Cost**: $0.00 FREE!

---

## 🎯 Key Point

**You DON'T need to add the subdomain to Cloudflare as a site!**

- ❌ Skip: "Add site" in Cloudflare dashboard
- ✅ Do: Manage DNS directly at afraid.org
- ✅ Do: Point CNAME to your tunnel

This is the correct way for subdomains from third-party providers! 🚀
