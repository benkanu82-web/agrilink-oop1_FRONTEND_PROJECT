"""Sample data (Sierra Leone) for tests and the in-memory demo.
Names, numbers and businesses are invented. The PostgreSQL version of the same
data is database/06_sample_data.sql.

Demo logins created when `auth` is given (CHANGE THEM for real use):
    agent    / Agent@2026      farmer  mariama / Farmer@2026      customer aberdeen / Buyer@2026
"""
from datetime import date, timedelta

from agrilink.models import (Buyer, Crop, Farmer, Listing, Planting, PriceAlert, WeatherAlert, YieldRecord)


def seed(service, auth=None) -> None:
    rice = service.crops.add(Crop("Rice", "Cereal", 120))
    cassava = service.crops.add(Crop("Cassava", "Root & tuber", 270))
    groundnut = service.crops.add(Crop("Groundnut", "Legume", 110))
    pepper = service.crops.add(Crop("Pepper", "Vegetable", 90))

    mariama = service.farmers.add(Farmer("Mariama Kamara", "+232 76 501 234", "Southern Province", "Bo", "Mende"))
    abdul = service.farmers.add(Farmer("Abdul Kargbo", "077 612 345", "North West Province", "Port Loko", "Temne"))
    fatmata = service.farmers.add(Farmer("Fatmata Sesay", "+232 88 234 567", "Eastern Province", "Kenema", "Mende"))
    mohamed = service.farmers.add(Farmer("Mohamed Bangura", "030 456 789", "Northern Province", "Bombali", "Temne"))
    aberdeen = service.buyers.add(Buyer("Aberdeen Fresh Foods", "+232 79 811 222", "Western Area", "Supermarket", "Freetown"))
    service.buyers.add(Buyer("Mama Kadi's Cookshop", "075 333 444", "Western Area", "Restaurant", "Freetown"))
    service.buyers.add(Buyer("Makeni Rice Traders", "+232 33 555 666", "Northern Province", "Trader", "Bombali"))

    service.listings.add(Listing(mariama.id, rice.id, 500, 22.00, date.today()))
    service.listings.add(Listing(abdul.id, cassava.id, 800, 8.00, date.today()))
    service.listings.add(Listing(fatmata.id, groundnut.id, 200, 35.00, date.today()))
    service.listings.add(Listing(mohamed.id, pepper.id, 100, 40.00, date.today()))

    service.yields.add(YieldRecord(mariama.id, rice.id, "2026A", 2.0, 3000, 240))
    service.yields.add(YieldRecord(abdul.id, cassava.id, "2026A", 1.5, 12000, 1800))

    today = date.today()                      # harvest planner: what is growing and when it is ready
    service.plantings.add(Planting(mariama.id, rice.id, today - timedelta(days=100), 1.5))      # ready in ~20 days
    service.plantings.add(Planting(abdul.id, cassava.id, today - timedelta(days=30), 2.0))
    service.plantings.add(Planting(mohamed.id, pepper.id, today - timedelta(days=95), 0.5))     # overdue

    service.alerts.add(WeatherAlert("Southern Province", "Heavy rain expected this week",
                                    "Harvest and dry your rice early."))
    service.alerts.add(PriceAlert("Western Area", "Rice", "NLe 22 per kg in Freetown markets"))

    if auth is not None:
        auth.register_agent("Sulaiman Conteh", "+232 78 100 200", "Western Area", "agent", "Agent@2026")
        auth.create_login("farmer", mariama.id, "mariama", "Farmer@2026")
        auth.create_login("farmer", abdul.id, "abdul", "Farmer@2026")
        auth.create_login("customer", aberdeen.id, "aberdeen", "Buyer@2026")
