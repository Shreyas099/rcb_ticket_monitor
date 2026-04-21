#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════╗
║           RCB TICKET MONITOR — INSTANT ALERT SYSTEM             ║
║                                                                  ║
║  Monitors https://shop.royalchallengers.com/ticket for changes  ║
║  and alerts you instantly via:                                   ║
║    1. Phone Call (via Twilio)                                    ║
║    2. SMS (via Twilio)                                           ║
║    3. Mac Desktop Notification                                   ║
║    4. Loud Alarm Sound                                           ║
║    5. Auto-opens the ticket page in your browser                 ║
╚══════════════════════════════════════════════════════════════════╝

Usage:
    python3 monitor.py

Before running, configure your settings in config.json (created on first run).
"""

import json
import os
import sys
import time
import hashlib
import logging
import subprocess
import threading
from datetime import datetime
from pathlib import Path

# --- Selenium imports ---
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# --- Optional: Twilio ---
try:
    from twilio.rest import Client as TwilioClient
    TWILIO_AVAILABLE = True
except ImportError:
    TWILIO_AVAILABLE = False

# ─────────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────────

SCRIPT_DIR = Path(__file__).parent
CONFIG_FILE = SCRIPT_DIR / "config.json"
STATE_FILE = SCRIPT_DIR / ".monitor_state.json"
LOG_FILE = SCRIPT_DIR / "monitor.log"

TARGET_URL = "https://shop.royalchallengers.com/ticket"

DEFAULT_CONFIG = {
    "check_interval_seconds": 30,
    "your_phone_numbers": ["+91XXXXXXXXXX"],   # List of phone numbers with country code
    "twilio_account_sid": "",                  # Get from https://console.twilio.com
    "twilio_auth_token": "",                   # Get from https://console.twilio.com
    "twilio_phone_number": "",                 # Your Twilio phone number
    "enable_phone_call": True,
    "enable_sms": True,
    "enable_desktop_notification": True,
    "enable_sound_alarm": True,
    "enable_auto_open_browser": True,
    "call_message": "Alert! R C B tickets may now be available! Go check the website immediately! Tickets on the Royal Challengers Bengaluru website have changed. Rush now!",
    "sms_message": "🚨 RCB TICKET ALERT! The ticket page has changed — tickets may be available NOW! Go to: https://shop.royalchallengers.com/ticket",
    "sold_out_keywords": [
        "sold out",
        "no tickets",
        "not available",
        "coming soon",
        "tickets will be available",
        "currently unavailable",
        "check back later",
        "stay tuned"
    ],
    "availability_keywords": [
        "buy now",
        "book now",
        "add to cart",
        "select seats",
        "choose seats",
        "book tickets",
        "₹",
        "price",
        "available"
    ]
}

# ─────────────────────────────────────────────────────────────────
# Logging Setup
# ─────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(sys.stdout)
    ]
)
log = logging.getLogger("RCBMonitor")


# ─────────────────────────────────────────────────────────────────
# Config Management
# ─────────────────────────────────────────────────────────────────

def load_config():
    """Load config from JSON file, creating default if not exists."""
    if not CONFIG_FILE.exists():
        save_config(DEFAULT_CONFIG)
        log.info(f"Created default config at: {CONFIG_FILE}")
        log.info("⚠️  Please edit config.json with your Twilio credentials and phone number!")
        return DEFAULT_CONFIG

    with open(CONFIG_FILE, "r") as f:
        config = json.load(f)

    # Merge any new default keys
    updated = False
    for key, value in DEFAULT_CONFIG.items():
        if key not in config:
            config[key] = value
            updated = True
    if updated:
        save_config(config)

    return config


def save_config(config):
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)


# ─────────────────────────────────────────────────────────────────
# State Management (persists last known page hash)
# ─────────────────────────────────────────────────────────────────

def load_state():
    if STATE_FILE.exists():
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {"last_hash": None, "last_check": None, "status": "unknown", "checks_count": 0}


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


# ─────────────────────────────────────────────────────────────────
# Browser / Page Checking
# ─────────────────────────────────────────────────────────────────

def create_driver():
    """Create a headless Chrome driver."""
    chrome_options = Options()
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument(
        "--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    driver.set_page_load_timeout(30)
    return driver


def check_page(driver):
    """
    Load the ticket page and extract relevant content.
    Returns: (page_text, content_hash, ticket_status)
    ticket_status: 'sold_out', 'available', or 'unknown'
    """
    config = load_config()

    driver.get(TARGET_URL)

    # Wait for the React app to render (wait for the main container to have content)
    try:
        WebDriverWait(driver, 15).until(
            lambda d: len(d.find_element(By.ID, "rcb-shop").text.strip()) > 10
        )
    except Exception:
        # If the specific element isn't found, wait a bit for any content
        time.sleep(5)

    # Additional wait for dynamic content
    time.sleep(3)

    # Get the rendered page text
    try:
        body = driver.find_element(By.TAG_NAME, "body")
        page_text = body.text.strip()
    except Exception:
        page_text = driver.page_source

    # Also grab any ticket-related elements specifically
    ticket_info = ""
    for selector in ["#rcb-shop", "[class*='ticket']", "[class*='match']", "[class*='card']", "main"]:
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, selector)
            for el in elements:
                ticket_info += el.text + "\n"
        except Exception:
            pass

    combined_text = (page_text + "\n" + ticket_info).lower()
    content_hash = hashlib.sha256(combined_text.encode()).hexdigest()

    # Determine ticket status
    sold_out_keywords = config.get("sold_out_keywords", [])
    availability_keywords = config.get("availability_keywords", [])

    is_sold_out = any(kw.lower() in combined_text for kw in sold_out_keywords)
    is_available = any(kw.lower() in combined_text for kw in availability_keywords)

    if is_available and not is_sold_out:
        status = "available"
    elif is_sold_out:
        status = "sold_out"
    else:
        status = "unknown"

    return page_text[:2000], content_hash, status


# ─────────────────────────────────────────────────────────────────
# Notification Methods
# ─────────────────────────────────────────────────────────────────

def _get_phone_numbers(config):
    """Get list of phone numbers from config (supports both old and new format)."""
    numbers = config.get("your_phone_numbers", [])
    if not numbers:
        # Fallback to old single-number format
        single = config.get("your_phone_number", "")
        if single and "XXXX" not in single:
            numbers = [single]
    return [n for n in numbers if n and "XXXX" not in n]


def notify_phone_call(config, message):
    """Make phone calls to all configured numbers using Twilio."""
    if not config.get("enable_phone_call"):
        return

    if not TWILIO_AVAILABLE:
        log.warning("Twilio not installed. Run: pip3 install twilio")
        return

    sid = config.get("twilio_account_sid", "")
    token = config.get("twilio_auth_token", "")
    from_number = config.get("twilio_phone_number", "")
    phone_numbers = _get_phone_numbers(config)

    if not all([sid, token, from_number]) or not phone_numbers:
        log.warning("Twilio not configured. Edit config.json with your credentials.")
        return

    client = TwilioClient(sid, token)
    twiml = f"""
    <Response>
        <Say voice="alice" language="en-IN" loop="3">{config.get('call_message', message)}</Say>
        <Pause length="1"/>
        <Say voice="alice" language="en-IN">Again: {config.get('call_message', message)}</Say>
    </Response>
    """

    for to_number in phone_numbers:
        try:
            call = client.calls.create(
                twiml=twiml,
                to=to_number,
                from_=from_number
            )
            log.info(f"📞 Phone call to {to_number} initiated! Call SID: {call.sid}")
        except Exception as e:
            log.error(f"📞 Failed to call {to_number}: {e}")


def notify_sms(config, message):
    """Send SMS to all configured numbers using Twilio."""
    if not config.get("enable_sms"):
        return

    if not TWILIO_AVAILABLE:
        log.warning("Twilio not installed. Run: pip3 install twilio")
        return

    sid = config.get("twilio_account_sid", "")
    token = config.get("twilio_auth_token", "")
    from_number = config.get("twilio_phone_number", "")
    phone_numbers = _get_phone_numbers(config)

    if not all([sid, token, from_number]) or not phone_numbers:
        log.warning("Twilio not configured for SMS.")
        return

    client = TwilioClient(sid, token)
    for to_number in phone_numbers:
        try:
            sms = client.messages.create(
                body=config.get("sms_message", message),
                from_=from_number,
                to=to_number
            )
            log.info(f"📱 SMS to {to_number} sent! SID: {sms.sid}")
        except Exception as e:
            log.error(f"📱 Failed to SMS {to_number}: {e}")


def notify_desktop(title, message):
    """macOS desktop notification."""
    try:
        subprocess.run([
            "osascript", "-e",
            f'display notification "{message}" with title "{title}" sound name "Glass"'
        ], check=True)
        log.info("🖥️  Desktop notification sent!")
    except Exception as e:
        log.error(f"🖥️  Desktop notification failed: {e}")


def notify_sound_alarm():
    """Play a loud alarm sound on macOS — repeating to be unmissable."""
    try:
        # Use macOS 'say' command and system sounds for a multi-layered alarm
        def play_alarm():
            for _ in range(10):
                subprocess.run(["afplay", "/System/Library/Sounds/Glass.aiff"], check=False)
                subprocess.run([
                    "say", "-v", "Samantha", "-r", "200",
                    "R C B Tickets Alert! Check the website now!"
                ], check=False)
                time.sleep(0.5)

        alarm_thread = threading.Thread(target=play_alarm, daemon=True)
        alarm_thread.start()
        log.info("🔊 Sound alarm triggered!")
    except Exception as e:
        log.error(f"🔊 Sound alarm failed: {e}")


def open_ticket_page():
    """Open the ticket page in the default browser."""
    try:
        subprocess.run(["open", TARGET_URL], check=True)
        log.info("🌐 Opened ticket page in browser!")
    except Exception as e:
        log.error(f"🌐 Failed to open browser: {e}")


def send_all_notifications(config, status, page_text_preview):
    """Fire ALL configured notification channels."""
    timestamp = datetime.now().strftime("%H:%M:%S")

    if status == "available":
        alert_msg = f"[{timestamp}] 🎟️ RCB TICKETS MAY BE AVAILABLE NOW!"
    else:
        alert_msg = f"[{timestamp}] ⚠️ RCB ticket page has CHANGED! Check now!"

    log.info("=" * 60)
    log.info(f"🚨 ALERT TRIGGERED: {alert_msg}")
    log.info(f"Page preview: {page_text_preview[:300]}...")
    log.info("=" * 60)

    # Desktop notification (instant)
    if config.get("enable_desktop_notification"):
        notify_desktop("🎟️ RCB TICKET ALERT!", alert_msg)

    # Sound alarm (instant, non-blocking)
    if config.get("enable_sound_alarm"):
        notify_sound_alarm()

    # Auto-open browser (instant)
    if config.get("enable_auto_open_browser"):
        open_ticket_page()

    # Phone call (may take a moment)
    if config.get("enable_phone_call"):
        notify_phone_call(config, alert_msg)

    # SMS
    if config.get("enable_sms"):
        notify_sms(config, alert_msg)


# ─────────────────────────────────────────────────────────────────
# Main Monitor Loop
# ─────────────────────────────────────────────────────────────────

def print_banner():
    print("""
\033[1;31m╔══════════════════════════════════════════════════════════════════╗
║            🏏  RCB TICKET MONITOR — LIVE  🏏                   ║
╠══════════════════════════════════════════════════════════════════╣
║  Monitoring: https://shop.royalchallengers.com/ticket          ║
║  Press Ctrl+C to stop                                          ║
╚══════════════════════════════════════════════════════════════════╝\033[0m
""")


def run_monitor():
    config = load_config()
    state = load_state()

    print_banner()

    # Validate config
    phone_numbers = _get_phone_numbers(config)
    twilio_configured = (
        config.get("twilio_account_sid") and
        config.get("twilio_auth_token") and
        config.get("twilio_phone_number") and
        len(phone_numbers) > 0
    )

    log.info("📋 Configuration:")
    log.info(f"   Check interval: {config['check_interval_seconds']}s")
    log.info(f"   Phone call:     {'✅ Configured (' + ', '.join(phone_numbers) + ')' if twilio_configured else '❌ Not configured (edit config.json)'}")
    log.info(f"   SMS:            {'✅ Configured (' + str(len(phone_numbers)) + ' numbers)' if twilio_configured else '❌ Not configured (edit config.json)'}")
    log.info(f"   Desktop notify: {'✅ Enabled' if config.get('enable_desktop_notification') else '❌ Disabled'}")
    log.info(f"   Sound alarm:    {'✅ Enabled' if config.get('enable_sound_alarm') else '❌ Disabled'}")
    log.info(f"   Auto-open page: {'✅ Enabled' if config.get('enable_auto_open_browser') else '❌ Disabled'}")

    if not twilio_configured:
        log.warning("")
        log.warning("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        log.warning("  ⚠️  TWILIO NOT CONFIGURED — Phone calls & SMS disabled")
        log.warning("  Edit config.json with your Twilio credentials.")
        log.warning("  See setup instructions in README.md")
        log.warning("  Other alerts (desktop, sound, browser) are still active!")
        log.warning("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        log.warning("")

    log.info("🚀 Starting monitor... (first check in 3 seconds)")
    time.sleep(3)

    driver = None
    consecutive_errors = 0
    MAX_ERRORS = 5

    try:
        driver = create_driver()
        log.info("✅ Chrome headless browser initialized")

        while True:
            try:
                check_start = time.time()
                page_text, content_hash, status = check_page(driver)
                check_duration = time.time() - check_start

                state["checks_count"] = state.get("checks_count", 0) + 1
                state["last_check"] = datetime.now().isoformat()
                state["status"] = status

                # Determine if something changed
                old_hash = state.get("last_hash")
                changed = old_hash is not None and old_hash != content_hash
                is_first_check = old_hash is None

                status_emoji = {
                    "sold_out": "🔴 SOLD OUT",
                    "available": "🟢 AVAILABLE",
                    "unknown": "🟡 UNKNOWN"
                }

                log.info(
                    f"Check #{state['checks_count']} │ "
                    f"Status: {status_emoji.get(status, status)} │ "
                    f"Hash: {content_hash[:12]} │ "
                    f"Changed: {'YES ‼️' if changed else 'No'} │ "
                    f"Time: {check_duration:.1f}s"
                )

                if is_first_check:
                    log.info(f"📸 Baseline captured. Page text preview:")
                    log.info(f"   {page_text[:200]}...")
                    state["last_hash"] = content_hash
                    save_state(state)

                elif changed:
                    # 🚨 CHANGE DETECTED!
                    config = load_config()  # Reload in case user updated it
                    state["last_hash"] = content_hash
                    state["last_change"] = datetime.now().isoformat()
                    save_state(state)

                    send_all_notifications(config, status, page_text)

                    # After alerting, continue monitoring but with a short cooldown
                    # to avoid spamming if the page keeps changing
                    log.info("⏳ Cooldown: waiting 60s before next check to avoid spam...")
                    time.sleep(60)

                else:
                    state["last_hash"] = content_hash
                    save_state(state)

                consecutive_errors = 0

            except Exception as e:
                consecutive_errors += 1
                log.error(f"❌ Check failed (attempt {consecutive_errors}/{MAX_ERRORS}): {e}")

                if consecutive_errors >= MAX_ERRORS:
                    log.error("Too many consecutive errors. Restarting browser...")
                    try:
                        driver.quit()
                    except Exception:
                        pass
                    driver = create_driver()
                    consecutive_errors = 0
                    log.info("✅ Browser restarted")

            # Wait for next check
            interval = config.get("check_interval_seconds", 30)
            next_check = datetime.now().strftime("%H:%M:%S")
            log.info(f"💤 Next check in {interval}s (at ~{next_check})...")
            time.sleep(interval)

    except KeyboardInterrupt:
        log.info("\n🛑 Monitor stopped by user.")
    finally:
        if driver:
            try:
                driver.quit()
            except Exception:
                pass
        log.info("👋 Goodbye! Hope you got those tickets! 🎟️")


if __name__ == "__main__":
    run_monitor()
