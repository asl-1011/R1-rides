from pymongo import MongoClient
from config import MONGO_URI

# Connect to MongoDB
client = MongoClient(MONGO_URI)

# Select database explicitly (equivalent to `client.db('R1_rides')`)
db = client["R1_rides"]
