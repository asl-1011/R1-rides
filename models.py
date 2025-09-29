from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any

# -------------------- User Session --------------------
@dataclass
class UserSession:
    phone: str
    state: str
    data: Dict[str, Any] = field(default_factory=dict)
    _id: Optional[str] = None
    last_activity: Optional[datetime] = None
    created_at: datetime = field(default_factory=datetime.utcnow)

# -------------------- Booking --------------------
@dataclass
class Booking:
    phone: str
    pickup: str
    dropoff: str
    pickup_loc: Dict[str, float]  # {'lat': float, 'lng': float}
    dropoff_loc: Dict[str, float]
    distance: float
    fare: float
    cab_type: str
    booking_id: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
    driver: Optional[str] = None
    status: str = 'pending'
    estimate_only: bool = False
    schedule: Optional[datetime] = None
    _id: Optional[str] = None

# -------------------- Driver --------------------
@dataclass
class Driver:
    name: str
    phone: str
    vehicle_type: str
    license_plate: str
    status: str = 'offline'
    rating: float = 5.0
    total_rides: int = 0
    earnings: float = 0.0
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_active: datetime = field(default_factory=datetime.utcnow)
    current_location: Optional[Dict[str, float]] = None
    _id: Optional[str] = None

# -------------------- States --------------------
STATES = {
    "MENU": "menu",
    "PICKUP": "pickup",
    "DROPOFF": "dropoff",
    "CAB_TYPE": "cab_type",
    "CONFIRM": "confirm",
    "SCHEDULE": "schedule",
    "LATER_TIME": "later_time",
    "PAYMENT_PENDING": "payment_pending"  # <-- add this line
}


# -------------------- Cab Types --------------------
CAB_TYPES = ["Sedan", "SUV", "Mini", "Auto"]
