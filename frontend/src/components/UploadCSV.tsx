import { useState, useRef } from 'react'
import { Upload, FileSpreadsheet, FileText, X, CheckCircle, AlertCircle, Loader2, Sparkles, Brain, TrendingUp, TrendingDown, ArrowLeftRight, Tag } from 'lucide-react'
import { Card } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { uploadApi } from '@/api/upload'
import { motion, AnimatePresence } from 'framer-motion'

interface UploadCSVProps {
  userId?: number
  onUploadComplete: (data: any) => void
  onCancel: () => void
}

type FileType = 'csv' | 'pdf' | null

interface AIResult {
  message: string
  transaction_count: number
  date_range: string
  currency: string
  total_income: number
  total_expenses: number
  total_transfers: number
  category_summary: Record<string, number>
  sample_transactions: {
    date: string
    name: string
    amount: number
    category: string
    spending_type: string
    direction: string
  }[]
}

// Spending type colours
const SPENDING_COLORS: Record<string, string> = {
  income: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30',
  fixed: 'bg-blue-500/20 text-blue-400 border-blue-500/30',
  discretionary: 'bg-amber-500/20 text-amber-400 border-amber-500/30',
  watery: 'bg-rose-500/20 text-rose-400 border-rose-500/30',
  transfer: 'bg-slate-500/20 text-slate-400 border-slate-500/30',
}

const DIRECTION_ICON: Record<string, typeof TrendingUp> = {
  income: TrendingUp,
  expense: TrendingDown,
  transfer: ArrowLeftRight,
}

export default function UploadCSV({ userId, onUploadComplete, onCancel }: UploadCSVProps) {
  const [file, setFile] = useState<File | null>(null)
  const [fileType, setFileType] = useState<FileType>(null)
  const [dragActive, setDragActive] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [preview, setPreview] = useState<any>(null)
  const [aiResult, setAiResult] = useState<AIResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true)
    } else if (e.type === "dragleave") {
      setDragActive(false)
    }
  }

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault()
    e.stopPropagation()
    setDragActive(false)

    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      await handleFileSelect(e.dataTransfer.files[0])
    }
  }

  const handleFileInput = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      await handleFileSelect(e.target.files[0])
    }
  }

  const handleFileSelect = async (selectedFile: File) => {
    setError(null)
    setPreview(null)
    setAiResult(null)

    const name = selectedFile.name.toLowerCase()
    const isCSV = name.endsWith('.csv')
    const isPDF = name.endsWith('.pdf')

    if (!isCSV && !isPDF) {
      setError('Please upload a CSV or PDF file')
      return
    }

    if (selectedFile.size > 10 * 1024 * 1024) {
      setError('File size must be less than 10MB')
      return
    }

    setFile(selectedFile)
    setFileType(isCSV ? 'csv' : 'pdf')

    // Get lightweight preview
    try {
      if (isCSV) {
        const response = await uploadApi.previewCSV(selectedFile)
        setPreview(response.data)
      } else {
        const response = await uploadApi.previewPDF(selectedFile)
        setPreview(response.data)
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || `Failed to preview ${isCSV ? 'CSV' : 'PDF'} file`)
      setFile(null)
      setFileType(null)
    }
  }

  const handleUpload = async () => {
    if (!file || !fileType) return

    setUploading(true)
    setError(null)

    try {
      let response
      if (fileType === 'csv') {
        response = await uploadApi.uploadCSV(file, userId)
      } else {
        response = await uploadApi.uploadPDF(file, userId)
      }
      setAiResult(response.data)
    } catch (err: any) {
      if (err.code === 'ECONNABORTED' || err.message?.includes('timeout')) {
        setError('Request timed out. Wait 30s and check status before retrying to avoid duplicate AI charges.')
      } else {
        setError(err.response?.data?.detail || err.message || `Failed to upload ${fileType.toUpperCase()} file`)
      }
    } finally {
      setUploading(false)
    }
  }

  const handleConfirm = () => {
    if (aiResult) {
      onUploadComplete(aiResult)
    }
  }

  const handleRemoveFile = () => {
    setFile(null)
    setFileType(null)
    setPreview(null)
    setAiResult(null)
    setError(null)
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
    }
  }

  const FileIcon = fileType === 'pdf' ? FileText : FileSpreadsheet

  // -----------------------------------------------------------------------
  // Render: AI result screen
  // -----------------------------------------------------------------------
  if (aiResult) {
    const topCategories = Object.entries(aiResult.category_summary)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 12)

    return (
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        className="space-y-5"
      >
        {/* Header */}
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-xl bg-emerald-500/20 flex items-center justify-center">
            <Brain className="w-6 h-6 text-emerald-400" />
          </div>
          <div>
            <h2 className="text-2xl font-bold">AI Parsing Complete</h2>
            <p className="text-muted-foreground text-sm">{aiResult.message}</p>
          </div>
        </div>

        {/* Stats row */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[
            { label: 'Transactions', value: aiResult.transaction_count, icon: Tag, color: 'text-primary' },
            { label: 'Income', value: aiResult.total_income, icon: TrendingUp, color: 'text-emerald-400' },
            { label: 'Expenses', value: aiResult.total_expenses, icon: TrendingDown, color: 'text-rose-400' },
            { label: 'Transfers', value: aiResult.total_transfers, icon: ArrowLeftRight, color: 'text-slate-400' },
          ].map((s) => (
            <Card key={s.label} className="p-4 bg-card/50 border-white/5">
              <div className="flex items-center gap-2 mb-1">
                <s.icon className={`w-4 h-4 ${s.color}`} />
                <span className="text-xs text-muted-foreground">{s.label}</span>
              </div>
              <p className="text-2xl font-bold">{s.value}</p>
            </Card>
          ))}
        </div>

        {/* Currency & date range */}
        <div className="flex flex-wrap gap-2">
          <Badge variant="secondary" className="bg-primary/10 text-primary border-primary/20">
            {aiResult.currency}
          </Badge>
          <Badge variant="secondary" className="bg-white/5 text-muted-foreground border-white/10">
            {aiResult.date_range}
          </Badge>
        </div>

        {/* Category breakdown */}
        {topCategories.length > 0 && (
          <Card className="p-5 bg-card/50 border-white/5 space-y-3">
            <p className="text-sm font-semibold flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-primary" />
              AI Category Breakdown
            </p>
            <div className="flex flex-wrap gap-2">
              {topCategories.map(([cat, count]) => (
                <Badge key={cat} variant="outline" className="text-xs capitalize bg-white/5 border-white/10">
                  {cat.replace(/_/g, ' ')} <span className="ml-1 text-primary font-bold">{count}</span>
                </Badge>
              ))}
            </div>
          </Card>
        )}

        {/* Sample transactions */}
        {aiResult.sample_transactions.length > 0 && (
          <Card className="p-5 bg-card/50 border-white/5 space-y-3">
            <p className="text-sm font-semibold">Sample Categorised Transactions</p>
            <div className="border border-white/5 rounded-lg overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-white/5">
                    <tr>
                      <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Date</th>
                      <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Name</th>
                      <th className="px-3 py-2 text-right text-xs font-medium text-muted-foreground">Amount</th>
                      <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Category</th>
                      <th className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">Type</th>
                    </tr>
                  </thead>
                  <tbody>
                    {aiResult.sample_transactions.map((txn, i) => {
                      const DirIcon = DIRECTION_ICON[txn.direction] || TrendingDown
                      const spColor = SPENDING_COLORS[txn.spending_type] || SPENDING_COLORS.watery
                      return (
                        <tr key={i} className="border-t border-white/5 hover:bg-white/[0.02]">
                          <td className="px-3 py-2 text-muted-foreground text-xs whitespace-nowrap">{txn.date}</td>
                          <td className="px-3 py-2 font-medium text-xs max-w-[180px] truncate">{txn.name}</td>
                          <td className="px-3 py-2 text-right font-mono text-xs whitespace-nowrap">
                            <span className={txn.direction === 'income' ? 'text-emerald-400' : txn.direction === 'transfer' ? 'text-slate-400' : 'text-rose-400'}>
                              {txn.direction === 'income' ? '+' : txn.direction === 'transfer' ? '' : '-'}
                              {txn.amount.toLocaleString(undefined, { minimumFractionDigits: 2 })}
                            </span>
                          </td>
                          <td className="px-3 py-2">
                            <span className="text-xs capitalize text-muted-foreground">{txn.category.replace(/_/g, ' ')}</span>
                          </td>
                          <td className="px-3 py-2">
                            <Badge variant="outline" className={`text-[10px] px-1.5 py-0 ${spColor}`}>
                              <DirIcon className="w-3 h-3 mr-0.5" />
                              {txn.spending_type}
                            </Badge>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          </Card>
        )}

        {/* Actions */}
        <div className="flex items-center gap-3">
          <Button onClick={handleConfirm} className="flex-1">
            <CheckCircle className="w-4 h-4 mr-2" />
            Confirm & Analyze Spending
          </Button>
          <Button variant="outline" onClick={handleRemoveFile}>
            Upload Different File
          </Button>
        </div>
      </motion.div>
    )
  }

  // -----------------------------------------------------------------------
  // Render: Upload / Preview screen
  // -----------------------------------------------------------------------
  return (
    <div className="space-y-4">
      {/* Title */}
      <div>
        <h2 className="text-2xl font-bold">Upload Bank Statement</h2>
        <p className="text-muted-foreground mt-1 text-sm">
          Upload your bank statement as CSV or PDF — our AI handles any format & categorises every transaction
        </p>
      </div>

      {/* Upload Area */}
      <AnimatePresence>
        {!file && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <Card
              className={`p-8 border-2 border-dashed transition-all cursor-pointer ${
                dragActive
                  ? 'border-primary bg-primary/5'
                  : 'border-white/10 hover:border-primary/50 hover:bg-white/[0.02]'
              }`}
              onDragEnter={handleDrag}
              onDragLeave={handleDrag}
              onDragOver={handleDrag}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
            >
              <div className="flex flex-col items-center justify-center text-center space-y-4">
                <div className="w-16 h-16 rounded-full bg-primary/10 flex items-center justify-center">
                  <Upload className="w-8 h-8 text-primary" />
                </div>
                <div>
                  <p className="text-lg font-semibold mb-1">
                    Drag and drop your bank statement
                  </p>
                  <p className="text-sm text-muted-foreground">
                    or click to browse files
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="secondary" className="text-xs bg-white/5 border-white/10">CSV</Badge>
                  <Badge variant="secondary" className="text-xs bg-white/5 border-white/10">PDF</Badge>
                  <span className="text-xs text-muted-foreground">Max 10MB</span>
                </div>
                <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                  <Brain className="w-3.5 h-3.5 text-primary" />
                  Gemini Flash reads any format & smart-categorises transactions
                </div>
              </div>
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,.pdf"
                onChange={handleFileInput}
                className="hidden"
              />
            </Card>
          </motion.div>
        )}
      </AnimatePresence>

      {/* File Preview — CSV */}
      {file && preview && fileType === 'csv' && !uploading && (
        <Card className="p-6 space-y-4 bg-card/50 border-white/5">
          <div className="flex items-start justify-between">
            <div className="flex items-center gap-3">
              <div className="w-12 h-12 rounded-lg bg-emerald-500/10 flex items-center justify-center">
                <FileSpreadsheet className="w-6 h-6 text-emerald-400" />
              </div>
              <div>
                <p className="font-semibold">{file.name}</p>
                <p className="text-sm text-muted-foreground">
                  {(file.size / 1024).toFixed(1)} KB · {preview.total_rows} rows
                </p>
              </div>
            </div>
            <Button variant="ghost" size="sm" onClick={handleRemoveFile}>
              <X className="w-4 h-4" />
            </Button>
          </div>

          {/* Preview Table */}
          <div>
            <p className="text-sm font-medium mb-2">Preview (first 5 rows):</p>
            <div className="border border-white/5 rounded-lg overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-white/5">
                    <tr>
                      {preview.headers?.map((header: string, i: number) => (
                        <th key={i} className="px-3 py-2 text-left text-xs font-medium text-muted-foreground">
                          {header}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.preview_rows?.slice(0, 5).map((row: string[], i: number) => (
                      <tr key={i} className="border-t border-white/5">
                        {row.map((cell: string, j: number) => (
                          <td key={j} className="px-3 py-2 text-xs text-muted-foreground">
                            {cell}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Sparkles className="w-3.5 h-3.5 text-primary" />
            AI will read this file, standardise dates &amp; amounts, and categorise every transaction
          </div>
        </Card>
      )}

      {/* File Preview — PDF */}
      {file && preview && fileType === 'pdf' && !uploading && (
        <Card className="p-6 space-y-4 bg-card/50 border-white/5">
          <div className="flex items-start justify-between">
            <div className="flex items-center gap-3">
              <div className="w-12 h-12 rounded-lg bg-rose-500/10 flex items-center justify-center">
                <FileText className="w-6 h-6 text-rose-400" />
              </div>
              <div>
                <p className="font-semibold">{file.name}</p>
                <p className="text-sm text-muted-foreground">
                  {(file.size / 1024).toFixed(1)} KB · {preview.total_lines} lines extracted
                </p>
              </div>
            </div>
            <Button variant="ghost" size="sm" onClick={handleRemoveFile}>
              <X className="w-4 h-4" />
            </Button>
          </div>

          {/* Text Preview */}
          <div>
            <p className="text-sm font-medium mb-2">Extracted text preview:</p>
            <div className="border border-white/5 rounded-lg p-3 bg-white/[0.02] max-h-48 overflow-y-auto">
              <pre className="text-xs text-muted-foreground whitespace-pre-wrap font-mono">
                {preview.preview_text}
              </pre>
            </div>
          </div>

          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <Sparkles className="w-3.5 h-3.5 text-primary" />
            Gemini Flash will parse this statement and categorise every transaction automatically
          </div>
        </Card>
      )}

      {/* Uploading state */}
      {uploading && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
        >
          <Card className="p-8 bg-card/50 border-white/5">
            <div className="flex flex-col items-center justify-center text-center space-y-4">
              <div className="relative">
                <div className="w-16 h-16 rounded-full bg-primary/10 flex items-center justify-center">
                  <Brain className="w-8 h-8 text-primary" />
                </div>
                <div className="absolute -top-1 -right-1">
                  <Loader2 className="w-6 h-6 text-primary animate-spin" />
                </div>
              </div>
              <div>
                <p className="text-lg font-semibold">AI is reading your statement...</p>
                <p className="text-sm text-muted-foreground mt-1">
                  Gemini Flash is standardising formats, detecting merchants,
                  and categorising every transaction
                </p>
              </div>
              <div className="flex flex-wrap justify-center gap-2 mt-2">
                {['Parsing rows', 'Detecting currency', 'Categorising merchants', 'Classifying spending'].map((step, i) => (
                  <Badge key={step} variant="outline" className="text-[10px] bg-white/5 border-white/10 animate-pulse" style={{ animationDelay: `${i * 0.3}s` }}>
                    {step}
                  </Badge>
                ))}
              </div>
            </div>
          </Card>
        </motion.div>
      )}

      {/* Error Message */}
      {error && (
        <Card className="p-4 bg-red-500/10 border-red-500/20">
          <div className="flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-red-400">Upload Error</p>
              <p className="text-sm text-red-300/80 mt-1">{error}</p>
            </div>
          </div>
        </Card>
      )}

      {/* Actions */}
      {!uploading && (
        <div className="flex items-center gap-3">
          <Button
            onClick={handleUpload}
            disabled={!file || uploading}
            className="flex-1"
          >
            <Sparkles className="w-4 h-4 mr-2" />
            Parse & Categorise with AI
          </Button>
          <Button variant="outline" onClick={onCancel} disabled={uploading}>
            Cancel
          </Button>
        </div>
      )}
    </div>
  )
}
