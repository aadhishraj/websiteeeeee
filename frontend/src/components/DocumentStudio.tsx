import { useEffect, useRef, useState, type ChangeEvent, type DragEvent } from 'react'
import {
  AlertCircle,
  Check,
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  FileUp,
  LoaderCircle,
  LockKeyhole,
  RotateCw,
  Sparkles,
} from 'lucide-react'
import type {
  PDFDocumentLoadingTask,
  PDFDocumentProxy,
  RenderTask,
} from 'pdfjs-dist'
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import type {
  DocumentAIResult,
  DocumentPreviewData,
  DocumentReportType,
} from '../types'

const API_BASE = 'http://127.0.0.1:8000'
const MAX_FILE_BYTES = 10 * 1024 * 1024
const REPORT_TYPES: Array<{ value: DocumentReportType; label: string }> = [
  { value: 'work_experience', label: 'Work experience report' },
  { value: 'project_report', label: 'Project report' },
  { value: 'resume', label: 'Resume' },
  { value: 'custom', label: 'Custom professional report' },
]

type GenerationMode = 'summarize' | 'report'
type ExportFormat = 'pdf' | 'docx'
type PreviewMode = 'document' | 'text'

function PdfPagePreview({ file }: { file: File }) {
  const containerRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [pdfDocument, setPdfDocument] = useState<PDFDocumentProxy | null>(null)
  const [pageNumber, setPageNumber] = useState(1)
  const [rotationOffset, setRotationOffset] = useState(0)
  const [containerWidth, setContainerWidth] = useState(0)
  const [isLoading, setIsLoading] = useState(true)
  const [isRendering, setIsRendering] = useState(false)
  const [renderError, setRenderError] = useState('')

  useEffect(() => {
    let cancelled = false
    let loadingTask: PDFDocumentLoadingTask | undefined

    const loadPdf = async () => {
      try {
        const pdfjs = await import('pdfjs-dist')
        pdfjs.GlobalWorkerOptions.workerSrc = pdfWorkerUrl
        loadingTask = pdfjs.getDocument({ data: new Uint8Array(await file.arrayBuffer()) })
        const document = await loadingTask.promise
        if (!cancelled) setPdfDocument(document)
      } catch {
        if (!cancelled) setRenderError('This PDF could not be opened in the preview.')
      } finally {
        if (!cancelled) setIsLoading(false)
      }
    }

    void loadPdf()
    return () => {
      cancelled = true
      void loadingTask?.destroy()
    }
  }, [file])

  useEffect(() => {
    const container = containerRef.current
    if (!container) return
    const observer = new ResizeObserver(() => {
      setContainerWidth(container.clientWidth)
    })
    observer.observe(container)
    return () => observer.disconnect()
  }, [])

  useEffect(() => {
    if (!pdfDocument || containerWidth === 0) return
    let cancelled = false
    let renderTask: RenderTask | undefined

    const renderPage = async () => {
      setIsRendering(true)
      setRenderError('')
      try {
        const page = await pdfDocument.getPage(pageNumber)
        if (cancelled) return
        setRenderError('')
        const canvas = canvasRef.current
        if (!canvas) {
          throw new Error('A canvas is not available for PDF rendering.')
        }

        const rotation = (page.rotate + rotationOffset) % 360
        const baseViewport = page.getViewport({ scale: 1, rotation })
        const scale = Math.min(1.5, Math.max(0.1, Math.max(100, containerWidth - 24) / baseViewport.width))
        const viewport = page.getViewport({ scale, rotation })
        const outputScale = window.devicePixelRatio || 1
        canvas.width = Math.floor(viewport.width * outputScale)
        canvas.height = Math.floor(viewport.height * outputScale)
        canvas.style.width = `${viewport.width}px`
        canvas.style.height = `${viewport.height}px`
        renderTask = page.render({
          canvas,
          viewport,
          transform: outputScale === 1 ? undefined : [outputScale, 0, 0, outputScale, 0, 0],
        })
        await renderTask.promise
      } catch {
        if (!cancelled) setRenderError('This PDF page could not be rendered.')
      } finally {
        if (!cancelled) setIsRendering(false)
      }
    }

    void renderPage()
    return () => {
      cancelled = true
      renderTask?.cancel()
    }
  }, [containerWidth, pageNumber, pdfDocument, rotationOffset])

  return (
    <div
      ref={containerRef}
      className="flex h-[48vh] min-h-[280px] flex-col bg-[#0c1222] sm:h-[58vh] sm:min-h-[360px] lg:h-[68vh] lg:min-h-[480px]"
    >
      <div className="flex h-10 shrink-0 items-center justify-between border-b border-[#27304d] bg-[#11172c] px-3">
        <button
          type="button"
          aria-label="Previous PDF page"
          onClick={() => setPageNumber((current) => Math.max(1, current - 1))}
          disabled={!pdfDocument || pageNumber <= 1}
          className="rounded-md p-1.5 text-[#c6d0eb] hover:bg-[#232b48] disabled:cursor-not-allowed disabled:opacity-40"
        >
          <ChevronLeft size={16} />
        </button>
        <span className="text-[10px] text-[#aeb8d5]">
          {isLoading
            ? 'Loading PDF…'
            : pdfDocument
              ? `Page ${pageNumber} of ${pdfDocument.numPages}`
              : 'PDF preview unavailable'}
        </span>
        <div className="flex items-center gap-1">
          <button
            type="button"
            aria-label="Rotate PDF clockwise"
            onClick={() => setRotationOffset((current) => (current + 90) % 360)}
            disabled={!pdfDocument}
            className="rounded-md p-1.5 text-[#c6d0eb] hover:bg-[#232b48] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <RotateCw size={14} />
          </button>
          <button
            type="button"
            aria-label="Next PDF page"
            onClick={() => setPageNumber((current) => Math.min(pdfDocument?.numPages ?? 1, current + 1))}
            disabled={!pdfDocument || pageNumber >= pdfDocument.numPages}
            className="rounded-md p-1.5 text-[#c6d0eb] hover:bg-[#232b48] disabled:cursor-not-allowed disabled:opacity-40"
          >
            <ChevronRight size={16} />
          </button>
        </div>
      </div>
      <div className="relative min-h-0 flex-1 overflow-auto p-2 sm:p-3">
        {(isLoading || isRendering) && (
          <div className="absolute inset-0 z-10 grid place-items-center bg-[#0c1222]/75 text-[10px] text-[#aeb8d5]">
            <span className="flex items-center gap-2">
              <LoaderCircle size={14} className="animate-spin" />
              Rendering PDF page…
            </span>
          </div>
        )}
        {renderError && (
          <div role="alert" className="p-4 text-center text-xs text-[#ffc3c3]">
            {renderError}
          </div>
        )}
        <div className="flex min-w-full justify-center">
          <canvas
            ref={canvasRef}
            role="img"
            aria-label={`PDF page ${pageNumber}`}
            className="max-w-full bg-white shadow-lg"
          />
        </div>
      </div>
    </div>
  )
}

function DocumentStudio() {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<DocumentPreviewData | null>(null)
  const [pdfPreview, setPdfPreview] = useState<{ file: File; url: string } | null>(null)
  const [previewMode, setPreviewMode] = useState<PreviewMode>('text')
  const [reportType, setReportType] = useState<DocumentReportType>('resume')
  const [instructions, setInstructions] = useState('')
  const [report, setReport] = useState<DocumentAIResult | null>(null)
  const [generatedMode, setGeneratedMode] = useState<GenerationMode | null>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [isPreviewing, setIsPreviewing] = useState(false)
  const [generatingMode, setGeneratingMode] = useState<GenerationMode | null>(null)
  const [downloadingFormat, setDownloadingFormat] = useState<ExportFormat | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    return () => {
      if (pdfPreview) URL.revokeObjectURL(pdfPreview.url)
    }
  }, [pdfPreview])

  const loadDocument = async (file: File | undefined) => {
    if (!file) return
    const extension = file.name.split('.').pop()?.toLowerCase()
    if (!extension || !['pdf', 'docx', 'txt'].includes(extension)) {
      setError('Choose a PDF, DOCX, or UTF-8 TXT document.')
      return
    }
    if (file.size > MAX_FILE_BYTES) {
      setError('Documents must be 10 MB or smaller.')
      return
    }
    if (file.size === 0) {
      setError('The selected document is empty.')
      return
    }

    setSelectedFile(file)
    setPdfPreview(extension === 'pdf' ? { file, url: URL.createObjectURL(file) } : null)
    setPreview(null)
    setReport(null)
    setGeneratedMode(null)
    setPreviewMode(extension === 'pdf' ? 'document' : 'text')
    setError('')
    setIsPreviewing(true)
    const formData = new FormData()
    formData.append('file', file)
    try {
      const response = await fetch(`${API_BASE}/documents/preview`, {
        method: 'POST',
        body: formData,
      })
      const data = await response.json() as DocumentPreviewData & { detail?: string }
      if (!response.ok) throw new Error(data.detail || 'Could not read this document.')
      setPreview(data)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Could not read this document.')
    } finally {
      setIsPreviewing(false)
    }
  }

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.currentTarget.files?.[0]
    event.currentTarget.value = ''
    void loadDocument(file)
  }

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    setIsDragging(false)
    void loadDocument(event.dataTransfer.files[0])
  }

  const generate = async (mode: GenerationMode) => {
    if (!preview || generatingMode) return
    setGeneratingMode(mode)
    setError('')
    setReport(null)
    setGeneratedMode(null)
    try {
      const response = await fetch(`${API_BASE}/documents/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          source_name: preview.name,
          text: preview.text,
          mode,
          report_type: reportType,
          instructions,
        }),
      })
      const data = await response.json() as { report?: DocumentAIResult; detail?: string }
      if (!response.ok) throw new Error(data.detail || 'Gemini could not process this document.')
      if (!data.report) throw new Error('The document service returned no report.')
      setReport(data.report)
      setGeneratedMode(mode)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'Gemini could not process this document.')
    } finally {
      setGeneratingMode(null)
    }
  }

  const download = async (format: ExportFormat) => {
    if (!report || downloadingFormat) return
    setDownloadingFormat(format)
    setError('')
    try {
      const response = await fetch(`${API_BASE}/documents/export`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ format, report }),
      })
      if (!response.ok) {
        const data = await response.json() as { detail?: string }
        throw new Error(data.detail || `Could not create the ${format.toUpperCase()} download.`)
      }
      const blob = await response.blob()
      const objectUrl = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      const disposition = response.headers.get('Content-Disposition')
      const filename = disposition?.match(/filename="([^"]+)"/i)?.[1]
        || `intentflow-report.${format}`
      anchor.href = objectUrl
      anchor.download = filename
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : 'The download could not be created.')
    } finally {
      setDownloadingFormat(null)
    }
  }

  const isGenerating = generatingMode !== null
  const pdfUrl = pdfPreview?.file === selectedFile ? pdfPreview.url : null

  return (
    <div className="scrollbar-thin min-h-0 flex-1 overflow-y-auto bg-[#090d1e]">
      <div className="mx-auto max-w-[1700px] px-3 py-4 sm:px-5 sm:py-6 lg:px-7">
        <header className="mb-5 flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="grid h-11 w-11 shrink-0 place-items-center rounded-xl border border-[#403a74] bg-[#211d45] text-[#c5bdff]">
              <Sparkles size={21} />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-[#edf1ff] sm:text-xl">
                Document Intelligence
              </h1>
              <p className="mt-1 max-w-2xl text-[11px] leading-relaxed text-[#8f9bbc] sm:text-xs">
                Preview source documents, summarize them, and create evidence-grounded professional reports.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 rounded-xl border border-[#293858] bg-[#121b31] px-3 py-2 text-[10px] text-[#aec7ed] sm:rounded-full">
            <LockKeyhole size={13} className="shrink-0 text-[#70d2aa]" />
            <span>Files stay in memory; Gemini receives text only when you generate</span>
          </div>
        </header>

        {error && (
          <div role="alert" className="mb-4 flex items-start gap-2 rounded-xl border border-[#854c5a] bg-[#2b202c] px-4 py-3 text-xs text-[#ffc3c3]">
            <AlertCircle size={16} className="mt-0.5 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="grid gap-4 md:grid-cols-[240px_minmax(0,1fr)] lg:grid-cols-[minmax(220px,270px)_minmax(0,1fr)] xl:grid-cols-[245px_minmax(0,1fr)_360px]">
          <aside className="space-y-4">
            <section className="rounded-2xl border border-[#252d4e] bg-[#11172c] p-4">
              <div className="mb-3 flex items-center gap-2 text-xs font-bold text-[#e2e8ff]">
                <FileText size={16} className="text-[#aebcff]" />
                Source document
              </div>
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.docx,.txt,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain"
                onChange={handleFileChange}
                className="sr-only"
                aria-label="Choose a PDF, DOCX, or TXT document"
              />
              <div
                onDragOver={(event) => {
                  event.preventDefault()
                  setIsDragging(true)
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={handleDrop}
                className={`rounded-xl border border-dashed p-4 text-center transition ${isDragging ? 'border-[#9b8cff] bg-[#211e3d]' : 'border-[#394362] bg-[#151d35]'}`}
              >
                <div className="mx-auto mb-2 grid h-10 w-10 place-items-center rounded-full bg-[#24294a] text-[#b8c5ff]">
                  {isPreviewing
                    ? <LoaderCircle size={19} className="animate-spin" />
                    : <FileUp size={19} />}
                </div>
                <div className="text-[11px] font-semibold text-[#dce3f7]">
                  {isPreviewing ? 'Reading document…' : 'Drop a file here'}
                </div>
                <div className="mt-1 text-[9px] text-[#7e89aa]">PDF, DOCX, or UTF-8 TXT · up to 10 MB</div>
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  disabled={isPreviewing}
                  className="mt-3 rounded-lg border border-[#45406f] bg-[#242044] px-3 py-2 text-[10px] font-bold text-[#d8d2ff] transition hover:border-[#8574f4] disabled:opacity-50"
                >
                  Choose document
                </button>
              </div>

              {selectedFile && (
                <div className="mt-3 flex min-w-0 items-center gap-2 rounded-lg border border-[#293451] bg-[#151d35] p-3">
                  <FileText size={16} className="shrink-0 text-[#9eaaf2]" />
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-[10px] font-semibold text-[#dce3f7]" title={selectedFile.name}>
                      {selectedFile.name}
                    </div>
                    <div className="mt-1 text-[9px] text-[#7e89aa]">
                      {(selectedFile.size / (1024 * 1024)).toFixed(2)} MB
                    </div>
                  </div>
                  {preview && <Check size={14} className="shrink-0 text-[#59c89c]" />}
                </div>
              )}
            </section>

            <section className="rounded-2xl border border-[#252d4e] bg-[#11172c] p-4">
              <div className="text-[10px] font-bold uppercase tracking-wide text-[#9aa7cf]">Privacy & accuracy</div>
              <ul className="mt-3 space-y-2 text-[10px] leading-relaxed text-[#8f9bbc]">
                <li>• The backend does not save uploaded files or extracted text.</li>
                <li>• Generating sends extracted text to the configured Gemini API.</li>
                <li>• Missing facts are called out instead of being filled in.</li>
                <li>• Scanned PDFs need OCR; image-only pages are not extracted.</li>
              </ul>
            </section>
          </aside>

          <section className="min-w-0 rounded-2xl border border-[#252d4e] bg-[#11172c] p-3 sm:p-4">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-xs font-bold text-[#e2e8ff]">Document preview</h2>
                <p className="mt-1 text-[9px] text-[#7e89aa]">
                  {preview
                    ? `${preview.format}${preview.page_count ? ` · ${preview.page_count} pages` : ''} · ${preview.characters.toLocaleString()} characters`
                    : isPreviewing
                      ? 'Reading document…'
                      : pdfUrl
                        ? 'Original PDF · selectable text unavailable'
                        : 'Original PDF view or extracted text'}
                </p>
              </div>
              {preview && (
                <div className="flex rounded-lg border border-[#2d3655] bg-[#151d35] p-1">
                  {preview.format === 'PDF' && (
                    <button
                      type="button"
                      onClick={() => setPreviewMode('document')}
                      className={`rounded-md px-2.5 py-1.5 text-[9px] font-semibold ${previewMode === 'document' ? 'bg-[#2c3157] text-[#e2e8ff]' : 'text-[#8995b6]'}`}
                    >
                      Page view
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setPreviewMode('text')}
                    className={`rounded-md px-2.5 py-1.5 text-[9px] font-semibold ${previewMode === 'text' ? 'bg-[#2c3157] text-[#e2e8ff]' : 'text-[#8995b6]'}`}
                  >
                    Extracted text
                  </button>
                </div>
              )}
            </div>

            {preview?.truncated && (
              <div className="mb-3 rounded-lg border border-[#665534] bg-[#282318] px-3 py-2 text-[10px] leading-relaxed text-[#e3c783]">
                Preview and AI input are limited to the first {preview.characters.toLocaleString()} characters. Later content may be omitted.
              </div>
            )}

            <div className="min-h-[280px] overflow-hidden rounded-xl border border-[#27304d] bg-[#0c1222] sm:min-h-[360px] lg:min-h-[480px]">
              {selectedFile && previewMode === 'document' && pdfUrl ? (
                <PdfPagePreview key={pdfUrl} file={selectedFile} />
              ) : preview ? (
                <pre className="scrollbar-thin h-[48vh] min-h-[280px] overflow-auto whitespace-pre-wrap break-words p-4 font-mono text-[10px] leading-relaxed text-[#c6d0eb] sm:h-[58vh] sm:min-h-[360px] sm:p-5 sm:text-[11px] lg:h-[68vh] lg:min-h-[480px]">
                  {preview.text}
                </pre>
              ) : (
                <div className="grid min-h-[280px] place-items-center px-6 text-center sm:min-h-[360px] lg:min-h-[480px]">
                  <div className="max-w-sm">
                    <div className="mx-auto mb-3 grid h-12 w-12 place-items-center rounded-2xl border border-[#343b5b] bg-[#171e36] text-[#8f9de0]">
                      <FileText size={22} />
                    </div>
                    <h3 className="text-xs font-semibold text-[#dce3f7]">
                      {isPreviewing ? 'Preparing your preview' : 'Your document will appear here'}
                    </h3>
                    <p className="mt-2 text-[10px] leading-relaxed text-[#7e89aa]">
                      Upload a supported file to inspect its contents before asking Gemini to summarize or write from it.
                    </p>
                  </div>
                </div>
              )}
            </div>
          </section>

          <aside className="space-y-4 md:col-span-2 md:grid md:grid-cols-2 md:items-start md:gap-4 md:space-y-0 xl:col-span-1 xl:block xl:space-y-4">
            <section className="rounded-2xl border border-[#252d4e] bg-[#11172c] p-4">
              <div className="flex items-center gap-2 text-xs font-bold text-[#e2e8ff]">
                <Sparkles size={16} className="text-[#b8adff]" />
                AI report builder
              </div>
              <p className="mt-2 text-[10px] leading-relaxed text-[#8793b3]">
                Review the extracted text first. Every generated section includes source excerpts for checking.
              </p>
              <label className="mt-4 block text-[10px] font-semibold text-[#aeb8d5]" htmlFor="document-report-type">
                Report type
              </label>
              <select
                id="document-report-type"
                value={reportType}
                onChange={(event) => setReportType(event.target.value as DocumentReportType)}
                className="mt-1.5 h-10 w-full rounded-lg border border-[#30385a] bg-[#171d35] px-3 text-[11px] text-[#dce3f7] outline-none focus:border-[#7865e8]"
              >
                {REPORT_TYPES.map((type) => (
                  <option key={type.value} value={type.value}>{type.label}</option>
                ))}
              </select>
              <label className="mt-3 block text-[10px] font-semibold text-[#aeb8d5]" htmlFor="document-instructions">
                Writing preferences <span className="font-normal text-[#737f9f]">(optional)</span>
              </label>
              <textarea
                id="document-instructions"
                value={instructions}
                onChange={(event) => setInstructions(event.target.value)}
                maxLength={2000}
                rows={3}
                placeholder="Tone, audience, or sections to emphasize…"
                className="mt-1.5 w-full resize-y rounded-lg border border-[#30385a] bg-[#171d35] px-3 py-2 text-[10px] leading-relaxed text-[#dce3f7] outline-none placeholder:text-[#697496] focus:border-[#7865e8]"
              />
              <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-2">
                <button
                  type="button"
                  onClick={() => void generate('summarize')}
                  disabled={!preview || isPreviewing || isGenerating}
                  className="flex h-10 items-center justify-center gap-2 rounded-lg border border-[#3b4565] bg-[#19213a] px-3 text-[10px] font-bold text-[#dce3f7] hover:border-[#6979c2] disabled:cursor-not-allowed disabled:opacity-45"
                >
                  {generatingMode === 'summarize'
                    ? <LoaderCircle size={14} className="animate-spin" />
                    : <FileText size={14} />}
                  Summarize
                </button>
                <button
                  type="button"
                  onClick={() => void generate('report')}
                  disabled={!preview || isPreviewing || isGenerating}
                  className="flex h-10 items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-[#6049d8] to-[#3c74c9] px-3 text-[10px] font-bold text-white shadow-[0_8px_24px_rgba(81,91,220,.18)] disabled:cursor-not-allowed disabled:opacity-45"
                >
                  {generatingMode === 'report'
                    ? <LoaderCircle size={14} className="animate-spin" />
                    : <Sparkles size={14} />}
                  Generate report
                </button>
              </div>
            </section>

            {report ? (
              <section className="rounded-2xl border border-[#30385a] bg-[#11172c] p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-[9px] font-bold uppercase tracking-wide text-[#9aa7cf]">
                      {generatedMode === 'summarize' ? 'Document summary' : 'Generated report'}
                    </div>
                    <h2 className="mt-1 break-words text-sm font-bold text-[#e7ebff]">{report.title}</h2>
                  </div>
                  <div className="flex shrink-0 gap-1.5">
                    <button
                      type="button"
                      onClick={() => void download('pdf')}
                      disabled={downloadingFormat !== null}
                      className="flex items-center gap-1 rounded-md border border-[#394362] px-2 py-1.5 text-[9px] font-semibold text-[#cbd4f0] hover:border-[#7865e8] disabled:opacity-50"
                    >
                      {downloadingFormat === 'pdf' ? <LoaderCircle size={12} className="animate-spin" /> : <Download size={12} />}
                      PDF
                    </button>
                    <button
                      type="button"
                      onClick={() => void download('docx')}
                      disabled={downloadingFormat !== null}
                      className="flex items-center gap-1 rounded-md border border-[#394362] px-2 py-1.5 text-[9px] font-semibold text-[#cbd4f0] hover:border-[#7865e8] disabled:opacity-50"
                    >
                      {downloadingFormat === 'docx' ? <LoaderCircle size={12} className="animate-spin" /> : <Download size={12} />}
                      DOCX
                    </button>
                  </div>
                </div>

                <div className="scrollbar-thin mt-3 max-h-[58vh] space-y-3 overflow-y-auto pr-1">
                  <article className="rounded-xl border border-[#283451] bg-[#151d35] p-3">
                    <h3 className="text-[10px] font-bold text-[#c4ceef]">Summary</h3>
                    <p className="mt-1.5 whitespace-pre-wrap break-words text-[10px] leading-relaxed text-[#aeb8d5]">{report.summary}</p>
                    <details className="mt-2 text-[9px] text-[#8793b3]">
                      <summary className="cursor-pointer font-semibold">Source excerpts</summary>
                      <ul className="mt-1 list-disc space-y-1 pl-4">
                        {report.summary_evidence.map((excerpt, index) => <li key={`${excerpt}-${index}`}>{excerpt}</li>)}
                      </ul>
                    </details>
                  </article>
                  {report.sections.map((section, index) => (
                    <article key={`${section.heading}-${index}`} className="rounded-xl border border-[#283451] bg-[#151d35] p-3">
                      <h3 className="break-words text-[10px] font-bold text-[#c4ceef]">{section.heading}</h3>
                      <p className="mt-1.5 whitespace-pre-wrap break-words text-[10px] leading-relaxed text-[#aeb8d5]">{section.content}</p>
                      {section.evidence.length > 0 && (
                        <details className="mt-2 text-[9px] text-[#8793b3]">
                          <summary className="cursor-pointer font-semibold">Source excerpts</summary>
                          <ul className="mt-1 list-disc space-y-1 pl-4">
                            {section.evidence.map((excerpt, excerptIndex) => <li key={`${excerpt}-${excerptIndex}`}>{excerpt}</li>)}
                          </ul>
                        </details>
                      )}
                    </article>
                  ))}
                  {report.missing_information.length > 0 && (
                    <article className="rounded-xl border border-[#665534] bg-[#282318] p-3">
                      <h3 className="text-[10px] font-bold text-[#e3c783]">Information to confirm</h3>
                      <ul className="mt-1.5 list-disc space-y-1 pl-4 text-[10px] leading-relaxed text-[#d2bd8c]">
                        {report.missing_information.map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}
                      </ul>
                    </article>
                  )}
                </div>
              </section>
            ) : (
              <section className="rounded-2xl border border-[#252d4e] bg-[#11172c] p-4">
                <div className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-wide text-[#9aa7cf]">
                  <Download size={14} />
                  Preview & downloads
                </div>
                <p className="mt-2 text-[10px] leading-relaxed text-[#7e89aa]">
                  Your generated summary or report will appear here. Review it and its source excerpts before downloading a polished PDF or DOCX.
                </p>
                <div className="mt-3 flex items-center gap-2 rounded-lg border border-[#293451] bg-[#151d35] p-3 text-[9px] text-[#8995b6]">
                  <Check size={13} className="shrink-0 text-[#59c89c]" />
                  No details are added unless they are supported by the source document.
                </div>
              </section>
            )}
          </aside>
        </div>
      </div>
    </div>
  )
}

export default DocumentStudio
