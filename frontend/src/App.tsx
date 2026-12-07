import { useEffect, useRef, useState } from 'react'
import type Hls from 'hls.js'
import { Activity, Aperture, Bell, ChevronDown, CircleHelp, Command, Cpu, Database, Eye, LayoutDashboard, Map, Network, Play, Radio, Search, Settings, ShieldAlert, ShieldCheck, Video, Wifi, Zap } from 'lucide-react'

type Camera = {
  id: string; name: string; manufacturer: string; model: string; firmware: string
  ip_address: string; mac_address: string; vlan: number; location: string
  profile: string; status: string; recording: boolean; motion: boolean; stream_url: string
  rtsp_url: string | null; rtsp_username: string | null; rtsp_status: string; rtsp_requires_auth: boolean
  hls_url: string | null; stream_width: number | null; stream_height: number | null; stream_fps: number | null
  onvif_xaddr: string | null; onvif_status: string; stream_control_available: boolean
}
type Overview = { total_cameras: number; online_cameras: number; offline_cameras: number; unknown_cameras: number; recording_cameras: number; network_mode: string; network_status: string; rtsp_status: string; active_labs: number | null; vulnerable_profiles: number; security_findings: number | null }

const supportedViews = new Set(['Overview', 'Live cameras', 'Devices'])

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
  const [apiOnline, setApiOnline] = useState(false)
  const [query, setQuery] = useState('')
  const [cameraFilter, setCameraFilter] = useState('all')
  const [layout, setLayout] = useState<'grid' | 'list'>('grid')

  useEffect(() => {
    let mounted = true
    let timer: number | undefined
    const refresh = async () => {
      try {
        const [cameraResponse, overviewResponse] = await Promise.all([fetch('/api/cameras'), fetch('/api/overview')])
        if (!cameraResponse.ok || !overviewResponse.ok) throw new Error('API unavailable')
        const [nextCameras, nextOverview] = await Promise.all([cameraResponse.json(), overviewResponse.json()])
        if (mounted) {
          setCameras(nextCameras)
          setOverview(nextOverview)
          setApiOnline(true)
          setError('')
        }
      } catch {
        if (mounted) {
          setApiOnline(false)
          setError('Backend unavailable. Start the API to load the camera inventory.')
        }
      } finally {
        if (mounted) timer = window.setTimeout(refresh, 5000)
      }
    }
    void refresh()
    return () => {
      mounted = false
      window.clearTimeout(timer)
    }
  }, [])

  const normalizedQuery = query.trim().toLowerCase()
  const visibleCameras = cameras.filter(camera => {
    const matchesQuery = !normalizedQuery || [camera.id, camera.name, camera.ip_address, camera.mac_address, camera.location, camera.model].some(value => value.toLowerCase().includes(normalizedQuery))
    const matchesFilter = cameraFilter === 'all'
      || (cameraFilter === 'online' && camera.status === 'online')
      || (cameraFilter === 'offline' && camera.status !== 'online')
      || (cameraFilter === 'recording' && camera.recording)
      || (cameraFilter === 'motion' && camera.motion)
      || (cameraFilter === 'vlan-10' && camera.vlan === 10)
      || (cameraFilter === 'vlan-20' && camera.vlan === 20)
    return matchesQuery && matchesFilter
  })

  async function setCameraStream(cameraId: string, action: 'start' | 'stop') {
    const control = await fetch(`/api/cameras/${cameraId}/stream/${action}`, { method: 'POST' })
    if (!control.ok) throw new Error(`Stream ${action} request failed`)
    const [cameraResponse, overviewResponse] = await Promise.all([fetch('/api/cameras'), fetch('/api/overview')])
    if (!cameraResponse.ok || !overviewResponse.ok) throw new Error('Could not refresh camera status')
    const [nextCameras, nextOverview] = await Promise.all([cameraResponse.json(), overviewResponse.json()])
    setCameras(nextCameras)
    setOverview(nextOverview)
    setSelected(current => current ? nextCameras.find((camera: Camera) => camera.id === current.id) ?? current : null)
  }

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><Aperture size={21} strokeWidth={1.8} /></div><div><strong>sentinel<span>.</span></strong><small>CYBER RANGE / 01</small></div></div>
      <div className="workspace"><div className="workspace-icon"><Command size={15} /></div><div><small>WORKSPACE</small><strong>Facility Alpha</strong></div><ChevronDown size={14} className="muted" /></div>
      <nav>{navigation.map(group => <section className="nav-group" key={group.title}><label>{group.title}</label>{group.links.map(link => <button key={link.label} disabled={!supportedViews.has(link.label)} title={supportedViews.has(link.label) ? undefined : 'Not implemented in this phase'} className={`nav-link ${view === link.label ? 'active' : ''}`} onClick={() => supportedViews.has(link.label) && setView(link.label)}><link.icon size={16} strokeWidth={1.8} /><span>{link.label}</span>{!supportedViews.has(link.label) && <i className="nav-planned">SOON</i>}</button>)}</section>)}</nav>
      <div className="sidebar-bottom"><div className="help-row"><CircleHelp size={16} /> Documentation <span>↗</span></div><div className="user-card"><div className="avatar">KH</div><div><strong>Range operator</strong><small>Local administrator</small></div><Settings size={15} className="muted" /></div></div>
    </aside>

    <main className="main-area">
      <header className="topbar"><div className="crumb">Facility Alpha <span>/</span> <strong>{view}</strong></div><div className="top-actions"><div className="system-state"><span className={apiOnline ? 'pulse-dot' : 'offline-dot'} /> API {apiOnline ? 'CONNECTED' : 'OFFLINE'} <b>·</b> COMPATIBILITY MODE</div><label className="search-control"><Search size={15} /><input aria-label="Search cameras" value={query} onChange={event => setQuery(event.target.value)} placeholder="Search cameras" /></label></div></header>
      <div className="content">
        <div className="page-heading"><div><div className="eyebrow"><span>{view === 'Overview' ? 'MONITORING / SUMMARY' : view === 'Devices' ? 'INVENTORY / CAMERAS' : 'MONITORING / LIVE'}</span><i /> LOCAL ENVIRONMENT</div><h1>{view === 'Overview' ? <>Range overview<span>.</span></> : view === 'Devices' ? <>Camera inventory<span>.</span></> : <>Live cameras<span>.</span></>}</h1><p>{view === 'Overview' ? 'Current API-backed camera inventory and platform capabilities.' : `${visibleCameras.length} of ${cameras.length} cameras match the current search and filters.`}</p></div><div className="date-chip"><span className={apiOnline ? 'live-tiny' : 'offline-dot'} /> {apiOnline ? 'API RESPONDING' : 'API UNAVAILABLE'}</div></div>
        {error && <div className="api-warning">{error}</div>}
        {view === 'Overview' && <section className="metrics-grid">
          <Metric title="CAMERAS ONLINE" value={overview?.online_cameras ?? '—'} unit={`/ ${overview?.total_cameras ?? '—'}`} icon={<Video size={17} />} note={`${overview?.offline_cameras ?? '—'} offline · ${overview?.unknown_cameras ?? '—'} unknown`} trend={apiOnline ? 'CURRENT' : 'OFFLINE'} />
          <Metric title="ACTIVE LAB SESSIONS" value={overview?.active_labs ?? '—'} unit="sessions" icon={<Activity size={17} />} note="Lab engine not implemented" trend="NOT BUILT" />
          <Metric title="VULNERABLE PROFILES" value={overview?.vulnerable_profiles ?? '—'} unit="devices" icon={<ShieldAlert size={17} />} note="Profile metadata only" trend="REVIEW" warning />
          <Metric title="RECORDING FLAGS" value={overview?.recording_cameras ?? '—'} unit="cameras" icon={<Database size={17} />} note="No NVR storage in Phase 1" trend="METADATA" />
        </section>}

        <section className="section-head"><div><div className="section-kicker">{view === 'Devices' ? 'DEVICE MANAGEMENT' : 'FACILITY MONITORING'}</div><h2>{view === 'Devices' ? 'Camera devices' : 'Live camera feeds'} <span className="feed-count">{visibleCameras.length.toString().padStart(2, '0')}</span></h2></div><div className="section-controls"><select className="filter-button" aria-label="Filter cameras" value={cameraFilter} onChange={event => setCameraFilter(event.target.value)}><option value="all">All cameras</option><option value="online">Online</option><option value="offline">Offline</option><option value="recording">Recording</option><option value="motion">Motion</option><option value="vlan-10">VLAN 10</option><option value="vlan-20">VLAN 20</option></select><button className={`view-button ${layout === 'grid' ? 'selected' : ''}`} aria-label="Grid view" aria-pressed={layout === 'grid'} onClick={() => setLayout('grid')}><div className="grid-symbol" /></button><button className={`view-button ${layout === 'list' ? 'selected' : ''}`} aria-label="List view" aria-pressed={layout === 'list'} onClick={() => setLayout('list')}><span className="list-symbol" /></button></div></section>
        {visibleCameras.length ? <section className={`camera-grid ${layout === 'list' ? 'list-layout' : ''}`}>{visibleCameras.map((camera, index) => <button className="camera-card" key={camera.id} onClick={() => setSelected(camera)} aria-label={`Open ${camera.id} details`}>
          <div className="camera-video"><CameraFeed camera={camera} eager={index < 6} /><div className="video-shade" /><div className="camera-code"><span className={`camera-live-dot ${camera.status !== 'online' ? 'inactive' : ''}`} />{camera.id}</div><div className="camera-time">{camera.ip_address}</div><div className="video-bottom"><span>{camera.rtsp_status === 'online' && camera.hls_url ? <><Radio size={12} /> RTSP LIVE</> : camera.rtsp_status === 'online' ? 'HLS UNAVAILABLE' : camera.status === 'online' ? 'SYNTHETIC' : 'OFFLINE'}</span><span>{camera.stream_width && camera.stream_height ? `${camera.stream_width}×${camera.stream_height} · ${camera.stream_fps} FPS` : '640×360 · 2 FPS'}</span></div><div className="expand-icon"><Eye size={15} /></div></div>
          <div className="camera-meta"><div className="camera-name"><strong>{camera.name}</strong><div className="camera-indicators"><span className={`rtsp-label ${camera.rtsp_status === 'online' ? 'rtsp-ready' : ''}`}>RTSP {camera.rtsp_status === 'not_configured' ? 'N/A' : camera.rtsp_status.toUpperCase()}</span><span className={`online-label ${camera.status !== 'online' ? 'offline-label' : ''}`}>{camera.status.toUpperCase()}</span></div></div><div className="camera-location"><Map size={12} />{camera.location}</div><div className="camera-foot"><span><Wifi size={12} /> VLAN {camera.vlan}</span><span className={camera.motion ? 'motion-on' : ''}><Activity size={12} />{camera.motion ? 'MOTION' : 'NO MOTION'}</span><span>{camera.recording ? <><span className="recording-dot" /> REC</> : <><Play size={11} /> IDLE</>}</span></div></div>
        </button>)}</section> : <div className="empty-state">No cameras match this search and filter.</div>}

        {view === 'Overview' && <section className="lower-grid"><div className="panel network-panel"><div className="panel-heading"><div><span className="section-kicker">INVENTORY METADATA</span><h3>Logical segments</h3></div><span className="tag neutral">NOT PROVISIONED</span></div><div className="network-diagram"><div className="network-node router"><div><Network size={16} /></div><strong>INVENTORY</strong><small>No virtual bridge</small></div><div className="net-line" /><div className="segment-list"><div className="segment-row"><span className="segment-marker mint" /><div><strong>CAMERA VLAN 10</strong><small>192.168.10.0/24 · metadata</small></div><b>{cameras.filter(camera => camera.vlan === 10).length.toString().padStart(2, '0')} DEVICES</b></div><div className="segment-row"><span className="segment-marker blue" /><div><strong>CAMERA VLAN 20</strong><small>192.168.20.0/24 · metadata</small></div><b>{cameras.filter(camera => camera.vlan === 20).length.toString().padStart(2, '0')} DEVICES</b></div><div className="segment-row disabled"><span className="segment-marker amber" /><div><strong>OPERATOR VLAN 30</strong><small>192.168.30.0/24</small></div><b>NOT PROVISIONED</b></div></div></div><div className="panel-note"><ShieldCheck size={14} /> Inventory values are not configured network interfaces.</div></div>
          <div className="panel events-panel"><div className="panel-heading"><div><span className="section-kicker">IMPLEMENTATION STATUS</span><h3>Platform capabilities</h3></div></div><div className="event-list"><Event color={apiOnline ? 'mint' : 'amber'} icon={<Activity size={14} />} title={apiOnline ? 'Inventory API responding' : 'Inventory API unavailable'} sub="Polled from the backend every 5 seconds" time={apiOnline ? 'LIVE' : 'DOWN'} /><Event color="blue" icon={<Video size={14} />} title="Synthetic MJPEG source" sub="Generated frame feed; not RTSP or camera footage" time="READY" /><Event color="amber" icon={<Network size={14} />} title="Layer 2/3 emulation" sub="Not implemented; IP/MAC/VLAN are metadata" time="PLANNED" /></div></div></section>}
        <footer><span>© 2026 SENTINEL CYBER RANGE</span><span><span className={apiOnline ? 'live-tiny' : 'offline-dot'} /> {apiOnline ? 'INVENTORY API RESPONDING' : 'INVENTORY API UNAVAILABLE'}</span><span>BUILD 0.1.0 · PHASE 1</span></footer>
      </div>
    </main>
    {selected && <CameraDetails camera={selected} onClose={() => setSelected(null)} onStreamAction={setCameraStream} />}
  </div>
}

function CameraDetails({ camera, onClose, onStreamAction }: { camera: Camera; onClose: () => void; onStreamAction: (cameraId: string, action: 'start' | 'stop') => Promise<void> }) {
  const [working, setWorking] = useState(false)
  const [actionError, setActionError] = useState('')
  const action = camera.rtsp_status === 'online' ? 'stop' : 'start'
  const canControlStream = camera.rtsp_url !== null && camera.stream_control_available && ['online', 'offline'].includes(camera.rtsp_status)
  const handleStreamAction = async () => {
    setWorking(true)
    setActionError('')
    try {
      await onStreamAction(camera.id, action)
    } catch (error) {
      setActionError(error instanceof Error ? error.message : 'Stream control failed')
    } finally {
      setWorking(false)
    }
  }

  return <div className="modal-backdrop" onClick={onClose}><div className="camera-modal" role="dialog" aria-modal="true" aria-labelledby="camera-dialog-title" onClick={event => event.stopPropagation()}><button className="modal-close" aria-label="Close camera details" onClick={onClose}>×</button><div className="modal-feed"><CameraFeed camera={camera} eager /></div><div className="modal-details"><div><span className="section-kicker">DEVICE DETAILS</span><h2 id="camera-dialog-title">{camera.name} <small>{camera.id}</small></h2><button className="stream-control" disabled={!canControlStream || working} onClick={handleStreamAction}>{working ? 'Updating stream…' : `${action === 'stop' ? 'Stop' : 'Start'} RTSP stream`}</button>{actionError && <p role="alert" className="stream-control-error">{actionError}</p>}</div><div className="detail-grid"><span>Address<strong>{camera.ip_address}</strong></span><span>Hardware address<strong>{camera.mac_address}</strong></span><span>Profile<strong>{camera.profile.toUpperCase()}</strong></span><span>Model / firmware<strong>{camera.model} · {camera.firmware}</strong></span><span>Location<strong>{camera.location}</strong></span><span>Segment<strong>VLAN {camera.vlan}</strong></span><span>RTSP status<strong>{camera.rtsp_status.toUpperCase()}</strong></span><span>RTSP endpoint<strong>{camera.rtsp_url ?? 'Not configured'}</strong></span><span>Stream access<strong>{camera.rtsp_requires_auth ? `${camera.rtsp_username} credentials required` : 'Anonymous vulnerable-profile stream'}</strong></span><span>ONVIF status<strong>{camera.onvif_status.toUpperCase()}</strong></span><span>ONVIF endpoint<strong>{camera.onvif_xaddr ?? 'Not configured'}</strong></span></div></div></div></div>
}

function CameraFeed({ camera, eager = false }: { camera: Camera; eager?: boolean }) {
  const video = useRef<HTMLVideoElement>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    setFailed(false)
    if (camera.status !== 'online' || camera.rtsp_status !== 'online' || !camera.hls_url) return
    const element = video.current
    if (!element) return
    let cancelled = false
    let player: Hls | undefined
    void import('hls.js/light').then(({ default: Hls }) => {
      if (cancelled) return
      if (!Hls.isSupported()) {
        if (element.canPlayType('application/vnd.apple.mpegurl')) {
          element.src = camera.hls_url!
          return
        }
        setFailed(true)
        return
      }
      const instance = new Hls()
      player = instance
      instance.loadSource(camera.hls_url!)
      instance.attachMedia(element)
      instance.on(Hls.Events.ERROR, (_event, data) => {
        if (data.fatal) setFailed(true)
      })
    }).catch(() => { if (!cancelled) setFailed(true) })
    return () => {
      cancelled = true
      player?.destroy()
      element.removeAttribute('src')
    }
  }, [camera.id, camera.status, camera.rtsp_status, camera.hls_url])

  if (camera.status === 'offline') return <div className="camera-offline">CAMERA OFFLINE</div>
  if (camera.status === 'unknown') return <div className="camera-offline">CAMERA STATUS UNKNOWN</div>
  if (camera.rtsp_status === 'online' && camera.hls_url && !failed) return <video ref={video} className="camera-player" autoPlay muted playsInline aria-label={`${camera.id} RTSP-derived live video`} />
  if (camera.rtsp_status === 'online' && camera.hls_url && failed) return <div className="camera-offline">STREAM PLAYBACK ERROR</div>
  if (camera.rtsp_status === 'offline' || camera.rtsp_status === 'unknown') return <div className="camera-offline">RTSP {camera.rtsp_status.toUpperCase()}</div>
  return <img src={camera.stream_url} alt={`${camera.id} synthetic compatibility feed`} loading={eager ? 'eager' : 'lazy'} />
}

function Metric({ title, value, unit, icon, note, trend, warning = false }: { title: string; value: number | string; unit: string; icon: React.ReactNode; note: string; trend: string; warning?: boolean }) {
  return <div className="metric-card"><div className="metric-top"><span>{title}</span><div className={`metric-icon ${warning ? 'warning' : ''}`}>{icon}</div></div><div className="metric-value">{value}<small>{unit}</small></div><div className="metric-foot"><span>{note}</span><b className={warning ? 'warn-text' : ''}>{trend}</b></div></div>
}

function Event({ color, icon, title, sub, time }: { color: string; icon: React.ReactNode; title: string; sub: string; time: string }) {
  return <div className="event-row"><div className={`event-icon ${color}`}>{icon}</div><div className="event-copy"><strong>{title}</strong><small>{sub}</small></div><time>{time}</time></div>
}

export default App
