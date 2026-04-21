# 🏏 RCB Ticket Monitor — Instant Alert System

Monitors the [RCB Ticket Page](https://shop.royalchallengers.com/ticket) every 30 seconds and **calls your phone + sends SMS + plays loud alarm** the moment tickets become available or the page changes.

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip3 install selenium webdriver-manager twilio
```

### 2. Configure Your Phone Number & Twilio

Edit `config.json` (auto-created on first run) with your details:

```json
{
  "your_phone_number": "+919876543210",
  "twilio_account_sid": "ACxxxxxxxxxxxxx",
  "twilio_auth_token": "your_auth_token",
  "twilio_phone_number": "+1234567890"
}
```

### 3. Run the Monitor

```bash
python3 monitor.py
```

That's it! Leave it running and you'll be alerted instantly.

---

## 📞 Setting Up Twilio (For Phone Calls & SMS)

Twilio is a cloud communication service that lets you make phone calls and send SMS programmatically. Here's how to set it up:

### Step 1: Create a Free Account
1. Go to [https://www.twilio.com/try-twilio](https://www.twilio.com/try-twilio)
2. Sign up with your email
3. Verify your phone number (this is the number you'll receive calls on)

### Step 2: Get Your Credentials
1. Go to [Twilio Console](https://console.twilio.com)
2. Copy your **Account SID** and **Auth Token** from the dashboard
3. These go into `config.json`

### Step 3: Get a Twilio Phone Number
1. In the console, go to **Phone Numbers** → **Manage** → **Buy a Number**
2. Pick any number (trial accounts get one free)
3. This goes into `twilio_phone_number` in config.json

### Step 4: Verify Your Phone (Trial Accounts)
- On trial accounts, you can only call **verified numbers**
- Go to **Phone Numbers** → **Manage** → **Verified Caller IDs**
- Add your phone number and verify with the code sent to you

### Cost
- **Trial account**: $15.50 free credit (enough for ~500 calls/SMS)
- **Calls to India**: ~$0.0275/min
- **SMS to India**: ~$0.04/message

---

## 🔔 Notification Channels

| Channel | Requires Setup? | How It Works |
|---------|----------------|--------------|
| 📞 Phone Call | Yes (Twilio) | Calls your phone and reads out an alert message |
| 📱 SMS | Yes (Twilio) | Sends SMS with the alert and link |
| 🖥️ Desktop | No | macOS notification with sound |
| 🔊 Sound Alarm | No | Loud repeating alarm + voice announcement |
| 🌐 Auto-Open | No | Opens ticket page in your browser automatically |

> **Even without Twilio**, the monitor works with desktop notifications, sound alarms, and auto-opening the browser!

---

## ⚙️ Configuration

All settings are in `config.json`:

| Setting | Default | Description |
|---------|---------|-------------|
| `check_interval_seconds` | 30 | How often to check (seconds) |
| `enable_phone_call` | true | Enable Twilio phone calls |
| `enable_sms` | true | Enable Twilio SMS |
| `enable_desktop_notification` | true | macOS desktop notification |
| `enable_sound_alarm` | true | Loud alarm sound |
| `enable_auto_open_browser` | true | Auto-open ticket page |
| `sold_out_keywords` | [...] | Keywords indicating sold out |
| `availability_keywords` | [...] | Keywords indicating tickets available |

---

## 📁 Files

| File | Description |
|------|-------------|
| `monitor.py` | Main monitoring script |
| `config.json` | Your configuration (auto-created) |
| `.monitor_state.json` | Persisted state (last hash, check count) |
| `monitor.log` | Log file of all checks |

---

## 💡 Tips

- **Run in background**: `nohup python3 monitor.py &` or use `screen`/`tmux`
- **Lower interval**: Set `check_interval_seconds` to 15 for faster checks (but be mindful of rate limiting)
- **Test notifications**: Temporarily change a keyword in `sold_out_keywords` to trigger an alert
- **Keep it running**: Use `caffeinate -i python3 monitor.py` to prevent Mac from sleeping

---

## 🛑 Stopping

Press `Ctrl+C` in the terminal, or if running in background:
```bash
pkill -f "python3 monitor.py"
```
