from models import CAB_TYPES

def sanitize_input(data):
    """Reject keys with $ or . to avoid NoSQL injection."""
    if isinstance(data, dict):
        for k, v in data.items():
            if k.startswith("$") or "." in k:
                raise ValueError("Invalid field name.")
            sanitize_input(v)
    elif isinstance(data, list):
        for item in data:
            sanitize_input(item)

def validate_driver(data):
    if not data.get("name") or not isinstance(data["name"], str):
        return "Invalid name"
    if not data.get("phone") or not data["phone"].isdigit():
        return "Invalid phone"
    if data.get("vehicle_type") not in CAB_TYPES:
        return "Invalid vehicle type"
    return None
