# 🚀 Setup Guide for ican-lqp.ml

Your chosen domain: **`https://ican-lqp.ml`**

Follow these steps in order:

---

## Step 1: Register the Free Domain at Freenom (5 minutes)

1. **Go to Freenom**
   - Open: https://www.freenom.com

2. **Search for your domain**
   - Enter: `ican-lqp`
   - Click "Check Availability"

3. **Select .ml extension**
   - Look for `ican-lqp.ml`
   - If available, click "Get it now!"
   - Click "Checkout"

4. **Configure the domain**
   - Period: Select "12 Months @ FREE"
   - Forward: Leave empty (we'll use Cloudflare)
   - Click "Continue"

5. **Create Freenom account**
   - Enter your email
   - Verify email
   - Complete registration

6. **Complete order**
   - Review and confirm
   - You now own `ican-lqp.ml` for free! 🎉

---

## Step 2: Add Domain to Cloudflare (5 minutes)

1. **Go to Cloudflare Dashboard**
   - Open: https://dash.cloudflare.com
   - Log in (or create free account)

2. **Add your site**
   - Click "Add a Site"
   - Enter: `ican-lqp.ml`
   - Click "Add site"

3. **Select Free Plan**
   - Choose "Free" plan
   - Click "Continue"

4. **DNS Quick Scan**
   - Cloudflare will scan for existing DNS records
   - Click "Continue" (we'll add records later)

5. **Copy Cloudflare Nameservers**
   - You'll see something like:
     ```
     chad.ns.cloudflare.com
     lola.ns.cloudflare.com
     ```
   - Keep this page open!

---

## Step 3: Update Nameservers at Freenom (2 minutes)

1. **Go back to Freenom**
   - Visit: https://my.freenom.com
   - Go to "Services" → "My Domains"

2. **Manage your domain**
   - Find `ican-lqp.ml`
   - Click "Manage Domain"

3. **Change Nameservers**
   - Click "Management Tools" → "Nameservers"
   - Select "Use custom nameservers"
   - Enter the Cloudflare nameservers:
     ```
     Nameserver 1: chad.ns.cloudflare.com
     Nameserver 2: lola.ns.cloudflare.com
     ```
     (Use YOUR nameservers from Step 2)

4. **Save changes**
   - Click "Change Nameservers"
   - Wait 10-30 minutes for propagation

---

## Step 4: Run Tunnel Setup Script (2 minutes)

Once nameservers are updated (wait ~10 minutes), run:

```bash
./setup_free_tunnel.sh
```

**When prompted:**
- Choose: `2` (Named Tunnel)
- Authenticate with Cloudflare (browser will open)
- Tunnel name: `ican-lqp` (or press Enter for default)
- Domain: `ican-lqp.ml`

The script will:
- ✅ Create Cloudflare tunnel
- ✅ Generate configuration files
- ✅ Show you DNS records to add
- ✅ Create startup script

---

## Step 5: Add DNS Records in Cloudflare (2 minutes)

After running the setup script, it will show you something like:

```
Type: CNAME
Name: @
Target: abc123xyz.cfargotunnel.com
Proxy: ON
```

**Add these records:**

1. **Go to Cloudflare Dashboard**
   - Select `ican-lqp.ml`
   - Go to "DNS" → "Records"

2. **Add first CNAME record**
   - Type: `CNAME`
   - Name: `@` (or `ican-lqp.ml`)
   - Target: `<tunnel-id>.cfargotunnel.com` (from script output)
   - Proxy status: Proxied (orange cloud) ✅
   - Click "Save"

3. **Add second CNAME record**
   - Type: `CNAME`
   - Name: `www`
   - Target: `<tunnel-id>.cfargotunnel.com` (same as above)
   - Proxy status: Proxied (orange cloud) ✅
   - Click "Save"

---

## Step 6: Start Your Platform! (30 seconds)

```bash
./start_named_tunnel.sh
```

This will:
- ✅ Start Flask app (port 5000)
- ✅ Start Cloudflare tunnel
- ✅ Make your app live at `https://ican-lqp.ml`

**To stop:** Press `Ctrl+C`

---

## ✅ Verification

Visit your site:
- https://ican-lqp.ml
- https://www.ican-lqp.ml

Both should work and show your ICAN Learning Quiz Platform!

---

## 🔧 Troubleshooting

### "Domain not available at Freenom"
- Try: `ican-lqp-academy.ml` or `icanacademy.ml`
- Or use different TLD: `.tk`, `.ga`, `.cf`, `.gq`

### "DNS not resolving"
- Wait 10-30 minutes after changing nameservers
- Check Cloudflare shows "Active" status
- Run: `dig ican-lqp.ml` to check DNS

### "Tunnel connection failed"
- Check Flask is running: `lsof -i :5000`
- Check tunnel config: `cat cloudflare-tunnel.yml`
- Restart: `./start_named_tunnel.sh`

### "Can't authenticate with Cloudflare"
- Make sure browser opens during setup
- Check you're logged into Cloudflare
- Try: `cloudflared tunnel login` manually

---

## 📊 Your Setup Summary

| Item | Value |
|------|-------|
| **Domain** | ican-lqp.ml |
| **Registrar** | Freenom (free) |
| **DNS** | Cloudflare (free) |
| **Tunnel** | Cloudflare Tunnel (free) |
| **HTTPS** | Automatic (free) |
| **Total Cost** | $0.00 🎉 |

---

## 🎉 Next Steps After Setup

Your platform will be live at:
- **Main URL**: https://ican-lqp.ml
- **WWW**: https://www.ican-lqp.ml
- **HTTPS**: Automatic
- **SSL**: Free Cloudflare certificate

Share your URL with:
- Students
- Teachers
- Anyone on the internet!

Your app is now **publicly accessible** and **secured with HTTPS**. 🚀

---

## 💡 Quick Commands Reference

```bash
# Run complete setup
./setup_free_tunnel.sh

# Start your platform
./start_named_tunnel.sh

# Stop everything
Press Ctrl+C

# Check tunnel status
cloudflared tunnel list

# Check if app is running
lsof -i :5000

# View app logs
tail -f app_output.log
```

---

## 🆘 Need Help?

1. Check this guide first
2. Review error messages in terminal
3. Check `app_output.log` for Flask errors
4. Verify DNS at: https://dnschecker.org/#A/ican-lqp.ml

Ready? Start with **Step 1** above! 🚀
