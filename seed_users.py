"""
Seed Script for AquaServe
Creates initial users safely without duplication.
Run with: python seed_users.py
"""

from app import create_app
from app.models.user import User
from flask import current_app

# ---------- CONFIGURABLE DEFAULT PASSWORD ----------
DEFAULT_PASSWORD = "ChangeMe123!"

def seed_users():
    app = create_app()

    with app.app_context():
        print("Starting database seeding...")

        users_to_create = [
            {
                "email": "superadmin@aquaserve.org",
                "first_name": "Super",
                "last_name": "Admin",
                "role": "super_admin",
                "organization": "AquaServe HQ",
                "phone": "+10000000001"
            },
            {
                "email": "admin@aquaserve.org",
                "first_name": "System",
                "last_name": "Admin",
                "role": "admin",
                "organization": "AquaServe Operations",
                "phone": "+10000000002"
            },
            {
                "email": "pm@aquaserve.org",
                "first_name": "Project",
                "last_name": "Manager",
                "role": "project_manager",
                "organization": "AquaServe Projects",
                "phone": "+10000000003"
            },
            {
                "email": "partner1@aquaserve.org",
                "first_name": "Partner",
                "last_name": "One",
                "role": "partner",
                "organization": "Partner Organization A",
                "phone": "+10000000004"
            },
            {
                "email": "partner2@aquaserve.org",
                "first_name": "Partner",
                "last_name": "Two",
                "role": "partner",
                "organization": "Partner Organization B",
                "phone": "+10000000005"
            }
        ]

        for user_data in users_to_create:
            existing = User.get_by_email(user_data["email"])

            if existing:
                print(f"[SKIPPED] {user_data['email']} already exists.")
                continue

            try:
                user = User.create(
                    email=user_data["email"],
                    password=DEFAULT_PASSWORD,
                    first_name=user_data["first_name"],
                    last_name=user_data["last_name"],
                    role=user_data["role"],
                    organization=user_data["organization"],
                    phone=user_data["phone"]
                )

                print(f"[CREATED] {user.email} ({user.role})")

            except Exception as e:
                print(f"[ERROR] {user_data['email']} -> {str(e)}")

        print("Seeding complete.")


if __name__ == "__main__":
    seed_users()