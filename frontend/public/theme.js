/* global document, localStorage, matchMedia */
// Applies the saved theme before the first paint; ThemeProvider.tsx keeps it afterwards.
(function () {
  var choice = null;
  try { choice = localStorage.getItem("ventureforge-theme"); } catch { /* storage is blocked */ }
  var light = choice === "light" || (choice !== "dark" && matchMedia("(prefers-color-scheme: light)").matches);
  document.documentElement.setAttribute("data-theme", light ? "light" : "dark");
})();
