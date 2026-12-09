(function () {
  'use strict';

  var core = window.HuajianReaderCore;
  var model;
  var currentRoute;
  var toastTimer;
  var routeEpoch = 0;
  var $ = function (id) { return document.getElementById(id); };
  var palette = [
    ['#e2f1ef', '#24665f'], ['#f8ebdd', '#935a27'], ['#e7ecf5', '#526889'], ['#eae7f4', '#705b93'],
    ['#f7e5e8', '#9b5967'], ['#e4eef6', '#3e7195'], ['#fbefd1', '#8d6b20'], ['#edeadf', '#72683d'],
    ['#e5f0e3', '#577547'], ['#e2edf0', '#476c78'], ['#f0e5ef', '#865b83'], ['#f6e6dc', '#986244']
  ];
  var iconPaths = {
    grid: ['M3 3h7v7H3z', 'M14 3h7v7h-7z', 'M3 14h7v7H3z', 'M14 14h7v7h-7z'],
    feed: ['M5 4h14v16H5z', 'M8 8h8', 'M8 12h8', 'M8 16h5'],
    search: ['M20 20l-5-5', 'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0'],
    arrow: ['M5 12h14', 'm13 6 6 6-6 6'],
    chat: ['M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.4 8.4 0 0 1 3.8-.9h.5a8.5 8.5 0 0 1 8 8v.5z'],
    home: ['m3 10 9-7 9 7', 'M5 9v12h14V9', 'M9 21v-8h6v8'],
    expand: ['M9 3H3v6', 'M3 3l7 7', 'M15 21h6v-6', 'm21 21-7-7', 'M15 3h6v6', 'm21 3-7 7', 'M9 21H3v-6', 'm3 21 7-7'],
    link: ['M10 13a5 5 0 0 0 7.1 0l3-3a5 5 0 0 0-7.1-7.1l-1.7 1.7', 'M14 11a5 5 0 0 0-7.1 0l-3 3a5 5 0 0 0 7.1 7.1l1.7-1.7'],
    info: ['M12 8h.01', 'M12 11v5', 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0'],
    check: ['m5 12 4 4L19 6'],
    download: ['M12 3v12', 'm7 10 5 5 5-5', 'M5 16v5h14v-5']
  };

  function make(tag, attrs) {
    var element = document.createElement(tag);
    Object.entries(attrs || {}).forEach(function (pair) {
      var key = pair[0], value = pair[1];
      if (value === undefined || value === null || value === false) return;
      if (key === 'class') element.className = value;
      else if (key === 'text') element.textContent = value;
      else if (key.startsWith('on') && typeof value === 'function') element.addEventListener(key.slice(2), value);
      else if (key === 'value') element.value = value;
      else element.setAttribute(key, value === true ? '' : String(value));
    });
    Array.prototype.slice.call(arguments, 2).flat().forEach(function (child) {
      if (child !== undefined && child !== null && child !== false) {
        element.append(child instanceof Node ? child : document.createTextNode(String(child)));
      }
    });
    return element;
  }

  function icon(name, className) {
    var element = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    element.setAttribute('viewBox', '0 0 24 24');
    element.setAttribute('class', 'icon' + (className ? ' ' + className : ''));
    element.setAttribute('fill', 'none');
    element.setAttribute('stroke', 'currentColor');
    element.setAttribute('stroke-width', '1.7');
    element.setAttribute('stroke-linecap', 'round');
    element.setAttribute('stroke-linejoin', 'round');
    element.setAttribute('aria-hidden', 'true');
    (iconPaths[name] || iconPaths.info).forEach(function (d) {
      var path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      path.setAttribute('d', d);
      element.append(path);
    });
    return element;
  }

  function highlighted(text, query) {
    var fragment = document.createDocumentFragment();
    var value = String(text), q = String(query || '').trim();
    if (!q) { fragment.append(document.createTextNode(value)); return fragment; }
    var lower = value.toLocaleLowerCase(), needle = q.toLocaleLowerCase(), from = 0, at;
    while ((at = lower.indexOf(needle, from)) !== -1) {
      fragment.append(document.createTextNode(value.slice(from, at)));
      fragment.append(make('mark', {}, value.slice(at, at + q.length)));
      from = at + q.length;
    }
    fragment.append(document.createTextNode(value.slice(from)));
    return fragment;
  }

  function avatar(person, size) {
    var index = model.profiles.findIndex(function (p) { return p.person_id === person.person_id; });
    var colors = palette[index % palette.length];
    var node = make('span', { class: 'avatar ' + (size || ''), 'aria-hidden': 'true' }, Array.from(person.display_name)[0]);
    node.style.backgroundColor = colors[0];
    node.style.color = colors[1];
    return node;
  }

  function personRoute(id, mode) {
    return '#/person/' + encodeURIComponent(id) + (mode === 'full' ? '?mode=full' : '');
  }

  function buildRoute(route) {
    var base = route.view === 'person' ? '#/person/' + encodeURIComponent(route.personId) : '#/' + route.view;
    var params = new URLSearchParams();
    if (route.view === 'person' && route.mode === 'full') params.set('mode', 'full');
    if (route.q) params.set('q', route.q);
    if (route.sort === 'oldest') params.set('sort', 'oldest');
    if (route.record) params.set('record', route.record);
    return base + (params.size ? '?' + params.toString() : '');
  }

  function parseRoute() {
    var raw = location.hash.slice(1) || '/overview';
    var separator = raw.indexOf('?');
    var path = separator === -1 ? raw : raw.slice(0, separator);
    var params = new URLSearchParams(separator === -1 ? '' : raw.slice(separator + 1));
    var route = { view: 'overview', personId: null, mode: 'home', q: params.get('q') || '', sort: params.get('sort') === 'oldest' ? 'oldest' : 'newest', record: params.get('record') || null };
    var parts = path.split('/').filter(Boolean);
    if (parts[0] === 'all') route.view = 'all';
    if (parts[0] === 'person' && parts[1]) {
      var personId;
      try { personId = decodeURIComponent(parts[1]); } catch (_) { personId = ''; }
      if (model.profilesById.has(personId)) {
        route.view = 'person'; route.personId = personId;
        route.mode = params.get('mode') === 'full' ? 'full' : 'home';
      } else route.warning = '没有找到这个人物，已显示全部人物。';
    }
    if (parts[0] === 'record' && parts[1]) {
      var recordId;
      try { recordId = decodeURIComponent(parts[1]); } catch (_) { recordId = ''; }
      var record = model.recordsById.get(recordId);
      if (record) { route.view = 'person'; route.personId = record.host_id; route.record = recordId; route.q = ''; }
      else route.warning = '没有找到这条记录，已显示全部人物。';
    }
    if (route.record && !model.recordsById.has(route.record)) {
      route.record = null; route.warning = '没有找到链接中的记录。';
    }
    if (route.record && route.view !== 'overview') {
      var focused = model.recordsById.get(route.record);
      var scope = model.getScope(route.personId, route.mode);
      if (!scope.hostIds.includes(focused.host_id)) {
        route.view = 'person'; route.personId = focused.host_id; route.mode = 'home'; route.q = '';
      }
      if (route.q && !model.threadRecords.get(model.rootById.get(route.record)).some(function (r) { return model.matches(r, route.q); })) route.q = '';
    }
    return route;
  }

  function routeTo(next) {
    var href = buildRoute(next);
    if (location.hash === href) renderRoute();
    else location.hash = href;
  }

  function showToast(message) {
    window.clearTimeout(toastTimer);
    $('toast').textContent = message;
    $('toast').hidden = false;
    toastTimer = window.setTimeout(function () { $('toast').hidden = true; }, 3500);
  }

  async function writeClipboard(value) {
    if (navigator.clipboard && window.isSecureContext) {
      try { await navigator.clipboard.writeText(value); return true; } catch (_) { /* Try the local-file fallback. */ }
    }
    var field = make('textarea', { readonly: true, 'aria-label': '复制链接' }, value);
    field.className = 'clipboard-fallback';
    document.body.append(field);
    field.select();
    field.setSelectionRange(0, value.length);
    var copied = false;
    try { copied = document.execCommand('copy'); } catch (_) { copied = false; }
    field.remove();
    return copied;
  }

  async function copyRecord(id, trigger) {
    var url = new URL(location.href);
    url.hash = '/record/' + encodeURIComponent(id);
    var copied = await writeClipboard(url.href);
    if (trigger) trigger.focus({ preventScroll: true });
    if (copied) showToast('已复制此条记录的定位链接');
    else {
      var dialog = make('dialog', { class: 'guide-dialog copy-dialog', 'aria-label': '复制记录链接' });
      var input = make('input', { type: 'text', value: url.href, readonly: true, 'aria-label': '记录分享链接', class: 'copy-link-field' });
      dialog.append(make('h2', {}, '复制记录链接'), make('p', {}, '当前环境没有开放剪贴板。请选中下方链接后复制。'), input,
        make('button', { class: 'button button-primary', type: 'button', onclick: function () { dialog.close(); } }, '完成'));
      dialog.addEventListener('close', function () { dialog.remove(); if (trigger) trigger.focus({ preventScroll: true }); });
      document.body.append(dialog); dialog.showModal(); input.focus(); input.select();
    }
  }

  function anchorLink(record, className, child, accessibleLabel) {
    var link = make('a', {
      href: '#/record/' + encodeURIComponent(record.id), class: className,
      title: '复制此条记录的定位链接', 'aria-label': accessibleLabel,
      onclick: function (event) {
        if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault(); copyRecord(record.id, event.currentTarget);
      }
    }, child);
    return link;
  }

  function dateText(date) {
    return date.slice(0, 10).replaceAll('-', '.') + ' ' + date.slice(11, 16);
  }

  function publicLabels(person, compact) {
    var labels = Object.entries(person.public_labels || {});
    if (!labels.length) return make('p', { class: compact ? 'no-label compact' : 'no-label' }, '未提供公开标签');
    var dl = make('dl', { class: 'public-labels' + (compact ? ' compact' : '') });
    labels.forEach(function (pair) {
      dl.append(make('div', {}, make('dt', {}, pair[0]), make('dd', {}, pair[1])));
    });
    return dl;
  }

  function circleOf(personId) {
    var found = /^(c\d{2})p\d+$/.exec(personId);
    return found ? found[1] : 'c00';
  }

  function setupCircleFilter() {
    var counts = new Map();
    model.profiles.forEach(function (person) {
      var circle = circleOf(person.person_id);
      counts.set(circle, (counts.get(circle) || 0) + 1);
    });
    Array.from(counts.keys()).sort().forEach(function (circle) {
      $('circle-filter').append(make('option', { value: circle },
        (circle === 'c00' ? '初始生活圈' : '生活圈 ' + circle.slice(1)) + ' · ' + counts.get(circle) + ' 人'));
    });
    $('circle-filter').addEventListener('change', renderPeople);
  }

  function renderPeople() {
    var q = $('people-search').value.trim().toLocaleLowerCase();
    var selectedCircle = $('circle-filter').value;
    var filtered = model.profiles.filter(function (p) {
      return (selectedCircle === 'all' || circleOf(p.person_id) === selectedCircle)
        && (p.display_name + ' ' + p.person_id).toLocaleLowerCase().includes(q);
    });
    $('people-scope-label').textContent = selectedCircle === 'all' ? '全部人物' : '圈内人物';
    $('people-count').textContent = filtered.length + ' / ' + model.profiles.length;
    var fragment = document.createDocumentFragment();
    filtered.forEach(function (person) {
      var selected = currentRoute.view === 'person' && currentRoute.personId === person.person_id;
      fragment.append(make('a', {
        href: personRoute(person.person_id), class: 'person-nav' + (selected ? ' is-active' : ''),
        'aria-current': selected ? 'page' : null
      }, avatar(person, 'avatar-small'),
      make('span', { class: 'person-nav-label' }, make('span', { class: 'person-name' }, highlighted(person.display_name, q)), make('span', { class: 'person-id' }, highlighted(person.person_id, q))),
      make('span', { class: 'person-post-count' }, String(model.homeRoots.get(person.person_id).length), make('small', {}, '动态'))));
    });
    if (!filtered.length) fragment.append(make('p', { class: 'people-empty' }, '没有找到这个昵称或 ID。'));
    $('people-list').replaceChildren(fragment);
    $('primary-nav').replaceChildren(
      make('a', { href: '#/overview', class: 'primary-nav-link' + (currentRoute.view === 'overview' ? ' is-active' : ''), 'aria-current': currentRoute.view === 'overview' ? 'page' : null }, icon('grid'), '人物总览'),
      make('a', { href: '#/all', class: 'primary-nav-link' + (currentRoute.view === 'all' ? ' is-active' : ''), 'aria-current': currentRoute.view === 'all' ? 'page' : null }, icon('feed'), '全部动态', make('span', { class: 'nav-count' }, String(model.roots.length)))
    );
  }

  function searchForm(overview) {
    var input = make('input', {
      id: 'content-search', type: 'search', name: 'q', value: currentRoute.q,
      placeholder: overview ? '搜索全部昵称、帖子或评论…' : '在当前资料范围搜索昵称、帖子或评论…',
      autocomplete: 'off', spellcheck: 'false', 'aria-label': overview ? '搜索全部公开内容' : '搜索当前资料范围内的公开内容'
    });
    var form = make('form', { class: 'content-search', role: 'search', onsubmit: function (event) {
      event.preventDefault();
      routeTo(Object.assign({}, currentRoute, { view: overview ? 'all' : currentRoute.view, q: input.value.trim(), record: null }));
    } }, icon('search'), input, make('button', { class: 'button button-primary search-submit', type: 'submit' }, '搜索'));
    var wrapper = make('div', { class: 'search-section' }, form);
    if (currentRoute.q) {
      wrapper.append(make('div', { class: 'search-status' }, make('span', {}, '正在搜索：', make('strong', {}, currentRoute.q)),
        make('button', { type: 'button', class: 'text-button', onclick: function () { routeTo(Object.assign({}, currentRoute, { q: '', record: null })); } }, '清空搜索')));
    }
    return wrapper;
  }

  function overviewView() {
    document.title = '花间 · ' + model.profiles.length + '个人的公开日常';
    var hero = make('section', { class: 'overview-hero' },
      make('span', { class: 'eyebrow' }, '彼此独立的合成生活圈'),
      make('h1', {}, model.profiles.length + '个人，', make('br'), '各自的日常。'),
      make('p', { class: 'hero-description' }, '从一位人物的主页出发，读动态、看留言，顺着公开互动走进更多人的生活片段。'),
      make('div', { class: 'hero-actions' }, make('a', { href: personRoute('p01'), class: 'button button-primary' }, '从 muu_ 的主页开始'), make('a', { href: '#/all', class: 'button button-text' }, '查看全部动态')),
      make('div', { class: 'hero-illustration', 'aria-hidden': 'true' },
        make('div', { class: 'illustration-line line-one' }), make('div', { class: 'illustration-line line-two' }),
        make('div', { class: 'illustration-avatar art-one' }, 'm'), make('div', { class: 'illustration-avatar art-two' }, '晴'), make('div', { class: 'illustration-avatar art-three' }, '杏'),
        make('div', { class: 'illustration-card card-one' }, make('span'), make('i'), make('i')),
        make('div', { class: 'illustration-card card-two' }, make('span'), make('i'), make('i'))));
    var stats = make('div', { class: 'overview-stats' },
      make('div', {}, make('strong', {}, String(model.profiles.length)), make('span', {}, '人物主页')),
      make('div', {}, make('strong', {}, String(model.roots.length)), make('span', {}, '公开动态')),
      make('div', {}, make('strong', {}, String(model.data.records.length-model.roots.length)), make('span', {}, '评论与回复')));
    var heading = make('div', { class: 'section-heading' }, make('div', {}, make('span', { class: 'eyebrow' }, '从这里开始'), make('h2', {}, '选一个主页，慢慢读')), make('span', { class: 'section-meta' }, '全部' + model.profiles.length + '人'));
    var grid = make('div', { class: 'profile-grid' });
    model.profiles.forEach(function (person) {
      var postCount = model.homeRoots.get(person.person_id).length;
      var commentCount = model.homeRecords.get(person.person_id).length - postCount;
      var card = make('a', { href: personRoute(person.person_id), class: 'profile-card', 'aria-label': '阅读' + person.display_name + '的主页，' + postCount + '条动态' },
        make('div', { class: 'profile-card-top' }, avatar(person, 'avatar-medium'), make('span', { class: 'profile-card-id' }, person.person_id)),
        make('h3', {}, person.display_name), publicLabels(person, true),
        make('div', { class: 'profile-card-stats' }, make('span', {}, make('strong', {}, String(postCount)), ' 条动态'), make('span', {}, String(commentCount) + ' 条评论与回复')));
      grid.append(card);
    });
    return make('div', { class: 'overview-view' }, hero, stats, searchForm(true), heading, grid, pageFooter());
  }

  function pageFooter() {
    return make('footer', { class: 'page-footer' }, make('span', { class: 'footer-flower', 'aria-hidden': 'true' }, '✳'),
      make('p', {}, '公开阅读版本 · 全部内容均为合成语料'), make('span', {}, '观察截至 2026年11月30日'));
  }

  function personHeader(person) {
    var posts = model.homeRoots.get(person.person_id).length;
    var comments = model.homeRecords.get(person.person_id).length - posts;
    var head = make('section', { class: 'person-header' },
      make('a', { href: '#/overview', class: 'back-link' }, '返回人物总览'),
      make('div', { class: 'person-title-row' }, avatar(person, 'avatar-large'),
        make('div', { class: 'person-title-content' }, make('div', { class: 'person-title-line' }, make('h1', {}, person.display_name), make('span', { class: 'id-badge' }, person.person_id)),
          make('p', { class: 'person-summary' }, posts + ' 条主页动态', make('span', { class: 'middle-dot' }, '·'), comments + ' 条评论与回复'))),
      publicLabels(person, false));
    var tabs = make('nav', { class: 'scope-tabs', 'aria-label': '人物阅读范围' });
    [['home', '人物主页', 'Home', 'home'], ['full', '扩展阅读', 'Full', 'expand']].forEach(function (tab) {
      var selected = currentRoute.mode === tab[0];
      tabs.append(make('a', { href: buildRoute(Object.assign({}, currentRoute, { mode: tab[0], record: null })), class: 'scope-tab' + (selected ? ' is-active' : ''), 'aria-current': selected ? 'page' : null }, icon(tab[3]), make('span', {}, tab[1]), make('small', {}, tab[2])));
    });
    head.append(tabs);
    return head;
  }

  function scopeNotice(person, result) {
    if (currentRoute.mode === 'home') {
      return make('div', { class: 'scope-notice home-notice' }, icon('home'), make('p', {}, '当前范围：', make('strong', {}, person.display_name + ' 的主页'), '。展示发布在这里的动态，以及所有评论和回复。'));
    }
    var sources = make('div', { class: 'source-chips' });
    result.hostIds.forEach(function (id, index) {
      var source = model.profilesById.get(id);
      sources.append(make('a', { href: personRoute(id), class: 'source-chip' + (index === 0 ? ' is-target' : ''), title: '打开' + source.display_name + '的主页' }, avatar(source, 'avatar-tiny'), make('span', {}, source.display_name), index === 0 ? make('small', {}, '当前人物') : null));
    });
    return make('section', { class: 'scope-notice full-notice', 'aria-label': '扩展阅读的公开资料范围' },
      make('div', { class: 'scope-notice-title' }, icon('expand'), make('h2', {}, '一跳扩展 · ' + result.hostIds.length + ' 个来源主页')),
      make('p', {}, '保留 ', make('strong', {}, person.display_name), ' 的主页，并加入曾在这个主页评论或回复的其他账号的主页。所有来源均保留完整评论，不继续扩展。'),
      sources,
      make('p', { class: 'source-tip' }, '点击来源昵称，可单独阅读该人物主页。'));
  }

  function recordHeader(record, isComment) {
    var author = model.profilesById.get(record.author_id);
    var authorLine = make('div', { class: 'record-author-line' },
      make('a', { href: personRoute(author.person_id), class: 'author-name' }, highlighted(author.display_name, currentRoute.q)),
      make('span', { class: 'author-id' }, highlighted(author.person_id, currentRoute.q)));
    if (isComment) {
      var parent = model.recordsById.get(record.reply_to);
      if (parent && parent.reply_to) {
        var recipient = model.profilesById.get(parent.author_id);
        authorLine.append(make('span', { class: 'reply-label' }, '回复'), make('a', { href: personRoute(recipient.person_id), class: 'reply-author' }, recipient.display_name));
      }
    }
    var time = make('time', { datetime: record.date, title: record.date + '（按语料原始时区显示）' }, dateText(record.date));
    var metadata = make('div', { class: 'record-meta' },
      anchorLink(record, 'record-time', time, '复制记录链接，时间' + dateText(record.date)),
      make('span', { class: 'middle-dot', 'aria-hidden': 'true' }, '·'),
      anchorLink(record, 'record-id', highlighted(record.id, currentRoute.q), '复制记录' + record.id + '的链接'));
    return make('header', { class: 'record-header' },
      make('a', { href: personRoute(author.person_id), class: 'avatar-link', 'aria-label': '打开' + author.display_name + '的主页' }, avatar(author, isComment ? 'avatar-comment' : 'avatar-post')),
      make('div', { class: 'record-author-meta' }, authorLine, metadata),
      anchorLink(record, 'icon-button copy-record', icon('link'), '复制记录' + record.id + '的定位链接'));
  }

  function commentNode(record, result, depth) {
    var item = make('li', { class: 'comment-item depth-' + Math.min(depth, 3) });
    var content = make('div', {
      class: 'comment-content record-focus' + (result.matchedIds.has(record.id) ? ' search-match' : ''),
      id: 'record-' + record.id, 'data-record-id': record.id, tabindex: '-1'
    }, recordHeader(record, true), make('p', { class: 'record-text comment-text' }, highlighted(record.text, currentRoute.q)));
    item.append(content);
    var replies = model.children.get(record.id) || [];
    if (replies.length) {
      var list = make('ol', { class: 'reply-list', 'aria-label': '对' + model.profilesById.get(record.author_id).display_name + '的回复' });
      replies.forEach(function (reply) { list.append(commentNode(reply, result, depth + 1)); });
      item.append(list);
    }
    return item;
  }

  function threadNode(root, result) {
    var thread = model.threadRecords.get(root.id);
    var comments = model.children.get(root.id) || [];
    var card = make('article', { class: 'post-card', 'aria-label': model.profilesById.get(root.author_id).display_name + '的动态，' + root.id });
    if (currentRoute.view === 'all' || currentRoute.mode === 'full') {
      var host = model.profilesById.get(root.host_id);
      card.append(make('div', { class: 'post-source' }, icon('home'), '来源', make('a', { href: personRoute(host.person_id) }, host.display_name + ' 的主页'),
        currentRoute.personId === host.person_id ? make('span', { class: 'target-source-label' }, '当前人物') : null));
    }
    var content = make('div', { class: 'post-content record-focus' + (result.matchedIds.has(root.id) ? ' search-match' : ''), id: 'record-' + root.id, 'data-record-id': root.id, tabindex: '-1' },
      recordHeader(root, false), make('p', { class: 'record-text post-text' }, highlighted(root.text, currentRoute.q)));
    card.append(content);
    var matchingComments = thread.slice(1).filter(function (r) { return result.matchedIds.has(r.id); }).length;
    var commentLabel = thread.length === 1 ? '暂无评论' : (thread.length - 1) + ' 条评论与回复';
    var footer = make('div', { class: 'thread-summary' }, make('span', {}, icon('chat'), commentLabel),
      matchingComments ? make('span', { class: 'match-badge' }, matchingComments + ' 条评论命中搜索') : (thread.length > 1 ? make('span', { class: 'complete-label' }, '已完整展开') : null));
    card.append(footer);
    if (comments.length) {
      var list = make('ol', { class: 'comment-list', 'aria-label': '动态下的完整评论与回复' });
      comments.forEach(function (comment) { list.append(commentNode(comment, result, 1)); });
      card.append(list);
    }
    return card;
  }

  function feedView() {
    var person = currentRoute.personId ? model.profilesById.get(currentRoute.personId) : null;
    var result = model.getView(currentRoute);
    document.title = person ? person.display_name + ' · ' + (currentRoute.mode === 'full' ? '扩展阅读' : '人物主页') + ' | 花间' : '全部动态 | 花间';
    var view = make('div', { class: 'feed-view' });
    if (person) {
      view.append(personHeader(person), scopeNotice(person, result));
    } else {
      view.append(make('header', { class: 'all-header' }, make('span', { class: 'eyebrow' }, model.profiles.length + '个人的公开日常'), make('h1', {}, '全部动态'),
        make('p', {}, '浏览全部' + model.profiles.length + '个主页。每条动态的评论与回复，都在这里完整保留。')));
      view.append(make('div', { class: 'scope-notice home-notice' }, icon('feed'), make('p', {}, make('strong', {}, model.roots.length + ' 条动态'), ' · ' + (model.data.records.length-model.roots.length) + ' 条评论与回复')));
    }
    view.append(searchForm(false));
    var summary = currentRoute.q
      ? '找到 ' + result.roots.length + ' / ' + result.scopeRootCount + ' 条动态，' + result.matchedIds.size + ' 条记录匹配'
      : result.scopeRootCount + ' 条动态 · ' + (result.scopeRecordCount - result.scopeRootCount) + ' 条评论与回复';
    var sort = make('select', { id: 'sort-order', 'aria-label': '动态排序', onchange: function (event) { routeTo(Object.assign({}, currentRoute, { sort: event.target.value, record: null })); } },
      make('option', { value: 'newest' }, '最新在前'), make('option', { value: 'oldest' }, '最早在前'));
    sort.value = currentRoute.sort;
    var toolbar = make('div', { class: 'feed-toolbar' },
      make('div', {}, make('h2', {}, currentRoute.q ? '搜索结果' : '公开动态'), make('p', { class: 'feed-summary', role: 'status' }, summary)),
      make('label', { class: 'sort-label', for: 'sort-order' }, make('span', { class: 'sr-only' }, '动态排序'), sort));
    view.append(toolbar);
    if (currentRoute.q && result.roots.length) {
      view.append(make('p', { class: 'search-explanation' }, '匹配位置已标记。每条结果保留完整动态和所有评论，共展示 ' + result.shownRecordCount + ' 条记录。'));
    }
    if (!result.roots.length) {
      view.append(make('div', { class: 'empty-state' }, icon('search'), make('h2', {}, '这里暂时没有匹配的内容'), make('p', {}, '试试昵称、人物编号、记录编号，或正文中的另一组词。'),
        make('button', { class: 'button button-outline', type: 'button', onclick: function () { routeTo(Object.assign({}, currentRoute, { q: '', record: null })); } }, '清空搜索')));
    } else {
      var feed = make('div', { class: 'feed', 'aria-label': '动态列表' });
      result.roots.forEach(function (root) { feed.append(threadNode(root, result)); });
      view.append(feed, make('div', { class: 'feed-end' }, icon('check'), make('span', {}, currentRoute.q ? '已展示全部 ' + result.roots.length + ' 条匹配动态及完整评论' : '已展示此范围全部 ' + result.roots.length + ' 条动态及完整评论')));
    }
    view.append(pageFooter());
    return view;
  }

  function downloadData() {
    var blob = new Blob([JSON.stringify(model.data, null, 2) + '\n'], { type: 'application/json;charset=utf-8' });
    var url = URL.createObjectURL(blob);
    var link = make('a', { href: url, download: 'socialworld-public.json' });
    document.body.append(link); link.click(); link.remove();
    window.setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
  }

  function contextInfo() {
    return make('section', { class: 'context-card material-card' },
      make('div', { class: 'context-heading' }, icon('info'), make('h2', {}, '关于这些日常')),
      make('p', {}, '所有人物与内容均为合成语料。这里呈现公开主页、动态、评论和回复。'),
      make('dl', { class: 'material-facts' },
        make('div', {}, make('dt', {}, '观察截止'), make('dd', {}, '2026.11.30')),
        make('div', {}, make('dt', {}, '内容时段'), make('dd', {}, '2025.01 — 2026.11')),
        make('div', {}, make('dt', {}, '公开记录'), make('dd', {}, model.data.records.length + ' 条'))),
      make('button', { class: 'download-button', type: 'button', onclick: downloadData }, icon('download'), '下载完整公开数据'));
  }

  function renderContext() {
    var panel = $('context-panel');
    panel.replaceChildren();
    if (currentRoute.view === 'person') {
      var person = model.profilesById.get(currentRoute.personId);
      var commenters = model.getCommenters(person.person_id);
      var list = make('div', { class: 'interaction-list' });
      commenters.forEach(function (item) {
        var author = model.profilesById.get(item.personId);
        list.append(make('a', { href: personRoute(author.person_id), class: 'interaction-person' }, avatar(author, 'avatar-small'),
          make('span', { class: 'interaction-name' }, author.display_name, make('small', {}, author.person_id)), make('span', { class: 'interaction-count' }, item.count + ' 条')));
      });
      panel.append(make('section', { class: 'context-card' }, make('span', { class: 'eyebrow' }, '公开互动'),
        make('div', { class: 'context-heading' }, make('h2', {}, '在这个主页留言的人'), make('span', { class: 'tiny-count' }, String(commenters.length))),
        make('p', { class: 'context-description' }, '以下账号曾在 ' + person.display_name + ' 的主页评论或回复。数量包含一级评论和回复。'), list,
        make('p', { class: 'interaction-note' }, '这里只表示公开留言出现的位置。'),
        currentRoute.mode === 'home' ? make('a', { href: personRoute(person.person_id, 'full'), class: 'context-action' }, '一起阅读这些主页') : null));
    } else {
      panel.append(make('section', { class: 'context-card reading-card' }, make('span', { class: 'eyebrow' }, '随手翻一翻'), make('h2', {}, '三种阅读方式'),
        make('ol', { class: 'reading-steps' },
          make('li', {}, make('span', { class: 'step-number' }, '01'), make('div', {}, make('strong', {}, '先读一个主页'), make('p', {}, '选择任意人物，完整阅读他或她的公开动态。'))),
          make('li', {}, make('span', { class: 'step-number' }, '02'), make('div', {}, make('strong', {}, '再看一跳扩展'), make('p', {}, '把在这里留言的账号主页，一起纳入阅读。'))),
          make('li', {}, make('span', { class: 'step-number' }, '03'), make('div', {}, make('strong', {}, '或搜索全部日常'), make('p', {}, '从一句话、一个昵称，找到完整上下文。')))),
        make('a', { href: '#/all', class: 'context-action' }, '去看全部动态')));
    }
    panel.append(contextInfo());
  }

  function closePeople() {
    $('people-panel').classList.remove('is-open');
    $('menu-backdrop').hidden = true;
    $('open-people').setAttribute('aria-expanded', 'false');
    document.body.classList.remove('menu-open');
  }

  function openPeople() {
    $('people-panel').classList.add('is-open');
    $('menu-backdrop').hidden = false;
    $('open-people').setAttribute('aria-expanded', 'true');
    document.body.classList.add('menu-open');
    $('people-search').focus();
  }

  function locateRecord(recordId) {
    var element = $('record-' + recordId);
    if (!element) return;
    document.querySelectorAll('.selected-record').forEach(function (node) { node.classList.remove('selected-record'); });
    element.classList.add('selected-record');
    element.scrollIntoView({ behavior: 'auto', block: 'center' });
    element.focus({ preventScroll: true });
  }

  function renderRoute() {
    routeEpoch += 1;
    var thisEpoch = routeEpoch;
    currentRoute = parseRoute();
    if (currentRoute.personId && $('circle-filter').value !== 'all') {
      $('circle-filter').value = circleOf(currentRoute.personId);
    }
    closePeople();
    renderPeople();
    renderContext();
    $('view').replaceChildren(currentRoute.view === 'overview' ? overviewView() : feedView());
    if (currentRoute.warning) showToast(currentRoute.warning);
    if (currentRoute.record) {
      window.requestAnimationFrame(function () { if (thisEpoch === routeEpoch) locateRecord(currentRoute.record); });
    } else window.scrollTo({ top: 0, behavior: 'auto' });
  }

  function setup() {
    try { model = core.createModel(window.SOCIAL_DATA); }
    catch (error) {
      $('view').replaceChildren(make('div', { class: 'empty-state' }, make('h1', {}, '公开数据暂时无法读取'), make('p', {}, error.message)));
      return;
    }
    $('people-search').addEventListener('input', renderPeople);
    setupCircleFilter();
    $('open-people').addEventListener('click', openPeople);
    $('close-people').addEventListener('click', function () { closePeople(); $('open-people').focus(); });
    $('menu-backdrop').addEventListener('click', closePeople);
    $('people-list').addEventListener('click', function (event) { if (event.target.closest('a')) closePeople(); });
    $('primary-nav').addEventListener('click', function (event) { if (event.target.closest('a')) closePeople(); });
    document.querySelector('.skip-link').addEventListener('click', function (event) { event.preventDefault(); $('main').focus(); $('main').scrollIntoView(); });
    $('guide-button').addEventListener('click', function () { $('guide-dialog').showModal(); });
    $('close-guide').addEventListener('click', function () { $('guide-dialog').close(); });
    $('guide-done').addEventListener('click', function () { $('guide-dialog').close(); });
    $('guide-download').addEventListener('click', downloadData);
    $('guide-dialog').addEventListener('click', function (event) { if (event.target === $('guide-dialog')) { var r = $('guide-dialog').getBoundingClientRect(); if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) $('guide-dialog').close(); } });
    $('back-to-top').addEventListener('click', function () { window.scrollTo({ top: 0, behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); });
    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && $('people-panel').classList.contains('is-open')) { closePeople(); $('open-people').focus(); }
      if (event.key === 'Tab' && $('people-panel').classList.contains('is-open')) {
        var focusable = $('people-panel').querySelectorAll('a[href], button, input, select');
        var first = focusable[0], last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
    });
    window.addEventListener('hashchange', renderRoute);
    window.addEventListener('scroll', function () { $('back-to-top').hidden = window.scrollY < 700; }, { passive: true });
    window.addEventListener('resize', function () { if (window.innerWidth > 760) closePeople(); });
    renderRoute();
  }

  setup();
})();
