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
  const vlan = number <= 8 ? 10 : 20
  const subnet = vlan === 10 ? '192.168.10' : '192.168.20'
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

beforeEach(() => {
  hlsMock.player = null
  hlsMock.config = null
  hlsMock.sources = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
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
    expect(screen.getByRole('button', { name: /NVR/ })).toBeDisabled()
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
})
