(function () {
  "use strict";
  var root = document.documentElement.getAttribute("data-root") || "";
  var q = document.getElementById("q"), out = document.getElementById("results"), cnt = document.getElementById("count");
  var data = null;
  function norm(s) {
    return String(s || "").toLowerCase()
      .replace(/[\u064B-\u065F\u0670\u200c\u200d]/g, "")
      .replace(/[يىۍېۀ]/g, "ی").replace(/[كګ]/g, "ک").replace(/[أإآٱ]/g, "ا").replace(/ة/g, "ه")
      .replace(/[۰-۹]/g, function (d) { return "۰۱۲۳۴۵۶۷۸۹".indexOf(d); })
      .replace(/\s+/g, " ").trim();
  }
  function esc(s) { return String(s || "").replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function render() {
    if (!data) return;
    var term = norm(q.value), words = term ? term.split(" ") : [];
    var res = data.items.filter(function (it) {
      if (!words.length) return true;
      var hay = it._n || (it._n = norm(it.t + " " + it.s + " " + it.l + " " + (data.cats[it.c] || "")));
      return words.every(function (w) { return hay.indexOf(w) !== -1; });
    }).slice(0, 60);
    cnt.textContent = words.length ? (res.length ? res.length + " پایلې" : "هېڅ پایله ونه موندل شوه") : "وروستي خبرونه";
    out.innerHTML = res.map(function (it) {
      var img = it.i ? (/^(https?:)?\/\//.test(it.i) ? it.i : root + it.i) : "";
      return '<article class="card"><a href="' + root + it.u + '"><div class="ph">' +
        (img ? '<img src="' + esc(img) + '" alt="" loading="lazy" referrerpolicy="no-referrer" width="800" height="450" onerror="this.remove()">' :
          '<img src="' + root + 'assets/logo-mark.webp" alt="" width="44" height="44">') +
        '</div><div class="card-b"><span class="kicker">' + esc(data.cats[it.c] || "") + '</span><h3>' + esc(it.t) +
        '</h3><time>' + esc(it.d) + '</time></div></a></article>';
    }).join("");
  }
  var p = new URLSearchParams(location.search).get("q");
  if (p) q.value = p;
  var t;
  q.addEventListener("input", function () {
    clearTimeout(t); t = setTimeout(function () {
      render();
      var u = new URL(location.href); if (q.value) u.searchParams.set("q", q.value); else u.searchParams.delete("q");
      history.replaceState(null, "", u);
    }, 150);
  });
  fetch(root + "data/index.json", { cache: "no-cache" }).then(function (r) { return r.json(); })
    .then(function (d) { data = d; render(); })
    .catch(function () { cnt.textContent = "لټون اوس نه کار کوي؛ وروسته بیا هڅه وکړئ."; });
})();
