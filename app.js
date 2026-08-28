const API_BASE = "http://127.0.0.1:8787/labs/v1";

/**
 * Универсальный загрузчик: один и тот же путь для всех пяти состояний API
 * (empty / loading / stale / limit / forbidden), см. api.md.
 * onOk(data, meta) — meta.stale=true, если площадка не ответила и отдан старый срез.
 */
async function loadState(url, { onOk, onEmpty, onLoading, onStale, onLimit, onForbidden, onError }) {
  try {
    const res = await fetch(url);

    if (res.status === 403) {
      onForbidden && onForbidden();
      return;
    }
    if (res.status === 429) {
      const body = await res.json().catch(() => ({}));
      onLimit && onLimit(body.retry_after);
      return;
    }
    if (res.status === 202) {
      const body = await res.json().catch(() => ({}));
      onLoading && onLoading(body.retry_after);
      return;
    }
    if (!res.ok) {
      onError && onError(`HTTP ${res.status}`);
      return;
    }

    const data = await res.json();

    if (data && data.collected_at === null) {
      onEmpty && onEmpty();
      return;
    }
    if (data && data.stale === true) {
      onStale && onStale(data);
      return;
    }
    onOk && onOk(data);
  } catch (e) {
    onError && onError(e.message || String(e));
  }
}

/**
 * Рендерит один из пяти нештатных статусов в контейнер — единый вид на обоих экранах.
 * Возвращает true, если состояние было нештатным (и рендер уже произошёл).
 */
function renderNonOkState(container, kind, extra) {
  const messages = {
    empty: "Данных по этому разделу ещё нет.",
    loading: `Идёт сбор данных${extra ? `, повторите примерно через ${extra} сек.` : "…"}`,
    limit: `Лимит запросов исчерпан${extra ? `, повторите примерно через ${extra} сек.` : "."}`,
    forbidden: "Нет доступа к этому клиенту (ключ не найден или отозван).",
    error: `Не удалось загрузить данные: ${extra || "неизвестная ошибка"}.`,
  };
  if (!messages[kind]) return false;
  container.innerHTML = `<div class="state-banner state-${kind}">${messages[kind]}</div>`;
  return true;
}

function staleTag(container) {
  const tag = document.createElement("div");
  tag.className = "state-banner state-stale";
  tag.textContent = "Площадка не ответила — показан последний собранный срез.";
  container.prepend(tag);
}

// Утилита ручного тестирования состояний: ?debug_state=empty|loading|stale|limit|forbidden
// добавляет ?state=... ко всем запросам к API. Только для локальной проверки, не влияет на прод.
function withDebugState(url) {
  const params = new URLSearchParams(window.location.search);
  const forced = params.get("debug_state");
  if (!forced) return url;
  const sep = url.includes("?") ? "&" : "?";
  return `${url}${sep}state=${forced}`;
}
