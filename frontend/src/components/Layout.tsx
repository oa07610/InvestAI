import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { cn } from '@/lib/utils'
import {
  LayoutDashboard, TrendingUp, Bot, Bell, Search, Settings, Brain,
  FileSpreadsheet, Send, MessageSquare, Menu, X
} from 'lucide-react'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import UploadCSV from '@/components/UploadCSV'
import { useApp } from '@/context/AppContext'

const NAV_ITEMS = [
  { path: '/', icon: LayoutDashboard, label: 'Dashboard' },
  { path: '/insights', icon: Brain, label: 'Analysis & Insights' },
  { path: '/invest', icon: TrendingUp, label: 'Invest' },
  { path: '/chat', icon: MessageSquare, label: 'AI Chat' },
  { path: '/telegram', icon: Send, label: 'Telegram' },
  { path: '/admin', icon: Settings, label: 'Admin' },
]

export default function Layout({ children }: { children: React.ReactNode }) {
  const location = useLocation()
  const { userId, switchDataSource } = useApp()
  const [showUploadModal, setShowUploadModal] = useState(false)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)

  const handleUploadComplete = async (uploadData: any) => {
    setShowUploadModal(false)
    const uploadUserId = uploadData.user_id || 1
    switchDataSource('csv', uploadUserId)
  }

  useEffect(() => {
    setMobileNavOpen(false)
  }, [location.pathname])

  return (
    <div className="min-h-screen bg-background flex font-sans text-foreground">
      {mobileNavOpen && (
        <button
          type="button"
          aria-label="Close navigation"
          onClick={() => setMobileNavOpen(false)}
          className="fixed inset-0 bg-black/60 z-[45] md:hidden"
        />
      )}

      {/* Sidebar */}
      <aside
        className={cn(
          'fixed left-0 top-0 h-screen w-[264px] bg-[#050816] border-r border-[#283569]/50 flex flex-col z-50 transition-transform duration-300 md:translate-x-0',
          mobileNavOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        {/* Logo Area */}
        <div className="px-5 py-6 mb-4 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#67E8F9]/15 flex items-center justify-center">
              <Bot className="w-6 h-6 text-[#67E8F9]" />
            </div>
            <span className="text-xl font-semibold tracking-tight text-[#EAF0FF]">
              Balance AI
            </span>
          </Link>
          <button
            type="button"
            onClick={() => setMobileNavOpen(false)}
            className="md:hidden w-9 h-9 rounded-lg border border-[#283569] text-[#9AA8D9] hover:text-[#EAF0FF] hover:border-[#67E8F9]/40 transition-colors flex items-center justify-center"
            aria-label="Close menu"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Navigation */}
        <nav className="flex-1 px-3 space-y-0.5">
          {NAV_ITEMS.map(({ path, icon: Icon, label }) => {
            const isActive = location.pathname === path
            return (
              <Link
                key={path}
                to={path}
                onClick={() => setMobileNavOpen(false)}
                className={cn(
                  'flex items-center gap-3 px-3.5 py-3 rounded-xl transition-all duration-200 group relative',
                  isActive
                    ? 'text-[#EAF0FF]'
                    : 'text-[#9AA8D9] hover:text-[#A8B8FF]'
                )}
              >
                {isActive && (
                  <div className="absolute left-0 top-1/2 -translate-y-1/2 w-[3px] h-6 rounded-full bg-[#67E8F9] shadow-[0_0_8px_rgba(103, 232, 249,0.5)]" />
                )}
                {isActive && (
                  <div className="absolute inset-0 rounded-xl bg-[#67E8F9]/8" />
                )}
                <Icon className={cn(
                  'w-5 h-5 relative z-10 transition-colors',
                  isActive ? 'text-[#67E8F9]' : 'text-[#9AA8D9] group-hover:text-[#67E8F9]/70'
                )} />
                <span className="text-[15px] relative z-10">{label}</span>
              </Link>
            )
          })}
        </nav>

        {/* Bottom Actions */}
        <div className="px-3 py-4 border-t border-[#283569]/50 space-y-1">
          {/* Upload CSV — always accessible */}
          <button
            onClick={() => setShowUploadModal(true)}
            className="flex items-center gap-3 px-3.5 py-3 w-full rounded-xl text-[#67E8F9] hover:bg-[#67E8F9]/10 transition-all duration-200 group"
          >
            <FileSpreadsheet className="w-5 h-5 group-hover:scale-110 transition-transform" />
            <span className="text-[15px] font-medium">Upload CSV</span>
          </button>

          <button className="flex items-center gap-3 px-3.5 py-3 w-full rounded-xl text-[#9AA8D9] hover:text-[#A8B8FF] transition-all duration-200">
            <Settings className="w-5 h-5" />
            <span className="text-[15px]">Settings</span>
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 md:ml-[264px] min-h-screen flex flex-col min-w-0">
        {/* Header */}
        <header className="h-[68px] flex items-center justify-between px-4 sm:px-6 md:px-10 sticky top-0 z-40 glass-surface border-b border-[#283569]/30">
          <div>
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              className="md:hidden w-10 h-10 rounded-xl bg-[#0C1230] border border-[#283569] flex items-center justify-center text-[#9AA8D9] hover:text-[#67E8F9] transition-colors"
              aria-label="Open menu"
            >
              <Menu className="w-[18px] h-[18px]" />
            </button>
          </div>

          <div className="flex items-center gap-2 sm:gap-3">
            <div className="relative hidden md:block">
              <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-[18px] h-[18px] text-[#9AA8D9]" />
              <input
                type="text"
                placeholder="Search..."
                className="pl-10 pr-4 py-2.5 rounded-xl bg-[#0C1230] border border-[#283569] text-[15px] text-[#EAF0FF] placeholder:text-[#9AA8D9] focus:outline-none focus:ring-1 focus:ring-[#67E8F9]/30 w-60 transition-all"
              />
            </div>

            <button className="w-9 h-9 sm:w-10 sm:h-10 rounded-xl bg-[#0C1230] border border-[#283569] flex items-center justify-center text-[#9AA8D9] hover:text-[#67E8F9] transition-colors relative">
              <Bell className="w-[18px] h-[18px]" />
              <span className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-[#FF6B9A]" />
            </button>

            <div className="w-9 h-9 sm:w-10 sm:h-10 rounded-xl bg-gradient-to-br from-[#67E8F9] to-[#7AA2FF] p-[2px] cursor-pointer">
              <div className="w-full h-full rounded-[7px] bg-[#0C1230] flex items-center justify-center overflow-hidden">
                <img src="https://api.dicebear.com/7.x/avataaars/svg?seed=Felix" alt="User" className="w-full h-full" />
              </div>
            </div>
          </div>
        </header>

        {/* Content */}
        <div className="flex-1 px-4 sm:px-6 md:px-10 py-5 sm:py-6 md:py-8 overflow-auto">
          {children}
        </div>
      </main>

      {/* Upload CSV Modal — accessible from any page */}
      <Dialog open={showUploadModal} onOpenChange={setShowUploadModal}>
        <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto bg-card border-border" aria-describedby={undefined}>
          <DialogTitle className="sr-only">Upload Bank Statement</DialogTitle>
          <UploadCSV
            userId={userId || undefined}
            onUploadComplete={handleUploadComplete}
            onCancel={() => setShowUploadModal(false)}
          />
        </DialogContent>
      </Dialog>
    </div>
  )
}
