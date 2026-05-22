import { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'

const NAV_ITEMS = [
  { to: '/', label: 'Ask', icon: '💬' },
  { to: '/documents', label: 'My Documents', icon: '📄' },
  { to: '/building', label: 'Building Lookup', icon: '🏢' },
  { to: '/sources', label: 'Source Library', icon: '📚' },
  { to: '/settings', label: 'Settings', icon: '⚙️' },
]

const STATUS_COLOR = {
  starting: 'bg-yellow-400',
  healthy: 'bg-green-400',
  crashed: 'bg-red-500',
}

const STATUS_LABEL = {
  starting: 'Loading...',
  healthy: 'Ready',
  crashed: 'Error',
}

export default function Layout() {
  const [sidecarStatus, setSidecarStatus] = useState<'starting' | 'healthy' | 'crashed'>('starting')

  useEffect(() => {
    window.api.on('sidecar:status', (status) => {
      setSidecarStatus(status as typeof sidecarStatus)
    })
  }, [])

  return (
    <div className="flex h-screen bg-white">
      <nav className="w-48 bg-gray-900 text-white flex flex-col py-4 shrink-0">
        <div className="px-4 mb-6">
          <h2 className="text-lg font-bold text-blue-400">Right</h2>
          <p className="text-xs text-gray-400">NYC Tenant Rights</p>
        </div>
        {NAV_ITEMS.map(item => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === '/'}
            className={({ isActive }) =>
              `flex items-center gap-3 px-4 py-2 text-sm transition-colors ${
                isActive
                  ? 'bg-blue-600 text-white'
                  : 'text-gray-300 hover:bg-gray-800'
              }`
            }
          >
            <span>{item.icon}</span>
            <span>{item.label}</span>
          </NavLink>
        ))}
        <div className="mt-auto px-4 pb-4 flex items-center gap-2">
          <div className={`w-2 h-2 rounded-full ${STATUS_COLOR[sidecarStatus]}`} />
          <span className="text-xs text-gray-400">{STATUS_LABEL[sidecarStatus]}</span>
        </div>
      </nav>

      <main className="flex-1 overflow-auto">
        <Outlet />
      </main>
    </div>
  )
}
