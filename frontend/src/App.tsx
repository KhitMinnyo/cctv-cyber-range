import { useEffect, useState } from 'react'
import { Activity, Aperture, Bell, ChevronDown, CircleHelp, Command, Cpu, Database, Eye, LayoutDashboard, Map, Network, Play, Radio, Search, Settings, ShieldAlert, ShieldCheck, Video, Wifi, Zap } from 'lucide-react'

type Camera = {
  id: string; name: string; manufacturer: string; model: string; firmware: string
  ip_address: string; mac_address: string; vlan: number; location: string
  profile: string; status: string; recording: boolean; motion: boolean; stream_url: string
}
type Overview = { total_cameras: number; online_cameras: number; offline_cameras: number; recording_cameras: number; network_mode: string; network_status: string; active_labs: number; security_findings: number }

const navigation = [
  { title: 'CONTROL', links: [{ label: 'Overview', icon: LayoutDashboard }, { label: 'Live cameras', icon: Video }, { label: 'Devices', icon: Cpu }] },
  { title: 'INFRASTRUCTURE', links: [{ label: 'Network map', icon: Network }, { label: 'Traffic monitor', icon: Activity }, { label: 'NVR', icon: Database }] },
  { title: 'TRAINING', links: [{ label: 'Pentesting labs', icon: Zap }, { label: 'Vulnerabilities', icon: ShieldAlert }, { label: 'Events', icon: Bell }] },
]

function App() {
  const [cameras, setCameras] = useState<Camera[]>([])
  const [overview, setOverview] = useState<Overview | null>(null)
  const [selected, setSelected] = useState<Camera | null>(null)
  const [view, setView] = useState('Overview')
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([fetch('/api/cameras'), fetch('/api/overview')])
      .then(async ([cameraResponse, overviewResponse]) => {
        if (!cameraResponse.ok || !overviewResponse.ok) throw new Error('API unavailable')
        setCameras(await cameraResponse.json())
        setOverview(await overviewResponse.json())
      })
      .catch(() => setError('Backend unavailable. Start the API to load the live range.'))
  }, [])

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><Aperture size={21} strokeWidth={1.8} /></div><div><strong>sentinel<span>.</span></strong><small>CYBER RANGE / 01</small></div></div>
      <div className="workspace"><div className="workspace-icon"><Command size={15} /></div><div><small>WORKSPACE</small><strong>Facility Alpha</strong></div><ChevronDown size={14} className="muted" /></div>
      <nav>{navigation.map(group => <section className="nav-group" key={group.title}><label>{group.title}</label>{group.links.map(link => <button key={link.label} className={`nav-link ${view === link.label ? 'active' : ''}`} onClick={() => setView(link.label)}><link.icon size={16} strokeWidth={1.8} /><span>{link.label}</span>{link.label === 'Vulnerabilities' && <i className="nav-count">09</i>}</button>)}</section>)}</nav>
      <div className="sidebar-bottom"><div className="help-row"><CircleHelp size={16} /> Documentation <span>↗</span></div><div className="user-card"><div className="avatar">KH</div><div><strong>Range operator</strong><small>Local administrator</small></div><Settings size={15} className="muted" /></div></div>
    </aside>

    <main className="main-area">
      <header className="topbar"><div className="crumb">Facility Alpha <span>/</span> <strong>{view}</strong></div><div className="top-actions"><div className="system-state"><span className="pulse-dot" /> RANGE ONLINE <b>·</b> COMPATIBILITY MODE</div><button className="icon-button" aria-label="Search"><Search size={17} /></button><button className="icon-button notification" aria-label="Notifications"><Bell size={17} /><i /></button><div className="top-avatar">KH</div></div></header>
      <div className="content">
        <div className="page-heading"><div><div className="eyebrow"><span>MONITORING / LIVE</span><i /> LOCAL ENVIRONMENT</div><h1>Good morning, operator<span>.</span></h1><p>Your range is active. Here’s the current facility overview.</p></div><button className="date-chip"><span className="live-tiny" /> LIVE VIEW <span className="date-divider" /> <span className="clock">{new Date().toLocaleDateString('en-US', { month: 'short', day: '2-digit', year: 'numeric' })}</span></button></div>
        {error && <div className="api-warning">{error}</div>}
        <section className="metrics-grid">
          <Metric title="CAMERAS ONLINE" value={overview?.online_cameras ?? '—'} unit={`/ ${overview?.total_cameras ?? '—'}`} icon={<Video size={17} />} note="Across 2 network segments" trend="+2.4%" />
          <Metric title="ACTIVE LAB SESSIONS" value={overview?.active_labs ?? '—'} unit="sessions" icon={<Activity size={17} />} note="No active exercises" trend="READY" />
          <Metric title="VULNERABLE PROFILES" value={overview?.security_findings ?? '—'} unit="devices" icon={<ShieldAlert size={17} />} note="Profile metadata only" trend="REVIEW" warning />
          <Metric title="RECORDING FLAGS" value={overview?.recording_cameras ?? '—'} unit="cameras" icon={<Database size={17} />} note="No NVR storage in Phase 1" trend="METADATA" />
        </section>

        <section className="section-head"><div><div className="section-kicker">FACILITY MONITORING</div><h2>Live camera feeds <span className="feed-count">{cameras.length.toString().padStart(2, '0')}</span></h2></div><div className="section-controls"><button className="filter-button"><span className="status-dot" /> All cameras <ChevronDown size={13} /></button><button className="view-button selected"><div className="grid-symbol" /></button><button className="view-button"><span className="list-symbol" /></button></div></section>
        <section className="camera-grid">{cameras.map((camera, index) => <button className="camera-card" key={camera.id} onClick={() => setSelected(camera)}>
          <div className="camera-video"><img src={camera.stream_url} alt={`${camera.id} live view from ${camera.location}`} loading={index > 5 ? 'lazy' : 'eager'} /><div className="video-shade" /><div className="camera-code"><span className="camera-live-dot" />{camera.id}</div><div className="camera-time">{camera.ip_address}</div><div className="video-bottom"><span><Radio size={12} /> LIVE</span><span>640×360 · 2 FPS</span></div><div className="expand-icon"><Eye size={15} /></div></div>
          <div className="camera-meta"><div className="camera-name"><strong>{camera.name}</strong><span className="online-label">ONLINE</span></div><div className="camera-location"><Map size={12} />{camera.location}</div><div className="camera-foot"><span><Wifi size={12} /> VLAN {camera.vlan}</span><span className={camera.motion ? 'motion-on' : ''}><Activity size={12} />{camera.motion ? 'MOTION' : 'NO MOTION'}</span><span>{camera.recording ? <><span className="recording-dot" /> REC</> : <><Play size={11} /> IDLE</>}</span></div></div>
        </button>)}</section>

        <section className="lower-grid"><div className="panel network-panel"><div className="panel-heading"><div><span className="section-kicker">INVENTORY METADATA</span><h3>Logical segments</h3></div><span className="tag neutral">NOT PROVISIONED</span></div><div className="network-diagram"><div className="network-node router"><div><Network size={16} /></div><strong>INVENTORY</strong><small>No virtual bridge</small></div><div className="net-line" /><div className="segment-list"><div className="segment-row"><span className="segment-marker mint" /><div><strong>CAMERA VLAN 10</strong><small>192.168.10.0/24 · metadata</small></div><b>{cameras.filter(camera => camera.vlan === 10).length.toString().padStart(2, '0')} DEVICES</b></div><div className="segment-row"><span className="segment-marker blue" /><div><strong>CAMERA VLAN 20</strong><small>192.168.20.0/24 · metadata</small></div><b>{cameras.filter(camera => camera.vlan === 20).length.toString().padStart(2, '0')} DEVICES</b></div><div className="segment-row disabled"><span className="segment-marker amber" /><div><strong>OPERATOR VLAN 30</strong><small>192.168.30.0/24</small></div><b>NOT PROVISIONED</b></div></div></div><div className="panel-note"><ShieldCheck size={14} /> Linux namespace emulation requires a supported Linux host.</div></div>
          <div className="panel events-panel"><div className="panel-heading"><div><span className="section-kicker">SYSTEM ACTIVITY</span><h3>Recent events</h3></div><button className="text-button">View all <span>↗</span></button></div><div className="event-list"><Event color="mint" icon={<Video size={14} />} title="Camera inventory seeded" sub="12 devices registered · Initial setup" time="NOW" /><Event color="blue" icon={<Wifi size={14} />} title="Segment topology loaded" sub="VLAN 10 · VLAN 20 · Compatibility" time="1M" /><Event color="amber" icon={<ShieldAlert size={14} />} title="Lab profile enabled" sub="Synthetic vulnerable profiles available" time="2M" /></div></div></section>
        <footer><span>© 2026 SENTINEL CYBER RANGE</span><span><span className="live-tiny" /> ALL SYSTEMS OPERATIONAL</span><span>BUILD 0.1.0 · PHASE 1</span></footer>
      </div>
    </main>
    {selected && <div className="modal-backdrop" onClick={() => setSelected(null)}><div className="camera-modal" onClick={event => event.stopPropagation()}><button className="modal-close" onClick={() => setSelected(null)}>×</button><img src={selected.stream_url} alt={`${selected.id} live stream`} /><div className="modal-details"><div><span className="section-kicker">DEVICE DETAILS</span><h2>{selected.name} <small>{selected.id}</small></h2></div><div className="detail-grid"><span>Address<strong>{selected.ip_address}</strong></span><span>Hardware address<strong>{selected.mac_address}</strong></span><span>Profile<strong>{selected.profile.toUpperCase()}</strong></span><span>Model / firmware<strong>{selected.model} · {selected.firmware}</strong></span><span>Location<strong>{selected.location}</strong></span><span>Segment<strong>VLAN {selected.vlan}</strong></span></div></div></div></div>}
  </div>
}

function Metric({ title, value, unit, icon, note, trend, warning = false }: { title: string; value: number | string; unit: string; icon: React.ReactNode; note: string; trend: string; warning?: boolean }) {
  return <div className="metric-card"><div className="metric-top"><span>{title}</span><div className={`metric-icon ${warning ? 'warning' : ''}`}>{icon}</div></div><div className="metric-value">{value}<small>{unit}</small></div><div className="metric-foot"><span>{note}</span><b className={warning ? 'warn-text' : ''}>{trend}</b></div></div>
}

function Event({ color, icon, title, sub, time }: { color: string; icon: React.ReactNode; title: string; sub: string; time: string }) {
  return <div className="event-row"><div className={`event-icon ${color}`}>{icon}</div><div className="event-copy"><strong>{title}</strong><small>{sub}</small></div><time>{time}</time></div>
}

export default App
