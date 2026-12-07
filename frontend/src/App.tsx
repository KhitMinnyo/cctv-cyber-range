import { useEffect, useRef, useState } from 'react'
import type Hls from 'hls.js'
import { Activity, Aperture, Bell, CalendarDays, ChevronDown, CircleHelp, Command, Cpu, Database, Eye, HardDrive, LayoutDashboard, Map, Network, Play, Radio, Search, Settings, ShieldAlert, ShieldCheck, Video, Wifi, Zap } from 'lucide-react'

type Camera = {
  id: string; name: string; manufacturer: string; model: string; firmware: string
  ip_address: string; mac_address: string; vlan: number; location: string
  profile: string; status: string; recording: boolean; recording_state?: string; motion: boolean; stream_url: string
  rtsp_url: string | null; rtsp_username: string | null; rtsp_status: string; rtsp_requires_auth: boolean
  hls_url: string | null; stream_width: number | null; stream_height: number | null; stream_fps: number | null
  onvif_xaddr: string | null; onvif_status: string; stream_control_available: boolean
}
type Overview = { total_cameras: number; online_cameras: number; offline_cameras: number; unknown_cameras: number; recording_cameras: number; network_mode: string; network_status: string; rtsp_status: string; active_labs: number | null; vulnerable_profiles: number; security_findings: number | null }
type RecordingPolicy = { mode: string; schedule_start: string; schedule_end: string; schedule_days: number[]; schedule_timezone: string; motion_threshold: number; motion_clip_seconds: number; retention_days: number }
type NvrCamera = { camera_id: string; state: string; policy: RecordingPolicy; active_recording_id: string | null }
type NvrStatus = { service: string; recording_cameras: number; camera_count: number; cameras: NvrCamera[]; storage: { used_bytes: number; quota_bytes: number; quota_percent: number; filesystem_free_bytes: number; filesystem_total_bytes: number; health: string } }
type Recording = { id: string; camera_id: string; started_at: string; ended_at: string | null; file_location: string; file_size_bytes: number; status: string; source: string; retention_until: string | null }

const supportedViews = new Set(['Overview', 'Live cameras', 'Devices', 'NVR'])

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
  const [nvr, setNvr] = useState<NvrStatus | null>(null)
  const [nvrError, setNvrError] = useState('')
  const [selectedNvrCamera, setSelectedNvrCamera] = useState('')
  const [policyDraft, setPolicyDraft] = useState<RecordingPolicy | null>(null)
  const [policySaving, setPolicySaving] = useState(false)
  const [policyMessage, setPolicyMessage] = useState('')
  const [recordings, setRecordings] = useState<Recording[]>([])
  const [recordingError, setRecordingError] = useState('')
  const [recordingCameraFilter, setRecordingCameraFilter] = useState('all')
  const [recordingStart, setRecordingStart] = useState('')
  const [recordingEnd, setRecordingEnd] = useState('')
  const [selectedRecording, setSelectedRecording] = useState<Recording | null>(null)
  const [snapshotCamera, setSnapshotCamera] = useState('')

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

  useEffect(() => {
    if (view !== 'NVR') return
    let mounted = true
    let timer: number | undefined
    const refresh = async () => {
      try {
        const response = await fetch('/api/nvr/status')
        if (!response.ok) throw new Error('NVR status unavailable')
        const status: NvrStatus = await response.json()
        if (mounted) {
          setNvr(status)
          setNvrError('')
          setSelectedNvrCamera(current => current && status.cameras.some(camera => camera.camera_id === current) ? current : status.cameras[0]?.camera_id ?? '')
        }
      } catch {
        if (mounted) setNvrError('NVR status is unavailable. Check the recording service and try again.')
      } finally {
        if (mounted) timer = window.setTimeout(refresh, 5000)
      }
    }
    void refresh()
    return () => { mounted = false; window.clearTimeout(timer) }
  }, [view])

  useEffect(() => {
    if (view !== 'NVR') return
    let mounted = true
    let timer: number | undefined
    const refresh = async () => {
      try {
        const params = new URLSearchParams({ limit: '100' })
        if (recordingCameraFilter !== 'all') params.set('camera_id', recordingCameraFilter)
        if (recordingStart) params.set('start', new Date(recordingStart).toISOString())
        if (recordingEnd) params.set('end', new Date(recordingEnd).toISOString())
        const response = await fetch(`/api/nvr/recordings?${params.toString()}`)
        if (!response.ok) throw new Error('Recording search failed')
        const data = await response.json() as Recording[]
        if (mounted) { setRecordings(data); setRecordingError('') }
      } catch {
        if (mounted) setRecordingError('Could not load recordings for this filter.')
      } finally {
        if (mounted) timer = window.setTimeout(refresh, 5000)
      }
    }
    void refresh()
    return () => { mounted = false; window.clearTimeout(timer) }
  }, [view, recordingCameraFilter, recordingStart, recordingEnd])

  useEffect(() => {
    const camera = nvr?.cameras.find(item => item.camera_id === selectedNvrCamera)
    if (camera && !policyDraft) setPolicyDraft(camera.policy)
  }, [selectedNvrCamera, nvr?.cameras, policyDraft])

  const normalizedQuery = query.trim().toLowerCase()
  const visibleCameras = cameras.filter(camera => {
    const matchesQuery = !normalizedQuery || [camera.id, camera.name, camera.ip_address, camera.mac_address, camera.location, camera.model].some(value => value.toLowerCase().includes(normalizedQuery))
    const matchesFilter = cameraFilter === 'all'
      || (cameraFilter === 'online' && camera.status === 'online')
      || (cameraFilter === 'offline' && camera.status !== 'online')
      || (cameraFilter === 'recording' && camera.recording_state === 'recording')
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

  async function saveNvrPolicy() {
    if (!policyDraft || !selectedNvrCamera) return
    setPolicySaving(true)
    setPolicyMessage('')
    try {
      const response = await fetch(`/api/nvr/cameras/${encodeURIComponent(selectedNvrCamera)}/policy`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(policyDraft) })
      if (!response.ok) throw new Error('Policy update failed')
      setPolicyMessage('Recording policy saved.')
      const statusResponse = await fetch('/api/nvr/status')
      if (statusResponse.ok) setNvr(await statusResponse.json())
    } catch {
      setPolicyMessage('Policy could not be saved. Please retry.')
    } finally {
      setPolicySaving(false)
    }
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
       <div className="content">{view === 'NVR' ? <NvrPage nvr={nvr} cameras={cameras} error={nvrError} selectedCamera={selectedNvrCamera} onSelectCamera={cameraId => { setSelectedNvrCamera(cameraId); setPolicyDraft(nvr?.cameras.find(camera => camera.camera_id === cameraId)?.policy ?? null); setPolicyMessage('') }} policy={policyDraft} onPolicyChange={setPolicyDraft} onSavePolicy={saveNvrPolicy} saving={policySaving} policyMessage={policyMessage} recordings={recordings} recordingError={recordingError} cameraFilter={recordingCameraFilter} onCameraFilter={setRecordingCameraFilter} start={recordingStart} onStart={setRecordingStart} end={recordingEnd} onEnd={setRecordingEnd} selectedRecording={selectedRecording} onSelectRecording={setSelectedRecording} snapshotCamera={snapshotCamera} onSnapshotCamera={setSnapshotCamera} /> : <>
        <div className="page-heading"><div><div className="eyebrow"><span>{view === 'Overview' ? 'MONITORING / SUMMARY' : view === 'Devices' ? 'INVENTORY / CAMERAS' : 'MONITORING / LIVE'}</span><i /> LOCAL ENVIRONMENT</div><h1>{view === 'Overview' ? <>Range overview<span>.</span></> : view === 'Devices' ? <>Camera inventory<span>.</span></> : <>Live cameras<span>.</span></>}</h1><p>{view === 'Overview' ? 'Current API-backed camera inventory and platform capabilities.' : `${visibleCameras.length} of ${cameras.length} cameras match the current search and filters.`}</p></div><div className="date-chip"><span className={apiOnline ? 'live-tiny' : 'offline-dot'} /> {apiOnline ? 'API RESPONDING' : 'API UNAVAILABLE'}</div></div>
        {error && <div className="api-warning">{error}</div>}
        {view === 'Overview' && <section className="metrics-grid">
          <Metric title="CAMERAS ONLINE" value={overview?.online_cameras ?? '—'} unit={`/ ${overview?.total_cameras ?? '—'}`} icon={<Video size={17} />} note={`${overview?.offline_cameras ?? '—'} offline · ${overview?.unknown_cameras ?? '—'} unknown`} trend={apiOnline ? 'CURRENT' : 'OFFLINE'} />
          <Metric title="ACTIVE LAB SESSIONS" value={overview?.active_labs ?? '—'} unit="sessions" icon={<Activity size={17} />} note="Lab engine not implemented" trend="NOT BUILT" />
          <Metric title="VULNERABLE PROFILES" value={overview?.vulnerable_profiles ?? '—'} unit="devices" icon={<ShieldAlert size={17} />} note="Profile metadata only" trend="REVIEW" warning />
           <Metric title="ACTIVE RECORDINGS" value={cameras.filter(camera => camera.recording_state === 'recording').length} unit="cameras" icon={<Database size={17} />} note="From live camera recording state" trend="NVR STATE" />
        </section>}

        <section className="section-head"><div><div className="section-kicker">{view === 'Devices' ? 'DEVICE MANAGEMENT' : 'FACILITY MONITORING'}</div><h2>{view === 'Devices' ? 'Camera devices' : 'Live camera feeds'} <span className="feed-count">{visibleCameras.length.toString().padStart(2, '0')}</span></h2></div><div className="section-controls"><select className="filter-button" aria-label="Filter cameras" value={cameraFilter} onChange={event => setCameraFilter(event.target.value)}><option value="all">All cameras</option><option value="online">Online</option><option value="offline">Offline</option><option value="recording">Recording</option><option value="motion">Motion</option><option value="vlan-10">VLAN 10</option><option value="vlan-20">VLAN 20</option></select><button className={`view-button ${layout === 'grid' ? 'selected' : ''}`} aria-label="Grid view" aria-pressed={layout === 'grid'} onClick={() => setLayout('grid')}><div className="grid-symbol" /></button><button className={`view-button ${layout === 'list' ? 'selected' : ''}`} aria-label="List view" aria-pressed={layout === 'list'} onClick={() => setLayout('list')}><span className="list-symbol" /></button></div></section>
        {visibleCameras.length ? <section className={`camera-grid ${layout === 'list' ? 'list-layout' : ''}`}>{visibleCameras.map((camera, index) => <button className="camera-card" key={camera.id} onClick={() => setSelected(camera)} aria-label={`Open ${camera.id} details`}>
          <div className="camera-video"><CameraFeed camera={camera} eager={index < 6} /><div className="video-shade" /><div className="camera-code"><span className={`camera-live-dot ${camera.status !== 'online' ? 'inactive' : ''}`} />{camera.id}</div><div className="camera-time">{camera.ip_address}</div><div className="video-bottom"><span>{camera.rtsp_status === 'online' && camera.hls_url ? <><Radio size={12} /> RTSP LIVE</> : camera.rtsp_status === 'online' ? 'HLS UNAVAILABLE' : camera.status === 'online' ? 'SYNTHETIC' : 'OFFLINE'}</span><span>{camera.stream_width && camera.stream_height ? `${camera.stream_width}×${camera.stream_height} · ${camera.stream_fps} FPS` : '640×360 · 2 FPS'}</span></div><div className="expand-icon"><Eye size={15} /></div></div>
           <div className="camera-meta"><div className="camera-name"><strong>{camera.name}</strong><div className="camera-indicators"><span className={`rtsp-label ${camera.rtsp_status === 'online' ? 'rtsp-ready' : ''}`}>RTSP {camera.rtsp_status === 'not_configured' ? 'N/A' : camera.rtsp_status.toUpperCase()}</span><span className={`online-label ${camera.status !== 'online' ? 'offline-label' : ''}`}>{camera.status.toUpperCase()}</span></div></div><div className="camera-location"><Map size={12} />{camera.location}</div><div className="camera-foot"><span><Wifi size={12} /> VLAN {camera.vlan}</span><span className={camera.motion ? 'motion-on' : ''}><Activity size={12} />{camera.motion ? 'MOTION' : 'NO MOTION'}</span><span>{camera.recording_state === 'recording' ? <><span className="recording-dot" /> REC</> : camera.recording_state ? camera.recording_state.replace(/_/g, ' ').toUpperCase() : 'NVR N/A'}</span></div></div>
        </button>)}</section> : <div className="empty-state">No cameras match this search and filter.</div>}

        {view === 'Overview' && <section className="lower-grid"><div className="panel network-panel"><div className="panel-heading"><div><span className="section-kicker">INVENTORY METADATA</span><h3>Logical segments</h3></div><span className="tag neutral">NOT PROVISIONED</span></div><div className="network-diagram"><div className="network-node router"><div><Network size={16} /></div><strong>INVENTORY</strong><small>No virtual bridge</small></div><div className="net-line" /><div className="segment-list"><div className="segment-row disabled"><span className="segment-marker amber" /><div><strong>MANAGEMENT</strong><small>10.10.10.0/24 · planned</small></div><b>PLANNED</b></div><div className="segment-row"><span className="segment-marker mint" /><div><strong>CAMERA VLAN 10</strong><small>10.10.20.0/24 · metadata</small></div><b>{cameras.filter(camera => camera.vlan === 10).length.toString().padStart(2, '0')} DEVICES</b></div><div className="segment-row"><span className="segment-marker blue" /><div><strong>CAMERA VLAN 20</strong><small>10.10.30.0/24 · metadata</small></div><b>{cameras.filter(camera => camera.vlan === 20).length.toString().padStart(2, '0')} DEVICES</b></div><div className="segment-row disabled"><span className="segment-marker amber" /><div><strong>NVR</strong><small>10.10.40.0/24 · planned</small></div><b>PLANNED</b></div><div className="segment-row disabled"><span className="segment-marker amber" /><div><strong>ATTACKER</strong><small>10.10.50.0/24 · planned</small></div><b>PLANNED</b></div></div></div><div className="panel-note"><ShieldCheck size={14} /> Inventory values are not configured network interfaces.</div></div>
          <div className="panel events-panel"><div className="panel-heading"><div><span className="section-kicker">IMPLEMENTATION STATUS</span><h3>Platform capabilities</h3></div></div><div className="event-list"><Event color={apiOnline ? 'mint' : 'amber'} icon={<Activity size={14} />} title={apiOnline ? 'Inventory API responding' : 'Inventory API unavailable'} sub="Polled from the backend every 5 seconds" time={apiOnline ? 'LIVE' : 'DOWN'} /><Event color="blue" icon={<Video size={14} />} title="Synthetic MJPEG source" sub="Generated frame feed; not RTSP or camera footage" time="READY" /><Event color="amber" icon={<Network size={14} />} title="Layer 2/3 emulation" sub="Not implemented; IP/MAC/VLAN are metadata" time="PLANNED" /></div></div></section>}
        <footer><span>© 2026 SENTINEL CYBER RANGE</span><span><span className={apiOnline ? 'live-tiny' : 'offline-dot'} /> {apiOnline ? 'INVENTORY API RESPONDING' : 'INVENTORY API UNAVAILABLE'}</span><span>BUILD 0.1.0 · PHASE 1</span></footer>
       </>}</div>
    </main>
    {selected && <CameraDetails camera={selected} onClose={() => setSelected(null)} onStreamAction={setCameraStream} />}
  </div>
}

function NvrPage({ nvr, cameras, error, selectedCamera, onSelectCamera, policy, onPolicyChange, onSavePolicy, saving, policyMessage, recordings, recordingError, cameraFilter, onCameraFilter, start, onStart, end, onEnd, selectedRecording, onSelectRecording, snapshotCamera, onSnapshotCamera }: {
  nvr: NvrStatus | null; cameras: Camera[]; error: string; selectedCamera: string; onSelectCamera: (id: string) => void
  policy: RecordingPolicy | null; onPolicyChange: (policy: RecordingPolicy) => void; onSavePolicy: () => void; saving: boolean; policyMessage: string
  recordings: Recording[]; recordingError: string; cameraFilter: string; onCameraFilter: (value: string) => void
  start: string; onStart: (value: string) => void; end: string; onEnd: (value: string) => void
  selectedRecording: Recording | null; onSelectRecording: (recording: Recording | null) => void
  snapshotCamera: string; onSnapshotCamera: (cameraId: string) => void
}) {
  const selectedNvrCamera = nvr?.cameras.find(camera => camera.camera_id === selectedCamera)
  const selectedDevice = cameras.find(camera => camera.id === selectedCamera)
  const snapshotUrl = snapshotCamera ? `/api/nvr/cameras/${encodeURIComponent(snapshotCamera)}/snapshot` : ''
  const updatePolicy = (values: Partial<RecordingPolicy>) => { if (policy) onPolicyChange({ ...policy, ...values }) }

  return <>
    <div className="page-heading nvr-heading"><div><div className="eyebrow"><span>RECORDING / ARCHIVE</span><i /> LOCAL NVR</div><h1>Network video recorder<span>.</span></h1><p>Manage recording policy, review the timeline, and inspect local storage.</p></div><div className="date-chip"><span className={nvr?.service === 'ready' ? 'live-tiny' : 'offline-dot'} /> NVR {nvr?.service?.toUpperCase() ?? 'LOADING'}</div></div>
    {error && <div className="api-warning" role="alert">{error}</div>}
    <section className="nvr-summary">
      <div className="nvr-stat"><div className="nvr-stat-icon"><Video size={17} /></div><span>RECORDING NOW</span><strong>{nvr?.recording_cameras ?? '—'}<small> / {nvr?.camera_count ?? '—'} cameras</small></strong><i>{nvr?.recording_cameras ? 'Active sessions detected' : 'No active recordings'}</i></div>
      <div className="nvr-stat"><div className="nvr-stat-icon"><HardDrive size={17} /></div><span>QUOTA USED</span><strong>{nvr ? `${Math.round(nvr.storage.quota_percent)}%` : '—'}</strong><i>{nvr ? `${formatBytes(nvr.storage.used_bytes)} of ${formatBytes(nvr.storage.quota_bytes)}` : 'Storage status loading'}</i></div>
      <div className="nvr-stat"><div className="nvr-stat-icon"><CalendarDays size={17} /></div><span>RECORDINGS FOUND</span><strong>{recordings.length}<small> / 100 results</small></strong><i>Based on current timeline filter</i></div>
    </section>

    <section className="nvr-section">
      <div className="section-head nvr-section-head"><div><div className="section-kicker">CAMERA RECORDING STATUS</div><h2>Channels <span className="feed-count">{nvr?.cameras.length.toString().padStart(2, '0') ?? '—'}</span></h2></div><span className="nvr-caption">State is reported by the recorder service</span></div>
      {nvr?.cameras.length ? <div className="nvr-camera-grid">{nvr.cameras.map(channel => {
        const device = cameras.find(camera => camera.id === channel.camera_id)
        const isRecording = channel.state === 'recording'
        return <article className={`nvr-camera ${selectedCamera === channel.camera_id ? 'selected' : ''}`} key={channel.camera_id}>
          <button className="nvr-camera-select" onClick={() => onSelectCamera(channel.camera_id)} aria-pressed={selectedCamera === channel.camera_id}>
            <div className="nvr-camera-top"><span className="nvr-camera-id">{channel.camera_id}</span><span className={`record-state ${channel.state === 'recording' ? 'state-recording' : `state-${channel.state}`}`}><i />{channel.state.replace(/_/g, ' ')}</span></div>
            <strong>{device?.name ?? channel.camera_id}</strong><small>{device?.location ?? 'Camera channel'}{device?.ip_address ? ` · ${device.ip_address}` : ''}</small>
            <span className="nvr-policy-mode">{channel.policy.mode} policy{channel.active_recording_id ? ` · ${channel.active_recording_id}` : ''}</span>
          </button>
          <button className="snapshot-action" onClick={() => onSnapshotCamera(channel.camera_id)}><Eye size={13} /> Capture snapshot</button>
          {isRecording && <span className="recording-corner"><span className="recording-dot" /> REC</span>}
        </article>
      })}</div> : <div className="empty-state">{error ? 'NVR channels are unavailable.' : 'Loading camera recording status…'}</div>}
    </section>

    <section className="nvr-workspace">
      <div className="panel policy-panel">
        <div className="panel-heading"><div><span className="section-kicker">CHANNEL CONFIGURATION</span><h3>Recording policy</h3></div><span className="tag neutral">{selectedCamera || 'NO CHANNEL'}</span></div>
        {policy && selectedNvrCamera ? <>
          <label className="field-label">CAMERA<select aria-label="Policy camera" value={selectedCamera} onChange={event => onSelectCamera(event.target.value)}>{nvr?.cameras.map(camera => <option key={camera.camera_id} value={camera.camera_id}>{camera.camera_id}</option>)}</select></label>
          <label className="field-label">RECORDING MODE<select aria-label="Recording mode" value={policy.mode} onChange={event => updatePolicy({ mode: event.target.value })}><option value="off">Off</option><option value="continuous">Continuous</option><option value="scheduled">Scheduled</option><option value="motion">Motion-triggered</option></select></label>
          <div className="field-pair"><label className="field-label">SCHEDULE START<input aria-label="Schedule start" type="time" value={policy.schedule_start} onChange={event => updatePolicy({ schedule_start: event.target.value })} /></label><label className="field-label">SCHEDULE END<input aria-label="Schedule end" type="time" value={policy.schedule_end} onChange={event => updatePolicy({ schedule_end: event.target.value })} /></label></div>
          <fieldset className="day-picker"><legend>RECORD ON</legend>{['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((day, index) => <label key={day} className={policy.schedule_days.includes(index) ? 'day-selected' : ''}><input type="checkbox" aria-label={day} checked={policy.schedule_days.includes(index)} onChange={event => updatePolicy({ schedule_days: event.target.checked ? [...policy.schedule_days, index].sort() : policy.schedule_days.filter(value => value !== index) })} />{day}</label>)}</fieldset>
          <label className="field-label">TIMEZONE<input aria-label="Schedule timezone" value={policy.schedule_timezone} onChange={event => updatePolicy({ schedule_timezone: event.target.value })} placeholder="UTC" /></label>
          <div className="field-pair"><label className="field-label">MOTION THRESHOLD<input aria-label="Motion threshold" type="number" min="1" max="100" value={policy.motion_threshold} onChange={event => updatePolicy({ motion_threshold: Number(event.target.value) })} /></label><label className="field-label">CLIP LENGTH (SEC)<input aria-label="Motion clip length" type="number" min="2" max="3600" value={policy.motion_clip_seconds} onChange={event => updatePolicy({ motion_clip_seconds: Number(event.target.value) })} /></label></div>
          <label className="field-label">RETENTION (DAYS)<input aria-label="Retention days" type="number" min="1" max="365" value={policy.retention_days} onChange={event => updatePolicy({ retention_days: Number(event.target.value) })} /></label>
          <button className="save-policy" disabled={saving} onClick={onSavePolicy}>{saving ? 'Saving policy…' : 'Save recording policy'}</button>
          {policyMessage && <p className={`policy-message ${policyMessage.includes('could not') ? 'error' : ''}`} role="status">{policyMessage}</p>}
        </> : <p className="panel-empty">{error ? 'Policy controls unavailable until NVR status responds.' : 'Loading policy…'}</p>}
      </div>

      <div className="panel storage-panel">
        <div className="panel-heading"><div><span className="section-kicker">LOCAL RECORDING VOLUME</span><h3>Storage health</h3></div><span className={`tag ${nvr?.storage.health === 'healthy' ? 'healthy' : 'neutral'}`}>{nvr?.storage.health?.replace(/_/g, ' ').toUpperCase() ?? 'UNKNOWN'}</span></div>
        {nvr ? <><div className="storage-amount"><strong>{formatBytes(nvr.storage.used_bytes)}</strong><span>used of {formatBytes(nvr.storage.quota_bytes)}</span></div><div className="storage-track" role="progressbar" aria-label="NVR quota usage" aria-valuenow={Math.round(nvr.storage.quota_percent)} aria-valuemin={0} aria-valuemax={100}><i style={{ width: `${Math.max(0, Math.min(nvr.storage.quota_percent, 100))}%` }} /></div><div className="storage-detail"><span>Quota usage<strong>{nvr.storage.quota_percent.toFixed(1)}%</strong></span><span>Filesystem free<strong>{formatBytes(nvr.storage.filesystem_free_bytes)}</strong></span><span>Filesystem capacity<strong>{formatBytes(nvr.storage.filesystem_total_bytes)}</strong></span></div></> : <p className="panel-empty">Waiting for storage telemetry…</p>}
      </div>
    </section>

    <section className="panel recordings-panel">
      <div className="panel-heading recording-heading"><div><span className="section-kicker">ARCHIVE SEARCH</span><h3>Recording timeline</h3></div><div className="timeline-filters"><label>CAMERA<select aria-label="Filter recording camera" value={cameraFilter} onChange={event => onCameraFilter(event.target.value)}><option value="all">All cameras</option>{nvr?.cameras.map(camera => <option key={camera.camera_id} value={camera.camera_id}>{camera.camera_id}</option>)}</select></label><label>FROM<input aria-label="Recording start filter" type="datetime-local" value={start} onChange={event => onStart(event.target.value)} /></label><label>TO<input aria-label="Recording end filter" type="datetime-local" value={end} onChange={event => onEnd(event.target.value)} /></label></div></div>
      {recordingError && <p className="recording-error" role="alert">{recordingError}</p>}
      <div className="recordings-layout"><div className="recording-list">{recordings.length ? recordings.map(recording => <button disabled={recording.status !== 'completed'} className={`recording-row ${selectedRecording?.id === recording.id ? 'selected' : ''}`} key={recording.id} onClick={() => onSelectRecording(recording)}><span className="recording-row-mark"><Play size={13} /></span><span className="recording-row-main"><strong>{recording.camera_id}<small>{recording.source} · {recording.status}</small></strong><time>{new Date(recording.started_at).toLocaleString()}</time></span><span className="recording-row-size">{formatBytes(recording.file_size_bytes)}</span></button>) : <div className="panel-empty">No recordings match this time range.</div>}</div>
        <div className="recording-player">{selectedRecording ? <><video controls preload="metadata" src={`/api/nvr/recordings/${encodeURIComponent(selectedRecording.id)}/media`} aria-label={`Recording ${selectedRecording.id}`} /><div className="player-caption"><strong>{selectedRecording.camera_id} · {selectedRecording.source}</strong><span>{new Date(selectedRecording.started_at).toLocaleString()} · {formatBytes(selectedRecording.file_size_bytes)}</span></div></> : <div className="player-empty"><Play size={24} /><span>Select a recording to play</span></div>}</div>
      </div>
    </section>

    {snapshotCamera && <section className="panel snapshot-panel"><div className="panel-heading"><div><span className="section-kicker">STILL IMAGE</span><h3>Snapshot · {snapshotCamera}</h3></div><button className="text-button" onClick={() => onSnapshotCamera('')}>Close snapshot</button></div><img src={snapshotUrl} alt={`${snapshotCamera} latest camera snapshot`} /></section>}
    {snapshotCamera && selectedDevice?.id === snapshotCamera && <span className="sr-only">Snapshot request for {selectedDevice.name}</span>}
    <footer><span>© 2026 SENTINEL CYBER RANGE</span><span><span className={nvr?.service === 'ready' ? 'live-tiny' : 'offline-dot'} /> {nvr?.service === 'ready' ? 'NVR SERVICE READY' : 'NVR SERVICE UNAVAILABLE'}</span><span>BUILD 0.4.0 · PHASE 4</span></footer>
  </>
}

function formatBytes(bytes: number) {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const tier = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1)
  return `${(bytes / 1024 ** tier).toFixed(tier === 0 ? 0 : 1)} ${units[tier]}`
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
