/* 影视库 front-end — vanilla JS, works from file:// (data loaded via <script>, no fetch) */
(function () {
  'use strict';

  var LIB = window.LIBRARY || { movies: [] };
  var CONFIG = LIB.config || window.MOVIE_CONFIG || { nasHost: '', nasShare: 'Movie' };

  // ---------- i18n (zh default, toggle in the header) ----------
  var I18N = {
    zh: {
      doc_title: '影视库', logo: '影', brand: '影视库', brandsub: '本地影库',
      search_ph: '搜索片名、原名、演员、导演…',
      lang_all: '全部语言', lang_zh: '中文', lang_en: '英文', lang_ja: '日文', lang_ko: '韩文', lang_other: '其他',
      decade_title: '年代', decade_all: '全部年代', decade_n: '{d} 年代 ({n})',
      rating_title: '评分', rate_all: '全部评分', rate_8: '8 分以上', rate_7: '7 分以上', rate_6: '6 分以上', rate_low: '6 分以下',
      only_raw: '未识别', sort_title: '排序',
      sort_rating: '评分 高→低', sort_year: '年份 新→旧', sort_year_asc: '年份 旧→新',
      sort_title_o: '片名 A→Z', sort_runtime: '时长 长→短', sort_size: '文件 大→小', sort_random: '随机',
      reset: '重置', empty: '没有匹配的影片，换个筛选条件试试。', more: '加载更多', close: '关闭',
      footer: '© 2026 影视库 · 本地浏览', lang_toggle: 'EN', lang_toggle_title: '切换语言 / Switch language',
      lang_label_zh: '中文', lang_label_en: '英文', lang_label_ja: '日文', lang_label_ko: '韩文', lang_label_other: '其他',
      unidentified: '未识别', unnamed: '未命名',
      stat: '<b>{matched}</b> 部电影 · {files} 个文件', stat_raw: ' · {raw} 未识别',
      result: '共 <b>{n}</b> / {total} 部影片', result_q: ' · 搜索「{q}」', result_raw: ' · 仅未识别',
      runtime_hm: '{h} 小时 {m} 分', runtime_h: '{h} 小时', runtime_m: '{m} 分钟', votes: '{n} 票',
      play_all: '▶ 可播', play_all_tip: '浏览器可直接播放（电脑 / iPhone / iPad 都可以）',
      play_desk: '▶ 电脑', play_desk_tip: '电脑浏览器可播；iPhone / iPad 不能直接播，需用 VLC 等外部播放器',
      play_none: '↗ 外部', play_none_tip: '浏览器无法直接播放，需用 VLC / PotPlayer 等外部播放器',
      play_big: '▶ 在浏览器播放', play_sm: '▶ 播放', trailer: '▶ 预告片',
      pnote_default: '浏览器不能直接播放，请用下面的方式打开',
      help_summary: '不能直接播放 / iPhone·iPad 怎么打开？',
      help_1: '绿色「▶ 可播」：电脑和 iPhone / iPad 浏览器里都能直接播，点「在浏览器播放」。',
      help_2: '黄色「▶ 电脑」：电脑浏览器可播，iPhone / iPad 不能播（多为 MKV 容器）。在 iPhone / iPad 上复制文件的「复制SMB」链接，打开 VLC → 网络串流(Open Network Stream)，或 Infuse / nPlayer 添加地址 → 粘贴播放。',
      help_3: '灰色「↗ 外部」：编码或音轨浏览器不支持（DTS / AC3 音轨、10bit、RMVB 等）。电脑上点「复制路径」→ 在 PotPlayer / VLC 里 Ctrl+V；手机 / iPad 用「复制SMB」→ VLC 粘贴。',
      help_4: '家里内网直接可用；在外面需先连上内网（Tailscale 等）才能访问 {host}。',
      files_n: '文件（{n}）', copy_path: '复制路径', copy_smb: '复制SMB', copied: '已复制',
      player_err: '这个浏览器无法解码该文件（{reason}）。请用 VLC / PotPlayer，或复制 SMB 链接后用 VLC 打开。',
      director: '导演', cast: '主演', subs: '字幕'
    },
    en: {
      doc_title: 'Movie Library', logo: 'M', brand: 'Movie Library', brandsub: 'Local Library',
      search_ph: 'Search title, original title, cast, director…',
      lang_all: 'All languages', lang_zh: 'Chinese', lang_en: 'English', lang_ja: 'Japanese', lang_ko: 'Korean', lang_other: 'Other',
      decade_title: 'Decade', decade_all: 'All decades', decade_n: '{d}s ({n})',
      rating_title: 'Rating', rate_all: 'All ratings', rate_8: '8+', rate_7: '7+', rate_6: '6+', rate_low: 'Below 6',
      only_raw: 'Unidentified', sort_title: 'Sort',
      sort_rating: 'Rating: high → low', sort_year: 'Year: new → old', sort_year_asc: 'Year: old → new',
      sort_title_o: 'Title: A → Z', sort_runtime: 'Runtime: long → short', sort_size: 'Size: large → small', sort_random: 'Random',
      reset: 'Reset', empty: 'No matching movies. Try different filters.', more: 'Load more', close: 'Close',
      footer: '© 2026 Movie Library · Local browsing', lang_toggle: '中文', lang_toggle_title: '切换语言 / Switch language',
      lang_label_zh: 'Chinese', lang_label_en: 'English', lang_label_ja: 'Japanese', lang_label_ko: 'Korean', lang_label_other: 'Other',
      unidentified: 'Unidentified', unnamed: 'Untitled',
      stat: '<b>{matched}</b> movies · {files} files', stat_raw: ' · {raw} unidentified',
      result: '<b>{n}</b> of {total} movies', result_q: ' · Search "{q}"', result_raw: ' · Unidentified only',
      runtime_hm: '{h}h {m}m', runtime_h: '{h}h', runtime_m: '{m} min', votes: '{n} votes',
      play_all: '▶ Playable', play_all_tip: 'Plays directly in the browser (desktop, iPhone and iPad)',
      play_desk: '▶ Desktop', play_desk_tip: 'Plays in desktop browsers; use an external player such as VLC on iPhone / iPad',
      play_none: '↗ External', play_none_tip: 'Cannot play in the browser — use VLC / PotPlayer or another external player',
      play_big: '▶ Play in browser', play_sm: '▶ Play', trailer: '▶ Trailer',
      pnote_default: 'This browser cannot play the file directly — use one of the options below',
      help_summary: "Can't play directly? / How to open on iPhone & iPad",
      help_1: 'Green "▶ Playable": plays in desktop and iPhone / iPad browsers — click "Play in browser".',
      help_2: 'Yellow "▶ Desktop": plays in desktop browsers only (usually MKV container). On iPhone / iPad copy the "Copy SMB" link, then open VLC → Open Network Stream, or add it in Infuse / nPlayer.',
      help_3: 'Grey "↗ External": codec/audio unsupported by browsers (DTS / AC3, 10-bit, RMVB…). On desktop click "Copy path" and paste into PotPlayer / VLC; on mobile use "Copy SMB" with VLC.',
      help_4: 'Works on your home network; from outside connect to your LAN first (Tailscale etc.) to reach {host}.',
      files_n: 'Files ({n})', copy_path: 'Copy path', copy_smb: 'Copy SMB', copied: 'Copied',
      player_err: 'This browser cannot decode this file ({reason}). Use VLC / PotPlayer, or copy the SMB link and open it with VLC.',
      director: 'Director', cast: 'Cast', subs: 'Subtitles'
    }
  };

  var LANG = 'zh';
  try { LANG = localStorage.getItem('mv_lang') === 'en' ? 'en' : 'zh'; } catch (e) { /* ignore */ }

  function t(key, vars) {
    var dict = I18N[LANG] || I18N.zh;
    var s = dict[key];
    if (s == null) s = (I18N.zh[key] != null ? I18N.zh[key] : key);
    if (vars) {
      Object.keys(vars).forEach(function (k) { s = s.split('{' + k + '}').join(vars[k]); });
    }
    return s;
  }

  function applyI18n() {
    document.documentElement.lang = LANG === 'en' ? 'en' : 'zh-CN';
    document.title = t('doc_title');
    document.querySelectorAll('[data-i18n]').forEach(function (el) {
      el.textContent = t(el.getAttribute('data-i18n'));
    });
    document.querySelectorAll('[data-i18n-ph]').forEach(function (el) {
      el.placeholder = t(el.getAttribute('data-i18n-ph'));
    });
    document.querySelectorAll('[data-i18n-title]').forEach(function (el) {
      el.title = t(el.getAttribute('data-i18n-title'));
    });
    document.querySelectorAll('[data-i18n-aria]').forEach(function (el) {
      el.setAttribute('aria-label', t(el.getAttribute('data-i18n-aria')));
    });
    var lb = $('langBtn');
    if (lb) { lb.textContent = t('lang_toggle'); lb.title = t('lang_toggle_title'); }
  }

  var movies = (LIB.movies || []).map(function (m) {
    m._hay = [m.title, m.orig, m.year, (m.genres || []).join(' '), (m.cast || []).map(function (c) { return c[0]; }).join(' '),
      m.director, (m.files || []).map(function (f) { return f.p; }).join(' ')].join(' ').toLowerCase();
    m._size = (m.files || []).reduce(function (a, f) { return a + (f.s || 0); }, 0);
    return m;
  });

  var PS = 72;
  var S = { genre: {}, lang: '', decade: '', rating: '', q: '', sort: 'rating', rawOnly: false, page: 1, list: [], shown: 0 };

  var $ = function (id) { return document.getElementById(id); };
  var grid = $('grid'), moreBtn = $('more'), emptyEl = $('empty'), resultInfo = $('resultInfo');

  // ---------- helpers ----------
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function fmtGB(bytes) {
    var gb = (bytes || 0) / 1073741824;
    return gb >= 1 ? gb.toFixed(gb >= 100 ? 0 : 1) + ' GB' : Math.round((bytes || 0) / 1048576) + ' MB';
  }
  function fmtRuntime(min) {
    if (!min) return '';
    var h = Math.floor(min / 60), m = min % 60;
    if (h) return m ? t('runtime_hm', { h: h, m: m }) : t('runtime_h', { h: h });
    return t('runtime_m', { m: m });
  }
  function hue(str) {
    var h = 0;
    str = String(str || '');
    for (var i = 0; i < str.length; i++) h = (h * 31 + str.charCodeAt(i)) % 360;
    return h;
  }
  function langLabel(code) { return t('lang_label_' + (code || 'other')); }
  function debounce(fn, ms) {
    var timer;
    return function () { clearTimeout(timer); var a = arguments, self = this; timer = setTimeout(function () { fn.apply(self, a); }, ms); };
  }


  // ---------- library filters ----------
  function renderGenreChips() {
    var counts = {};
    movies.forEach(function (m) {
      if (m.raw) return;
      (m.genres || []).forEach(function (g) { counts[g] = (counts[g] || 0) + 1; });
    });
    var arr = Object.keys(counts).sort(function (a, b) { return counts[b] - counts[a]; });
    arr = arr.filter(function (g) { return counts[g] >= 2; }).slice(0, 22);
    var box = $('genreChips');
    box.innerHTML = arr.map(function (g) {
      var on = S.genre[g] ? ' on' : '';
      return '<button type="button" class="chip' + on + '" data-genre="' + esc(g) + '">' + esc(g) +
        '<span class="n">' + counts[g] + '</span></button>';
    }).join('');
  }

  function renderDecades() {
    var dec = {};
    movies.forEach(function (m) { if (m.year) { var d = Math.floor(m.year / 10) * 10; dec[d] = (dec[d] || 0) + 1; } });
    var ds = Object.keys(dec).map(Number).sort(function (a, b) { return b - a; });
    var sel = $('decade');
    sel.innerHTML = '<option value="">' + esc(t('decade_all')) + '</option>' + ds.map(function (d) {
      return '<option value="' + d + '">' + esc(t('decade_n', { d: d, n: dec[d] })) + '</option>';
    }).join('');
    sel.value = S.decade || '';
  }

  function applyFilters() {
    var tokens = S.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    var gs = Object.keys(S.genre).filter(function (k) { return S.genre[k]; });
    var arr = movies.filter(function (m) {
      if (S.rawOnly && !m.raw) return false;
      if (S.lang) {
        if (S.lang === 'other') { if (['zh', 'en', 'ja', 'ko'].indexOf(m.lang) >= 0) return false; }
        else if (m.lang !== S.lang) return false;
      }
      if (S.decade && (!m.year || Math.floor(m.year / 10) * 10 !== Number(S.decade))) return false;
      if (S.rating === 'low') { if (!(m.rating && m.rating < 6)) return false; }
      else if (S.rating && !(m.rating >= Number(S.rating))) return false;
      if (gs.length && !gs.some(function (g) { return (m.genres || []).indexOf(g) >= 0; })) return false;
      if (tokens.length) {
        for (var i = 0; i < tokens.length; i++) if (m._hay.indexOf(tokens[i]) < 0) return false;
      }
      return true;
    });
    var s = S.sort;
    if (s === 'random') {
      arr.forEach(function (m) { if (m._rnd == null) m._rnd = Math.random(); });
      arr.sort(function (a, b) { return a._rnd - b._rnd; });
    } else if (s === 'rating') {
      arr.sort(function (a, b) { return (b.rating || 0) - (a.rating || 0) || (b.votes || 0) - (a.votes || 0); });
    } else if (s === 'year') {
      arr.sort(function (a, b) { return (b.year || 0) - (a.year || 0) || (b.rating || 0) - (a.rating || 0); });
    } else if (s === 'year_asc') {
      arr.sort(function (a, b) { return (a.year || 9999) - (b.year || 9999); });
    } else if (s === 'title') {
      arr.sort(function (a, b) { return String(a.title).localeCompare(String(b.title), LANG === 'en' ? 'en' : 'zh-Hans-CN'); });
    } else if (s === 'runtime') {
      arr.sort(function (a, b) { return (b.runtime || 0) - (a.runtime || 0); });
    } else if (s === 'size') {
      arr.sort(function (a, b) { return b._size - a._size; });
    }
    return arr;
  }

  // ---------- cards ----------
  function cardHTML(m) {
    var badge = '', ph, img = '';
    var title = m.title || t('unnamed');
    if (m.raw) badge += '<span class="badge raw">' + esc(t('unidentified')) + '</span>';
    else if (m.rating) badge += '<span class="badge rating' + (m.rating < 6 ? ' low' : '') + '">' + m.rating.toFixed(1) + '</span>';
    if (m.res) badge += '<span class="badge res">' + esc(m.res) + '</span>';
    badge += playBadge(m.play);
    var sub = [m.year, (m.genres || [])[0]].filter(Boolean).join(' · ');
    if (m.poster) {
      img = '<img loading="lazy" decoding="async" src="' + esc(m.poster) + '" alt="" onerror="this.style.display=\'none\'">';
    }
    ph = '<div class="ph" style="--h:' + hue(title) + '"><div class="pht">' + esc(title) + '</div>' +
      (m.year ? '<div class="phc">' + m.year + '</div>' : '') + '</div>';
    return '<article class="card" tabindex="0" data-id="' + esc(m.id) + '">' +
      '<div class="poster">' + ph + img + badge + '</div>' +
      '<div class="meta"><h3>' + esc(title) + '</h3><p>' + esc(sub) + '</p></div></article>';
  }

  function renderGrid(reset) {
    if (reset) {
      S.page = 1;
      grid.innerHTML = '';
      S.shown = 0;
    }
    var slice = S.list.slice(S.shown, S.page * PS);
    if (slice.length) {
      grid.insertAdjacentHTML('beforeend', slice.map(cardHTML).join(''));
      S.shown += slice.length;
    }
    emptyEl.hidden = S.list.length !== 0;
    moreBtn.hidden = S.shown >= S.list.length;
    resultInfo.innerHTML = t('result', { n: S.list.length, total: movies.length }) +
      (S.q ? esc(t('result_q', { q: S.q })) : '') +
      (S.rawOnly ? esc(t('result_raw')) : '');
    updateStats();
  }

  function updateStats() {
    var matched = movies.filter(function (m) { return !m.raw; }).length;
    var raw = movies.length - matched;
    var files = movies.reduce(function (a, m) { return a + (m.files || []).length; }, 0);
    $('stats').innerHTML = t('stat', { matched: matched, files: files }) +
      (raw ? esc(t('stat_raw', { raw: raw })) : '');
  }


  // ---------- modal ----------
  var modal = $('modal'), sheetBody = $('sheetBody'), modalOpen = false, statePushed = false;

  function fileUrl(p) {
    return '../' + String(p).split('/').map(encodeURIComponent).join('/');
  }
  function smbUrl(p) {
    if (!CONFIG.nasHost) return '';
    return 'smb://' + CONFIG.nasHost + '/' + (CONFIG.nasShare || 'Movie') + '/' + String(p);
  }
  function netPath(p) {
    if (!CONFIG.nasHost) return String(p);
    return '\\\\' + CONFIG.nasHost + '\\' + (CONFIG.nasShare || 'Movie') + '\\' + String(p).replace(/\//g, '\\');
  }
  var PLAY_KEYS = {
    all: { cls: 'all', txt: 'play_all', tip: 'play_all_tip' },
    desk: { cls: 'desk', txt: 'play_desk', tip: 'play_desk_tip' },
    none: { cls: 'none', txt: 'play_none', tip: 'play_none_tip' }
  };
  function playMeta(pl) { return PLAY_KEYS[pl] || PLAY_KEYS.none; }
  function playBadge(pl) {
    if (!pl) return '';
    var m = playMeta(pl);
    return '<span class="badge play ' + m.cls + '" title="' + esc(t(m.tip)) + '">' + esc(t(m.txt)) + '</span>';
  }
  function bestFileIdx(item) {
    var best = 0, r = -1;
    (item.files || []).forEach(function (f, i) {
      var v = f.pl === 'all' ? 2 : (f.pl === 'desk' ? 1 : 0);
      if (v > r) { r = v; best = i; }
    });
    return best;
  }
  function trailerBtn(item) {
    if (!item.trailer) return '';
    return '<a class="trailerbtn" href="' + esc(item.trailer) + '" target="_blank" rel="noopener">' + esc(t('trailer')) + '</a>';
  }
  function playBar(item) {
    var pl = item.play || 'none';
    var pm = playMeta(pl);
    if (pl === 'all' || pl === 'desk') {
      return '<div class="playbar"><button type="button" class="playbtn" data-play="' + bestFileIdx(item) + '">' +
        esc(t('play_big')) + '</button>' + trailerBtn(item) +
        '<span class="playhint ' + pm.cls + '">' + esc(t(pm.tip)) + '</span></div>';
    }
    return '<div class="playbar">' + trailerBtn(item) +
      '<span class="playhint none">' + esc(item.pnote || t('pnote_default')) + '</span></div>';
  }
  function playerBoxHTML() {
    return '<div class="playerbox" id="playerBox" hidden><video id="player" controls playsinline preload="metadata"></video>' +
      '<div class="playererr" id="playerErr" hidden></div></div>';
  }
  function playHelp() {
    var host = CONFIG.nasHost || 'NAS';
    return '<details class="help"><summary>' + esc(t('help_summary')) + '</summary><ul>' +
      '<li>' + esc(t('help_1')) + '</li>' +
      '<li>' + esc(t('help_2')) + '</li>' +
      '<li>' + esc(t('help_3')) + '</li>' +
      '<li>' + esc(t('help_4', { host: host })) + '</li>' +
      '</ul></details>';
  }

  function fileRows(files) {
    if (!files || !files.length) return '';
    return '<div class="files"><div class="flabel">' + esc(t('files_n', { n: files.length })) + '</div>' +
      files.map(function (f, i) {
        var net = netPath(f.p);
        var smb = smbUrl(f.p);
        var pl = f.pl || 'none';
        var pm = playMeta(pl);
        var playBtn = (pl === 'all' || pl === 'desk') ? '<button type="button" class="playbtn sm" data-play="' + i + '">' +
          esc(t('play_sm')) + '</button>' : '';
        return '<div class="file"><div class="fpath" title="' + esc(net) + '">' + esc(f.p) + '</div>' +
          '<span class="fmeta">' + fmtGB(f.s || 0) + (f.q ? ' · ' + esc(f.q) : '') + '</span>' +
          '<span class="fpill ' + pm.cls + '" title="' + esc(f.pn || t(pm.tip)) + '">' + esc(t(pm.txt)) + '</span>' +
          playBtn +
          '<button type="button" class="copy" data-copy="' + esc(net) + '">' + esc(t('copy_path')) + '</button>' +
          (smb ? '<button type="button" class="copy" data-copy="' + esc(smb) + '">' + esc(t('copy_smb')) + '</button>' : '') + '</div>';
      }).join('') + '</div>';
  }

  var currentFiles = [];

  function startPlay(idx) {
    var box = $('playerBox'), v = $('player'), err = $('playerErr');
    var f = currentFiles[idx];
    if (!box || !v || !f) return;
    box.hidden = false;
    err.hidden = true;
    err.textContent = '';
    v.onerror = function () {
      err.hidden = false;
      err.textContent = t('player_err', { reason: f.pn || 'codec' });
    };
    v.src = fileUrl(f.p);
    v.load();
    try {
      var pr = v.play();
      if (pr && pr.catch) pr.catch(function () { /* needs native play button */ });
    } catch (e) { /* ignore */ }
    try { box.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } catch (e) { /* ignore */ }
  }


  function openDetail(id) {
    var item = movies.filter(function (x) { return x.id === id; })[0];
    if (!item) return;
    var hero = item.backdrop ? 'url(\'' + esc(item.backdrop) + '\')' : '';
    var dposter = item.poster
      ? '<img class="dposter" src="' + esc(item.poster) + '" alt="">'
      : '<div class="dposter ph" style="--h:' + hue(item.title) + '">' + esc(item.title) + '</div>';
    var facts = [];
    if (item.rating) facts.push('<span class="star">★ ' + item.rating.toFixed(1) + ' <small>' + (item.votes ? esc(t('votes', { n: item.votes.toLocaleString() })) : '') + '</small></span>');
    if (item.runtime) facts.push('<span>' + esc(fmtRuntime(item.runtime)) + '</span>');
    if (item.year) facts.push('<span>' + item.year + '</span>');
    if (item.country && item.country.length) facts.push('<span>' + esc(item.country.slice(0, 2).join(' / ')) + '</span>');
    if (item.lang) facts.push('<span>' + esc(langLabel(item.lang)) + '</span>');
    var subsHtml = '';
    if ((item.subs || []).length) {
      subsHtml = '<p class="people"><b>' + esc(t('subs')) + '</b>' + esc(item.subs.join(' / ')) + '</p>';
    }
    var html = '<div class="hero' + (hero ? '' : ' noimg') + '"' + (hero ? ' style="background-image:' + hero + '"' : '') + '></div>' +
      playerBoxHTML() +
      '<div class="detail">' + dposter +
      '<div class="dinfo"><h2>' + esc(item.title) + (item.year ? ' <span class="yr">(' + item.year + ')</span>' : '') + '</h2>' +
      (item.orig && item.orig !== item.title ? '<p class="orig">' + esc(item.orig) + '</p>' : '') +
      '<div class="facts">' + facts.join('') + '</div>' +
      playBar(item) +
      ((item.genres || []).length ? '<div class="tagrow">' + item.genres.map(function (g) { return '<span class="tag">' + esc(g) + '</span>'; }).join('') + '</div>' : '') +
      (item.overview ? '<p class="overview">' + esc(item.overview) + '</p>' : '') +
      (item.director ? '<p class="people"><b>' + esc(t('director')) + '</b>' + esc(item.director) + '</p>' : '') +
      ((item.cast || []).length ? '<p class="people"><b>' + esc(t('cast')) + '</b>' + esc(item.cast.map(function (c) { return c[0]; }).join(' / ')) + '</p>' : '') +
      subsHtml + fileRows(item.files) + playHelp() +
      '</div></div>';
    currentFiles = item.files || [];
    sheetBody.innerHTML = html;
    modal.classList.add('open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';
    modalOpen = true;
    try {
      history.pushState({ modal: id }, '', '#' + encodeURIComponent(id));
      statePushed = true;
    } catch (e) { statePushed = false; }
  }

  function closeModal(fromPop) {
    if (!modalOpen) return;
    var pv = $('player');
    if (pv) {
      try { pv.pause(); } catch (e) { /* ignore */ }
      try { pv.removeAttribute('src'); pv.load(); } catch (e) { /* ignore */ }
    }
    modal.classList.remove('open');
    modal.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
    modalOpen = false;
    if (!fromPop) {
      if (statePushed) {
        statePushed = false;
        try { history.back(); } catch (e) { /* ignore */ }
      }
    } else {
      statePushed = false;
    }
  }


  // ---------- events ----------
  $('genreChips').addEventListener('click', function (ev) {
    var b = ev.target.closest('[data-genre]');
    if (!b) return;
    var g = b.getAttribute('data-genre');
    S.genre[g] = !S.genre[g];
    b.classList.toggle('on', !!S.genre[g]);
    resetAndRender();
  });
  grid.addEventListener('click', function (ev) {
    var c = ev.target.closest('.card');
    if (c) openDetail(c.getAttribute('data-id'));
  });
  grid.addEventListener('keydown', function (ev) {
    if (ev.key === 'Enter') {
      var c = ev.target.closest('.card');
      if (c) openDetail(c.getAttribute('data-id'));
    }
  });
  modal.addEventListener('click', function (ev) {
    if (ev.target.hasAttribute('data-close')) closeModal(false);
    var cp = ev.target.closest('.copy');
    if (cp) copyText(cp);
    var pb = ev.target.closest('[data-play]');
    if (pb && !pb.hasAttribute('data-close')) startPlay(Number(pb.getAttribute('data-play')));
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.key === 'Escape') closeModal(false);
  });
  window.addEventListener('popstate', function () { closeModal(true); });

  function copyText(btn) {
    var text = btn.getAttribute('data-copy');
    var original = btn.textContent;
    function ok() {
      btn.textContent = t('copied'); btn.classList.add('ok');
      setTimeout(function () { btn.textContent = original; btn.classList.remove('ok'); }, 1400);
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(ok, function () { fallbackCopy(text); ok(); });
    } else { fallbackCopy(text); ok(); }
  }
  function fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); } catch (e) { /* ignore */ }
    document.body.removeChild(ta);
  }

  $('q').addEventListener('input', debounce(function (ev) {
    S.q = ev.target.value;
    resetAndRender();
  }, 160));
  $('decade').addEventListener('change', function () { S.decade = this.value; resetAndRender(); });
  $('langSeg').addEventListener('click', function (ev) {
    var b = ev.target.closest('button');
    if (!b) return;
    S.lang = b.getAttribute('data-lang');
    Array.prototype.forEach.call(this.children, function (x) { x.classList.toggle('on', x === b); });
    resetAndRender();
  });
  $('ratingSel').addEventListener('change', function () { S.rating = this.value; resetAndRender(); });
  $('sortSel').addEventListener('change', function () { S.sort = this.value; resetAndRender(); });
  $('onlyRaw').addEventListener('click', function (ev) {
    ev.preventDefault();
    S.rawOnly = !S.rawOnly;
    this.classList.toggle('on', S.rawOnly);
    resetAndRender();
  });
  $('resetBtn').addEventListener('click', function () {
    S = { genre: {}, lang: '', decade: '', rating: '', q: '', sort: 'rating', rawOnly: false, page: 1, list: [], shown: 0 };
    $('q').value = ''; $('ratingSel').value = ''; $('sortSel').value = 'rating';
    $('onlyRaw').classList.remove('on');
    $('langSeg').querySelectorAll('button').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-lang') === ''); });
    renderGenreChips();
    renderDecades();
    resetAndRender();
  });
  moreBtn.addEventListener('click', function () {
    S.page++;
    renderGrid(false);
  });
  $('langBtn').addEventListener('click', function () {
    LANG = LANG === 'en' ? 'zh' : 'en';
    try { localStorage.setItem('mv_lang', LANG); } catch (e) { /* ignore */ }
    if (modalOpen) closeModal(true);
    applyI18n();
    renderGenreChips();
    renderDecades();
    resetAndRender();
  });

  function resetAndRender() {
    S.list = applyFilters();
    renderGrid(true);
  }

  // ---------- boot ----------
  applyI18n();
  renderGenreChips();
  renderDecades();
  resetAndRender();
})();

