/* A small consent banner for the fake sites. Configured on its script tag:
   data-tags    tracker script addresses, separated by spaces
   data-mode    gated (load after accept) | before (load until rejected) |
                ignore-reject (load after either button)
   data-reject  first | second (the layer that offers "Reject all")
   data-reopen  yes | no (a "Cookie settings" button stays after the choice) */
(function () {
  var config = document.currentScript.dataset;
  var loaded = false;

  function choice() {
    var found = document.cookie.match(/(?:^|; )consent=(\w+)/);
    return found ? found[1] : null;
  }
  function wanted() {
    if (config.mode === "before") return choice() !== "reject";
    if (config.mode === "ignore-reject") return choice() !== null;
    return choice() === "accept";
  }
  function load() {
    if (loaded || !wanted()) return;
    loaded = true;
    config.tags.split(" ").forEach(function (src) {
      var script = document.createElement("script");
      script.src = src;
      document.head.appendChild(script);
    });
  }
  function button(box, label, action) {
    var element = document.createElement("button");
    element.type = "button";
    element.textContent = label;
    element.addEventListener("click", action);
    box.appendChild(element);
  }
  function settings() {
    if (config.reopen === "no" || document.getElementById("cookie-settings")) return;
    var box = document.createElement("div");
    box.id = "cookie-settings";
    button(box, "Cookie settings", function () { box.remove(); banner(); });
    document.body.appendChild(box);
  }
  function banner() {
    var box = document.createElement("div");
    box.id = "consent-banner";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", "Cookie consent");
    box.innerHTML = "<p>We use cookies for analytics and advertising. " +
      '<a href="/privacy">Privacy notice</a></p>';
    function decide(value) {
      document.cookie = "consent=" + value + "; path=/; Secure; SameSite=Lax";
      box.remove();
      load();
      settings();
    }
    function accept() { button(box, "Accept all", function () { decide("accept"); }); }
    function reject() { button(box, "Reject all", function () { decide("reject"); }); }
    accept();
    if (config.reject === "second") {
      button(box, "Manage choices", function () {
        box.querySelectorAll("button").forEach(function (b) { b.remove(); });
        reject();
        accept();
      });
    } else {
      reject();
    }
    document.body.appendChild(box);
  }

  load();
  if (choice() === null) banner(); else settings();
})();
