// Video Text Redactor Frontend Controller
let currentFileId = null;
let currentVideoInfo = null;
let activeTaskId = null;
let pollInterval = null;

const dropZone = document.getElementById('dropZone');
const dropContent = document.getElementById('dropContent');
const videoInput = document.getElementById('videoInput');
const uploadLoader = document.getElementById('uploadLoader');
const videoInfoBox = document.getElementById('videoInfoBox');
const rawVideoPlayer = document.getElementById('rawVideoPlayer');
const changeVideoBtn = document.getElementById('changeVideoBtn');
const infoName = document.getElementById('infoName');
const infoDuration = document.getElementById('infoDuration');
const infoRes = document.getElementById('infoRes');
const infoFps = document.getElementById('infoFps');
const targetsInput = document.getElementById('targetsInput');
const autoEmails = document.getElementById('autoEmails');
const autoPhones = document.getElementById('autoPhones');
const fuzzyMatch = document.getElementById('fuzzyMatch');
const strengthSlider = document.getElementById('strengthSlider');
const strengthValue = document.getElementById('strengthValue');
const paddingSlider = document.getElementById('paddingSlider');
const paddingValue = document.getElementById('paddingValue');
const scanBtn = document.getElementById('scanBtn');
const processBtn = document.getElementById('processBtn');
const scanSection = document.getElementById('scanSection');
const scanMatchesBadge = document.getElementById('scanMatchesBadge');
const detectedWordsList = document.getElementById('detectedWordsList');
const previewCarousel = document.getElementById('previewCarousel');
const closeScanBtn = document.getElementById('closeScanBtn');
const progressSection = document.getElementById('progressSection');
const progressTitle = document.getElementById('progressTitle');
const progressBar = document.getElementById('progressBar');
const progressPercent = document.getElementById('progressPercent');
const progressFrames = document.getElementById('progressFrames');
const progressFps = document.getElementById('progressFps');
const progressEta = document.getElementById('progressEta');
const outputSection = document.getElementById('outputSection');
const outputVideoPlayer = document.getElementById('outputVideoPlayer');
const downloadBtn = document.getElementById('downloadBtn');
const resetBtn = document.getElementById('resetBtn');

// Sliders
strengthSlider.addEventListener('input', (e) => {
  strengthValue.textContent = `${e.target.value}%`;
});

paddingSlider.addEventListener('input', (e) => {
  paddingValue.textContent = `${e.target.value} px`;
});

// Quick Presets
document.querySelectorAll('.preset-chip').forEach(chip => {
  chip.addEventListener('click', () => {
    const val = chip.getAttribute('data-val');
    const current = targetsInput.value.trim();
    targetsInput.value = current.length > 0 ? `${current}\n${val}` : val;
  });
});

// Drag and drop
dropZone.addEventListener('click', (e) => {
  if (e.target !== changeVideoBtn && !currentFileId) {
    videoInput.click();
  }
});

changeVideoBtn.addEventListener('click', (e) => {
  e.stopPropagation();
  videoInput.click();
});

['dragenter', 'dragover'].forEach(n => {
  dropZone.addEventListener(n, (e) => {
    e.preventDefault();
    dropZone.classList.add('dragover');
  });
});

['dragleave', 'drop'].forEach(n => {
  dropZone.addEventListener(n, (e) => {
    e.preventDefault();
    dropZone.classList.remove('dragover');
  });
});

dropZone.addEventListener('drop', (e) => {
  const files = e.dataTransfer.files;
  if (files && files.length > 0) {
    handleFileUpload(files[0]);
  }
});

videoInput.addEventListener('change', (e) => {
  if (e.target.files && e.target.files.length > 0) {
    handleFileUpload(e.target.files[0]);
  }
});

async function handleFileUpload(file) {
  const formData = new FormData();
  formData.append('file', file);

  dropContent.classList.add('hidden');
  videoInfoBox.classList.add('hidden');
  uploadLoader.classList.remove('hidden');

  try {
    const res = await fetch('/api/upload', {
      method: 'POST',
      body: formData
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Upload failed');
    }

    const data = await res.json();
    currentFileId = data.file_id;
    currentVideoInfo = data;

    infoName.textContent = data.filename;
    const mins = Math.floor(data.duration / 60);
    const secs = Math.floor(data.duration % 60);
    infoDuration.textContent = `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
    infoRes.textContent = `${data.width}x${data.height}`;
    infoFps.textContent = `${data.fps} fps`;

    rawVideoPlayer.src = `/api/video/${data.file_id}`;

    uploadLoader.classList.add('hidden');
    videoInfoBox.classList.remove('hidden');

    scanBtn.disabled = false;
    processBtn.disabled = false;
  } catch (error) {
    alert(`Error uploading video: ${error.message}`);
    uploadLoader.classList.add('hidden');
    dropContent.classList.remove('hidden');
  }
}

function getTargetsList() {
  return targetsInput.value
    .split('\n')
    .map(s => s.trim())
    .filter(s => s.length > 0);
}

function getRedactionType() {
  const selected = document.querySelector('input[name="redactionType"]:checked');
  return selected ? selected.value : 'blur';
}

// Scan & Preview
scanBtn.addEventListener('click', async () => {
  if (!currentFileId) return;

  const targets = getTargetsList();
  const autoE = autoEmails.checked;
  const autoP = autoPhones.checked;

  if (targets.length === 0 && !autoE && !autoP) {
    alert('Please enter at least one target word or enable automatic email/phone detection.');
    return;
  }

  scanBtn.disabled = true;
  scanBtn.textContent = 'Scanning...';

  try {
    const res = await fetch('/api/scan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        file_id: currentFileId,
        targets: targets,
        sample_count: 6,
        fuzzy: fuzzyMatch.checked,
        fuzzy_threshold: 75,
        auto_emails: autoE,
        auto_phones: autoP,
        padding: parseInt(paddingSlider.value, 10)
      })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Scan request failed');
    }

    const data = await res.json();
    renderScanResults(data);
  } catch (error) {
    alert(`Error scanning video: ${error.message}`);
  } finally {
    scanBtn.disabled = false;
    scanBtn.textContent = 'Scan & Preview';
  }
});

function renderScanResults(data) {
  const count = data.total_matches_in_preview || 0;
  scanMatchesBadge.textContent = `${count} match${count === 1 ? '' : 'es'}`;

  detectedWordsList.innerHTML = '';
  if (data.unique_detected_words && data.unique_detected_words.length > 0) {
    data.unique_detected_words.forEach(word => {
      const chip = document.createElement('span');
      chip.className = 'chip';
      chip.textContent = word;
      detectedWordsList.appendChild(chip);
    });
  } else {
    detectedWordsList.innerHTML = '<span class="label-hint">No target words detected in sampled frames.</span>';
  }

  previewCarousel.innerHTML = '';
  data.samples.forEach(sample => {
    const card = document.createElement('div');
    card.className = 'frame-card';
    card.innerHTML = `
      <img src="${sample.image}" alt="Frame ${sample.frame_index}">
      <div class="frame-info">
        <span>Timestamp: ${sample.timestamp}s</span>
        <span>${sample.matches_count} matches</span>
      </div>
    `;
    previewCarousel.appendChild(card);
  });

  scanSection.classList.remove('hidden');
  scanSection.scrollIntoView({ behavior: 'smooth' });
}

closeScanBtn.addEventListener('click', () => {
  scanSection.classList.add('hidden');
});

// Process
processBtn.addEventListener('click', async () => {
  if (!currentFileId) return;

  const targets = getTargetsList();
  const autoE = autoEmails.checked;
  const autoP = autoPhones.checked;

  if (targets.length === 0 && !autoE && !autoP) {
    alert('Please enter at least one target word or enable automatic email/phone detection.');
    return;
  }

  processBtn.disabled = true;
  scanBtn.disabled = true;
  scanSection.classList.add('hidden');
  outputSection.classList.add('hidden');

  progressTitle.textContent = 'Processing video...';
  progressSection.classList.remove('hidden');
  progressSection.scrollIntoView({ behavior: 'smooth' });

  try {
    const res = await fetch('/api/process', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        file_id: currentFileId,
        targets: targets,
        redaction_type: getRedactionType(),
        strength: parseInt(strengthSlider.value, 10),
        padding: parseInt(paddingSlider.value, 10),
        ocr_interval: 15,
        fuzzy: fuzzyMatch.checked,
        fuzzy_threshold: 75,
        auto_emails: autoE,
        auto_phones: autoP
      })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || 'Failed to start processing');
    }

    const data = await res.json();
    activeTaskId = data.task_id;
    startProgressPolling(activeTaskId);
  } catch (error) {
    alert(`Error starting process: ${error.message}`);
    progressSection.classList.add('hidden');
    processBtn.disabled = false;
    scanBtn.disabled = false;
  }
});

function startProgressPolling(taskId) {
  if (pollInterval) clearInterval(pollInterval);

  pollInterval = setInterval(async () => {
    try {
      const res = await fetch(`/api/progress/${taskId}`);
      if (!res.ok) return;

      const data = await res.json();

      if (data.status === 'processing') {
        const pct = data.progress || 0;
        progressBar.style.width = `${pct}%`;
        progressPercent.textContent = `${pct}%`;
        progressFrames.textContent = `Frame ${data.frame} of ${data.total_frames}`;
        progressFps.textContent = `Speed: ${data.fps_processing} fps`;

        const mins = Math.floor(data.eta_seconds / 60);
        const secs = Math.floor(data.eta_seconds % 60);
        progressEta.textContent = `ETA: ${mins}m ${secs}s`;
      } else if (data.status === 'completed') {
        clearInterval(pollInterval);
        progressBar.style.width = '100%';
        progressPercent.textContent = '100%';

        setTimeout(() => {
          progressSection.classList.add('hidden');
          const downloadUrl = `/api/download/${taskId}`;
          outputVideoPlayer.src = downloadUrl;
          downloadBtn.href = downloadUrl;
          outputSection.classList.remove('hidden');
          outputSection.scrollIntoView({ behavior: 'smooth' });
          processBtn.disabled = false;
          scanBtn.disabled = false;
        }, 500);
      } else if (data.status === 'error') {
        clearInterval(pollInterval);
        alert(`Processing error: ${data.error}`);
        progressSection.classList.add('hidden');
        processBtn.disabled = false;
        scanBtn.disabled = false;
      }
    } catch (e) {
      console.error('Polling error', e);
    }
  }, 400);
}

resetBtn.addEventListener('click', () => {
  outputSection.classList.add('hidden');
  scanSection.classList.add('hidden');
  progressSection.classList.add('hidden');
  currentFileId = null;
  videoInfoBox.classList.add('hidden');
  dropContent.classList.remove('hidden');
  scanBtn.disabled = true;
  processBtn.disabled = true;
  videoInput.value = '';
});
