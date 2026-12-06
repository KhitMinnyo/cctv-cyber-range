import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import App from './App'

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
    profile: number === 3 ? 'secure' : 'vulnerable',
    status: number === 12 ? 'offline' : 'online',
    recording: number % 2 === 0,
    motion: number % 3 === 0,
    stream_url: `/api/cameras/CAM-${String(number).padStart(2, '0')}/mjpeg`,
    rtsp_url: null,
    rtsp_status: 'not_configured',
    rtsp_requires_auth: number === 3 || number === 8 || number === 11,
  }
})

const overview = {
  total_cameras: 12,
  online_cameras: 11,
  offline_cameras: 1,
  recording_cameras: 6,
  network_mode: 'compatibility',
  network_status: 'dashboard-only',
  active_labs: null,
  vulnerable_profiles: 11,
  security_findings: null,
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => ({
    ok: true,
    json: async () => String(url).endsWith('/api/cameras') ? cameras : overview,
  })))
})

afterEach(() => {
  cleanup()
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
    expect(screen.getByText('This camera is offline.')).toBeInTheDocument()
  })
})
