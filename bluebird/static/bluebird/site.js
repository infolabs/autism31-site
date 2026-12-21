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

    /* 3b. Expandable Testimonial Cards (.bb-review-card on /o-nas/otzyvy/) */
    function syncReviewCardClamps() {
      document.querySelectorAll(".bb-review-card").forEach(function (card) {
        var quote = card.querySelector(".bb-review-card__quote");
        if (!quote) return;
        card.setAttribute("data-bb-clamp-ready", "1");
        var btn = card.querySelector(".bb-review-card__toggle");
        var isExpanded = card.classList.contains("is-expanded");
        var overflows = isExpanded || (quote.scrollHeight > quote.clientHeight + 3);
        if (overflows && !btn) {
          btn = document.createElement("button");
          btn.type = "button";
          btn.className = "bb-review-card__toggle";
          btn.setAttribute("aria-expanded", "false");
          btn.textContent = "Читать полностью ↓";
          btn.addEventListener("click", function () {
            var nowExpanded = card.classList.toggle("is-expanded");
            btn.setAttribute("aria-expanded", nowExpanded ? "true" : "false");
            btn.textContent = nowExpanded ? "Свернуть отзыв ↑" : "Читать полностью ↓";
          });
          var foot = card.querySelector(".bb-review-card__foot");
          if (foot) card.insertBefore(btn, foot);
          else card.appendChild(btn);
        } else if (!overflows && btn && !isExpanded) {
          btn.remove();
        }
      });
    }
    syncReviewCardClamps();
    window.addEventListener("resize", syncReviewCardClamps);

    /* 3c. Floating Back-to-Top Button on Long Pages (.bb-to-top) */
    var toTopBtn = document.querySelector("[data-bb-to-top]");
    if (toTopBtn) {
      var toTopRing = toTopBtn.querySelector("[data-bb-to-top-ring]");
      var RING_CIRC = 135.09; // 2 * Math.PI * 21.5
      if (toTopRing) {
        toTopRing.style.strokeDasharray = String(RING_CIRC);
        toTopRing.style.strokeDashoffset = String(RING_CIRC);
      }
      toTopBtn.removeAttribute("hidden");

      var toTopTicking = false;
      function syncToTopState() {
        toTopTicking = false;
        var scrollY = window.pageYOffset || root.scrollTop || 0;
        var winH = window.innerHeight || root.clientHeight || 800;
        var docH = Math.max(
          document.body ? document.body.scrollHeight : 0,
          root.scrollHeight || 0
        );
        var maxScroll = Math.max(0, docH - winH);
        var isLongPage = maxScroll >= Math.max(520, winH * 0.65);
        var shouldShow = isLongPage && scrollY > 380;

        toTopBtn.classList.toggle("is-visible", shouldShow);
        if (shouldShow) {
          toTopBtn.removeAttribute("aria-hidden");
          toTopBtn.removeAttribute("tabindex");
        } else {
          toTopBtn.setAttribute("aria-hidden", "true");
          toTopBtn.setAttribute("tabindex", "-1");
        }

        if (toTopRing && maxScroll > 0) {
          var progress = Math.min(1, Math.max(0, scrollY / maxScroll));
          toTopRing.style.strokeDashoffset = (RING_CIRC * (1 - progress)).toFixed(2);
        }
      }

      function requestToTopSync() {
        if (!toTopTicking) {
          toTopTicking = true;
          window.requestAnimationFrame(syncToTopState);
        }
      }

      window.addEventListener("scroll", requestToTopSync, { passive: true });
      window.addEventListener("resize", requestToTopSync, { passive: true });
      if ("ResizeObserver" in window && document.body) {
        var bodyRo = new ResizeObserver(requestToTopSync);
        bodyRo.observe(document.body);
      }

      toTopBtn.addEventListener("click", function () {
        var instant =
          root.getAttribute("data-bb-calm") === "1" ||
          Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
        toTopBtn.blur();
        if (instant) {
          window.scrollTo({ top: 0, behavior: "instant" });
          return;
        }
        var curY = window.pageYOffset || root.scrollTop || 0;
        var winH = window.innerHeight || root.clientHeight || 800;
        if (curY > winH * 4) {
          window.scrollTo({ top: Math.round(winH * 1.25), behavior: "instant" });
          window.requestAnimationFrame(function () {
            window.scrollTo({ top: 0, behavior: "smooth" });
          });
        } else {
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
      });

      syncToTopState();
    }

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
    var kbSuggestions = kbModal ? kbModal.querySelector("[data-kb-suggestions]") : null;
    var kbAllLink = kbModal ? kbModal.querySelector("[data-kb-all-link]") : null;
    var timer = null;
    var kbReqSeq = 0;

    function resetKbSuggestions() {
      if (kbResults) {
        kbResults.innerHTML = "";
        kbResults.setAttribute("hidden", "");
      }
      if (kbSuggestions) {
        kbSuggestions.removeAttribute("hidden");
      }
      if (kbAllLink) {
        kbAllLink.href = "/search/";
        kbAllLink.textContent = "Все результаты →";
      }
    }

    function executeKbQuery(q) {
      if (!kbResults) return;
      var seq = ++kbReqSeq;
      if (kbAllLink) {
        kbAllLink.href = "/search/?q=" + encodeURIComponent(q);
      }
      if (!kbResults.innerHTML) {
        kbResults.removeAttribute("hidden");
        kbResults.innerHTML = '<p class="bb-kb-empty-note">Ищем по материалам центра…</p>';
      }
      fetch("/api/publisher/knowledge/search/?limit=6&q=" + encodeURIComponent(q))
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (seq !== kbReqSeq) return;
          var docs = data.documents || [];
          kbResults.removeAttribute("hidden");
          if (!docs.length) {
            kbResults.innerHTML =
              '<p class="bb-kb-empty-note">По запросу ничего не найдено. Попробуйте переформулировать вопрос или выберите один из примеров ниже:</p>';
            if (kbSuggestions) kbSuggestions.removeAttribute("hidden");
            if (kbAllLink) {
              kbAllLink.href = "/search/?q=" + encodeURIComponent(q);
              kbAllLink.textContent = "Страница поиска →";
            }
            return;
          }
          if (kbSuggestions) kbSuggestions.setAttribute("hidden", "");
          kbResults.innerHTML = docs.map(function (d) {
            return (
              '<a class="bb-kb-hit" href="' + d.url + '">' +
              '<div class="bb-kb-hit__kind">' + (d.entity_kind_label || "") + "</div>" +
              '<div class="bb-kb-hit__title">' + d.title + "</div>" +
              '<div class="bb-kb-hit__snippet">' + (d.snippet_html || "") + "</div>" +
              "</a>"
            );
          }).join("");
          if (kbAllLink) {
            var tot = data.total_candidates || docs.length;
            kbAllLink.href = "/search/?q=" + encodeURIComponent(q);
            kbAllLink.textContent = "Все материалы (" + tot + ") →";
          }
        })
        .catch(function () {});
    }

    function openKb() {
      if (!kbModal) return;
      kbModal.classList.add("is-open");
      if (kbInput && kbInput.value.trim().length < 2) {
        resetKbSuggestions();
      }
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
      kbModal.querySelectorAll("[data-kb-example]").forEach(function (chip) {
        chip.addEventListener("click", function () {
          var q = (chip.getAttribute("data-kb-example") || "").trim();
          if (!q || !kbInput) return;
          clearTimeout(timer);
          kbInput.value = q;
          kbInput.focus();
          executeKbQuery(q);
        });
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
          kbReqSeq++;
          resetKbSuggestions();
          return;
        }
        timer = setTimeout(function () {
          executeKbQuery(q);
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
        loadScript("/static/edw/js/bundle.js?v=23");
      });
    }

    /* 7. Homepage Signature Interactive Experience:
       Bluebird Wing & Interlocking Puzzle Constellation Canvas + 3D-Tilt & Watermark Spotlight
       (Automatically pauses in «Спокойный тон», ГОСТ contrast themes, and prefers-reduced-motion) */
    var prefersReducedMotion =
      window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var supportsHover =
      window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches;

    function isSensoryMotionAllowed() {
      return (
        !prefersReducedMotion &&
        !root.hasAttribute("data-bb-calm") &&
        !root.hasAttribute("data-bb-theme")
      );
    }

    var PUZZLE_SVG =
      '<svg viewBox="0 0 120 120" fill="none" stroke="currentColor" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
      '<path d="M26 36 h22 c-3 -14 27 -14 24 0 h22 a8 8 0 0 1 8 8 v20 c14 -3 14 27 0 24 v18 a8 8 0 0 1 -8 8 h-22 c3 -14 -27 -14 -24 0 h-22 a8 8 0 0 1 -8 -8 v-18 c-14 3 -14 -27 0 -24 v-20 a8 8 0 0 1 8 -8 z"/>' +
      "</svg>";
    var WING_SVG =
      '<svg viewBox="0 0 184 196" fill="currentColor" aria-hidden="true">' +
      '<path d="M162.6,112.34c-.33-1.41-2.91-12.1-3.41-19.08-.09-1.24-.21-3.66,1.35-5.35.78-.85,1.73-1.25,2.41-1.45-.7-.28-1.41-.59-2.14-.91-1.05-.46-2.06-.94-3.02-1.41-17.07-10.81-17.01,13.35-17.01,13.35-1.48,9.41-6.36,7.82-9.08,6.95-40.47-12.89-60.09,11.34-68.3,27.32l-.52,1.03c-3.22,6.51-4.48,11.41-4.48,11.41,9.15-13.17,18.8-15.41,26.52-16.81,31.73-5.78,39.23,19.12,39.23,19.12-9.21-.16-25.02.89-41.66,9.18-3.55,1.77-11.75,6.17-20.36,14.08-9.42,8.66-14.38,17.47-14.19,17.22,4.19-5.54,11.5-13.72,22.84-20.05,8.76-4.89,16.34-6.71,21.1-7.76,22.39-4.92,30.68,1.43,51.03-5.12,10.05-3.24,13.9-7.2,15.98-9.93,4.73-6.21,5.36-13.44,5.58-16.36.43-5.7-.63-10.21-1.86-15.43Z"/>' +
      "</svg>";

    document.querySelectorAll(".bb-ledger__col").forEach(function (col, idx) {
      if (!col.querySelector(".bb-ledger__watermark")) {
        var wm = document.createElement("span");
        wm.className = "bb-ledger__watermark";
        wm.setAttribute("aria-hidden", "true");
        wm.innerHTML = idx % 2 === 0 ? PUZZLE_SVG : WING_SVG;
        col.appendChild(wm);
      }
    });

    if (supportsHover) {
      var tiltTargets = document.querySelectorAll(
        ".bb-collage__main, .bb-collage__sub, .bb-ledger__col, .bb-craft-item__media"
      );
      tiltTargets.forEach(function (card) {
        var maxDeg = card.classList.contains("bb-ledger__col") ? 2.6 : 4.2;
        var cardRaf = 0;
        card.addEventListener("pointermove", function (ev) {
          if (!isSensoryMotionAllowed() || ev.pointerType === "touch") return;
          var rect = card.getBoundingClientRect();
          var x = ev.clientX - rect.left;
          var y = ev.clientY - rect.top;
          if (cardRaf) window.cancelAnimationFrame(cardRaf);
          cardRaf = window.requestAnimationFrame(function () {
            var nx = Math.max(-1, Math.min(1, (x / Math.max(1, rect.width) - 0.5) * 2));
            var ny = Math.max(-1, Math.min(1, (y / Math.max(1, rect.height) - 0.5) * 2));
            card.classList.add("is-tilting");
            card.style.setProperty("--mx", x.toFixed(0) + "px");
            card.style.setProperty("--my", y.toFixed(0) + "px");
            card.style.setProperty("--rx", (-ny * maxDeg).toFixed(2) + "deg");
            card.style.setProperty("--ry", (nx * maxDeg).toFixed(2) + "deg");
          });
        }, { passive: true });

        card.addEventListener("pointerleave", function () {
          if (cardRaf) window.cancelAnimationFrame(cardRaf);
          card.classList.remove("is-tilting");
          card.style.setProperty("--rx", "0deg");
          card.style.setProperty("--ry", "0deg");
        });
      });
    }

    // Helper: draw authentic rounded interlocking jigsaw edge from (x1,y1) to (x2,y2) with tab in {-1, 0, +1}
    function traceJigsawEdge(ctx, x1, y1, x2, y2, tab) {
      if (!tab) {
        ctx.lineTo(x2, y2);
        return;
      }
      var dx = x2 - x1;
      var dy = y2 - y1;
      // Outward unit normal scaled by edge length and tab sign
      var nx = dy * tab;
      var ny = -dx * tab;
      var p = function (t, n) {
        return [x1 + dx * t + nx * n, y1 + dy * t + ny * n];
      };
      var p1 = p(0.35, 0);
      var c1a = p(0.41, -0.03);
      var c1b = p(0.33, 0.22);
      var mid = p(0.5, 0.24);
      var c2a = p(0.67, 0.22);
      var c2b = p(0.59, -0.03);
      var p2 = p(0.65, 0);
      ctx.lineTo(p1[0], p1[1]);
      ctx.bezierCurveTo(c1a[0], c1a[1], c1b[0], c1b[1], mid[0], mid[1]);
      ctx.bezierCurveTo(c2a[0], c2a[1], c2b[0], c2b[1], p2[0], p2[1]);
      ctx.lineTo(x2, y2);
    }

    function drawPuzzlePiece(ctx, cx, cy, halfSize, rot, tabs, strokeStyle, fillStyle, lineW) {
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(rot);
      var s = halfSize;
      ctx.beginPath();
      ctx.moveTo(-s, -s);
      traceJigsawEdge(ctx, -s, -s, s, -s, tabs[0]);
      traceJigsawEdge(ctx, s, -s, s, s, tabs[1]);
      traceJigsawEdge(ctx, s, s, -s, s, tabs[2]);
      traceJigsawEdge(ctx, -s, s, -s, -s, tabs[3]);
      ctx.closePath();
      if (fillStyle) {
        ctx.fillStyle = fillStyle;
        ctx.fill();
      }
      ctx.strokeStyle = strokeStyle;
      ctx.lineWidth = lineW || 1.35;
      ctx.lineJoin = "round";
      ctx.stroke();
      ctx.restore();
    }

    var birdPath2D = typeof Path2D === "function"
      ? new Path2D("M162.6,112.34c-.33-1.41-2.91-12.1-3.41-19.08-.09-1.24-.21-3.66,1.35-5.35.78-.85,1.73-1.25,2.41-1.45-.7-.28-1.41-.59-2.14-.91-1.05-.46-2.06-.94-3.02-1.41-17.07-10.81-17.01,13.35-17.01,13.35-1.48,9.41-6.36,7.82-9.08,6.95-40.47-12.89-60.09,11.34-68.3,27.32l-.52,1.03c-3.22,6.51-4.48,11.41-4.48,11.41,9.15-13.17,18.8-15.41,26.52-16.81,31.73-5.78,39.23,19.12,39.23,19.12-9.21-.16-25.02.89-41.66,9.18-3.55,1.77-11.75,6.17-20.36,14.08-9.42,8.66-14.38,17.47-14.19,17.22,4.19-5.54,11.5-13.72,22.84-20.05,8.76-4.89,16.34-6.71,21.1-7.76,22.39-4.92,30.68,1.43,51.03-5.12,10.05-3.24,13.9-7.2,15.98-9.93,4.73-6.21,5.36-13.44,5.58-16.36.43-5.7-.63-10.21-1.86-15.43Z")
      : null;

    function mountPuzzleWingStage(hostEl, canvasClass, paletteMode) {
      if (!hostEl) return null;
      var canvas = document.createElement("canvas");
      canvas.className = canvasClass;
      canvas.setAttribute("aria-hidden", "true");
      hostEl.insertBefore(canvas, hostEl.firstChild);
      var ctx = canvas.getContext("2d");
      if (!ctx) return null;

      var width = 1;
      var height = 1;
      var dpr = 1;
      var inView = true;
      var running = false;
      var rafId = 0;
      var pointer = { x: -9999, y: -9999, active: false };
      var ripples = [];
      var pieces = [];
      var isDark = paletteMode === "dark";
      var isInner = paletteMode === "inner";

      // Anchors biased around open stage & collage periphery so editorial copy stays razor-sharp
      var LAYOUT = isDark
        ? [
            { rx: 0.14, ry: 0.22, s: 26, hue: "white", tabs: [1, 1, 0, -1], depth: 0.7 },
            { rx: 0.34, ry: 0.16, s: 22, hue: "coral", tabs: [0, 1, -1, 1], depth: 0.5 },
            { rx: 0.62, ry: 0.24, s: 30, hue: "white", tabs: [1, -1, 1, 0], depth: 1.0 },
            { rx: 0.82, ry: 0.30, s: 34, hue: "coral", tabs: [-1, 1, 1, -1], depth: 1.2 },
            { rx: 0.91, ry: 0.68, s: 28, hue: "white", tabs: [1, 0, -1, 1], depth: 0.9 },
            { rx: 0.73, ry: 0.78, s: 24, hue: "teal", tabs: [-1, 1, 0, 1], depth: 0.6 },
            { rx: 0.46, ry: 0.82, s: 22, hue: "white", tabs: [1, -1, 1, -1], depth: 0.5 }
          ]
        : isInner
        ? [
            { rx: 0.56, ry: 0.20, s: 24, hue: "cobalt", tabs: [1, 1, -1, 0], depth: 0.85 },
            { rx: 0.66, ry: 0.72, s: 22, hue: "teal", tabs: [-1, 1, 1, -1], depth: 0.75 },
            { rx: 0.75, ry: 0.24, s: 28, hue: "coral", tabs: [1, -1, 1, 1], depth: 1.1 },
            { rx: 0.83, ry: 0.64, s: 26, hue: "cobalt", tabs: [0, 1, -1, 1], depth: 0.95 },
            { rx: 0.91, ry: 0.22, s: 31, hue: "coral", tabs: [1, 0, 1, -1], depth: 1.2 },
            { rx: 0.95, ry: 0.76, s: 25, hue: "teal", tabs: [1, 1, -1, -1], depth: 0.9 },
            { rx: 0.61, ry: 0.46, s: 20, hue: "coral", tabs: [0, -1, 1, 1], depth: 0.65 },
            { rx: 0.87, ry: 0.44, s: 23, hue: "cobalt", tabs: [-1, 0, 1, 1], depth: 0.8 },
            { rx: 0.03, ry: 0.86, s: 22, hue: "cobalt", tabs: [-1, 1, 1, 0], depth: 0.6 }
          ]
        : [
            { rx: 0.47, ry: 0.14, s: 28, hue: "cobalt", tabs: [1, 1, -1, 0], depth: 0.9 },
            { rx: 0.54, ry: 0.34, s: 24, hue: "coral", tabs: [-1, 1, 1, -1], depth: 1.15 },
            { rx: 0.49, ry: 0.58, s: 26, hue: "teal", tabs: [1, -1, 1, 1], depth: 0.85 },
            { rx: 0.55, ry: 0.82, s: 23, hue: "cobalt", tabs: [0, 1, -1, 1], depth: 0.7 },
            { rx: 0.93, ry: 0.13, s: 32, hue: "coral", tabs: [1, 0, 1, -1], depth: 1.2 },
            { rx: 0.86, ry: 0.09, s: 22, hue: "cobalt", tabs: [0, -1, 1, 1], depth: 0.65 },
            { rx: 0.96, ry: 0.52, s: 27, hue: "teal", tabs: [1, 1, -1, -1], depth: 1.0 },
            { rx: 0.92, ry: 0.88, s: 30, hue: "cobalt", tabs: [-1, 0, 1, 1], depth: 0.95 },
            { rx: 0.70, ry: 0.10, s: 24, hue: "teal", tabs: [1, 1, 0, -1], depth: 0.6 },
            { rx: 0.04, ry: 0.86, s: 26, hue: "coral", tabs: [-1, 1, 1, 0], depth: 0.8 },
            { rx: 0.36, ry: 0.90, s: 21, hue: "cobalt", tabs: [1, -1, 0, 1], depth: 0.55 }
          ];

      function buildStage() {
        pieces = LAYOUT.map(function (cfg, i) {
          return {
            ax: width * cfg.rx,
            ay: height * cfg.ry,
            x: width * cfg.rx,
            y: height * cfg.ry,
            s: cfg.s,
            hue: cfg.hue,
            tabs: cfg.tabs,
            depth: cfg.depth,
            baseRot: ((i % 5) - 2) * 0.22,
            rot: ((i % 5) - 2) * 0.22,
            phase: i * 1.17
          };
        });
      }

      function resize() {
        var rect = hostEl.getBoundingClientRect();
        width = Math.max(1, Math.floor(rect.width));
        height = Math.max(1, Math.floor(rect.height));
        dpr = Math.min(window.devicePixelRatio || 1, 2);
        canvas.width = width * dpr;
        canvas.height = height * dpr;
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        buildStage();
      }

      function colorSet(hue, boost) {
        var b = boost || 0;
        if (isDark) {
          if (hue === "coral") {
            return {
              stroke: "rgba(255, 138, 101, " + (0.28 + b * 0.35).toFixed(3) + ")",
              fill: "rgba(255, 138, 101, " + (0.05 + b * 0.08).toFixed(3) + ")"
            };
          }
          if (hue === "teal") {
            return {
              stroke: "rgba(158, 192, 255, " + (0.25 + b * 0.3).toFixed(3) + ")",
              fill: "rgba(158, 192, 255, " + (0.045 + b * 0.07).toFixed(3) + ")"
            };
          }
          return {
            stroke: "rgba(255, 255, 255, " + (0.18 + b * 0.32).toFixed(3) + ")",
            fill: "rgba(255, 255, 255, " + (0.03 + b * 0.06).toFixed(3) + ")"
          };
        }
        if (hue === "coral") {
          return {
            stroke: "rgba(218, 65, 23, " + (0.20 + b * 0.34).toFixed(3) + ")",
            fill: "rgba(218, 65, 23, " + (0.038 + b * 0.07).toFixed(3) + ")"
          };
        }
        if (hue === "teal") {
          return {
            stroke: "rgba(56, 136, 156, " + (0.20 + b * 0.30).toFixed(3) + ")",
            fill: "rgba(56, 136, 156, " + (0.036 + b * 0.065).toFixed(3) + ")"
          };
        }
        return {
          stroke: "rgba(32, 44, 156, " + (0.18 + b * 0.34).toFixed(3) + ")",
          fill: "rgba(32, 44, 156, " + (0.034 + b * 0.065).toFixed(3) + ")"
        };
      }

      function render(ts) {
        if (!running) return;
        ctx.clearRect(0, 0, width, height);

        var parX = pointer.active ? (pointer.x / width - 0.5) * -22 : Math.sin(ts * 0.00045) * 8;
        var parY = pointer.active ? (pointer.y / height - 0.5) * -16 : Math.cos(ts * 0.00038) * 6;

        // 1. Soaring Bluebird Wing silhouette & flowing feather streamlines
        var wingCx = isDark ? width * 0.84 : (isInner ? width * 0.78 : width * 0.51);
        var wingCy = isDark ? height * 0.44 : (isInner ? height * 0.54 : height * 0.47);
        var wingFlap = Math.sin(ts * 0.0011) * 0.045;
        var wingScale = isInner
          ? Math.max(1.05, Math.min(2.05, height / 155))
          : Math.max(1.3, Math.min(2.6, Math.min(width, height) / 215));

        if (birdPath2D) {
          for (var layer = 0; layer < 2; layer++) {
            ctx.save();
            ctx.translate(
              wingCx + parX * (0.55 + layer * 0.35),
              wingCy + parY * (0.55 + layer * 0.35)
            );
            ctx.rotate(wingFlap * (layer === 0 ? 1 : -0.7) - 0.06);
            var sc = wingScale * (layer === 0 ? 1.18 : 0.92);
            ctx.scale(sc, sc);
            ctx.translate(-112, -125);
            if (layer === 0) {
              ctx.fillStyle = isDark ? "rgba(158, 192, 255, 0.06)" : "rgba(32, 44, 156, 0.036)";
              ctx.fill(birdPath2D);
            }
            ctx.strokeStyle = isDark
              ? (layer === 0 ? "rgba(255, 255, 255, 0.14)" : "rgba(255, 138, 101, 0.18)")
              : (layer === 0 ? "rgba(32, 44, 156, 0.11)" : "rgba(218, 65, 23, 0.11)");
            ctx.lineWidth = 1.1 / sc;
            ctx.stroke(birdPath2D);
            ctx.restore();
          }
        }

        // Flowing feather-arc ribbons across stage
        var ribbonStartX = isInner ? 0.46 : 0.34;
        for (var f = 0; f < 3; f++) {
          var lift = Math.sin(ts * 0.0008 + f * 0.9) * 14;
          ctx.beginPath();
          ctx.moveTo(width * ribbonStartX + parX * 0.3, height * (0.82 - f * 0.11) + parY * 0.3);
          ctx.bezierCurveTo(
            width * (ribbonStartX + 0.15),
            height * (0.36 - f * 0.06) + lift,
            width * (ribbonStartX + 0.34),
            height * (0.58 - f * 0.08) - lift,
            width * 0.97 + parX * 0.5,
            height * (0.16 + f * 0.10) + parY * 0.5
          );
          ctx.strokeStyle = isDark
            ? "rgba(255, 255, 255, " + (0.07 - f * 0.015).toFixed(3) + ")"
            : "rgba(32, 44, 156, " + (0.065 - f * 0.014).toFixed(3) + ")";
          ctx.lineWidth = 1.1;
          ctx.stroke();
        }

        // 2. Update puzzle piece positions (gentle float + magnetic snap/alignment toward cursor)
        var magnetR = 230;
        var magnetRSq = magnetR * magnetR;
        for (var i = 0; i < pieces.length; i++) {
          var pc = pieces[i];
          var floatX = Math.sin(ts * 0.0007 + pc.phase) * 7 * pc.depth;
          var floatY = Math.cos(ts * 0.0006 + pc.phase * 1.3) * 6 * pc.depth;
          var tx = pc.ax + floatX + parX * 0.55 * pc.depth;
          var ty = pc.ay + floatY + parY * 0.55 * pc.depth;
          var targetRot = pc.baseRot + Math.sin(ts * 0.0005 + pc.phase) * 0.07;
          var boost = 0;

          if (pointer.active) {
            var dx = pointer.x - tx;
            var dy = pointer.y - ty;
            var d2 = dx * dx + dy * dy;
            if (d2 < magnetRSq) {
              var pull = 1 - Math.sqrt(d2) / magnetR;
              // Gently attract & align rotation to 0 (interlocking snap feel!)
              tx += dx * pull * 0.16;
              ty += dy * pull * 0.16;
              targetRot = targetRot * (1 - pull * 0.85);
              boost = pull;
            }
          }

          pc.x += (tx - pc.x) * 0.12;
          pc.y += (ty - pc.y) * 0.12;
          pc.rot += (targetRot - pc.rot) * 0.12;
          pc.boost = boost;
        }

        // 3. Constellation threads connecting neighboring puzzle pieces & active cursor
        var linkDist = Math.min(340, Math.max(210, width * 0.25));
        var linkDistSq = linkDist * linkDist;
        for (var a = 0; a < pieces.length; a++) {
          for (var bIdx = a + 1; bIdx < pieces.length; bIdx++) {
            var pa = pieces[a];
            var pb = pieces[bIdx];
            var ldx = pb.x - pa.x;
            var ldy = pb.y - pa.y;
            var ld2 = ldx * ldx + ldy * ldy;
            if (ld2 < linkDistSq) {
              var closeness = 1 - Math.sqrt(ld2) / linkDist;
              var lineAlpha = closeness * (0.11 + (pa.boost + pb.boost) * 0.14);
              ctx.strokeStyle = isDark
                ? "rgba(255, 255, 255, " + lineAlpha.toFixed(3) + ")"
                : "rgba(32, 44, 156, " + lineAlpha.toFixed(3) + ")";
              ctx.lineWidth = 1;
              ctx.beginPath();
              ctx.moveTo(pa.x, pa.y);
              ctx.lineTo(pb.x, pb.y);
              ctx.stroke();

              // Travelling pulse node along the thread (like infolabs.ru knowledge graph!)
              var travelT = ((ts * 0.00022 + a * 0.31 + bIdx * 0.17) % 1);
              var nx = pa.x + ldx * travelT;
              var ny = pa.y + ldy * travelT;
              ctx.fillStyle = isDark
                ? "rgba(255, 138, 101, " + (closeness * 0.55).toFixed(3) + ")"
                : ((a + bIdx) % 2 === 0
                    ? "rgba(218, 65, 23, " + (closeness * 0.42).toFixed(3) + ")"
                    : "rgba(32, 44, 156, " + (closeness * 0.38).toFixed(3) + ")");
              ctx.beginPath();
              ctx.arc(nx, ny, 2.2, 0, Math.PI * 2);
              ctx.fill();
            }
          }
        }

        if (pointer.active) {
          for (var pIdx = 0; pIdx < pieces.length; pIdx++) {
            var pNode = pieces[pIdx];
            if (pNode.boost > 0.04) {
              ctx.strokeStyle = isDark
                ? "rgba(255, 138, 101, " + (pNode.boost * 0.30).toFixed(3) + ")"
                : "rgba(218, 65, 23, " + (pNode.boost * 0.24).toFixed(3) + ")";
              ctx.setLineDash([4, 5]);
              ctx.lineWidth = 1.1;
              ctx.beginPath();
              ctx.moveTo(pNode.x, pNode.y);
              ctx.lineTo(pointer.x, pointer.y);
              ctx.stroke();
              ctx.setLineDash([]);
            }
          }
        }

        // 4. Click wing-pulse ripples
        for (var rIdx = ripples.length - 1; rIdx >= 0; rIdx--) {
          var rp = ripples[rIdx];
          rp.r += 3.4;
          rp.alpha *= 0.962;
          if (rp.alpha < 0.015) {
            ripples.splice(rIdx, 1);
            continue;
          }
          ctx.strokeStyle = isDark
            ? "rgba(255, 255, 255, " + rp.alpha.toFixed(3) + ")"
            : "rgba(218, 65, 23, " + rp.alpha.toFixed(3) + ")";
          ctx.lineWidth = 1.4;
          ctx.beginPath();
          ctx.arc(rp.x, rp.y, rp.r, 0, Math.PI * 2);
          ctx.stroke();
        }

        // 5. Render interlocking Bezier puzzle pieces
        for (var k = 0; k < pieces.length; k++) {
          var tile = pieces[k];
          var cs = colorSet(tile.hue, tile.boost);
          drawPuzzlePiece(
            ctx,
            tile.x,
            tile.y,
            tile.s * (1 + tile.boost * 0.08),
            tile.rot,
            tile.tabs,
            cs.stroke,
            cs.fill,
            1.35 + tile.boost * 0.65
          );
        }

        rafId = window.requestAnimationFrame(render);
      }

      function syncRunState() {
        var shouldRun = inView && !document.hidden && isSensoryMotionAllowed();
        if (shouldRun && !running) {
          running = true;
          rafId = window.requestAnimationFrame(render);
        } else if (!shouldRun && running) {
          running = false;
          window.cancelAnimationFrame(rafId);
          ctx.clearRect(0, 0, width, height);
        }
      }

      resize();
      window.addEventListener("resize", resize, { passive: true });

      hostEl.addEventListener("pointermove", function (ev) {
        var rect = hostEl.getBoundingClientRect();
        pointer.x = ev.clientX - rect.left;
        pointer.y = ev.clientY - rect.top;
        pointer.active = true;
      }, { passive: true });

      hostEl.addEventListener("pointerleave", function () {
        pointer.active = false;
      });

      hostEl.addEventListener("click", function (ev) {
        if (!isSensoryMotionAllowed()) return;
        var rect = hostEl.getBoundingClientRect();
        ripples.push({
          x: ev.clientX - rect.left,
          y: ev.clientY - rect.top,
          r: 12,
          alpha: 0.36
        });
      });

      if ("IntersectionObserver" in window) {
        var io = new IntersectionObserver(function (entries) {
          inView = entries.some(function (e) { return e.isIntersecting; });
          syncRunState();
        }, { threshold: 0.02 });
        io.observe(hostEl);
      }

      document.addEventListener("visibilitychange", syncRunState);
      syncRunState();
      return { syncRunState: syncRunState };
    }

    var stages = [
      mountPuzzleWingStage(document.querySelector(".bb-hero"), "bb-hero__canvas", "light"),
      mountPuzzleWingStage(document.querySelector(".bb-manifesto"), "bb-manifesto__canvas", "dark")
    ];
    document.querySelectorAll(".mk-page-header").forEach(function (hdr) {
      stages.push(mountPuzzleWingStage(hdr, "mk-page-header__canvas", "inner"));
    });
    stages = stages.filter(Boolean);

    if (stages.length && "MutationObserver" in window) {
      var mo = new MutationObserver(function () {
        stages.forEach(function (st) { st.syncRunState(); });
      });
      mo.observe(root, {
        attributes: true,
        attributeFilter: ["data-bb-calm", "data-bb-theme"]
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initBluebirdUI);
  } else {
    initBluebirdUI();
  }
})();
