# twilio_helper.py
from twilio.rest import Client
from time import sleep
from config import TWILIO_SID, TWILIO_TOKEN, TWILIO_WHATSAPP_FROM

client = Client(TWILIO_SID, TWILIO_TOKEN)

MAX_RETRIES = 3
RETRY_DELAY = 5  # seconds between retries

def send_whatsapp_message(to: str, body: str) -> tuple[str, str]:
    """
    Send a WhatsApp message via Twilio with retry logic and gap between attempts.
    
    Args:
        to (str): Recipient phone number (with country code, e.g., +1234567890)
        body (str): Message body text

    Returns:
        tuple: (message SID, status) - status can be 'queued', 'sent', 'delivered', 'failed', or 'error'
    """
    if not to.startswith("+"):
        print(f"[Warning] Phone number '{to}' missing '+' prefix. Attempting to send anyway.")

    attempt = 0
    while attempt < MAX_RETRIES:
        attempt += 1
        try:
            message = client.messages.create(
                from_=f"whatsapp:{TWILIO_WHATSAPP_FROM}",
                to=f"whatsapp:{to}",
                body=body
            )
            sid, status = message.sid, message.status
            print(f"[Attempt {attempt}] Message SID: {sid}, Status: {status}")

            # Successful send or queued, no retry needed
            if status in ["queued", "sent", "delivered"]:
                return sid, status

            # Failed delivery, retry after a gap
            print(f"[Attempt {attempt}] Message status '{status}'. Retrying in {RETRY_DELAY}s...")
            sleep(RETRY_DELAY)

        except Exception as e:
            print(f"[Attempt {attempt}] Error sending message: {e}")
            if attempt < MAX_RETRIES:
                print(f"Retrying in {RETRY_DELAY}s...")
                sleep(RETRY_DELAY)
            else:
                return None, "error"

    return None, "error"


def check_message_status(message_sid: str) -> str:
    """
    Check the delivery status of a previously sent message using its SID.

    Args:
        message_sid (str): Twilio message SID

    Returns:
        str: Status ('queued', 'sent', 'delivered', 'failed', 'undelivered', 'error')
    """
    try:
        message = client.messages(message_sid).fetch()
        print(f"Checked SID {message_sid}, status: {message.status}")
        return message.status
    except Exception as e:
        print(f"Error checking message status for SID {message_sid}: {e}")
        return "error"
