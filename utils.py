import os
import requests
from typing import Optional, Dict
from datetime import datetime

from models import CAB_TYPES

GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY")

# -------------------- Google Maps Helpers --------------------
def get_place_address(place_name: str) -> Optional[Dict]:
    try:
        url = "https://maps.googleapis.com/maps/api/geocode/json"
        params = {"address": place_name, "key": GOOGLE_MAPS_API_KEY}
        response = requests.get(url, params=params)
        data = response.json()
        if data.get("results"):
            result = data["results"][0]
            return {
                "address": result["formatted_address"],
                "location": {
                    "lat": result["geometry"]["location"]["lat"],
                    "lng": result["geometry"]["location"]["lng"],
                },
            }
        return None
    except Exception as e:
        print(f"Geocoding error: {e}")
        return None


def get_distance_duration(origin: str, destination: str) -> Optional[Dict]:
    try:
        url = "https://maps.googleapis.com/maps/api/distancematrix/json"
        params = {
            "origins": origin,
            "destinations": destination,
            "mode": "driving",
            "key": GOOGLE_MAPS_API_KEY,
        }
        response = requests.get(url, params=params)
        data = response.json()
        element = data.get("rows", [{}])[0].get("elements", [{}])[0]
        if element.get("status") == "OK":
            return {
                "distance": element["distance"]["value"] / 1000,  # km
                "duration": element["duration"]["value"] / 60,    # minutes
            }
        return None
    except Exception as e:
        print(f"Distance matrix error: {e}")
        return None


# -------------------- City / Outside Check --------------------
def is_outside_regina(location: dict) -> bool:
    """
    Returns True if a location (lat/lng dict) is outside Regina city limits.
    Example: lat 50.20-50.35, lng -104.55 to -104.40 = inside Regina
    """
    lat = location.get("lat")
    lng = location.get("lng")
    if lat is None or lng is None:
        return True  # treat invalid location as outside
    return not (50.20 <= lat <= 50.35 and -104.55 <= lng <= -104.40)


# -------------------- Fare Calculation --------------------
def calculate_fare(distance_km: float, hour: int, pickup_loc: dict, dropoff_loc: dict) -> float:
    """
    Calculate fare based on distance, time of day, and whether it's inside Regina.
    """
    day_rate = 7 <= hour < 22
    outside_city = is_outside_regina(pickup_loc) or is_outside_regina(dropoff_loc)

    if not outside_city:
        # within Regina
        if distance_km <= 6:
            fare = 10
        elif distance_km <= 15:
            fare = 15
        elif distance_km <= 20:
            fare = 20
        else:
            fare = 25
        if not day_rate:
            fare *= 1.2  # 20% surcharge at night
    else:
        # outside Regina
        base_fare = 25
        extra_distance = max(0, distance_km - 20)
        fare = base_fare + extra_distance
        if not day_rate:
            fare *= 1.2

    return round(fare, 2)
