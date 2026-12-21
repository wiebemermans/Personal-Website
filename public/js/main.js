// Entry point for the site's JavaScript. It is loaded with `defer`, so the DOM
// is ready when this runs. Enhance the page, never require JS to read it.

(() => {
  "use strict";

  // Footer: show the current year.
  const year = document.getElementById("year");
  if (year) {
    year.textContent = String(new Date().getFullYear());
  }
})();
