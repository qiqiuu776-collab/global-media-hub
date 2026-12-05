/* Global Media Hub — shared navigation behaviour
   Small, dependency-free. Handles three things:
     1. the mobile drawer on the public pages
     2. which nav item is active
     3. which dashboard sub-section is in view

   It never touches the dashboard's data rendering. */

(function () {
  "use strict";

  var page = document.body.getAttribute("data-page");

  /* ------------------------------------------------------- mobile drawer */

  var toggle = document.querySelector(".nav-toggle");
  var scrim = document.querySelector(".scrim");

  function closeNav() {
    document.body.classList.remove("nav-open");
    if (scrim) scrim.classList.remove("is-on");
  }

  if (toggle) {
    toggle.addEventListener("click", function () {
      var open = document.body.classList.toggle("nav-open");
      if (scrim) scrim.classList.toggle("is-on", open);
    });
  }
  if (scrim) scrim.addEventListener("click", closeNav);

  // Following a nav link on mobile should close the drawer behind it.
  document.querySelectorAll(".nav a[href]").forEach(function (a) {
    a.addEventListener("click", closeNav);
  });

  /* ------------------------------------------------------- active states */

  document.querySelectorAll("[data-nav]").forEach(function (a) {
    if (a.getAttribute("data-nav") === page) {
      a.classList.add("is-active");
      a.setAttribute("aria-current", "page");
    }
  });

  /* --------------------------------------- which sub-section is in view */

  var subLinks = Array.prototype.slice.call(
    document.querySelectorAll(".dash-nav a[data-section]")
  );

  if (subLinks.length) {
    var sections = subLinks.map(function (a) {
      var id = a.getAttribute("href").split("#")[1];
      return { link: a, id: id, node: id ? document.getElementById(id) : null };
    }).filter(function (s) { return s.node; });

    function markCurrent(id) {
      sections.forEach(function (s) {
        s.link.classList.toggle("is-current", s.id === id);
      });
    }

    // Which section is under the header? Measured by position, not by
    // intersection ratio — the sections have wildly different heights, so a
    // ratio comparison picks the wrong one.
    function update() {
      var line = 120; // just below the fixed header
      var current = null;
      sections.forEach(function (s) {
        if (s.node.getBoundingClientRect().top <= line) current = s.id;
      });
      if (window.innerHeight + window.scrollY >= document.body.scrollHeight - 4) {
        current = sections[sections.length - 1].id;
      }
      if (current) markCurrent(current);
    }

    var hash = location.hash.replace("#", "");
    if (hash && sections.some(function (s) { return s.id === hash; })) {
      markCurrent(hash);
    }

    var ticking = false;
    function onScroll() {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(function () { update(); ticking = false; });
    }

    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll, { passive: true });
    update();
  }
})();
