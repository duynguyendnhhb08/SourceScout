const SAMPLES = {
  sukiya_scandal: `Chuỗi quán cơm bò lớn nhất Nhật Bản Sukiya đang đối mặt với làn sóng khủng hoảng truyền thông nghiêm trọng sau sự cố mất vệ sinh xảy ra tại một chi nhánh ở tỉnh Tottori.

Khi một thực khách gọi suất ăn sáng tại đây, người này tá hỏa phát hiện một con chuột chết nổi ngay trong bát súp miso vừa được mang ra.

Hình ảnh chụp lại ngay lập tức lan truyền chóng mặt trên mạng xã hội X, khiến hàng triệu người dân Nhật Bản phẫn nộ và tuyên bố tẩy chay chuỗi cửa hàng này.

Trước sức ép dữ dội của dư luận, công ty buộc phải ra thông báo xin lỗi công khai và quyết định đóng cửa tạm thời gần 2.000 chi nhánh trên toàn quốc để tổng vệ sinh và rà soát quy trình an toàn thực phẩm.`,
  kyoto_overtourism: `Đồng Yên giảm giá sâu đang khiến lượng du khách nước ngoài đổ về Nhật Bản tăng kỷ lục trong năm nay, đặc biệt tại các điểm nóng như Kyoto và khu vực núi Phú Sĩ.

Tại phố cổ Gion và chùa Kiyomizu-dera, xe buýt công cộng luôn trong tình trạng quá tải khiến người dân địa phương không thể lên xe đi làm hằng ngày.

Trước tình trạng du khách trèo rào và băng qua đường nguy hiểm để chụp ảnh, chính quyền địa phương buộc phải dựng hàng rào lưới đen che tầm nhìn và siết chặt mức phạt hành vi gây rối.`,
  jp_inflation: `Giá gạo và các mặt hàng thực phẩm thiết yếu tại các siêu thị trên khắp Nhật Bản liên tục tăng cao trong thời gian gần đây khiến nhiều kệ gạo trống trơn.

Nhiều hộ gia đình cho biết họ phải chờ đợi săn hàng dán tem giảm giá buổi tối và cắt giảm mạnh chi tiêu ăn uống bên ngoài vì vật giá quá đắt đỏ.`,
};

const state = {
  lastResponse: null,
  understanding: null,
  editableScenes: [],
  planDirty: false,
  filterMatch: 'all',
  filterPlatform: 'all',
  filterJpNewsOnly: false,
  filterShockOnly: false,
  filterScene: 'all',
  sortBy: 'score',
  shortlist: loadShortlist(),
  previewItem: null,
  updateInfo: null,
};

function loadShortlist() {
  try {
    return JSON.parse(localStorage.getItem('sourcescout_shortlist') || '[]');
  } catch {
    return [];
  }
}

function saveShortlist() {
  localStorage.setItem('sourcescout_shortlist', JSON.stringify(state.shortlist));
  updateShortlistBadge();
}

function updateShortlistBadge() {
  document.getElementById('shortlistCount').textContent = String(state.shortlist.length);
}

function showToast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.classList.remove('hidden');
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add('hidden'), 2600);
}

function escapeHtml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

async function refreshHealth() {
  try {
    const r = await fetch('/api/health');
    const data = await r.json();
    if (data.version) {
      document.getElementById('appVersionBadge').textContent = `v${data.version}`;
    }
    const pill = document.getElementById('modePill');
    const txt = document.getElementById('modePillText');
    const boosters = Object.entries(data.boosters || {}).filter(([, v]) => v).map(([k]) => k);
    const boostStr = boosters.length ? ` + ${boosters.join('/')}` : '';
    if (data.ai_active) {
      pill.classList.remove('mode-free');
      pill.classList.add('mode-ai');
      txt.textContent = `AI Mode (${data.ai_provider})${boostStr}`;
    } else {
      pill.classList.remove('mode-ai');
      pill.classList.add('mode-free');
      txt.textContent = `Free Smart Mode${boostStr}`;
    }
  } catch {
    // ignore
  }
}

async function checkForUpdateUI(manual = false) {
  const statusEl = document.getElementById('manualUpdateStatus');
  const topBtn = document.getElementById('btnTopUpdate');
  const topBtnTxt = document.getElementById('btnTopUpdateText');

  if (manual) {
    if (statusEl) statusEl.textContent = 'Đang kiểm tra GitHub Releases...';
    if (topBtnTxt) topBtnTxt.textContent = 'Đang kiểm tra...';
  }
  try {
    const r = await fetch('/api/update/check');
    const info = await r.json();
    state.updateInfo = info;
    if (info.update_available) {
      const banner = document.getElementById('updateBanner');
      document.getElementById('updateBannerTitle').textContent =
        `🎉 Đã có SourceScout v${info.latest_version} (bạn đang dùng v${info.current_version})`;
      document.getElementById('updateBannerSub').textContent =
        info.release_notes ? info.release_notes.split('\n')[0].slice(0, 120) : 'Nhấn để tự động tải và khởi động lại phiên bản mới.';
      document.getElementById('btnUpdateReleaseLink').href = info.release_url || '#';
      const applyBtn = document.getElementById('btnApplyUpdate');
      applyBtn.classList.toggle('hidden', !info.download_url);
      banner.classList.remove('hidden');

      if (topBtn && topBtnTxt) {
        topBtn.classList.add('has-update');
        topBtnTxt.textContent = `⬇ Cập nhật v${info.latest_version}`;
      }
      if (manual) {
        if (statusEl) statusEl.textContent = `Có bản mới v${info.latest_version}!`;
        showToast(`Đã tìm thấy bản mới v${info.latest_version} — bấm lại để tải & cập nhật ngay!`);
      }
    } else {
      if (topBtn && topBtnTxt) {
        topBtn.classList.remove('has-update');
        topBtnTxt.textContent = `Cập nhật (v${info.current_version})`;
      }
      if (manual) {
        const msg = info.error ? info.error : `Bạn đang dùng bản mới nhất (v${info.current_version}).`;
        if (statusEl) statusEl.textContent = msg;
        showToast(`✓ ${msg}`);
      }
    }
  } catch {
    if (topBtnTxt) topBtnTxt.textContent = 'Cập nhật';
    if (manual) {
      if (statusEl) statusEl.textContent = 'Không thể kết nối GitHub để kiểm tra.';
      showToast('Không thể kết nối GitHub để kiểm tra cập nhật.');
    }
  }
}

async function handleTopUpdateClick() {
  if (state.updateInfo && state.updateInfo.update_available && state.updateInfo.download_url) {
    document.getElementById('updateBanner').classList.remove('hidden');
    await applyUpdateNow();
  } else {
    await checkForUpdateUI(true);
  }
}

async function applyUpdateNow() {
  const btn = document.getElementById('btnApplyUpdate');
  const progWrap = document.getElementById('updateProgressWrap');
  const progFill = document.getElementById('updateProgressFill');
  const progText = document.getElementById('updateProgressText');

  btn.disabled = true;
  progWrap.classList.remove('hidden');
  progFill.style.width = '5%';
  progText.textContent = 'Bắt đầu tải...';

  const poller = setInterval(async () => {
    try {
      const sr = await fetch('/api/update/status');
      const st = await sr.json();
      progFill.style.width = `${st.progress_pct || 0}%`;
      progText.textContent = st.message || `${st.progress_pct || 0}%`;
    } catch {
      // Server may have exited to swap exe -> wait for relaunch
      progFill.style.width = '100%';
      progText.textContent = 'Đang khởi động lại bản mới...';
    }
  }, 600);

  try {
    const r = await fetch('/api/update/apply', { method: 'POST' });
    const res = await r.json();
    showToast(res.message || 'Đang xử lý cập nhật...');
    if (res.ok) {
      // Poll until restarted server comes back up, then reload page
      setTimeout(() => {
        const waitBoot = setInterval(async () => {
          try {
            const h = await fetch('/api/health');
            if (h.ok) {
              clearInterval(waitBoot);
              clearInterval(poller);
              location.reload();
            }
          } catch {
            // still restarting
          }
        }, 1200);
      }, 2500);
    } else {
      clearInterval(poller);
      btn.disabled = false;
    }
  } catch {
    // Expected if exe restarted quickly
  }
}

function getSelectedPlatforms() {
  const plats = [];
  if (document.getElementById('platYoutube').checked) plats.push('youtube');
  if (document.getElementById('platTiktok').checked) plats.push('tiktok');
  if (document.getElementById('platX').checked) plats.push('x');
  return plats;
}

function buildBasePayload() {
  return {
    content: document.getElementById('contentInput').value.trim(),
    platforms: getSelectedPlatforms(),
    include_substitutes: document.getElementById('optSubstitutes').checked,
    split_scenes: document.getElementById('optSplitScenes').checked,
    japan_only: document.getElementById('optJapanOnly').checked,
    prefer_jp_news: document.getElementById('optPreferJpNews').checked,
    raw_shock_mode: document.getElementById('optRawShock').checked,
    depth: document.getElementById('optDepth').value,
    language_mode: document.getElementById('optLang').value,
  };
}

async function runAnalyzeStep(autoProceedToSearch = false) {
  const payload = buildBasePayload();
  if (payload.content.length < 2) {
    showToast('Vui lòng nhập nội dung bài tin cần tìm source.');
    return;
  }
  if (!payload.platforms.length) {
    showToast('Hãy chọn ít nhất 1 nền tảng (YouTube, TikTok hoặc X).');
    return;
  }

  const btnScan = document.getElementById('btnScan');
  const btnAnalyze = document.getElementById('btnAnalyzeOnly');
  const loading = document.getElementById('loadingPanel');
  const welcome = document.getElementById('welcomeState');
  const warningsBox = document.getElementById('warningsBox');

  btnScan.disabled = true;
  btnAnalyze.disabled = true;
  welcome.classList.add('hidden');
  warningsBox.classList.add('hidden');
  loading.classList.remove('hidden');
  document.getElementById('loadingTitle').textContent = 'Bước 1/2: Đang đọc nội dung & rút ra bộ từ khóa tiếng Nhật cận chủ đề...';
  document.getElementById('loadingSub').textContent = 'Phân tích từng đoạn tin, trích xuất tên riêng, sự việc và từ khóa cốt lõi.';

  try {
    const resp = await fetch('/api/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }));
      throw new Error(err.detail || 'Lỗi khi phân tích nội dung');
    }
    const plan = await resp.json();
    state.understanding = plan.understanding || null;
    state.editableScenes = JSON.parse(JSON.stringify(plan.scenes || []));
    state.planDirty = false;

    document.getElementById('resultsSection').classList.remove('hidden');
    document.getElementById('scenePlanBody').classList.remove('hidden');
    document.getElementById('btnTogglePlan').textContent = 'Thu gọn';
    document.getElementById('metaSummary').textContent =
      `Đã đọc toàn bài (${state.editableScenes.length} diễn biến) · ${plan.mode_used}`;
    renderUnderstanding();
    renderScenePlan();

    if (autoProceedToSearch) {
      // Immediately proceed to Step 2 using the exact extracted scenes/keywords!
      await runSearch(true);
    } else {
      document.getElementById('resultsBodyWrap').classList.add('hidden');
      const rescanBtn = document.getElementById('btnRescanCustom');
      rescanBtn.textContent = '🔍 Bước 2: Tìm source theo bộ từ khóa này';
      rescanBtn.classList.remove('hidden');
      showToast('Bước 1 hoàn tất! Kiểm tra/chỉnh từ khóa rồi bấm "Bước 2: Tìm source".');
    }
  } catch (err) {
    showToast(`Lỗi: ${err.message}`);
  } finally {
    if (!autoProceedToSearch) {
      btnScan.disabled = false;
      btnAnalyze.disabled = false;
      loading.classList.add('hidden');
    }
  }
}

async function runSearch(useCustomPlan = false) {
  const payload = buildBasePayload();
  if (payload.content.length < 2) {
    showToast('Vui lòng nhập nội dung bài tin cần tìm source.');
    return;
  }
  if (!payload.platforms.length) {
    showToast('Hãy chọn ít nhất 1 nền tảng (YouTube, TikTok hoặc X).');
    return;
  }

  const btnScan = document.getElementById('btnScan');
  const btnAnalyze = document.getElementById('btnAnalyzeOnly');
  const loading = document.getElementById('loadingPanel');
  const welcome = document.getElementById('welcomeState');
  const warningsBox = document.getElementById('warningsBox');

  btnScan.disabled = true;
  btnAnalyze.disabled = true;
  welcome.classList.add('hidden');
  warningsBox.classList.add('hidden');
  loading.classList.remove('hidden');
  document.getElementById('loadingTitle').textContent = 'Bước 2/2: Đang quét YouTube, TikTok & X theo bộ từ khóa cận chủ đề...';
  document.getElementById('loadingSub').textContent = 'Ưu tiên clip hiện trường thật, đài thời sự Nhật và lọc sát từ khóa cốt lõi.';

  if (useCustomPlan && state.editableScenes.length) {
    payload.custom_scenes = state.editableScenes;
    if (state.understanding) payload.custom_understanding = state.understanding;
  }

  try {
    const resp = await fetch('/api/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }));
      throw new Error(err.detail || 'Lỗi khi quét source');
    }
    const data = await resp.json();
    applySearchResponse(data);
  } catch (err) {
    showToast(`Lỗi: ${err.message}`);
  } finally {
    btnScan.disabled = false;
    btnAnalyze.disabled = false;
    loading.classList.add('hidden');
  }
}

function applySearchResponse(data) {
  state.lastResponse = data;
  state.understanding = data.understanding || state.understanding;
  state.editableScenes = JSON.parse(JSON.stringify(data.scenes || []));
  state.planDirty = false;
  state.filterMatch = 'all';
  state.filterPlatform = 'all';
  state.filterJpNewsOnly = false;
  state.filterShockOnly = false;
  state.filterScene = 'all';

  document.getElementById('welcomeState').classList.add('hidden');
  document.getElementById('resultsSection').classList.remove('hidden');
  document.getElementById('resultsBodyWrap').classList.remove('hidden');
  document.getElementById('btnRescanCustom').classList.add('hidden');

  // Warnings
  const wb = document.getElementById('warningsBox');
  if (data.warnings && data.warnings.length) {
    wb.innerHTML = '<strong>Lưu ý khi quét:</strong><br>' + data.warnings.map(escapeHtml).join('<br>');
    wb.classList.remove('hidden');
  } else {
    wb.classList.add('hidden');
  }

  // Summary
  const st = data.stats || {};
  document.getElementById('metaSummary').textContent =
    `${st.total || 0} source · ${st.queries_executed || 0} truy vấn · ${st.elapsed_sec || 0}s · ${data.mode_used}`;

  // Counts
  document.getElementById('cntAll').textContent = String(st.total || 0);
  document.getElementById('cntDirect').textContent = String(st.by_match_type?.direct || 0);
  document.getElementById('cntSub').textContent = String(st.by_match_type?.substitute || 0);
  document.getElementById('cntYt').textContent = String(st.by_platform?.youtube || 0);
  document.getElementById('cntTt').textContent = String(st.by_platform?.tiktok || 0);
  document.getElementById('cntX').textContent = String(st.by_platform?.x || 0);
  document.getElementById('cntJpNews').textContent = String(st.jp_news_channels || 0);
  document.getElementById('cntShock').textContent = String(st.raw_shock_count || 0);

  // Scene filter dropdown
  const selScene = document.getElementById('filterScene');
  if ((data.scenes || []).length > 1) {
    selScene.innerHTML = '<option value="all">Mọi phân cảnh</option>' +
      data.scenes.map((s) => `<option value="${s.scene_index}">Cảnh ${s.scene_index + 1}: ${escapeHtml(s.visual_theme)}</option>`).join('');
    selScene.classList.remove('hidden');
  } else {
    selScene.classList.add('hidden');
  }

  // Reset active filter UI
  document.querySelectorAll('#matchFilterTabs .tab-btn').forEach((b) => b.classList.toggle('active', b.dataset.match === 'all'));
  document.querySelectorAll('#platformFilterPills .pf-pill').forEach((b) => b.classList.toggle('active', b.dataset.plat === 'all'));
  document.getElementById('btnFilterJpNews')?.classList.remove('active');
  document.getElementById('btnFilterShock')?.classList.remove('active');

  renderUnderstanding();
  renderScenePlan();
  renderResults();
}

function renderUnderstanding() {
  const box = document.getElementById('understandingBox');
  const u = state.understanding;
  if (!u || (!u.global_keywords?.length && !u.headline_ja)) {
    box.classList.add('hidden');
    return;
  }
  const kwHtml = (u.global_keywords || []).map((k) => `<span class="core-kw-pill">${escapeHtml(k)}</span>`).join('');
  box.innerHTML = `
    <div class="understanding-head">
      <div style="font-weight:800;font-size:13.5px;color:#fff">🎯 Đọc hiểu toàn bộ bài tin (${u.total_chars || 0} ký tự · ${u.total_beats || 1} diễn biến)</div>
      ${u.main_subject ? `<span class="understanding-subject">Chủ thể neo toàn bài: ${escapeHtml(u.main_subject)}</span>` : ''}
    </div>
    ${u.headline_ja ? `<div class="understanding-ja"><strong>🇯🇵 Tóm tắt ý chính (日本語):</strong> ${escapeHtml(u.headline_ja)}</div>` : ''}
    ${u.story_summary_vi ? `<div class="understanding-vi">${escapeHtml(u.story_summary_vi)}</div>` : ''}
    <div class="core-kw-row"><span class="muted-sm">Từ khóa xương sống neo mọi đoạn tin:</span>${kwHtml}</div>
  `;
  box.classList.remove('hidden');
}

function buildQuickPlatformLinks(query) {
  const enc = encodeURIComponent(query);
  return `
    <span class="q-jumps">
      <a href="https://www.youtube.com/results?search_query=${enc}" target="_blank" rel="noopener noreferrer" title="Mở tìm trực tiếp trên YouTube">YT</a>
      <a href="https://www.tiktok.com/search?q=${enc}" target="_blank" rel="noopener noreferrer" title="Mở tìm trực tiếp trên TikTok">TT</a>
      <a href="https://x.com/search?q=${enc}&f=video" target="_blank" rel="noopener noreferrer" title="Mở tìm video trực tiếp trên X">X</a>
    </span>
  `;
}

function renderScenePlan() {
  const container = document.getElementById('scenePlanBody');
  container.innerHTML = state.editableScenes.map((sc, sIdx) => {
    const directChips = sc.direct_queries.map((q, qIdx) => `
      <span class="q-chip direct" title="${escapeHtml(q.reason)}">
        🎯 ${escapeHtml(q.query)}
        ${buildQuickPlatformLinks(q.query)}
        <button data-remove-q="direct" data-s="${sIdx}" data-q="${qIdx}" title="Xóa từ khóa">×</button>
      </span>
    `).join('');

    const subChips = sc.substitute_queries.map((q, qIdx) => `
      <span class="q-chip substitute" title="${escapeHtml(q.reason)}">
        🔄 ${escapeHtml(q.query)}
        ${buildQuickPlatformLinks(q.query)}
        <button data-remove-q="substitute" data-s="${sIdx}" data-q="${qIdx}" title="Xóa từ khóa">×</button>
      </span>
    `).join('');

    const coreKwHtml = (sc.extracted_keywords || []).length
      ? `<div class="core-kw-row"><span class="muted-sm">Từ khóa cốt lõi rút từ bài:</span>${sc.extracted_keywords.map((k) => `<span class="core-kw-pill">${escapeHtml(k)}</span>`).join('')}</div>`
      : '';
    const jaBoxHtml = (sc.translated_ja || coreKwHtml)
      ? `<div class="scene-ja-box">
          ${sc.translated_ja ? `<div><strong>🇯🇵 Nội dung đọc sang tiếng Nhật:</strong> ${escapeHtml(sc.translated_ja)}</div>` : ''}
          ${coreKwHtml}
        </div>`
      : '';

    return `
      <div class="scene-row">
        <div class="scene-row-head">
          <span class="scene-badge">Đoạn tin ${sc.scene_index + 1}</span>
          <span class="scene-theme">${escapeHtml(sc.visual_theme)}</span>
        </div>
        <div class="scene-quote">"${escapeHtml(sc.scene_text)}"</div>
        ${jaBoxHtml}
        <div class="query-chips-wrap">
          ${directChips}
          ${subChips}
          <button class="btn-add-q" data-add-q="direct" data-s="${sIdx}">+ Từ khóa trực tiếp</button>
          <button class="btn-add-q" data-add-q="substitute" data-s="${sIdx}">+ Ý tưởng B-roll thay thế</button>
        </div>
      </div>
    `;
  }).join('');
}

function getFilteredResults() {
  if (!state.lastResponse) return [];
  let items = [...(state.lastResponse.results || [])];

  if (state.filterMatch !== 'all') {
    items = items.filter((x) => x.match_type === state.filterMatch);
  }
  if (state.filterPlatform !== 'all') {
    items = items.filter((x) => x.platform === state.filterPlatform);
  }
  if (state.filterJpNewsOnly) {
    items = items.filter((x) => x.is_japan_news_channel);
  }
  if (state.filterShockOnly) {
    items = items.filter((x) => x.is_raw_shock);
  }
  if (state.filterScene !== 'all') {
    items = items.filter((x) => String(x.scene_index) === String(state.filterScene));
  }

  if (state.sortBy === 'views') {
    items.sort((a, b) => (b.views || 0) - (a.views || 0));
  } else if (state.sortBy === 'duration_asc') {
    items.sort((a, b) => (a.duration_sec ?? 999999) - (b.duration_sec ?? 999999));
  } else {
    items.sort((a, b) => b.relevance_score - a.relevance_score);
  }
  return items;
}

function isSaved(id) {
  return state.shortlist.some((x) => x.id === id);
}

function renderResults() {
  const grid = document.getElementById('resultsGrid');
  const empty = document.getElementById('emptyFiltered');
  const items = getFilteredResults();

  if (!items.length) {
    grid.innerHTML = '';
    empty.classList.remove('hidden');
    return;
  }
  empty.classList.add('hidden');

  const multiScene = (state.lastResponse?.scenes?.length || 0) > 1;

  grid.innerHTML = items.map((item) => {
    const saved = isSaved(item.id);
    const platLabel = item.platform === 'youtube' ? 'YouTube' : item.platform === 'tiktok' ? 'TikTok' : 'X';
    const matchLabel = item.match_type === 'direct' ? '🎯 Trực tiếp' : '🔄 Thay thế tương đương';

    const mediaHtml = item.thumbnail
      ? `<img src="${escapeHtml(item.thumbnail)}" alt="${escapeHtml(item.title)}" loading="lazy" onerror="this.style.display='none';this.nextElementSibling.classList.remove('hidden')" />
         <div class="card-media-fallback plat-${item.platform} hidden"><div class="fallback-quote">${escapeHtml(item.snippet || item.title)}</div></div>`
      : `<div class="card-media-fallback plat-${item.platform}"><div class="fallback-quote">${escapeHtml(item.snippet || item.title)}</div></div>`;

    const metaParts = [];
    if (multiScene) metaParts.push(`Đoạn ${item.scene_index + 1}`);
    if (item.is_raw_shock) metaParts.push('🔥 Sốc/Hiện trường');
    if (item.is_japan_news_channel) metaParts.push('📺 Đài Nhật');
    if (item.author) metaParts.push(item.author);
    if (item.views_text) metaParts.push(`${item.views_text} views`);
    if (item.is_short) metaParts.push('Short/Dọc');

    return `
      <article class="source-card ${saved ? 'saved' : ''}">
        <div class="card-media" data-preview="${escapeHtml(item.id)}">
          ${mediaHtml}
          <div class="media-overlay-top">
            <span class="plat-badge ${item.platform}">${platLabel}</span>
            <span class="match-badge ${item.match_type}">${matchLabel}</span>
          </div>
          <div class="media-overlay-bottom">
            <span class="score-pill">Khớp ${item.relevance_score}%</span>
            ${item.duration_text ? `<span class="duration-pill">${escapeHtml(item.duration_text)}</span>` : ''}
          </div>
        </div>
        <div class="card-body">
          <h3 class="card-title"><a href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.title)}</a></h3>
          <div class="card-meta">${metaParts.map(escapeHtml).join(' · ')}</div>
          <div class="reason-box ${item.match_type}">
            <strong>${item.match_type === 'direct' ? 'Lý do khớp:' : 'Gợi ý thay thế:'}</strong> ${escapeHtml(item.match_reason)}
          </div>
          <div class="card-query">Truy vấn: <code>${escapeHtml(item.matched_query)}</code></div>
        </div>
        <div class="card-footer">
          <div class="card-actions">
            <button class="btn-card" data-preview="${escapeHtml(item.id)}">▶ Xem</button>
            <a class="btn-card" href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">Mở ↗</a>
            <button class="btn-card" data-copy-url="${escapeHtml(item.url)}">Copy</button>
          </div>
          <button class="btn-card ${saved ? 'star-active' : ''}" data-toggle-save="${escapeHtml(item.id)}">
            ${saved ? '★ Đã lưu' : '☆ Lưu'}
          </button>
        </div>
      </article>
    `;
  }).join('');
}

function findItemById(id) {
  return (state.lastResponse?.results || []).find((x) => x.id === id) || state.shortlist.find((x) => x.id === id);
}

function toggleSaveItem(id) {
  const idx = state.shortlist.findIndex((x) => x.id === id);
  if (idx >= 0) {
    state.shortlist.splice(idx, 1);
    showToast('Đã bỏ khỏi giỏ source');
  } else {
    const item = findItemById(id);
    if (item) {
      state.shortlist.push(item);
      showToast('Đã lưu vào giỏ source ★');
    }
  }
  saveShortlist();
  renderResults();
  renderShortlistDrawer();
}

function renderShortlistDrawer() {
  const body = document.getElementById('shortlistItems');
  if (!state.shortlist.length) {
    body.innerHTML = '<div class="empty-state">Chưa có source nào trong giỏ. Hãy bấm <strong>☆ Lưu</strong> trên các thẻ kết quả.</div>';
    return;
  }
  body.innerHTML = state.shortlist.map((it) => `
    <div class="shortlist-item">
      <div>
        <a class="shortlist-item-title" href="${escapeHtml(it.url)}" target="_blank" rel="noopener noreferrer">
          [${it.platform.toUpperCase()}] ${escapeHtml(it.title)}
        </a>
        <div class="shortlist-item-meta">
          Cảnh ${it.scene_index + 1} · ${it.match_type === 'direct' ? '🎯 Trực tiếp' : '🔄 Thay thế'} · ${it.relevance_score}%
        </div>
      </div>
      <button class="icon-btn" data-remove-shortlist="${escapeHtml(it.id)}" title="Xóa">✕</button>
    </div>
  `).join('');
}

function openPreview(item) {
  state.previewItem = item;
  const modal = document.getElementById('previewModal');
  const badge = document.getElementById('previewBadge');
  const title = document.getElementById('previewTitle');
  const body = document.getElementById('previewBody');
  const reason = document.getElementById('previewReason');
  const openBtn = document.getElementById('btnPreviewOpen');

  badge.textContent = `${item.platform.toUpperCase()} · ${item.match_type === 'direct' ? 'TRỰC TIẾP' : 'THAY THẾ TƯƠNG ĐƯƠNG'}`;
  title.textContent = item.title;
  reason.textContent = `💡 ${item.match_reason}`;
  openBtn.href = item.url;

  if (item.platform === 'youtube' && item.embed_url) {
    body.innerHTML = `<iframe src="${escapeHtml(item.embed_url)}" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe>`;
  } else if (item.platform === 'tiktok' && item.embed_url) {
    body.innerHTML = `<iframe src="${escapeHtml(item.embed_url)}" allowfullscreen></iframe>`;
  } else {
    body.innerHTML = `
      <div style="padding:18px;background:#0e121d;border-radius:12px;border:1px solid var(--border)">
        ${item.thumbnail ? `<img src="${escapeHtml(item.thumbnail)}" style="width:100%;max-height:300px;object-fit:contain;border-radius:8px;margin-bottom:12px" />` : ''}
        <p style="margin:0 0 8px;font-weight:700">${escapeHtml(item.author || 'X / Social Post')}</p>
        <p style="margin:0 0 12px;line-height:1.6;color:#dbeafe">${escapeHtml(item.snippet || item.title)}</p>
        <p class="muted-sm">Bấm <strong>Mở trên nền tảng gốc ↗</strong> để xem đầy đủ video/thread trên ${item.platform.toUpperCase()}.</p>
      </div>
    `;
  }
  modal.classList.remove('hidden');
}

async function exportItems(items, format) {
  if (!items.length) {
    showToast('Không có source nào để xuất.');
    return;
  }
  const resp = await fetch('/api/export', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ format, items, project_title: 'SourceScout B-Roll List' }),
  });
  const blob = await resp.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = format === 'csv' ? 'sourcescout.csv' : format === 'json' ? 'sourcescout.json' : 'sourcescout.md';
  a.click();
  URL.revokeObjectURL(url);
  showToast(`Đã xuất ${items.length} source (${format.toUpperCase()})`);
}

// Settings modal logic
function syncProviderFields() {
  const p = document.getElementById('setAiProvider').value;
  document.getElementById('geminiFields').classList.toggle('hidden', p !== 'gemini');
  document.getElementById('openaiFields').classList.toggle('hidden', p !== 'openai_compat');
}

async function openSettings() {
  const r = await fetch('/api/settings');
  const s = await r.json();
  document.getElementById('setAiProvider').value = s.ai_provider || 'none';
  document.getElementById('setGeminiKey').value = '';
  document.getElementById('setGeminiModel').value = s.gemini_model || 'gemini-2.5-flash';
  document.getElementById('setOpenaiBase').value = s.openai_base_url || 'https://api.openai.com/v1';
  document.getElementById('setOpenaiKey').value = '';
  document.getElementById('setOpenaiModel').value = s.openai_model || 'gpt-4o-mini';
  document.getElementById('setSerperKey').value = '';
  document.getElementById('setTavilyKey').value = '';
  document.getElementById('setYoutubeKey').value = '';
  document.getElementById('setAutoUpdate').checked = s.auto_update !== false;
  document.getElementById('manualUpdateStatus').textContent = '';

  document.getElementById('geminiStatus').textContent = s.gemini_api_key_set ? `✓ Đã lưu (${s.gemini_api_key_masked})` : '';
  document.getElementById('openaiStatus').textContent = s.openai_api_key_set ? `✓ Đã lưu (${s.openai_api_key_masked})` : '';
  document.getElementById('serperStatus').textContent = s.serper_api_key_set ? `✓ Đã lưu (${s.serper_api_key_masked})` : '';
  document.getElementById('tavilyStatus').textContent = s.tavily_api_key_set ? `✓ Đã lưu (${s.tavily_api_key_masked})` : '';
  document.getElementById('ytStatus').textContent = s.youtube_api_key_set ? `✓ Đã lưu (${s.youtube_api_key_masked})` : '';

  document.getElementById('settingsSavedMsg').textContent = '';
  syncProviderFields();
  document.getElementById('settingsModal').classList.remove('hidden');
}

async function openHistory() {
  const modal = document.getElementById('historyModal');
  const list = document.getElementById('historyList');
  list.innerHTML = '<div class="muted-sm">Đang tải lịch sử...</div>';
  modal.classList.remove('hidden');

  const r = await fetch('/api/history');
  const items = await r.json();
  if (!items.length) {
    list.innerHTML = '<div class="empty-state">Chưa có lịch sử tìm kiếm nào.</div>';
    return;
  }
  list.innerHTML = items.map((h) => `
    <div class="history-row" data-load-history="${escapeHtml(h.session_id)}">
      <div style="font-weight:600;font-size:13.5px;margin-bottom:4px">${escapeHtml(h.content_preview)}</div>
      <div class="muted-sm">
        ${h.stats?.total || 0} source (YT: ${h.stats?.by_platform?.youtube || 0} · TT: ${h.stats?.by_platform?.tiktok || 0} · X: ${h.stats?.by_platform?.x || 0}) · ${escapeHtml(h.mode_used || '')}
      </div>
    </div>
  `).join('');
}

// Event bindings
document.addEventListener('DOMContentLoaded', () => {
  updateShortlistBadge();
  refreshHealth();
  checkForUpdateUI(false);

  document.getElementById('btnTopUpdate').addEventListener('click', handleTopUpdateClick);
  document.getElementById('btnApplyUpdate').addEventListener('click', applyUpdateNow);
  document.getElementById('btnCheckUpdateManual').addEventListener('click', () => checkForUpdateUI(true));

  const updateArticleCounter = () => {
    const val = document.getElementById('contentInput').value.trim();
    const paras = val ? val.split(/\n+/).filter((x) => x.trim().length > 0).length : 0;
    document.getElementById('articleCounter').textContent = `${val.length.toLocaleString()} ký tự · ${paras} đoạn tin`;
  };
  document.getElementById('contentInput').addEventListener('input', updateArticleCounter);
  updateArticleCounter();

  // Sample script buttons
  document.querySelectorAll('.chip-sample').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.getElementById('contentInput').value = SAMPLES[btn.dataset.sample] || '';
      updateArticleCounter();
      showToast('Đã nạp bài tin mẫu dài — bấm "⚡ Đọc & Quét ngay" hoặc "🧠 1. Đọc & Sinh từ khóa"!');
    });
  });

  document.getElementById('btnAnalyzeOnly').addEventListener('click', () => runAnalyzeStep(false));
  document.getElementById('btnScan').addEventListener('click', () => runAnalyzeStep(true));
  document.getElementById('btnRescanCustom').addEventListener('click', () => runSearch(true));

  document.getElementById('btnTogglePlan').addEventListener('click', (e) => {
    const body = document.getElementById('scenePlanBody');
    const hidden = body.classList.toggle('hidden');
    e.target.textContent = hidden ? 'Mở rộng' : 'Thu gọn';
  });

  // Scene plan chip add/remove
  document.getElementById('scenePlanBody').addEventListener('click', (e) => {
    const rm = e.target.closest('[data-remove-q]');
    if (rm) {
      const type = rm.dataset.removeQ;
      const sIdx = Number(rm.dataset.s);
      const qIdx = Number(rm.dataset.q);
      const key = type === 'direct' ? 'direct_queries' : 'substitute_queries';
      state.editableScenes[sIdx][key].splice(qIdx, 1);
      state.planDirty = true;
      document.getElementById('btnRescanCustom').classList.remove('hidden');
      renderScenePlan();
      return;
    }
    const add = e.target.closest('[data-add-q]');
    if (add) {
      const type = add.dataset.addQ;
      const sIdx = Number(add.dataset.s);
      const q = prompt(type === 'direct' ? 'Nhập từ khóa tìm kiếm trực tiếp mới:' : 'Nhập từ khóa B-roll thay thế tương đương mới:');
      if (q && q.trim()) {
        const sc = state.editableScenes[sIdx];
        const key = type === 'direct' ? 'direct_queries' : 'substitute_queries';
        sc[key].push({
          query: q.trim(),
          match_type: type,
          reason: type === 'direct' ? 'Từ khóa trực tiếp bạn thêm thủ công' : 'B-roll thay thế bạn thêm thủ công',
          language: 'ja',
          scene_index: sc.scene_index,
          scene_text: sc.scene_text,
          core_keywords: sc.extracted_keywords || [],
          global_keywords: state.understanding?.global_keywords || [],
        });
        state.planDirty = true;
        document.getElementById('btnRescanCustom').classList.remove('hidden');
        renderScenePlan();
      }
    }
  });

  // Filters & sorting
  document.getElementById('matchFilterTabs').addEventListener('click', (e) => {
    const btn = e.target.closest('.tab-btn');
    if (!btn) return;
    state.filterMatch = btn.dataset.match;
    document.querySelectorAll('#matchFilterTabs .tab-btn').forEach((b) => b.classList.toggle('active', b === btn));
    renderResults();
  });

  document.getElementById('platformFilterPills').addEventListener('click', (e) => {
    const btn = e.target.closest('.pf-pill');
    if (!btn) return;
    if (btn.dataset.jpnews === 'toggle') {
      state.filterJpNewsOnly = !state.filterJpNewsOnly;
      btn.classList.toggle('active', state.filterJpNewsOnly);
      renderResults();
      return;
    }
    if (btn.dataset.shock === 'toggle') {
      state.filterShockOnly = !state.filterShockOnly;
      btn.classList.toggle('active', state.filterShockOnly);
      renderResults();
      return;
    }
    state.filterPlatform = btn.dataset.plat;
    document.querySelectorAll('#platformFilterPills .pf-pill[data-plat]').forEach((b) => b.classList.toggle('active', b === btn));
    renderResults();
  });

  document.getElementById('filterScene').addEventListener('change', (e) => {
    state.filterScene = e.target.value;
    renderResults();
  });

  document.getElementById('sortBy').addEventListener('change', (e) => {
    state.sortBy = e.target.value;
    renderResults();
  });

  // Card actions delegation
  document.getElementById('resultsGrid').addEventListener('click', (e) => {
    const saveBtn = e.target.closest('[data-toggle-save]');
    if (saveBtn) {
      toggleSaveItem(saveBtn.dataset.toggleSave);
      return;
    }
    const copyBtn = e.target.closest('[data-copy-url]');
    if (copyBtn) {
      navigator.clipboard.writeText(copyBtn.dataset.copyUrl);
      showToast('Đã copy link nguồn!');
      return;
    }
    const prevEl = e.target.closest('[data-preview]');
    if (prevEl) {
      const item = findItemById(prevEl.dataset.preview);
      if (item) openPreview(item);
    }
  });

  // Export current filtered results
  document.getElementById('btnExportAllCsv').addEventListener('click', () => exportItems(getFilteredResults(), 'csv'));
  document.getElementById('btnExportAllMd').addEventListener('click', () => exportItems(getFilteredResults(), 'markdown'));

  // Drawer
  const openDrawer = () => {
    renderShortlistDrawer();
    document.getElementById('drawerBackdrop').classList.remove('hidden');
    document.getElementById('shortlistDrawer').classList.remove('hidden');
  };
  const closeDrawer = () => {
    document.getElementById('drawerBackdrop').classList.add('hidden');
    document.getElementById('shortlistDrawer').classList.add('hidden');
  };
  document.getElementById('btnShortlist').addEventListener('click', openDrawer);
  document.getElementById('btnCloseDrawer').addEventListener('click', closeDrawer);
  document.getElementById('drawerBackdrop').addEventListener('click', closeDrawer);

  document.getElementById('shortlistItems').addEventListener('click', (e) => {
    const rm = e.target.closest('[data-remove-shortlist]');
    if (rm) toggleSaveItem(rm.dataset.removeShortlist);
  });

  document.getElementById('btnCopyShortlistLinks').addEventListener('click', () => {
    if (!state.shortlist.length) return showToast('Giỏ đang trống.');
    navigator.clipboard.writeText(state.shortlist.map((x) => x.url).join('\n'));
    showToast(`Đã copy ${state.shortlist.length} đường link!`);
  });

  document.getElementById('btnCopyYtdlp').addEventListener('click', () => {
    if (!state.shortlist.length) return showToast('Giỏ đang trống.');
    const cmds = state.shortlist.map((x) => `yt-dlp "${x.url}"`).join('\n');
    navigator.clipboard.writeText(cmds);
    showToast('Đã copy danh sách lệnh yt-dlp!');
  });

  document.getElementById('btnExportShortlistCsv').addEventListener('click', () => exportItems(state.shortlist, 'csv'));
  document.getElementById('btnExportShortlistMd').addEventListener('click', () => exportItems(state.shortlist, 'markdown'));
  document.getElementById('btnClearShortlist').addEventListener('click', () => {
    state.shortlist = [];
    saveShortlist();
    renderResults();
    renderShortlistDrawer();
    showToast('Đã xóa sạch giỏ source');
  });

  // Preview modal
  const closePreview = () => {
    document.getElementById('previewModal').classList.add('hidden');
    document.getElementById('previewBody').innerHTML = '';
  };
  document.getElementById('btnClosePreview').addEventListener('click', closePreview);
  document.getElementById('btnPreviewCopyCmd').addEventListener('click', () => {
    if (!state.previewItem) return;
    navigator.clipboard.writeText(`yt-dlp "${state.previewItem.url}"`);
    showToast('Đã copy lệnh yt-dlp!');
  });

  // Settings modal
  document.getElementById('btnSettings').addEventListener('click', openSettings);
  document.getElementById('setAiProvider').addEventListener('change', syncProviderFields);
  const closeSettings = () => document.getElementById('settingsModal').classList.add('hidden');
  document.getElementById('btnCloseSettings').addEventListener('click', closeSettings);
  document.getElementById('btnCancelSettings').addEventListener('click', closeSettings);

  document.getElementById('settingsForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = {
      ai_provider: document.getElementById('setAiProvider').value,
      gemini_api_key: document.getElementById('setGeminiKey').value,
      gemini_model: document.getElementById('setGeminiModel').value,
      openai_base_url: document.getElementById('setOpenaiBase').value,
      openai_api_key: document.getElementById('setOpenaiKey').value,
      openai_model: document.getElementById('setOpenaiModel').value,
      serper_api_key: document.getElementById('setSerperKey').value,
      tavily_api_key: document.getElementById('setTavilyKey').value,
      youtube_api_key: document.getElementById('setYoutubeKey').value,
      auto_update: document.getElementById('setAutoUpdate').checked,
    };
    await fetch('/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    document.getElementById('settingsSavedMsg').textContent = '✓ Đã lưu cấu hình thành công!';
    refreshHealth();
    setTimeout(closeSettings, 650);
  });

  // History modal
  document.getElementById('btnHistory').addEventListener('click', openHistory);
  document.getElementById('btnCloseHistory').addEventListener('click', () => document.getElementById('historyModal').classList.add('hidden'));
  document.getElementById('historyList').addEventListener('click', async (e) => {
    const row = e.target.closest('[data-load-history]');
    if (!row) return;
    const r = await fetch(`/api/history/${row.dataset.loadHistory}`);
    if (r.ok) {
      const data = await r.json();
      document.getElementById('contentInput').value = data.content || '';
      applySearchResponse(data);
      document.getElementById('historyModal').classList.add('hidden');
      showToast('Đã khôi phục phiên quét từ lịch sử');
    }
  });
});
