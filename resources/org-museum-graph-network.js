/* Org Museum's live graph reads one Org-backed graph snapshot at a time. */
(function () {
  'use strict';
  function parseNodeTimestamp(value) {
    if (!value) return NaN;
    if (typeof value === 'number') return value > 1e11 ? value : value * 1000;
    var number = Number(value);
    if (Number.isFinite(number) && number > 0) return number > 1e11 ? number : number * 1000;
    // Date-only metadata is a local calendar day, matching the other reading views.
    if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return new Date(value + 'T00:00:00').getTime();
    return Date.parse(value);
  }

  function recentNodeIds(nodes, days, now) {
    var end = new Date(now == null ? Date.now() : now);
    end.setHours(0, 0, 0, 0);
    var start = new Date(end);
    start.setDate(start.getDate() - days + 1);
    end.setDate(end.getDate() + 1);
    return new Set(nodes.filter(function (node) {
      var timestamp = parseNodeTimestamp(node.created) || parseNodeTimestamp(node.modified);
      return timestamp >= start.getTime() && timestamp < end.getTime();
    }).map(function (node) { return node.id; }));
  }

  function graphTitle(name, compact, narrow) {
    var title = (name || '未命名').trim();
    // Preserve episode numbers before shortening repeated series prefixes.
    var series = compact && title.match(/^.+?\s+(\d{1,4})\s*[｜|:：·—]\s*(.+)$/u);
    if (series) title = series[1] + ' ' + series[2];
    else if (compact) {
      var parts = title.split(/\s+·\s+|：/);
      if (parts.length > 1 && !/[一-鿿]/.test(parts[0]) && /[一-鿿]/.test(parts[parts.length-1])) {
        title = parts[parts.length-1].trim();
      }
    }
    var chars = Array.from(title);
    var limit = compact ? (narrow ? 7 : 11) : (narrow ? 16 : 28);
    return chars.length > limit ? chars.slice(0, limit - 1).join('').trimEnd() + '…' : title;
  }

  if (typeof window === 'undefined') {
    if (typeof module !== 'undefined') module.exports = {recentNodeIds: recentNodeIds, graphTitle: graphTitle};
    return;
  }
  if (!window.d3 || !document.getElementById('graph-data')) return;
  var switchDimension = null;
  var switchLayout = null;
  var queryLayout = null;
  window.orgMuseumGraphNetwork = {
    dimension: '2d',
    supportedDimensions: ['2d', '3d'],
    setDimension: function (name) {
      return switchDimension ? switchDimension(name) : false;
    },
    setLayout: function (mode, animate) {
      return switchLayout ? switchLayout(mode, animate) : false;
    },
    getLayout: function () {
      return queryLayout ? queryLayout() : 'organic';
    },
    getLayoutModes: function () {
      return window.orgMuseumGraphLayout ? window.orgMuseumGraphLayout.modes.slice() : [];
    },
    getLayoutLabels: function () {
      return window.orgMuseumGraphLayout ? Object.assign({}, window.orgMuseumGraphLayout.labels) : {};
    }
  };
  document.addEventListener('DOMContentLoaded', boot, {once: true});

  function boot() {
    var d3 = window.d3;
    var layouts = window.orgMuseumGraphLayout;
    var edgeMath = window.orgMuseumGraphEdges;
    if (!layouts || !edgeMath) return;
    var canvas = document.getElementById('graph-canvas');
    if (!canvas) return;
    var embedded = JSON.parse(document.getElementById('graph-data').textContent);
    var graph = {nodes: [], links: [], meta: {}};
    var params = new URLSearchParams(location.search);
    var selectedNodeId = params.get('focus') || '';
    var selectedEdgeId = '';
    var focusDepth = Infinity;
    var showIsolated = false;
    var query = (params.get('q') || '').trim().toLowerCase();
    var category = params.get('category') || '*';
    var relation = params.get('relation') || '*';
    var timeRange = params.get('time') || 'all';
    function initialView(url) {
      if (url.get('view') === 'triage') return 'triage';
      if (url.get('view') === 'topics' && !url.has('focus')) return 'topics';
      return ['focus','topic','q','layout','dimension','category','time','relation','view'].some(function (k) {
        return url.has(k);
      }) ? 'relations' : 'topics';
    }
    var view = initialView(params);
    var topics = [], topicId = params.get('topic') || '', topicPage = Number(params.get('page')) || 1;
    var perPage = 6;
    var zoomScale = 0.75;
    var dimension = params.get('dimension') === '3d' ? '3d' : '2d';
    var presentation = {};
    try { presentation = JSON.parse(localStorage.getItem('org-museum-graph-presentation') || '{}'); } catch (_error) {}
    if (presentation.routingMode == null) presentation.routingMode = 'spline';
    if (presentation.showTrunk == null) presentation.showTrunk = true;
    if (presentation.showBranch == null) presentation.showBranch = true;
    if (presentation.showCross == null) presentation.showCross = true;
    if (presentation.enableParticles == null) presentation.enableParticles = true;
    if (presentation.edgeLabelDisplay == null) presentation.edgeLabelDisplay = 'auto';
    if (presentation.showTierBadges == null) presentation.showTierBadges = false;
    if (presentation.showDegreeBadges == null) presentation.showDegreeBadges = false;
    var layoutMode = layouts.modes.includes(params.get('layout')) ? params.get('layout') :
      layouts.modes.includes(presentation.mode) ? presentation.mode : 'organic';
    var layoutOptions = {spacing: Math.max(.7, Math.min(2, Number(presentation.spacing) || 1)),
      orientation: presentation.orientation === 'horizontal' ? 'horizontal' : 'vertical',
      focusedNodeId: presentation.focusedNodeId || null};
    var frozen = presentation.frozen === true;
    var positions = new Map();
    var camera = {yaw: -.45, pitch: -.24, zoom: 1, centerX: 0, centerY: 0, centerZ: 0};
    var orbitStart = null;
    var simulation = null;
    var autoFitPending = true;
    var nodeSelection, edgeSelection, activeNodes = [], activeLinks = [], layoutTimer = null;
    var hoveredEdgeId = '';
    var hoveredNodeId = '';
    var edgeRoutes = new Map();
    var nodeLabelBoxes = [];
    var lastSnapshot = '';
    var api = function (route, payload) {
      if (!window.orgMuseumGraphApi) return Promise.reject(new Error('请从 Emacs 启动本机服务后编辑关系'));
      return window.orgMuseumGraphApi(route, payload);
    };
    var status = document.getElementById('graph-match-status');
    var inspector = document.getElementById('graph-selected-detail');
    var prompt = document.getElementById('graph-selection-prompt');
    var footer = document.querySelector('.graph-workspace-footer');
    var search = document.getElementById('org-museum-global-search');
    var relationFilter = document.getElementById('graph-relation-filter');
    var categoryFilters = document.getElementById('graph-category-filters');
    var triageList = document.getElementById('graph-isolated-list');
    var edgeEditor = document.createElement('section');
    edgeEditor.className = 'graph-edge-editor';
    edgeEditor.hidden = true;
    footer.insertBefore(edgeEditor, footer.querySelector('#graph-legend'));
    var controls = document.querySelector('.graph-view-controls');
    var explore = document.createElement('div');
    explore.className = 'graph-network-controls';
    explore.innerHTML = '<div class="graph-dimension" role="group" aria-label="图谱维度">' +
      '<button type="button" data-dimension="2d" aria-pressed="true">2D</button>' +
      '<button type="button" data-dimension="3d" aria-pressed="false">3D</button></div>' +
      '<div class="graph-perspective-presets" role="group" aria-label="核心拓扑视角">' +
      '<button type="button" data-preset-layout="semantic" title="拓扑语义层级流：清晰展示上下游因果演进" aria-pressed="false">脉络流</button>' +
      '<button type="button" data-preset-layout="concentric" title="同心圆同轴径向：核心节点居中，同心层次展开" aria-pressed="false">辐射圆</button>' +
      '<button type="button" data-preset-layout="organic" title="有机力导向：真实关联自然聚拢，全局均衡排布" aria-pressed="true">全景网</button></div>' +
      '<button type="button" data-explore="collapse">聚焦邻居</button>' +
      '<button type="button" data-explore="expand">展开一层</button>' +
      '<button type="button" data-explore="connected">关系网络</button>' +
      '<button type="button" data-explore="all">显示全部</button>';
    controls.appendChild(explore);
    var toolsButton = document.createElement('button');
    toolsButton.type = 'button';
    toolsButton.className = 'graph-tools-toggle';
    toolsButton.textContent = '筛选与布局';
    toolsButton.setAttribute('aria-expanded','false');
    controls.appendChild(toolsButton);
    toolsButton.addEventListener('click',function () {
      var expanded = document.body.classList.toggle('graph-tools-open');
      toolsButton.setAttribute('aria-expanded',String(expanded));
      toolsButton.textContent = expanded ? '收起工具' : '筛选与布局';
      if (!expanded) document.querySelectorAll('.graph-commandbar details').forEach(function (item) {
        item.open = false;
      });
    });

    var workspace = canvas.closest('.museum-graph-workspace');
    var overview = document.createElement('section');
    overview.className = 'graph-topics';
    overview.hidden = true;
    overview.setAttribute('aria-label', '主题总览');
    workspace.before(overview);
    var topicTab = document.createElement('button');
    topicTab.type = 'button';
    topicTab.dataset.graphView = 'topics';
    topicTab.textContent = '主题总览';
    document.querySelector('.graph-mode-tabs').prepend(topicTab);

    var stage = (canvas.closest && canvas.closest('.graph-canvas-stage')) || canvas.parentNode || canvas;
    var emptyNotice = document.createElement('div');
    emptyNotice.id = 'graph-empty-notice';
    emptyNotice.className = 'graph-empty-filter';
    emptyNotice.hidden = true;
    emptyNotice.innerHTML = '<div class="graph-empty-filter-card">' +
      '<div class="graph-empty-filter-icon" aria-hidden="true"><svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg></div>' +
      '<h3 class="graph-empty-filter-title">未匹配到任何笔记或关系</h3>' +
      '<p class="graph-empty-filter-desc">当前搜索关键词、分类或时间范围筛选下无内容，请尝试调整或重置条件。</p>' +
      '<button type="button" class="graph-empty-filter-btn" id="graph-clear-filters">清空所有筛选</button>' +
      '</div>';
    stage.appendChild(emptyNotice);

    var clearFiltersBtn = emptyNotice.querySelector('#graph-clear-filters');
    if (clearFiltersBtn) {
      clearFiltersBtn.addEventListener('click', function () {
        query = '';
        topicId = '';
        category = '*';
        relation = '*';
        timeRange = 'all';
        focusDepth = Infinity;
        if (search) search.value = '';
        if (relationFilter) relationFilter.value = '*';
        updateControls();
        writeUrl(true);
        render();
        fit();
        announce('已清空所有筛选条件');
      });
    }
    var settings = document.createElement('details');
    settings.className = 'graph-layout-settings';
    settings.innerHTML = '<summary>布局微调与连线控制</summary><div class="graph-layout-panel">' +
      '<div class="graph-layout-panel-head"><strong data-layout-name>拓扑语义层级流</strong>' +
      '<p data-layout-hint></p></div>' +
      '<fieldset class="graph-layout-fieldset"><legend>布局与排版</legend>' +
      '<label for="graph-layout-root-select">中心根节点<select id="graph-layout-root-select" name="layout_root" data-layout-root aria-label="中心根节点"></select></label>' +
      '<label for="graph-layout-spacing-input">节点间距 <output data-layout-spacing-value></output>' +
      '<input id="graph-layout-spacing-input" name="layout_spacing" type="range" data-layout-spacing min="0.7" max="2" step="0.1" aria-label="节点间距"></label>' +
      '<label for="graph-layout-orientation-select">层级方向<select id="graph-layout-orientation-select" name="layout_orientation" data-layout-orientation aria-label="层级方向"><option value="vertical">从上到下 (纵向树)</option>' +
      '<option value="horizontal">从左到右 (横向树)</option></select></label>' +
      '<label class="graph-layout-check"><input id="graph-layout-freeze-check" name="layout_freeze" type="checkbox" data-layout-freeze aria-label="固定布局，停止自动移动">固定布局，停止自动移动</label>' +
      '<div class="graph-layout-actions-row">' +
      '<button type="button" data-layout-reset>重置位置</button>' +
      '<button type="button" data-focus-roots>聚焦中心根节点</button>' +
      '<button type="button" data-set-as-root>设选中为根</button></div></fieldset>' +
      '<fieldset class="graph-layout-fieldset"><legend>连线与拓扑路由 (MECE)</legend>' +
      '<label for="graph-edge-routing-select">连线形态<select id="graph-edge-routing-select" name="edge_routing" data-edge-routing aria-label="连线形态">' +
      '<option value="spline">平滑流线 (Spline S-Curve)</option>' +
      '<option value="straight">经典直连 (Straight Ray)</option>' +
      '<option value="stepped">阶梯分流 (Stepped Circuit)</option></select></label>' +
      '<label for="graph-edge-labels-select">关系徽章<select id="graph-edge-labels-select" name="edge_labels" data-edge-labels aria-label="关系徽章">' +
      '<option value="auto">智能避让 (Auto)</option>' +
      '<option value="always">始终显示 (Always)</option>' +
      '<option value="hover">仅悬停时 (Hover)</option>' +
      '<option value="none">隐藏徽章 (None)</option></select></label>' +
      '<label class="graph-layout-check"><input id="graph-edge-trunk-check" name="edge_trunk" type="checkbox" data-edge-show-trunk aria-label="显示根节点衍生主干线">显示根节点衍生主干线 (L0-L1)</label>' +
      '<label class="graph-layout-check"><input id="graph-edge-branch-check" name="edge_branch" type="checkbox" data-edge-show-branch aria-label="显示次级衍生分支线">显示次级衍生分支线 (L1-L2)</label>' +
      '<label class="graph-layout-check"><input id="graph-edge-cross-check" name="edge_cross" type="checkbox" data-edge-show-cross aria-label="显示跨分支网状关联线">显示跨分支网状关联线 (Cross)</label>' +
      '<label class="graph-layout-check"><input id="graph-edge-particles-check" name="edge_particles" type="checkbox" data-edge-particles aria-label="动态流向粒子动效">动态流向粒子动效 (Flow Particles)</label></fieldset>' +
      '<fieldset class="graph-layout-fieldset"><legend>节点与层级徽章</legend>' +
      '<label class="graph-layout-check"><input id="graph-node-tier-check" name="node_tier" type="checkbox" data-node-tier-badges aria-label="显示节点层级微标">显示节点层级微标 (L0 根 / L1 主支)</label></fieldset>' +
      '<small>知识图谱拓扑排版：层级分明、主干突出、端点避障精准。</small></div>';
    controls.insertBefore(settings, document.getElementById('btn-layout'));
    var layoutSelect = settings.querySelector('[data-layout-mode]');
    var layoutMenu = document.getElementById('graph-layout-options');
    var layoutLabel = document.getElementById('graph-layout-label');
    var layoutSearch = document.getElementById('graph-layout-search');
    var layoutCategories = document.getElementById('graph-layout-categories');
    var layoutCategoryNames = { hierarchical: '层级结构', network: '网状结构', radial: '辐射结构', grid: '网格结构' };
    var activeLayoutCategory = '*';

    if (layoutSelect) {
      layouts.modes.forEach(function (mode) {
        var option = document.createElement('option'); option.value = mode; option.textContent = layouts.labels[mode];
        layoutSelect.appendChild(option);
      });
      layoutSelect.addEventListener('change', function () { applyLayout(layoutSelect.value); });
    }

    function renderCommandBarLayoutMenu() {
      if (!layoutMenu) return;
      var query = layoutSearch ? layoutSearch.value.trim().toLowerCase() : '';
      layoutMenu.textContent = '';
      if (layoutCategories) {
        layoutCategories.textContent = '';
        ['*', 'hierarchical', 'network', 'radial', 'grid'].forEach(function (cat) {
          var btn = document.createElement('button');
          var catCount = cat === '*' ? layouts.modes.length :
            layouts.modes.filter(function (k) { return (layouts.categories && layouts.categories[k]) === cat; }).length;
          btn.type = 'button';
          btn.textContent = (layoutCategoryNames[cat] || '全部') + ' ' + catCount;
          btn.setAttribute('aria-pressed', cat === activeLayoutCategory ? 'true' : 'false');
          btn.addEventListener('click', function () {
            activeLayoutCategory = cat;
            renderCommandBarLayoutMenu();
          });
          layoutCategories.appendChild(btn);
        });
      }
      var filteredModes = layouts.modes.filter(function (key) {
        var cat = (layouts.categories && layouts.categories[key]) || 'network';
        var label = layouts.labels[key] || key;
        var hint = layouts.hints[key] || '';
        var catName = layoutCategoryNames[cat] || '';
        var matchCat = activeLayoutCategory === '*' || cat === activeLayoutCategory;
        var matchQuery = !query || (label + ' ' + hint + ' ' + catName).toLowerCase().includes(query);
        return matchCat && matchQuery;
      });
      filteredModes.forEach(function (key) {
        var cat = (layouts.categories && layouts.categories[key]) || 'network';
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.dataset.layout = key;
        btn.setAttribute('aria-pressed', key === layoutMode ? 'true' : 'false');
        var caption = document.createElement('span');
        caption.className = 'graph-layout-caption';
        var title = document.createElement('strong');
        title.textContent = layouts.labels[key] || key;
        var group = document.createElement('em');
        group.textContent = layoutCategoryNames[cat] || '';
        caption.appendChild(title);
        caption.appendChild(group);
        btn.appendChild(caption);
        var hint = document.createElement('small');
        hint.textContent = layouts.hints[key] || '';
        btn.appendChild(hint);
        btn.addEventListener('click', function () {
          applyLayout(key);
          var details = layoutMenu.closest('details');
          if (details) details.open = false;
        });
        layoutMenu.appendChild(btn);
      });
      if (layoutLabel) layoutLabel.textContent = layouts.labels[layoutMode] || layoutMode;
    }
    if (layoutSearch) layoutSearch.addEventListener('input', renderCommandBarLayoutMenu);

    function syncLayoutSettings() {
      if (layoutSelect) layoutSelect.value = layoutMode;
      updatePerspectivePresetButtons();
      var nameEl = settings.querySelector('[data-layout-name]');
      if (nameEl) nameEl.textContent = layouts.labels[layoutMode] || layoutMode;
      settings.querySelector('summary').textContent = '布局微调与连线控制';
      settings.querySelector('[data-layout-hint]').textContent = layouts.hints[layoutMode] || '';
      settings.querySelector('[data-layout-spacing]').value = layoutOptions.spacing;
      settings.querySelector('[data-layout-spacing-value]').textContent = Number(layoutOptions.spacing).toFixed(1) + '×';
      settings.querySelector('[data-layout-orientation]').value = layoutOptions.orientation;
      settings.querySelector('[data-layout-orientation]').disabled = !['hierarchy', 'semantic', 'dagre', 'treeVertical', 'treeHorizontal'].includes(layoutMode);
      settings.querySelector('[data-layout-freeze]').checked = frozen;

      var rootSelect = settings.querySelector('[data-layout-root]');
      if (rootSelect) {
        rootSelect.innerHTML = '';
        var optAuto = document.createElement('option');
        optAuto.value = '';
        optAuto.textContent = '自动推导 (最高度数枢纽)';
        rootSelect.appendChild(optAuto);
        var sortedRoots = graph.nodes.filter(function (n) { return (n.degree || 0) > 0; })
          .sort(function (a, b) { return (b.degree || 0) - (a.degree || 0) || a.name.localeCompare(b.name); });
        sortedRoots.forEach(function (n) {
          var opt = document.createElement('option');
          opt.value = n.id;
          opt.textContent = n.name + ' (' + n.degree + ' 条关系)';
          rootSelect.appendChild(opt);
        });
        rootSelect.value = layoutOptions.focusedNodeId || '';
      }

      var routingEl = settings.querySelector('[data-edge-routing]');
      if (routingEl) routingEl.value = presentation.routingMode || 'spline';
      var labelsEl = settings.querySelector('[data-edge-labels]');
      if (labelsEl) labelsEl.value = presentation.edgeLabelDisplay || 'auto';
      var trunkEl = settings.querySelector('[data-edge-show-trunk]');
      if (trunkEl) trunkEl.checked = presentation.showTrunk !== false;
      var branchEl = settings.querySelector('[data-edge-show-branch]');
      if (branchEl) branchEl.checked = presentation.showBranch !== false;
      var crossEl = settings.querySelector('[data-edge-show-cross]');
      if (crossEl) crossEl.checked = presentation.showCross !== false;
      var partEl = settings.querySelector('[data-edge-particles]');
      if (partEl) partEl.checked = presentation.enableParticles !== false;
      var tierBadgesEl = settings.querySelector('[data-node-tier-badges]');
      if (tierBadgesEl) tierBadgesEl.checked = presentation.showTierBadges !== false;

      document.body.classList.toggle('has-particles', presentation.enableParticles !== false);

      if (layoutLabel) layoutLabel.textContent = layouts.labels[layoutMode] || layoutMode;
      renderCommandBarLayoutMenu();
    }
    function savePresentation() {
      try { localStorage.setItem('org-museum-graph-presentation', JSON.stringify({
        mode: layoutMode,
        spacing: layoutOptions.spacing,
        orientation: layoutOptions.orientation,
        focusedNodeId: layoutOptions.focusedNodeId,
        frozen: frozen,
        routingMode: presentation.routingMode,
        edgeLabelDisplay: presentation.edgeLabelDisplay,
        showTrunk: presentation.showTrunk,
        showBranch: presentation.showBranch,
        showCross: presentation.showCross,
        enableParticles: presentation.enableParticles,
        showTierBadges: presentation.showTierBadges
      })); } catch (_error) {}
    }
    function computeFitTransform(nodesOrPoints, targetScale) {
      if (!nodesOrPoints || !nodesOrPoints.length) return d3.zoomIdentity;
      var w = canvas.clientWidth || 900, h = canvas.clientHeight || 700;
      var xs = nodesOrPoints.map(function (n) { return n.x || 0; });
      var ys = nodesOrPoints.map(function (n) { return n.y || 0; });
      var minX = Math.min.apply(null, xs), maxX = Math.max.apply(null, xs);
      var minY = Math.min.apply(null, ys), maxY = Math.max.apply(null, ys);
      var centerX = (minX + maxX) / 2, centerY = (minY + maxY) / 2;
      var marginX = 90, marginY = 55;
      var bw = Math.max(maxX - minX + marginX * 2, 80);
      var bh = Math.max(maxY - minY + marginY * 2, 80);
      var safePad = 32;
      // Reserve room for outward-facing labels on the outermost nodes.
      var spread = nodesOrPoints.some(function (n) { return n.captionSide; });
      var labelPad = spread ? Math.min(w*.30, w<600 ? 104 : 175) : Math.min(86, w * .10);
      var availableW = Math.max(120, w - labelPad * 2);
      var availableH = Math.max(120, h - safePad * 2);
      var fitScale = Math.min(availableW / bw, availableH / bh);
      var scale = typeof targetScale === 'number' ? targetScale :
        Math.max(.05, Math.min(fitScale, targetScale === 'fit' ? 1.35 : 1));
      var visualCenterX = w / 2, visualCenterY = h / 2;
      var tx = visualCenterX - centerX * scale;
      var ty = visualCenterY - centerY * scale;
      return d3.zoomIdentity.translate(tx, ty).scale(scale);
    }
    function transitionToLayout(targetPositions, duration) {
      if (layoutTimer) { layoutTimer.stop(); layoutTimer = null; }
      duration = duration || 650;
      var startMap = new Map();
      activeNodes.forEach(function (n) {
        startMap.set(n.id, { x: n.x, y: n.y, z: n.z || 0 });
      });
      var ease = (d3 && d3.easeCubicOut) ? d3.easeCubicOut : function (t) { return --t * t * t + 1; };
      var shouldFit = autoFitPending;
      var startTr = (dimension === '2d' && shouldFit) ? d3.zoomTransform(svg.node()) : null;
      var targetPts = Array.from(targetPositions.values());
      var targetTr = (dimension === '2d' && shouldFit) ? computeFitTransform(targetPts, 'fit') : null;

      layoutTimer = d3.timer(function (elapsed) {
        var progress = Math.min(1, elapsed / duration);
        var t = ease(progress);

        activeNodes.forEach(function (node) {
          var s = startMap.get(node.id);
          var target = targetPositions.get(node.id);
          if (s && target) {
            node.x = s.x + (target.x - s.x) * t;
            node.y = s.y + (target.y - s.y) * t;
            node.z = (s.z || 0) + ((target.z || 0) - (s.z || 0)) * t;
          }
        });

        if (startTr && targetTr) {
          var curK = startTr.k + (targetTr.k - startTr.k) * t;
          var curX = startTr.x + (targetTr.x - startTr.x) * t;
          var curY = startTr.y + (targetTr.y - startTr.y) * t;
          zoomScale = curK;
          svg.interrupt().call(zoom.transform, d3.zoomIdentity.translate(curX, curY).scale(curK));
        }

        if (progress < 1) tick(true);

        if (progress >= 1) {
          if (layoutTimer) { layoutTimer.stop(); layoutTimer = null; }
          activeNodes.forEach(function (node) {
            var target = targetPositions.get(node.id);
            if (target) {
              node.x = target.x;
              node.y = target.y;
              node.z = target.z || 0;
            }
          });
          rememberPositions();
          tick();
          autoFitPending = false;
          updateZoomButtons();
        }
      });
    }
    function applyLayout(mode, animate) {
      if (view === 'topics') setView('relations', false);
      if (animate === undefined) animate = true;
      if (layoutTimer) { layoutTimer.stop(); layoutTimer = null; }
      rememberPositions();
      layoutMode = mode;
      var visible = visibleNodes();
      positions = layouts.positions(visible, graph.links, mode, canvas.clientWidth || 900,
        canvas.clientHeight || 700, layoutOptions);
      positions.forEach(function (pos) { delete pos.fx; delete pos.fy; });
      if (simulation) activeNodes.forEach(function (n) { n.fx = null; n.fy = null; });
      autoFitPending = true;
      syncLayoutSettings();
      savePresentation();
      writeUrl(false);
      announce('已使用' + (layouts.labels[mode] || mode) + '布局');

      var canAnimate = animate && mode !== 'force' && activeNodes.length > 0 &&
        nodeSelection && !nodeSelection.empty && !nodeSelection.empty();
      if (canAnimate) {
        var previousPositions = new Map();
        activeNodes.forEach(function (n) { previousPositions.set(n.id, { x: n.x, y: n.y, z: n.z || 0 }); });
        var targets = positions;
        positions = new Map();
        render(previousPositions, targets);
        transitionToLayout(targets, 650);
      } else {
        render();
        fit();
      }
    }
    settings.querySelector('[data-layout-spacing]').addEventListener('input', function (event) {
      settings.querySelector('[data-layout-spacing-value]').textContent = Number(event.target.value).toFixed(1) + '×';
    });
    settings.querySelector('[data-layout-spacing]').addEventListener('change', function (event) {
      layoutOptions.spacing = Number(event.target.value); applyLayout(layoutMode);
    });
    settings.querySelector('[data-layout-orientation]').addEventListener('change', function (event) {
      layoutOptions.orientation = event.target.value; applyLayout(layoutMode);
    });
    settings.querySelector('[data-layout-freeze]').addEventListener('change', function (event) {
      frozen = event.target.checked; rememberPositions(); savePresentation(); render();
    });
    settings.querySelector('[data-layout-reset]').addEventListener('click', function () { applyLayout(layoutMode); });
    var rootSelectEl = settings.querySelector('[data-layout-root]');
    if (rootSelectEl) {
      rootSelectEl.addEventListener('change', function (event) {
        layoutOptions.focusedNodeId = event.target.value || null;
        applyLayout(layoutMode);
      });
    }
    var focusRootsBtn = settings.querySelector('[data-focus-roots]');
    if (focusRootsBtn) {
      focusRootsBtn.addEventListener('click', function () {
        var roots = activeNodes.filter(function (n) { return !!n.isRoot; });
        if (!roots.length) {
          roots = activeNodes.filter(function (n) { return n.depth != null && n.depth === 0; });
        }
        if (roots.length) {
          selectedNodeId = roots[0].id;
          applyEdgeFocus();
          showNode(roots[0]);
          refreshFocusLabels();
          announce('已聚焦根节点: ' + roots.map(function (n) { return n.name; }).join('、'));
        }
      });
    }
    var setAsRootBtn = settings.querySelector('[data-set-as-root]');
    if (setAsRootBtn) {
      setAsRootBtn.addEventListener('click', function () {
        if (selectedNodeId) {
          layoutOptions.focusedNodeId = selectedNodeId;
          applyLayout(layoutMode);
          announce('已将 ' + (nodeById(selectedNodeId) || {}).name + ' 设为根节点并重排');
        } else {
          announce('请先选中一个节点作为根节点');
        }
      });
    }
    var edgeRoutingSelect = settings.querySelector('[data-edge-routing]');
    if (edgeRoutingSelect) {
      edgeRoutingSelect.addEventListener('change', function (event) {
        presentation.routingMode = event.target.value;
        savePresentation();
        drawEdges();
      });
    }
    var edgeLabelsSelect = settings.querySelector('[data-edge-labels]');
    if (edgeLabelsSelect) {
      edgeLabelsSelect.addEventListener('change', function (event) {
        presentation.edgeLabelDisplay = event.target.value;
        savePresentation();
        drawEdges();
      });
    }
    var edgeShowTrunkCheck = settings.querySelector('[data-edge-show-trunk]');
    if (edgeShowTrunkCheck) {
      edgeShowTrunkCheck.addEventListener('change', function (event) {
        presentation.showTrunk = event.target.checked;
        savePresentation();
        render();
      });
    }
    var edgeShowBranchCheck = settings.querySelector('[data-edge-show-branch]');
    if (edgeShowBranchCheck) {
      edgeShowBranchCheck.addEventListener('change', function (event) {
        presentation.showBranch = event.target.checked;
        savePresentation();
        render();
      });
    }
    var edgeShowCrossCheck = settings.querySelector('[data-edge-show-cross]');
    if (edgeShowCrossCheck) {
      edgeShowCrossCheck.addEventListener('change', function (event) {
        presentation.showCross = event.target.checked;
        savePresentation();
        render();
      });
    }
    var edgeParticlesCheck = settings.querySelector('[data-edge-particles]');
    if (edgeParticlesCheck) {
      edgeParticlesCheck.addEventListener('change', function (event) {
        presentation.enableParticles = event.target.checked;
        savePresentation();
        document.body.classList.toggle('has-particles', presentation.enableParticles);
        drawEdges();
      });
    }
    var nodeTierBadgesCheck = settings.querySelector('[data-node-tier-badges]');
    if (nodeTierBadgesCheck) {
      nodeTierBadgesCheck.addEventListener('change', function (event) {
        presentation.showTierBadges = event.target.checked;
        savePresentation();
        render();
      });
    }
    document.addEventListener('click', function (event) {
      if (!settings.contains(event.target)) settings.open = false;
      document.querySelectorAll('.graph-commandbar details[open]').forEach(function (d) {
        if (!d.contains(event.target)) d.open = false;
      });
    });
    settings.addEventListener('keydown', function (event) {
      if (event.key === 'Escape') { settings.open = false; settings.querySelector('summary').focus(); }
    });
    syncLayoutSettings();
    document.body.classList.add('is-network-runtime');

    function announce(message) { status.textContent = message; }
    function writeUrl(push) {
      var url = new URL(location.href);
      [['q', query], ['category', category === '*' ? '' : category],
       ['relation', relation === '*' ? '' : relation],
       ['time', timeRange === 'all' ? '' : timeRange],
       ['focus', selectedNodeId],
       ['view', view], ['topic', topicId], ['page', topicPage > 1 ? topicPage : ''],
       ['dimension', dimension === '3d' ? '3d' : ''], ['layout', layoutMode]].forEach(function (entry) {
        if (entry[1]) url.searchParams.set(entry[0], entry[1]);
        else url.searchParams.delete(entry[0]);
      });
      history[push ? 'pushState' : 'replaceState']({}, '', url.pathname + url.search + url.hash);
    }
    function nodeById(id) { return graph.nodes.find(function (node) { return node.id === id; }); }
    function endpoint(value) { return value && typeof value === 'object' ? value.id : value; }
    function edgeSource(edge) { return endpoint(edge.source); }
    function edgeTarget(edge) { return endpoint(edge.target); }
    function shortName(name, compact) {
      return graphTitle(name, compact, window.innerWidth < 600);
    }
    function color(node) {
      return window.orgMuseumCategoryColor ? window.orgMuseumCategoryColor(node.group) : 'var(--museum-node-fill)';
    }
    function isNodeRoot(node) {
      if (!node) return false;
      if (typeof node.isRoot === 'boolean') return node.isRoot;
      return node.depth != null && node.depth === 0;
    }
    function radius(node) {
      var isRoot = isNodeRoot(node);
      var isIsolated = (node.degree || 0) === 0;
      var base = isRoot ? 22 : (node.depth === 1 ? 15 : (isIsolated ? 9.5 : 12.5));
      return base + Math.min(8, Math.sqrt(Math.max(0, node.degree || 0)) * 2);
    }
    function snapshot(value) {
      return JSON.stringify(value);
    }
    function setGraph(value) {
      var next = snapshot(value);
      if (next === lastSnapshot) return;
      graph = {nodes: (value.nodes || []).map(function (node) { return Object.assign({}, node); }),
        links: (value.links || []).map(function (edge) { return Object.assign({}, edge); }),
        meta: value.meta || {}};
      var currentIds = new Set(graph.nodes.map(function (node) { return node.id; }));
      positions.forEach(function (_position, id) { if (!currentIds.has(id)) positions.delete(id); });
      lastSnapshot = next;
      topics = layouts.topics(graph.nodes, graph.links);
      if (!topics.some(function (t) { return t.id === topicId; })) topicId = '';
      if (!topics.length && view === 'topics') view = 'relations';
      topicTab.hidden = !topics.length;
      syncView();
      if (selectedNodeId && !nodeById(selectedNodeId)) selectedNodeId = '';
      if (selectedEdgeId && !graph.links.some(function (edge) { return edge.id === selectedEdgeId; })) selectedEdgeId = '';
      updateControls();
      render();
      if (selectedEdgeId) showEdge(graph.links.find(function (edge) { return edge.id === selectedEdgeId; }));
      else if (selectedNodeId) showNode(nodeById(selectedNodeId), false);
      else showPrompt();
    }

    var svg = d3.select(canvas).append('svg')
      .attr('role', 'group')
      .attr('aria-label', '可探索知识图谱')
      .style('display', 'block')
      .style('width', '100%')
      .style('height', '100%')
      .style('pointer-events', 'all')
      .style('cursor', 'grab');

    // 1. Transparent full-canvas catcher: ensures every single pixel of empty space
    // captures pointer, drag, and wheel events without browser SVG dropouts (from DuckDB Editor)
    var bgCatcher = svg.append('rect')
      .attr('class', 'graph-canvas-catcher')
      .attr('x', 0)
      .attr('y', 0)
      .attr('width', '100%')
      .attr('height', '100%')
      .attr('fill', '#000')
      .attr('fill-opacity', 0)
      .attr('pointer-events', 'all')
      .style('pointer-events', 'all')
      .style('cursor', 'grab');

    var routedTransform, settleTimer;
    function settleEdges() {
      if (settleTimer == null) svg.classed('is-moving', true);
      clearTimeout(settleTimer);
      settleTimer = setTimeout(function () {
        settleTimer = null;
        svg.classed('is-scaling', false);
        placeLabels();
        drawEdges();
      }, 120);
    }
    var edgeLayer = svg.append('g').attr('class', 'graph-links');
    var root = svg.append('g');
    var nodeLayer = root.append('g').attr('class', 'graph-nodes');
    var defs = svg.append('defs');

    // 1. DuckDB Editor Dot Grid Pattern for subtle technical texture
    defs.append('pattern')
      .attr('id', 'museum-dot-grid')
      .attr('width', 24)
      .attr('height', 24)
      .attr('patternUnits', 'userSpaceOnUse')
      .append('circle')
      .attr('cx', 12)
      .attr('cy', 12)
      .attr('r', 1.15)
      .attr('class', 'graph-grid-dot');

    // 2. High-precision feathered arrow markers and filters from DuckDB Editor
    var glowFilter = defs.append('filter')
      .attr('id', 'network-glow')
      .attr('x', '-30%').attr('y', '-30%')
      .attr('width', '160%').attr('height', '160%');
    glowFilter.append('feGaussianBlur')
      .attr('stdDeviation', '3.5')
      .attr('result', 'blur');
    var feMerge = glowFilter.append('feMerge');
    feMerge.append('feMergeNode').attr('in', 'blur');
    feMerge.append('feMergeNode').attr('in', 'SourceGraphic');

    var rootGrad = defs.append('radialGradient')
      .attr('id', 'network-radial-root')
      .attr('cx', '35%').attr('cy', '35%').attr('r', '65%');
    rootGrad.append('stop').attr('offset', '0%').attr('stop-color', '#ffffff').attr('stop-opacity', '0.45');
    rootGrad.append('stop').attr('offset', '45%').attr('stop-color', 'var(--graph-node-root-fill, #0e7490)').attr('stop-opacity', '0.22');
    rootGrad.append('stop').attr('offset', '100%').attr('stop-color', 'transparent').attr('stop-opacity', '0');

    defs.append('marker').attr('id', 'network-arrow')
      .attr('viewBox', '0 -4 10 8').attr('refX', 8.6).attr('refY', 0)
      .attr('markerUnits', 'userSpaceOnUse')
      .attr('markerWidth', 7.5).attr('markerHeight', 7.5)
      .attr('orient', 'auto-start-reverse').append('path')
      .attr('d', 'M0,-2.6L7.8,0L0,2.6L1.8,0Z').attr('fill', 'currentColor');

    defs.append('marker').attr('id', 'network-arrow-selected')
      .attr('viewBox', '0 -4 10 8').attr('refX', 9.0).attr('refY', 0)
      .attr('markerUnits', 'userSpaceOnUse')
      .attr('markerWidth', 9.0).attr('markerHeight', 9.0)
      .attr('orient', 'auto-start-reverse').append('path')
      .attr('d', 'M0,-2.8L8.2,0L0,2.8L2.0,0Z').attr('fill', 'currentColor');

    defs.append('marker').attr('id', 'network-arrow-trunk')
      .attr('viewBox', '0 -4 10 8').attr('refX', 8.8).attr('refY', 0)
      .attr('markerUnits', 'userSpaceOnUse')
      .attr('markerWidth', 8.2).attr('markerHeight', 8.2)
      .attr('orient', 'auto-start-reverse').append('path')
      .attr('d', 'M0,-2.7L8.0,0L0,2.7L1.8,0Z').attr('fill', 'currentColor');

    defs.append('marker').attr('id', 'network-arrow-branch')
      .attr('viewBox', '0 -4 10 8').attr('refX', 8.6).attr('refY', 0)
      .attr('markerUnits', 'userSpaceOnUse')
      .attr('markerWidth', 7.2).attr('markerHeight', 7.2)
      .attr('orient', 'auto-start-reverse').append('path')
      .attr('d', 'M0,-2.5L7.4,0L0,2.5L1.6,0Z').attr('fill', 'currentColor');

    defs.append('marker').attr('id', 'network-arrow-cross')
      .attr('viewBox', '0 -4 10 8').attr('refX', 8.4).attr('refY', 0)
      .attr('markerUnits', 'userSpaceOnUse')
      .attr('markerWidth', 6.8).attr('markerHeight', 6.8)
      .attr('orient', 'auto-start-reverse').append('path')
      .attr('d', 'M0,-2.4L7.0,0L0,2.4L1.5,0Z').attr('fill', 'currentColor');

    defs.append('marker').attr('id', 'network-arrow-upstream')
      .attr('viewBox', '0 -4 10 8').attr('refX', 8.8).attr('refY', 0)
      .attr('markerUnits', 'userSpaceOnUse')
      .attr('markerWidth', 8.2).attr('markerHeight', 8.2)
      .attr('orient', 'auto-start-reverse').append('path')
      .attr('d', 'M0,-2.7L8.0,0L0,2.7L1.8,0Z').attr('fill', 'var(--graph-upstream)');

    defs.append('marker').attr('id', 'network-arrow-downstream')
      .attr('viewBox', '0 -4 10 8').attr('refX', 8.8).attr('refY', 0)
      .attr('markerUnits', 'userSpaceOnUse')
      .attr('markerWidth', 8.2).attr('markerHeight', 8.2)
      .attr('orient', 'auto-start-reverse').append('path')
      .attr('d', 'M0,-2.7L8.0,0L0,2.7L1.8,0Z').attr('fill', 'var(--graph-downstream)');

    // Dot grid background plate: pans and zooms with content for immersive spatial depth
    var gridRect = root.append('rect')
      .attr('class', 'graph-canvas-grid')
      .attr('x', -20000)
      .attr('y', -20000)
      .attr('width', 40000)
      .attr('height', 40000)
      .attr('fill', 'url(#museum-dot-grid)')
      .attr('pointer-events', 'none');

    function updateZoomButtons() {
      var inBtn = document.getElementById('btn-zoom-in');
      var outBtn = document.getElementById('btn-zoom-out');
      var effScale = dimension === '3d' ? (camera.zoom || 0.75) : (zoomScale || 0.75);
      if (inBtn) inBtn.disabled = effScale >= 9.9;
      if (outBtn) outBtn.disabled = effScale <= 0.055;
      var levelEl = document.getElementById('btn-zoom-level') || document.querySelector('.graph-zoom-level');
      if (levelEl) {
        var pct = Math.round(effScale * 100);
        levelEl.textContent = pct + '%';
        levelEl.setAttribute('aria-label', '当前缩放 ' + pct + '%，点击重置为 75%');
      }
    }

    var zoom = d3.zoom()
      .scaleExtent([0.05, 10])
      .wheelDelta(function (event) {
        // High-precision smooth wheel delta centered at cursor
        return -event.deltaY * (event.deltaMode === 1 ? 0.05 : event.deltaMode ? 1 : 0.002);
      })
      .filter(function (event) {
        if (event.button === 2) return false; // right-click reserved
        if (event.type === 'wheel') return dimension === '2d'; // mouse wheel zoom anywhere in 2d
        // Support both left-click (0) and middle-mouse button (1) dragging/panning
        return dimension === '2d' && (event.button === 0 || event.button === 1);
      })
      .on('zoom', function (event) {
        if (event.sourceEvent) autoFitPending = false;
        if (hoveredNodeId || hoveredEdgeId) {
          clearGraphHover();
          applyEdgeFocus();
        }
        zoomScale = event.transform.k;
        root.attr('transform', event.transform);
        // Edges use screen coordinates. Apply the delta from the last route
        // to the entire layer while the camera moves, including hit targets.
        if (routedTransform && dimension === '2d') {
          var ratio = zoomScale / routedTransform.k;
          if (ratio !== 1) svg.classed('is-scaling', true);
          edgeLayer.attr('transform', 'translate(' + (event.transform.x - ratio * routedTransform.x) +
            ',' + (event.transform.y - ratio * routedTransform.y) + ') scale(' + ratio + ')');
          settleEdges();
        }
        updateZoomButtons();
      });

    svg.call(zoom).on('dblclick.zoom', null);

    // Double-click on blank space triggers fit-all
    svg.on('dblclick', function (event) {
      if (event.target === svg.node() || (event.target && event.target.classList && event.target.classList.contains('graph-canvas-catcher'))) {
        event.preventDefault();
        fit();
      }
    });

    // Prevent default Windows Chrome autoscroll compass icon on middle-click
    function preventMiddleAutoscroll(event) {
      if (event.button === 1) event.preventDefault();
    }
    ['mousedown', 'pointerdown', 'auxclick'].forEach(function (type) {
      svg.node().addEventListener(type, preventMiddleAutoscroll);
      canvas.addEventListener(type, preventMiddleAutoscroll);
    });

    // Fallback wheel zoom delegator: guarantees any mousewheel on canvas or stage outside SVG triggers smooth zoom
    function handleCanvasWheel(event) {
      if (dimension !== '2d') return;
      if (event.defaultPrevented) return;
      event.preventDefault();
      var delta = -event.deltaY * (event.deltaMode === 1 ? 0.05 : event.deltaMode ? 1 : 0.002);
      var factor = Math.pow(2, delta);
      var targetScale = Math.max(0.05, Math.min(10, zoomScale * factor));
      if (Math.abs(targetScale - zoomScale) < 1e-4) return;
      var rect = canvas.getBoundingClientRect();
      var pointer = [event.clientX - rect.left, event.clientY - rect.top];
      svg.call(zoom.scaleBy, factor, pointer);
    }
    canvas.addEventListener('wheel', handleCanvasWheel, { passive: false });
    var stage = canvas.closest('.graph-canvas-stage');
    if (stage) stage.addEventListener('wheel', handleCanvasWheel, { passive: false });

    function project(node) {
      if (dimension === '2d') return {x: node.x, y: node.y, scale: 1, depth: 0};
      var w = canvas.clientWidth || 900, h = canvas.clientHeight || 700;
      var x = (Number.isFinite(node.x) ? node.x : w / 2) - camera.centerX;
      var y = (Number.isFinite(node.y) ? node.y : h / 2) - camera.centerY;
      var z = (node.z || 0) - camera.centerZ;
      var cy = Math.cos(camera.yaw), sy = Math.sin(camera.yaw);
      var cp = Math.cos(camera.pitch), sp = Math.sin(camera.pitch);
      var rotatedX = x * cy + z * sy;
      var rotatedZ = z * cy - x * sy;
      var rotatedY = y * cp - rotatedZ * sp;
      var depth = y * sp + rotatedZ * cp;
      var scale = camera.zoom * 950 / Math.max(280, 950 - depth);
      return {x: w / 2 + rotatedX * scale, y: h / 2 + rotatedY * scale,
        scale: scale, depth: depth};
    }
    function rememberPositions() {
      activeNodes.forEach(function (node) {
        var existing = positions.get(node.id) || {};
        positions.set(node.id, Object.assign({}, existing, {
          x: node.x, y: node.y, z: node.z || 0,
          cx: node.cx, cy: node.cy,
          depth: node.depth, rank: node.rank, isRoot: node.isRoot,
          fx: node.fx, fy: node.fy
        }));
      });
    }
    function updateDimensionControls() {
      explore.querySelectorAll('[data-dimension]').forEach(function (button) {
        button.setAttribute('aria-pressed', button.dataset.dimension === dimension ? 'true' : 'false');
      });
      canvas.classList.toggle('is-3d', dimension === '3d');
      svg.attr('aria-label', dimension === '3d' ? '可旋转的三维知识图谱' : '可探索知识图谱');
      root.attr('transform', dimension === '3d' ? null : d3.zoomTransform(svg.node()));
    }
    function updateExploreButtons() {
      explore.querySelectorAll('[data-explore]').forEach(function (button) {
        var action = button.dataset.explore;
        var pressed = false;
        if (action === 'collapse') {
          pressed = Boolean(selectedNodeId && focusDepth === 1);
        } else if (action === 'expand') {
          pressed = Boolean(selectedNodeId && Number.isFinite(focusDepth) && focusDepth > 1);
        } else if (action === 'connected') {
          pressed = !topicId && !showIsolated && !Number.isFinite(focusDepth);
        } else if (action === 'all') {
          pressed = showIsolated && !Number.isFinite(focusDepth);
        }
        button.setAttribute('aria-pressed', pressed ? 'true' : 'false');
      });
      updatePerspectivePresetButtons();
    }
    function updatePerspectivePresetButtons() {
      explore.querySelectorAll('[data-preset-layout]').forEach(function (button) {
        button.setAttribute('aria-pressed', button.dataset.presetLayout === layoutMode ? 'true' : 'false');
      });
    }
    switchDimension = function (name) {
      if (name !== '2d' && name !== '3d') return false;
      if (view === 'topics') setView('relations', false);
      if (dimension === name) return true;
      rememberPositions();
      dimension = name;
      window.orgMuseumGraphNetwork.dimension = name;
      updateDimensionControls();
      if (layoutTimer) { layoutTimer.stop(); layoutTimer = null; }
      svg.interrupt(); render(); fit(); writeUrl(false);
      return true;
    };

    function visibleNodes() {
      var topic = topics.find(function (t) { return t.id === topicId; });
      var filtered = graph.nodes.filter(function (node) {
        if (topic && !topic.ids.has(node.id)) return false;
        var text = [node.name, node.group].concat(node.tags || []).join(' ').toLowerCase();
        return (showIsolated || query || category !== '*' || !graph.links.length ||
          node.degree > 0 || node.id === selectedNodeId) &&
          (category === '*' || node.group === category) && (!query || text.includes(query));
      });
      if (relation !== '*') filtered = filtered.filter(function (node) {
        return graph.links.some(function (edge) {
          return edge.type === relation && (edgeSource(edge) === node.id || edgeTarget(edge) === node.id);
        });
      });
      if (timeRange !== 'all') {
        var days = parseInt(timeRange, 10);
        if (!isNaN(days) && days > 0) {
          var recentIds = recentNodeIds(graph.nodes, days);
          filtered = filtered.filter(function (node) {
            if (node.id === selectedNodeId) return true;
            return recentIds.has(node.id);
          });
        }
      }
      if (!selectedNodeId || !Number.isFinite(focusDepth)) return filtered;
      var allowed = new Set([selectedNodeId]);
      var frontier = [selectedNodeId];
      for (var step = 0; step < focusDepth; step += 1) {
        var next = [];
        graph.links.forEach(function (edge) {
          var source = edgeSource(edge), target = edgeTarget(edge);
          if (frontier.includes(source) && !allowed.has(target)) {allowed.add(target); next.push(target);}
          if (frontier.includes(target) && !allowed.has(source)) {allowed.add(source); next.push(source);}
        });
        frontier = next;
      }
      return filtered.filter(function (node) { return allowed.has(node.id); });
    }
    function screenRadius(node, scale) {
      return Math.max(isNodeRoot(node) ? 7 : 4, radius(node) * scale);
    }
    function positionNodeTooltip(tt, event, element) {
      var rect = event.type === 'focus' ? element.querySelector('.graph-node-dot').getBoundingClientRect() : null;
      var x = rect ? rect.right : event.clientX, y = rect ? rect.bottom : event.clientY;
      var w = tt.offsetWidth, h = tt.offsetHeight;
      tt.style.left = Math.max(8, x + w + 22 <= innerWidth ? x + 14 : x - w - 14) + 'px';
      tt.style.top = Math.max(8, y + h + 22 <= innerHeight ? y + 14 : y - h - 14) + 'px';
    }
    function refreshFocusLabels() {
      if (settleTimer == null) {
        placeLabels(true);
        drawEdges(true);
      }
    }
    function placeLabels(useRoutes) {
      if (!nodeSelection) return false;
      var transform = d3.zoomTransform(svg.node());
      var scale = dimension === '2d' ? transform.k : (camera.zoom || 1);
      var previousBoxes=new Map(nodeLabelBoxes.map(function(box){return [box.id,box];})),changed=false;
      nodeLabelBoxes = [];
      var centers = new Map(), entries = [];
      activeNodes.forEach(function (node) {
        var p = project(node), s = dimension === '2d' ? transform.k : Math.max(.55, Math.min(1.55, p.scale));
        centers.set(node.id, {x:dimension === '2d' ? transform.applyX(p.x) : p.x,
          y:dimension === '2d' ? transform.applyY(p.y) : p.y, r:screenRadius(node,s), scale:s});
      });
      function intersectsLine(a, b, box) {
        var lo=0,hi=1,dx=b.x-a.x,dy=b.y-a.y;
        var checks=[[-dx,a.x-box.x],[dx,box.x+box.width-a.x],[-dy,a.y-box.y],[dy,box.y+box.height-a.y]];
        for(var i=0;i<checks.length;i++) {
          var p=checks[i][0],q=checks[i][1];
          if(Math.abs(p)<1e-8){if(q<0)return false;continue;}
          var t=q/p;if(p<0)lo=Math.max(lo,t);else hi=Math.min(hi,t);
          if(lo>hi)return false;
        }
        return true;
      }
      nodeSelection.each(function (node) { entries.push({node:node, element:this}); });
      var neighbours = selectedNodeId && getAdjacentMap().get(selectedNodeId);
      function priority(node) {
        if (node.id === hoveredNodeId) return 3;
        if (node.id === selectedNodeId) return 2;
        return isNodeRoot(node) || (neighbours && neighbours.has(node.id)) ? 1 : 0;
      }
      entries.sort(function (a,b) {
        return priority(b.node)-priority(a.node) || (b.node.degree||0)-(a.node.degree||0) ||
          String(a.node.id).localeCompare(String(b.node.id));
      });
      var width = canvas.clientWidth, height = canvas.clientHeight;
      var lines = activeLinks.map(function (edge) {
        var a = centers.get(edgeSource(edge)), b = centers.get(edgeTarget(edge));
        if (!a || !b) return null;
        var route = useRoutes && edgeRoutes.get(edge.id);
        if (route && Math.abs(Math.hypot(route.start.x-a.x,route.start.y-a.y)-a.r)<25 &&
            Math.abs(Math.hypot(route.end.x-b.x,route.end.y-b.y)-b.r)<25) {
          var samples = [];
          for (var t=.02; t<.99; t+=.04) samples.push(edgeMath.point(route,t));
          return {samples:samples};
        }
        return {a:a,b:b};
      }).filter(Boolean);
      // Batch visibility writes and text measurements before placing any titles.
      entries = entries.filter(function (entry) {
        var node = entry.node;
        entry.text = d3.select(entry.element).select('.graph-node-title');
        var center = centers.get(node.id), s = center.scale;
        var show = center.x >= 0 && center.x <= width && center.y >= 0 && center.y <= height;
        var dotScale = center.r / (radius(node) * s);
        d3.select(entry.element).selectAll('circle:not(.graph-node-degree-circle)')
          .attr('transform', dotScale > 1 ? 'scale(' + dotScale + ')' : null);
        entry.text.style('display', show ? null : 'none');
        if (show) {
          // Convert screen pixels to SVG units so overview labels stay legible.
          var size = isNodeRoot(node) ? 15 : 13;
          var title = graphTitle(node.name, scale < .55 || !!node.captionSide, width < 600);
          if (isNodeRoot(node) && scale < .55) {
            title = graphTitle((node.name || '').split(/：| · /)[0], true, width < 600);
          }
          if (node.captionSide && width < 600) {
            var limit = node.captionSide === 'south' ? (width < 345 ? 4 : 5) : (width < 345 ? 5 : 7);
            var chars = Array.from(title);
            if (chars.length > limit) title = chars.slice(0,limit-1).join('').trimEnd() + '…';
          }
          if (entry.text.node().textContent !== title) entry.text.text(title);
          entry.text.style('font-size', size / s + 'px').style('stroke-width', 3.5 / s + 'px');
        }
        return show;
      });
      entries.forEach(function (entry) {
        var label = entry.text.node();
        entry.measured = label.getComputedTextLength ? label.getComputedTextLength() : shortName(entry.node.name).length*11;
      });
      entries.forEach(function (entry) {
          var node=entry.node, text=entry.text;
          var p=centers.get(node.id), s=p.scale;
          var w=entry.measured*s, h=isNodeRoot(node)?21:18, gap=5, r=p.r;
          var candidates=[
            {side:'south',x:p.x-w/2,y:p.y+r+gap},
            {side:'north',x:p.x-w/2,y:p.y-r-gap-h},
            {side:'east',x:p.x+r+gap,y:p.y-h/2},
            {side:'west',x:p.x-r-gap-w,y:p.y-h/2},
            {side:'south-east',x:p.x+r*.7+gap,y:p.y+r*.7+gap},
            {side:'south-west',x:p.x-r*.7-gap-w,y:p.y+r*.7+gap},
            {side:'north-east',x:p.x+r*.7+gap,y:p.y-r*.7-gap-h},
            {side:'north-west',x:p.x-r*.7-gap-w,y:p.y-r*.7-gap-h}
          ];
          if (priority(node) || scale < .55) {
            // A hub can be surrounded on all sides. Try offset captions as well.
            [-h, h].forEach(function (offset) {
              candidates.push({side:'left-offset',x:p.x-r-gap-w,y:p.y-h/2+offset},
                {side:'right-offset',x:p.x+r+gap,y:p.y-h/2+offset});
            });
          }
          // At a canvas edge slide vertical captions inward instead of dropping them.
          if (w < width - 12) {
            candidates.slice(0,2).forEach(function (box) {
              box.x=Math.max(6,Math.min(width-w-6,box.x));
            });
          }
          var best=null,bestCost=Infinity;
          candidates.forEach(function (box,index) {
            box.width=w;box.height=h;box.id=node.id;
            var cost=index*.4-(box.side===node._labelSide ? .25 : 0);
            if (dimension === '2d' && box.side === node.captionSide) cost-=500;
            if(box.x<4 || box.y<4 || box.x+w>width-4 || box.y+h>height-4)return;
            var ownDistance = Math.hypot(Math.max(box.x-p.x,0,p.x-box.x-w),Math.max(box.y-p.y,0,p.y-box.y-h));
            centers.forEach(function (center,id) {
              if(id===node.id)return;
              var dx=Math.max(box.x-center.x,0,center.x-box.x-w),dy=Math.max(box.y-center.y,0,center.y-box.y-h);
              var distance = Math.hypot(dx,dy);
              if (distance < center.r+3) cost+=10000;
              else if (distance < ownDistance+2) cost+=300;
            });
            nodeLabelBoxes.forEach(function (other) {
              if(box.x<other.x+other.width+5 && box.x+w+5>other.x && box.y<other.y+other.height+4 && box.y+h+4>other.y)cost=Infinity;
            });
            lines.forEach(function (line) {
              if (!line.samples) {
                if (intersectsLine(line.a, line.b, box)) cost+=90;
                return;
              }
              for (var i=0; i<line.samples.length; i++) {
                var point=line.samples[i];
                if (point.x>box.x && point.x<box.x+w && point.y>box.y && point.y<box.y+h) {
                  cost+=90;
                  break;
                }
              }
            });
            if(cost<bestCost){best=box;bestCost=cost;}
          });
          // Never stack titles. Less important labels reappear as space opens up.
          if (!best || (bestCost >= 10000 && priority(node) < 2)) {
            text.style('display', 'none');
            if (previousBoxes.has(node.id)) changed=true;
            return;
          }
          node._labelSide=best.side;
          var previous=previousBoxes.get(node.id);
          if(!previous || previous.side!==best.side || Math.abs(previous.x-best.x)>.5 || Math.abs(previous.y-best.y)>.5 || Math.abs(previous.width-best.width)>.5)changed=true;
          text.attr('text-anchor','middle').attr('dominant-baseline','hanging')
            .attr('x',(best.x+w/2-p.x)/s).attr('y',(best.y-p.y)/s);
          nodeLabelBoxes.push(best);
      });
      return changed;
    }
    function tick(preview) {
      rememberPositions();
      nodeSelection.attr('transform', function (node) {
        var p = project(node);
        return 'translate(' + p.x + ',' + p.y + ') scale(' + Math.max(.55, Math.min(1.55, p.scale)) + ')';
      }).style('opacity', function (node) {
        return dimension === '3d' ? Math.max(.5, Math.min(1, .8 + project(node).depth / 1100)) : null;
      });
      if (!preview) {
        svg.classed('is-scaling', false);
        placeLabels();
      }
      drawEdges(false, preview);
    }
    function getAdjacentMap() {
      var map = new Map();
      activeLinks.forEach(function (e) {
        var s = edgeSource(e), t = edgeTarget(e);
        if (!map.has(s)) map.set(s, new Set());
        if (!map.has(t)) map.set(t, new Set());
        map.get(s).add(t);
        map.get(t).add(s);
      });
      return map;
    }
    function edgeTier(edge) {
      var sNode = activeNodes.find(function (n) { return n.id === edgeSource(edge); }) || nodeById(edgeSource(edge));
      var tNode = activeNodes.find(function (n) { return n.id === edgeTarget(edge); }) || nodeById(edgeTarget(edge));
      if (!sNode || !tNode) return 'branch';
      var sDepth = sNode.depth != null ? sNode.depth : 0;
      var tDepth = tNode.depth != null ? tNode.depth : 0;
      var sRoot = !!sNode.isRoot || sDepth === 0;
      var tRoot = !!tNode.isRoot || tDepth === 0;
      if (sRoot || tRoot) {
        return 'trunk';
      }
      var sDeg = sNode.degree != null ? sNode.degree : 0;
      var tDeg = tNode.degree != null ? tNode.degree : 0;
      if (sDeg === 1 || tDeg === 1) {
        return 'leaf';
      }
      if (Math.abs(sDepth - tDepth) === 1) {
        return 'branch';
      }
      return 'cross';
    }
    function getEdgeMarker(edge, isHighlight, lineage) {
      if (isHighlight) return 'url(#network-arrow-selected)';
      if (lineage && lineage.upstreamEdges && lineage.upstreamEdges.has(edge.id)) return 'url(#network-arrow-upstream)';
      if (lineage && lineage.downstreamEdges && lineage.downstreamEdges.has(edge.id)) return 'url(#network-arrow-downstream)';
      var tier = edge.tier || edgeTier(edge);
      if (tier === 'trunk') return 'url(#network-arrow-trunk)';
      if (tier === 'cross') return 'url(#network-arrow-cross)';
      if (tier === 'branch') return 'url(#network-arrow-branch)';
      return 'url(#network-arrow)';
    }
    function applyEdgeFocus() {
      if (!edgeSelection) return;
      var activeEdgeId = selectedEdgeId || hoveredEdgeId;
      var activeNodeId = hoveredNodeId || (activeEdgeId ? '' : selectedNodeId);
      var focus = activeEdgeId || activeNodeId;
      var adjacent = getAdjacentMap();
      var lineageData = (layouts.lineage && activeNodeId) ? layouts.lineage(activeNodeId, activeLinks) : null;

      var nodeDistances = new Map();
      var activeEdge = null;
      if (activeEdgeId) {
        activeEdge = activeLinks.find(function (e) {
          return e.id === activeEdgeId || (e.edges && e.edges.some(function (sub) { return sub.id === activeEdgeId; }));
        }) || graph.links.find(function (e) { return e.id === activeEdgeId; });
        if (activeEdge) {
          var s = edgeSource(activeEdge), t = edgeTarget(activeEdge);
          nodeDistances.set(s, 0);
          nodeDistances.set(t, 0);
          var q = [s, t];
          while (q.length) {
            var curr = q.shift();
            var d = nodeDistances.get(curr);
            (adjacent.get(curr) || new Set()).forEach(function (nbr) {
              if (!nodeDistances.has(nbr)) {
                nodeDistances.set(nbr, d + 1);
                q.push(nbr);
              }
            });
          }
        }
      } else if (activeNodeId) {
        nodeDistances.set(activeNodeId, 0);
        var q = [activeNodeId];
        while (q.length) {
          var curr = q.shift();
          var d = nodeDistances.get(curr);
          (adjacent.get(curr) || new Set()).forEach(function (nbr) {
            if (!nodeDistances.has(nbr)) {
              nodeDistances.set(nbr, d + 1);
              q.push(nbr);
            }
          });
        }
      }

      function isEdgeFocused(edge) {
        if (!selectedEdgeId) return false;
        return edge.id === selectedEdgeId || (edge.edges && edge.edges.some(function (sub) { return sub.id === selectedEdgeId; }));
      }
      function isEdgeHovered(edge) {
        if (!hoveredEdgeId) return false;
        return edge.id === hoveredEdgeId || (edge.edges && edge.edges.some(function (sub) { return sub.id === hoveredEdgeId; }));
      }

      function getEdgeHop(edge) {
        if (activeEdgeId && (edge.id === activeEdgeId || (edge.edges && edge.edges.some(function (sub) { return sub.id === activeEdgeId; })))) return 0;
        var s = edgeSource(edge), t = edgeTarget(edge);
        var ds = nodeDistances.has(s) ? nodeDistances.get(s) : Infinity;
        var dt = nodeDistances.has(t) ? nodeDistances.get(t) : Infinity;
        if (!Number.isFinite(ds) || !Number.isFinite(dt)) return Infinity;
        return Math.max(ds, dt);
      }

      edgeSelection
        .classed('is-selected', isEdgeFocused)
        .classed('is-hovered', isEdgeHovered)
        .classed('is-upstream', function (edge) {
          if (!lineageData) return false;
          if (lineageData.upstreamEdges.has(edge.id)) return true;
          return !!(edge.edges && edge.edges.some(function (sub) { return lineageData.upstreamEdges.has(sub.id); }));
        })
        .classed('is-downstream', function (edge) {
          if (!lineageData) return false;
          if (lineageData.downstreamEdges.has(edge.id)) return true;
          return !!(edge.edges && edge.edges.some(function (sub) { return lineageData.downstreamEdges.has(sub.id); }));
        })
        .classed('is-incident', function (edge) {
          return !activeEdgeId && !!activeNodeId && (edgeSource(edge) === activeNodeId || edgeTarget(edge) === activeNodeId);
        })
        .classed('is-focus-l1', function (edge) {
          if (!focus) return false;
          var hop = getEdgeHop(edge);
          return hop <= 1 && hop <= focusDepth;
        })
        .classed('is-focus-l2', function (edge) {
          if (!focus) return false;
          var hop = getEdgeHop(edge);
          return hop === 2 && hop <= focusDepth;
        })
        .classed('is-focus-l3', function (edge) {
          if (!focus) return false;
          var hop = getEdgeHop(edge);
          return hop >= 3 && hop <= focusDepth;
        })
        .classed('is-flowing', function (edge) {
          // Animate only the individual relationship being inspected.
          return isEdgeFocused(edge) || isEdgeHovered(edge);
        })
        .classed('is-muted', function (edge) {
          if (!focus) return false;
          if (isEdgeFocused(edge) || isEdgeHovered(edge)) return false;
          var isLineageEdge = lineageData && (lineageData.upstreamEdges.has(edge.id) || lineageData.downstreamEdges.has(edge.id) ||
            (edge.edges && edge.edges.some(function (sub) { return lineageData.upstreamEdges.has(sub.id) || lineageData.downstreamEdges.has(sub.id); })));
          if (isLineageEdge) return false;
          var hop = getEdgeHop(edge);
          return hop > focusDepth || !Number.isFinite(hop);
        });
      // Coincident arrowheads at a busy hub obscure the node. Reveal them on
      // individual edge inspection while keeping the outer arrows visible.
      var hub = canvas.classList.contains('graph-spread-hub') &&
        activeNodes.find(function (node) { return node.captionSide === 'south'; });
      edgeSelection.select('.graph-network-edge-line')
        .attr('marker-end', function (edge) {
          if (!edgeMath.flow(edge).atEnd) return null;
          var isHighlight = isEdgeFocused(edge) || isEdgeHovered(edge);
          if (hub && !isHighlight && edgeTarget(edge) === hub.id) return null;
          return getEdgeMarker(edge, isHighlight, lineageData);
        })
        .attr('marker-start', function (edge) {
          if (!edgeMath.flow(edge).atStart) return null;
          var isHighlight = isEdgeFocused(edge) || isEdgeHovered(edge);
          if (hub && !isHighlight && edgeSource(edge) === hub.id) return null;
          return getEdgeMarker(edge, isHighlight, lineageData);
        });
      if (nodeSelection) {
        nodeSelection
          .classed('is-selected', function (node) { return node.id === selectedNodeId; })
          .classed('is-hovered', function (node) { return node.id === hoveredNodeId; })
          .classed('is-upstream-node', function (node) { return !!(lineageData && lineageData.upstreamNodes.has(node.id) && node.id !== activeNodeId); })
          .classed('is-downstream-node', function (node) { return !!(lineageData && lineageData.downstreamNodes.has(node.id) && node.id !== activeNodeId); })
          .classed('is-endpoint', function (node) {
            if (!activeEdgeId) return false;
            var edge = activeEdge || graph.links.find(function (e) { return e.id === activeEdgeId; });
            return edge && (edgeSource(edge) === node.id || edgeTarget(edge) === node.id);
          })
          .classed('is-focus-l1', function (node) {
            if (!focus) return false;
            var d = nodeDistances.get(node.id);
            return d === 1 && d <= focusDepth;
          })
          .classed('is-focus-l2', function (node) {
            if (!focus) return false;
            var d = nodeDistances.get(node.id);
            return d === 2 && d <= focusDepth;
          })
          .classed('is-focus-l3', function (node) {
            if (!focus) return false;
            var d = nodeDistances.get(node.id);
            return d >= 3 && d <= focusDepth;
          })
          .classed('is-context', function (node) {
            if (!focus) return false;
            if (node.id === activeNodeId) return false;
            if (lineageData && (lineageData.upstreamNodes.has(node.id) || lineageData.downstreamNodes.has(node.id))) return false;
            if (activeEdgeId) {
              var edge = activeEdge || graph.links.find(function (e) { return e.id === activeEdgeId; });
              if (edge && (edgeSource(edge) === node.id || edgeTarget(edge) === node.id)) return false;
            }
            var d = nodeDistances.get(node.id);
            return d == null || d > focusDepth;
          });
      }
    }
    function intersects(a, b, gap) {
      return a.x < b.x + b.width + gap && a.x + a.width + gap > b.x &&
        a.y < b.y + b.height + gap && a.y + a.height + gap > b.y;
    }
    function placeEdgeLabels(points, radii) {
      if (!edgeSelection) return;
      var width = canvas.clientWidth || 900, height = canvas.clientHeight || 700;
      var accepted = [], nodeBoxes = nodeLabelBoxes.slice();
      activeNodes.forEach(function (node) {
        var p = points.get(node.id), r = radii.get(node.id) || 8;
        if (p) nodeBoxes.push({x: p.x - r - 4, y: p.y - r - 4,
          width: 2 * r + 8, height: 2 * r + 8});
      });
      var svgBox = svg.node().getBoundingClientRect();
      nodeSelection.select('.graph-node-title').each(function () {
        if (getComputedStyle(this).display === 'none') return;
        var box = this.getBoundingClientRect();
        if (box.width && box.height) nodeBoxes.push({x: box.left - svgBox.left,
          y: box.top - svgBox.top, width: box.width, height: box.height});
      });
      var ranked = activeLinks.slice().sort(function (a, b) {
        function priority(edge) {
          if (edge.id === selectedEdgeId || (edge.edges && edge.edges.some(function (e) { return e.id === selectedEdgeId; }))) return 0;
          if (edge.id === hoveredEdgeId || (edge.edges && edge.edges.some(function (e) { return e.id === hoveredEdgeId; }))) return 1;
          var activeNode = hoveredNodeId || selectedNodeId;
          if (activeNode && (edgeSource(edge) === activeNode || edgeTarget(edge) === activeNode)) return 2;
          return 3;
        }
        return priority(a) - priority(b) || a.id.localeCompare(b.id);
      });
      var groups = new Map(), samples = new Map();
      edgeSelection.each(function (edge) { groups.set(edge.id, d3.select(this)); });
      var routes = Array.from(edgeRoutes), pending = [];
      ranked.forEach(function (edge) {
        var group = groups.get(edge.id);
        var label = group.select('.graph-network-edge-label');
        var badge = group.select('.graph-network-edge-badge');
        var element = label.node(), route = edgeRoutes.get(edge.id);
        if (!element || !route) {
          label.style('display', 'none');
          badge.style('display', 'none');
          return;
        }

        var isFocusedEdge = edge.id === selectedEdgeId || edge.id === hoveredEdgeId ||
          (edge.edges && edge.edges.some(function (e) { return e.id === selectedEdgeId || e.id === hoveredEdgeId; }));
        var activeNode = hoveredNodeId || selectedNodeId;
        var isConnectedToFocus = Boolean(activeNode && (edgeSource(edge) === activeNode || edgeTarget(edge) === activeNode));
        var isReciprocalDefault = (edge.count === 2 || (edge.badgeText && edge.badgeText.startsWith('⇄'))) &&
          (!edge.type || edge.type === '显式链接' || edge.type === 'related');
        var isCustomSemantic = (edge.count > 1 && !isReciprocalDefault) ||
          (edge.type && edge.type !== '显式链接' && edge.type !== 'related');

        // Auto edge label display: respect presentation.edgeLabelDisplay: auto, always, hover, none
        var labelPolicy = presentation.edgeLabelDisplay || 'auto';
        if (labelPolicy === 'none') {
          label.style('display', 'none');
          badge.style('display', 'none');
          return;
        }
        if (labelPolicy === 'hover' && !isFocusedEdge && !isConnectedToFocus) {
          label.style('display', 'none');
          badge.style('display', 'none');
          return;
        }
        if (labelPolicy === 'auto' && !isFocusedEdge && !isCustomSemantic &&
            (!isConnectedToFocus || canvas.classList.contains('graph-spread-hub'))) {
          label.style('display', 'none');
          badge.style('display', 'none');
          return;
        }

        label.style('display', null);
        pending.push({edge:edge, label:label, badge:badge, route:route, element:element});
      });
      pending.forEach(function (item) {
        var element = item.element, edge = item.edge;
        var textContent = element.textContent || edge.badgeText || edge.label || edge.type || '';
        item.width = element.getComputedTextLength ? element.getComputedTextLength() : textContent.length * 10;
      });
      pending.forEach(function (item) {
        var edge = item.edge, label = item.label, badge = item.badge, route = item.route;
        var boxWidth = Math.max(26, item.width + 14);
        var boxHeight = 20;
        var chosen = edgeMath.labelCandidates(route).find(function (candidate) {
          var box = {x: candidate.x - boxWidth / 2, y: candidate.y - boxHeight / 2,
            width: boxWidth, height: boxHeight};
          if (box.x < 3 || box.y < 3 || box.x + box.width > width - 3 || box.y + box.height > height - 3) return false;
          if (nodeBoxes.some(function (other) { return intersects(box, other, 3); })) return false;
          if (accepted.some(function (other) { return intersects(box, other, 5); })) return false;
          return !routes.some(function (entry) {
            if (entry[0] === edge.id) return false;
            var points = samples.get(entry[0]);
            if (!points) {
              points = [];
              for (var t = .08; t < .94; t += .06) points.push(edgeMath.point(entry[1], t));
              samples.set(entry[0], points);
            }
            for (var i = 0; i < points.length; i++) {
              var p = points[i];
              if (p.x >= box.x - 3 && p.x <= box.x + box.width + 3 &&
                  p.y >= box.y - 3 && p.y <= box.y + box.height + 3) return true;
            }
            return false;
          });
        });
        if (chosen) {
          label.attr('x', chosen.x).attr('y', chosen.y).style('display', null);
          badge.attr('x', chosen.x - boxWidth / 2)
            .attr('y', chosen.y - boxHeight / 2)
            .attr('width', boxWidth)
            .attr('height', boxHeight)
            .style('display', null);
          accepted.push({x: chosen.x - boxWidth / 2, y: chosen.y - boxHeight / 2,
            width: boxWidth, height: boxHeight});
        } else {
          label.style('display', 'none');
          badge.style('display', 'none');
        }
      });
    }
    function drawEdges(labelsOnly, preview) {
      if (!edgeSelection || !nodeSelection) return;
      var transform = d3.zoomTransform(svg.node()), points = new Map(), radii = new Map();
      activeNodes.forEach(function (node) {
        var projection = project(node);
        var scale = dimension === '2d' ? transform.k : Math.max(.55, Math.min(1.55, projection.scale));
        points.set(node.id, dimension === '2d' ? {x: transform.applyX(projection.x),
          y: transform.applyY(projection.y)} : projection);
        radii.set(node.id, screenRadius(node, scale));
      });
      if (labelsOnly) { placeEdgeLabels(points, radii); return; }
      clearTimeout(settleTimer);
      if (!preview) {
        settleTimer = null;
        svg.classed('is-moving is-scaling', false);
      }
      routedTransform = transform;
      edgeLayer.attr('transform', null);
      if (preview) {
        // Keep endpoints attached during layout, drag and orbit. Preserve the
        // last lane choice until the final collision-aware routing pass.
        edgeSelection.each(function (edge) {
          var a = edgeSource(edge), b = edgeTarget(edge), last = edgeRoutes.get(edge.id);
          var route = edgeMath.geometry(edge, points.get(a), points.get(b), radii.get(a),
            radii.get(b), last ? last.lane : 0, layoutMode, presentation.routingMode);
          d3.select(this).selectAll('path').attr('d', route.path);
        });
        edgeSelection.selectAll('text,rect').style('display', 'none');
        settleEdges();
        return;
      }
      edgeRoutes = edgeMath.routes(activeNodes, activeLinks, points, radii, edgeRoutes, layoutMode, presentation.routingMode, nodeLabelBoxes);
      // Refine annotations against the actual curves, then route once more only
      // when a title moved. Chord-only placement misses bowed reciprocal paths.
      if(placeLabels(true)) edgeRoutes=edgeMath.routes(activeNodes,activeLinks,points,radii,edgeRoutes,layoutMode,presentation.routingMode,nodeLabelBoxes);
      edgeSelection.selectAll('path').attr('d', function (edge) {
        var route = edgeRoutes.get(edge.id); return route ? route.path : null;
      });
      placeEdgeLabels(points, radii);
    }
    function render(initialPositions, targets) {
      if (simulation) simulation.stop();
      svg.interrupt();
      if (view === 'topics') { renderTopics(); return; }
      var w = canvas.clientWidth || 900, h = canvas.clientHeight || 700;
      var visible = visibleNodes();
      var starting = targets || layouts.positions(visible, graph.links, layoutMode, w, h, layoutOptions);
      activeNodes = visible.map(function (node) {
        var position = (initialPositions && initialPositions.get(node.id)) ||
          positions.get(node.id) || starting.get(node.id) || {x: w / 2, y: h / 2, z: 0};
        return Object.assign({}, node, starting.get(node.id), position);
      });
      canvas.classList.toggle('graph-spread-hub', dimension === '2d' && activeNodes.some(function (n) { return n.captionSide; }));
      if (activeNodes.length) {
        camera.centerX = (Math.min.apply(null, activeNodes.map(function (node) { return node.x; })) +
          Math.max.apply(null, activeNodes.map(function (node) { return node.x; }))) / 2;
        camera.centerY = (Math.min.apply(null, activeNodes.map(function (node) { return node.y; })) +
          Math.max.apply(null, activeNodes.map(function (node) { return node.y; }))) / 2;
        camera.centerZ = (Math.min.apply(null, activeNodes.map(function (node) { return node.z || 0; })) +
          Math.max.apply(null, activeNodes.map(function (node) { return node.z || 0; }))) / 2;
      }
      var ids = new Set(activeNodes.map(function (node) { return node.id; }));
      var filteredRawLinks = graph.links.filter(function (edge) {
        if (!ids.has(edgeSource(edge)) || !ids.has(edgeTarget(edge))) return false;
        if (relation !== '*' && relation !== edge.type) return false;
        var tier = edgeTier(edge);
        if (presentation.showTrunk === false && tier === 'trunk') return false;
        if (presentation.showBranch === false && tier === 'branch') return false;
        if (presentation.showCross === false && tier === 'cross') return false;
        return true;
      });
      activeLinks = edgeMath.consolidate ? edgeMath.consolidate(filteredRawLinks) : filteredRawLinks.map(function (edge) { return Object.assign({}, edge); });
      svg.attr('viewBox', '0 0 ' + w + ' ' + h)
        .attr('preserveAspectRatio', 'none');
      bgCatcher.attr('width', w).attr('height', h);
      edgeSelection = edgeLayer.selectAll('g.graph-network-edge').data(activeLinks, function (edge) { return edge.id; })
        .join(function (enter) {
          var item = enter.append('g').attr('class', 'graph-network-edge').attr('role', 'button').attr('tabindex', 0);
          item.append('path').attr('class', 'graph-network-edge-casing');
          item.append('path').attr('class', 'graph-network-edge-line');
          item.append('path').attr('class', 'graph-network-edge-particle');
          item.append('path').attr('class', 'graph-network-edge-hit');
          item.append('rect').attr('class', 'graph-network-edge-badge')
            .attr('rx', 6).attr('ry', 6);
          item.append('text').attr('class', 'graph-network-edge-label');
          return item;
        });
      function isEdgeActive(edge) {
        if (!selectedEdgeId && !hoveredEdgeId) return false;
        return edge.id === selectedEdgeId || edge.id === hoveredEdgeId ||
          (edge.edges && edge.edges.some(function (sub) { return sub.id === selectedEdgeId || sub.id === hoveredEdgeId; }));
      }
      var hub = activeNodes.find(function (node) { return node.captionSide === 'south'; });
      edgeSelection
        .classed('is-spoke', function (edge) {
          return !!hub && (edgeSource(edge) === hub.id || edgeTarget(edge) === hub.id);
        })
        .classed('is-trunk', function (edge) { return (edge.tier = edgeTier(edge)) === 'trunk'; })
        .classed('is-branch', function (edge) { return (edge.tier = edgeTier(edge)) === 'branch'; })
        .classed('is-leaf', function (edge) { return (edge.tier = edgeTier(edge)) === 'leaf'; })
        .classed('is-cross', function (edge) { return (edge.tier = edgeTier(edge)) === 'cross'; })
        .classed('is-bidirectional', function (edge) { return edge.direction === 'both' || edge.isBidirectional; })
        .classed('is-multi-edge', function (edge) { return edge.count > 1; });
      edgeSelection.select('.graph-network-edge-line')
        .style('--graph-edge-width', function (edge) {
          var tier = edge.tier || edgeTier(edge);
          var base = tier === 'trunk' ? 2.0 : tier === 'branch' ? 1.4 : tier === 'leaf' ? 1.0 : 1.2;
          var w = edge.totalWeight || edge.weight || 1;
          var weightMod = .25 * (Math.sqrt(Math.max(.2, w)) - 1);
          var countMod = edge.count > 1 ? Math.min(1.2, (edge.count - 1) * 0.35) : 0;
          return Math.max(0.9, Math.min(3.2, base + weightMod + countMod)) + 'px';
        })
        .attr('stroke-dasharray', function (edge) {
          if (edge.style === 'dashed') return '6 4';
          if (edge.style === 'dotted') return '2 5';
          return null;
        })
        .attr('marker-end', function (edge) {
          if (!edgeMath.flow(edge).atEnd) return null;
          var isHighlight = isEdgeActive(edge);
          return getEdgeMarker(edge, isHighlight, null);
        })
        .attr('marker-start', function (edge) {
          if (!edgeMath.flow(edge).atStart) return null;
          var isHighlight = isEdgeActive(edge);
          return getEdgeMarker(edge, isHighlight, null);
        });
      edgeSelection.select('.graph-network-edge-label').text(function (edge) {
        return edge.badgeText || edge.label || edge.type;
      });
      edgeSelection.attr('aria-label', function (edge) {
        var sName = (nodeById(edgeSource(edge)) || {}).name || edgeSource(edge);
        var tName = (nodeById(edgeTarget(edge)) || {}).name || edgeTarget(edge);
        if (edge.count > 1) {
          return sName + ' 与 ' + tName + '：共用1条线（共 ' + edge.count + ' 条关联）';
        }
        var flow = edgeMath.flow(edge);
        return (nodeById(flow.from) || {}).name + (edge.direction === 'both' ? ' 与 ' : ' 到 ') +
          (nodeById(flow.to) || {}).name + (edge.direction === 'both' ? ' 双向，' : '，') + (edge.label || edge.type);
      })
        .on('click', function (event, edge) { event.stopPropagation(); showEdge(edge); })
        .on('mouseenter focus', function (event, edge) {
          if (event.type === 'mouseenter' && settleTimer != null) return;
          hoveredEdgeId = edge.id;
          applyEdgeFocus();
          refreshFocusLabels();
          var tt = document.getElementById('graph-tooltip');
          if (!tt) return;
          var tTitle = document.getElementById('tt-title');
          var tMeta = document.getElementById('tt-meta');
          var sNode = nodeById(edgeSource(edge)) || { name: edgeSource(edge) };
          var tNode = nodeById(edgeTarget(edge)) || { name: edgeTarget(edge) };
          var arrowSymbol = edge.direction === 'both' ? ' ⇄ ' : edge.direction === 'reverse' ? ' ⬅ ' : ' ➔ ';
          if (tTitle) tTitle.textContent = sNode.name + arrowSymbol + tNode.name;
          if (tMeta) {
            if (edge.count > 1) {
              var tierNames = { trunk: '主干', branch: '分支', leaf: '末梢', cross: '跨支' };
              var listHtml = '<div class="graph-tooltip-reactor-badge">多重关联 · 共 ' + edge.count + ' 条关系 · 权重 ' + (edge.totalWeight || edge.weight) + '</div>';
              listHtml += '<div class="graph-tooltip-edge-list">';
              (edge.edges || []).forEach(function (sub) {
                var sf = edgeMath.flow(sub);
                var dirSym = sub.direction === 'both' ? '⇄' : (sf.from === edgeSource(edge) ? '➔' : '⬅');
                var tName = tierNames[sub.tier || edgeTier(sub)] || (sub.tier || edgeTier(sub) || '常规');
                listHtml += '<div class="graph-tooltip-edge-item">' +
                  '<span class="sub-edge-dir">' + dirSym + '</span> ' +
                  '<span class="sub-edge-name">' + (sub.label || sub.type || '关联') + '</span> ' +
                  '<span class="sub-edge-meta">权重 ' + (sub.weight != null ? sub.weight : 1) + ' · ' + tName + '</span>' +
                  '</div>';
              });
              listHtml += '</div>';
              tMeta.innerHTML = listHtml;
            } else {
              var tierNames = { trunk: '【主干衍生 (L0-L1)】', branch: '【次级分支】', leaf: '【叶缘末梢】', cross: '【跨支横向网状】' };
              var tierName = tierNames[edge.tier || edgeTier(edge)] || (edge.tier || edgeTier(edge));
              var weightStr = edge.weight != null ? ' (权重: ' + edge.weight + ')' : '';
              tMeta.textContent = (edge.label || edge.type || '关联') + weightStr + ' · ' + tierName;
            }
          }
          var pos = (event && event.clientX != null) ? event : { clientX: 200, clientY: 200 };
          tt.style.left = Math.min(window.innerWidth - 300, Math.max(10, pos.clientX + 14)) + 'px';
          tt.style.top = Math.min(window.innerHeight - 100, Math.max(10, pos.clientY + 14)) + 'px';
          tt.classList.add('is-visible');
        })
        .on('mousemove', function (event) {
          var tt = document.getElementById('graph-tooltip');
          if (!tt || !tt.classList.contains('is-visible')) return;
          tt.style.left = Math.min(window.innerWidth - 300, Math.max(10, event.clientX + 14)) + 'px';
          tt.style.top = Math.min(window.innerHeight - 100, Math.max(10, event.clientY + 14)) + 'px';
        })
        .on('mouseleave blur', function () {
          hoveredEdgeId = '';
          applyEdgeFocus();
          refreshFocusLabels();
          var tt = document.getElementById('graph-tooltip');
          if (tt) tt.classList.remove('is-visible');
        })
        .on('keydown', function (event, edge) { if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault(); showEdge(edge);
        }});
      nodeSelection = nodeLayer.selectAll('g.graph-network-node').data(activeNodes, function (node) { return node.id; })
        .join(function (enter) {
          var item = enter.append('g').attr('class', 'graph-network-node').attr('role', 'button').attr('tabindex', 0);
          item.append('circle').attr('class', 'graph-node-hit-target').attr('r', 32);
          item.append('circle').attr('class', 'graph-node-root-halo');
          item.append('circle').attr('class', 'graph-node-root-ring');
          item.append('circle').attr('class', 'graph-node-halo');
          item.append('circle').attr('class', 'graph-node-dot');
          item.append('circle').attr('class', 'graph-node-sheen');
          item.append('circle').attr('class', 'graph-node-core');
          var tierBadge = item.append('g').attr('class', 'graph-node-tier-badge');
          tierBadge.append('rect').attr('class', 'graph-node-tier-pill');
          tierBadge.append('text').attr('class', 'graph-node-tier-text');
          var degreeBadge = item.append('g').attr('class', 'graph-node-degree-badge');
          degreeBadge.append('circle').attr('class', 'graph-node-degree-circle');
          degreeBadge.append('text').attr('class', 'graph-node-degree-text');
          item.append('text').attr('class', 'graph-node-title')
            .attr('text-anchor', 'middle')
            .attr('dominant-baseline', 'hanging');
          item.append('title');
          return item;
        });
      nodeSelection
        .classed('is-root-node', isNodeRoot)
        .classed('is-branch-node', function (node) { return !isNodeRoot(node) && node.depth === 1; })
        .classed('is-leaf-node', function (node) { return !isNodeRoot(node) && (node.depth == null || node.depth > 1) && (node.degree || 0) > 0; })
        .classed('is-isolated-node', function (node) { return !isNodeRoot(node) && (node.degree || 0) === 0; });
      nodeSelection.select('.graph-node-root-halo')
        .attr('r', function (node) { return isNodeRoot(node) ? radius(node) + 11 : 0; })
        .style('display', function (node) { return isNodeRoot(node) ? null : 'none'; });
      nodeSelection.select('.graph-node-root-ring')
        .attr('r', function (node) { return isNodeRoot(node) ? radius(node) + 5.5 : 0; })
        .style('display', function (node) { return isNodeRoot(node) ? null : 'none'; });
      nodeSelection.select('.graph-node-halo').attr('r', function (node) { return radius(node) + 5.5; });
      nodeSelection.select('.graph-node-dot').attr('r', radius)
        .style('--graph-node-color', color);
      nodeSelection.select('.graph-node-sheen')
        .attr('r', function (node) { return isNodeRoot(node) ? Math.max(0, radius(node) - 1.5) : 0; })
        .attr('fill', 'url(#network-radial-root)')
        .style('display', function (node) { return isNodeRoot(node) ? null : 'none'; })
        .attr('pointer-events', 'none');
      nodeSelection.select('.graph-node-core').attr('r', function (node) {
        if ((node.degree || 0) === 0 && !isNodeRoot(node)) return 0;
        return isNodeRoot(node) ? 3.6 : 2.2;
      });
      nodeSelection.select('.graph-node-tier-badge')
        .attr('transform', function (node) {
          var r = radius(node);
          return 'translate(' + (-r * 0.76 - 15) + ', ' + (-r * 0.76 - 10) + ')';
        })
        .style('display', function (node) {
          if (presentation.showTierBadges === false) return 'none';
          return (isNodeRoot(node) || node.depth === 1 || (node.depth === 2 && (node.degree || 0) > 1)) ? null : 'none';
        });
      nodeSelection.select('.graph-node-tier-pill')
        .attr('width', 22).attr('height', 13).attr('rx', 3.5).attr('ry', 3.5);
      nodeSelection.select('.graph-node-tier-text')
        .attr('x', 11).attr('y', 7.5)
        .text(function (node) {
          if (isNodeRoot(node)) return 'L0';
          if (node.depth === 1) return 'L1';
          if (node.depth === 2) return 'L2';
          return 'L' + (node.depth || 1);
        });
      nodeSelection.select('.graph-node-degree-badge')
        .attr('transform', function (node) {
          var r = radius(node);
          var deg = node.degree || 0;
          var xOff = deg >= 100 ? 3.5 : (deg >= 10 ? 2 : 0);
          return 'translate(' + (r * 0.72 + xOff) + ', ' + (-r * 0.72 - (deg >= 10 ? 1 : 0)) + ')';
        })
        .style('display', function (node) {
          return (presentation.showDegreeBadges === true && node.degree != null && node.degree >= 2) ? null : 'none';
        });
      nodeSelection.select('.graph-node-degree-circle')
        .attr('r', function (node) {
          var deg = node.degree || 0;
          return deg >= 100 ? 10.5 : (deg >= 10 ? 8.2 : 6.5);
        });
      nodeSelection.select('.graph-node-degree-text')
        .attr('x', 0).attr('y', 0.5)
        .attr('text-anchor', 'middle')
        .attr('dominant-baseline', 'central')
        .text(function (node) { return node.degree || ''; });
      nodeSelection.select('.graph-node-title')
        .attr('text-anchor', 'middle')
        .attr('dominant-baseline', 'hanging')
        .attr('x', 0)
        .attr('y', function (node) { return radius(node) + (isNodeRoot(node) ? 12 : 10); })
        .text(function (node) { return shortName(node.name); });
      nodeSelection.select('title').text(function (node) { return node.name; });
      nodeSelection.attr('aria-label', function (node) { return node.name + '，' + node.degree + ' 条关系'; })
        .classed('is-selected', function (node) { return node.id === selectedNodeId; })
        .classed('is-context', function (node) {
          return !!selectedNodeId && node.id !== selectedNodeId && !graph.links.some(function (edge) {
            return (edgeSource(edge) === selectedNodeId && edgeTarget(edge) === node.id) ||
              (edgeTarget(edge) === selectedNodeId && edgeSource(edge) === node.id);
          });
        })
        .on('click', function (event, node) { event.stopPropagation(); showNode(node); })
        .on('dblclick', function (event, node) { event.stopPropagation(); location.href = node.url; })
        .on('keydown', function (event, node) {
          if (event.key === 'Enter') location.href = node.url;
          if (event.key === ' ') {event.preventDefault(); showNode(node);}
        })
        .on('mouseenter focus', function (event, node) {
          if (node.id === selectedNodeId || (event.type === 'mouseenter' && settleTimer != null)) return;
          hoveredNodeId = node.id;
          applyEdgeFocus();
          refreshFocusLabels();
          var tt = document.getElementById('graph-tooltip');
          if (!tt) return;
          var tTitle = document.getElementById('tt-title');
          var tMeta = document.getElementById('tt-meta');
          var tierLabel = isNodeRoot(node)
            ? '【L0 根节点/核心枢纽】'
            : ((node.degree || 0) === 0
              ? '【待连接/外围节点】'
              : (node.depth === 1 ? '【L1 一级分支节点】' : '【L2+ 次级子节点】'));
          if (tTitle) tTitle.textContent = tierLabel + ' ' + node.name;
          if (tMeta) tMeta.textContent = (node.group || '未分类') + ' · ' + (node.degree || 0) + ' 条关系' +
            (node.tags && node.tags.length ? ' · #' + node.tags.join(' #') : '');
          positionNodeTooltip(tt, event, this);
          tt.classList.add('is-visible');
        })
        .on('mousemove', function (event) {
          var tt = document.getElementById('graph-tooltip');
          if (!tt || !tt.classList.contains('is-visible')) return;
          positionNodeTooltip(tt, event, this);
        })
        .on('mouseleave blur', function () {
          hoveredNodeId = '';
          applyEdgeFocus();
          refreshFocusLabels();
          var tt = document.getElementById('graph-tooltip');
          if (tt) tt.classList.remove('is-visible');
        });
      nodeSelection.call(d3.drag().clickDistance(4)
        .on('start', function (event, node) {
          svg.interrupt();
          if (layoutTimer) { layoutTimer.stop(); layoutTimer = null; }
          node._dragBefore = {fx: node.fx, fy: node.fy}; node._dragMoved = false;
          if (simulation && !frozen && !event.active) simulation.alphaTarget(.18).restart();
          node.fx = node.x; node.fy = node.y;
        })
        .on('drag', function (event, node) {
          node._dragMoved = true;
          if (dimension === '3d') {
            node.x += event.dx / Math.max(.3, camera.zoom);
            node.y += event.dy / Math.max(.3, camera.zoom);
            node.fx = node.x; node.fy = node.y;
          } else { node.fx = event.x; node.fy = event.y; }
          if (!simulation || frozen) { node.x = node.fx; node.y = node.fy; tick(true); }
        })
        .on('end', function (event, node) {
          if (!node._dragMoved) {node.fx = node._dragBefore.fx; node.fy = node._dragBefore.fy;}
          delete node._dragBefore; delete node._dragMoved;
          if (simulation && !event.active) simulation.alphaTarget(0);
          rememberPositions();
        }));
      if (layoutMode === 'force') {
        simulation = d3.forceSimulation(activeNodes).stop()
        .force('link', d3.forceLink(activeLinks).id(function (node) { return node.id; })
          .distance(function (edge) {
            var isTrunk = edge.tier === 'trunk' || edge.weight >= 2;
            var isLeaf = edge.tier === 'leaf' || ((nodeById(edgeSource(edge)) || {}).degree === 1) || ((nodeById(edgeTarget(edge)) || {}).degree === 1);
            var base = (isTrunk ? 180 : isLeaf ? 155 : 165) * layoutOptions.spacing;
            return Math.max(95, base / Math.sqrt(Math.max(.2, edge.weight || 1)));
          })
          .strength(.50))
        .force('charge', d3.forceManyBody().strength(-360 * layoutOptions.spacing).distanceMax(560))
        .force('collide', d3.forceCollide().radius(function (node) { return radius(node) + 56; }).iterations(5))
        .force('x', d3.forceX(function (d) { return (d.cx != null) ? d.cx : (w / 2); }).strength(.032))
        .force('y', d3.forceY(function (d) { return (d.cy != null) ? d.cy : (h / 2); }).strength(.032))
        .alphaDecay(.030).on('tick', function () { tick(true); }).on('end', function () {
          if (autoFitPending) { autoFitPending = false; fit(); }
        });
        if (!frozen) { simulation.tick(200); simulation.alpha(.06).restart(); }
      }
      else {
        simulation = null;
        var byId = new Map(activeNodes.map(function (node) { return [node.id, node]; }));
        activeLinks.forEach(function (edge) {
          edge.source = byId.get(edgeSource(edge));
          edge.target = byId.get(edgeTarget(edge));
        });
      }
      // Fit the initial camera before measuring labels and routing screen-space edges.
      if (!routedTransform && dimension === '2d') fit(true);
      applyEdgeFocus(); tick(!!targets); updateExploreButtons();
      if (emptyNotice) {
        emptyNotice.hidden = !(activeNodes.length === 0 && view !== 'triage');
      }
      var currentTopic = topics.find(function (t) { return t.id === topicId; });
      announce(view === 'triage'
        ? '待连接笔记 ' + graph.nodes.filter(function (node) { return node.degree === 0; }).length + ' 篇'
        : (currentTopic ? currentTopic.label+' · ' : '显示 ') + activeNodes.length + ' 篇笔记、' + activeLinks.length + ' 条关系');
    }

    function updateControls() {
      document.getElementById('stat-nodes').textContent = graph.nodes.length;
      document.getElementById('stat-links').textContent = graph.links.length;
      document.getElementById('stat-cats').textContent = new Set(graph.nodes.map(function (node) { return node.group; })).size;
      document.getElementById('graph-heading-count').textContent = '/ ' + graph.nodes.length;
      document.getElementById('graph-relation-count').textContent = graph.nodes.filter(function (node) { return node.degree > 0; }).length;
      document.getElementById('graph-triage-count').textContent = graph.nodes.filter(function (node) { return node.degree === 0; }).length;

      var categories = Array.from(new Set(graph.nodes.map(function (node) { return node.group; }).filter(Boolean))).sort();
      if (category !== '*' && !categories.includes(category)) category = '*';
      categoryFilters.textContent = '';
      [['*', '全部']].concat(categories.map(function (name) { return [name, name]; })).forEach(function (entry) {
        var button = document.createElement('button');
        button.type = 'button'; button.textContent = entry[1];
        button.setAttribute('aria-pressed', category === entry[0] ? 'true' : 'false');
        button.addEventListener('click', function () {
          category = entry[0];
          var parentDetails = button.closest('details');
          if (parentDetails) parentDetails.open = false;
          updateControls(); render(); fit(); writeUrl(true);
        });
        categoryFilters.appendChild(button);
      });
      document.getElementById('graph-filter-label').textContent = category === '*' ? '全部主题' : category;
      var timeFilters = document.getElementById('graph-time-filters');
      if (timeFilters) {
        timeFilters.textContent = '';
        var timeOptions = [
          ['all', '全部'],
          ['7', '近 7 天'],
          ['30', '近 30 天'],
          ['90', '近 90 天'],
          ['180', '近半年'],
          ['365', '近 1 年']
        ];
        timeOptions.forEach(function (entry) {
          var button = document.createElement('button');
          button.type = 'button';
          button.textContent = entry[1];
          button.setAttribute('aria-pressed', timeRange === entry[0] ? 'true' : 'false');
          button.addEventListener('click', function () {
            if (entry[0] !== 'all' && timeRange === entry[0]) {
              timeRange = 'all';
            } else {
              timeRange = entry[0];
            }
            var parentDetails = button.closest('details');
            if (parentDetails) parentDetails.open = false;
            updateControls();
            render();
            fit();
            writeUrl(true);
          });
          timeFilters.appendChild(button);
        });
        var activeTime = timeOptions.find(function (opt) { return opt[0] === timeRange; });
        var timeLabelEl = document.getElementById('graph-time-label');
        if (timeLabelEl) timeLabelEl.textContent = activeTime ? activeTime[1] : '全部';
      }
      var types = Array.from(new Set(graph.links.map(function (edge) { return edge.type; }))).sort();
      relationFilter.textContent = '';
      [['*', '全部关系']].concat(types.map(function (name) { return [name, name]; })).forEach(function (entry) {
        var option = document.createElement('option'); option.value = entry[0]; option.textContent = entry[1];
        relationFilter.appendChild(option);
      });
      if (relation !== '*' && !types.includes(relation)) relation = '*';
      relationFilter.value = relation;
      var legend = document.getElementById('graph-relation-legend');
      if (legend) {
        legend.textContent = '';
        types.forEach(function (type) {var item = document.createElement('li'); item.textContent = type; legend.appendChild(item);});
      }
      var categoryLegend = document.getElementById('graph-legend');
      if (categoryLegend) {
        categoryLegend.textContent = '';
        categories.forEach(function (cat) {
          var item = document.createElement('li');
          var dot = document.createElement('i');
          dot.style.background = window.orgMuseumCategoryColor ? window.orgMuseumCategoryColor(cat) : 'var(--museum-node-fill)';
          item.appendChild(dot);
          item.appendChild(document.createTextNode(cat));
          categoryLegend.appendChild(item);
        });
      }
      triageList.textContent = '';
      var isolatedList = graph.nodes.filter(function (node) { return node.degree === 0; });
      if (!isolatedList.length) {
        var emptyMsg = document.createElement('p');
        emptyMsg.className = 'graph-isolated-empty';
        emptyMsg.textContent = '所有笔记均已建立知识连线，暂无待连接笔记。';
        triageList.appendChild(emptyMsg);
      } else {
        isolatedList.forEach(function (node) {
          var card = document.createElement('article');
          card.className = 'graph-isolated-card';
          var head = document.createElement('div');
          head.className = 'graph-isolated-card-head';
          var titleBtn = document.createElement('button');
          titleBtn.type = 'button';
          titleBtn.className = 'graph-isolated-card-title';
          titleBtn.textContent = node.name;
          titleBtn.addEventListener('click', function () { showIsolated = true; setView('relations'); showNode(node); });
          head.appendChild(titleBtn);
          if (node.group) {
            var tag = document.createElement('span');
            tag.className = 'graph-isolated-card-badge';
            tag.textContent = node.group;
            head.appendChild(tag);
          }
          card.appendChild(head);
          var desc = document.createElement('p');
          desc.className = 'graph-isolated-card-desc';
          desc.textContent = node.description || '未建立直接关系的孤立笔记。建议审阅内容并建立双向知识连线。';
          card.appendChild(desc);
          var actions = document.createElement('div');
          actions.className = 'graph-isolated-card-actions';
          var locateBtn = document.createElement('button');
          locateBtn.type = 'button';
          locateBtn.className = 'graph-isolated-btn-locate';
          locateBtn.textContent = '在图谱中定位';
          locateBtn.addEventListener('click', function () { showIsolated = true; setView('relations'); showNode(node); });
          actions.appendChild(locateBtn);
          if (node.url) {
            var openLink = document.createElement('a');
            openLink.className = 'graph-isolated-btn-open';
            openLink.href = node.url;
            openLink.textContent = '打开笔记 →';
            actions.appendChild(openLink);
          }
          card.appendChild(actions);
          triageList.appendChild(card);
        });
      }
      document.getElementById('graph-isolated-count').textContent = isolatedList.length;
      document.getElementById('graph-zero-notice').hidden = graph.links.length !== 0;
    }
    // Preview a small connected sample. Opening it uses the full component.
    function drawTopic(chart, topic, active) {
      var ctx = chart.getContext('2d'), style = getComputedStyle(chart);
      var ink = style.getPropertyValue('--topic-node');
      var n = topic.neighbours.length;
      ctx.setTransform(2,0,0,2,200,140);
      ctx.clearRect(-100,-70,200,140);
      var cx = n === 1 ? -54 : 0;
      var points = [{x:cx,y:0}];
      var start = n === 2 ? -.55 : -.45 + (topic.ids.size % 5) * .16;
      topic.branches.forEach(function (parent,i) {
        var from = points[parent];
        var angle = start + i*2*Math.PI/n + .12*Math.sin(i*3.7);
        var x = n === 1 ? 54 : 84*Math.cos(angle), y = n === 1 ? 0 : 58*Math.sin(angle);
        if (parent) {
          // Put the next real branch in the nearest free part of the perimeter.
          var best = Infinity;
          for (var slot=0; slot<24; slot++) {
            var a = slot*Math.PI/12, tx = 86*Math.cos(a), ty = 60*Math.sin(a);
            var clearance = Math.min.apply(null,points.map(function (p) { return Math.hypot(tx-p.x,ty-p.y); }));
            var score = Math.hypot(tx-from.x,ty-from.y) + Math.max(0,50-clearance)*4;
            if (score<best) { best=score; x=tx; y=ty; }
          }
        }
        points.push({x:x,y:y});
        ctx.beginPath();
        ctx.moveTo(from.x,from.y);
        var bend = i % 2 ? -.16 : .18;
        ctx.quadraticCurveTo((from.x+x)/2-(y-from.y)*bend, (from.y+y)/2+(x-from.x)*bend, x,y);
        ctx.strokeStyle = style.getPropertyValue(active && i%3 !== 0 ?
          (i%2 ? '--graph-upstream' : '--graph-downstream') : '--topic-line');
        ctx.lineWidth = active ? 1.6 : 1.25;
        ctx.stroke();
      });
      points.slice(1).forEach(function (point) {
        ctx.beginPath();
        ctx.arc(point.x,point.y,6,0,2*Math.PI);
        ctx.fillStyle = ink;
        ctx.fill();
      });
      ctx.beginPath();
      ctx.arc(cx,0,active ? 9 : 7,0,2*Math.PI);
      ctx.fillStyle = active ? style.getPropertyValue('--museum-accent') : ink;
      ctx.fill();
    }

    function renderTopics() {
      var pages = Math.ceil(topics.length/perPage);
      topicPage = Math.max(1, Math.min(pages, Math.floor(topicPage)));
      var start = (topicPage-1)*perPage;
      var list = document.createElement('div');
      list.className = 'graph-topic-list';
      overview.replaceChildren(list);
      topics.slice(start,start+perPage).forEach(function (topic) {
        var button = document.createElement('button');
        button.type = 'button';
        button.className = 'graph-topic';
        var chart = document.createElement('canvas');
        chart.width = 400; chart.height = 280;
        chart.setAttribute('aria-hidden','true');
        var title = document.createElement('strong'), count = document.createElement('span');
        title.textContent = topic.label;
        button.setAttribute('aria-label','展开主题 '+topic.label+'，'+topic.ids.size+' 篇');
        count.textContent = topic.ids.size + ' 篇';
        var action = document.createElement('span');
        action.className = 'graph-topic-action';
        action.textContent = '展开主题';
        if (Array.from(topic.label).reduce(function (width, ch) { return width + (ch.codePointAt(0) > 127 ? 2 : 1); }, 0) > 13) button.classList.add('long-name');
        title.appendChild(action);
        button.append(chart,title,count);
        list.appendChild(button);
        function redraw() { drawTopic(chart, topic, button.matches(':hover,:focus-visible')); }
        ['mouseenter','mouseleave','focus','blur'].forEach(function (type) { button.addEventListener(type,redraw); });
        chart.redraw = redraw;
        button.addEventListener('click',function () {
          topicId = topic.id;
          showIsolated = false;
          positions.clear();
          showPrompt();
          setView('relations');
          if (dimension === '3d') fit(true);
          canvas.focus({preventScroll:true});
        });
      });
      if (pages > 1) {
        var pager = document.createElement('nav');
        pager.setAttribute('aria-label','主题翻页');
        function turn(delta, label) {
          var button = document.createElement('button');
          button.type = 'button'; button.textContent = label;
          button.disabled = topicPage+delta < 1 || topicPage+delta > pages;
          button.addEventListener('click',function () {
            topicPage += delta;
            renderTopics(); writeUrl(false);
            overview.querySelector('.graph-topic').focus();
          });
          pager.appendChild(button);
        }
        turn(-1,'上一页');
        pager.appendChild(document.createTextNode(topicPage+' / '+pages));
        turn(1,'下一页');
        overview.appendChild(pager);
      }
      list.querySelectorAll('canvas').forEach(function (chart) { chart.redraw(); });
      announce(topics.length+' 个主题 · 第 '+topicPage+' 页');
    }
    new MutationObserver(function () {
      overview.querySelectorAll('canvas').forEach(function (chart) { chart.redraw(); });
    }).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});

    function syncView() {
      if (view !== 'relations' && document.body.classList.contains('graph-tools-open')) toolsButton.click();
      document.body.classList.toggle('graph-reading-mode', view === 'relations');
      document.body.classList.toggle('graph-triage-mode', view === 'triage');
      document.body.classList.toggle('graph-topic-mode', view === 'topics');
      overview.hidden = view !== 'topics';
      document.querySelectorAll('[data-graph-view]').forEach(function (button) {
        button.setAttribute('aria-pressed', button.dataset.graphView === view ? 'true' : 'false');
      });
      document.getElementById('graph-triage-panel').hidden = view !== 'triage';
      controls.hidden = view !== 'relations';
    }
    function setView(next, pushHistory) {
      if (layoutTimer) { layoutTimer.stop(); layoutTimer = null; }
      clearTimeout(settleTimer);
      settleTimer = null;
      view = next;
      if (view === 'relations') {
        routedTransform = null;
        svg.classed('is-scaling is-moving', false);
      }
      syncView();
      if (view !== 'triage') render();
      else announce('待连接笔记 ' + graph.nodes.filter(function (node) { return node.degree === 0; }).length + ' 篇');
      if (pushHistory !== false) writeUrl(true);
    }

    function clearGraphHover() {
      hoveredNodeId = hoveredEdgeId = '';
      var tip = document.getElementById('graph-tooltip');
      if (tip) tip.classList.remove('is-visible');
    }
    function showPrompt() {
      clearGraphHover();
      selectedNodeId = '';
      selectedEdgeId = '';
      inspector.hidden = true; edgeEditor.hidden = true; prompt.hidden = false;
      explore.querySelectorAll('[data-explore="collapse"],[data-explore="expand"]').forEach(function (button) { button.disabled = true; });
      updateExploreButtons();
    }
    function showNode(node, pushHistory) {
      if (!node) return;
      clearGraphHover();
      selectedNodeId = node.id; selectedEdgeId = '';
      explore.querySelectorAll('[data-explore="collapse"],[data-explore="expand"]').forEach(function (button) { button.disabled = false; });
      updateExploreButtons();
      prompt.hidden = true; edgeEditor.hidden = true; inspector.hidden = false;
      document.getElementById('graph-selected-title').textContent = node.name;
      document.getElementById('graph-selected-meta').textContent = (node.group || '未分类') + ' · ' + node.degree + ' 条关系';
      document.getElementById('graph-selected-description').textContent = node.description || '暂无摘要';
      var tags = document.getElementById('graph-selected-tags'); tags.textContent = '';
      (node.tags || []).forEach(function (tag) {var item = document.createElement('span'); item.textContent = '#' + tag; tags.appendChild(item);});
      var facts = document.getElementById('graph-selected-facts'); facts.textContent = '';
      [['状态', ({published:'已发布', draft:'草稿', private:'私有'})[node.status] || node.status || '未标记'], ['来源', node.id]].forEach(function (item) {
        var key = document.createElement('dt'), value = document.createElement('dd');
        key.textContent = item[0]; value.textContent = item[1]; facts.append(key, value);
      });
      document.getElementById('graph-open-link').href = node.url;
      var relatedLink = document.getElementById('graph-related-link');
      if (relatedLink) {
        relatedLink.href = 'related.html?source=' + encodeURIComponent(node.id);
        relatedLink.hidden = false;
      }
      var neighbours = document.getElementById('graph-neighbours'); neighbours.textContent = '';
      [['上游', graph.links.filter(function (edge) { return edgeMath.incoming(edge, node.id); })],
       ['下游', graph.links.filter(function (edge) { return edgeMath.outgoing(edge, node.id); })]].forEach(function (group) {
        var section = document.createElement('section'), heading = document.createElement('h4');
        heading.textContent = group[0] + ' · ' + group[1].length; section.appendChild(heading);
        if (!group[1].length) {
          var emptyNeighbour = document.createElement('p');
          emptyNeighbour.className = 'graph-neighbour-empty';
          emptyNeighbour.textContent = '暂无' + group[0] + '直接关系';
          section.appendChild(emptyNeighbour);
        } else {
          group[1].forEach(function (edge) {
            var isOutgoing = edgeSource(edge) === node.id;
            var other = nodeById(isOutgoing ? edgeTarget(edge) : edgeSource(edge));
            if (!other) return;
            var row = document.createElement('div');
            row.className = 'graph-neighbour-item';
            var nameBtn = document.createElement('button');
            nameBtn.type = 'button';
            nameBtn.className = 'graph-neighbour-target';
            var arrow = document.createElement('span'), label = document.createElement('span');
            arrow.className = 'graph-neighbour-dir';
            arrow.textContent = isOutgoing ? '→' : '←';
            label.className = 'graph-neighbour-name';
            label.textContent = other.name;
            nameBtn.append(arrow, label);
            nameBtn.title = '聚焦笔记：' + other.name;
            nameBtn.addEventListener('click', function () { showNode(other); });
            var edgeBadge = document.createElement('button');
            edgeBadge.type = 'button';
            edgeBadge.className = 'graph-neighbour-badge';
            edgeBadge.textContent = edge.label || edge.type || '关联';
            edgeBadge.title = '查看连线详情';
            edgeBadge.addEventListener('click', function () { showEdge(edge); });
            row.appendChild(nameBtn);
            row.appendChild(edgeBadge);
            section.appendChild(row);
          });
        }
        neighbours.appendChild(section);
      });
      var add = document.createElement('button'); add.type = 'button'; add.className = 'graph-neighbour-add-btn'; add.textContent = '+ 新增关系';
      add.addEventListener('click', function () { showEdge(null, node.id); });
      neighbours.appendChild(add);
      render();
      // Sidebar entries and URL targets refer to source records without coordinates.
      node = activeNodes.find(function (item) { return item.id === selectedNodeId; });
      if (node && dimension === '2d' && typeof zoom !== 'undefined' && zoom) {
        var tr = d3.zoomTransform(svg.node());
        var currentX = tr.applyX(node.x);
        var currentY = tr.applyY(node.y);
        var cw = canvas.clientWidth || 900;
        var ch = canvas.clientHeight || 700;
        var direct = getAdjacentMap().get(node.id);
        var local = direct && activeNodes.filter(function (item) {
          return item.id === node.id || direct.has(item.id);
        });
        var target = local && computeFitTransform(local);
        if (target && tr.k < .55 && target.k > tr.k * 1.15) {
          // Give a second click time to open the original node before moving it.
          var duration = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 280;
          svg.transition().delay(pushHistory === false ? 0 : 280).duration(duration).call(zoom.transform, target);
        } else if (currentX < 80 || currentX > cw - 80 || currentY < 80 || currentY > ch - 80) {
          var targetX = cw / 2 - node.x * tr.k;
          var targetY = ch / 2 - node.y * tr.k;
          svg.transition().duration(320).call(zoom.transform, d3.zoomIdentity.translate(targetX, targetY).scale(tr.k));
        }
      } else if (node && dimension === '3d') {
        var proj = project(node);
        var cw3 = canvas.clientWidth || 900;
        var ch3 = canvas.clientHeight || 700;
        if (proj.x < 100 || proj.x > cw3 - 100 || proj.y < 100 || proj.y > ch3 - 100) {
          camera.centerX = (camera.centerX + node.x) / 2;
          camera.centerY = (camera.centerY + node.y) / 2;
          tick();
        }
      }
      if (pushHistory !== false) writeUrl(true);
    }
    function showEdge(edge, newOwner) {
      if (!edge && !newOwner) return;
      var targetEdge = edge;
      if (edge && (!edge.edges || !edge.count)) {
        var foundConsolidated = activeLinks.find(function (e) {
          return e.id === edge.id || (e.edges && e.edges.some(function (sub) { return sub.id === edge.id; }));
        });
        if (foundConsolidated) targetEdge = foundConsolidated;
      }
      selectedEdgeId = targetEdge ? targetEdge.id : '';
      selectedNodeId = '';
      prompt.hidden = true; inspector.hidden = true; edgeEditor.hidden = false;
      edgeEditor.textContent = '';

      var isMulti = targetEdge && targetEdge.count > 1 && Array.isArray(targetEdge.edges);
      var owner = targetEdge ? (targetEdge.ownerId || edgeSource(targetEdge)) : newOwner;
      var target = targetEdge ? (targetEdge.targetId || edgeTarget(targetEdge)) : '';

      if (isMulti) {
        renderReactorMultiView(targetEdge, owner, target);
      } else {
        var single = (targetEdge && targetEdge.edges && targetEdge.edges[0]) ? targetEdge.edges[0] : targetEdge;
        renderSingleEdgeForm(single, owner, target, null);
      }
      render();

      if (targetEdge && dimension === '2d' && typeof zoom !== 'undefined' && zoom) {
        var s = nodeById(edgeSource(targetEdge));
        var t = nodeById(edgeTarget(targetEdge));
        if (s && t && Number.isFinite(s.x) && Number.isFinite(t.x)) {
          var midX = (s.x + t.x) / 2;
          var midY = (s.y + t.y) / 2;
          var tr = d3.zoomTransform(svg.node());
          var curX = tr.applyX(midX);
          var curY = tr.applyY(midY);
          var cw = canvas.clientWidth || 900;
          var ch = canvas.clientHeight || 700;
          if (curX < 120 || curX > cw - 120 || curY < 120 || curY > ch - 120) {
            var targetX = cw / 2 - midX * tr.k;
            var targetY = ch / 2 - midY * tr.k;
            svg.transition().duration(320).call(zoom.transform, d3.zoomIdentity.translate(targetX, targetY).scale(tr.k));
          }
        }
      }
    }

    function renderReactorMultiView(edge, owner, target) {
      var sNode = nodeById(owner) || { name: owner, id: owner };
      var tNode = nodeById(target) || { name: target, id: target };

      var title = document.createElement('h2');
      title.textContent = '节点间关联详情';
      edgeEditor.appendChild(title);

      var header = document.createElement('div');
      header.className = 'graph-edge-reactor-header';
      header.innerHTML =
        '<div class="graph-edge-reactor-endpoints">' +
          '<button type="button" class="reactor-endpoint-btn" data-node-id="' + sNode.id + '">' + sNode.name + '</button>' +
          '<span class="reactor-dir-icon">' + (edge.direction === 'both' ? ' ⇄ ' : ' ➔ ') + '</span>' +
          '<button type="button" class="reactor-endpoint-btn" data-node-id="' + tNode.id + '">' + tNode.name + '</button>' +
        '</div>' +
        '<div class="graph-edge-reactor-stats">' +
          '<span class="graph-edge-reactor-stat-pill">共 ' + edge.count + ' 条关系</span>' +
          '<span class="graph-edge-reactor-stat-pill">合计权重: ' + (edge.totalWeight || edge.weight) + '</span>' +
          '<span class="graph-edge-reactor-stat-pill">流向: ' + (edge.direction === 'both' ? '双向互连 ⇄' : '定向 ➔') + '</span>' +
        '</div>';
      edgeEditor.appendChild(header);

      header.querySelectorAll('.reactor-endpoint-btn').forEach(function (btn) {
        btn.addEventListener('click', function () {
          var targetId = btn.dataset.nodeId;
          if (targetId && nodeById(targetId)) showNode(nodeById(targetId));
        });
      });

      var list = document.createElement('div');
      list.className = 'graph-edge-multi-list';
      edge.edges.forEach(function (subEdge) {
        var card = document.createElement('div');
        card.className = 'graph-edge-multi-card';
        var subFlow = edgeMath.flow(subEdge);
        var subFrom = (nodeById(subFlow.from) || {}).name || subFlow.from;
        var subTo = (nodeById(subFlow.to) || {}).name || subFlow.to;
        var dirIcon = subEdge.direction === 'both' ? '⇄' : (subFlow.from === owner ? '➔' : '⬅');

        card.innerHTML =
          '<div class="graph-edge-multi-card-header">' +
            '<span class="graph-edge-multi-card-title">' +
              '<span class="graph-edge-multi-card-dir">' + dirIcon + '</span> ' +
              (subEdge.label || subEdge.type || '关联') +
            '</span>' +
            '<span class="graph-edge-multi-card-meta">权重 ' + (subEdge.weight != null ? subEdge.weight : 1) + '</span>' +
          '</div>' +
          '<div class="graph-edge-multi-card-flow">' +
            '<button type="button" class="reactor-flow-node-btn" data-node-id="' + subFlow.from + '">' + subFrom + '</button> ' +
            '<span class="reactor-flow-arrow">' + (subEdge.direction === 'both' ? '⇄' : '→') + '</span> ' +
            '<button type="button" class="reactor-flow-node-btn" data-node-id="' + subFlow.to + '">' + subTo + '</button> · ' +
            '<span class="reactor-flow-type">' + (subEdge.type || '普通关联') + '</span>' +
          '</div>';

        card.querySelectorAll('.reactor-flow-node-btn').forEach(function (btn) {
          btn.addEventListener('click', function () {
            var targetId = btn.dataset.nodeId;
            if (targetId && nodeById(targetId)) showNode(nodeById(targetId));
          });
        });

        var cardActions = document.createElement('div');
        cardActions.className = 'graph-edge-multi-card-actions';
        var editBtn = document.createElement('button');
        editBtn.type = 'button';
        editBtn.textContent = '编辑此关系';
        editBtn.addEventListener('click', function () {
          renderSingleEdgeForm(subEdge, owner, target, edge);
        });
        cardActions.appendChild(editBtn);
        card.appendChild(cardActions);
        list.appendChild(card);
      });
      edgeEditor.appendChild(list);

      var actions = document.createElement('div');
      actions.className = 'graph-edge-actions';
      var addBtn = document.createElement('button');
      addBtn.type = 'button';
      addBtn.textContent = '+ 新增关系';
      addBtn.addEventListener('click', function () {
        renderSingleEdgeForm(null, owner, target, edge);
      });
      var closeBtn = document.createElement('button');
      closeBtn.type = 'button';
      closeBtn.textContent = '返回图谱';
      closeBtn.addEventListener('click', function () {
        if (owner && nodeById(owner)) showNode(nodeById(owner));
        else if (selectedNodeId && nodeById(selectedNodeId)) showNode(nodeById(selectedNodeId));
        else {
          showPrompt();
          render();
        }
      });
      actions.append(addBtn, closeBtn);
      edgeEditor.appendChild(actions);
    }

    function renderSingleEdgeForm(edge, owner, target, parentMultiEdge) {
      edgeEditor.textContent = '';
      var title = document.createElement('h2');
      title.textContent = edge ? '关系详情' : '新增关系';
      var form = document.createElement('form');
      function field(label, element, name, id) {
        var wrapper = document.createElement('label');
        wrapper.textContent = label;
        if (id) {
          wrapper.htmlFor = id;
          element.id = id;
        }
        if (name) element.name = name;
        element.setAttribute('aria-label', label);
        wrapper.appendChild(element);
        form.appendChild(wrapper);
        return element;
      }
      var edgeOwner = edge ? (edge.ownerId || edgeSource(edge)) : owner;
      var edgeTargetNode = edge ? (edge.targetId || edgeTarget(edge)) : target;
      var sourceText = document.createElement('p');
      sourceText.textContent = '来源：' + ((nodeById(edgeOwner) || {}).name || edgeOwner);
      form.appendChild(sourceText);
      var targetSelect = document.createElement('select');
      graph.nodes.filter(function (node) { return node.id !== edgeOwner; }).forEach(function (node) {
        var option = document.createElement('option'); option.value = node.id; option.textContent = node.name;
        targetSelect.appendChild(option);
      });
      targetSelect.value = edgeTargetNode || (targetSelect.options[0] && targetSelect.options[0].value);
      if (edge) targetSelect.disabled = true;
      field('目标笔记', targetSelect, 'edge_target', 'graph-edge-target');
      var typeInput = field('关系类型', document.createElement('input'), 'edge_type', 'graph-edge-type');
      typeInput.required = true; typeInput.maxLength = 48; typeInput.value = edge ? edge.type : '相关';
      var labelInput = field('关系标签', document.createElement('input'), 'edge_label', 'graph-edge-label');
      labelInput.required = true; labelInput.maxLength = 96; labelInput.value = edge ? edge.label : '相关';
      var directionSelect = document.createElement('select');
      [['forward', '来源 → 目标'], ['reverse', '目标 → 来源'], ['both', '双向']].forEach(function (item) {
        var option = document.createElement('option'); option.value = item[0]; option.textContent = item[1]; directionSelect.appendChild(option);
      });
      directionSelect.value = edge ? edge.direction : 'forward'; field('方向', directionSelect, 'edge_direction', 'graph-edge-direction');
      var weightInput = field('权重（0.2–5）', document.createElement('input'), 'edge_weight', 'graph-edge-weight');
      weightInput.type = 'number'; weightInput.min = '.2'; weightInput.max = '5'; weightInput.step = '.1';
      weightInput.value = edge ? (edge.weight != null ? edge.weight : 1) : 1;
      var styleSelect = document.createElement('select');
      [['solid', '实线'], ['dashed', '虚线'], ['dotted', '点线']].forEach(function (item) {
        var option = document.createElement('option'); option.value = item[0]; option.textContent = item[1]; styleSelect.appendChild(option);
      });
      styleSelect.value = edge ? (edge.style || 'solid') : 'solid'; field('线条', styleSelect, 'edge_style', 'graph-edge-style');
      var message = document.createElement('p'); message.className = 'graph-edge-message'; message.setAttribute('role', 'status');
      var actions = document.createElement('div'); actions.className = 'graph-edge-actions';
      if (parentMultiEdge) {
        var backToMulti = document.createElement('button');
        backToMulti.type = 'button';
        backToMulti.textContent = '返回连线概览';
        backToMulti.addEventListener('click', function () {
          edgeEditor.textContent = '';
          renderReactorMultiView(parentMultiEdge, owner, target);
        });
        actions.appendChild(backToMulti);
      }
      var close = document.createElement('button'); close.type = 'button'; close.textContent = '返回图谱';
      close.addEventListener('click', function () {
        if (parentMultiEdge) {
          edgeEditor.textContent = '';
          renderReactorMultiView(parentMultiEdge, owner, target);
        } else if (edgeOwner && nodeById(edgeOwner)) {
          showNode(nodeById(edgeOwner));
        } else if (selectedNodeId && nodeById(selectedNodeId)) {
          showNode(nodeById(selectedNodeId));
        } else {
          showPrompt();
          render();
        }
      });
      actions.appendChild(close);
      if (window.orgMuseumGraphApi) {
        var save = document.createElement('button'); save.type = 'submit'; save.textContent = '保存关系'; actions.appendChild(save);
        if (edge) {
          var remove = document.createElement('button'); remove.type = 'button'; remove.textContent = '从图谱删除';
          remove.addEventListener('click', function () {
            if (remove.dataset.confirm === 'true') { persist('delete'); return; }
            remove.dataset.confirm = 'true'; remove.textContent = '确认删除';
            message.textContent = '只删除图谱关系；正文中的原有链接会保留。';
            var cancel = document.createElement('button'); cancel.type = 'button'; cancel.textContent = '取消删除';
            cancel.addEventListener('click', function () {
              remove.dataset.confirm = 'false'; remove.textContent = '从图谱删除';
              cancel.remove(); message.textContent = '';
            });
            actions.insertBefore(cancel, remove);
          });
          actions.appendChild(remove);
        }
      } else {
        form.querySelectorAll('input,select').forEach(function (field) { field.disabled = true; });
        message.textContent = '静态导出可浏览；在 Emacs 运行 M-x org-museum-graph-open-live 后可编辑。';
      }
      form.append(actions, message); edgeEditor.append(title, form);
      function persist(action) {
        var targetId = targetSelect.value;
        if (!targetId) {message.textContent = '请先选择目标笔记'; return;}
        message.textContent = '正在保存…';
        api('page?pageId=' + encodeURIComponent(edgeOwner)).then(function (page) {
          return api('graph/edge', {action: action, ownerId: edgeOwner, targetId: targetId,
            expectedSha256: page.sha256, type: typeInput.value.trim(), label: labelInput.value.trim(),
            direction: directionSelect.value, weight: Number(weightInput.value), style: styleSelect.value});
        }).then(function (result) {
          selectedEdgeId = '';
          setGraph(result.graph);
          showNode(nodeById(edgeOwner));
          announce('关系已保存，图谱已同步');
        }).catch(function (error) { message.textContent = error.message || '保存失败'; });
      }
      form.addEventListener('submit', function (event) {event.preventDefault(); persist('upsert');});
    }
    function fit(instant, targetScale) {
      if (view !== 'relations') return;
      if (!activeNodes.length) return;
      var w = canvas.clientWidth || 900, h = canvas.clientHeight || 700;
      if (dimension === '3d') {
        if (typeof targetScale === 'number') camera.zoom = targetScale;
        else {
          // Perspective can make the projected bounds asymmetric about the camera.
          camera.zoom = 1;
          var dx = 1, dy = 1;
          activeNodes.forEach(function (node) {
            var point = project(node);
            dx = Math.max(dx, Math.abs(point.x - w / 2));
            dy = Math.max(dy, Math.abs(point.y - h / 2));
          });
          camera.zoom = Math.max(.05, Math.min(1, (w/2 - 36)/dx, (h/2 - 36)/dy));
        }
        tick();
        updateZoomButtons();
        return;
      }
      var transform = computeFitTransform(activeNodes, targetScale);
      zoomScale = transform.k;
      if (instant === true) svg.interrupt().call(zoom.transform, transform);
      else svg.transition().duration(280).call(zoom.transform, transform);
      updateZoomButtons();
    }
    function scaleView(factor) {
      if (dimension === '3d') {
        camera.zoom = Math.max(.05, Math.min(4, camera.zoom * factor));
        tick(true);
        updateZoomButtons();
      } else svg.transition().duration(200).call(zoom.scaleBy, factor);
    }
    document.getElementById('btn-zoom-in').addEventListener('click', function () { scaleView(1.25); });
    document.getElementById('btn-zoom-out').addEventListener('click', function () { scaleView(.8); });
    document.getElementById('btn-reset').addEventListener('click', function () { fit(false, 'fit'); });
    var levelBtn = document.getElementById('btn-zoom-level');
    if (!levelBtn) {
      var controlGrid = document.querySelector('.graph-control-grid');
      if (controlGrid) {
        levelBtn = document.createElement('button');
        levelBtn.type = 'button';
        levelBtn.id = 'btn-zoom-level';
        levelBtn.className = 'graph-zoom-level';
        levelBtn.title = '点击重置为 75%';
        levelBtn.setAttribute('aria-label', '当前缩放 75%，点击重置为 75%');
        levelBtn.textContent = '75%';
        var resetBtn = document.getElementById('btn-reset');
        if (resetBtn) controlGrid.insertBefore(levelBtn, resetBtn);
        else controlGrid.appendChild(levelBtn);
      }
    }
    if (levelBtn) {
      levelBtn.addEventListener('click', function () {
        if (dimension === '3d') { camera.zoom = 0.75; tick(); updateZoomButtons(); }
        else fit(false, 0.75);
      });
      levelBtn.addEventListener('wheel', function (event) {
        event.preventDefault();
        scaleView(event.deltaY < 0 ? 1.08 : 0.92);
      }, { passive: false });
    }
    var controlGrid = document.querySelector('.graph-control-grid');
    if (controlGrid) {
      controlGrid.addEventListener('wheel', function (event) {
        event.preventDefault();
        scaleView(event.deltaY < 0 ? 1.08 : 0.92);
      }, { passive: false });
    }
    // Prevent middle-button (button 1) browser autoscroll so middle-drag pans canvas smoothly
    svg.node().addEventListener('mousedown', function (event) {
      if (event.button === 1) event.preventDefault();
    });
    svg.node().addEventListener('auxclick', function (event) {
      if (event.button === 1) event.preventDefault();
    });
    document.getElementById('btn-layout').addEventListener('click', function () {
      applyLayout(layouts.next(layoutMode, Math.random));
    });
    explore.addEventListener('click', function (event) {
      var chosen = event.target.dataset.dimension;
      if (chosen) {
        switchDimension(chosen);
        return;
      }
      var preset = event.target.dataset.presetLayout;
      if (preset) {
        applyLayout(preset, true);
        return;
      }
      var action = event.target.dataset.explore;
      if (!action) return;
      if (action === 'collapse') focusDepth = 1;
      else if (action === 'expand') focusDepth = Number.isFinite(focusDepth) ? focusDepth + 1 : 1;
      else { topicId = ''; focusDepth = Infinity; showIsolated = action === 'all'; }
      updateExploreButtons();
      positions = layouts.positions(visibleNodes(), graph.links, layoutMode, canvas.clientWidth || 900,
        canvas.clientHeight || 700, layoutOptions);
      render(positions); fit(); writeUrl(true);
    });
    svg.node().addEventListener('pointerdown', function (event) {
      if (dimension !== '3d') return;
      if (event.target !== svg.node() && (!event.target.classList || !event.target.classList.contains('graph-canvas-catcher'))) return;
      orbitStart = {x: event.clientX, y: event.clientY};
      svg.node().setPointerCapture(event.pointerId);
    });
    svg.node().addEventListener('pointermove', function (event) {
      if (!orbitStart || dimension !== '3d') return;
      camera.yaw += (event.clientX - orbitStart.x) * .006;
      camera.pitch = Math.max(-1.3, Math.min(1.3,
        camera.pitch + (event.clientY - orbitStart.y) * .006));
      orbitStart = {x: event.clientX, y: event.clientY};
      tick(true);
    });
    svg.node().addEventListener('pointerup', function () { orbitStart = null; });
    svg.node().addEventListener('pointercancel', function () { orbitStart = null; });
    svg.node().addEventListener('wheel', function (event) {
      if (dimension !== '3d') return;
      event.preventDefault(); scaleView(event.deltaY < 0 ? 1.15 : .87);
    }, {passive: false});
    document.getElementById('graph-zero-copy').addEventListener('click', function () {
      var first = graph.nodes[0];
      if (first) { setView('relations'); showNode(first); }
    });
    document.querySelectorAll('[data-graph-view]').forEach(function (button) {
      button.addEventListener('click', function () {
        topicId = '';
        positions.clear();
        focusDepth = Infinity;
        showIsolated = false;
        showPrompt();
        if (button === topicTab) {
          query = ''; category = relation = '*'; timeRange = 'all';
          if (search) search.value = '';
          updateControls();
        }
        setView(button.dataset.graphView);
        if (dimension === '3d') fit(true);
      });
    });
    function clearSelection() {
      focusDepth = Infinity;
      showPrompt();
      render();
      fit();
      writeUrl(true);
    }
    document.getElementById('btn-clear-selection').addEventListener('click', clearSelection);
    relationFilter.addEventListener('change', function () { relation = relationFilter.value; render(); fit(); writeUrl(true); });
    if (search) {
      search.value = query;
      search.addEventListener('input', function () {
        query = search.value.trim().toLowerCase();
        var leavingOverview = view === 'topics' || !!topicId;
        if (leavingOverview) {
          showPrompt();
          focusDepth = Infinity;
          topicId = '';
          positions.clear();
          setView('relations', false);
        } else render();
        if (!leavingOverview || dimension === '3d') fit();
        writeUrl(leavingOverview);
      });
      search.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') search.blur();
      });
    }
    document.addEventListener('keydown', function (event) {
      if (event.target && (/^(input|select|textarea)$/i.test(event.target.tagName) || event.target.isContentEditable)) return;
      if (event.key === '/' && search) {
        event.preventDefault();
        search.focus();
        if (typeof search.select === 'function') search.select();
      } else if (view === 'topics') return;
      else if (event.key === '1') {
        event.preventDefault(); applyLayout('semantic', true);
      } else if (event.key === '2') {
        event.preventDefault(); applyLayout('concentric', true);
      } else if (event.key === '3') {
        event.preventDefault(); applyLayout('organic', true);
      } else if (event.key === 'l' || event.key === 'L') {
        event.preventDefault(); applyLayout(layouts.next(layoutMode, Math.random), true);
      } else if (event.key === '+' || event.key === '=') {
        event.preventDefault(); scaleView(1.25);
      } else if (event.key === '-' || event.key === '_') {
        event.preventDefault(); scaleView(0.8);
      } else if (event.key === '0') {
        event.preventDefault(); fit();
      } else if (event.key === 'Escape') {
        if (selectedNodeId || selectedEdgeId) {
          event.preventDefault();
          clearSelection();
        } else if (topicId) {
          topicTab.click();
          topicTab.focus();
        }
      }
    });
    var presetContainer = explore.querySelector('.graph-perspective-presets');
    if (presetContainer) {
      presetContainer.addEventListener('keydown', function (event) {
        var buttons = Array.from(presetContainer.querySelectorAll('button'));
        var idx = buttons.indexOf(event.target);
        if (idx >= 0) {
          if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
            event.preventDefault();
            var nextBtn = buttons[(idx + 1) % buttons.length];
            nextBtn.focus();
          } else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
            event.preventDefault();
            var prevBtn = buttons[(idx - 1 + buttons.length) % buttons.length];
            prevBtn.focus();
          }
        }
      });
    }
    svg.on('click', function (event) {
      if (event.target === svg.node() || (event.target && event.target.classList && event.target.classList.contains('graph-canvas-catcher'))) {
        if (selectedNodeId || selectedEdgeId) clearSelection();
      }
    });
    window.addEventListener('popstate', function () {
      var restored = new URLSearchParams(location.search);
      query = (restored.get('q') || '').trim().toLowerCase();
      category = restored.get('category') || '*'; relation = restored.get('relation') || '*';
      timeRange = restored.get('time') || 'all';
      selectedNodeId = restored.get('focus') || '';
      view = initialView(restored);
      if (!topics.length && view === 'topics') view = 'relations';
      topicId = restored.get('topic') || '';
      topicPage = Number(restored.get('page')) || 1;
      focusDepth = Infinity;
      showIsolated = false;
      positions.clear();
      dimension = restored.get('dimension') === '3d' ? '3d' : '2d';
      if (layouts.modes.includes(restored.get('layout')) && layoutMode !== restored.get('layout')) {
        layoutMode = restored.get('layout'); positions.clear(); syncLayoutSettings();
      }
      window.orgMuseumGraphNetwork.dimension = dimension;
      updateDimensionControls();
      if (search) search.value = query;
      updateControls(); setView(view, false);
      if (view === 'relations' && selectedNodeId) showNode(nodeById(selectedNodeId), false);
      else { showPrompt(); if (dimension === '3d') fit(true); }
    });
    var resizeTimer;
    var lastCanvasWidth = canvas.clientWidth || 900;
    var lastCanvasHeight = canvas.clientHeight || 700;
    function resizeGraph() {
      if (view !== 'relations') return;
      if (canvas.clientWidth === lastCanvasWidth && canvas.clientHeight === lastCanvasHeight) {
        clearTimeout(resizeTimer);
        return;
      }
      clearTimeout(resizeTimer);
      autoFitPending = true;
      resizeTimer = setTimeout(function () {
        if (view !== 'relations') return;
        var width = canvas.clientWidth || 900;
        if (Math.abs(width - lastCanvasWidth) > Math.max(80, lastCanvasWidth * .2) ||
            (canvas.classList.contains('graph-spread-hub') && !activeNodes.some(function (n) { return n.fx != null; }))) {
          positions = layouts.positions(visibleNodes(), graph.links, layoutMode,
            width, canvas.clientHeight || 700, layoutOptions);
        }
        lastCanvasWidth = width;
        lastCanvasHeight = canvas.clientHeight || 700;
        render(); fit();
      }, 120);
    }
    if (window.ResizeObserver) {
      var resize = new ResizeObserver(resizeGraph); resize.observe(canvas);
    } else window.addEventListener('resize', resizeGraph);
    switchLayout = applyLayout;
    queryLayout = function () { return layoutMode; };
    window.orgMuseumGraphNetwork.dimension = dimension;
    updateDimensionControls();
    updatePerspectivePresetButtons();
    setGraph(embedded);
    if (view === 'triage') setView('triage', false);
    if (dimension === '3d') fit(true);

    if (window.orgMuseumGraphApi) {
      function refreshGraph() {
        return api('graph').then(function (result) { setGraph(result.graph); });
      }
      refreshGraph().catch(function (error) { announce(error.message); });
      window.addEventListener('focus', function () { refreshGraph().catch(function () {}); });
      document.addEventListener('visibilitychange', function () {
        if (document.visibilityState === 'visible') refreshGraph().catch(function () {});
      });
      setInterval(function () {
        if (edgeEditor.hidden && document.visibilityState === 'visible')
          refreshGraph().catch(function () {});
      }, 8000);
    }
  }
})();
