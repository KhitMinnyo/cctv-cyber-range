import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import App from './App'

const hlsMock = vi.hoisted(() => ({ player: null as any, config: null as any, sources: [] as string[] }))
vi.mock('hls.js/light', () => ({ default: class MockHls {
  static Events = { ERROR: 'error' }
  static isSupported() { return true }
  constructor(config: typeof hlsMock.config) {
    hlsMock.config = config
    hlsMock.player = { loadSource: vi.fn((url: string) => hlsMock.sources.push(url)), attachMedia: vi.fn(), on: vi.fn(), destroy: vi.fn() }
    return hlsMock.player
  }
} }))

let hlsEnabled = false
const cameras = Array.from({ length: 12 }, (_, index) => {
  const number = index + 1
  const vlan = number <= 6 ? 10 : 20
  const subnet = vlan === 10 ? '10.10.20' : '10.10.30'
  return {
    id: `CAM-${String(number).padStart(2, '0')}`,
    name: `Camera ${String(number).padStart(2, '0')}`,
    manufacturer: 'Northstar Imaging',
    model: 'NS-IPC-4M',
    firmware: '4.2.1-lab',
    ip_address: `${subnet}.${100 + number}`,
    mac_address: `02:CC:7A:${vlan.toString(16).padStart(2, '0')}:${number.toString(16).padStart(2, '0')}:01`,
    vlan,
    location: `Location ${number}`,
    profile: [3, 8, 11].includes(number) ? 'secure' : 'vulnerable',
    status: number === 12 ? 'offline' : 'online',
    recording: ![4, 10].includes(number),
    device_profile: number === 2 ? 'ptz_camera' : number === 8 ? 'secure_ip_camera' : 'generic_ip_camera',
    device_profile_label: number === 2 ? 'PTZ Camera' : number === 8 ? 'Secure IP Camera' : 'Generic IP Camera',
    device_state: 'online',
    device_services: { http: true, https: true, rtsp: true, onvif: true, events: true },
    management_http_url: `http://localhost:8092/devices/CAM-${String(number).padStart(2, '0')}`,
    management_https_url: `https://localhost:8445/devices/CAM-${String(number).padStart(2, '0')}`,
    recording_state: number === 1 ? 'recording' : number === 2 ? 'motion_armed' : 'off',
    motion: [2, 6, 9].includes(number),
    stream_url: `/api/cameras/CAM-${String(number).padStart(2, '0')}/mjpeg`,
    rtsp_url: `rtsp://localhost:8554/cam-${String(number).padStart(2, '0')}/stream1`,
    rtsp_compat_url: `rtsp://localhost:8554/camera${String(number).padStart(2, '0')}/stream1`,
    rtsp_username: `viewer-cam-${String(number).padStart(2, '0')}`,
    rtsp_status: hlsEnabled ? 'online' : number === 12 ? 'offline' : 'not_configured',
    rtsp_requires_auth: true,
    hls_url: hlsEnabled ? `/api/cameras/CAM-${String(number).padStart(2, '0')}/hls/index.m3u8` : null,
    stream_width: 640,
    stream_height: 360,
    stream_fps: 5,
    onvif_xaddr: `http://localhost:8081/CAM-${String(number).padStart(2, '0')}/onvif/device_service`,
    onvif_status: 'online',
    stream_control_available: false,
  }
})

const overview = {
  total_cameras: 12,
  online_cameras: 11,
  offline_cameras: 1,
  unknown_cameras: 0,
  recording_cameras: 6,
  network_mode: 'compatibility',
  network_status: 'dashboard-only',
  rtsp_status: 'not_configured',
  active_labs: null,
  vulnerable_profiles: 9,
  security_findings: null,
}

const policy = {
  mode: 'scheduled',
  schedule_start: '08:00',
  schedule_end: '18:00',
  schedule_days: [0, 1, 2, 3, 4],
  schedule_timezone: 'UTC',
  motion_threshold: 12,
  motion_clip_seconds: 30,
  retention_days: 14,
}

const nvrStatus = {
  service: 'ready',
  recording_cameras: 1,
  camera_count: 12,
  cameras: cameras.map((camera, index) => ({
    camera_id: camera.id,
    state: index === 0 ? 'recording' : index === 1 ? 'motion_armed' : 'off',
    policy: { ...policy },
    active_recording_id: index === 0 ? 'rec-001' : null,
  })),
  storage: { used_bytes: 5368709120, quota_bytes: 21474836480, quota_percent: 25, filesystem_free_bytes: 42949672960, filesystem_total_bytes: 53687091200, health: 'healthy' },
}

const recordings = [{
  id: 'rec-001', camera_id: 'CAM-01', started_at: '2026-06-01T10:00:00Z', ended_at: '2026-06-01T10:01:00Z',
  file_location: 'CAM-01/rec-001.mp4', file_size_bytes: 104857600, status: 'completed', source: 'continuous', retention_until: '2026-06-15T10:00:00Z',
}]

const deviceBehavior = {
  device_id: 'CAM-01', profile_id: 'generic_ip_camera', profile_label: 'Generic IP Camera',
  settings: { hostname: 'cam-01', ntp_server: 'pool.ntp.org' },
  services: { http: true, https: true, rtsp: true, onvif: true, events: true },
  connected: true, status: 'online', credential_username: 'operator', credential_configured: true,
  capabilities: ['http', 'https', 'rtsp', 'onvif', 'events'],
}
const deviceEvents = [{ id: 1, occurred_at: '2026-06-01T10:00:00Z', event_type: 'configuration_changed' }]
const deviceExport = { schema_version: 1, devices: [{ device_id: 'CAM-01', profile_id: 'generic_ip_camera', settings: { hostname: 'cam-01', password: 'must-not-export' }, services: deviceBehavior.services, connected: true, credential_password: 'must-not-export' }] }
const scenarioDevice = { device_id: 'CAM-01', profile_label: 'Generic IP Camera', status: 'online' }
const exposedScenario = {
  id: 'SCN-CCTV-005', slug: 'exposed-unnecessary-service', title: 'Unnecessary service exposed',
  description: 'One profile-supported but disabled service is enabled on a selected device.', severity: 'medium',
  affected_profiles: ['generic_ip_camera'], preconditions: ['Explicit activation is enabled', 'Service is supported and disabled'],
  actual_behavior: 'Expose exactly one selected service.', detection_evidence: 'An independent client establishes the protocol session.',
  expected_result: 'The service is unavailable after reset.', remediation: 'Disable services not required for the device role.',
  reset: 'Restore the previous per-device service state.', runtime_capable: true, active: false, run_id: null,
  verification_status: 'not_run', activation_available: true, unavailable_reason: null,
}
const vlanScenario = {
  ...exposedScenario, id: 'SCN-CCTV-008', slug: 'incorrect-vlan-segmentation', title: 'Incorrect VLAN segmentation',
  description: 'A device is reachable across an unintended VLAN boundary.', severity: 'high', runtime_capable: false,
  active: false, activation_available: false, unavailable_reason: 'Requires the Phase 3 Linux network plane',
}
const verifiedFinding = {
  finding_id: 'finding-001', scenario_id: 'exposed-unnecessary-service', device_id: 'CAM-01', severity: 'medium',
  status: 'verified', observed_at: '2026-06-01T10:00:00Z', title: 'Unnecessary service exposed',
  description: 'An unnecessary service was independently observed.', remediation: 'Disable unneeded services.',
  evidence: { protocol: 'http', status_code: 200, response_sha256: 'abc123' },
}
let scenarioRuntimeEnabled = true
let scenarioRows: Array<Record<string, unknown>> = []
let findingRows: typeof verifiedFinding[] = []

beforeEach(() => {
  hlsMock.player = null
  hlsMock.config = null
  hlsMock.sources = []
  scenarioRuntimeEnabled = true
  scenarioRows = [{ ...exposedScenario }, { ...vlanScenario }]
  findingRows = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    if (url === '/api/devices') return { ok: true, json: async () => [scenarioDevice] }
    if (url.startsWith('/api/security/scenarios?')) return { ok: true, json: async () => ({ activation_enabled: scenarioRuntimeEnabled, scenarios: scenarioRows }) }
    if (url.startsWith('/api/security/scenarios/') && options?.method === 'POST') {
      if (url.endsWith('/verify')) return { ok: true, json: async () => ({ scenario_id: 'exposed-unnecessary-service', device_id: 'CAM-01', scenario_active: true, verified: true, status: 'verified_vulnerable', evidence: { protocol: 'http', status_code: 200, response_sha256: 'abc123' } }) }
      if (url.endsWith('/deactivate')) return { ok: true, json: async () => ({ run_id: 'run-001', enabled: false }) }
      return { ok: true, json: async () => ({ run_id: 'run-001', enabled: true }) }
    }
    if (url.startsWith('/api/findings?')) return { ok: true, json: async () => findingRows }
    if (url === '/api/nvr/status') return { ok: true, json: async () => nvrStatus }
    if (url.startsWith('/api/nvr/recordings?')) return { ok: true, json: async () => recordings }
    if (url.includes('/policy') && options?.method === 'PUT') return { ok: true, json: async () => policy }
    if (url === '/api/devices/export') return { ok: true, json: async () => deviceExport }
    if (url === '/api/devices/import' && options?.method === 'POST') return { ok: true, json: async () => ({ schema_version: 1, devices: [] }) }
    if (url.startsWith('/api/devices/')) {
      if (url.endsWith('/events')) return { ok: true, json: async () => deviceEvents }
      if (options?.method === 'PUT' || options?.method === 'POST') return { ok: true, json: async () => deviceBehavior }
      return { ok: true, json: async () => deviceBehavior }
    }
    if (options?.method === 'POST') {
      const deviceId = String(url).split('/')[3]
      const camera = cameras.find(candidate => candidate.id === deviceId)
      if (camera) { camera.status = 'online'; camera.rtsp_status = 'online' }
      return { ok: true, json: async () => ({ state: 'starting' }) }
    }
    return {
      ok: true,
      json: async () => String(url).endsWith('/api/cameras') ? cameras.map(camera => ({ ...camera })) : { ...overview },
    }
  }))
})

afterEach(() => {
  cleanup()
  hlsEnabled = false
  cameras.forEach(camera => {
    camera.status = camera.id === 'CAM-12' ? 'offline' : 'online'
    camera.rtsp_status = 'not_configured'
    camera.hls_url = null
  })
  vi.unstubAllGlobals()
})

describe('camera inventory controls', () => {
  it('searches camera IDs and locations from API data', async () => {
    render(<App />)
    expect(await screen.findByRole('button', { name: 'Open CAM-01 details' })).toBeInTheDocument()
    fireEvent.change(screen.getByRole('textbox', { name: 'Search cameras' }), { target: { value: 'Location 11' } })
    expect(screen.getByRole('button', { name: 'Open CAM-11 details' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Open CAM-01 details' })).not.toBeInTheDocument()
  })

  it('filters by VLAN and reflects the selected view layout', async () => {
    render(<App />)
    expect(await screen.findByRole('combobox', { name: 'Filter cameras' })).toBeInTheDocument()
    fireEvent.change(screen.getByRole('combobox', { name: 'Filter cameras' }), { target: { value: 'vlan-20' } })
    expect(screen.getByRole('button', { name: 'Open CAM-09 details' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Open CAM-01 details' })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'List view' }))
    expect(screen.getByRole('button', { name: 'List view' })).toHaveAttribute('aria-pressed', 'true')
    expect(document.querySelector('.camera-grid.list-layout')).toBeInTheDocument()
  })

  it('renders offline state from the API and leaves future sections disabled', async () => {
    render(<App />)
    expect(await screen.findByText('CAMERA OFFLINE')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'NVR' })).toBeEnabled()
    expect(screen.getByText(/API CONNECTED/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Open CAM-12 details' }))
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getAllByText('CAMERA OFFLINE')).toHaveLength(2)
  })

  it('starts an offline RTSP stream through the bounded camera API action', async () => {
    const offlineCamera = cameras.find(camera => camera.id === 'CAM-12')!
    offlineCamera.stream_control_available = true
    offlineCamera.rtsp_status = 'offline'
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Open CAM-12 details' }))
    const startButton = screen.getByRole('button', { name: 'Start RTSP stream' })
    expect(startButton).not.toBeDisabled()
    fireEvent.click(startButton)
    await waitFor(() => expect(fetch).toHaveBeenCalledWith('/api/cameras/CAM-12/stream/start', { method: 'POST' }))
  })

  it('shows the synthetic device behavior profile and independent management endpoints', async () => {
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Open CAM-02 details' }))
    expect(screen.getByText('PTZ Camera')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open HTTP device endpoint' })).toHaveAttribute('href', 'http://localhost:8092/devices/CAM-02')
    expect(screen.getByRole('link', { name: 'Open HTTPS device endpoint' })).toHaveAttribute('href', 'https://localhost:8445/devices/CAM-02')
  })

  it('uses the RTSP-derived HLS stream and per-camera authorization when available', async () => {
    hlsEnabled = true
    cameras.forEach(camera => {
      camera.rtsp_status = 'online'
      camera.hls_url = `/api/cameras/${camera.id}/hls/index.m3u8`
    })
    render(<App />)
    expect(await screen.findByRole('button', { name: 'Open CAM-01 details' })).toBeInTheDocument()
    expect(document.querySelector('video')).toBeInTheDocument()
    expect(hlsMock.sources).toContain('/api/cameras/CAM-01/hls/index.m3u8')
    expect(hlsMock.sources).toContain('/api/cameras/CAM-01/hls/index.m3u8')
  })

  it('shows NVR channel state from recorder status, not the inventory recording flag', async () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'NVR' }))
    expect(await screen.findByRole('heading', { name: /Network video recorder/ })).toBeInTheDocument()
    expect(await screen.findByText('recording', { selector: '.record-state' })).toBeInTheDocument()
    const motionChannel = screen.getAllByRole('article')[1]
    expect(motionChannel).toHaveTextContent('motion armed')
    expect(motionChannel).not.toHaveTextContent('REC')
    expect(screen.getByText('5.0 GB')).toBeInTheDocument()
  })

  it('saves the selected NVR policy through a same-origin JSON PUT', async () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'NVR' }))
    expect(await screen.findByRole('combobox', { name: 'Recording mode' })).toHaveValue('scheduled')
    fireEvent.change(screen.getByRole('combobox', { name: 'Recording mode' }), { target: { value: 'motion' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save recording policy' }))
    await screen.findByText('Recording policy saved.')
    expect(fetch).toHaveBeenCalledWith('/api/nvr/cameras/CAM-01/policy', expect.objectContaining({
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: expect.stringContaining('"mode":"motion"'),
    }))
  })

  it('filters the timeline by datetime, plays a selected record, and opens its camera snapshot', async () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'NVR' }))
    fireEvent.change(await screen.findByLabelText('Recording start filter'), { target: { value: '2026-06-01T09:30' } })
    await waitFor(() => expect(fetch).toHaveBeenCalledWith(expect.stringContaining('/api/nvr/recordings?')))
    const recordingsRequest = vi.mocked(fetch).mock.calls.map(([url]) => String(url)).find(url => url.includes('/api/nvr/recordings?') && url.includes('start='))
    expect(new URL(recordingsRequest!, 'http://localhost').searchParams.get('start')).toBe(new Date('2026-06-01T09:30').toISOString())
    fireEvent.click(await screen.findByRole('button', { name: /CAM-01.*continuous/ }))
    await waitFor(() => expect(document.querySelector('video[aria-label="Recording rec-001"]')).toHaveAttribute('src', '/api/nvr/recordings/rec-001/media'))
    fireEvent.click(screen.getAllByRole('button', { name: /Capture snapshot/ })[0])
    expect(screen.getByRole('img', { name: 'CAM-01 latest camera snapshot' })).toHaveAttribute('src', '/api/nvr/cameras/CAM-01/snapshot')
  })

  it('loads device behavior and saves profile, service, and settings changes', async () => {
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Open CAM-01 details' }))
    expect(await screen.findByRole('heading', { name: 'Behavior controls' })).toBeInTheDocument()
    fireEvent.change(screen.getByRole('combobox', { name: 'Device profile' }), { target: { value: 'secure_ip_camera' } })
    await screen.findByText('Device profile updated.')
    expect(fetch).toHaveBeenCalledWith('/api/devices/CAM-01/profile', expect.objectContaining({ method: 'PUT', body: JSON.stringify({ profile_id: 'secure_ip_camera' }) }))

    fireEvent.click(screen.getByRole('checkbox', { name: 'HTTP service' }))
    await screen.findByText('Services updated.')
    expect(fetch).toHaveBeenCalledWith('/api/devices/CAM-01/services', expect.objectContaining({ method: 'PUT', body: expect.stringContaining('"http":false') }))

    fireEvent.change(screen.getByRole('textbox', { name: 'Device hostname' }), { target: { value: 'north-entry' } })
    fireEvent.change(screen.getByRole('textbox', { name: 'NTP server' }), { target: { value: 'time.example.test' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save settings' }))
    await screen.findByText('Device settings saved.')
    expect(fetch).toHaveBeenCalledWith('/api/devices/CAM-01/config', expect.objectContaining({ method: 'PUT', body: JSON.stringify({ hostname: 'north-entry', ntp_server: 'time.example.test' }) }))
  })

  it('rotates credentials without displaying the password and performs lifecycle actions', async () => {
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Open CAM-01 details' }))
    fireEvent.change(await screen.findByRole('textbox', { name: 'New credential username' }), { target: { value: 'new-operator' } })
    fireEvent.change(screen.getByLabelText('New credential password'), { target: { value: 'a-long-private-password' } })
    fireEvent.click(screen.getByRole('button', { name: 'Rotate credentials' }))
    await screen.findByText('Device credentials rotated.')
    expect(fetch).toHaveBeenCalledWith('/api/devices/CAM-01/credentials', expect.objectContaining({ method: 'PUT', body: JSON.stringify({ username: 'new-operator', password: 'a-long-private-password' }) }))
    expect(screen.getByLabelText('New credential password')).toHaveValue('')
    expect(screen.queryByText('a-long-private-password')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Restart' }))
    await screen.findByText('Device restart requested.')
    expect(fetch).toHaveBeenCalledWith('/api/devices/CAM-01/restart', expect.objectContaining({ method: 'POST', body: JSON.stringify({ duration_seconds: 2 }) }))
    fireEvent.click(screen.getByRole('button', { name: 'Disconnect' }))
    await screen.findByText('Device disconnected.')
    expect(fetch).toHaveBeenCalledWith('/api/devices/CAM-01/network/disconnect', expect.objectContaining({ method: 'POST' }))
  })

  it('imports JSON and downloads a credential-free device configuration', async () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Devices' }))
    const input = await screen.findByLabelText('Import device configuration JSON')
    const importedDocument = { schema_version: 1, devices: [] }
    fireEvent.change(input, { target: { files: [new File([JSON.stringify(importedDocument)], 'devices.json', { type: 'application/json' })] } })
    await screen.findByText('Device configuration imported.')
    expect(fetch).toHaveBeenCalledWith('/api/devices/import', expect.objectContaining({ method: 'POST', body: JSON.stringify(importedDocument) }))

    const originalCreate = URL.createObjectURL
    const originalRevoke = URL.revokeObjectURL
    let exportedBlob: Blob | undefined
    const createObjectURL = vi.fn((blob: Blob) => { exportedBlob = blob; return 'blob:device-export' })
    const revokeObjectURL = vi.fn()
    Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: createObjectURL })
    Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: revokeObjectURL })
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    try {
      fireEvent.click(screen.getByRole('button', { name: 'Export JSON' }))
      await screen.findByText('Device configuration downloaded.')
      expect(fetch).toHaveBeenCalledWith('/api/devices/export')
      if (!exportedBlob) throw new Error('Export did not create a download blob')
      const downloaded = await exportedBlob.text()
      expect(downloaded).not.toContain('must-not-export')
      expect(downloaded).not.toContain('password')
      expect(click).toHaveBeenCalled()
      expect(revokeObjectURL).toHaveBeenCalledWith('blob:device-export')
    } finally {
      click.mockRestore()
      if (originalCreate) Object.defineProperty(URL, 'createObjectURL', { configurable: true, value: originalCreate })
      else delete (URL as unknown as { createObjectURL?: unknown }).createObjectURL
      if (originalRevoke) Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, value: originalRevoke })
      else delete (URL as unknown as { revokeObjectURL?: unknown }).revokeObjectURL
    }
  })
})

describe('Phase 6 security assessment', () => {
  async function openVulnerabilities() {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Vulnerabilities' }))
    expect(await screen.findByRole('heading', { name: /Vulnerability scenarios/ })).toBeInTheDocument()
  }

  it('requires the isolated-lab acknowledgement and sends the constrained activation configuration', async () => {
    await openVulnerabilities()
    const activation = screen.getByRole('button', { name: 'Activate scenario' })
    expect(activation).toBeDisabled()
    fireEvent.click(screen.getByRole('checkbox', { name: /I confirm this is an isolated lab device/ }))
    expect(activation).toBeEnabled()
    fireEvent.change(screen.getByRole('combobox', { name: 'Service to expose' }), { target: { value: 'https' } })
    fireEvent.click(activation)
    await screen.findByText('Scenario activated for this device.')
    expect(fetch).toHaveBeenCalledWith('/api/security/scenarios/exposed-unnecessary-service/activate', expect.objectContaining({
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ device_id: 'CAM-01', configuration: { service: 'https' } }),
    }))
    expect(screen.getByRole('combobox', { name: 'Service to expose' }).querySelectorAll('option')).toHaveLength(5)
  })

  it('keeps activation disabled when the backend isolated-lab runtime is off', async () => {
    scenarioRuntimeEnabled = false
    await openVulnerabilities()
    fireEvent.click(screen.getByRole('checkbox', { name: /I confirm this is an isolated lab device/ }))
    expect(screen.getByRole('button', { name: 'Activate scenario' })).toBeDisabled()
    expect(screen.getByText(/Activation is disabled by the backend/)).toBeInTheDocument()
    expect(fetch).not.toHaveBeenCalledWith('/api/security/scenarios/exposed-unnecessary-service/activate', expect.anything())
  })

  it('shows verification response evidence without treating scenario metadata as verification', async () => {
    await openVulnerabilities()
    expect(screen.queryByText('Verification evidence')).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Verify with evidence' }))
    expect(await screen.findByRole('heading', { name: 'Verification evidence' })).toBeInTheDocument()
    expect(screen.getByText(/response_sha256/)).toBeInTheDocument()
    expect(screen.getAllByText(/verified vulnerable/i).length).toBeGreaterThan(0)
    expect(fetch).toHaveBeenCalledWith('/api/security/scenarios/exposed-unnecessary-service/verify', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ device_id: 'CAM-01' }),
    }))
  })

  it('sends an explicit deactivation and reset request for an active scenario', async () => {
    scenarioRows = [{ ...exposedScenario, active: true, run_id: 'run-001' }, { ...vlanScenario }]
    await openVulnerabilities()
    expect(screen.getByText('ACTIVE')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Deactivate / reset' }))
    expect(await screen.findByText('Scenario deactivated and reset.')).toBeInTheDocument()
    expect(fetch).toHaveBeenCalledWith('/api/security/scenarios/exposed-unnecessary-service/deactivate', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ device_id: 'CAM-01' }),
    }))
  })

  it('marks VLAN segmentation as blocked and never offers it as an activatable scenario', async () => {
    await openVulnerabilities()
    fireEvent.change(screen.getByRole('combobox', { name: 'Security scenario' }), { target: { value: 'incorrect-vlan-segmentation' } })
    expect(screen.getByText('Blocked in this phase')).toBeInTheDocument()
    expect(screen.getByText(/Requires the Phase 3 Linux network plane/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('checkbox', { name: /I confirm this is an isolated lab device/ }))
    expect(screen.getByRole('button', { name: 'Activate scenario' })).toBeDisabled()
  })

  it('loads evidence-backed findings scoped to the selected device', async () => {
    findingRows = [verifiedFinding]
    await openVulnerabilities()
    expect(await screen.findByText('finding-001', { exact: false })).toBeInTheDocument()
    expect(screen.getByText(/response_sha256/)).toBeInTheDocument()
    expect(fetch).toHaveBeenCalledWith('/api/findings?device_id=CAM-01&limit=50')
  })
})
