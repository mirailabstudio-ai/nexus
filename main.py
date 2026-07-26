#!/usr/bin/env python3
"""
DigitalPlat Auto-Renew v6 — headless=new + explicit cookie handling.
"""
import json
import time
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

CRED_DIR = Path(__file__).parent
GOOGLE_EMAIL = "mirailab.studio@gmail.com"
GOOGLE_PASSWORD = "M1r@i.L@b.2025!"
DOMAIN = "mirailab.ddns.org"
COOKIES_FILE = CRED_DIR / "cookies.json"

def snap(page, name="snap"):
    p = CRED_DIR / f"{name}.png"
    page.screenshot(path=str(p))
    print(f"  [snap] {p.name}")

def login_with_google(page, context):
    """Sign in via Google OAuth."""
    print("[*] Clicking 'Sign in with Google'...")

    # Set up page listener for new tabs
    new_pages_list = []
    def on_page(p):
        new_pages_list.append(p)
    context.on("page", on_page)

    # Find and click Google login button
    selectors = [
        'button:has-text("Sign in with Google")',
        'a:has-text("Sign in with Google")',
        'button:has-text("Sign in")',
        'button:has-text("Login")',
    ]
    google_btn = None
    for sel in selectors:
        try:
            google_btn = page.query_selector(sel)
            if google_btn:
                break
        except:
            pass

    if not google_btn:
        print("  [-] No login button found")
        snap(page, "err_no_login_btn")
        return False

    print("  [*] Clicking...")
    google_btn.click()
    time.sleep(4)

    # Check if redirected in same tab
    if "accounts.google.com" in page.url:
        print("[+] Redirected to Google in same tab")
        google_page = page
    else:
        # Check if new tab opened
        google_page = None
        for p in new_pages_list:
            if "accounts.google.com" in p.url:
                google_page = p
                print(f"[+] Google in new tab: {p.url}")
                break

        if not google_page:
            # Check all context pages
            for p in context.pages:
                if "accounts.google.com" in p.url:
                    google_page = p
                    print(f"[+] Google found in context: {p.url}")
                    break

            if not google_page:
                print(f"  [-] Google not found. Current: {page.url}")
                print(f"  [-] New pages: {[p.url for p in new_pages_list]}")
                snap(page, "err_no_google")
                for p in new_pages_list:
                    try:
                        snap(p, "err_new_tab")
                    except:
                        pass
                return False

    # Fill email
    try:
        print("[*] Looking for email field...")
        email_field = google_page.query_selector('input[type="email"], input[name="identifier"]')
        if not email_field:
            print("  [-] No email field")
            snap(google_page, "err_no_email")
            return False

        print("[*] Entering email...")
        email_field.fill(GOOGLE_EMAIL)
        time.sleep(1)

        # Click Next (wait for button to be clickable)
        try:
            google_page.wait_for_selector('[aria-label="Next"], #identifierNext, text=Next', timeout=5000)
        except:
            pass

        next_btn = google_page.query_selector('[aria-label="Next"], #identifierNext, text=Next')
        if next_btn:
            print("[*] Clicking Next...")
            next_btn.click()
        else:
            print("  [*] No Next button, pressing Enter...")
            google_page.keyboard.press('Enter')
        time.sleep(4)

        # Check for password
        content = google_page.content()
        url = google_page.url
        has_pw = 'password' in content.lower() or 'password' in url.lower()

        if has_pw:
            print("[*] Password field detected...")
            pw_field = google_page.query_selector('input[type="password"]')
            if pw_field:
                print("  [*] Filling password...")
                pw_field.fill(GOOGLE_PASSWORD)
                time.sleep(1)

                pw_next = google_page.query_selector('[aria-label="Next"], #passwordNext, text=Next')
                if pw_next:
                    print("  [*] Clicking Next...")
                    pw_next.click()
                else:
                    google_page.keyboard.press('Enter')
                time.sleep(4)
                print("[+] Password submitted")
                snap(google_page, "pw_submitted")
            else:
                print("  [-] No password field")
                snap(google_page, "err_no_pw")
                return False
        else:
            print("[+] No password prompt (2FA or direct login)")
            snap(google_page, "no_pw_prompt")

        # Wait for redirect back to DigitalPlat
        print("[*] Waiting for redirect to DigitalPlat...")
        time.sleep(5)

        # Check all pages
        for p in context.pages:
            if "domain.digitalplat.org" in p.url or "dash.domain.digitalplat.org" in p.url:
                print(f"[+] Back at DigitalPlat: {p.url}")
                snap(p, "after_login")
                return True

        print("  [-] Redirect not detected")
        for p in context.pages:
            try:
                snap(p, f"page_{p.url[:50]}")
            except:
                pass
        return False

    except Exception as e:
        print(f"  [!] Login error: {e}")
        import traceback
        traceback.print_exc()
        snap(google_page, "login_error")
        return False


def renew_domain(page):
    """Find and click the Renew button."""
    print("[*] Looking for Renew button...")
    snap(page, "pre_renew")

    all_btns = page.query_selector_all('button, a, [role="button"], [role="menuitem"]')
    renew_btns = []

    for btn in all_btns:
        try:
            text = btn.inner_text()
            if 'renew' in text.lower() or 'extend' in text.lower():
                renew_btns.append(btn)
                print(f"  [+] Found: \"{text}\"")

            title = btn.get_attribute('title') or ''
            aria = btn.get_attribute('aria-label') or ''
            if 'renew' in (title + aria).lower() or 'extend' in (title + aria).lower():
                renew_btns.append(btn)
                print(f"  [+] Found via attr")
        except:
            continue

    if not renew_btns:
        print("  [-] No Renew button found")
        return False

    btn = renew_btns[0]
    try:
        btn.click()
        print("[+] Clicked Renew button")
        time.sleep(2)
        snap(page, "renew_clicked")
        return True
    except Exception as e:
        print(f"  [!] Click failed: {e}")
        return False


def confirm_renewal(page):
    """Handle confirmation dialogs."""
    print("[*] Looking for confirmation dialog...")
    snap(page, "post_renew")

    all_btns = page.query_selector_all('button, [role="button"], a')
    for btn in all_btns:
        try:
            text = btn.inner_text()
            if any(kw in text.lower() for kw in ['confirm', 'yes', '确认', '确定', 'ok']):
                print(f"  [+] Confirm: \"{text}\"")
                btn.click()
                time.sleep(2)
                snap(page, "confirmed")
                print("[+] Renewal confirmed!")
                return True
        except:
            continue

    print("  [-] No confirmation dialog found")
    return False


def save_cookies(page):
    cookies = page.context.cookies()
    with open(COOKIES_FILE, 'w') as f:
        json.dump(cookies, f, indent=2)
    print(f"[+] Saved {len(cookies)} cookies")


def load_cookies(page):
    if not COOKIES_FILE.exists():
        print("[*] No saved cookies")
        return False
    try:
        with open(COOKIES_FILE) as f:
            cookies = json.load(f)
        page.context.add_cookies(cookies)
        print(f"[+] Loaded {len(cookies)} cookies")
        return True
    except Exception as e:
        print(f"[!] Failed to load cookies: {e}")
        return False


def main():
    print("=" * 60)
    print("DigitalPlat Auto-Renew v6")
    print(f"Domain: {DOMAIN}")
    print("=" * 60)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
            ]
        )

        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
            locale="en-US",
            viewport={"width": 1920, "height": 1080},
            java_script_enabled=True,
            storage_state=None,
        )

        # Anti-detection
        context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            window.chrome = {runtime: {}};
            Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
            Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
        """)

        page = context.new_page()

        # Try cookies first
        load_cookies(page)

        # Step 1: Navigate to DigitalPlat
        print("\n[*] Step 1: Navigating to DigitalPlat...")
        page.goto("https://dash.domain.digitalplat.org/", timeout=30000, wait_until="domcontentloaded")
        time.sleep(2)
        snap(page, "step1_homepage")
        print(f"[+] URL: {page.url}")

        # Step 2: Login
        print("\n[*] Step 2: Login...")
        if not login_with_google(page, context):
            print("\n[!] Login failed. Screenshots:")
            for f in sorted(CRED_DIR.glob("*.png")):
                print(f"  - {f.name}")
            browser.close()
            sys.exit(1)

        snap(page, "step2_loggedin")
        print(f"[+] After login URL: {page.url}")

        # Step 3: Find domains page
        print("\n[*] Step 3: Finding domains page...")
        try:
            links = page.query_selector_all('a')
            for link in links:
                try:
                    text = link.inner_text()
                    if any(kw in text.lower() for kw in ['my domain', '域名', 'domain', '管理']):
                        print(f"[+] Domain link: \"{text}\"")
                        link.click()
                        time.sleep(2)
                        break
                except:
                    continue
            else:
                print("  [*] No domain link, trying URL...")
                page.goto(f"https://dash.domain.digitalplat.org/dashboard/domain?name={DOMAIN}", timeout=15000, wait_until="networkidle")
            snap(page, "step3_domains")
        except Exception as e:
            print(f"  [!] Error: {e}")
            snap(page, "step3_err")

        # Step 4: Renew
        print("\n[*] Step 4: Renewing domain...")
        if renew_domain(page):
            confirm_renewal(page)
            snap(page, "final")
            print(f"\n[+] Renewal complete!")
        else:
            print("\n[!] Renewal not triggered.")

        save_cookies(page)
        snap(page, "final2")

        print("\n[*] Browser open for 10s...")
        time.sleep(10)

        browser.close()

    print("[*] Done.")


if __name__ == "__main__":
    main()
