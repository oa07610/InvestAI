const $ = (id) => document.getElementById(id)

const state = {
  architecture: null,
  workflow: null,
  tour: null,
  artifacts: null,
  replayTimers: [],
  selectedArtifactId: null,
}

async function loadJson(path) {
  const res = await fetch(path)
  if (!res.ok) throw new Error(`Failed to load ${path}`)
  return res.json()
}

function escapeHtml(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
}

function renderArchitecture(data) {
  $('architecture-summary').textContent = data.summary

  const kpiGrid = $('kpi-grid')
  kpiGrid.innerHTML = data.kpis
    .map(
      (kpi) => `
      <article class="kpi">
        <strong>${escapeHtml(kpi.value)}</strong>
        <span>${escapeHtml(kpi.label)}</span>
      </article>
    `
    )
    .join('')

  const archGrid = $('architecture-grid')
  archGrid.innerHTML = data.blocks
    .map(
      (block) => `
      <article class="arch-item">
        <span class="tag">${escapeHtml(block.tag)}</span>
        <h4>${escapeHtml(block.title)}</h4>
        <p>${escapeHtml(block.body)}</p>
      </article>
    `
    )
    .join('')

  const pipeline = $('pipeline-list')
  pipeline.innerHTML = data.pipeline
    .map(
      (node) => `
      <article class="pipeline-node">
        <strong>${escapeHtml(node.name)}</strong>
        <p>${escapeHtml(node.role)}</p>
      </article>
    `
    )
    .join('')
}

function renderWorkflow(data) {
  const timeline = $('timeline')
  timeline.innerHTML = data.timeline
    .map(
      (step) => `
      <li>
        <b>${escapeHtml(step.title)}:</b> ${escapeHtml(step.description)}
      </li>
    `
    )
    .join('')

  clearStream()
  appendStreamLine('system', 'Replay is ready. Press Replay to simulate SSE events.')
}

function renderTour(data) {
  const gallery = $('gallery')
  gallery.innerHTML = data.screenshots
    .map(
      (shot) => `
      <article class="shot">
        <button type="button" class="shot-open" data-src="${escapeHtml(shot.src)}" data-caption="${escapeHtml(shot.caption)}">
          <img src="${escapeHtml(shot.src)}" alt="${escapeHtml(shot.title)}" loading="lazy" />
        </button>
        <div class="shot-content">
          <h4>${escapeHtml(shot.title)}</h4>
          <p>${escapeHtml(shot.caption)}</p>
        </div>
      </article>
    `
    )
    .join('')

  gallery.querySelectorAll('.shot-open').forEach((btn) => {
    btn.addEventListener('click', () => {
      openLightbox(btn.dataset.src, btn.dataset.caption)
    })
  })
}

function renderArtifacts(data) {
  const list = $('artifact-list')
  list.innerHTML = data.packs
    .map(
      (pack) => `
      <article class="artifact-item" data-id="${escapeHtml(pack.id)}">
        <strong>${escapeHtml(pack.title)}</strong>
        <p>${escapeHtml(pack.description)}</p>
      </article>
    `
    )
    .join('')

  list.querySelectorAll('.artifact-item').forEach((item) => {
    item.addEventListener('click', () => {
      selectArtifact(item.dataset.id)
    })
  })

  if (data.packs.length) {
    selectArtifact(data.packs[0].id)
  }
}

function selectArtifact(id) {
  state.selectedArtifactId = id

  const selected = state.artifacts.packs.find((x) => x.id === id)
  if (!selected) return

  $('artifact-title').textContent = selected.title
  $('artifact-json').textContent = JSON.stringify(selected.data, null, 2)

  document.querySelectorAll('.artifact-item').forEach((item) => {
    item.classList.toggle('active', item.dataset.id === id)
  })
}

function clearReplayTimers() {
  state.replayTimers.forEach((timer) => clearTimeout(timer))
  state.replayTimers = []
}

function clearStream() {
  $('event-stream').innerHTML = ''
}

function appendStreamLine(stage, message) {
  const line = document.createElement('p')
  line.className = 'stream-line'
  line.innerHTML = `<span>[${escapeHtml(stage)}]</span> ${escapeHtml(message)}`

  const stream = $('event-stream')
  stream.appendChild(line)
  stream.scrollTop = stream.scrollHeight
}

function replayEvents(multiplier = 1) {
  clearReplayTimers()
  clearStream()

  const events = state.workflow.events
  let elapsed = 0

  events.forEach((evt, idx) => {
    const delay = idx === 0 ? 0 : Math.max(80, evt.delay_ms / multiplier)
    elapsed += delay

    const timer = setTimeout(() => {
      appendStreamLine(evt.stage, evt.message)
    }, elapsed)
    state.replayTimers.push(timer)
  })

  const finalTimer = setTimeout(() => {
    appendStreamLine('system', 'Replay complete. No network calls were made.')
  }, elapsed + 150)
  state.replayTimers.push(finalTimer)
}

function initTabs() {
  document.querySelectorAll('.tab-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      const tab = btn.dataset.tab

      document.querySelectorAll('.tab-btn').forEach((b) => b.classList.remove('active'))
      btn.classList.add('active')

      document.querySelectorAll('.tab-content').forEach((c) => c.classList.remove('active'))
      $(`tab-${tab}`).classList.add('active')
    })
  })
}

function initLightbox() {
  const dialog = $('lightbox')
  const closeBtn = $('lightbox-close')

  closeBtn.addEventListener('click', () => dialog.close())
  dialog.addEventListener('click', (evt) => {
    const rect = dialog.getBoundingClientRect()
    const inDialog =
      rect.top <= evt.clientY &&
      evt.clientY <= rect.top + rect.height &&
      rect.left <= evt.clientX &&
      evt.clientX <= rect.left + rect.width
    if (!inDialog) dialog.close()
  })
}

function openLightbox(src, caption) {
  const dialog = $('lightbox')
  $('lightbox-image').src = src
  $('lightbox-caption').textContent = caption || ''
  dialog.showModal()
}

function initActions() {
  $('replay-btn').addEventListener('click', () => replayEvents(1))
  $('replay-fast-btn').addEventListener('click', () => replayEvents(2))
  $('replay-clear-btn').addEventListener('click', () => {
    clearReplayTimers()
    clearStream()
    appendStreamLine('system', 'Replay cleared.')
  })

  $('copy-json-btn').addEventListener('click', async () => {
    const selected = state.artifacts.packs.find((x) => x.id === state.selectedArtifactId)
    if (!selected) return

    try {
      await navigator.clipboard.writeText(JSON.stringify(selected.data, null, 2))
      $('copy-json-btn').textContent = 'Copied'
      setTimeout(() => {
        $('copy-json-btn').textContent = 'Copy JSON'
      }, 800)
    } catch {
      $('copy-json-btn').textContent = 'Copy failed'
      setTimeout(() => {
        $('copy-json-btn').textContent = 'Copy JSON'
      }, 800)
    }
  })

  const video = $('demo-video')
  video.addEventListener('error', () => {
    $('video-help').textContent = 'No demo video found yet. Drop your file at showcase-site/assets/video/investai-demo.mp4'
  })
}

async function boot() {
  try {
    const [architecture, workflow, tour, artifacts] = await Promise.all([
      loadJson('./data/architecture.json'),
      loadJson('./data/workflow.json'),
      loadJson('./data/tour.json'),
      loadJson('./data/artifacts.json'),
    ])

    state.architecture = architecture
    state.workflow = workflow
    state.tour = tour
    state.artifacts = artifacts

    renderArchitecture(architecture)
    renderWorkflow(workflow)
    renderTour(tour)
    renderArtifacts(artifacts)

    initTabs()
    initLightbox()
    initActions()
  } catch (err) {
    console.error(err)
    document.body.innerHTML = `
      <main class="shell" style="padding: 48px 0;">
        <section class="card">
          <h2>Showcase failed to load</h2>
          <p>Check that all JSON files exist in <code>showcase-site/data</code> and serve this folder over HTTP.</p>
        </section>
      </main>
    `
  }
}

boot()
