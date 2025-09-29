def get_session(db, phone):
    session = db.sessions.find_one({"phone": phone})
    if not session:
        session = {
            "phone": phone,
            "state": None,
            "data": {},
            "last_message_sid": None,
            "last_message_text": None,
            "waiting_for_delivery": False,
            "retry_count": 0
        }
        db.sessions.insert_one(session)
    return session

def update_session(db, phone, state=None, data=None, **kwargs):
    """
    Update user session.
    Accepts state, data, and optional fields:
    last_message_sid, last_message_text, waiting_for_delivery, retry_count
    """
    update_fields = {}
    if state is not None:
        update_fields["state"] = state
    if data is not None:
        update_fields["data"] = data
    for key, value in kwargs.items():
        update_fields[key] = value

    if update_fields:
        db.sessions.update_one(
            {"phone": phone},
            {"$set": update_fields},
            upsert=True
        )

def reset_session(db, phone):
    db.sessions.delete_one({"phone": phone})
