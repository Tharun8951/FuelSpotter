# FuelSpotter - Backend & API Guide

So, this project is basically a tool to help you find the cheapest way to drive across the US. It takes two cities, figures out the route, and then tells you exactly where to stop for gas so you don't overpay.

## 1. How it works (The Architecture)

I built this with a **Django** backend and a **React** frontend. Here's the breakdown of how the brain of the app works:

### The Data
I started with a massive CSV of fuel prices across the country. 
- **The Model**: I created a `FuelStation` model in Django to store coordinates, prices, and addresses.
- **Loading**: I wrote a custom management command (`load_fuel_data`) that reads the CSV and populates the database. It uses a bundled city coordinate list to turn "City, State" into actual map points.

### The Logic Engine (The cool part)
When you ask for a route, three main things happen:
1.  **Geocoding**: We use **Nominatim** (OpenStreetMap) to turn your text (like "Austin, TX") into latitude and longitude.
2.  **Routing**: We hit the **OSRM** server to get the actual driving path (a long list of GPS points called a polyline).
3.  **The "Greedy" Optimizer**: 
    - Since checking ~5,000 gas stations against a ~2,000-mile route is slow, I used a **KD-Tree** (spatial indexing). It lets us find stations near the route in milliseconds.
    - We assume the truck has a **500-mile range** and gets **10 MPG**.
    - The algorithm look ahead, finds the cheapest station within the next 500 miles, goes there, "refills," and repeats until you reach the destination.

### Caching
I also added a simple in-memory cache. If you search for "Austin to Chicago" twice, the server remembers the route's spatial index so it doesn't have to rebuild the KD-Tree again.

---

## 2. Setup & How to use it

### Getting it started
1.  **Environment**: Create a virtual env and install everything:
    ```bash
    pip install -r requirements.txt
    ```
2.  **Database**: Run the migrations and load the gas data:
    ```bash
    python manage.py migrate
    python manage.py load_fuel_data
    ```
3.  **Run it**: 
    ```bash
    python manage.py runserver
    ```

### Using Postman/Other Apps
If you want to test the raw API without the React UI:
- **Endpoint**: `POST http://127.0.0.1:8000/api/route/`
- **Headers**: Set `Content-Type: application/json`
- **Body**: Use a JSON object like this:
    ```json
    {
      "start": "Austin, TX",
      "finish": "Chicago, IL"
    }
    ```

### Interpretation of Results
The API will spit back:
- `route_geometry`: A weird string (Encoded Polyline) the map uses to draw the line.
- `stops`: A list of the specific stations I picked.
- `total_fuel_cost`: What you'll spend if you follow the plan.

### Pro-Tip for Inputs
Always use the **"City, State"** format (e.g., `Miami, FL`). This helps the geocoder not get confused between cities with the same name.
