import "./style.css";

function App() {
  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-icon">TV</span>
          <div>
            <h1>TrackVision AI</h1>
            <p>Intelligent Multi-Camera Tracking</p>
          </div>
        </div>
        <div className="system-status">
          <span className="status-dot"></span>
          SYSTEM ONLINE
        </div>
      </header>

      <main className="dashboard">
        <section className="welcome">
          <div>
            <p className="eyebrow">SURVEILLANCE OVERVIEW</p>
            <h2>Live Monitoring Dashboard</h2>
            <p>Monitor camera feeds and track movement across connected locations.</p>
          </div>
          <span className="live-label">? LIVE MONITORING</span>
        </section>

        <section className="stats">
          <div className="stat-card">
            <span>Connected Cameras</span>
            <strong>04</strong>
            <small>Configured cameras</small>
          </div>
          <div className="stat-card">
            <span>Active Tracks</span>
            <strong>00</strong>
            <small>People currently detected</small>
          </div>
          <div className="stat-card">
            <span>Camera Switches</span>
            <strong>00</strong>
            <small>Confirmed transitions</small>
          </div>
        </section>

        <section className="section-heading">
          <div>
            <h3>Camera Network</h3>
            <p>Live camera feed preview</p>
          </div>
          <span className="camera-count">4 CAMERAS</span>
        </section>

        <section className="camera-grid">
          {["CAM_01", "CAM_02", "CAM_03", "CAM_04"].map((camera) => (
            <div className="camera-card" key={camera}>
              <div className="camera-preview">
                <span className="preview-icon">?</span>
                <span>Awaiting video stream</span>
                <span className="offline-label">NO SIGNAL</span>
              </div>
              <div className="camera-info">
                <div>
                  <strong>{camera}</strong>
                  <small>Camera feed</small>
                </div>
                <span className="offline-dot">Offline</span>
              </div>
            </div>
          ))}
        </section>

        <section className="events-panel">
          <div className="section-heading">
            <div>
              <h3>Recent Tracking Events</h3>
              <p>Cross-camera movement activity</p>
            </div>
          </div>
          <div className="empty-events">
            No tracking events yet. Events will appear when the AI engine is connected.
          </div>
        </section>
      </main>
    </div>
  );
}

export default App;
