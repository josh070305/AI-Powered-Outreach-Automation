"""SendGrid email delivery helpers."""

from __future__ import annotations

import os

from env_utils import load_project_env


load_project_env()


def tracking_pixel(email_id: int) -> str:
    base_url = os.getenv("APP_BASE_URL", "http://localhost:8501").rstrip("/")
    return (
        f'<img src="{base_url}/?track=open&email_id={email_id}" '
        'width="1" height="1" style="display:none" alt="" />'
    )


def send_email(to_email: str, subject: str, body: str, email_id: int) -> bool:
    api_key = os.getenv("SENDGRID_API_KEY", "").strip()
    from_email = os.getenv("SENDGRID_FROM_EMAIL", "").strip()

    if not api_key or api_key == "your_key_here" or not from_email:
        print("SendGrid is not configured. Email was not sent.")
        return False

    try:
        from sendgrid import SendGridAPIClient
        from sendgrid.helpers.mail import ClickTracking, Mail, OpenTracking, TrackingSettings

        html_body = body.replace("\n", "<br>") + tracking_pixel(email_id)
        message = Mail(
            from_email=from_email,
            to_emails=to_email,
            subject=subject,
            plain_text_content=body,
            html_content=html_body,
        )
        message.tracking_settings = TrackingSettings(
            open_tracking=OpenTracking(enable=True),
            click_tracking=ClickTracking(enable=True, enable_text=True),
        )
        response = SendGridAPIClient(api_key).send(message)
        return 200 <= response.status_code < 300
    except Exception as exc:
        print(f"SendGrid send failed: {exc}")
        return False
