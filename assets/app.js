(function () {
  "use strict";
  var FA = "۰۱۲۳۴۵۶۷۸۹";
  function fa(n) { return String(n).replace(/\d/g, function (d) { return FA[d]; }); }
  var SM = ["حمل", "ثور", "جوزا", "سرطان", "اسد", "سنبله", "میزان", "عقرب", "قوس", "جدی", "دلو", "حوت"];
  var GM = ["جنوري", "فبروري", "مارچ", "اپرېل", "مۍ", "جون", "جولای", "اګست", "سپټمبر", "اکتوبر", "نومبر", "ډسمبر"];
  var WD = ["یکشنبه", "دوشنبه", "درېشنبه", "څلورشنبه", "پنجشنبه", "جمعه", "شنبه"]; // JS getUTCDay: Sunday=0
  function g2j(gy, gm, gd) {
    var gdm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
    var gy2 = gm > 2 ? gy + 1 : gy;
    var days = 355666 + 365 * gy + Math.floor((gy2 + 3) / 4) - Math.floor((gy2 + 99) / 100) + Math.floor((gy2 + 399) / 400) + gd + gdm[gm - 1];
    var jy = -1595 + 33 * Math.floor(days / 12053); days %= 12053;
    jy += 4 * Math.floor(days / 1461); days %= 1461;
    if (days > 365) { jy += Math.floor((days - 1) / 365); days = (days - 1) % 365; }
    var jm, jd;
    if (days < 186) { jm = 1 + Math.floor(days / 31); jd = 1 + days % 31; }
    else { jm = 7 + Math.floor((days - 186) / 30); jd = 1 + (days - 186) % 30; }
    return [jy, jm, jd];
  }
  // Today's date line, on Kabul time (UTC+4:30, no DST)
  var el = document.getElementById("today");
  if (el) {
    var k = new Date(Date.now() + 270 * 60000);
    var y = k.getUTCFullYear(), m = k.getUTCMonth() + 1, d = k.getUTCDate();
    var j = g2j(y, m, d);
    el.textContent = WD[k.getUTCDay()] + "، " + fa(j[2]) + " " + SM[j[1] - 1] + " " + fa(j[0]) + " ل – " + fa(d) + " " + GM[m - 1] + " " + fa(y) + " م";
  }
  // Copy link
  document.addEventListener("click", function (e) {
    var b = e.target.closest && e.target.closest(".s-copy");
    if (b) {
      var url = b.getAttribute("data-url"), tip = b.querySelector(".copied");
      var done = function () { if (tip) { tip.textContent = "لینک کاپي شو"; tip.classList.add("on"); setTimeout(function () { tip.classList.remove("on"); }, 1800); } };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(url).then(done, function () { legacy(url); done(); });
      else { legacy(url); done(); }
      return;
    }
    var y = e.target.closest && e.target.closest(".yt");
    if (y && !y.querySelector("iframe")) {
      var f = document.createElement("iframe");
      f.src = "https://www.youtube-nocookie.com/embed/" + y.getAttribute("data-yt") + "?autoplay=1&rel=0";
      f.allow = "accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture; fullscreen";
      f.allowFullscreen = true; f.title = "YouTube";
      y.innerHTML = ""; y.appendChild(f);
    }
  });
  function legacy(t) {
    var a = document.createElement("textarea"); a.value = t; a.setAttribute("readonly", "");
    a.style.position = "fixed"; a.style.opacity = "0"; document.body.appendChild(a); a.select();
    try { document.execCommand("copy"); } catch (x) {}
    document.body.removeChild(a);
  }
})();
