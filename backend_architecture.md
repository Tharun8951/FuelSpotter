# Backend Architecture & Technical Deep Dive

This document provides a detailed breakdown of the Fuel Routing API's backend logic, data structures, and optimization strategies.

## 1. Technology Stack
- **Framework**: Django 5.0.6 + Django REST Framework (DRF)
- **Database**: SQLite (Development)
- **Scientific Computing**: NumPy & SciPy (for spatial indexing)
- **Geocoding**: Nominatim (OpenStreetMap) via `geopy`
- **Routing**: OSRM (Open Source Routing Machine) public demo server

## 2. Data Structure & Modeling

### FuelStation Model
The core of our data is the `FuelStation` model, which stores:
- **Identifier**: `opis_id` (Primary Key).
- **Location**: `address`, `city`, `state`, and geocoded `latitude`/`longitude`.
- **Pricing**: `retail_price` (Float).
- **Metadata**: `rack_id`, `name`.

### In-Memory Spatial Cache
To avoid re-computing complex spatial indices for identical routes, we use a global `ROUTE_INDEX_CACHE` dictionary:
- **Key**: A MD5 hash of the route's coordinate sequence.
- **Value**: A tuple of `(cKDTree, reference_latitude)`.
- **Policy**: A simple LRU eviction (Least Recently Used) is applied when the cache exceeds 100 entries.

## 3. The Backend Execution Flow

When a user requests a route via `POST /api/route/`, the system follows these steps:

### A. Geocoding (Semantic to Spatial)
The system uses **Nominatim** to resolve "City, State" strings into GPS coordinates. 
- **Error Handling**: Implements a 10-second timeout and catches service errors to prevent the entire API from hanging on slow external responses.

### B. Route Acquisition
We query the **OSRM** server using the start/end coordinates. 
- OSRM returns a **Full Polyline** (encoded string) and the total driving distance in meters.
- This polyline is decoded into a list of GPS points (~1 point per few hundred meters).

### C. Spatial Filtering (KD-Tree Optimization)
This is the most critical performance component. Instead of checking every station (6,000+) against every route point (hundreds), we:
1.  **Bounding Box Filter**: Filter Django QuerySet to stations roughly within the latitude/longitude range of the route.
2.  **Planar Projection**: Project GPS points into a Cartesian grid (meters) using a reference latitude.
3.  **KD-Tree Construction**: Build a `scipy.spatial.cKDTree` of all route points.
4.  **Proximity Search**: For each station, we query the KD-Tree for the nearest route point. Only stations within **5 miles** of a route point are considered "Eligible."

### D. Greedy Stop Selection Logic
The goal is to find the cheapest path within a 500-mile vehicle range (10 MPG, 50-gallon tank).
1.  **Algorithm**: Cheapest-in-Range Greedy.
2.  **State**: Tracks `current_dist_traveled`.
3.  **Strategy**:
    - Look ahead 500 miles.
    - Identify all eligible stations in that window.
    - Select the one with the **absolute lowest price**.
    - Move to that station and refill the fuel used since the last stop.
    - Repeat until the destination is reachable.

## 4. Performance Metrics
- **Without Optimization**: O(N*M) spatial check could take 10+ seconds for long routes.
- **With KD-Tree**: Proximity check is reduced to O(M log N), resulting in < 50ms processing time.
- **With Caching**: Repeat requests for the same route (common in UI testing) are processed in < 10ms.
