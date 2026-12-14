// Aplica el tema guardado antes de pintar la página (script clásico, cargado en <head>).
(function () {
  var theme = "claro";
  try {
    var data = JSON.parse(window.localStorage.getItem("northwind.prefs") || "null");
    if (data && data.theme === "oscuro") theme = "oscuro";
  } catch (error) {
    theme = "claro";
  }
  document.documentElement.dataset.theme = theme;
})();
