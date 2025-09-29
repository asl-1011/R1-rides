import sys
from datetime import datetime
from uuid import uuid4

# --- Import your bot pieces ---
from bot.session_manager import get_session, update_session, reset_session, init_db
from bot.payments.stripe_module import create_checkout_session, check_payment_status
from utils import get_place_address, get_distance_duration, calculate_fare
from models import STATES, CAB_TYPES

# --- Replace Twilio send ---
def send_terminal_message(phone, text):
    print(f"\nBOT → {phone}: {text}\n")
    return "local-sid", None


# --- Core FSM logic, simplified for CLI ---
def handle_cli_message(db, phone, incoming_msg):
    sess = get_session(db, phone)
    state = sess.get("state") or STATES["MENU"]
    data = sess.get("data") or {}

    incoming_msg = (incoming_msg or "").strip()
    lower_msg = incoming_msg.lower()

    # MENU
    if lower_msg in ["hi", "start", "menu"]:
        msg = (
            "*👋 Welcome to Regina Cab Service!* 🚖\n\n"
            "1️⃣ Book a new ride\n"
            "2️⃣ Get fare estimate\n"
            "3️⃣ Change language\n"
            "4️⃣ Talk to support\n\n"
            "Reply with the number of your choice."
        )
        send_terminal_message(phone, msg)
        update_session(db, phone, STATES["MENU"], {})
        return

    if state == STATES["MENU"]:
        if lower_msg == "1":
            msg = "🚖 Great! Where should I pick you up from?"
            send_terminal_message(phone, msg)
            update_session(db, phone, STATES["PICKUP"], {})
        elif lower_msg == "2":
            msg = "📍 Enter your pickup location for fare estimate:"
            send_terminal_message(phone, msg)
            update_session(db, phone, STATES["PICKUP"], {"estimateOnly": True})
        elif lower_msg == "3":
            send_terminal_message(phone, "🌐 Language options coming soon!")
            reset_session(db, phone)
        elif lower_msg == "4":
            send_terminal_message(phone, "☎️ Call support at +1-306-123-4567.")
            reset_session(db, phone)
        else:
            send_terminal_message(phone, "❌ Invalid choice. Type 1, 2, 3, or 4.")

    elif state == STATES["PICKUP"]:
        data["pickup"] = incoming_msg
        msg = (
            f"Pickup: {incoming_msg}\n\n"
            "⏰ When do you want the ride? Reply with *Now* or *Later*."
        )
        send_terminal_message(phone, msg)
        update_session(db, phone, STATES["SCHEDULE"], data)

    elif state == STATES["SCHEDULE"]:
        if lower_msg == "now":
            data["schedule"] = datetime.utcnow()
            msg = "📍 Where should I drop you off?"
            send_terminal_message(phone, msg)
            update_session(db, phone, STATES["DROPOFF"], data)
        elif lower_msg == "later":
            msg = "Enter pickup date & time like YYYY-MM-DD HH:MM"
            send_terminal_message(phone, msg)
            update_session(db, phone, STATES["LATER_TIME"], data)
        else:
            send_terminal_message(phone, "❌ Invalid. Reply *Now* or *Later*.")

    elif state == STATES["LATER_TIME"]:
        try:
            pickup_time = datetime.strptime(incoming_msg, "%Y-%m-%d %H:%M")
            if pickup_time < datetime.utcnow():
                send_terminal_message(phone, "❌ Pickup cannot be in the past.")
            else:
                data["schedule"] = pickup_time
                msg = "📍 Where should I drop you off?"
                send_terminal_message(phone, msg)
                update_session(db, phone, STATES["DROPOFF"], data)
        except:
            send_terminal_message(phone, "❌ Invalid format. Use YYYY-MM-DD HH:MM.")

    elif state == STATES["DROPOFF"]:
        data["dropoff"] = incoming_msg
        pickup_result = get_place_address(data["pickup"])
        dropoff_result = get_place_address(data["dropoff"])
        if pickup_result and dropoff_result:
            dist = get_distance_duration(pickup_result["address"], dropoff_result["address"])
            fare = calculate_fare(dist["distance"], datetime.utcnow().hour,
                                  pickup_result["location"], dropoff_result["location"])
            data.update({
                "fare": fare,
                "distance": dist["distance"],
                "pickup_loc": pickup_result["location"],
                "dropoff_loc": dropoff_result["location"]
            })
            if data.get("estimateOnly"):
                send_terminal_message(phone, f"📏 Distance: {dist['distance']} km\n💵 Fare: ${fare}")
                reset_session(db, phone)
                return
            msg = f"📏 {dist['distance']} km, 💵 ${fare} CAD\nChoose cab type: {', '.join(CAB_TYPES)}"
            send_terminal_message(phone, msg)
            update_session(db, phone, STATES["CAB_TYPE"], data)
        else:
            send_terminal_message(phone, "❌ Pickup or dropoff not found.")

    elif state == STATES["CAB_TYPE"]:
        choice = incoming_msg.title()
        if choice in CAB_TYPES:
            data["cab_type"] = choice
            msg = (
                f"Confirm booking:\n"
                f"Pickup: {data['pickup']}\nDropoff: {data['dropoff']}\nFare: ${data['fare']}\n\n"
                "Reply Yes/No."
            )
            send_terminal_message(phone, msg)
            update_session(db, phone, STATES["CONFIRM"], data)
        else:
            send_terminal_message(phone, f"❌ Invalid. Choose: {', '.join(CAB_TYPES)}")

    elif state == STATES["CONFIRM"]:
        if lower_msg in ["yes", "y"]:
            booking_id = str(uuid4())[:8]
            data["booking_id"] = booking_id
            checkout_url, _ = create_checkout_session(amount_cad=data["fare"], booking_id=booking_id, db=db)
            send_terminal_message(phone, f"💳 Pay here: {checkout_url}")
            update_session(db, phone, STATES["PAYMENT_PENDING"], data)
        elif lower_msg in ["no", "n"]:
            send_terminal_message(phone, "❌ Booking cancelled. Type 'start' to begin again.")
            reset_session(db, phone)
        else:
            send_terminal_message(phone, "❌ Reply Yes or No.")

    elif state == STATES["PAYMENT_PENDING"]:
        booking_id = data.get("booking_id")
        status = check_payment_status(db, booking_id)
        if status == "paid":
            send_terminal_message(phone, "✅ Payment received! Ride confirmed.")
            reset_session(db, phone)
        else:
            send_terminal_message(phone, "⚠️ Payment pending. Complete the link above.")

    else:
        send_terminal_message(phone, "🤖 I didn't understand that. Type 'start'.")


# --- CLI Runner ---
def run_cli():
    phone = "+13061234567"
    db = init_db()  # or however you init your db/session

    print("🚖 Regina Cab CLI Bot 🚖")
    print("Type 'hi' to begin. Type 'exit' to quit.")

    while True:
        try:
            msg = input(f"\nYOU → {phone}: ").strip()
            if msg.lower() in ["exit", "quit"]:
                print("👋 Bye!")
                break
            handle_cli_message(db, phone, msg)
        except KeyboardInterrupt:
            print("\n👋 Bye!")
            sys.exit(0)


if __name__ == "__main__":
    run_cli()
