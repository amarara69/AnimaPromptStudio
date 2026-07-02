const state = {
  groups: [],
  activeGroup: "all",
  query: "",
  page: 1,
  pageSize: 30,
  filters: {},
  filtersByGroup: {},
  queriesByGroup: {},
  sort: "",
  sortOptions: {},
  defaultSorts: {},
  randomSeed: "",
  total: 0,
  pageCount: 1,
  loadSeq: 0,
  facetSeq: 0,
  selected: new Map(),
  fixed: new Set(),
  liked: new Set(JSON.parse(localStorage.getItem("animaLikedTags") || "[]")),
  defaultPrefix: "masterpiece, best quality, score_9, score_8, highres, 2025, newest, safe,",
  workflows: [],
  activeWorkflowId: "",
  imageSize: { width: 1024, height: 1536 },
  sampling: { steps: 10, cfg: 1 },
  finalEdited: false,
  finalPromptSignature: "",
  galleryLoaded: false,
  galleryQuery: "",
  galleryPage: 1,
  galleryPageSize: 24,
  galleryPageCount: 1,
  galleryTotal: 0,
};

const els = {
  workspace: document.querySelector("#workspace"),
  catalogSummary: document.querySelector("#catalogSummary"),
  comfyStatus: document.querySelector("#comfyStatus"),
  galleryBtn: document.querySelector("#galleryBtn"),
  galleryPage: document.querySelector("#galleryPage"),
  gallerySummary: document.querySelector("#gallerySummary"),
  gallerySearchInput: document.querySelector("#gallerySearchInput"),
  refreshGalleryBtn: document.querySelector("#refreshGalleryBtn"),
  galleryPrevPageBtn: document.querySelector("#galleryPrevPageBtn"),
  galleryNextPageBtn: document.querySelector("#galleryNextPageBtn"),
  galleryPageInfo: document.querySelector("#galleryPageInfo"),
  galleryGrid: document.querySelector("#galleryGrid"),
  groupTabs: document.querySelector("#groupTabs"),
  browserBody: document.querySelector("#browserBody"),
  searchInput: document.querySelector("#searchInput"),
  sortControl: document.querySelector("#sortControl"),
  sortSelect: document.querySelector("#sortSelect"),
  facetFilters: document.querySelector("#facetFilters"),
  clearFiltersBtn: document.querySelector("#clearFiltersBtn"),
  tagGrid: document.querySelector("#tagGrid"),
  prevPageBtn: document.querySelector("#prevPageBtn"),
  nextPageBtn: document.querySelector("#nextPageBtn"),
  pageInfo: document.querySelector("#pageInfo"),
  reloadDataBtn: document.querySelector("#reloadDataBtn"),
  selectedChips: document.querySelector("#selectedChips"),
  clearTagsBtn: document.querySelector("#clearTagsBtn"),
  selectedModeBtn: document.querySelector("#selectedModeBtn"),
  randomModeBtn: document.querySelector("#randomModeBtn"),
  selectedModePanel: document.querySelector("#selectedModePanel"),
  randomModePanel: document.querySelector("#randomModePanel"),
  useLlmInput: document.querySelector("#useLlmInput"),
  workflowSelect: document.querySelector("#workflowSelect"),
  imageWidthInput: document.querySelector("#imageWidthInput"),
  imageHeightInput: document.querySelector("#imageHeightInput"),
  stepsInput: document.querySelector("#stepsInput"),
  cfgInput: document.querySelector("#cfgInput"),
  rawPrefixInput: document.querySelector("#rawPrefixInput"),
  extraDirectionInput: document.querySelector("#extraDirectionInput"),
  finalPromptInput: document.querySelector("#finalPromptInput"),
  generationStatus: document.querySelector("#generationStatus"),
  submitComfyInput: document.querySelector("#submitComfyInput"),
  generateBtn: document.querySelector("#generateBtn"),
  copyPromptBtn: document.querySelector("#copyPromptBtn"),
  resetPrefixBtn: document.querySelector("#resetPrefixBtn"),
  batchCountInput: document.querySelector("#batchCountInput"),
  randomUseLlmInput: document.querySelector("#randomUseLlmInput"),
  randomExtraInput: document.querySelector("#randomExtraInput"),
  randomStatus: document.querySelector("#randomStatus"),
  randomFilterHint: document.querySelector("#randomFilterHint"),
  fixedTagsList: document.querySelector("#fixedTagsList"),
  selectAllFixedBtn: document.querySelector("#selectAllFixedBtn"),
  clearFixedBtn: document.querySelector("#clearFixedBtn"),
  randomSubmitComfyInput: document.querySelector("#randomSubmitComfyInput"),
  runRandomBtn: document.querySelector("#runRandomBtn"),
  resultsArea: document.querySelector("#resultsArea"),
  runLogBtn: document.querySelector("#runLogBtn"),
  logDialog: document.querySelector("#logDialog"),
  closeLogBtn: document.querySelector("#closeLogBtn"),
  logItems: document.querySelector("#logItems"),
};

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await response.json();
  if (!response.ok || data.ok === false) {
    throw new Error(data.error || response.statusText);
  }
  return data;
}

async function streamApi(path, options = {}, onEvent) {
  const response = await fetch(path, {
    headers: {
      "Content-Type": "application/json",
      "Accept": "application/x-ndjson",
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!response.ok) {
    const text = await response.text();
    let message = text || response.statusText;
    try {
      const data = JSON.parse(text);
      message = data.error || response.statusText;
    } catch (_) {
      message = text || response.statusText;
    }
    throw new Error(message);
  }

  if (!response.body) {
    throw new Error("Streaming responses are not supported by this browser.");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    const lines = buffer.split(/\r?\n/);
    buffer = lines.pop() || "";

    for (const line of lines) {
      const event = parseStreamLine(line);
      if (event) onEvent(event);
    }

    if (done) break;
  }

  const event = parseStreamLine(buffer);
  if (event) onEvent(event);
}

function parseStreamLine(line) {
  const trimmed = String(line || "").trim();
  if (!trimmed) return null;
  const event = JSON.parse(trimmed);
  if (event.type === "error" || event.ok === false) {
    throw new Error(event.error || "Random batch failed.");
  }
  return event;
}

function buildPrompt() {
  const tags = tagPromptValues([...state.selected.values()]);
  const parts = [els.rawPrefixInput.value, ...tags, els.extraDirectionInput.value]
    .flatMap(part => String(part || "").split(","))
    .map(part => part.trim().replace(/,$/, ""))
    .filter(Boolean);
  return parts.join(", ");
}

function tagPromptValues(tags) {
  return tags.map(tag => tag.raw || tag.name).filter(Boolean);
}

function promptInputSignature(
  tags = [...state.selected.values()],
  rawPrefix = els.rawPrefixInput.value,
  extraDirection = els.extraDirectionInput.value,
) {
  return JSON.stringify({
    raw_prefix: rawPrefix,
    extra_direction: extraDirection,
    tags: tags.map(tag => ({
      id: tag.id || "",
      raw: tag.raw || tag.name || "",
    })),
  });
}

function markFinalPromptCurrent(
  tags = [...state.selected.values()],
  edited = true,
  rawPrefix = els.rawPrefixInput.value,
  extraDirection = els.extraDirectionInput.value,
) {
  state.finalEdited = edited;
  state.finalPromptSignature = promptInputSignature(tags, rawPrefix, extraDirection);
}

function currentImageSize() {
  const width = Number(els.imageWidthInput.value || state.imageSize.width || 1024);
  const height = Number(els.imageHeightInput.value || state.imageSize.height || 1536);
  return {
    image_width: clampDimension(width),
    image_height: clampDimension(height),
  };
}

function clampDimension(value) {
  if (!Number.isFinite(value)) return 1024;
  return Math.min(Math.max(Math.round(value), 64), 4096);
}

function currentSampling() {
  const steps = Number(els.stepsInput.value || state.sampling.steps || 10);
  const cfg = Number(els.cfgInput.value || state.sampling.cfg || 1);
  return {
    steps: clampSteps(steps),
    cfg: clampCfg(cfg),
  };
}

function clampSteps(value) {
  if (!Number.isFinite(value)) return 10;
  return Math.min(Math.max(Math.round(value), 1), 150);
}

function clampCfg(value) {
  if (!Number.isFinite(value)) return 1;
  return Math.min(Math.max(value, 0), 30);
}

function currentWorkflowId() {
  return els.workflowSelect.value || state.activeWorkflowId || state.workflows[0]?.id || "";
}

function workflowById(id) {
  return state.workflows.find(workflow => workflow.id === id) || state.workflows[0] || null;
}

function renderWorkflowOptions() {
  els.workflowSelect.innerHTML = "";
  for (const workflow of state.workflows) {
    const option = document.createElement("option");
    option.value = workflow.id;
    option.textContent = workflow.label || workflow.id;
    els.workflowSelect.append(option);
  }
  els.workflowSelect.disabled = state.workflows.length <= 1;
  if (state.activeWorkflowId) {
    els.workflowSelect.value = state.activeWorkflowId;
  }
}

function applyWorkflowDefaults(workflow, updateInputs = true) {
  const defaults = workflow?.defaults || {};
  state.imageSize = {
    width: Number(defaults.width || state.imageSize.width || 1024),
    height: Number(defaults.height || state.imageSize.height || 1536),
  };
  state.sampling = {
    steps: Number(defaults.steps || state.sampling.steps || 10),
    cfg: Number(defaults.cfg ?? state.sampling.cfg ?? 1),
  };
  if (!updateInputs) return;
  els.imageWidthInput.value = state.imageSize.width || 1024;
  els.imageHeightInput.value = state.imageSize.height || 1536;
  els.stepsInput.value = state.sampling.steps || 10;
  els.cfgInput.value = state.sampling.cfg ?? 1;
}

function updatePromptFromState(force = false) {
  const signature = promptInputSignature();
  if (!state.finalEdited || state.finalPromptSignature !== signature || force) {
    els.finalPromptInput.value = buildPrompt();
    markFinalPromptCurrent([...state.selected.values()], false);
  }
}

function renderGroups() {
  els.groupTabs.innerHTML = "";
  for (const group of state.groups) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = `${group.label} ${group.count}`;
    button.className = group.id === state.activeGroup ? "active" : "";
    button.addEventListener("click", () => {
      state.filtersByGroup[state.activeGroup] = cloneFilters(state.filters);
      state.queriesByGroup[state.activeGroup] = state.query;
      state.activeGroup = group.id;
      state.page = 1;
      state.filters = cloneFilters(state.filtersByGroup[group.id]);
      state.query = "";
      state.queriesByGroup[group.id] = "";
      state.sort = defaultSortForGroup(group.id);
      state.randomSeed = "";
      els.searchInput.value = "";
      renderGroups();
      updateFilterControls();
      updateRandomFilterHint();
      loadFacets();
      loadTags();
    });
    els.groupTabs.append(button);
  }
}

function cloneFilters(filters) {
  const clone = {};
  for (const [facet, values] of Object.entries(filters || {})) {
    clone[facet] = new Set(values || []);
  }
  return clone;
}

function defaultSortForGroup(group = state.activeGroup) {
  return state.defaultSorts[group] || sortOptionsForGroup(group)[0]?.id || "";
}

function sortOptionsForGroup(group = state.activeGroup) {
  return state.sortOptions[group] || [];
}

function updateFilterControls() {
  const options = sortOptionsForGroup();
  const canSort = options.length > 0;
  els.sortControl.hidden = !canSort;
  if (canSort) {
    const optionIds = new Set(options.map(option => option.id));
    if (!state.sort || !optionIds.has(state.sort)) {
      state.sort = defaultSortForGroup();
    }
    els.sortSelect.innerHTML = "";
    for (const option of options) {
      const node = document.createElement("option");
      node.value = option.id;
      node.textContent = option.label;
      els.sortSelect.append(node);
    }
    els.sortSelect.value = state.sort;
  } else {
    state.sort = "";
    state.randomSeed = "";
  }
}

function getFilterSet(facet) {
  if (!state.filters[facet]) {
    state.filters[facet] = new Set();
  }
  return state.filters[facet];
}

async function loadFacets() {
  const facetSeq = ++state.facetSeq;
  const data = await api(`/api/facets?group=${encodeURIComponent(state.activeGroup)}`);
  if (facetSeq !== state.facetSeq) return;
  renderFacetFilters(data.facets || []);
}

function renderFacetFilters(facets) {
  els.facetFilters.innerHTML = "";
  const visibleFacets = facets.filter(facet => facet.total || getFilterSet(facet.id).size);
  els.facetFilters.hidden = visibleFacets.length === 0;
  els.browserBody.classList.toggle("no-facets", visibleFacets.length === 0);
  for (const facet of visibleFacets) {
    const section = document.createElement("section");
    section.className = "facet-section";
    section.dataset.facet = facet.id;

    const heading = document.createElement("div");
    heading.className = "facet-heading";
    heading.innerHTML = `
      <span>${escapeHtml(facet.label)}</span>
      <span class="facet-count" data-facet-count="${escapeAttr(facet.id)}"></span>
    `;
    section.append(heading);

    const body = document.createElement("div");
    body.className = "facet-body";
    if (facet.searchable) {
      const search = document.createElement("input");
      search.className = "facet-search";
      search.type = "search";
      search.placeholder = `Search ${facet.label.toLowerCase()}`;
      search.dataset.facetSearch = facet.id;
      search.addEventListener("input", () => {
        window.clearTimeout(search._timer);
        search._timer = window.setTimeout(() => loadFacetOptions(facet.id, search.value, body), 180);
      });
      body.append(search);
    }

    const options = document.createElement("div");
    options.className = "facet-options";
    options.dataset.facetOptions = facet.id;
    body.append(options);
    section.append(body);
    els.facetFilters.append(section);
    renderFacetOptions(facet.id, facet.values || [], options);
    updateFacetSummary(facet.id);
  }
}

async function loadFacetOptions(facet, query, body) {
  const params = new URLSearchParams({
    group: state.activeGroup,
    facet,
    q: query,
  });
  const data = await api(`/api/facet?${params.toString()}`);
  const payload = (data.facets || [])[0];
  const options = body.querySelector(`[data-facet-options="${cssEscape(facet)}"]`);
  if (payload && options) {
    renderFacetOptions(facet, payload.values || [], options);
  }
}

function renderFacetOptions(facet, values, container) {
  container.innerHTML = "";
  if (!values.length) {
    container.innerHTML = '<span class="facet-empty">No filter values</span>';
    return;
  }
  const selected = getFilterSet(facet);
  for (const item of values) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `facet-option ${selected.has(item.value) ? "selected" : ""}`;
    button.dataset.facetOption = facet;
    button.dataset.value = item.value;
    button.dataset.label = item.label;
    button.innerHTML = `
      <span>${escapeHtml(item.label)}</span>
      <span>${Number(item.count || 0).toLocaleString()}</span>
    `;
    container.append(button);
  }
}

function toggleFacetValue(facet, value) {
  const selected = getFilterSet(facet);
  if (selected.has(value)) selected.delete(value);
  else selected.add(value);
  syncFacetButtons(facet);
  updateFacetSummary(facet);
  updateRandomFilterHint();
  state.page = 1;
  loadTags();
}

function syncFacetButtons(facet) {
  const selected = getFilterSet(facet);
  document.querySelectorAll(`[data-facet-option="${cssEscape(facet)}"]`).forEach(button => {
    button.classList.toggle("selected", selected.has(button.dataset.value));
  });
}

function updateFacetSummary(facet) {
  const count = getFilterSet(facet).size;
  document.querySelectorAll(`[data-facet-count="${cssEscape(facet)}"]`).forEach(node => {
    node.textContent = count ? `${count} selected` : "";
  });
}

function appendFilterParams(params) {
  for (const [facet, values] of Object.entries(state.filters)) {
    for (const value of values) {
      params.append("filter", `${facet}:${value}`);
    }
  }
}

function randomFiltersPayload() {
  state.filtersByGroup[state.activeGroup] = cloneFilters(state.filters);
  state.queriesByGroup[state.activeGroup] = state.query;
  const payload = {};
  for (const [group, filters] of Object.entries(state.filtersByGroup)) {
    const values = [];
    for (const [facet, selected] of Object.entries(filters || {})) {
      for (const value of selected || []) {
        values.push(`${facet}:${value}`);
      }
    }
    if (values.length) payload[group] = values;
  }
  return payload;
}

function randomQueriesPayload() {
  state.queriesByGroup[state.activeGroup] = state.query;
  const payload = {};
  for (const [group, query] of Object.entries(state.queriesByGroup)) {
    if (String(query || "").trim()) {
      payload[group] = String(query).trim();
    }
  }
  return payload;
}

function updateRandomFilterHint() {
  if (!els.randomFilterHint) return;
  state.filtersByGroup[state.activeGroup] = cloneFilters(state.filters);
  state.queriesByGroup[state.activeGroup] = state.query;
  const parts = [];
  for (const group of state.groups) {
    const filters = state.filtersByGroup[group.id] || {};
    const filterCount = Object.values(filters).reduce((total, values) => total + (values?.size || 0), 0);
    const queryCount = String(state.queriesByGroup[group.id] || "").trim() ? 1 : 0;
    if (filterCount || queryCount) {
      parts.push(`${group.label}: ${filterCount + queryCount}`);
    }
  }
  els.randomFilterHint.textContent = parts.length
    ? `Random filters: ${parts.join(", ")}`
    : "Random uses the filters selected in the tag browser.";
}

function renderTags(items) {
  els.tagGrid.innerHTML = "";
  if (!items.length) {
    els.tagGrid.innerHTML = '<p class="error-text">No tags found. Run the import script or change filters.</p>';
    return;
  }
  for (const tag of items) {
    const card = document.createElement("article");
    card.className = `tag-card ${state.selected.has(tag.id) ? "selected" : ""}`;
    card.setAttribute("aria-label", `${tag.name}. ${tag.raw}`);
    card.dataset.id = tag.id;
    card.tabIndex = 0;
    card.setAttribute("role", "button");
    card.setAttribute("aria-pressed", state.selected.has(tag.id) ? "true" : "false");

    const image = document.createElement("div");
    image.className = "tag-image";
    if (tag.image) {
      const img = document.createElement("img");
      img.src = tag.image;
      img.alt = tag.name;
      img.loading = "lazy";
      img.addEventListener("error", () => {
        image.innerHTML = `<span class="fallback-image">${tag.type}</span>`;
      });
      image.append(img);
    } else {
      image.innerHTML = `<span class="fallback-image">${tag.type}</span>`;
    }

    const body = document.createElement("div");
    body.className = "tag-body";
    const source = tag.source_group || tag.source || "";
    const stat = tag.post_count ? `${Number(tag.post_count).toLocaleString()} posts` : (tag.has_image ? "image" : tag.type);
    body.innerHTML = `
      <p class="tag-name">${escapeHtml(tag.name)}</p>
      <div class="tag-meta">${escapeHtml(tag.type)} / ${escapeHtml(source)}</div>
      <span class="tag-stat">${escapeHtml(stat)}</span>
    `;
    const tooltip = renderTagTooltip(tag);
    const likeButton = document.createElement("button");
    likeButton.type = "button";
    likeButton.className = `tag-like ${state.liked.has(tag.id) ? "liked" : ""}`;
    likeButton.dataset.id = tag.id;
    likeButton.title = state.liked.has(tag.id) ? "Unlike" : "Like";
    likeButton.setAttribute("aria-label", `${state.liked.has(tag.id) ? "Unlike" : "Like"} ${tag.name}`);
    likeButton.setAttribute("aria-pressed", state.liked.has(tag.id) ? "true" : "false");
    likeButton.innerHTML = "&hearts;";
    likeButton.addEventListener("click", event => toggleLike(tag, event));
    likeButton.addEventListener("keydown", event => {
      if (event.key !== "Enter" && event.key !== " ") return;
      toggleLike(tag, event);
    });
    card.append(image, tooltip, likeButton, body);
    card.addEventListener("click", () => toggleTag(tag));
    card.addEventListener("keydown", event => {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      toggleTag(tag);
    });
    els.tagGrid.append(card);
  }
}

function renderTagTooltip(tag) {
  const tags = tooltipTagsFor(tag);
  const overlay = document.createElement("div");
  overlay.className = "tag-tooltip";
  if (!tags.length) {
    overlay.innerHTML = '<span class="tag-tooltip-empty">No tags</span>';
    return overlay;
  }
  overlay.innerHTML = `
    <div class="tag-tooltip-title">
      <span>Prompt Tags</span>
      <span>${tags.length}</span>
    </div>
    <div class="tag-tooltip-list"></div>
  `;
  const list = overlay.querySelector(".tag-tooltip-list");
  const scrollTooltipTags = event => {
    event.stopPropagation();
    const before = list.scrollTop;
    list.scrollTop += event.deltaY;
    if (list.scrollTop !== before) {
      event.preventDefault();
    }
  };
  overlay.addEventListener("wheel", scrollTooltipTags, { passive: false });
  for (const value of tags) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "tag-tooltip-pill";
    button.textContent = value;
    button.title = `Add ${value}`;
    button.addEventListener("click", event => addPromptTagFromTooltip(tag, value, event));
    list.append(button);
  }
  return overlay;
}

function tooltipTagsFor(tag) {
  if (Array.isArray(tag.tooltip_tags) && tag.tooltip_tags.length) {
    return tag.tooltip_tags.map(value => String(value || "").trim()).filter(Boolean);
  }
  return String(tag.raw || tag.name || "")
    .split(",")
    .map(value => value.trim())
    .filter(Boolean);
}

function addPromptTagFromTooltip(sourceTag, value, event) {
  event?.preventDefault();
  event?.stopPropagation();
  const raw = String(value || "").trim();
  if (!raw) return;
  const tag = {
    id: `prompt-tag-${slugForId(sourceTag.id)}-${slugForId(raw)}`,
    type: "tag",
    name: raw,
    raw,
    source: "Prompt Tags",
    source_group: sourceTag.source_group || sourceTag.type,
    tooltip_tags: [raw],
  };
  state.selected.set(tag.id, tag);
  renderSelected();
  updatePromptFromState();
}

function saveLikedTags() {
  localStorage.setItem("animaLikedTags", JSON.stringify([...state.liked]));
}

function toggleLike(tag, event) {
  event?.preventDefault();
  event?.stopPropagation();
  if (state.liked.has(tag.id)) state.liked.delete(tag.id);
  else state.liked.add(tag.id);
  saveLikedTags();
  document.querySelectorAll(`.tag-like[data-id="${cssEscape(tag.id)}"]`).forEach(button => {
    const liked = state.liked.has(tag.id);
    button.classList.toggle("liked", liked);
    button.setAttribute("aria-pressed", liked ? "true" : "false");
    button.title = liked ? "Unlike" : "Like";
  });
}

async function loadCatalog() {
  const data = await api("/api/catalog");
  state.groups = data.groups;
  state.sortOptions = data.sorts || {};
  state.defaultSorts = data.defaults || {};
  state.workflows = data.workflows || (data.workflow ? [data.workflow] : []);
  state.activeWorkflowId = data.workflow?.id || state.workflows[0]?.id || "";
  state.imageSize = data.image_size || state.imageSize;
  state.sampling = data.sampling || state.sampling;
  state.defaultPrefix = data.default_prefix;
  els.rawPrefixInput.value = state.defaultPrefix;
  renderWorkflowOptions();
  applyWorkflowDefaults(workflowById(state.activeWorkflowId), true);
  els.catalogSummary.textContent = `${data.total} tags loaded`;
  const comfy = data.comfyui || {};
  els.comfyStatus.textContent = comfy.ok ? "ComfyUI Online" : "ComfyUI Offline";
  els.comfyStatus.className = `status-pill ${comfy.ok ? "ok" : "bad"}`;
  renderGroups();
  state.sort = defaultSortForGroup();
  updateFilterControls();
  updateRandomFilterHint();
  updatePromptFromState(true);
}

async function loadTags(append = false) {
  const loadSeq = ++state.loadSeq;
  els.tagGrid.classList.add("loading-grid");
  els.tagGrid.innerHTML = '<div class="grid-loading">Loading tags...</div>';
  const params = new URLSearchParams({
    group: state.activeGroup,
    q: state.query,
    page: state.page,
    page_size: state.pageSize,
  });
  if (sortOptionsForGroup().length) {
    params.set("sort", state.sort || defaultSortForGroup());
    if (state.sort === "random") {
      state.randomSeed = state.randomSeed || String(Date.now());
      params.set("seed", state.randomSeed);
    }
    if (state.sort === "favorite-desc" || state.sort === "fav-first") {
      for (const id of state.liked) {
        params.append("liked", id);
      }
    }
  }
  appendFilterParams(params);
  const data = await api(`/api/tags?${params.toString()}`);
  if (loadSeq !== state.loadSeq) return;
  state.total = data.total;
  state.pageCount = Math.max(1, Math.ceil(data.total / state.pageSize));
  state.page = Math.min(data.page, state.pageCount);
  els.prevPageBtn.disabled = state.page <= 1;
  els.nextPageBtn.disabled = state.page >= state.pageCount;
  els.pageInfo.textContent = `Page ${state.page} / ${state.pageCount} / ${data.total} tags`;
  els.tagGrid.classList.remove("loading-grid");
  renderTags(data.items);
  els.tagGrid.scrollTop = 0;
}

function toggleTag(tag) {
  if (state.selected.has(tag.id)) {
    state.selected.delete(tag.id);
    state.fixed.delete(tag.id);
  } else {
    state.selected.set(tag.id, tag);
  }
  document.querySelectorAll(`.tag-card[data-id="${cssEscape(tag.id)}"]`).forEach(card => {
    const selected = state.selected.has(tag.id);
    card.classList.toggle("selected", selected);
    card.setAttribute("aria-pressed", selected ? "true" : "false");
  });
  renderSelected();
  updatePromptFromState();
}

function renderSelected() {
  els.selectedChips.innerHTML = "";
  const selected = [...state.selected.values()];
  if (!selected.length) {
    els.selectedChips.innerHTML = '<span class="tag-meta">No selected tags</span>';
  }
  for (const tag of selected) {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.innerHTML = `<span title="${escapeAttr(tag.raw)}">${escapeHtml(tag.name)}</span>`;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "x";
    remove.title = "Remove tag";
    remove.addEventListener("click", () => toggleTag(tag));
    chip.append(remove);
    els.selectedChips.append(chip);
  }
  renderFixedTags();
}

function renderFixedTags() {
  els.fixedTagsList.innerHTML = "";
  const selected = [...state.selected.values()];
  if (!selected.length) {
    els.fixedTagsList.innerHTML = '<span class="tag-meta">Select tags on the left to use fixed tags.</span>';
    return;
  }
  for (const tag of selected) {
    const label = document.createElement("label");
    label.className = "fixed-row";
    label.innerHTML = `
      <input type="checkbox" ${state.fixed.has(tag.id) ? "checked" : ""} />
      <span title="${escapeAttr(tag.raw)}">${escapeHtml(tag.name)}</span>
    `;
    label.querySelector("input").addEventListener("change", event => {
      if (event.target.checked) state.fixed.add(tag.id);
      else state.fixed.delete(tag.id);
    });
    els.fixedTagsList.append(label);
  }
}

function setMode(mode) {
  const selected = mode === "selected";
  els.selectedModeBtn.classList.toggle("active", selected);
  els.randomModeBtn.classList.toggle("active", !selected);
  els.selectedModePanel.classList.toggle("hidden", !selected);
  els.randomModePanel.classList.toggle("hidden", selected);
}

function appendResult(result, title = "Generated") {
  const card = document.createElement("article");
  card.className = "result-card";
  const images = result.comfyui?.images || [];
  if (images.length) {
    for (const image of images) {
      const link = document.createElement("a");
      link.href = image.url;
      link.target = "_blank";
      const img = document.createElement("img");
      img.src = image.url;
      img.alt = image.filename || "Generated image";
      link.append(img);
      card.append(link);
    }
  }
  const body = document.createElement("div");
  body.className = "result-body";
  body.innerHTML = `
    <h3>${escapeHtml(title)}</h3>
    <p>${escapeHtml((result.selected_tags || []).join(", "))}</p>
    <p>${escapeHtml(result.final_prompt || result.error || "")}</p>
  `;
  const workflowName = result.workflow?.label || result.workflow?.id || "";
  if (workflowName || result.workflow_path) {
    const workflowLine = document.createElement("p");
    workflowLine.textContent = `Workflow: ${workflowName || "configured"}${result.workflow_path ? ` (${result.workflow_path})` : ""}`;
    body.append(workflowLine);
  }
  if (!images.length && !result.error) {
    const note = document.createElement("p");
    note.className = "error-text";
    note.textContent = result.comfyui?.submitted ? "No image was returned by ComfyUI." : "Workflow was written. ComfyUI submit is off.";
    body.append(note);
  }
  if (result.saved?.dir) {
    const saved = document.createElement("p");
    saved.textContent = `Saved to ${result.saved.dir}`;
    body.append(saved);
  }
  card.append(body);
  els.resultsArea.prepend(card);
}

function setGalleryMode(active) {
  document.body.classList.toggle("gallery-active", active);
  els.workspace.classList.toggle("gallery-mode", active);
  els.galleryPage.classList.toggle("hidden", !active);
  els.galleryBtn.textContent = active ? "Studio" : "Gallery";
  els.galleryBtn.title = active ? "Back to prompt studio" : "Open generated gallery";
  window.scrollTo({ top: 0, left: 0, behavior: "auto" });
  if (active && !state.galleryLoaded) {
    loadGallery();
  }
}

async function loadGallery() {
  els.galleryGrid.innerHTML = '<div class="grid-loading">Loading generated images...</div>';
  const params = new URLSearchParams({
    page: state.galleryPage,
    page_size: state.galleryPageSize,
  });
  if (state.galleryQuery.trim()) {
    params.set("q", state.galleryQuery.trim());
  }
  try {
    const data = await api(`/api/generated?${params.toString()}`);
    state.galleryLoaded = true;
    state.galleryTotal = Number(data.total || 0);
    state.galleryPage = Number(data.page || 1);
    state.galleryPageSize = Number(data.page_size || state.galleryPageSize);
    state.galleryPageCount = Math.max(1, Number(data.page_count || 1));
    renderGallery(data.items || []);
    const shown = (data.items || []).length;
    const start = state.galleryTotal ? ((state.galleryPage - 1) * state.galleryPageSize) + 1 : 0;
    const end = state.galleryTotal ? Math.min(start + shown - 1, state.galleryTotal) : 0;
    els.gallerySummary.textContent = `${start}-${end} of ${state.galleryTotal} runs from ${data.dir || "data/generated"}`;
    updateGalleryPager();
  } catch (error) {
    els.gallerySummary.textContent = error.message;
    els.galleryGrid.innerHTML = `<p class="error-text">${escapeHtml(error.message)}</p>`;
    updateGalleryPager();
  }
}

function updateGalleryPager() {
  els.galleryPrevPageBtn.disabled = state.galleryPage <= 1;
  els.galleryNextPageBtn.disabled = state.galleryPage >= state.galleryPageCount;
  els.galleryPageInfo.textContent = `Page ${state.galleryPage} / ${state.galleryPageCount}`;
}

function renderGallery(items) {
  els.galleryGrid.innerHTML = "";
  if (!items.length) {
    els.galleryGrid.innerHTML = '<p class="error-text">No generated images found.</p>';
    return;
  }
  for (const run of items) {
    els.galleryGrid.append(renderGalleryCard(run));
  }
}

function renderGalleryCard(run) {
  const card = document.createElement("article");
  card.className = "gallery-card";

  const images = document.createElement("div");
  images.className = `gallery-images ${run.images?.length > 1 ? "multi" : ""}`;
  if (run.images?.length) {
    for (const image of run.images) {
      const link = document.createElement("a");
      link.href = generatedAssetUrl(image.asset_path);
      link.target = "_blank";
      link.title = image.filename || "Open image";
      const img = document.createElement("img");
      img.src = link.href;
      img.alt = image.filename || "Generated image";
      img.loading = "lazy";
      link.append(img);
      images.append(link);
    }
  } else {
    images.innerHTML = '<div class="gallery-empty-image">No image</div>';
  }

  const imageSize = run.image_size || {};
  const sampling = run.sampling || run.metadata?.sampling || {};
  const workflow = run.workflow || run.metadata?.workflow || {};
  const prompt = run.final_prompt || "";
  const selectedTags = splitSelectedTags(run.selected_tags);
  const body = document.createElement("div");
  body.className = "gallery-body";
  body.innerHTML = `
    <div class="gallery-card-heading">
      <h3>${escapeHtml(run.label || run.name || "Generated")}</h3>
      <span>${escapeHtml(run.mode || "run")}</span>
    </div>
    <div class="gallery-meta-line">
      <span>${escapeHtml(formatDateTime(run.created_at))}</span>
      <span>${escapeHtml(workflowLabel(workflow))}</span>
      <span>${escapeHtml(imageSizeLabel(imageSize))}</span>
      <span>${escapeHtml(samplingLabel(sampling))}</span>
      <span>${Number(run.images?.length || 0)} image(s)</span>
    </div>
    <p class="gallery-prompt">${escapeHtml(prompt || "No prompt saved")}</p>
    <div class="gallery-tag-list">${selectedTags.map(tag => `<span>${escapeHtml(tag)}</span>`).join("")}</div>
    <details class="gallery-details">
      <summary>Metadata</summary>
      <pre>${escapeHtml(JSON.stringify(run.metadata || {}, null, 2))}</pre>
    </details>
  `;
  card.append(images, body);
  return card;
}

function generatedAssetUrl(assetPath) {
  return `/generated-assets/${String(assetPath || "").split("/").map(part => encodeURIComponent(part)).join("/")}`;
}

function formatDateTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

function imageSizeLabel(size) {
  if (!size?.width || !size?.height) return "size unknown";
  return `${size.width} x ${size.height}`;
}

function samplingLabel(sampling) {
  if (!sampling?.steps && sampling?.cfg === undefined) return "sampling unknown";
  return `${sampling.steps || "?"} steps / CFG ${sampling.cfg ?? "?"}`;
}

function workflowLabel(workflow) {
  return workflow?.label || workflow?.id || "workflow unknown";
}

function splitSelectedTags(selectedTags) {
  if (!Array.isArray(selectedTags)) return [];
  return selectedTags
    .flatMap(value => String(value || "").split(","))
    .map(value => value.trim())
    .filter(Boolean);
}

async function runGenerate() {
  const selectedTags = [...state.selected.values()];
  const useLlm = els.useLlmInput.checked;
  const submitToComfy = els.submitComfyInput.checked;
  const rawPrefix = els.rawPrefixInput.value;
  const extraDirection = els.extraDirectionInput.value;
  const requestSignature = promptInputSignature(selectedTags, rawPrefix, extraDirection);
  setBusy("generate", true, useLlm ? "Generating prompt..." : (submitToComfy ? "Generating with ComfyUI..." : "Writing workflow..."));
  try {
    if (!useLlm) {
      updatePromptFromState();
    }
    let finalPrompt = els.finalPromptInput.value;
    let promptMode = useLlm ? "llm" : "raw";

    if (useLlm) {
      const prepared = await api("/api/prepare-prompt", {
        method: "POST",
        body: JSON.stringify({
          tags: selectedTags,
          extra_direction: extraDirection,
          use_llm: true,
          raw_prefix: rawPrefix,
          workflow_id: currentWorkflowId(),
          ...currentImageSize(),
          ...currentSampling(),
        }),
      });
      finalPrompt = prepared.final_prompt;
      promptMode = prepared.mode || "llm";
      els.finalPromptInput.value = finalPrompt;
      markFinalPromptCurrent(selectedTags, true, rawPrefix, extraDirection);
      if (requestSignature !== promptInputSignature()) {
        updatePromptFromState();
      }
      setBusy("generate", true, submitToComfy ? "Generating with ComfyUI..." : "Writing workflow...");
    }

    const payload = {
      tags: selectedTags,
      extra_direction: extraDirection,
      use_llm: false,
      raw_prefix: rawPrefix,
      final_prompt: finalPrompt,
      prompt_prepared: useLlm,
      prompt_mode: promptMode,
      submit_to_comfyui: submitToComfy,
      workflow_id: currentWorkflowId(),
      ...currentImageSize(),
      ...currentSampling(),
    };
    const result = await api("/api/generate", { method: "POST", body: JSON.stringify(payload) });
    els.finalPromptInput.value = result.final_prompt;
    markFinalPromptCurrent(selectedTags, true, rawPrefix, extraDirection);
    if (requestSignature !== promptInputSignature()) {
      updatePromptFromState();
    }
    appendResult(result, "Selected Tags");
    if (state.galleryLoaded) loadGallery();
    setBusy("generate", false, result.comfyui?.submitted ? "Generation finished." : "Workflow written. ComfyUI submit is off.", "done");
  } catch (error) {
    appendResult({ error: error.message, selected_tags: [], final_prompt: error.message }, "Generation Failed");
    setBusy("generate", false, error.message, "error");
  } finally {
    els.generateBtn.disabled = false;
    els.generateBtn.classList.remove("loading");
    els.generateBtn.textContent = "Generate";
  }
}

async function runRandom() {
  try {
    const total = Math.max(Number(els.batchCountInput.value || 1), 1);
    const payload = {
      count: total,
      fixed_tags: [...state.fixed].map(id => state.selected.get(id)).filter(Boolean),
      random_filters: randomFiltersPayload(),
      random_queries: randomQueriesPayload(),
      use_llm: els.randomUseLlmInput.checked,
      raw_prefix: els.rawPrefixInput.value,
      extra_direction: els.randomExtraInput.value,
      submit_to_comfyui: els.randomSubmitComfyInput.checked,
      workflow_id: currentWorkflowId(),
      ...currentImageSize(),
      ...currentSampling(),
    };
    document.querySelectorAll("[data-random-count]").forEach(input => {
      payload[`${input.dataset.randomCount}_count`] = Number(input.value || 0);
    });

    let received = 0;
    setBusy("random", true, `Generating... (1/${total})`);
    await streamApi(
      "/api/random-batch-stream",
      { method: "POST", body: JSON.stringify(payload) },
      event => {
        if (event.type !== "result") return;
        received += 1;
        appendResult(event.result, `Random Batch ${event.result.index || received}`);
        setBusy("random", true, `Generating... (${Math.max(received, 1)}/${total})`);
      },
    );

    if (state.galleryLoaded) loadGallery();
    setBusy("random", false, `Random batch finished: ${received} result(s).`, "done");
  } catch (error) {
    appendResult({ error: error.message, final_prompt: error.message }, "Random Failed");
    setBusy("random", false, error.message, "error");
  } finally {
    els.runRandomBtn.disabled = false;
    els.runRandomBtn.classList.remove("loading");
    els.runRandomBtn.textContent = "Run Random";
  }
}

function setBusy(kind, busy, message, tone = "") {
  const status = kind === "random" ? els.randomStatus : els.generationStatus;
  const button = kind === "random" ? els.runRandomBtn : els.generateBtn;
  status.textContent = message;
  status.className = `generation-status ${tone || ""}`.trim();
  status.classList.remove("hidden");
  if (busy) {
    button.disabled = true;
    button.classList.add("loading");
    button.textContent = kind === "random" ? "Running..." : "Generating...";
  }
}

async function openLogs() {
  const data = await api("/api/logs");
  els.logItems.innerHTML = "";
  for (const item of data.items) {
    const div = document.createElement("div");
    div.className = `log-item ${item.level}`;
    div.innerHTML = `
      <strong>${escapeHtml(item.message)}</strong>
      <pre>${escapeHtml(item.time + "\n" + JSON.stringify(item.details || {}, null, 2))}</pre>
    `;
    els.logItems.append(div);
  }
  els.logDialog.showModal();
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#039;",
  }[char]));
}

function escapeAttr(value) {
  return escapeHtml(value).replace(/"/g, "&quot;");
}

function cssEscape(value) {
  if (window.CSS?.escape) return CSS.escape(value);
  return String(value).replace(/["\\]/g, "\\$&");
}

function slugForId(value) {
  return String(value || "tag").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80) || "tag";
}

els.searchInput.addEventListener("input", event => {
  state.query = event.target.value;
  state.queriesByGroup[state.activeGroup] = state.query;
  updateRandomFilterHint();
  state.page = 1;
  window.clearTimeout(els.searchInput._timer);
  els.searchInput._timer = window.setTimeout(() => loadTags(), 180);
});
els.sortSelect.addEventListener("change", event => {
  state.sort = event.target.value;
  state.randomSeed = state.sort === "random" ? String(Date.now()) : "";
  state.page = 1;
  loadTags();
});
els.facetFilters.addEventListener("click", event => {
  const option = event.target.closest("[data-facet-option]");
  if (!option) return;
  toggleFacetValue(option.dataset.facetOption, option.dataset.value);
});
els.clearFiltersBtn.addEventListener("click", () => {
  state.query = "";
  state.filters = {};
  state.filtersByGroup[state.activeGroup] = {};
  state.queriesByGroup[state.activeGroup] = "";
  state.sort = defaultSortForGroup();
  state.randomSeed = "";
  state.pageSize = 30;
  state.page = 1;
  els.searchInput.value = "";
  updateFilterControls();
  updateRandomFilterHint();
  loadFacets();
  loadTags();
});
els.galleryBtn.addEventListener("click", () => {
  setGalleryMode(!els.workspace.classList.contains("gallery-mode"));
});
els.refreshGalleryBtn.addEventListener("click", () => loadGallery());
els.galleryPrevPageBtn.addEventListener("click", () => {
  if (state.galleryPage <= 1) return;
  state.galleryPage -= 1;
  loadGallery();
});
els.galleryNextPageBtn.addEventListener("click", () => {
  if (state.galleryPage >= state.galleryPageCount) return;
  state.galleryPage += 1;
  loadGallery();
});
els.gallerySearchInput.addEventListener("input", event => {
  state.galleryQuery = event.target.value;
  state.galleryPage = 1;
  window.clearTimeout(els.gallerySearchInput._timer);
  els.gallerySearchInput._timer = window.setTimeout(loadGallery, 180);
});
els.prevPageBtn.addEventListener("click", () => {
  if (state.page <= 1) return;
  state.page -= 1;
  loadTags();
});
els.nextPageBtn.addEventListener("click", () => {
  if (state.page >= state.pageCount) return;
  state.page += 1;
  loadTags();
});
els.reloadDataBtn.addEventListener("click", async () => {
  await api("/api/reload-data", { method: "POST", body: "{}" });
  await loadCatalog();
  state.page = 1;
  await loadTags();
});
els.clearTagsBtn.addEventListener("click", () => {
  state.selected.clear();
  state.fixed.clear();
  document.querySelectorAll(".tag-card.selected").forEach(card => {
    card.classList.remove("selected");
    card.setAttribute("aria-pressed", "false");
  });
  state.finalEdited = false;
  renderSelected();
  updatePromptFromState(true);
});
els.rawPrefixInput.addEventListener("input", () => updatePromptFromState());
els.extraDirectionInput.addEventListener("input", () => updatePromptFromState());
els.finalPromptInput.addEventListener("input", () => {
  markFinalPromptCurrent([...state.selected.values()], true);
});
els.workflowSelect.addEventListener("change", event => {
  state.activeWorkflowId = event.target.value;
  applyWorkflowDefaults(workflowById(state.activeWorkflowId), true);
});
els.selectedModeBtn.addEventListener("click", () => setMode("selected"));
els.randomModeBtn.addEventListener("click", () => setMode("random"));
els.generateBtn.addEventListener("click", runGenerate);
els.runRandomBtn.addEventListener("click", runRandom);
els.copyPromptBtn.addEventListener("click", () => navigator.clipboard.writeText(els.finalPromptInput.value));
els.resetPrefixBtn.addEventListener("click", () => {
  els.rawPrefixInput.value = state.defaultPrefix;
  state.finalEdited = false;
  updatePromptFromState(true);
});
els.selectAllFixedBtn.addEventListener("click", () => {
  state.fixed = new Set(state.selected.keys());
  renderFixedTags();
});
els.clearFixedBtn.addEventListener("click", () => {
  state.fixed.clear();
  renderFixedTags();
});
els.runLogBtn.addEventListener("click", openLogs);
els.closeLogBtn.addEventListener("click", () => els.logDialog.close());

loadCatalog()
  .then(() => Promise.all([loadFacets(), loadTags()]))
  .then(() => renderSelected())
  .catch(error => {
    els.catalogSummary.textContent = error.message;
    els.tagGrid.innerHTML = `<p class="error-text">${escapeHtml(error.message)}</p>`;
  });
