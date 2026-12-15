from datetime import date, timedelta
from django.core.management.base import BaseCommand
from portal.db import get_db


class Command(BaseCommand):
    help = "Seed initial sample collections for AgriLoop in MongoDB"

    def handle(self, *args, **options):
        db = get_db()
        today = date.today().isoformat()
        next_week = (date.today() + timedelta(days=7)).isoformat()

        if db["equipment_listings"].count_documents({}) == 0:
            db["equipment_listings"].insert_many([
                {
                    "title": "45 HP Utility Tractor",
                    "equipment_type": "tractor",
                    "rental_price_per_day": 1200,
                    "location": "Parner, Maharashtra",
                    "available_from": today,
                    "available_to": next_week,
                    "status": "available",
                },
                {
                    "title": "Battery & Engine Knapsack Sprayer",
                    "equipment_type": "sprayer",
                    "rental_price_per_day": 250,
                    "location": "Supa, Maharashtra",
                    "available_from": today,
                    "available_to": next_week,
                    "status": "available",
                },
            ])

        if db["material_listings"].count_documents({}) == 0:
            db["material_listings"].insert_many([
                {
                    "title": "Dried Sugarcane Trash & Leaves",
                    "material_type": "crop_residue",
                    "quantity_kg": 800,
                    "condition": "dry_baled",
                    "intended_use": "mulching_or_composting",
                    "collection_location": "Parner, Maharashtra",
                    "status": "open",
                },
                {
                    "title": "Wheat Straw Bundles",
                    "material_type": "straw",
                    "quantity_kg": 500,
                    "condition": "clean_dry",
                    "intended_use": "fodder_or_bedding",
                    "collection_location": "Alkuti, Maharashtra",
                    "status": "open",
                },
            ])

        if db["requests"].count_documents({}) == 0:
            db["requests"].insert_one({
                "request_type": "equipment_booking",
                "item_title": "45 HP Utility Tractor",
                "requester_name": "Sample Farmer Account",
                "status": "submitted",
                "quantity_or_days": 2,
                "notes": "Short-term field preparation request",
            })

        self.stdout.write(self.style.SUCCESS("Seeded agriloop_db collections successfully."))