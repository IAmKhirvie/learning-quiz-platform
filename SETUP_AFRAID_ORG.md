# 🚀 Step-by-Step: Setup with afraid.org (Free Subdomain)

Let's get you `ican-lqp.mooo.com` or similar for FREE!

---

## PART 1: Register at afraid.org (2 minutes)

### Step 1: Create Account

1. **Open your browser** and go to:
   ```
   https://freedns.afraid.org/signup/
   ```

2. **Fill out the form:**
   - Username: Choose any username
   - Email: Your email address
   - Password: Choose a password
   - **NO social login needed** - just email/password
   - Complete the captcha

3. **Click "Send activation email"**

4. **Check your email** and click the activation link

5. **Login** at: https://freedns.afraid.org

✅ **Account created!**

---

## PART 2: Get Your Free Subdomain (3 minutes)

### Step 2: Add a Subdomain

1. **Once logged in**, click **"Subdomains"** in the left menu

2. **Click the blue "Add" button** (or go to: https://freedns.afraid.org/subdomain/)

3. **Fill out the form:**

   **Type:** Leave as `A` (we'll change this later with Cloudflare)

   **Subdomain:** `ican-lqp`

   **Domain:** Choose one from dropdown - **RECOMMENDED OPTIONS:**
   - `mooo.com` → Result: `ican-lqp.mooo.com` ⭐ BEST
   - `zapto.org` → Result: `ican-lqp.zapto.org` ⭐ GOOD
   - `hopto.org` → Result: `ican-lqp.hopto.org` ⭐ GOOD
   - `linkpc.net` → Result: `ican-lqp.linkpc.net` ⭐ GOOD
   - `ddns.net` → Result: `ican-lqp.ddns.net` ⭐ GOOD

   **Destination (IP):** Put any IP for now, like `1.1.1.1`
   (We'll use Cloudflare to route this properly)

   **Don't worry about getting this perfect** - we'll override it with Cloudflare!

4. **Click "Save!"**

5. **You'll see your subdomain listed** - write it down!
   - Example: `ican-lqp.mooo.com`

✅ **Free subdomain created!**

---

## PART 3: Add Domain to Cloudflare (5 minutes)

### Step 3: Setup in Cloudflare

1. **Go to Cloudflare Dashboard:**
   ```
   https://dash.cloudflare.com
   ```
   (Create free account if you don't have one)

2. **Click "Add a Site"**

3. **Enter your FULL subdomain:**
   ```
   ican-lqp.mooo.com
   ```
   (Use whatever you got from afraid.org)

4. **Click "Add site"**

5. **Choose the FREE plan** → Click "Continue"

6. **DNS Scan:**
   - Cloudflare will scan for records
   - You might see the A record you created
   - Click "Continue"

7. **Nameservers:**
   - Cloudflare will show you nameservers like:
     ```
     chad.ns.cloudflare.com
     lola.ns.cloudflare.com
     ```

   **⚠️ IMPORTANT:** You CANNOT change nameservers for afraid.org subdomains!

   **Instead, we'll use CNAME pointing** (explained in next step)

   - Just click "Continue" or "Done" for now

✅ **Domain added to Cloudflare!**

---

## PART 4: Run Tunnel Setup (2 minutes)

### Step 4: Setup Cloudflare Tunnel

Open your terminal and run:

```bash
./setup_free_tunnel.sh
```

**Follow the prompts:**

1. **Choose option:** `2` (Named Tunnel)

2. **Authenticate with Cloudflare:**
   - Browser will open
   - Login to Cloudflare
   - Authorize cloudflared
   - Return to terminal

3. **Tunnel name:**
   - Press Enter for default: `ican-lqp`
   - Or type your own name

4. **Enter your domain:**
   ```
   ican-lqp.mooo.com
   ```
   (Or whatever subdomain you got from afraid.org)

5. **Script will create:**
   - ✅ Tunnel configuration
   - ✅ Startup script
   - ✅ Environment file
   - ✅ Shows you the tunnel ID

6. **IMPORTANT:** Note the tunnel ID shown!
   - It looks like: `abc123xyz-1234-5678-90ab-cdef12345678`
   - Copy the full line: `abc123xyz.cfargotunnel.com`

✅ **Tunnel created!**

---

## PART 5: Configure DNS (5 minutes)

**Now we need to point your afraid.org subdomain to the tunnel.**

You have TWO options:

### Option A: Update at afraid.org (Easier)

1. **Go back to afraid.org** (https://freedns.afraid.org)

2. **Click "Subdomains"** in left menu

3. **Find your subdomain** (`ican-lqp.mooo.com`)

4. **Click the edit icon** (pencil/paper icon)

5. **Change these fields:**
   - **Type:** Change from `A` to `CNAME`
   - **Destination:** Enter your tunnel URL:
     ```
     abc123xyz.cfargotunnel.com
     ```
     (Use YOUR tunnel ID from the script output!)

6. **Click "Save!"**

7. **Wait 5 minutes** for DNS to update

### Option B: Use Cloudflare DNS (More control)

1. **Go to Cloudflare Dashboard**

2. **Select your site:** `ican-lqp.mooo.com`

3. **Go to "DNS" → "Records"**

4. **Add or edit the record:**
   - **Type:** `CNAME`
   - **Name:** `@` (or `ican-lqp.mooo.com`)
   - **Target:** `abc123xyz.cfargotunnel.com` (your tunnel ID)
   - **Proxy status:** **Proxied** (orange cloud) ✅
   - **TTL:** Auto

5. **Click "Save"**

6. **Also add www subdomain** (optional):
   - **Type:** `CNAME`
   - **Name:** `www`
   - **Target:** `abc123xyz.cfargotunnel.com`
   - **Proxy status:** Proxied ✅

✅ **DNS configured!**

---

## PART 6: Start Your App! (30 seconds)

### Step 5: Launch Your Platform

In terminal, run:

```bash
./start_named_tunnel.sh
```

This will:
- ✅ Start Flask app
- ✅ Start Cloudflare tunnel
- ✅ Connect everything

**You should see:**
```
🚀 Starting ICAN Learning Quiz Platform
✅ Flask running (PID: 12345)
✅ Tunnel running
🌐 Your app is live at: https://ican-lqp.mooo.com
```

---

## PART 7: Test Your Site

### Step 6: Visit Your URL

Open browser and go to:
```
https://ican-lqp.mooo.com
```

**If it works:** 🎉 **YOU'RE LIVE!**

**If "DNS_PROBE_FINISHED_NXDOMAIN":**
- Wait 5-10 minutes for DNS propagation
- Clear browser cache (Ctrl+Shift+Delete)
- Try incognito/private window
- Check DNS: https://dnschecker.org/#CNAME/ican-lqp.mooo.com

**If "502 Bad Gateway":**
- Check Flask is running: `lsof -i :5000`
- Check tunnel is running: `cloudflared tunnel list`
- Restart: `./start_named_tunnel.sh`

---

## 🎉 SUCCESS!

Your app is now live at:
```
https://ican-lqp.mooo.com
```

**Share this URL with:**
- Students
- Teachers
- Friends
- Anyone on the internet!

**Features you get:**
- ✅ Free custom subdomain
- ✅ HTTPS automatic
- ✅ Cloudflare protection
- ✅ No bandwidth limits
- ✅ Professional looking URL

---

## 🔧 Useful Commands

**Start your app:**
```bash
./start_named_tunnel.sh
```

**Stop your app:**
```
Press Ctrl+C
```

**Check if app is running:**
```bash
lsof -i :5000
```

**Check tunnel status:**
```bash
cloudflared tunnel list
```

**View app logs:**
```bash
tail -f app_output.log
```

---

## 💡 Tips

1. **Keep terminal open** while app is running
2. **Domain is free forever** at afraid.org
3. **Remember to renew** if they require yearly confirmation
4. **Can change subdomain** anytime at afraid.org
5. **Can get multiple subdomains** for free

---

## 📋 Quick Reference

| Item | Value |
|------|-------|
| **Your Domain** | ican-lqp.mooo.com (or your choice) |
| **Registrar** | afraid.org (FREE) |
| **DNS** | afraid.org or Cloudflare |
| **Tunnel** | Cloudflare Tunnel (FREE) |
| **HTTPS** | Automatic (FREE) |
| **Total Cost** | $0.00 🎉 |

---

## 🆘 Troubleshooting

**"Subdomain not available"**
- Try different name or different domain extension
- Examples: `icanacademy.mooo.com`, `ican-learning.mooo.com`

**"Cannot access site"**
- Wait 10 minutes for DNS
- Check tunnel is running
- Check Flask is running on port 5000

**"Tunnel connection failed"**
- Re-run setup script
- Check internet connection
- Verify tunnel ID is correct in DNS

**"Need help?"**
- Check app logs: `tail -f app_output.log`
- Check if port is in use: `lsof -i :5000`
- Restart everything: `./start_named_tunnel.sh`

---

## ✅ Checklist

- [ ] Registered at afraid.org
- [ ] Created subdomain (e.g., ican-lqp.mooo.com)
- [ ] Added to Cloudflare
- [ ] Ran ./setup_free_tunnel.sh (Option 2)
- [ ] Updated DNS (CNAME to tunnel)
- [ ] Ran ./start_named_tunnel.sh
- [ ] Tested site in browser
- [ ] 🎉 LIVE!

---

Ready to start? Go to **https://freedns.afraid.org/signup/** now! 🚀
