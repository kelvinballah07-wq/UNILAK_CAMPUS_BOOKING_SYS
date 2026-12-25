"""Sending email: verification links and password reset links.

With MAIL_SERVER set, emails go out through SMTP (for example Gmail with an app
password). Without it, each email is printed in the Flask terminal, so the
system can be tried on a laptop with no mail account.
"""
import html as html_lib
import smtplib
import ssl
from email.message import EmailMessage

from flask import current_app

# In tests, sent emails are collected here instead of being sent.
outbox = []


def _esc(text):
    """Text typed by users (names, announcements, resource names) shown as text, never as HTML."""
    return html_lib.escape(str(text or ""), quote=True).replace("\n", "<br>")


def _layout(title, intro, button_text, link, footer):
    title, intro, button_text, footer = _esc(title), _esc(intro), _esc(button_text), _esc(footer)
    link = html_lib.escape(str(link or ""), quote=True)
    return f"""\
<!doctype html>
<html><body style="margin:0;background:#f5f7fa;font-family:Segoe UI,Arial,sans-serif;color:#1a1d23">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="padding:32px 12px">
    <tr><td align="center">
      <table role="presentation" width="480" cellpadding="0" cellspacing="0"
             style="max-width:480px;background:#ffffff;border-radius:14px;padding:32px">
        <tr><td>
          <div style="font-weight:700;font-size:18px;color:#1b3f8b">Campus Booking</div>
          <h1 style="font-size:20px;margin:20px 0 8px">{title}</h1>
          <p style="font-size:15px;line-height:1.55;margin:0 0 24px">{intro}</p>
          <a href="{link}" style="display:inline-block;background:#1b3f8b;color:#ffffff;text-decoration:none;
             padding:12px 22px;border-radius:8px;font-weight:600">{button_text}</a>
          <p style="font-size:13px;color:#646b78;line-height:1.5;margin:24px 0 0">
            If the button does not work, copy this link into your browser:<br>
            <a href="{link}" style="color:#1b3f8b;word-break:break-all">{link}</a>
          </p>
          <p style="font-size:13px;color:#646b78;margin:16px 0 0">{footer}</p>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body></html>"""


def send_email(to, subject, text, html=None):
    cfg = current_app.config
    if cfg.get("TESTING"):
        outbox.append({"to": to, "subject": subject, "text": text, "html": html})
        return

    if cfg.get("BREVO_API_KEY"):
        return _send_with_brevo(cfg, to, subject, text, html)

    if not cfg.get("MAIL_SERVER"):
        banner = "=" * 70
        print(f"\n{banner}\nEMAIL (not sent: MAIL_SERVER is not set)\nTo: {to}\n"
              f"Subject: {subject}\n\n{text}\n{banner}\n", flush=True)
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg["MAIL_FROM"]
    msg["To"] = to
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")

    context = ssl.create_default_context()
    if cfg.get("MAIL_USE_SSL"):
        server = smtplib.SMTP_SSL(cfg["MAIL_SERVER"], cfg["MAIL_PORT"], context=context, timeout=20)
    else:
        server = smtplib.SMTP(cfg["MAIL_SERVER"], cfg["MAIL_PORT"], timeout=20)
        if cfg.get("MAIL_USE_TLS"):
            server.starttls(context=context)
    try:
        if cfg.get("MAIL_USERNAME"):
            server.login(cfg["MAIL_USERNAME"], cfg["MAIL_PASSWORD"])
        server.send_message(msg)
    finally:
        server.quit()


def _send_with_brevo(cfg, to, subject, text, html):
    """Send through Brevo's HTTPS API (port 443). Used on hosts that block SMTP ports,
    such as Render's free plan. Needs BREVO_API_KEY and a sender verified in Brevo."""
    import json
    import urllib.error
    import urllib.request
    from email.utils import parseaddr

    name, address = parseaddr(cfg["MAIL_FROM"])
    body = {
        "sender": {"name": name or "Campus Booking", "email": address},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": text,
    }
    if html:
        body["htmlContent"] = html
    request_ = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email", data=json.dumps(body).encode(), method="POST",
        headers={"api-key": cfg["BREVO_API_KEY"], "Content-Type": "application/json",
                 "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request_, timeout=20) as response:
            response.read()
    except urllib.error.HTTPError as err:
        detail = err.read().decode(errors="replace")[:300]
        raise RuntimeError(f"Brevo refused the email ({err.code}): {detail}") from err


def send_verification_email(user, link):
    hours = current_app.config["VERIFY_TOKEN_HOURS"]
    text = (f"Hello {user.full_name},\n\nWelcome to Campus Booking. Confirm your email address "
            f"to activate your account:\n\n{link}\n\nThe link expires in {hours} hours. "
            f"If you did not create an account, you can ignore this email.")
    html = _layout("Confirm your email address",
                   f"Hello {user.full_name}, welcome to Campus Booking. Confirm your email address "
                   f"to activate your account and start booking library and laboratory resources.",
                   "Confirm email", link,
                   f"The link expires in {hours} hours. If you did not create an account, ignore this email.")
    send_email(user.email, "Confirm your Campus Booking account", text, html)


def send_invitation_email(user, link):
    from .. import rules
    hours = rules.INVITE_LINK_HOURS
    reg = f" (registration number {user.reg_number})" if user.reg_number else ""
    text = (f"Hello {user.full_name},\n\nThe university has created your Campus Booking account{reg}. "
            f"Set your password to start booking library and laboratory resources:\n\n{link}\n\n"
            f"The link works for {hours} hours and only once. If it expires, use "
            f"\u201cForgot password?\u201d on the sign-in page to get a new one.")
    html = _layout("Your Campus Booking account is ready",
                   f"Hello {user.full_name}, the university has created your Campus Booking account{reg}. "
                   f"Set your password to start booking library and laboratory resources.",
                   "Set my password", link,
                   f"The link works for {hours} hours and only once. If it expires, use "
                   f"\u201cForgot password?\u201d on the sign-in page to get a new one.")
    send_email(user.email, "Your Campus Booking account is ready", text, html)


def send_password_reset_email(user, link):
    minutes = current_app.config["RESET_TOKEN_MINUTES"]
    text = (f"Hello {user.full_name},\n\nWe received a request to reset your Campus Booking "
            f"password. Choose a new password here:\n\n{link}\n\nThe link expires in {minutes} "
            f"minutes and works once. If you did not ask for this, ignore this email; your "
            f"password will not change.")
    html = _layout("Reset your password",
                   f"Hello {user.full_name}, we received a request to reset your Campus Booking password.",
                   "Choose a new password", link,
                   f"The link expires in {minutes} minutes and works once. If you did not ask for this, "
                   f"ignore this email; your password will not change.")
    send_email(user.email, "Reset your Campus Booking password", text, html)


def send_announcement_emails(app, recipients, title, text, sender_name):
    """Email an announcement to [(email, full_name), ...] in the background.

    Runs in its own thread so posting returns at once; each email is sent separately, so
    students never see each other's addresses. Failures are logged and skipped.
    """
    import threading

    def run():
        with app.app_context():
            link = app.config["FRONTEND_URL"].rstrip("/") + "/announcements"
            for email, name in recipients:
                try:
                    body = (f"Hello {name},\n\n{text}\n\n{sender_name}\n\n"
                            f"See all announcements: {link}\n\nCampus Booking, UNILAK")
                    html = _layout(title, f"{text}\n\n{sender_name}", "See all announcements", link,
                                   "You get these emails because you have a Campus Booking account. "
                                   "You can turn them off in Settings > Preferences.")
                    send_email(email, f"Announcement: {title}", body, html)
                except Exception:  # noqa: BLE001 - one bad address must not stop the rest
                    app.logger.exception("Announcement email to %s failed", email)

    if app.config.get("TESTING"):
        run()
    else:
        threading.Thread(target=run, daemon=True).start()


def send_plain_notice(user, subject, text, path="/my-bookings", button="Open Campus Booking"):
    """A short notice (reminder, waiting-list news) with a button to a page in the app."""
    link = current_app.config["FRONTEND_URL"].rstrip("/") + path
    body = f"Hello {user.full_name},\n\n{text}\n\n{button}: {link}\n\nCampus Booking, UNILAK"
    html = _layout(subject, text, button, link,
                   "You get these emails because you have bookings in Campus Booking. "
                   "Students can turn reminder emails off in Settings > Preferences.")
    send_email(user.email, subject, body, html)
