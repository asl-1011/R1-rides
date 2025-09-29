import stripe
from datetime import datetime, timezone
from flask import request, jsonify
from urllib.parse import urljoin
from config import STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET, BASE_URL

stripe.api_key = STRIPE_SECRET_KEY

# -------------------- CREATE CHECKOUT SESSION --------------------
def create_checkout_session(amount_cad: float, booking_id: str, db):
    """
    Create Stripe Checkout Session and return URL.
    Stores session ID in booking document for tracking.
    """
    if amount_cad <= 0:
        raise ValueError("Amount must be positive")
    if not booking_id or len(booking_id) < 6:
        raise ValueError("Invalid booking_id")

    try:
        session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            line_items=[{
                "price_data": {
                    "currency": "cad",
                    "product_data": {"name": f"Advance Payment for Ride {booking_id}"},
                    "unit_amount": int(round(amount_cad * 100)),  # cents
                },
                "quantity": 1,
            }],
            mode="payment",
            success_url=urljoin(BASE_URL, f"/pay/success/{booking_id}"),
            cancel_url=urljoin(BASE_URL, f"/pay/cancel/{booking_id}"),
            client_reference_id=booking_id,
            metadata={"booking_id": booking_id}
        )

        checkout_url = session.url

        # Store session ID in MongoDB
        db.bookings.update_one(
            {"booking_id": booking_id},
            {
                "$set": {
                    "stripe_session_id": session.id,
                    "payment_status": "pending",
                    "payment_created_at": datetime.utcnow().replace(tzinfo=timezone.utc)
                }
            }
        )

        return checkout_url, None  # QR code removed

    except Exception as e:
        print(f"[Stripe] create_checkout_session error: {e}")
        return None, None


# -------------------- CHECK PAYMENT STATUS --------------------
def check_payment_status(db, booking_id: str):
    """
    Returns payment status: 'paid', 'pending', 'not_found', or 'error'.
    Updates booking if paid.
    """
    if not booking_id:
        return "invalid_id"

    booking = db.bookings.find_one({"booking_id": booking_id})
    if not booking:
        return "not_found"

    session_id = booking.get("stripe_session_id")
    if not session_id:
        return "no_session"

    try:
        session = stripe.checkout.Session.retrieve(session_id)
        if session.payment_status == "paid":
            db.bookings.update_one(
                {"booking_id": booking_id},
                {
                    "$set": {
                        "payment_status": "paid",
                        "status": "confirmed",
                        "transaction_id": session.payment_intent,
                        "paid_at": datetime.utcnow().replace(tzinfo=timezone.utc)
                    }
                }
            )
            return "paid"
        return session.payment_status or "pending"
    except Exception as e:
        print(f"[Stripe] check_payment_status error: {e}")
        return "error"


# -------------------- STRIPE WEBHOOK --------------------
def stripe_webhook_handler(db):
    """
    Handles Stripe webhook events:
    - checkout.session.completed → marks booking as paid
    - payment_intent.payment_failed → marks booking as failed
    """
    payload = request.data
    sig_header = request.headers.get("Stripe-Signature")

    if not sig_header:
        return jsonify({"error": "Missing signature"}), 400

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, STRIPE_WEBHOOK_SECRET
        )
    except stripe.error.SignatureVerificationError:
        return jsonify({"error": "Invalid signature"}), 400
    except Exception as e:
        return jsonify({"error": f"Webhook error: {e}"}), 400

    try:
        # --- Payment successful ---
        if event["type"] == "checkout.session.completed":
            session_obj = event["data"]["object"]
            booking_id = (
                session_obj.get("client_reference_id")
                or session_obj.get("metadata", {}).get("booking_id")
            )

            if not booking_id:
                print("[Stripe Webhook] Missing booking_id in session metadata")
                return jsonify({"error": "No booking_id"}), 400

            db.bookings.update_one(
                {"booking_id": booking_id},
                {
                    "$set": {
                        "payment_status": "paid",
                        "status": "confirmed",
                        "transaction_id": session_obj.get("payment_intent"),
                        "stripe_session_id": session_obj.id,
                        "paid_at": datetime.utcnow().replace(tzinfo=timezone.utc),
                    }
                }
            )

            print(f"[Stripe Webhook] ✅ Booking {booking_id} marked as PAID")

        # --- Payment failed ---
        elif event["type"] == "payment_intent.payment_failed":
            payment_intent = event["data"]["object"]
            booking_id = payment_intent.get("metadata", {}).get("booking_id")

            if booking_id:
                db.bookings.update_one(
                    {"booking_id": booking_id},
                    {"$set": {"payment_status": "failed"}}
                )
                print(f"[Stripe Webhook] ❌ Booking {booking_id} marked as FAILED")

        return jsonify({"status": "ok"}), 200

    except Exception as e:
        print(f"[Stripe] webhook handling error: {e}")
        return jsonify({"error": "Internal error"}), 500
