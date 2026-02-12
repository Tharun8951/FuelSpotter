import csv
import os
import pandas as pd
from django.core.management.base import BaseCommand
from api.models import FuelStation

class Command(BaseCommand):
    help = 'Loads fuel prices data and geocodes stations using US Cities database'

    def handle(self, *args, **kwargs):
        # Calculate paths relative to this file's location.
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
        fuel_csv_path = os.path.join(base_dir, 'fuel-prices-for-be-assessment.csv')
        cities_csv_path = os.path.join(base_dir, 'us_cities.csv')

        self.stdout.write(f"Loading cities from {cities_csv_path}...")
        
        # Cache cities for fast lookup (City, State) -> (Lat, Lon)
        city_coords = {}
        try:
            cities_df = pd.read_csv(cities_csv_path)
            for _, row in cities_df.iterrows():
                city = str(row['CITY']).strip().upper()
                state = str(row['STATE_CODE']).strip().upper()
                lat = row['LATITUDE']
                lon = row['LONGITUDE']
                city_coords[(city, state)] = (lat, lon)
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Error loading cities CSV: {e}"))
            return

        self.stdout.write(f"Loaded {len(city_coords)} cities.")

        self.stdout.write(f"Loading fuel stations from {fuel_csv_path}...")
        
        stations_to_create = []
        missing_coords_count = 0
        
        try:
            fuel_df = pd.read_csv(fuel_csv_path)
            # Deduplicate by OPIS ID to prevent unique constraint crashes.
            fuel_df.drop_duplicates(subset=['OPIS Truckstop ID'], inplace=True)
            
            FuelStation.objects.all().delete()
            
            for _, row in fuel_df.iterrows():
                city = str(row['City']).strip().upper()
                state = str(row['State']).strip().upper()
                
                lat, lon = city_coords.get((city, state), (None, None))
                
                if lat is None:
                    missing_coords_count += 1
                    continue

                station = FuelStation(
                    opis_id=row['OPIS Truckstop ID'],
                    name=row['Truckstop Name'],
                    address=row['Address'],
                    city=row['City'], 
                    state=row['State'],
                    rack_id=row['Rack ID'],
                    retail_price=row['Retail Price'],
                    latitude=lat,
                    longitude=lon
                )
                stations_to_create.append(station)
                
            FuelStation.objects.bulk_create(stations_to_create)
            self.stdout.write(self.style.SUCCESS(f"Successfully loaded {len(stations_to_create)} stations."))
            self.stdout.write(self.style.WARNING(f"Skipped {missing_coords_count} stations due to missing coordinates."))
            
        except Exception as e:
             self.stdout.write(self.style.ERROR(f"Error loading fuel CSV: {e}"))
