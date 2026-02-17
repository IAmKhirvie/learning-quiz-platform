# Cloudflare Tunnel Setup Guide

This guide will help you expose your ICAN Learning Quiz Platform to the internet using Cloudflare Tunnel.

## Overview

Cloudflare Tunnel creates a secure connection between your local server and Cloudflare's edge network, making your application accessible on the internet without exposing your local IP address or opening firewall ports.

## Prerequisites

- Cloudflare account (free tier works fine)
- `cloudflared` installed (already installed at `/opt/homebrew/bin/cloudflared`)
- Python 3 and Flask app dependencies installed

## Quick Start

### Option 1: Automatic Setup (Recommended)

Run the automated setup script:

```bash
./setup_cloudflare_tunnel.sh
```

This script will:
1. Check if cloudflared is installed
2. Authenticate with Cloudflare
3. Create a tunnel
4. Configure your domain (or use trycloudflare.com)
5. Create a startup script

### Option 2: Manual Setup

#### Step 1: Authenticate with Cloudflare

```bash
cloudflared tunnel login
```

This opens your browser to authenticate. You'll download a certificate to `~/.cloudflared/cert.pem`.

#### Step 2: Create a Tunnel

```bash
cloudflared tunnel create ican-lqp-tunnel
```

This creates a tunnel and stores credentials in `~/.cloudflared/<tunnel-id>.json`.

#### Step 3: Configure DNS (Optional - for custom domains)

If using a custom domain:

1. Go to Cloudflare Dashboard
2. Select your domain
3. Go to DNS settings
4. Add CNAME records:
   - Name: `@` (or your subdomain)
   - Target: `<tunnel-id>.cfargotunnel.com`
   - Proxy: Enabled (orange cloud)

#### Step 4: Start the Application

```bash
./start_with_tunnel.sh
```

## Configuration Options

### Using Custom Domain

Edit `cloudflare-tunnel.yml`:

```yaml
tunnel: <your-tunnel-id>
credentials-file: ~/.cloudflared/<your-tunnel-id>.json

ingress:
  - hostname: yourdomain.com
    service: http://localhost:5000
  - hostname: www.yourdomain.com
    service: http://localhost:5000
  - service: http_status:404
```

Update `.env`:

```env
FLASK_ENV=production
SERVER_NAME=yourdomain.com
SESSION_COOKIE_SECURE=True
FORCE_HTTPS=True
```

### Using trycloudflare.com (No DNS Required)

Simply run:

```bash
cloudflared tunnel --url http://localhost:5000
```

You'll get a random URL like `https://random-words.trycloudflare.com` - perfect for testing!

## Starting Your Application

### Production Mode (Custom Domain)

```bash
./start_with_tunnel.sh
```

This script:
- Starts the Flask app on port 5000
- Starts the Cloudflare tunnel
- Handles graceful shutdown with Ctrl+C

### Development Mode (trycloudflare)

Terminal 1 - Start Flask:
```bash
python3 app.py
```

Terminal 2 - Start Tunnel:
```bash
cloudflared tunnel --url http://localhost:5000
```

## Troubleshooting

### "Error locating origin cert"

You need to authenticate first:
```bash
cloudflared tunnel login
```

### "Tunnel not found"

Create a new tunnel:
```bash
cloudflared tunnel create ican-lqp-tunnel
```

### Port 5000 Already in Use

Check for running processes:
```bash
lsof -i :5000
kill -9 <PID>
```

### DNS Not Resolving

Wait a few minutes for DNS propagation. Verify CNAME records in Cloudflare dashboard.

## Security Best Practices

1. **HTTPS Only**: Cloudflare Tunnel automatically provides HTTPS
2. **Environment Variables**: Never commit `.env` files with secrets
3. **Rate Limiting**: Enabled by default in production mode
4. **CSRF Protection**: Enabled via Flask-WTF
5. **Secure Cookies**: SESSION_COOKIE_SECURE=True in production

## Monitoring

### Check Tunnel Status

```bash
cloudflared tunnel list
```

### View Tunnel Logs

The tunnel logs are visible in the terminal where you ran `start_with_tunnel.sh`.

### View Flask Logs

```bash
tail -f app_output.log
```

## Stopping the Application

Press `Ctrl+C` in the terminal where `start_with_tunnel.sh` is running. This will gracefully stop both the Flask app and the Cloudflare tunnel.

## Advanced Configuration

### Custom Tunnel Configuration

Edit `cloudflare-tunnel.yml` to add:

- **Custom origins**: Route different hostnames to different services
- **Access policies**: Add authentication before your app
- **Load balancing**: Distribute traffic across multiple instances

Example with multiple services:

```yaml
tunnel: <tunnel-id>
credentials-file: ~/.cloudflared/<tunnel-id>.json

ingress:
  - hostname: app.yourdomain.com
    service: http://localhost:5000
  - hostname: api.yourdomain.com
    service: http://localhost:8000
  - service: http_status:404
```

### Environment Variables

Key variables in `.env`:

- `FLASK_ENV`: Set to `production` for tunnel use
- `SERVER_NAME`: Your domain name (if using custom domain)
- `SECRET_KEY`: Strong random key for session security
- `DATABASE_URL`: Path to SQLite database
- `ENABLE_AI_GENERATION`: Enable/disable AI features
- `RATE_LIMIT_ENABLED`: Enable rate limiting

## Resources

- [Cloudflare Tunnel Documentation](https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/)
- [Flask Configuration](https://flask.palletsprojects.com/en/2.3.x/config/)
- [Cloudflare Dashboard](https://dash.cloudflare.com/)

## Support

For issues or questions:
1. Check the troubleshooting section above
2. Review Cloudflare Tunnel logs
3. Check Flask application logs in `app_output.log`
