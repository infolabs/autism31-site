/* ==========================================================================
   Bluebird UI Interactive Controls (Accessibility, 1-Click Copy, ⌘K Search)
   SPDX-License-Identifier: BSD-3-Clause
   ========================================================================== */
(function () {
  "use strict";

  var root = document.documentElement;
  var COOKIE_NAME = "bb_a11y";
  var LEGACY_STORAGE_KEY = "bb_a11y_prefs_v1";
  // 10 years in seconds; modern browsers clamp to their max allowed cap (e.g. 400 days rolling in Chrome/Safari, 10y in Firefox).
  var COOKIE_MAX_AGE = 315360000;
  var VALID_SCALES = { "85": 1, "100": 1, "125": 1, "150": 1 };
  var VALID_THEMES = { "default": 1, "bw": 1, "wb": 1, "blue": 1 };

  function normalizePrefs(raw) {
    var p = raw || {};
    var scale = String(p.scale || "100");
    var theme = String(p.theme || "default");
    return {
      scale: VALID_SCALES[scale] ? scale : "100",
      theme: VALID_THEMES[theme] ? theme : "default",
      calm: Boolean(p.calm),
      open: Boolean(p.open)
    };
  }

  function hasCustomVisualPrefs(p) {
    return p.scale !== "100" || p.theme !== "default" || Boolean(p.calm);
  }

  function isAllDefault(p) {
    return !hasCustomVisualPrefs(p) && !p.open;
  }

  function serializeCookieValue(p) {
    return (
      "s:" + p.scale +
      ".t:" + p.theme +
      ".c:" + (p.calm ? "1" : "0") +
      ".o:" + (p.open ? "1" : "0")
    );
  }

  function parseCookieValue(str) {
    var map = {};
    decodeURIComponent(str || "").replace(/^"|"$/g, "").split(/[.&\s]+/).forEach(function (kv) {
      var parts = kv.split(/[:=]/);
      if (parts.length === 2) map[parts[0]] = parts[1];
    });
    return normalizePrefs({
      scale: map.s,
      theme: map.t,
      calm: map.c === "1",
      open: map.o === "1"
    });
  }

  function writeCookie(p) {
    var norm = normalizePrefs(p);
    var exp = new Date(Date.now() + COOKIE_MAX_AGE * 1000).toUTCString();
    var secure = window.location && window.location.protocol === "https:" ? "; Secure" : "";
    document.cookie =
      COOKIE_NAME + "=" + serializeCookieValue(norm) +
      "; Max-Age=" + COOKIE_MAX_AGE +
      "; Expires=" + exp +
      "; Path=/; SameSite=Lax" + secure;
  }

  function clearCookie() {
    var secure = window.location && window.location.protocol === "https:" ? "; Secure" : "";
    document.cookie = COOKIE_NAME + "=; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT; Path=/; SameSite=Lax" + secure;
    document.cookie = COOKIE_NAME + "=; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT; Path=/";
    try {
      localStorage.removeItem(LEGACY_STORAGE_KEY);
    } catch (e) {}
  }

  function loadPrefs() {
    var match = document.cookie.match(/(?:^|;\s*)bb_a11y=([^;]+)/);
    if (match && match[1]) {
      var fromCookie = parseCookieValue(match[1]);
      if (!isAllDefault(fromCookie)) {
        writeCookie(fromCookie);
      }
      return fromCookie;
    }
    try {
      var legacyRaw = localStorage.getItem(LEGACY_STORAGE_KEY);
      if (legacyRaw) {
        var migrated = normalizePrefs(JSON.parse(legacyRaw));
        localStorage.removeItem(LEGACY_STORAGE_KEY);
        if (!isAllDefault(migrated)) {
          writeCookie(migrated);
        }
        return migrated;
      }
    } catch (e) {}
    return normalizePrefs({});
  }

  function applyPrefs(rawPrefs) {
    var p = normalizePrefs(rawPrefs);
    if (p.scale !== "100") {
      root.setAttribute("data-bb-scale", p.scale);
    } else {
      root.removeAttribute("data-bb-scale");
    }
    if (p.theme !== "default") {
      root.setAttribute("data-bb-theme", p.theme);
    } else {
      root.removeAttribute("data-bb-theme");
    }
    if (p.calm) {
      root.setAttribute("data-bb-calm", "1");
    } else {
      root.removeAttribute("data-bb-calm");
    }
    if (p.open) {
      root.setAttribute("data-bb-a11y-open", "1");
    } else {
      root.removeAttribute("data-bb-a11y-open");
    }

    var panel = document.getElementById("bb-a11y-panel");
    if (panel) {
      if (p.open) panel.removeAttribute("hidden");
      else panel.setAttribute("hidden", "");
    }

    var customActive = hasCustomVisualPrefs(p);
    document.querySelectorAll("[data-toggle-a11y]").forEach(function (btn) {
      btn.classList.toggle("is-active", p.open);
      btn.classList.toggle("has-custom-prefs", customActive);
      btn.setAttribute("aria-expanded", p.open ? "true" : "false");
      btn.setAttribute("aria-pressed", p.open ? "true" : "false");
      btn.setAttribute(
        "title",
        p.open
          ? "Скрыть панель настроек вида"
          : "Версия для слабовидящих и размер шрифта (ГОСТ Р 52872)"
      );
    });

    document.querySelectorAll("[data-a11y-scale]").forEach(function (btn) {
      var active = p.scale === btn.getAttribute("data-a11y-scale");
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
    document.querySelectorAll("[data-a11y-theme]").forEach(function (btn) {
      var active = p.theme === btn.getAttribute("data-a11y-theme");
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
    document.querySelectorAll("[data-a11y-calm]").forEach(function (btn) {
      btn.classList.toggle("is-active", Boolean(p.calm));
      btn.setAttribute("aria-pressed", p.calm ? "true" : "false");
    });
  }

  function savePrefs(nextPrefs) {
    prefs = normalizePrefs(nextPrefs);
    if (isAllDefault(prefs)) {
      clearCookie();
    } else {
      writeCookie(prefs);
    }
    applyPrefs(prefs);
  }

  var prefs = loadPrefs();
  applyPrefs(prefs);

  function initBluebirdUI() {
    applyPrefs(prefs);

    /* 1. Accessibility panel toggle & controls */
    document.querySelectorAll("[data-toggle-a11y]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        prefs.open = !prefs.open;
        savePrefs(prefs);
      });
    });

    document.querySelectorAll("[data-close-a11y]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        prefs.open = false;
        savePrefs(prefs);
      });
    });

    document.querySelectorAll("[data-a11y-scale]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        prefs.scale = btn.getAttribute("data-a11y-scale");
        savePrefs(prefs);
      });
    });

    document.querySelectorAll("[data-a11y-theme]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        prefs.theme = btn.getAttribute("data-a11y-theme");
        savePrefs(prefs);
      });
    });

    document.querySelectorAll("[data-a11y-calm]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        prefs.calm = !prefs.calm;
        savePrefs(prefs);
      });
    });

    document.querySelectorAll("[data-a11y-reset]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var keepOpen = prefs.open;
        prefs = normalizePrefs({ scale: "100", theme: "default", calm: false, open: keepOpen });
        clearCookie();
        applyPrefs(prefs);
      });
    });

    /* 2. Mobile navigation drawer */
    var nav = document.querySelector("[data-bb-nav]");
    var burger = document.querySelector("[data-bb-burger]");
    if (burger && nav) {
      burger.addEventListener("click", function () {
        var open = nav.classList.toggle("is-open");
        burger.setAttribute("aria-expanded", open ? "true" : "false");
      });
    }

    /* 3. 1-Click Copy Requisites & Bank QR Switcher */
    document.querySelectorAll("[data-copy-text]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var txt = btn.getAttribute("data-copy-text") || "";
        var orig = btn.textContent;
        if (navigator.clipboard && txt) {
          navigator.clipboard.writeText(txt).then(function () {
            btn.textContent = "Скопировано ✓";
            setTimeout(function () { btn.textContent = orig; }, 1800);
          });
        }
      });
    });

    document.querySelectorAll("[data-qr-tab]").forEach(function (tab) {
      tab.addEventListener("click", function () {
        var target = tab.getAttribute("data-qr-tab");
        document.querySelectorAll("[data-qr-tab]").forEach(function (t) {
          t.classList.toggle("is-active", t === tab);
        });
        document.querySelectorAll("[data-qr-pane]").forEach(function (p) {
          if (p.getAttribute("data-qr-pane") === target) p.removeAttribute("hidden");
          else p.setAttribute("hidden", "");
        });
      });
    });

    /* 4. /search/ view switcher (По релевантности / По разделам) */
    document.querySelectorAll("[data-kb-view-switch]").forEach(function (sw) {
      sw.addEventListener("click", function (ev) {
        var mode = sw.getAttribute("data-kb-view-switch");
        var pRel = document.querySelector('[data-kb-view-panel="relevance"]');
        var pKind = document.querySelector('[data-kb-view-panel="kind"]');
        if (!pRel || !pKind) return;
        ev.preventDefault();
        document.querySelectorAll("[data-kb-view-switch]").forEach(function (b) {
          b.classList.toggle("is-active", b === sw);
        });
        if (mode === "kind") {
          pRel.setAttribute("hidden", "");
          pKind.removeAttribute("hidden");
        } else {
          pKind.setAttribute("hidden", "");
          pRel.removeAttribute("hidden");
        }
        document.querySelectorAll("[data-kb-page-link]").forEach(function (a) {
          var u = new URL(a.href, window.location.origin);
          if (mode === "kind") u.searchParams.set("group", "kind");
          else u.searchParams.delete("group");
          a.href = u.pathname + u.search;
        });
      });
    });

    /* 5. ⌘K / Ctrl+K Hybrid RAG Quick Search Modal */
    var kbModal = document.getElementById("bb-kb-modal");
    var kbInput = kbModal ? kbModal.querySelector("[data-kb-input]") : null;
    var kbResults = kbModal ? kbModal.querySelector("[data-kb-results]") : null;
    var kbAllLink = kbModal ? kbModal.querySelector("[data-kb-all-link]") : null;
    var timer = null;

    function openKb() {
      if (!kbModal) return;
      kbModal.classList.add("is-open");
      if (kbInput) setTimeout(function () { kbInput.focus(); }, 30);
    }

    function closeKb() {
      if (kbModal) kbModal.classList.remove("is-open");
    }

    document.querySelectorAll("[data-open-knowledge-search]").forEach(function (b) {
      b.addEventListener("click", openKb);
    });
    document.querySelectorAll("[data-kb-close]").forEach(function (b) {
      b.addEventListener("click", closeKb);
    });
    if (kbModal) {
      kbModal.addEventListener("click", function (ev) {
        if (ev.target === kbModal) closeKb();
      });
    }
    document.addEventListener("keydown", function (ev) {
      if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === "k") {
        ev.preventDefault();
        openKb();
      } else if (ev.key === "Escape") {
        closeKb();
      }
    });

    if (kbInput && kbResults) {
      kbInput.addEventListener("input", function () {
        var q = kbInput.value.trim();
        clearTimeout(timer);
        if (q.length < 2) {
          kbResults.innerHTML = "";
          if (kbAllLink) {
            kbAllLink.href = "/search/";
            kbAllLink.textContent = "Страница поиска →";
          }
          return;
        }
        timer = setTimeout(function () {
          fetch("/api/publisher/knowledge/search/?limit=6&q=" + encodeURIComponent(q))
            .then(function (r) { return r.json(); })
            .then(function (data) {
              var docs = data.documents || [];
              if (!docs.length) {
                kbResults.innerHTML = '<p style="color:var(--bb-muted);margin:8px 0;">Ничего не найдено. Попробуйте переформулировать запрос.</p>';
                return;
              }
              kbResults.innerHTML = docs.map(function (d) {
                return (
                  '<a class="bb-kb-hit" href="' + d.url + '">' +
                  '<div style="font-size:0.76rem;color:var(--bb-primary);font-weight:700;">' + (d.entity_kind_label || "") + "</div>" +
                  '<div style="font-weight:700;margin:2px 0 4px;">' + d.title + "</div>" +
                  '<div style="font-size:0.88rem;color:var(--bb-muted);">' + (d.snippet_html || "") + "</div>" +
                  "</a>"
                );
              }).join("");
              if (kbAllLink) {
                var tot = data.total_candidates || docs.length;
                kbAllLink.href = "/search/?q=" + encodeURIComponent(q);
                kbAllLink.textContent = "Все материалы (" + tot + ") на странице поиска →";
              }
            })
            .catch(function () {});
        }, 180);
      });
    }

    /* 6. Mount interactive django-edw React DataMart bundle (portraits, covers, rubricator, v0.2 temporal slider) */
    if (document.querySelector(".ex-data-mart")) {
      var RU = {
        "Reset all filters": "Сбросить все фильтры",
        "Active filters": "Активные фильтры",
        "Rubricator": "Рубрикатор",
        "Search rubrics...": "Поиск по рубрикам…",
        "Exclude (Alt + click)": "Исключить (Alt + клик)",
        "Filters": "Фильтры",
        "All": "Все",
        "Sort": "Сортировать",
        "Sort by": "Сортировать",
        "Quantity": "Кол-во",
        "View as": "Вид",
        "List view": "Список",
        "Tile view": "Плитка",
        "Table view": "Таблица",
        "Map view": "На карте",
        "list": "Список",
        "tile": "Плитка",
        "of": "из",
        "from": "из",
        "Loading...": "Загрузка…",
        "No results": "Ничего не найдено",
        "No data": "Нет данных",
        "Selected": "Выбрано",
        "Reset": "Сбросить",
        "Clear search": "Очистить поиск",
        "Close": "Закрыть",
        "Collapse branch": "Свернуть ветку",
        "Expand branch": "Раскрыть ветку",
        "Period": "Период",
        "7 d.": "7 дн.",
        "30 d.": "30 дн.",
        "Year": "Год",
        "today": "сегодня",
        "From": "С",
        "To": "По",
        "Period start": "Начало периода",
        "Period end": "Конец периода",
        "10 y.": "10 л.",
        "5 y.": "5 л.",
        "3 y.": "3 г.",
        "1 y.": "1 г.",
        "3 mo.": "3 мес."
      };
      var prevGettext = typeof window.gettext === "function" ? window.gettext : null;
      window.gettext = function (t) {
        if (prevGettext) {
          var res = prevGettext(t);
          if (res && res !== t) return res;
        }
        return Object.prototype.hasOwnProperty.call(RU, t) ? RU[t] : t;
      };
      window.ngettext = window.ngettext || function (s, p, n) { return n === 1 ? s : p; };
      window.Urls = window.Urls || {
        "edw:data-mart-entity-list": function (martId, fmt) {
          return "/edw/api/data-marts/" + martId + "/entities." + (fmt || "json");
        },
        "edw:data-mart-entity-by-subject-list": function (martId, subjIds, fmt) {
          return "/edw/api/data-marts/" + martId + "/entities/" + subjIds + "/subj." + (fmt || "json");
        },
        "edw:data-mart-term-tree": function (martId, fmt) {
          return "/edw/api/data-marts/" + martId + "/terms/tree." + (fmt || "json");
        },
        "edw:entity-detail": function (entityId, fmt) {
          return "/edw/api/entities/" + entityId + "." + (fmt || "json");
        }
      };
      var loadScript = function (src, onload) {
        var s = document.createElement("script");
        s.src = src;
        s.defer = true;
        if (onload) s.onload = onload;
        document.body.appendChild(s);
      };
      loadScript("/static/edw/lib/spin/spin.min.js", function () {
        loadScript("/static/edw/js/bundle.js?v=20");
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initBluebirdUI);
  } else {
    initBluebirdUI();
  }
})();
