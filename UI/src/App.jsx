import React, { useState, useEffect } from 'react';
import { MapContainer, TileLayer, Polyline, Marker, Popup, useMap } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import L from 'leaflet';
import { Fuel, MapPin, Navigation, DollarSign, Loader2 } from 'lucide-react';
import polyline from '@mapbox/polyline';

// Fix Leaflet marker icon issue
import markerIcon from 'leaflet/dist/images/marker-icon.png';
import markerIcon2x from 'leaflet/dist/images/marker-icon-2x.png';
import markerShadow from 'leaflet/dist/images/marker-shadow.png';

delete L.Icon.Default.prototype._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: markerIcon2x,
  iconUrl: markerIcon,
  shadowUrl: markerShadow,
});

const API_BASE = 'http://127.0.0.1:8000/api';

// Component to auto-center map
function MapBounds({ positions }) {
  const map = useMap();
  useEffect(() => {
    if (positions.length > 0) {
      const bounds = L.latLngBounds(positions);
      map.fitBounds(bounds, { padding: [50, 50] });
    }
  }, [positions, map]);
  return null;
}

function App() {
  const [start, setStart] = useState('Austin, TX');
  const [finish, setFinish] = useState('Chicago, IL');
  const [loading, setLoading] = useState(false);
  const [routeData, setRouteData] = useState(null);
  const [error, setError] = useState(null);

  const handleSearch = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setRouteData(null);

    try {
      const response = await fetch(`${API_BASE}/route/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ start, finish }),
      });

      if (!response.ok) {
        const errData = await response.json();
        throw new Error(errData.detail || 'Failed to fetch route');
      }

      const data = await response.json();
      
      // Decode polyline
      const decodedPoints = polyline.decode(data.route_geometry).map(p => [p[0], p[1]]);
      data.decoded_geometry = decodedPoints;
      
      setRouteData(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-container">
      <div className="sidebar">
        <div className="header">
          <h1><Fuel /> FuelSpotter</h1>
          <p style={{ color: 'var(--text-muted)', fontSize: '0.875rem' }}>Optimal Route & Fuel Stops</p>
        </div>

        <form onSubmit={handleSearch}>
          <div className="form-group">
            <label>Starting Location</label>
            <input 
              className="input-field" 
              value={start} 
              onChange={(e) => setStart(e.target.value)} 
              placeholder="e.g. Austin, TX"
              required
            />
          </div>
          <div className="form-group">
            <label>Destination</label>
            <input 
              className="input-field" 
              value={finish} 
              onChange={(e) => setFinish(e.target.value)} 
              placeholder="e.g. Chicago, IL"
              required
            />
          </div>
          <button className="btn" type="submit" disabled={loading}>
            {loading ? <Loader2 className="animate-spin" /> : <Navigation size={18} />}
            {loading ? 'Calculating...' : 'Find Optimal Route'}
          </button>
        </form>

        {error && (
          <div style={{ marginTop: '1rem', color: '#dc2626', fontSize: '0.875rem', background: '#fee2e2', padding: '0.75rem', borderRadius: '0.5rem' }}>
            {error}
          </div>
        )}

        {routeData && (
          <div className="results">
            <div className="summary-card">
              <div className="summary-stat">
                <span className="label">Total Cost</span>
                <span className="value">${routeData.total_fuel_cost?.toFixed(2)}</span>
              </div>
              <div className="summary-stat">
                <span className="label">Distance</span>
                <span className="value">{routeData.total_distance_miles?.toFixed(1)} miles</span>
              </div>
            </div>

            <h3 style={{ fontSize: '1rem', marginBottom: '1rem' }}>Recommended Gas Stops ({routeData.stops.length})</h3>
            {routeData.stops.map((stop, idx) => (
              <div key={idx} className="stop-item">
                <div className="stop-name">{stop.name}</div>
                <div className="stop-details">{stop.address}, {stop.city}, {stop.state}</div>
                <div className="stop-price">${stop.price?.toFixed(3)} / gal</div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="map-container">
        <MapContainer center={[39.8283, -98.5795]} zoom={4} style={{ height: '100%', width: '100%' }}>
          <TileLayer
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          />
          
          {routeData && (
            <>
              <Polyline positions={routeData.decoded_geometry} color="var(--primary)" weight={5} opacity={0.7} />
              {routeData.stops.map((stop, idx) => (
                <Marker key={idx} position={[stop.lat, stop.lon]}>
                  <Popup>
                    <strong>{stop.name}</strong><br />
                    Price: ${stop.price?.toFixed(3)}
                  </Popup>
                </Marker>
              ))}
              <MapBounds positions={routeData.decoded_geometry} />
            </>
          )}
        </MapContainer>
      </div>
    </div>
  );
}

export default App;
