/* ==========================================================================
   Bluebird UI Interactive Controls (Accessibility, 1-Click Copy, ⌘K Search)
   SPDX-License-Identifier: BSD-3-Clause
   ========================================================================== */
(function () {
  "use strict";

  var root = document.documentElement;
  var STORAGE_KEY = "bb_a11y_prefs_v1";

  function loadPrefs() {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}") || {};
    } catch (e) {
      return {};
    }
  }

  function applyPrefs(prefs) {
    if (prefs.scale && prefs.scale !== "100") {
      root.setAttribute("data-bb-scale", prefs.scale);
    } else {
      root.removeAttribute("data-bb-scale");
    }
    if (prefs.theme && prefs.theme !== "default") {
      root.setAttribute("data-bb-theme", prefs.theme);
    } else {
      root.removeAttribute("data-bb-theme");
    }
    if (prefs.calm) {
      root.setAttribute("data-bb-calm", "1");
    } else {
      root.removeAttribute("data-bb-calm");
    }
    document.querySelectorAll("[data-a11y-scale]").forEach(function (btn) {
      btn.classList.toggle("is-active", (prefs.scale || "100") === btn.getAttribute("data-a11y-scale"));
    });
    document.querySelectorAll("[data-a11y-theme]").forEach(function (btn) {
      btn.classList.toggle("is-active", (prefs.theme || "default") === btn.getAttribute("data-a11y-theme"));
    });
    document.querySelectorAll("[data-a11y-calm]").forEach(function (btn) {
      btn.classList.toggle("is-active", Boolean(prefs.calm));
    });
  }

  function savePrefs(prefs) {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(prefs));
    } catch (e) {}
    applyPrefs(prefs);
  }

  var prefs = loadPrefs();
  applyPrefs(prefs);

  document.addEventListener("DOMContentLoaded", function () {
    applyPrefs(prefs);

    /* 1. Accessibility panel toggle & controls */
    var panel = document.getElementById("bb-a11y-panel");
    document.querySelectorAll("[data-toggle-a11y]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (!panel) return;
        var hidden = panel.hasAttribute("hidden");
        if (hidden) panel.removeAttribute("hidden");
        else panel.setAttribute("hidden", "");
        btn.setAttribute("aria-expanded", hidden ? "true" : "false");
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
        prefs = {};
        savePrefs(prefs);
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
  });
})();
