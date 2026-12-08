import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type Hls from 'hls.js'
import { Activity, Aperture, Bell, CalendarDays, ChevronDown, CircleHelp, Command, Cpu, Database, Eye, HardDrive, LayoutDashboard, Map, Network, Play, Radio, Search, Settings, ShieldAlert, ShieldCheck, Video, Wifi, Zap } from 'lucide-react'

type Camera = {
  id: string; name: string; manufacturer: string; model: string; firmware: string
  ip_address: string; mac_address: string; vlan: number; location: string
  profile: string; status: string; recording: boolean; recording_state?: string; motion: boolean; stream_url: string
  device_profile?: string; device_profile_label?: string; device_state?: string; device_services?: Record<string, boolean>
  management_http_url?: string; management_https_url?: string
  rtsp_url: string | null; rtsp_username: string | null; rtsp_status: string; rtsp_requires_auth: boolean
  hls_url: string | null; stream_width: number | null; stream_height: number | null; stream_fps: number | null
  onvif_xaddr: string | null; onvif_status: string; stream_control_available: boolean
}
type Overview = { total_cameras: number; online_cameras: number; offline_cameras: number; unknown_cameras: number; recording_cameras: number; network_mode: string; network_status: string; rtsp_status: string; active_labs: number | null; vulnerable_profiles: number; security_findings: number | null }
type RecordingPolicy = { mode: string; schedule_start: string; schedule_end: string; schedule_days: number[]; schedule_timezone: string; motion_threshold: number; motion_clip_seconds: number; retention_days: number }
type NvrCamera = { camera_id: string; state: string; policy: RecordingPolicy; active_recording_id: string | null }
type NvrStatus = { service: string; recording_cameras: number; camera_count: number; cameras: NvrCamera[]; storage: { used_bytes: number; quota_bytes: number; quota_percent: number; filesystem_free_bytes: number; filesystem_total_bytes: number; health: string } }
type Recording = { id: string; camera_id: string; started_at: string; ended_at: string | null; file_location: string; file_size_bytes: number; status: string; source: string; retention_until: string | null }
type DeviceServices = { http: boolean; https: boolean; rtsp: boolean; onvif: boolean; events: boolean }
type DeviceBehavior = { device_id: string; profile_id: string; profile_label: string; settings: Record<string, unknown>; services: DeviceServices; connected: boolean; status: string; credential_username: string; credential_configured: boolean; capabilities?: string[] }
type DeviceEvent = { id: number; occurred_at: string; event_type: string }
type ScenarioDevice = { device_id: string; profile_label: string; status: string }
type SecurityScenario = {
  id: string; slug: string; title: string; description: string; severity: string; affected_profiles: string[]
  preconditions: string[]; actual_behavior: string; detection_evidence: string; expected_result: string
  remediation: string; reset: string; runtime_capable: boolean; active: boolean; run_id: string | null
  stored_active?: boolean; verification_status: string; activation_available: boolean; unavailable_reason: string | null
}
type SecurityFinding = {
  finding_id: string; scenario_id: string; device_id: string; severity: string; status: string
  observed_at: string; title: string; description: string; remediation: string; evidence: Record<string, unknown>
}

const deviceProfiles = [
  ['generic_ip_camera', 'Generic IP Camera'], ['onvif_camera', 'ONVIF-compatible Camera'],
  ['legacy_ip_camera', 'Legacy IP Camera'], ['secure_ip_camera', 'Secure IP Camera'],
  ['ptz_camera', 'PTZ Camera'], ['misconfigured_camera', 'Misconfigured Camera'],
]
const serviceNames: (keyof DeviceServices)[] = ['http', 'https', 'rtsp', 'onvif', 'events']
const exportableSettings = ['hostname', 'name', 'manufacturer', 'model', 'firmware', 'location', 'timezone', 'ntp_server', 'daylight_savings', 'ip_address', 'mac_address', 'vlan']

const supportedViews = new Set(['Overview', 'Live cameras', 'Devices', 'NVR', 'Vulnerabilities'])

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
  const [deviceFileBusy, setDeviceFileBusy] = useState(false)
  const [deviceFileMessage, setDeviceFileMessage] = useState('')
  const [deviceFileError, setDeviceFileError] = useState('')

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

  async function exportDevices() {
    setDeviceFileBusy(true)
    setDeviceFileMessage('')
    setDeviceFileError('')
    try {
      const response = await fetch('/api/devices/export')
      if (!response.ok) throw new Error('Device export failed')
      const exportedDocument = await response.json()
      if (!exportedDocument || !Array.isArray(exportedDocument.devices)) throw new Error('Export returned an invalid configuration')
      const safeDocument = {
        schema_version: exportedDocument.schema_version,
        devices: exportedDocument.devices.map((device: Record<string, unknown>) => ({
          device_id: device.device_id,
          profile_id: device.profile_id,
          settings: Object.fromEntries(Object.entries((device.settings ?? {}) as Record<string, unknown>).filter(([key]) => exportableSettings.includes(key))),
          services: Object.fromEntries(Object.entries((device.services ?? {}) as Record<string, unknown>).filter(([key]) => serviceNames.includes(key as keyof DeviceServices))),
          connected: device.connected,
        })),
      }
      const url = URL.createObjectURL(new Blob([JSON.stringify(safeDocument, null, 2)], { type: 'application/json' }))
      const link = document.createElement('a')
      link.href = url
      link.download = 'device-configuration.json'
      link.click()
      URL.revokeObjectURL(url)
      setDeviceFileMessage('Device configuration downloaded.')
    } catch (cause) {
      setDeviceFileError(cause instanceof Error ? cause.message : 'Device export failed.')
    } finally {
      setDeviceFileBusy(false)
    }
  }

  async function importDevices(file?: File) {
    if (!file) return
    setDeviceFileBusy(true)
    setDeviceFileMessage('')
    setDeviceFileError('')
    try {
      const document = JSON.parse(await file.text())
      const response = await fetch('/api/devices/import', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(document) })
      if (!response.ok) {
        const result = await response.json().catch(() => ({}))
        throw new Error(result.detail ?? 'Device import failed')
      }
      const cameraResponse = await fetch('/api/cameras')
      if (cameraResponse.ok) setCameras(await cameraResponse.json())
      setDeviceFileMessage('Device configuration imported.')
    } catch (cause) {
      setDeviceFileError(cause instanceof Error ? cause.message : 'Device import failed.')
    } finally {
      setDeviceFileBusy(false)
    }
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
      <header className="topbar"><div className="crumb">Facility Alpha <span>/</span> <strong>{view}</strong></div><div className="top-actions"><div className="system-state"><span className={apiOnline ? 'pulse-dot' : 'offline-dot'} /> API {apiOnline ? 'CONNECTED' : 'OFFLINE'} <b>·</b> COMPATIBILITY MODE</div>{view !== 'Vulnerabilities' && <label className="search-control"><Search size={15} /><input aria-label="Search cameras" value={query} onChange={event => setQuery(event.target.value)} placeholder="Search cameras" /></label>}</div></header>
        <div className="content">{view === 'Vulnerabilities' ? <SecurityPage /> : view === 'NVR' ? <NvrPage nvr={nvr} cameras={cameras} error={nvrError} selectedCamera={selectedNvrCamera} onSelectCamera={cameraId => { setSelectedNvrCamera(cameraId); setPolicyDraft(nvr?.cameras.find(camera => camera.camera_id === cameraId)?.policy ?? null); setPolicyMessage('') }} policy={policyDraft} onPolicyChange={setPolicyDraft} onSavePolicy={saveNvrPolicy} saving={policySaving} policyMessage={policyMessage} recordings={recordings} recordingError={recordingError} cameraFilter={recordingCameraFilter} onCameraFilter={setRecordingCameraFilter} start={recordingStart} onStart={setRecordingStart} end={recordingEnd} onEnd={setRecordingEnd} selectedRecording={selectedRecording} onSelectRecording={setSelectedRecording} snapshotCamera={snapshotCamera} onSnapshotCamera={setSnapshotCamera} /> : <>
        <div className="page-heading"><div><div className="eyebrow"><span>{view === 'Overview' ? 'MONITORING / SUMMARY' : view === 'Devices' ? 'INVENTORY / CAMERAS' : 'MONITORING / LIVE'}</span><i /> LOCAL ENVIRONMENT</div><h1>{view === 'Overview' ? <>Range overview<span>.</span></> : view === 'Devices' ? <>Camera inventory<span>.</span></> : <>Live cameras<span>.</span></>}</h1><p>{view === 'Overview' ? 'Current API-backed camera inventory and platform capabilities.' : `${visibleCameras.length} of ${cameras.length} cameras match the current search and filters.`}</p></div><div className="date-chip"><span className={apiOnline ? 'live-tiny' : 'offline-dot'} /> {apiOnline ? 'API RESPONDING' : 'API UNAVAILABLE'}</div></div>
        {error && <div className="api-warning">{error}</div>}
        {view === 'Overview' && <section className="metrics-grid">
          <Metric title="CAMERAS ONLINE" value={overview?.online_cameras ?? '—'} unit={`/ ${overview?.total_cameras ?? '—'}`} icon={<Video size={17} />} note={`${overview?.offline_cameras ?? '—'} offline · ${overview?.unknown_cameras ?? '—'} unknown`} trend={apiOnline ? 'CURRENT' : 'OFFLINE'} />
          <Metric title="ACTIVE LAB SESSIONS" value={overview?.active_labs ?? '—'} unit="sessions" icon={<Activity size={17} />} note="Lab engine not implemented" trend="NOT BUILT" />
          <Metric title="VULNERABLE PROFILES" value={overview?.vulnerable_profiles ?? '—'} unit="devices" icon={<ShieldAlert size={17} />} note="Profile metadata only" trend="REVIEW" warning />
           <Metric title="ACTIVE RECORDINGS" value={cameras.filter(camera => camera.recording_state === 'recording').length} unit="cameras" icon={<Database size={17} />} note="From live camera recording state" trend="NVR STATE" />
        </section>}

        <section className="section-head"><div><div className="section-kicker">{view === 'Devices' ? 'DEVICE MANAGEMENT' : 'FACILITY MONITORING'}</div><h2>{view === 'Devices' ? 'Camera devices' : 'Live camera feeds'} <span className="feed-count">{visibleCameras.length.toString().padStart(2, '0')}</span></h2></div><div className="section-controls"><select className="filter-button" aria-label="Filter cameras" value={cameraFilter} onChange={event => setCameraFilter(event.target.value)}><option value="all">All cameras</option><option value="online">Online</option><option value="offline">Offline</option><option value="recording">Recording</option><option value="motion">Motion</option><option value="vlan-10">VLAN 10</option><option value="vlan-20">VLAN 20</option></select><button className={`view-button ${layout === 'grid' ? 'selected' : ''}`} aria-label="Grid view" aria-pressed={layout === 'grid'} onClick={() => setLayout('grid')}><div className="grid-symbol" /></button><button className={`view-button ${layout === 'list' ? 'selected' : ''}`} aria-label="List view" aria-pressed={layout === 'list'} onClick={() => setLayout('list')}><span className="list-symbol" /></button></div></section>
         {view === 'Devices' && <section className="device-transfer" aria-label="Device configuration transfer"><div><strong>Configuration backup</strong><small>Profiles, settings, services, and connection state only. Passwords are never included.</small></div><div className="device-transfer-actions"><button className="device-action" disabled={deviceFileBusy} onClick={exportDevices}>{deviceFileBusy ? 'Working…' : 'Export JSON'}</button><label className={`device-action ${deviceFileBusy ? 'disabled' : ''}`}>Import JSON<input aria-label="Import device configuration JSON" type="file" accept="application/json,.json" disabled={deviceFileBusy} onChange={event => { void importDevices(event.currentTarget.files?.[0]); event.currentTarget.value = '' }} /></label></div>{deviceFileMessage && <p className="transfer-message" role="status">{deviceFileMessage}</p>}{deviceFileError && <p className="transfer-error" role="alert">{deviceFileError}</p>}</section>}
         {visibleCameras.length ? <section className={`camera-grid ${layout === 'list' ? 'list-layout' : ''}`}>{visibleCameras.map((camera, index) => <button className="camera-card" key={camera.id} onClick={() => setSelected(camera)} aria-label={`Open ${camera.id} details`}>
          <div className="camera-video"><CameraFeed camera={camera} eager={index < 6} /><div className="video-shade" /><div className="camera-code"><span className={`camera-live-dot ${camera.status !== 'online' ? 'inactive' : ''}`} />{camera.id}</div><div className="camera-time">{camera.ip_address}</div><div className="video-bottom"><span>{camera.rtsp_status === 'online' && camera.hls_url ? <><Radio size={12} /> RTSP LIVE</> : camera.rtsp_status === 'online' ? 'HLS UNAVAILABLE' : camera.status === 'online' ? 'SYNTHETIC' : 'OFFLINE'}</span><span>{camera.stream_width && camera.stream_height ? `${camera.stream_width}×${camera.stream_height} · ${camera.stream_fps} FPS` : '640×360 · 2 FPS'}</span></div><div className="expand-icon"><Eye size={15} /></div></div>
           <div className="camera-meta"><div className="camera-name"><strong>{camera.name}</strong><div className="camera-indicators"><span className={`rtsp-label ${camera.rtsp_status === 'online' ? 'rtsp-ready' : ''}`}>RTSP {camera.rtsp_status === 'not_configured' ? 'N/A' : camera.rtsp_status.toUpperCase()}</span><span className={`online-label ${camera.status !== 'online' ? 'offline-label' : ''}`}>{camera.status.toUpperCase()}</span></div></div><div className="camera-location"><Map size={12} />{camera.location}</div><div className="camera-foot"><span><Wifi size={12} /> VLAN {camera.vlan}</span><span className={camera.motion ? 'motion-on' : ''}><Activity size={12} />{camera.motion ? 'MOTION' : 'NO MOTION'}</span><span>{camera.recording_state === 'recording' ? <><span className="recording-dot" /> REC</> : camera.recording_state ? camera.recording_state.replace(/_/g, ' ').toUpperCase() : 'NVR N/A'}</span></div></div>
        </button>)}</section> : <div className="empty-state">No cameras match this search and filter.</div>}

        {view === 'Overview' && <section className="lower-grid"><div className="panel network-panel"><div className="panel-heading"><div><span className="section-kicker">INVENTORY METADATA</span><h3>Logical segments</h3></div><span className="tag neutral">NOT PROVISIONED</span></div><div className="network-diagram"><div className="network-node router"><div><Network size={16} /></div><strong>INVENTORY</strong><small>No virtual bridge</small></div><div className="net-line" /><div className="segment-list"><div className="segment-row disabled"><span className="segment-marker amber" /><div><strong>MANAGEMENT</strong><small>10.10.10.0/24 · planned</small></div><b>PLANNED</b></div><div className="segment-row"><span className="segment-marker mint" /><div><strong>CAMERA VLAN 10</strong><small>10.10.20.0/24 · metadata</small></div><b>{cameras.filter(camera => camera.vlan === 10).length.toString().padStart(2, '0')} DEVICES</b></div><div className="segment-row"><span className="segment-marker blue" /><div><strong>CAMERA VLAN 20</strong><small>10.10.30.0/24 · metadata</small></div><b>{cameras.filter(camera => camera.vlan === 20).length.toString().padStart(2, '0')} DEVICES</b></div><div className="segment-row disabled"><span className="segment-marker amber" /><div><strong>NVR</strong><small>10.10.40.0/24 · planned</small></div><b>PLANNED</b></div><div className="segment-row disabled"><span className="segment-marker amber" /><div><strong>ATTACKER</strong><small>10.10.50.0/24 · planned</small></div><b>PLANNED</b></div></div></div><div className="panel-note"><ShieldCheck size={14} /> Inventory values are not configured network interfaces.</div></div>
          <div className="panel events-panel"><div className="panel-heading"><div><span className="section-kicker">IMPLEMENTATION STATUS</span><h3>Platform capabilities</h3></div></div><div className="event-list"><Event color={apiOnline ? 'mint' : 'amber'} icon={<Activity size={14} />} title={apiOnline ? 'Inventory API responding' : 'Inventory API unavailable'} sub="Polled from the backend every 5 seconds" time={apiOnline ? 'LIVE' : 'DOWN'} /><Event color="blue" icon={<Video size={14} />} title="Synthetic MJPEG source" sub="Generated frame feed; not RTSP or camera footage" time="READY" /><Event color="amber" icon={<Network size={14} />} title="Layer 2/3 emulation" sub="Not implemented; IP/MAC/VLAN are metadata" time="PLANNED" /></div></div></section>}
        <footer><span>© 2026 SENTINEL CYBER RANGE</span><span><span className={apiOnline ? 'live-tiny' : 'offline-dot'} /> {apiOnline ? 'INVENTORY API RESPONDING' : 'INVENTORY API UNAVAILABLE'}</span><span>BUILD 0.1.0 · PHASE 1</span></footer>
       </>}</div>
    </main>
     {selected && <><CameraDetails key={`camera-${selected.id}`} camera={selected} onClose={() => setSelected(null)} onStreamAction={setCameraStream} /><DeviceBehaviorPanel key={`behavior-${selected.id}`} camera={selected} /></>}
  </div>
}

function SecurityPage() {
  const [devices, setDevices] = useState<ScenarioDevice[]>([])
  const [deviceId, setDeviceId] = useState('')
  const [scenarios, setScenarios] = useState<SecurityScenario[]>([])
  const [activationEnabled, setActivationEnabled] = useState(false)
  const [selectedSlug, setSelectedSlug] = useState('')
  const [service, setService] = useState<'http' | 'https' | 'rtsp' | 'onvif' | 'events'>('http')
  const [acknowledged, setAcknowledged] = useState(false)
  const [findings, setFindings] = useState<SecurityFinding[]>([])
  const [verification, setVerification] = useState<Record<string, unknown> | null>(null)
  const [loading, setLoading] = useState(true)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    let mounted = true
    fetch('/api/devices').then(async response => {
      if (!response.ok) throw new Error('Device inventory is unavailable.')
      return response.json() as Promise<ScenarioDevice[]>
    }).then(nextDevices => {
      if (!mounted) return
      setDevices(nextDevices)
      setDeviceId(nextDevices[0]?.device_id ?? '')
      setError('')
    }).catch(cause => {
      if (mounted) setError(cause instanceof Error ? cause.message : 'Device inventory is unavailable.')
    }).finally(() => { if (mounted) setLoading(false) })
    return () => { mounted = false }
  }, [])

  useEffect(() => {
    if (!deviceId) return
    let mounted = true
    setError('')
    fetch(`/api/security/scenarios?device_id=${encodeURIComponent(deviceId)}`).then(async response => {
      if (!response.ok) throw new Error('Security scenarios are unavailable.')
      return response.json() as Promise<{ activation_enabled: boolean; scenarios: SecurityScenario[] }>
    }).then(result => {
      if (!mounted) return
      setActivationEnabled(result.activation_enabled)
      setScenarios(result.scenarios)
      setSelectedSlug(current => result.scenarios.some(item => item.slug === current) ? current : result.scenarios[0]?.slug ?? '')
    }).catch(cause => {
      if (mounted) setError(cause instanceof Error ? cause.message : 'Security scenarios are unavailable.')
    })
    return () => { mounted = false }
  }, [deviceId, refreshKey])

  useEffect(() => {
    if (!deviceId) return
    let mounted = true
    const params = new URLSearchParams({ device_id: deviceId, limit: '50' })
    fetch(`/api/findings?${params.toString()}`).then(async response => {
      if (!response.ok) throw new Error('Findings are unavailable.')
      return response.json() as Promise<SecurityFinding[]>
    }).then(result => { if (mounted) setFindings(result) }).catch(() => { if (mounted) setFindings([]) })
    return () => { mounted = false }
  }, [deviceId, refreshKey])

  const scenario = scenarios.find(item => item.slug === selectedSlug)
  const selectedDevice = devices.find(item => item.device_id === deviceId)
  const activateDisabled = !scenario || !activationEnabled || !acknowledged || !scenario.activation_available || scenario.active || working

  async function runAction(action: 'activate' | 'deactivate' | 'verify') {
    if (!scenario || !deviceId) return
    setWorking(true)
    setError('')
    setMessage('')
    if (action === 'verify') setVerification(null)
    try {
      const response = await fetch(`/api/security/scenarios/${encodeURIComponent(scenario.slug)}/${action}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(action === 'activate'
          ? { device_id: deviceId, configuration: scenario.slug === 'exposed-unnecessary-service' ? { service } : {} }
          : { device_id: deviceId }),
      })
      const result = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(result.detail ?? `${action} request failed.`)
      if (action === 'verify') {
        setVerification(result)
        setMessage(result.status ? `Verification result: ${String(result.status).replace(/_/g, ' ')}.` : 'Verification completed.')
      } else {
        setMessage(action === 'activate' ? 'Scenario activated for this device.' : 'Scenario deactivated and reset.')
      }
      setRefreshKey(value => value + 1)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : `${action} request failed.`)
    } finally {
      setWorking(false)
    }
  }

  return <>
    <div className="page-heading security-heading"><div><div className="eyebrow"><span>TRAINING / ASSESSMENT</span><i /> ISOLATED LAB ONLY</div><h1>Vulnerability scenarios<span>.</span></h1><p>Choose one device and one scenario. Verification uses independent evidence; inventory flags alone are not findings.</p></div><div className="date-chip"><span className={activationEnabled ? 'live-tiny' : 'offline-dot'} /> {activationEnabled ? 'RUNTIME ENABLED' : 'RUNTIME DISABLED'}</div></div>
    {error && <div className="api-warning" role="alert">{error}</div>}
    <section className="security-scope panel">
      <div><span className="section-kicker">SCOPED ASSESSMENT</span><h2>Single-device workspace</h2><p>Actions are limited to the selected camera or NVR in this local range. No host input or bulk execution is available.</p></div>
      <label className="field-label">DEVICE<select aria-label="Scenario device" value={deviceId} disabled={loading || devices.length === 0} onChange={event => { setDeviceId(event.target.value); setSelectedSlug(''); setVerification(null); setMessage(''); setAcknowledged(false) }}>{devices.map(device => <option key={device.device_id} value={device.device_id}>{device.device_id} · {device.profile_label} · {device.status}</option>)}</select></label>
    </section>
    <section className="scenario-workspace">
      <div className="panel scenario-panel">
        <div className="panel-heading"><div><span className="section-kicker">SCENARIO CATALOG</span><h3>Assessment setup</h3></div><span className="tag neutral">{scenarios.length.toString().padStart(2, '0')} OPTIONS</span></div>
        <label className="field-label">SCENARIO<select aria-label="Security scenario" value={selectedSlug} disabled={!scenarios.length} onChange={event => { setSelectedSlug(event.target.value); setVerification(null); setMessage(''); setAcknowledged(false) }}>{scenarios.map(item => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select></label>
        {scenario ? <>
           <div className="scenario-title-row"><div><span className={`scenario-severity severity-${scenario.severity.toLowerCase()}`}>{scenario.severity}</span><h2>{scenario.title}</h2></div><span className={`scenario-state ${scenario.active ? 'state-active' : scenario.runtime_capable ? 'state-idle' : 'state-blocked'}`}>{scenario.active ? 'ACTIVE' : scenario.stored_active ? 'STORED / RUNTIME OFF' : scenario.runtime_capable ? 'INACTIVE' : 'BLOCKED'}</span></div>
          <p className="scenario-description">{scenario.description}</p>
          {!scenario.runtime_capable && <div className="scenario-blocked" role="status"><strong>Blocked in this phase</strong><span>{scenario.unavailable_reason ?? 'Requires an isolated network plane; no database-only simulation is available.'}</span></div>}
          {scenario.runtime_capable && !scenario.activation_available && <div className="scenario-blocked" role="status"><strong>Activation unavailable for this device</strong><span>{scenario.unavailable_reason}</span></div>}
          <div className="scenario-control-grid">
            <div className="scenario-action-card">
              <span className="section-kicker">CONTROL</span>
              {scenario.slug === 'exposed-unnecessary-service' && <label className="field-label service-select-label">SERVICE TO EXPOSE<select aria-label="Service to expose" value={service} onChange={event => setService(event.target.value as typeof service)}>{['http', 'https', 'rtsp', 'onvif', 'events'].map(value => <option value={value} key={value}>{value.toUpperCase()}</option>)}</select></label>}
              <label className="lab-ack"><input type="checkbox" checked={acknowledged} onChange={event => setAcknowledged(event.target.checked)} /><span>I confirm this is an isolated lab device and authorize this scenario for the selected device.</span></label>
              <p className="activation-gate">{!acknowledged ? 'Activation is disabled until the isolated-lab acknowledgement is checked.' : !activationEnabled ? 'Activation is disabled by the backend. Enable the isolated-lab runtime before proceeding.' : 'Acknowledged. Only this selected device can be affected.'}</p>
               <div className="scenario-buttons"><button className="device-action scenario-activate" disabled={activateDisabled} onClick={() => void runAction('activate')}>{working ? 'Working…' : 'Activate scenario'}</button><button className="device-action scenario-reset" disabled={!(scenario.active || scenario.stored_active) || working} onClick={() => void runAction('deactivate')}>Deactivate / reset</button><button className="device-action scenario-verify" disabled={working} onClick={() => void runAction('verify')}>Verify with evidence</button></div>
            </div>
            <div className="scenario-facts">
              <ScenarioFact title="PRECONDITIONS" content={scenario.preconditions} />
              <ScenarioFact title="ACTUAL BEHAVIOR" content={scenario.actual_behavior} />
              <ScenarioFact title="DETECTION METHOD" content={scenario.detection_evidence} />
              <ScenarioFact title="EXPECTED RESULT" content={scenario.expected_result} />
              <ScenarioFact title="REMEDIATION" content={scenario.remediation} />
              <ScenarioFact title="RESET / CLEANUP" content={scenario.reset} />
            </div>
          </div>
          {message && <p className="scenario-message" role="status">{message}</p>}
          {verification && <section className="verification-evidence" aria-label="Verification evidence"><div className="panel-heading"><div><span className="section-kicker">INDEPENDENT CHECK</span><h3>Verification evidence</h3></div><span className={`tag ${verification.verified ? 'healthy' : 'neutral'}`}>{String(verification.status ?? 'completed').replace(/_/g, ' ').toUpperCase()}</span></div>{verification.evidence ? <pre>{JSON.stringify(verification.evidence, null, 2)}</pre> : <p>{String(verification.reason ?? 'No evidence was returned for this result.')}</p>}</section>}
        </> : <p className="panel-empty">{loading ? 'Loading device inventory…' : 'Select a device to load its available scenarios.'}</p>}
      </div>
    </section>
    <section className="panel findings-panel">
      <div className="panel-heading"><div><span className="section-kicker">EVIDENCE-BACKED RECORDS</span><h3>Findings for {selectedDevice?.device_id ?? 'selected device'}</h3></div><span className="tag neutral">{findings.length.toString().padStart(2, '0')} RECORDS</span></div>
      {findings.length ? <div className="finding-list">{findings.map(finding => <article className="finding-card" key={finding.finding_id}><div className="finding-heading"><div><span className={`scenario-severity severity-${finding.severity.toLowerCase()}`}>{finding.severity}</span><h4>{finding.title}</h4></div><span className="finding-status">{finding.status.replace(/_/g, ' ')}</span></div><p>{finding.description}</p><div className="finding-meta"><span>{finding.finding_id} · {finding.device_id} · {finding.scenario_id}</span><time>{new Date(finding.observed_at).toLocaleString()}</time></div><details><summary>Evidence and remediation</summary><pre>{JSON.stringify(finding.evidence, null, 2)}</pre><p><strong>Remediation:</strong> {finding.remediation}</p></details></article>)}</div> : <div className="findings-empty">No evidence-backed findings for this device. Run an independent verification to create a finding; scenario activation alone is not evidence.</div>}
    </section>
    <footer><span>© 2026 SENTINEL CYBER RANGE</span><span>SELECTED DEVICE: {deviceId || 'LOADING'}</span><span>BUILD 0.6.0 · PHASE 6</span></footer>
  </>
}

function ScenarioFact({ title, content }: { title: string; content: string | string[] }) {
  return <div className="scenario-fact"><span>{title}</span>{Array.isArray(content) ? <ul>{content.map(item => <li key={item}>{item}</li>)}</ul> : <p>{content}</p>}</div>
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

  return <div className="modal-backdrop" onClick={onClose}><div className="camera-modal" role="dialog" aria-modal="true" aria-labelledby="camera-dialog-title" onClick={event => event.stopPropagation()}><button className="modal-close" aria-label="Close camera details" onClick={onClose}>×</button><div className="modal-feed"><CameraFeed camera={camera} eager /></div><div className="modal-details"><div><span className="section-kicker">DEVICE DETAILS</span><h2 id="camera-dialog-title">{camera.name} <small>{camera.id}</small></h2><button className="stream-control" disabled={!canControlStream || working} onClick={handleStreamAction}>{working ? 'Updating stream…' : `${action === 'stop' ? 'Stop' : 'Start'} RTSP stream`}</button>{actionError && <p role="alert" className="stream-control-error">{actionError}</p>}</div><div className="detail-grid"><span>Address<strong>{camera.ip_address}</strong></span><span>Hardware address<strong>{camera.mac_address}</strong></span><span>Stream profile<strong>{camera.profile.toUpperCase()}</strong></span><span>Device behavior<strong>{camera.device_profile_label ?? camera.device_profile ?? 'Not configured'}</strong></span><span>Device state<strong>{(camera.device_state ?? 'not_configured').replace(/_/g, ' ').toUpperCase()}</strong></span><span>Model / firmware<strong>{camera.model} · {camera.firmware}</strong></span><span>Location<strong>{camera.location}</strong></span><span>Segment<strong>VLAN {camera.vlan}</strong></span><span>Services<strong>{camera.device_services ? Object.entries(camera.device_services).filter(([, enabled]) => enabled).map(([service]) => service.toUpperCase()).join(' · ') : 'Not configured'}</strong></span><span>RTSP status<strong>{camera.rtsp_status.toUpperCase()}</strong></span><span>RTSP endpoint<strong>{camera.rtsp_url ?? 'Not configured'}</strong></span><span>Stream access<strong>{camera.rtsp_requires_auth ? `${camera.rtsp_username} credentials required` : 'Anonymous vulnerable-profile stream'}</strong></span><span>HTTP management<strong>{camera.management_http_url ? <a href={camera.management_http_url} target="_blank" rel="noreferrer">Open HTTP device endpoint</a> : 'Not configured'}</strong></span><span>HTTPS management<strong>{camera.management_https_url ? <a href={camera.management_https_url} target="_blank" rel="noreferrer">Open HTTPS device endpoint</a> : 'Not configured'}</strong></span><span>ONVIF status<strong>{camera.onvif_status.toUpperCase()}</strong></span><span>ONVIF endpoint<strong>{camera.onvif_xaddr ?? 'Not configured'}</strong></span></div></div></div></div>
}

function DeviceBehaviorPanel({ camera }: { camera: Camera }) {
  const [container, setContainer] = useState<HTMLElement | null>(null)
  const [device, setDevice] = useState<DeviceBehavior | null>(null)
  const [events, setEvents] = useState<DeviceEvent[]>([])
  const [hostname, setHostname] = useState('')
  const [ntpServer, setNtpServer] = useState('')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [restartDuration, setRestartDuration] = useState(2)
  const [working, setWorking] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [loadError, setLoadError] = useState('')

  useEffect(() => {
    setContainer(document.querySelector<HTMLElement>('.camera-modal .modal-details'))
    let mounted = true
    const load = async () => {
      try {
        const [deviceResponse, eventsResponse] = await Promise.all([
          fetch(`/api/devices/${encodeURIComponent(camera.id)}`),
          fetch(`/api/devices/${encodeURIComponent(camera.id)}/events`),
        ])
        if (!deviceResponse.ok) throw new Error('Device behavior controls are unavailable.')
        const nextDevice: DeviceBehavior = await deviceResponse.json()
        const nextEvents = eventsResponse.ok ? await eventsResponse.json() : []
        if (mounted) {
          setDevice(nextDevice)
          setHostname(String(nextDevice.settings.hostname ?? ''))
          setNtpServer(String(nextDevice.settings.ntp_server ?? ''))
          setEvents(Array.isArray(nextEvents) ? nextEvents : [])
        }
      } catch (cause) {
        if (mounted) setLoadError(cause instanceof Error ? cause.message : 'Device behavior controls are unavailable.')
      }
    }
    void load()
    return () => { mounted = false }
  }, [camera.id])

  async function mutate(path: string, method: 'PUT' | 'POST', body: object | undefined, success: string) {
    setWorking(true)
    setMessage('')
    setError('')
    try {
      const response = await fetch(`/api/devices/${encodeURIComponent(camera.id)}${path}`, {
        method,
        ...(body ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}),
      })
      const result = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(result.detail ?? 'Device update failed.')
      const nextDevice = result as DeviceBehavior
      setDevice(nextDevice)
      setHostname(String(nextDevice.settings.hostname ?? ''))
      setNtpServer(String(nextDevice.settings.ntp_server ?? ''))
      if (path === '/credentials') setPassword('')
      try {
        const eventsResponse = await fetch(`/api/devices/${encodeURIComponent(camera.id)}/events`)
        if (eventsResponse.ok) setEvents(await eventsResponse.json())
      } catch {
        // The mutation succeeded even if the follow-up event refresh is unavailable.
      }
      setMessage(success)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Device update failed.')
    } finally {
      setWorking(false)
    }
  }

  if (!container) return null
  return createPortal(<section className="behavior-panel" aria-label="Device behavior controls">
    <div className="behavior-heading"><div><span className="section-kicker">PHASE 5 / DEVICE BEHAVIOR</span><h3>Behavior controls</h3></div><span className={`tag ${device?.connected ? 'healthy' : 'neutral'}`}>{device?.status?.toUpperCase() ?? 'LOADING'}</span></div>
    {loadError && <p className="behavior-error" role="alert">{loadError}</p>}
    {device && <>
      <div className="behavior-grid">
        <label className="field-label">DEVICE PROFILE<select aria-label="Device profile" value={device.profile_id} disabled={working} onChange={event => void mutate('/profile', 'PUT', { profile_id: event.target.value }, 'Device profile updated.')}>
          {deviceProfiles.map(([id, label]) => <option value={id} key={id}>{label}</option>)}
        </select></label>
        <div className="behavior-credentials-state">Credential state<strong>{device.credential_configured ? `Configured · ${device.credential_username}` : 'Not configured'}</strong></div>
        <label className="field-label">HOSTNAME<input aria-label="Device hostname" value={hostname} onChange={event => setHostname(event.target.value)} disabled={working} /></label>
        <label className="field-label">NTP SERVER<input aria-label="NTP server" value={ntpServer} onChange={event => setNtpServer(event.target.value)} disabled={working} /></label>
      </div>
      <button className="device-action behavior-save" disabled={working || !hostname.trim() || !ntpServer.trim()} onClick={() => void mutate('/config', 'PUT', { hostname, ntp_server: ntpServer }, 'Device settings saved.')}>{working ? 'Saving…' : 'Save settings'}</button>
      <div className="behavior-services"><span className="field-label">SERVICES</span><div className="service-toggles">{serviceNames.map(service => <label key={service}><input type="checkbox" aria-label={`${service.toUpperCase()} service`} checked={Boolean(device.services[service])} disabled={working || Boolean(device.capabilities && !device.capabilities.includes(service))} onChange={event => void mutate('/services', 'PUT', { services: { ...device.services, [service]: event.target.checked } }, 'Services updated.')} />{service.toUpperCase()}</label>)}</div></div>
      <div className="behavior-grid credential-fields">
        <label className="field-label">NEW USERNAME<input aria-label="New credential username" autoComplete="off" value={username} onChange={event => setUsername(event.target.value)} disabled={working} /></label>
        <label className="field-label">NEW PASSWORD<input aria-label="New credential password" type="password" autoComplete="new-password" minLength={12} value={password} onChange={event => setPassword(event.target.value)} disabled={working} /></label>
      </div>
      <button className="device-action behavior-save" disabled={working || username.trim().length < 2 || password.length < 12} onClick={() => void mutate('/credentials', 'PUT', { username, password }, 'Device credentials rotated.')}>{working ? 'Updating…' : 'Rotate credentials'}</button>
      <div className="lifecycle-controls"><label className="field-label">RESTART SECONDS<input aria-label="Restart duration seconds" type="number" min={1} max={15} value={restartDuration} onChange={event => setRestartDuration(Math.min(15, Math.max(1, Number(event.target.value))))} disabled={working} /></label><button className="device-action" disabled={working || !device.connected} onClick={() => void mutate('/restart', 'POST', { duration_seconds: restartDuration }, 'Device restart requested.')}>Restart</button><button className="device-action" disabled={working} onClick={() => void mutate(`/network/${device.connected ? 'disconnect' : 'connect'}`, 'POST', undefined, device.connected ? 'Device disconnected.' : 'Device connected.')}>{device.connected ? 'Disconnect' : 'Connect'}</button></div>
      {message && <p className="behavior-message" role="status">{message}</p>}
      {error && <p className="behavior-error" role="alert">{error}</p>}
    </>}
    <div className="behavior-events"><div className="field-label">RECENT EVENTS</div>{events.length ? <ul>{events.slice(-8).reverse().map(event => <li key={event.id}><strong>{event.event_type.replace(/_/g, ' ')}</strong><time>{new Date(event.occurred_at).toLocaleString()}</time></li>)}</ul> : <p>{device ? 'No device events yet.' : 'Loading device events…'}</p>}</div>
  </section>, container)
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
  if (camera.rtsp_status === 'online' && camera.hls_url && !failed) return <><div className="camera-simulated-preview" role="img" aria-label={`${camera.id} simulated camera preview`}><span className="preview-scanline" /><span className="preview-badge">SIMULATED PREVIEW</span><span className="preview-camera"><span /></span><span className="preview-caption">CONNECTING TO LIVE VIDEO</span></div><video ref={video} className="camera-player" autoPlay muted playsInline aria-label={`${camera.id} RTSP-derived live video`} /></>
  if (camera.rtsp_status === 'online' && camera.hls_url && failed) return <div className="camera-simulated-preview" role="img" aria-label={`${camera.id} simulated camera preview`}><span className="preview-scanline" /><span className="preview-badge">SIMULATED PREVIEW</span><span className="preview-camera"><span /></span><span className="preview-caption">LIVE VIDEO UNAVAILABLE</span></div>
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
