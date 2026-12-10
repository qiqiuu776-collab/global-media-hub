/* Dashboard freshness display — the reading layer for ADR-012's four
   fields (generated_at, last_collected_at, data_age_days, stale).

   The BACKEND decides whether data is stale (hub/freshness.py, per-source
   thresholds); this file only renders the fact. It never recomputes a
   threshold, never turns a null into a zero, never presents an unknown
   as fresh, and never infers a collection from generated_at — that is
   the export's timestamp, not the data's.

   Pure functions, no DOM: node imports this file directly for the unit
   tests (tools/freshness-ui-test.mjs); the dashboard loads it before its
   own script. */
(function (root) {
  "use strict";

  var LABEL = {
    fresh: "Fresh",
    stale: "Stale",
    no_cycle: "No collection cycle",
    no_record: "No collection recorded",
    unknown: "Freshness unknown",
    unavailable: "Freshness unavailable"
  };

  /* The one status decision.
     - stale true/false is the backend's verdict and is trusted as-is —
       except a "false" with NO recorded time is self-contradictory and
       reads as unknown, not as fresh.
     - stale null with a null threshold is the draft queue's honest "this
       is a file view, there is no collection cycle behind it".
     - a payload carrying NONE of the fields (an empty or old projection)
       is unavailable — the projection simply has nothing to say.
     - anything else unexplained stays unknown. Never guessed. */
  function statusOf(p) {
    if (!p || typeof p !== "object") return "unavailable";
    if (!("stale" in p) && !("stale_threshold_hours" in p)) {
      return "unavailable";
    }
    if (p.stale === true) return "stale";
    if (p.stale === false) {
      if (p.last_collected_at === null || p.last_collected_at === undefined) {
        return "unknown";   // fresh needs a recorded time to be credible
      }
      return "fresh";
    }
    if (p.stale_threshold_hours === null) return "no_cycle";
    if (p.last_collected_at === null || p.last_collected_at === undefined) {
      return "no_record";
    }
    return "unknown";
  }

  function label(status) { return LABEL[status] || LABEL.unknown; }

  /* null means "nothing to show"; the string "unreadable timestamp"
     means the field exists but cannot be parsed — a stated condition. */
  function timeText(p) {
    if (!p || p.last_collected_at === null || p.last_collected_at === undefined) {
      return null;
    }
    if (typeof p.last_collected_at !== "string") return "unreadable timestamp";
    if (isNaN(Date.parse(p.last_collected_at))) return "unreadable timestamp";
    return p.last_collected_at.replace("T", " ")
      .replace(/[+-]\d\d:\d\d$/, "").replace(/Z$/, "");
  }

  /* The backend's data_age_days, formatted. null stays null — a missing
     age is never displayed as 0. A fraction of a day is said as such
     rather than rounded into a false precision. */
  function ageText(p) {
    if (!p) return null;
    var d = p.data_age_days;
    if (d === null || d === undefined || typeof d !== "number" || isNaN(d)) {
      return null;
    }
    if (d < 1) return "less than a day";
    return (Math.round(d * 10) / 10) + (d === 1 ? " day" : " days");
  }

  /* One honest sentence per status. */
  function detailOf(p) {
    var st = statusOf(p);
    if (st === "unavailable") return "the projection has no freshness fields";
    if (st === "no_cycle") return "a file view — there is no collection behind it";
    if (st === "no_record") return "no collection is recorded";
    if (st === "unknown") return "the recorded collection time cannot be read";
    var bits = [];
    var t = timeText(p);
    if (t && t !== "unreadable timestamp") bits.push("collected " + t);
    var age = ageText(p);
    if (age) bits.push(age + " old");
    if (t === "unreadable timestamp") bits.push("the recorded time cannot be read");
    return bits.join(" · ") || "the recorded collection time cannot be read";
  }

  root.DashFreshness = {
    statusOf: statusOf,
    label: label,
    timeText: timeText,
    ageText: ageText,
    detailOf: detailOf
  };
})(typeof window !== "undefined" ? window : globalThis);
