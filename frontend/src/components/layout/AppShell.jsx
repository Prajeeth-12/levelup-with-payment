import React, { useState, useEffect } from 'react'
import { NavLink, useNavigate, useLocation } from 'react-router-dom'
import {
  LayoutDashboard, Layers3, ListTodo,
  Award, SunMoon, Compass, Sparkles, User, ChevronLeft, Menu, LogOut, Network,
} from 'lucide-react'
import { signOut } from 'firebase/auth'
import { auth, getEffectiveUser } from '../../firebase'
import { useTheme } from '../../contexts/ThemeContext'
import { AIChatDrawer } from '../chat/AIChatDrawer'

// ─── Navigation config ───────────────────────────────────────────────────────
const NAV_MAIN = [
  { to: '/dashboard', label: 'Home',      icon: LayoutDashboard },
  { to: '/planner',   label: 'Planner',   icon: Compass },
  { to: '/tasks',     label: 'Tasks',     icon: ListTodo },
  { to: '/skills',    label: 'Skills',    icon: Layers3 },
  { to: '/graph',     label: 'Graph',     icon: Network },
  { to: '/portfolio', label: 'Portfolio', icon: Award },
]

const NAV_BOTTOM = [
  { to: '/profile', label: 'Account',  icon: User },
]

// ─── Mobile Bottom Bar (shown on <768px) ────────────────────────────────────
const MOBILE_TABS = [
  { to: '/dashboard', label: 'Home',      icon: LayoutDashboard },
  { to: '/planner',   label: 'Planner',   icon: Compass },
  { to: '/tasks',     label: 'Tasks',     icon: ListTodo },
  { to: '/skills',    label: 'Skills',    icon: Layers3 },
  { to: '/portfolio', label: 'Portfolio', icon: Award },
]

// ─── Sidebar NavItem ─────────────────────────────────────────────────────────
const SideNavItem = ({ item, collapsed }) => {
  const Icon = item.icon
  return (
    <NavLink
      to={item.to}
      title={collapsed ? item.label : undefined}
      className={({ isActive }) =>
        `flex items-center gap-3 px-3 py-2 rounded-2xl font-medium text-xs sm:text-sm transition-all ${
          isActive
            ? 'bg-card text-foreground font-semibold border border-border shadow-2xs'
            : 'text-muted-foreground hover:text-foreground hover:bg-secondary/70'
        } ${collapsed ? 'justify-center px-0 py-2.5' : ''}`
      }
    >
      <Icon className="shrink-0" style={{ width: 17, height: 17 }} />
      {!collapsed && <span className="tracking-tight">{item.label}</span>}
    </NavLink>
  )
}

// ─── AppShell ────────────────────────────────────────────────────────────────
export const AppShell = ({ children }) => {
  const navigate = useNavigate()
  const location = useLocation()
  const currentUser = getEffectiveUser()
  const { theme, toggleTheme } = useTheme()

  const [collapsed, setCollapsed]       = useState(() => {
    if (typeof window === 'undefined') return false
    return localStorage.getItem('levelup_sidebar_collapsed') === 'true'
  })
  const [mobileOpen, setMobileOpen]     = useState(false)
  const [scrolled, setScrolled]         = useState(false)
  const [chatOpen, setChatOpen]         = useState(() => {
    if (typeof window === 'undefined') return false
    return localStorage.getItem('levelup_ai_panel_open') === 'true'
  })
  const [panelWidth, setPanelWidth]     = useState(() => {
    if (typeof window === 'undefined') return 400
    const saved = Number(localStorage.getItem('levelup_ai_panel_width'))
    return Number.isFinite(saved) && saved >= 320 && saved <= 820 ? saved : 400
  })
  const [dockSide, setDockSide]         = useState(() => {
    if (typeof window === 'undefined') return 'right'
    return localStorage.getItem('levelup_ai_panel_side') === 'left' ? 'left' : 'right'
  })
  const [isResizing, setIsResizing]     = useState(false)
  const [isDesktop, setIsDesktop]       = useState(() =>
    typeof window !== 'undefined' ? window.matchMedia('(min-width: 1024px)').matches : true
  )

  useEffect(() => {
    try { localStorage.setItem('levelup_sidebar_collapsed', String(collapsed)) } catch {}
  }, [collapsed])

  const updateChatOpen = (nextOrUpdater) => {
    setChatOpen((prev) => {
      const next = typeof nextOrUpdater === 'function' ? nextOrUpdater(prev) : Boolean(nextOrUpdater)
      try { localStorage.setItem('levelup_ai_panel_open', String(next)) } catch {}
      return next
    })
  }

  useEffect(() => {
    try { localStorage.setItem('levelup_ai_panel_width', String(panelWidth)) } catch {}
  }, [panelWidth])

  useEffect(() => {
    try { localStorage.setItem('levelup_ai_panel_side', dockSide) } catch {}
  }, [dockSide])

  useEffect(() => {
    if (typeof window === 'undefined') return
    const mq = window.matchMedia('(min-width: 1024px)')
    const onChange = (e) => setIsDesktop(e.matches)
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])

  // Global Ctrl + / or Cmd + / shortcut to toggle AI Chatbot
  useEffect(() => {
    const handleKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && (e.key === '/' || e.key === '?')) {
        e.preventDefault()
        updateChatOpen((prev) => !prev)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [])

  const userEmail = currentUser?.email || ''
  const userName  = currentUser?.displayName || userEmail.split('@')[0] || 'Engineer'
  const userInit  = userName.charAt(0).toUpperCase()

  // Close mobile drawer on route change
  useEffect(() => { setMobileOpen(false) }, [location.pathname])

  // Shadow on scroll
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 4)
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  const handleLogout = async () => {
    await signOut(auth)
    navigate('/login')
  }

  const pagePathName = (() => {
    const map = {
      '/dashboard': 'home',
      '/planner':   'planner',
      '/tasks':     'tasks',
      '/skills':    'skills',
      '/graph':     'graph',
      '/portfolio': 'portfolio',
      '/profile':   'account',
    }
    return map[location.pathname] || location.pathname.replace('/', '') || 'home'
  })()

  return (
    <div className="app-shell bg-background min-h-screen">

      {/* ── Mobile Overlay ──────────────────────────────────────────────── */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/30 backdrop-blur-xs md:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* ── LevelUP Rail Sidebar ────────────────────────────────────────── */}
      <aside
        className={`app-sidebar
          ${collapsed ? 'collapsed' : ''}
          ${mobileOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'}
        `}
      >

        {/* Rail Header */}
        <div className={`flex items-center px-4 border-b border-border/80 shrink-0
          ${collapsed ? 'justify-center py-3' : 'justify-between py-3'}`}
          style={{ height: 'var(--topbar-h)' }}
        >
          {!collapsed && (
            <button
              onClick={() => navigate('/dashboard')}
              className="flex items-center gap-2 hover:opacity-90 transition-opacity"
            >
              <img src="/logo.png" alt="LevelUP" className="h-6 w-auto object-contain dark:hidden" />
              <img src="/logo-white.png" alt="LevelUP" className="h-6 w-auto object-contain hidden dark:block" />
            </button>
          )}

          {collapsed && (
            <div
              className="h-8 w-8 rounded-xl flex items-center justify-center cursor-pointer shadow-xs p-1 hover:bg-secondary transition-colors"
              onClick={() => navigate('/dashboard')}
              title="LevelUP"
            >
              <img src="/favicon.svg" alt="LevelUP" className="h-full w-full object-contain" />
            </div>
          )}

          {!collapsed && (
            <button
              onClick={() => setCollapsed(true)}
              className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors hidden lg:flex"
              title="Collapse sidebar"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* Action Button: New Session / New Task */}
        {!collapsed && (
          <div className="px-3 pt-3">
            <button
              onClick={() => navigate('/tasks')}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-3 rounded-2xl bg-secondary/80 hover:bg-secondary text-foreground text-xs font-bold border border-border transition-all shadow-2xs"
            >
              <span className="w-4 h-4 rounded-full bg-orange-500/20 text-orange-600 dark:text-orange-400 flex items-center justify-center font-bold text-xs">+</span>
              <span>New Task / Plan</span>
            </button>
          </div>
        )}

        {/* Rail Navigation Links */}
        <nav className="flex-1 overflow-y-auto py-3 px-3 space-y-1">
          {NAV_MAIN.map((item) => (
            <SideNavItem key={item.to} item={item} collapsed={collapsed} />
          ))}
        </nav>

        {/* Rail Footer */}
        <div className="px-3 pb-3 pt-2 border-t border-border/80 space-y-1.5">
          {NAV_BOTTOM.map((item) => (
            <SideNavItem key={item.to} item={item} collapsed={collapsed} />
          ))}

          <button
            onClick={handleLogout}
            title={collapsed ? 'Sign out' : undefined}
            className={`flex items-center gap-3 px-3 py-2 rounded-2xl text-xs font-medium text-destructive hover:bg-destructive/10 w-full text-left transition-colors ${
              collapsed ? 'justify-center px-0' : ''
            }`}
          >
            <LogOut style={{ width: 16, height: 16 }} className="shrink-0" />
            {!collapsed && <span>Sign out</span>}
          </button>
        </div>
      </aside>

      {/* ── Main Layout Column ───────────────────────────────────────────── */}
      <div
        className="flex flex-col flex-1 min-w-0 min-h-screen"
        style={{
          marginLeft:
            chatOpen && isDesktop && dockSide === 'left'
              ? `calc(${collapsed ? 'var(--sidebar-collapsed-w)' : 'var(--sidebar-w)'} + ${panelWidth}px)`
              : collapsed
                ? 'var(--sidebar-collapsed-w)'
                : 'var(--sidebar-w)',
          marginRight: chatOpen && isDesktop && dockSide === 'right' ? `${panelWidth}px` : '0px',
          transition: isResizing
            ? 'none'
            : 'margin-left 0.22s cubic-bezier(0.22, 1, 0.36, 1), margin-right 0.22s cubic-bezier(0.22, 1, 0.36, 1)',
        }}
      >

        {/* Topbar with Layrs Breadcrumb */}
        <header className={`sticky top-0 z-30 flex items-center justify-between px-4 sm:px-6 h-[3.75rem] bg-background/90 backdrop-blur-md border-b border-border ${scrolled ? 'shadow-2xs' : ''}`}>
          {/* Mobile menu toggle */}
          <button
            onClick={() => setMobileOpen(true)}
            className="p-2 rounded-lg text-muted-foreground hover:text-foreground md:hidden"
            aria-label="Open navigation"
          >
            <Menu className="w-5 h-5" />
          </button>

          {/* Expand sidebar (desktop, when collapsed) */}
          {collapsed && (
            <button
              onClick={() => setCollapsed(false)}
              className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-secondary hidden md:flex"
              title="Expand sidebar"
            >
              <Menu className="w-4 h-4" />
            </button>
          )}

          {/* Layrs Breadcrumbs */}
          <div className="flex-1 min-w-0 flex items-center gap-2 text-xs sm:text-sm font-medium">
            <span className="text-muted-foreground/60 cursor-pointer hover:text-foreground" onClick={() => navigate('/dashboard')}>
              home
            </span>
            {pagePathName !== 'home' && (
              <>
                <span className="text-muted-foreground/40 font-mono">/</span>
                <span className="font-bold text-foreground tracking-tight">
                  {pagePathName}
                </span>
              </>
            )}
          </div>

          {/* Right Controls */}
          <div className="flex items-center gap-2">
            {/* Ask AI Side Panel toggle */}
            <button
              onClick={() => updateChatOpen((prev) => !prev)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-bold transition-all ${
                chatOpen
                  ? 'bg-orange-600 text-white ring-2 ring-orange-500/30 shadow-xs'
                  : 'bg-orange-600 hover:bg-orange-700 text-white shadow-2xs'
              }`}
              title="Toggle AI Side Panel (Ctrl + /)"
              aria-pressed={chatOpen}
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>{chatOpen ? 'AI Panel' : 'Ask AI'}</span>
            </button>

            {/* Theme Toggle (Layrs Light / Dark) */}
            <button
              onClick={toggleTheme}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold text-muted-foreground bg-secondary/80 border border-border hover:text-foreground hover:bg-secondary transition-colors"
              title={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
            >
              <SunMoon className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">{theme === 'light' ? 'Light' : 'Dark'}</span>
            </button>

            {/* Avatar */}
            <button
              onClick={() => navigate('/profile')}
              className="w-8 h-8 rounded-full bg-secondary border border-border text-foreground font-bold text-xs flex items-center justify-center hover:border-orange-500/50 transition-colors"
              title={userName}
            >
              {userInit}
            </button>
          </div>
        </header>

        {/* Page Content Container */}
        <main className="flex-1 min-w-0 pb-20 md:pb-8">
          {children}
        </main>
      </div>

      {/* ── Mobile Bottom Bar ────────────────────────────────────────────── */}
      <nav className="mobile-bottom-bar md:hidden">
        {MOBILE_TABS.map((item) => {
          const Icon = item.icon
          const isActive = location.pathname === item.to
          return (
            <NavLink
              key={item.to}
              to={item.to}
              className={`mobile-nav-item ${isActive ? 'active' : ''}`}
            >
              <Icon style={{ width: 20, height: 20 }} />
              <span style={{ fontSize: '10px' }}>{item.label}</span>
            </NavLink>
          )
        })}
      </nav>

      {/* ── AI Side Panel (Movable & Resizable Chrome-Gemini style, Ctrl+/) ─ */}
      <AIChatDrawer
        isOpen={chatOpen}
        onClose={() => updateChatOpen(false)}
        currentRoute={location.pathname + location.search}
        pageName={pagePathName}
        panelWidth={panelWidth}
        onPanelWidthChange={setPanelWidth}
        dockSide={dockSide}
        onDockSideChange={setDockSide}
        sidebarOffset={collapsed ? 'var(--sidebar-collapsed-w)' : 'var(--sidebar-w)'}
        isDesktop={isDesktop}
        isResizing={isResizing}
        onResizingChange={setIsResizing}
      />
    </div>
  )
}

export default AppShell
