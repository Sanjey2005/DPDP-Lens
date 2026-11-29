document.cookie = "_ga=fake-cookie-value-do-not-store; path=/";
new Image().src = "https://{{analytics}}/collect?page=" + encodeURIComponent(location.pathname);
