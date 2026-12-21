// Entry point for the site's JavaScript. It is loaded with `defer`, so the DOM
// is ready when this runs. Enhance the page, never require JS to read it; the
// one exception is the live data widgets, which only exist to show that data.

(() => {
  "use strict";

  // Footer: show the current year.
  const year = document.getElementById("year");
  if (year) {
    year.textContent = String(new Date().getFullYear());
  }

  // ---------------------------------------------------------------------------
  // Live data helpers, shared by the F1 widget (and later the WRC widget).
  // ---------------------------------------------------------------------------

  // The JSON files carry a schema_version; this page understands version 1.
  // A newer version may rename or remove fields, so it is not read at all.
  const SUPPORTED_SCHEMA = 1;

  // Fetch one JSON file. Resolves to { data } or to { error }, where error is
  // "missing" (network error, HTTP error or invalid JSON) or "unsupported".
  async function loadJson(url) {
    try {
      // no-cache: the browser revalidates, so a new prediction shows at once.
      const response = await fetch(url, { cache: "no-cache" });
      if (!response.ok) {
        return { error: "missing" };
      }
      const data = await response.json();
      if (!data || typeof data !== "object") {
        return { error: "missing" };
      }
      if (data.schema_version !== SUPPORTED_SCHEMA) {
        return { error: "unsupported" };
      }
      return { data };
    } catch {
      return { error: "missing" };
    }
  }

  // Fill a message such as "Race on {race}" into an element. Values may be
  // strings or DOM nodes (for example a <time>). Text is never parsed as HTML.
  function fillMessage(element, message, values) {
    element.replaceChildren();
    for (const part of message.split(/(\{\w+\})/)) {
      const key = part.startsWith("{") ? part.slice(1, -1) : null;
      const value = key !== null && key in values ? values[key] : part;
      element.append(value instanceof Node ? value : String(value));
    }
  }

  // A <time> element for a date. A date-only value ("2026-12-06") is a
  // calendar day, so it is shown in UTC; a timestamp in the visitor's zone.
  function timeElement(value, locale) {
    const dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(value);
    const date = new Date(dateOnly ? `${value}T00:00:00Z` : value);
    const time = document.createElement("time");
    time.dateTime = value;
    time.textContent = Number.isNaN(date.getTime())
      ? value
      : new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: dateOnly ? "UTC" : undefined }).format(date);
    return time;
  }

  // ---------------------------------------------------------------------------
  // F1 widget: the latest prediction of F1-Predictor, with the result once the
  // race has been scored. Contract: F1-Predictor's docs/usage.md, "JSON format".
  // ---------------------------------------------------------------------------

  // Same origin as the site; the server keeps this folder up to date.
  const F1_DATA = "/data/f1/";
  const TOP_ROWS = 10;

  // Team names that do not follow from the id; the rest is prettified.
  const TEAM_NAMES = { rb: "RB", mclaren: "McLaren", alphatauri: "AlphaTauri" };

  function teamName(id) {
    if (typeof id !== "string") {
      return "–";
    }
    return TEAM_NAMES[id] ?? id.split("_").map((word) => word.charAt(0).toUpperCase() + word.slice(1)).join(" ");
  }

  function isPrediction(data) {
    const race = data.race;
    return Boolean(race) && typeof race.race_name === "string" && Number.isInteger(race.season)
      && Number.isInteger(race.round) && Array.isArray(data.predictions) && data.predictions.length > 0
      && data.predictions.every((row) => Number.isInteger(row.predicted_position));
  }

  // A chance (0–1) in whole percents, rounded half up, as F1-Predictor shows it.
  function percent(probability) {
    if (typeof probability !== "number") {
      return "–";
    }
    return probability < 0.005 ? "<1%" : `${Math.floor(probability * 100 + 0.5)}%`;
  }

  // The official result of one driver, by the rules of F1-Predictor's README.
  function resultText(driver) {
    if (!driver) {
      return "–";
    }
    const text = String(driver.position_text ?? "");
    if (["D", "E"].includes(text) || ["Disqualified", "Excluded"].includes(driver.status)) {
      return "DSQ";
    }
    if (/^\d+$/.test(text)) {
      return `P${text}`;
    }
    return { R: "DNF", W: "DNS" }[text] ?? (text || "–");
  }

  function cell(row, text, numeric) {
    const td = document.createElement("td");
    td.textContent = text;
    if (numeric) {
      td.className = "num";
    }
    row.append(td);
  }

  function renderF1(root, prediction, history) {
    const messages = root.dataset;
    const locale = messages.locale;
    const view = root.querySelector("template").content.cloneNode(true);
    const slot = (name) => view.querySelector(`[data-slot="${name}"]`);
    const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 });
    const race = prediction.race;

    slot("race").textContent = `${race.race_name} ${race.season}`;
    fillMessage(slot("dates"), messages.msgDates, {
      race: timeElement(String(race.date), locale),
      predicted: timeElement(String(prediction.generated_at), locale),
    });
    if (prediction.result_known === true) {
      slot("note").textContent = messages.msgRetrospective;
      slot("note").hidden = false;
    }

    // The scored race in the history, if this race has been scored already.
    const scored = (Array.isArray(history?.races) ? history.races : []).find((entry) => entry.race?.season === race.season && entry.race?.round === race.round);
    const results = new Map((Array.isArray(scored?.drivers) ? scored.drivers : []).map((driver) => [driver.driver_id, driver]));
    const hasOdds = prediction.predictions.some((row) => typeof row.win_probability === "number");
    if (!hasOdds) {
      view.querySelector('[data-col="win"]').remove();
    }
    if (!scored) {
      view.querySelector('[data-col="result"]').remove();
    }

    const rows = [...prediction.predictions].sort((a, b) => a.predicted_position - b.predicted_position);
    const tbody = view.querySelector("tbody");
    for (const [index, driver] of rows.entries()) {
      const row = document.createElement("tr");
      if (driver.predicted_position <= 3) {
        row.className = "is-top";
      }
      row.hidden = index >= TOP_ROWS;
      cell(row, String(driver.predicted_position), true);
      cell(row, driver.driver_code ?? driver.driver_id ?? "–");
      cell(row, teamName(driver.constructor_id));
      cell(row, Number.isInteger(driver.quali_position) ? `P${driver.quali_position}` : "–", true);
      if (hasOdds) {
        cell(row, percent(driver.win_probability), true);
      }
      if (scored) {
        cell(row, resultText(results.get(driver.driver_id)), true);
      }
      tbody.append(row);
    }

    // The button only exists when there are more drivers than the top rows.
    const toggle = view.querySelector(".live-toggle");
    if (rows.length > TOP_ROWS) {
      const label = (expanded) => (expanded ? messages.msgShowTop : messages.msgShowAll.replace("{count}", rows.length));
      toggle.textContent = label(false);
      toggle.hidden = false;
      toggle.addEventListener("click", () => {
        const expanded = toggle.getAttribute("aria-expanded") !== "true";
        toggle.setAttribute("aria-expanded", String(expanded));
        toggle.textContent = label(expanded);
        [...tbody.rows].slice(TOP_ROWS).forEach((row) => { row.hidden = !expanded; });
      });
    }

    // Position scores: this race, and all scored races so far.
    const model = scored?.scores?.prediction?.position_score;
    const quali = scored?.scores?.qualifying_position?.position_score;
    if (typeof model === "number" && typeof quali === "number") {
      fillMessage(slot("score"), messages.msgScore, { model: number.format(model), quali: number.format(quali) });
      slot("score").hidden = false;
    }
    const summary = Array.isArray(history?.summary) ? history.summary : [];
    const all = summary.find((row) => row.model === "prediction");
    const allQuali = summary.find((row) => row.model === "qualifying_position");
    if (all?.races > 1 && typeof all.position_score === "number" && typeof allQuali?.position_score === "number") {
      fillMessage(slot("summary"), messages.msgSummary, {
        races: all.races, model: number.format(all.position_score), quali: number.format(allQuali.position_score),
      });
      slot("summary").hidden = false;
    }

    root.querySelector('[data-slot="status"]').remove();
    root.append(view);
  }

  async function initF1(root) {
    const status = root.querySelector('[data-slot="status"]');
    status.textContent = root.dataset.msgLoading;
    const [prediction, history] = await Promise.all([
      loadJson(`${F1_DATA}predictions/latest.json`),
      loadJson(`${F1_DATA}prediction_history.json`),
    ]);
    if (prediction.error === "unsupported") {
      status.textContent = root.dataset.msgUnsupported;
    } else if (prediction.error || !isPrediction(prediction.data)) {
      status.textContent = root.dataset.msgError;
    } else {
      // Without a (readable) history the prediction still shows, without results.
      try {
        renderF1(root, prediction.data, history.data);
      } catch {
        // A file that passes the checks above but has an unexpected shape.
        status.textContent = root.dataset.msgError;
      }
    }
  }

  const f1Widget = document.querySelector("[data-f1-widget]");
  if (f1Widget) {
    initF1(f1Widget);
  }
})();
