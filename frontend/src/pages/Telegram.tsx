import { useState, useEffect, useRef } from 'react'
import { motion } from 'framer-motion'
import { SpotlightCard } from '@/components/ui/spotlight-card'
import { GlowingBorder } from '@/components/ui/glowing-border'
import { Meteors } from '@/components/ui/meteors'
import {
  Send, CheckCircle2, Loader2,
  Shield, Zap, ArrowRight, RefreshCw, XCircle,
  MessageCircle, BarChart3, Brain, ExternalLink
} from 'lucide-react'

const API_URL = import.meta.env.VITE_API_URL || '/api'

export default function Telegram() {
  const [status, setStatus] = useState<'loading' | 'bot_offline' | 'connected'>('loading')
  const [botUsername, setBotUsername] = useState<string | null>(null)
  const [botLink, setBotLink] = useState<string | null>(null)
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)

  const fetchStatus = async () => {
    try {
      const res = await fetch(`${API_URL}/telegram/status`)
      const data = await res.json()

      if (data.running) {
        setStatus('connected')
        setBotUsername(data.bot_username)
        setBotLink(data.bot_link)
      } else {
        setStatus('bot_offline')
        setBotUsername(null)
        setBotLink(null)
      }
    } catch {
      setStatus('bot_offline')
      setBotUsername(null)
      setBotLink(null)
    }
  }

  useEffect(() => {
    fetchStatus()
    pollRef.current = setInterval(fetchStatus, 5000)
    return () => {
      if (pollRef.current) clearInterval(pollRef.current)
    }
  }, [])

  // Stop polling once connected
  useEffect(() => {
    if (status === 'connected' && pollRef.current) {
      clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [status])

  const features = [
    {
      icon: BarChart3,
      title: 'Spending Alerts',
      desc: 'Get notified when you overspend on coffee, food, or shopping with detailed breakdowns',
    },
    {
      icon: MessageCircle,
      title: 'Chat Commands',
      desc: 'Send /balance, /spending, or /insights to get instant financial data',
    },
    {
      icon: Zap,
      title: 'Smart Notifications',
      desc: 'Proactive alerts when unusual spending patterns are detected',
    },
    {
      icon: Shield,
      title: 'Shariah Insights',
      desc: 'Receive Halal-compliant investment suggestions via chat',
    },
    {
      icon: Brain,
      title: 'AI Persona Analysis',
      desc: 'Understand your spending personality and get tailored tips',
    },
  ]

  const commands = [
    { cmd: '/start', desc: 'Welcome message & account setup' },
    { cmd: '/balance', desc: 'Income, expenses & investable surplus' },
    { cmd: '/spending', desc: 'Category breakdown + overspending alerts' },
    { cmd: '/insights', desc: 'AI-powered financial tips & persona' },
    { cmd: '/help', desc: 'Show all available commands' },
  ]

  return (
    <div className="space-y-6">
      {/* Header */}
      <motion.div
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex flex-col sm:flex-row sm:items-center justify-between gap-2"
      >
        <div>
          <h1 className="text-2xl font-bold text-[#EAF0FF]">Telegram Assistant</h1>
          <p className="text-[15px] text-[#9AA8D9] mt-1">
            Your personal financial assistant — track spending & get alerts on Telegram
          </p>
        </div>
      </motion.div>

      {/* Connection Card */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.1 }}
      >
        <GlowingBorder>
          <div className="p-6 relative overflow-hidden">
            <Meteors count={8} />
            <div className="relative z-10">
              <div className="flex items-start gap-6">
                {/* Left — Status */}
                <div className="flex-1">
                  <div className="flex items-center gap-3 mb-5">
                    <div className="w-12 h-12 rounded-xl bg-[#0088cc]/10 flex items-center justify-center">
                      <Send className="w-6 h-6 text-[#0088cc]" />
                    </div>
                    <div>
                      <h2 className="text-lg font-bold text-[#EAF0FF]">Telegram Bot</h2>
                      <p className="text-sm text-[#9AA8D9]">Connect via Telegram to receive financial alerts & manage your finances</p>
                    </div>
                  </div>

                  {/* Loading */}
                  {status === 'loading' && (
                    <div className="flex items-center gap-3 text-[#9AA8D9] py-6">
                      <Loader2 className="w-5 h-5 animate-spin text-[#0088cc]" />
                      <span className="text-[15px]">Checking bot status...</span>
                    </div>
                  )}

                  {/* Bot Offline */}
                  {status === 'bot_offline' && (
                    <div className="space-y-4">
                      <div className="flex items-center gap-2 px-3 py-2 bg-[#FF6B9A]/10 border border-[#FF6B9A]/20 rounded-lg">
                        <XCircle className="w-4 h-4 text-[#FF6B9A]" />
                        <span className="text-[15px] text-[#FF6B9A]">Bot is not running</span>
                      </div>
                      <div className="bg-[#0C1230] border border-[#283569] rounded-xl p-4">
                        <p className="text-sm text-[#9AA8D9] mb-2">To start the Telegram bot:</p>
                        <div className="space-y-2">
                          <div>
                            <p className="text-sm text-[#9AA8D9] mb-1">1. Create a bot via <a href="https://t.me/BotFather" target="_blank" rel="noopener noreferrer" className="text-[#0088cc] hover:underline">@BotFather</a> on Telegram</p>
                          </div>
                          <div>
                            <p className="text-sm text-[#9AA8D9] mb-1">2. Add the token to your <code className="text-[#67E8F9]">.env</code> file:</p>
                            <code className="block bg-[#050816] border border-[#283569] rounded-lg px-3 py-2 text-sm text-[#67E8F9] font-mono">
                              TELEGRAM_BOT_TOKEN=your_token_here
                            </code>
                          </div>
                          <div>
                            <p className="text-sm text-[#9AA8D9] mb-1">3. Restart the backend server:</p>
                            <code className="block bg-[#050816] border border-[#283569] rounded-lg px-3 py-2 text-sm text-[#67E8F9] font-mono">
                              uvicorn app.main:app --reload --port 8000
                            </code>
                          </div>
                        </div>
                      </div>
                      <button
                        onClick={fetchStatus}
                        className="flex items-center gap-2 px-4 py-2 bg-[#0C1230] border border-[#283569] text-[#9AA8D9] hover:text-[#EAF0FF] rounded-lg text-[15px] transition-all"
                      >
                        <RefreshCw className="w-3.5 h-3.5" />
                        Retry Connection
                      </button>
                    </div>
                  )}

                  {/* Connected */}
                  {status === 'connected' && (
                    <div className="space-y-4">
                      <div className="flex items-center gap-2 px-3 py-2 bg-[#0088cc]/10 border border-[#0088cc]/20 rounded-lg">
                        <CheckCircle2 className="w-4 h-4 text-[#0088cc]" />
                        <span className="text-[15px] text-[#0088cc] font-medium">
                          Bot is running{botUsername ? ` — @${botUsername}` : ''}
                        </span>
                      </div>
                      <p className="text-[15px] text-[#9AA8D9]">
                        Your Telegram bot is live! Open the bot and send <span className="text-[#67E8F9] font-medium">/start</span> to get started.
                        You'll receive spending alerts and can query your financial data anytime.
                      </p>
                      {botLink && (
                        <a
                          href={botLink}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-2 px-5 py-2.5 bg-[#0088cc] hover:bg-[#0088cc]/90 text-white rounded-lg text-sm font-medium transition-all shadow-lg shadow-[#0088cc]/20 hover:shadow-[#0088cc]/30"
                        >
                          <Send className="w-4 h-4" />
                          Open in Telegram
                          <ExternalLink className="w-3.5 h-3.5 opacity-70" />
                        </a>
                      )}
                    </div>
                  )}
                </div>

                {/* Right — Bot Icon or Connected Icon */}
                <div className="hidden md:flex flex-col items-center justify-center">
                  {status === 'connected' ? (
                    <div className="w-32 h-32 rounded-2xl bg-[#0088cc]/10 flex items-center justify-center animate-float">
                      <CheckCircle2 className="w-16 h-16 text-[#0088cc]" />
                    </div>
                  ) : (
                    <div className="w-32 h-32 rounded-2xl bg-[#0088cc]/10 flex items-center justify-center animate-float">
                      <Send className="w-12 h-12 text-[#0088cc]/50" />
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        </GlowingBorder>
      </motion.div>

      {/* Features Grid */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.2 }}
      >
        <h3 className="text-[15px] font-semibold text-[#A8B8FF] mb-3">What you can do</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {features.map((feat, i) => (
            <SpotlightCard key={i} spotlightColor="rgba(0, 136, 204, 0.06)">
              <div className="flex items-start gap-3">
                <div className="w-10 h-10 rounded-lg bg-[#0088cc]/10 flex items-center justify-center flex-shrink-0">
                  <feat.icon className="w-5 h-5 text-[#0088cc]" />
                </div>
                <div>
                  <h4 className="font-semibold text-[15px] text-[#EAF0FF] mb-1">{feat.title}</h4>
                  <p className="text-sm text-[#9AA8D9]">{feat.desc}</p>
                </div>
              </div>
            </SpotlightCard>
          ))}
        </div>
      </motion.div>

      {/* Commands Reference */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.3 }}
      >
        <SpotlightCard spotlightColor="rgba(0, 136, 204, 0.05)">
          <h3 className="text-[15px] font-semibold text-[#A8B8FF] mb-4">Available Commands</h3>
          <div className="space-y-2.5">
            {commands.map((cmd, i) => (
              <div key={i} className="flex flex-col sm:flex-row sm:items-center gap-1.5 sm:gap-3 group">
                <div className="flex items-center gap-2 sm:min-w-[120px]">
                  <Send className="w-3 h-3 text-[#0088cc]/50" />
                  <code className="text-[15px] font-mono text-[#0088cc] font-medium">{cmd.cmd}</code>
                </div>
                <ArrowRight className="hidden sm:block w-3 h-3 text-[#283569]" />
                <span className="text-sm text-[#9AA8D9]">{cmd.desc}</span>
              </div>
            ))}
          </div>
        </SpotlightCard>
      </motion.div>

      {/* How It Works */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.4 }}
      >
        <SpotlightCard spotlightColor="rgba(0, 136, 204, 0.04)">
          <h3 className="text-[15px] font-semibold text-[#A8B8FF] mb-4">How Spending Alerts Work</h3>
          <div className="space-y-3">
            <div className="flex items-start gap-3">
              <div className="w-7 h-7 rounded-full bg-[#0088cc]/10 flex items-center justify-center flex-shrink-0 text-xs font-bold text-[#0088cc]">1</div>
              <div>
                <p className="text-[15px] text-[#EAF0FF]">Your spending data is analyzed automatically</p>
                <p className="text-sm text-[#9AA8D9]">Categories: fixed, discretionary, and watery (reducible) expenses</p>
              </div>
            </div>
            <div className="flex items-start gap-3">
              <div className="w-7 h-7 rounded-full bg-[#0088cc]/10 flex items-center justify-center flex-shrink-0 text-xs font-bold text-[#0088cc]">2</div>
              <div>
                <p className="text-[15px] text-[#EAF0FF]">The bot identifies overspending patterns</p>
                <p className="text-sm text-[#9AA8D9]">E.g., "You spent PKR 15,000 on coffee this month — that's 40% above average!"</p>
              </div>
            </div>
            <div className="flex items-start gap-3">
              <div className="w-7 h-7 rounded-full bg-[#0088cc]/10 flex items-center justify-center flex-shrink-0 text-xs font-bold text-[#0088cc]">3</div>
              <div>
                <p className="text-[15px] text-[#EAF0FF]">Get personalized financial tips</p>
                <p className="text-sm text-[#9AA8D9]">AI persona analysis + actionable savings recommendations + monthly trends</p>
              </div>
            </div>
          </div>
        </SpotlightCard>
      </motion.div>
    </div>
  )
}
