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
  // Live data helpers, shared by the F1 and WRC blocks.
  // ---------------------------------------------------------------------------

  // The JSON files carry a schema_version; this page understands version 1.
  // A newer version may rename or remove fields, so it is not read at all.
  const SUPPORTED_SCHEMA = 1;

  // Fetch one JSON file. Resolves to { data } or to { error }, where error is
  // "absent" (HTTP 404), "missing" (network error, other HTTP error or invalid
  // JSON) or "unsupported".
  async function loadJson(url) {
    try {
      // no-cache: the browser revalidates, so a new prediction shows at once.
      const response = await fetch(url, { cache: "no-cache" });
      if (!response.ok) {
        return { error: response.status === 404 ? "absent" : "missing" };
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

  // Fill one live block: an element with a status text, data-msg-* texts and a
  // <template>. Its file is loaded and `render` fills a copy of the template;
  // if anything goes wrong only this block shows a message. The error "empty"
  // means there is nothing to show yet.
  async function showLive(root, request, render) {
    const status = root.querySelector('[data-slot="status"]');
    status.textContent = root.dataset.msgLoading;
    const { data, error } = await request;
    if (error) {
      const { msgUnsupported, msgEmpty, msgError } = root.dataset;
      status.textContent = { unsupported: msgUnsupported, empty: msgEmpty }[error] ?? msgError;
      return;
    }
    try {
      const view = root.querySelector("template").content.cloneNode(true);
      await render(view, data, root);
      status.remove();
      root.append(view);
    } catch {
      // Valid JSON, but not in the shape this page expects.
      status.textContent = root.dataset.msgError;
    }
  }

  const slot = (view, name) => view.querySelector(`[data-slot="${name}"]`);

  // Fill a slot that starts hidden, and show it.
  function showSlot(view, name, message, values = {}) {
    const element = slot(view, name);
    fillMessage(element, message, values);
    element.hidden = false;
  }

  // Add a table row per item. Each <th data-col="key"> says which function in
  // `cells` makes the text of that column; the columns in `skip` are removed.
  function fillTable(table, items, cells, skip = []) {
    table.querySelectorAll("th").forEach((th) => {
      if (skip.includes(th.dataset.col)) {
        th.remove();
      }
    });
    const columns = [...table.querySelectorAll("th")];
    return items.map((item) => {
      const row = document.createElement("tr");
      for (const th of columns) {
        const td = document.createElement("td");
        td.textContent = cells[th.dataset.col](item);
        td.className = th.className;
        row.append(td);
      }
      table.querySelector("tbody").append(row);
      return row;
    });
  }

  // Show only the first items, with a button for the rest. The button stays
  // hidden when there is nothing more to show.
  function limitItems(button, items, limit, messages) {
    if (items.length <= limit) {
      return;
    }
    const update = (expanded) => {
      button.setAttribute("aria-expanded", String(expanded));
      button.textContent = expanded ? messages.msgShowLess : messages.msgShowAll.replace("{count}", items.length);
      items.slice(limit).forEach((item) => { item.hidden = !expanded; });
    };
    update(false);
    button.hidden = false;
    button.addEventListener("click", () => update(button.getAttribute("aria-expanded") !== "true"));
  }

  // A copy of the element in <template data-part="name">.
  const part = (root, name) => root.querySelector(`template[data-part="${name}"]`).content.cloneNode(true).firstElementChild;

  // One position score of a list line: the number in the slot and the mark on
  // the 0–100 track, both called `name`. Without a score there is no mark.
  function showScore(item, name, score, number) {
    const circle = item.querySelector(`[data-mark="${name}"]`);
    if (typeof score === "number") {
      slot(item, name).textContent = number.format(score);
      circle.setAttribute("cx", `${Math.min(Math.max(score, 0), 100)}%`);
    } else {
      slot(item, name).textContent = "–";
      circle.remove();
    }
  }

  // A list with a heading per season. The entries are in calendar order (oldest
  // first); the page shows the latest first. Returns the list items.
  function fillSeasons(view, root, entries, seasonOf, itemOf) {
    const items = [];
    let season = null;
    let list = null;
    for (const entry of [...entries].reverse()) {
      if (seasonOf(entry) !== season) {
        season = seasonOf(entry);
        const group = part(root, "season");
        fillMessage(slot(group, "season"), root.dataset.msgSeason, { season });
        list = group.querySelector(".race-list");
        view.querySelector(".race-seasons").append(group);
      }
      const item = itemOf(entry);
      list.append(item);
      items.push(item);
    }
    return items;
  }

  // ---------------------------------------------------------------------------
  // F1-Predictor page: the latest prediction, the Elo ranking and all scored
  // races. Contract: F1-Predictor's docs/usage.md, "JSON format".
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

  const driverName = (driver) => driver?.driver_code ?? driver?.driver_id ?? "–";
  const raceName = (race) => `${race.race_name} ${race.season}`;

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

  // The predicted order of one race. `results` maps a driver_id to the driver's
  // result, or is null before the race has been scored. Older predictions have
  // no odds; their columns are left out.
  function fillPrediction(table, drivers, results) {
    const hasOdds = drivers.some((driver) => typeof driver.win_probability === "number");
    const skip = [...(hasOdds ? [] : ["win", "podium", "top10"]), ...(results ? [] : ["result"])];
    const sorted = [...drivers].sort((a, b) => a.predicted_position - b.predicted_position);
    const rows = fillTable(table, sorted, {
      predicted: (driver) => `P${driver.predicted_position}`,
      driver: driverName,
      team: (driver) => teamName(driver.constructor_id),
      quali: (driver) => (Number.isInteger(driver.quali_position) ? `P${driver.quali_position}` : "–"),
      win: (driver) => percent(driver.win_probability),
      podium: (driver) => percent(driver.podium_probability),
      top10: (driver) => percent(driver.top10_probability),
      result: (driver) => resultText(results.get(driver.driver_id)),
    }, skip);
    rows.forEach((row, index) => row.classList.toggle("is-top", sorted[index].predicted_position <= 3));
    return { rows, hasOdds };
  }

  const byDriver = (drivers) => new Map((drivers ?? []).map((driver) => [driver.driver_id, driver]));

  function renderPrediction(view, prediction, history, root) {
    if (!isPrediction(prediction)) {
      throw new TypeError("Unexpected prediction format");
    }
    const messages = root.dataset;
    const { locale } = messages;
    const { race } = prediction;
    slot(view, "race").textContent = raceName(race);
    fillMessage(slot(view, "dates"), messages.msgDates, {
      race: timeElement(String(race.date), locale),
      predicted: timeElement(String(prediction.generated_at), locale),
    });
    if (prediction.result_known === true) {
      showSlot(view, "note", messages.msgRetrospective);
    }

    // The scored race in the history, if this race has been scored already.
    // Without a readable history the prediction still shows, without results.
    const races = Array.isArray(history?.races) ? history.races : [];
    const scored = races.find((entry) => entry.race?.season === race.season && entry.race?.round === race.round);
    const { rows, hasOdds } = fillPrediction(view.querySelector("table"), prediction.predictions, scored ? byDriver(scored.drivers) : null);
    slot(view, "odds").hidden = !hasOdds;
    limitItems(view.querySelector(".live-toggle"), rows, TOP_ROWS, messages);

    const model = scored?.scores?.prediction?.position_score;
    const quali = scored?.scores?.qualifying_position?.position_score;
    if (typeof model === "number" && typeof quali === "number") {
      const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 });
      showSlot(view, "score", messages.msgScore, { model: number.format(model), quali: number.format(quali) });
    }
  }

  function renderElo(view, elo, root) {
    const { locale, msgAfter } = root.dataset;
    const rating = new Intl.NumberFormat(locale, { maximumFractionDigits: 0, useGrouping: false });
    fillMessage(slot(view, "after"), msgAfter, {
      race: raceName(elo.after_race),
      date: timeElement(String(elo.after_race.date), locale),
    });
    const drivers = fillTable(view.querySelector("#f1-elo-drivers"), elo.drivers, {
      rank: (driver) => String(driver.rank),
      driver: driverName,
      team: (driver) => teamName(driver.constructor_id),
      driverRating: (driver) => rating.format(driver.driver_rating),
      teamRating: (driver) => rating.format(driver.team_rating),
      total: (driver) => rating.format(driver.strength),
    });
    limitItems(view.querySelector(".live-toggle"), drivers, TOP_ROWS, root.dataset);
    // constructor_id is the current name; `team` is the id of the team's oldest name.
    fillTable(view.querySelector("#f1-elo-teams"), elo.teams, {
      rank: (team) => String(team.rank),
      team: (team) => teamName(team.constructor_id),
      rating: (team) => rating.format(team.rating),
    });
  }

  // One line per race with both scores and whether the winner was right; it
  // opens to the full comparison.
  function raceItem(entry, root, number) {
    const messages = root.dataset;
    const item = part(root, "race");
    const { race, scores, drivers } = entry;
    slot(item, "race").textContent = race.race_name;
    slot(item, "date").append(timeElement(String(race.date), messages.locale));
    for (const [mark, key] of [["model", "prediction"], ["quali", "qualifying_position"]]) {
      showScore(item, mark, scores[key].position_score, number);
    }

    const predicted = drivers.find((driver) => driver.predicted_position === 1);
    const winner = drivers.find((driver) => driver.finish_position === 1);
    // A driver who was predicted but didn't start is not in this list. That is why
    // this doesn't use winner_hit: it then counts the next driver in the prediction.
    const winnerRight = predicted !== undefined && predicted === winner;
    slot(item, winnerRight ? "wrong" : "right").remove();
    let winnerText = messages.msgWinnerAbsent;
    if (predicted) {
      winnerText = winnerRight ? messages.msgWinnerRight : messages.msgWinnerWrong;
    }
    fillMessage(slot(item, "winner"), winnerText, { predicted: driverName(predicted), winner: driverName(winner) });
    fillMessage(slot(item, "hits"), messages.msgHits, {
      podium: scores.prediction.podium_overlap, top10: scores.prediction.top10_overlap,
    });
    const model = document.createElement("code");
    model.textContent = entry.model;
    fillMessage(slot(item, "made"), messages.msgMade, {
      date: timeElement(String(entry.prediction_generated_at), messages.locale), model,
    });
    item.querySelector(".table-scroll").setAttribute("aria-label", raceName(race));
    fillPrediction(item.querySelector("table"), drivers, byDriver(drivers));
    return item;
  }

  function renderRaces(view, history, root) {
    const messages = root.dataset;
    const number = new Intl.NumberFormat(messages.locale, { maximumFractionDigits: 1 });
    const model = history.summary.find((row) => row.model === "prediction");
    const quali = history.summary.find((row) => row.model === "qualifying_position");
    if (model?.races > 1) {
      showSlot(view, "summary", messages.msgSummary, {
        races: model.races, model: number.format(model.position_score), quali: number.format(quali.position_score),
      });
    }
    const items = fillSeasons(view, root, history.races, (entry) => entry.race.season,
      (entry) => raceItem(entry, root, number));
    limitItems(view.querySelector(".live-toggle"), items, TOP_ROWS, messages);
  }

  const f1Blocks = {
    prediction: document.querySelector('[data-f1="prediction"]'),
    elo: document.querySelector('[data-f1="elo"]'),
    races: document.querySelector('[data-f1="races"]'),
  };
  if (f1Blocks.prediction) {
    // Two blocks need the history, so it is requested once and shared.
    const history = loadJson(`${F1_DATA}prediction_history.json`);
    showLive(f1Blocks.prediction, loadJson(`${F1_DATA}predictions/latest.json`),
      async (view, prediction, root) => renderPrediction(view, prediction, (await history).data, root));
    showLive(f1Blocks.elo, loadJson(`${F1_DATA}elo_ratings.json`), renderElo);
    showLive(f1Blocks.races, history, renderRaces);
  }

  // ---------------------------------------------------------------------------
  // WRC-Predictor page: the latest prediction and all scored rallies.
  // Contract: WRC-Predictor's docs/usage.md, "Prediction files" and
  // "Prediction history".
  // ---------------------------------------------------------------------------

  const WRC_DATA = "/data/wrc/";

  // The baselines with a text of their own; another one gets msgRule.
  const WRC_RULES = new Map([["championship", "msgRuleChampionship"], ["current_order", "msgRuleCurrentOrder"]]);

  // Always one decimal, so the scores line up in a column.
  const scoreFormat = (locale) => new Intl.NumberFormat(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const rallyName = (event) => `${event.name} ${event.season}`;
  // A car without a driver name (null or empty) is shown by its number.
  const crewName = (car) => car.driver || `#${car.car_number}`;

  // The dates of a rally as one range ("21–24 January 2027"), or only the first
  // day while the last one is unknown.
  function rallyDates(event, locale) {
    if (!event.finish_date) {
      return timeElement(String(event.start_date), locale);
    }
    const day = (value) => new Date(`${value}T00:00:00Z`);
    return new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" })
      .formatRange(day(event.start_date), day(event.finish_date));
  }

  // Milliseconds as "9.9", "1:02.3" or "1:02:03.4", cut off after the tenths.
  // Counted in whole tenths, so there are no floating point artefacts.
  function stageTime(milliseconds, decimal, withMinutes = false) {
    const tenths = Math.floor(milliseconds / 100);
    const total = Math.floor(tenths / 10);
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor(total / 60) % 60;
    const two = (value) => String(value).padStart(2, "0");
    let text = String(total % 60);
    if (hours > 0) {
      text = `${hours}:${two(minutes)}:${two(total % 60)}`;
    } else if (minutes > 0 || withMinutes) {
      text = `${minutes}:${two(total % 60)}`;
    }
    return `${text}${decimal}${tenths % 10}`;
  }

  function isWrcPrediction(data) {
    const { event, model, cutoff, predictions } = data;
    const during = data.mode === "B";
    return Boolean(event) && typeof event.name === "string" && Number.isInteger(event.season)
      && typeof event.start_date === "string" && (during || data.mode === "A")
      && Number.isInteger(data.stages_completed)
      && Boolean(model) && typeof model.name === "string" && typeof model.kind === "string"
      && (!during || (Boolean(cutoff) && Number.isInteger(cutoff.stages_planned)
        && (typeof cutoff.stage_code === "string" || Number.isInteger(cutoff.stage_number))))
      && Array.isArray(predictions) && predictions.length > 0
      && predictions.every((car) => Number.isInteger(car.predicted_position) && (!during || typeof car.running === "boolean"));
  }

  // A result of the history: classified, not classified or not started.
  function rallyResult(result) {
    if (result?.status === "classified") {
      return `P${result.classified_rank}`;
    }
    return { not_classified: "DNF", not_started: "DNS" }[result?.status] ?? "–";
  }

  function renderWrcPrediction(view, prediction, history, root) {
    if (!isWrcPrediction(prediction)) {
      throw new TypeError("Unexpected prediction format");
    }
    const messages = root.dataset;
    const { locale } = messages;
    const { event, model, cutoff } = prediction;
    const during = prediction.mode === "B";
    slot(view, "rally").textContent = rallyName(event);
    fillMessage(slot(view, "dates"), during ? messages.msgDuring : messages.msgBefore, {
      dates: rallyDates(event, locale),
      predicted: timeElement(String(prediction.generated_at), locale),
      stage: during ? cutoff.stage_code ?? `SS${cutoff.stage_number}` : "",
      planned: during ? cutoff.stages_planned : "",
    });
    const name = document.createElement("code");
    name.textContent = model.name;
    const message = model.kind === "baseline" ? messages[WRC_RULES.get(model.name) ?? "msgRule"] : messages.msgModel;
    fillMessage(slot(view, "model"), message, { model: name });

    // This rally in the history, if it has been scored already. Without a
    // readable history the prediction still shows, without results.
    const events = Array.isArray(history?.events) ? history.events : [];
    const scored = events.find((entry) => entry.event?.event_id === event.event_id);
    const results = new Map((scored?.results ?? []).map((result) => [result.entry_id, result]));

    const number = scoreFormat(locale);
    const { value: decimal } = number.formatToParts(1.5).find(({ type }) => type === "decimal");
    const gapText = (gap) => {
      if (gap === 0) {
        return messages.msgLeader;
      }
      return typeof gap === "number" ? `+${stageTime(gap, decimal)}` : "–";
    };
    const statusText = (car) => {
      if (!car.running) {
        return messages.msgOut;
      }
      return car.rejoined ? messages.msgRejoined : messages.msgRunning;
    };
    const cars = [...prediction.predictions].sort((a, b) => a.predicted_position - b.predicted_position);
    const rows = fillTable(view.querySelector("table"), cars, {
      predicted: (car) => `P${car.predicted_position}`,
      driver: crewName,
      make: (car) => car.manufacturer ?? "–",
      now: (car) => (car.running && Number.isInteger(car.current_position) ? `P${car.current_position}` : "–"),
      gap: (car) => gapText(car.gap_to_leader_ms),
      status: statusText,
      shakedown: (car) => (typeof car.best_shakedown_ms === "number" ? stageTime(car.best_shakedown_ms, decimal, true) : "–"),
      result: (car) => rallyResult(results.get(car.entry_id)),
    }, [...(during ? [] : ["now", "gap", "status"]), ...(scored ? [] : ["result"])]);
    rows.forEach((row, index) => row.classList.toggle("is-top", cars[index].predicted_position <= 3));
    limitItems(view.querySelector(".live-toggle"), rows, TOP_ROWS, messages);
    slot(view, "legend").hidden = !(during && cars.some((car) => car.running && car.rejoined));

    const score = scored?.predictions?.find((row) => row.stages_completed === prediction.stages_completed)?.scores?.position_score;
    if (typeof score === "number") {
      showSlot(view, "score", messages.msgScore, { score: number.format(score) });
    }
  }

  function isRally(entry) {
    return Boolean(entry?.event) && typeof entry.event.name === "string" && Number.isInteger(entry.event.season)
      && Array.isArray(entry.results) && Array.isArray(entry.predictions);
  }

  // One line per rally with the score before the start and during the rally; it
  // opens to every saved prediction.
  function rallyItem(entry, root, number) {
    const messages = root.dataset;
    const item = part(root, "rally");
    const { event, results, predictions } = entry;
    const before = predictions.find((row) => row.mode === "A");
    slot(item, "rally").textContent = event.name;
    slot(item, "date").append(rallyDates(event, messages.locale));
    showScore(item, "before", before?.scores?.position_score, number);
    showScore(item, "during", entry.mode_b_mean?.position_score, number);

    // The badge is about the winner predicted before the start.
    if (before) {
      // Both badges are in the template: take out the one that isn't true.
      slot(item, before.scores.winner_hit === 1 ? "wrong" : "right").remove();
    } else {
      slot(item, "right").remove();
      slot(item, "wrong").remove();
    }

    const winner = results.find((result) => result.classified_rank === 1);
    if (winner) {
      fillMessage(slot(item, "winner"), messages.msgWinner, { winner: crewName(winner) });
    } else {
      slot(item, "winner").remove();
    }
    item.querySelector(".table-scroll").setAttribute("aria-label", rallyName(event));
    fillTable(item.querySelector("table"), [...predictions].sort((a, b) => a.stages_completed - b.stages_completed), {
      moment: (row) => (row.mode === "A" ? messages.msgBeforeStart : row.stage_code ?? "–"),
      distance: (row) => (typeof row.distance_share === "number" ? `${Math.round(row.distance_share * 100)}%` : "–"),
      model: (row) => row.model,
      score: (row) => (typeof row.scores.position_score === "number" ? number.format(row.scores.position_score) : "–"),
      winner: (row) => (row.scores.winner_hit === 1 ? messages.msgRight : messages.msgWrong),
      podium: (row) => messages.msgPodium.replace("{podium}", row.scores.podium_overlap),
    });
    return item;
  }

  function renderRallies(view, history, root) {
    const messages = root.dataset;
    if (!Array.isArray(history.events) || !history.events.every(isRally)) {
      throw new TypeError("Unexpected history format");
    }
    const number = scoreFormat(messages.locale);
    if (history.events.length > 1) {
      const average = (score) => (typeof score === "number" ? number.format(score) : "–");
      showSlot(view, "summary", messages.msgSummary, {
        before: average(history.summary.mode_a.position_score),
        during: average(history.summary.mode_b.position_score),
      });
    }
    const items = fillSeasons(view, root, history.events, (entry) => entry.event.season,
      (entry) => rallyItem(entry, root, number));
    limitItems(view.querySelector(".live-toggle"), items, TOP_ROWS, messages);
  }

  const wrcBlocks = {
    prediction: document.querySelector('[data-wrc="prediction"]'),
    rallies: document.querySelector('[data-wrc="rallies"]'),
  };
  if (wrcBlocks.prediction) {
    // Both blocks need the history, so it is requested once and shared.
    const history = loadJson(`${WRC_DATA}prediction_history.json`);
    const hasNoRallies = async () => {
      const events = (await history).data?.events;
      return Array.isArray(events) && events.length === 0;
    };
    // Before the first prediction there is no latest.json, and nothing is scored
    // yet. A missing file at any other time is an error.
    const latest = loadJson(`${WRC_DATA}predictions/latest.json`).then(async (result) => (
      result.error === "absent" && await hasNoRallies() ? { error: "empty" } : result));
    showLive(wrcBlocks.prediction, latest,
      async (view, prediction, root) => renderWrcPrediction(view, prediction, (await history).data, root));
    showLive(wrcBlocks.rallies, history.then(async (result) => (await hasNoRallies() ? { error: "empty" } : result)),
      renderRallies);
  }
})();
