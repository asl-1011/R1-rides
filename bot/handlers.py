from flask import jsonify
from datetime import datetime
from uuid import uuid4
from bot.session_manager import get_session, update_session, reset_session
from bot.twilio_helper import send_whatsapp_message, check_message_status
from utils import get_place_address, get_distance_duration, calculate_fare
from models import STATES, CAB_TYPES
from bot.payments.stripe_module import create_checkout_session, check_payment_status

# Configuration
MESSAGE_RETRY_LIMIT = 3


def handle_message(db, phone, incoming_msg):
    """
    Main message handler for WhatsApp cab bot.
    FSM-based state machine with Stripe checkout integration.
    """
    sess = get_session(db, phone)
    state = sess.get("state") or STATES["MENU"]
    data = sess.get("data") or {}

    incoming_msg = (incoming_msg or "").strip()
    lower_msg = incoming_msg.lower()

    # -------------------- Delivery Lock --------------------
    waiting = sess.get("waiting_for_delivery", False)
    last_sid = sess.get("last_message_sid")
    retry_count = sess.get("retry_count", 0)

    if waiting and last_sid:
        status = check_message_status(last_sid)
        if status in ["delivered", "sent", "read"]:
            update_session(db, phone, state, data,
                           waiting_for_delivery=False,
                           last_message_sid=None,
                           retry_count=0)
        elif status in ["failed", "undelivered"]:
            if retry_count < MESSAGE_RETRY_LIMIT:
                msg_text = sess.get("last_message_text", "Previous message")
                sid, _ = send_whatsapp_message(phone, msg_text)
                update_session(db, phone, state, data,
                               last_message_sid=sid,
                               retry_count=retry_count + 1,
                               waiting_for_delivery=True)
                return jsonify({"success": True})
            else:
                send_whatsapp_message(phone, "⚠️ Previous message failed repeatedly. Please start again with 'hi'.")
                reset_session(db, phone)
                return jsonify({"success": True})
        else:
            # queued or sending
            return jsonify({"success": True})

    # -------------------- FSM Handlers --------------------

    # --- Restart / Menu ---
    if lower_msg in ["hi", "hello", "start", "new ride", "menu"]:
        state_msg = (
            "*👋 Welcome to Regina Cab Service!* 🚖\n\n"
            "1️⃣ Book a new ride\n"
            "2️⃣ Get fare estimate\n"
            "3️⃣ Change language\n"
            "4️⃣ Talk to support\n\n"
            "Reply with the number of your choice."
        )
        sid, _ = send_whatsapp_message(phone, state_msg)
        update_session(db, phone, STATES["MENU"], {},
                       last_message_sid=sid,
                       last_message_text=state_msg,
                       waiting_for_delivery=True)
        return jsonify({"success": True})

    # --- MENU ---
    if state == STATES["MENU"]:
        if lower_msg == "1":
            data.clear()
            state_msg = "🚖 Great! Where should I pick you up from?"
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, STATES["PICKUP"], data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        elif lower_msg == "2":
            data["estimateOnly"] = True
            state_msg = "📍 Enter your pickup location for fare estimate:"
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, STATES["PICKUP"], data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        elif lower_msg == "3":
            state_msg = "🌐 Language options coming soon!"
            sid, _ = send_whatsapp_message(phone, state_msg)
            reset_session(db, phone)
        elif lower_msg == "4":
            state_msg = "☎️ Call support at +1-306-123-4567."
            sid, _ = send_whatsapp_message(phone, state_msg)
            reset_session(db, phone)
        else:
            state_msg = "❌ Invalid choice. Type 1, 2, 3, or 4."
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, state, data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        return jsonify({"success": True})

    # --- PICKUP ---
    if state == STATES["PICKUP"]:
        if incoming_msg.isdigit():
            state_msg = "❌ Please provide a valid pickup location, not a number."
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, state, data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
            return jsonify({"success": True})

        data["pickup"] = incoming_msg
        state_msg = (
            f"Pickup: {incoming_msg}\n\n"
            "⏰ When do you want the ride? Reply with *Now*, *Maybe now*, *Later*, or *Maybe later*."
        )
        sid, _ = send_whatsapp_message(phone, state_msg)
        update_session(db, phone, STATES["SCHEDULE"], data,
                       last_message_sid=sid,
                       last_message_text=state_msg,
                       waiting_for_delivery=True)
        return jsonify({"success": True})

    # --- SCHEDULE ---
    if state == STATES["SCHEDULE"]:
        if lower_msg in ["now", "maybe now"]:
            data["schedule"] = datetime.utcnow()
            state_msg = "📍 Where should I drop you off?"
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, STATES["DROPOFF"], data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        elif lower_msg in ["later", "maybe later"]:
            state_msg = "Enter pickup date & time like YYYY-MM-DD HH:MM"
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, STATES["LATER_TIME"], data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        else:
            state_msg = "❌ Invalid option. Reply *Now*, *Maybe now*, *Later*, or *Maybe later*."
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, state, data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        return jsonify({"success": True})

    # --- LATER_TIME ---
    if state == STATES["LATER_TIME"]:
        try:
            pickup_time = datetime.strptime(incoming_msg, "%Y-%m-%d %H:%M")
            if pickup_time < datetime.utcnow():
                state_msg = "❌ Pickup cannot be in the past."
            else:
                data["schedule"] = pickup_time
                state_msg = "📍 Where should I drop you off?"
                update_session(db, phone, STATES["DROPOFF"], data)
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, state, data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        except:
            state_msg = "❌ Invalid format. Enter like YYYY-MM-DD HH:MM."
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, state, data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        return jsonify({"success": True})

    # --- DROPOFF ---
    if state == STATES["DROPOFF"]:
        if incoming_msg.isdigit():
            state_msg = "❌ Please provide a valid dropoff location, not a number."
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, state, data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
            return jsonify({"success": True})

        data["dropoff"] = incoming_msg
        pickup_result = get_place_address(data["pickup"])
        dropoff_result = get_place_address(data["dropoff"])
        if pickup_result and dropoff_result:
            distance_result = get_distance_duration(pickup_result["address"], dropoff_result["address"])
            if distance_result:
                hour = datetime.utcnow().hour
                fare = calculate_fare(distance_result["distance"], hour,
                                      pickup_result["location"], dropoff_result["location"])
                data.update({
                    "fare": fare,
                    "distance": distance_result["distance"],
                    "pickup_loc": pickup_result["location"],
                    "dropoff_loc": dropoff_result["location"]
                })
                if data.get("estimateOnly"):
                    state_msg = (
                        f"📏 Distance: {distance_result['distance']:.2f} km\n"
                        f"💵 Estimated fare: ${fare} CAD\n\n"
                        "👉 Type 'start' to go back to the main menu."
                    )
                    sid, _ = send_whatsapp_message(phone, state_msg)
                    reset_session(db, phone)
                    return jsonify({"success": True})
                cab_options = ", ".join(CAB_TYPES)
                state_msg = (
                    f"📏 Distance: {distance_result['distance']:.2f} km\n"
                    f"💵 Estimated fare: ${fare} CAD\n\n"
                    f"Choose cab type ({cab_options})"
                )
                sid, _ = send_whatsapp_message(phone, state_msg)
                update_session(db, phone, STATES["CAB_TYPE"], data,
                               last_message_sid=sid,
                               last_message_text=state_msg,
                               waiting_for_delivery=True)
            else:
                state_msg = "❌ Could not calculate distance."
                sid, _ = send_whatsapp_message(phone, state_msg)
                update_session(db, phone, state, data,
                               last_message_sid=sid,
                               last_message_text=state_msg,
                               waiting_for_delivery=True)
        else:
            state_msg = "❌ Pickup or dropoff not found."
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, state, data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        return jsonify({"success": True})

    # --- CAB_TYPE ---
    if state == STATES["CAB_TYPE"]:
        choice = incoming_msg.title()
        if choice in CAB_TYPES:
            data["cab_type"] = choice
            state_msg = (
                f"Confirm booking:\n"
                f"Pickup: {data['pickup']}\n"
                f"Dropoff: {data['dropoff']}\n"
                f"Fare: ${data['fare']}\n\n"
                "Reply Yes/No."
            )
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, STATES["CONFIRM"], data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        else:
            state_msg = f"❌ Invalid cab type. Choose one of: {', '.join(CAB_TYPES)}"
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, state, data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        return jsonify({"success": True})

    # --- CONFIRM ---
    if state == STATES["CONFIRM"]:
        if lower_msg in ["yes", "y"]:
            booking_id = str(uuid4())[:8]
            data["booking_id"] = booking_id

            # Insert booking into DB before Stripe
            booking_doc = {
                "booking_id": booking_id,
                "phone": phone,
                "pickup": data.get("pickup"),
                "dropoff": data.get("dropoff"),
                "schedule": data.get("schedule"),
                "fare": data.get("fare"),
                "distance": data.get("distance"),
                "pickup_loc": data.get("pickup_loc"),
                "dropoff_loc": data.get("dropoff_loc"),
                "cab_type": data.get("cab_type"),
                "status": "pending",
                "payment_status": "pending",
                "payment_attempts": 0,
                "created_at": datetime.utcnow()
            }
            db.bookings.insert_one(booking_doc)

            # Now create Stripe checkout
            checkout_url, _ = create_checkout_session(
                amount_cad=data["fare"],
                booking_id=booking_id,
                db=db
            )

            state_msg = f"💳 Complete your payment here: {checkout_url}"
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, STATES["PAYMENT_PENDING"], data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        elif lower_msg in ["no", "n"]:
            state_msg = "❌ Booking cancelled. Type 'start' to begin again."
            sid, _ = send_whatsapp_message(phone, state_msg)
            reset_session(db, phone)
        else:
            state_msg = "❌ Please reply Yes or No to confirm booking."
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, state, data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        return jsonify({"success": True})

    # --- PAYMENT_PENDING ---
    if state == STATES["PAYMENT_PENDING"]:
        booking_id = data.get("booking_id")
        payment_status = check_payment_status(db, booking_id)

        if payment_status == "paid":
            state_msg = "✅ Payment received! Your ride is confirmed."
            sid, _ = send_whatsapp_message(phone, state_msg)
            reset_session(db, phone)
        else:
            state_msg = "⚠️ Payment pending. Please complete the payment from the link sent."
            sid, _ = send_whatsapp_message(phone, state_msg)
            update_session(db, phone, state, data,
                           last_message_sid=sid,
                           last_message_text=state_msg,
                           waiting_for_delivery=True)
        return jsonify({"success": True})

    # --- Fallback ---
    state_msg = "🤖 I didn't understand that. Type 'start' to go back or '1' to book a ride."
    sid, _ = send_whatsapp_message(phone, state_msg)
    update_session(db, phone, state, data,
                   last_message_sid=sid,
                   last_message_text=state_msg,
                   waiting_for_delivery=True)
    return jsonify({"success": True})
