import os

# JWT Configuration
SECRET_KEY = os.environ.get("MEDSCRIBE_SECRET_KEY", "7d4b4fcf777de0db29dc96f5b9d3b45a0b76543b593674681c9bbf287c88b9c4")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

# Database Configuration
MONGODB_URL = os.environ.get("MONGODB_URL", "mongodb://localhost:27017")
DATABASE_NAME = "medscribe"

# Fallback JSON DB Configuration (for easy zero-dependency run)
FALLBACK_DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "db_fallback.json")

# Default Test Credentials (for development ease)
# In production, these should be managed in the database with secure registration
DEFAULT_USERS = {
    "dr_jones": {
        "username": "dr_jones",
        "name": "Dr. Indiana Jones",
        "role": "clinician",
        "password_hash": "$2b$12$6K.B.zU284xU3jHlDqHhVOBwOvx1/M.1dM/B679f2913.W6Bq6s16" # password: clinician123
    },
    "admin_alex": {
        "username": "admin_alex",
        "name": "Alex Mercer (Admin)",
        "role": "admin",
        "password_hash": "$2b$12$R9K3ZlH795aLym69MvxuKux1yNf1.Z81Q5M6wO8wZ9g2t9Y9u9x9u" # password: admin123
    }
}
