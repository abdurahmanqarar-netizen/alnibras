/*!
 * Al-Nibras News Desk – publish.js
 * Publishes articles to the public site by editing data/articles.json in the
 * GitHub repo abdurahmanqarar-netizen/alnibras through the GitHub REST
 * contents API (CORS-enabled, works straight from the browser). The repo's
 * "Build site" Action then regenerates the static pages (~1 min), and GitHub
 * Pages serves them at https://alnibras.dpdns.org/.
 *
 * Load:   <script src="https://alnibras.dpdns.org/publish.js"></script>
 * Global: window.AlNibrasPublish   (also module.exports under CommonJS)
 *
 * Token:  a classic GitHub token with the public_repo scope, kept in this
 *         browser's localStorage. Create one here:
 *         https://github.com/settings/tokens/new?scopes=public_repo&description=Al-Nibras%20News%20Desk
 */
(function (global) {
  "use strict";

  var CFG = {
    owner: "abdurahmanqarar-netizen",
    repo: "alnibras",
    branch: "main",
    path: "data/articles.json",
    api: "https://api.github.com",
    site: "https://alnibras.dpdns.org",
    tokenKey: "alnibras_gh_token"
  };
  var TOKEN_URL = "https://github.com/settings/tokens/new?scopes=public_repo&description=Al-Nibras%20News%20Desk";
  var CATEGORIES = {
    afghanistan: "افغانستان", world: "نړۍ", politics: "سیاست", economy: "اقتصاد",
    sports: "ورزش", health: "روغتیا", tech: "ټکنالوژي", video: "وېډیو"
  };
  var DEFAULT_AUTHOR = "د النبراس خبریال";

  // ---------------------------------------------------------------- token
  function getToken() { try { return localStorage.getItem(CFG.tokenKey) || ""; } catch (e) { return ""; } }
  function setToken(t) { localStorage.setItem(CFG.tokenKey, String(t || "").trim()); }
  function clearToken() { localStorage.removeItem(CFG.tokenKey); }

  // ---------------------------------------------------------------- utf-8 base64
  function b64encode(str) {
    var bytes = new TextEncoder().encode(str), bin = "", CH = 0x8000;
    for (var i = 0; i < bytes.length; i += CH) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + CH));
    return btoa(bin);
  }
  function b64decode(b64) {
    var bin = atob(String(b64).replace(/\s/g, "")), bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder("utf-8").decode(bytes);
  }

  // ---------------------------------------------------------------- http
  function PublishError(message, status, detail) {
    var e = new Error(message); e.name = "PublishError"; e.status = status; e.detail = detail; return e;
  }
  function gh(method, url, body, token) {
    token = token || getToken();
    if (!token) return Promise.reject(PublishError("No GitHub token saved. Create one at " + TOKEN_URL, 401));
    var headers = {
      "Accept": "application/vnd.github+json",
      "Authorization": "Bearer " + token,
      "X-GitHub-Api-Version": "2022-11-28"
    };
    if (body) headers["Content-Type"] = "application/json";
    return fetch(url.indexOf("http") === 0 ? url : CFG.api + url, {
      method: method, headers: headers, body: body ? JSON.stringify(body) : undefined, cache: "no-store"
    }).then(function (r) {
      return r.text().then(function (t) {
        var j = null; try { j = t ? JSON.parse(t) : null; } catch (e) {}
        if (!r.ok) {
          var msg = (j && j.message) || ("HTTP " + r.status);
          if (r.status === 401) msg = "GitHub token is invalid or expired (" + msg + ")";
          if (r.status === 403 || r.status === 404) msg += " — the token needs the public_repo scope and push access to " + CFG.owner + "/" + CFG.repo;
          throw PublishError(msg, r.status, j);
        }
        return j;
      });
    });
  }
  function contentsUrl(path) {
    return "/repos/" + CFG.owner + "/" + CFG.repo + "/contents/" + path.split("/").map(encodeURIComponent).join("/");
  }
  function getFile(path, token) {
    return gh("GET", contentsUrl(path) + "?ref=" + encodeURIComponent(CFG.branch), null, token).then(function (j) {
      if (j && j.content) return { sha: j.sha, text: b64decode(j.content) };
      // files over 1 MB come without inline content: read the blob instead
      return gh("GET", "/repos/" + CFG.owner + "/" + CFG.repo + "/git/blobs/" + j.sha, null, token)
        .then(function (b) { return { sha: j.sha, text: b64decode(b.content) }; });
    });
  }
  function putFile(path, base64, message, sha, token) {
    var body = { message: message, content: base64, branch: CFG.branch };
    if (sha) body.sha = sha;
    return gh("PUT", contentsUrl(path), body, token);
  }
  function fileSha(path, token) {
    return gh("GET", contentsUrl(path) + "?ref=" + encodeURIComponent(CFG.branch), null, token)
      .then(function (j) { return j.sha; }, function (e) { if (e.status === 404) return null; throw e; });
  }

  // ---------------------------------------------------------------- articles
  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function kabulIso(d) {
    var k = new Date((d ? new Date(d) : new Date()).getTime() + 270 * 60000);
    return k.getUTCFullYear() + "-" + pad(k.getUTCMonth() + 1) + "-" + pad(k.getUTCDate()) + "T" +
      pad(k.getUTCHours()) + ":" + pad(k.getUTCMinutes()) + ":" + pad(k.getUTCSeconds()) + "+04:30";
  }
  function newId() { return Date.now().toString(36).slice(-6) + Math.random().toString(36).slice(2, 6); }
  function makeSlug(a) {
    var date = String(a.published || kabulIso()).slice(0, 10);
    var id = String(a.id || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || newId();
    return (date + "-" + id).slice(0, 80);
  }
  function articleUrl(a) { return CFG.site + "/a/" + a.slug + "/"; }

  /** Fill defaults and validate. Returns a clean copy. */
  function normalize(input, existing) {
    var a = Object.assign({}, existing || {}, input || {});
    var now = kabulIso();
    if (!a.title || !String(a.title).trim()) throw PublishError("Article needs a title", 400);
    a.title = String(a.title).trim();
    a.id = String(a.id || (existing && existing.id) || newId());
    a.published = a.published || (existing && existing.published) || now;
    a.updated = now;
    if (!a.slug || !/^[a-z0-9][a-z0-9-]{0,80}$/.test(a.slug)) a.slug = (existing && existing.slug) || makeSlug(a);
    if (!CATEGORIES[a.category]) a.category = "afghanistan";
    a.summary = String(a.summary || "").trim();
    a.body = String(a.body || "").replace(/\r\n/g, "\n");
    a.location = String(a.location || "").trim();
    a.image = String(a.image || "");
    a.video = String(a.video || "");
    a.source_name = String(a.source_name || "").trim();
    a.source_url = String(a.source_url || "").trim();
    a.author = String(a.author || "").trim() || DEFAULT_AUTHOR;
    a.breaking = !!a.breaking;
    a.important = !!a.important;
    a.status = a.status === "draft" ? "draft" : "published";
    return a;
  }

  /** Read the live article list. Resolves { articles: [...], sha }. */
  function listArticles(opts) {
    var token = opts && opts.token;
    return getFile(CFG.path, token).then(function (f) {
      var data = JSON.parse(f.text || "{}");
      return { articles: Array.isArray(data.articles) ? data.articles : [], sha: f.sha };
    }, function (e) {
      if (e.status === 404) return { articles: [], sha: null };
      throw e;
    });
  }

  // read-modify-write with retry on a concurrent edit (409/422 sha mismatch)
  function mutate(fn, message, token, tries) {
    tries = tries == null ? 3 : tries;
    return listArticles({ token: token }).then(function (cur) {
      var out = fn(cur.articles.slice());
      var json = JSON.stringify({ articles: out.articles }, null, 1) + "\n";
      return putFile(CFG.path, b64encode(json), message, cur.sha, token).then(function (res) {
        return { result: out.result, commit: res && res.commit };
      });
    }).catch(function (e) {
      if ((e.status === 409 || e.status === 422) && tries > 1) return mutate(fn, message, token, tries - 1);
      throw e;
    });
  }

  function findIndex(list, key) {
    key = String(key);
    for (var i = 0; i < list.length; i++) if (String(list[i].id) === key || list[i].slug === key) return i;
    return -1;
  }

  /** Shrink an image (File, Blob or data: URL) to a JPEG data: URL. */
  function compressImage(src, maxWidth, quality) {
    maxWidth = maxWidth || 1200; quality = quality || 0.8;
    return new Promise(function (resolve, reject) {
      var url = typeof src === "string" ? src : URL.createObjectURL(src);
      var img = new Image();
      img.onload = function () {
        var s = Math.min(1, maxWidth / img.naturalWidth), c = document.createElement("canvas");
        c.width = Math.round(img.naturalWidth * s); c.height = Math.round(img.naturalHeight * s);
        var x = c.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height);
        x.drawImage(img, 0, 0, c.width, c.height);
        if (typeof src !== "string") URL.revokeObjectURL(url);
        resolve(c.toDataURL("image/jpeg", quality));
      };
      img.onerror = function () { reject(PublishError("Could not read the image", 400)); };
      img.src = url;
    });
  }

  /** Upload a data: URL to images/<slug>.jpg (overwrites). Resolves the repo path. */
  function uploadImage(slug, dataUrl, opts) {
    var token = opts && opts.token;
    var m = /^data:([^;,]+)?(;base64)?,(.*)$/.exec(dataUrl || "");
    if (!m || !m[2]) return Promise.reject(PublishError("image must be a base64 data: URL", 400));
    var path = "images/" + slug + ".jpg";
    var go = function (b64) {
      return fileSha(path, token).then(function (sha) {
        return putFile(path, b64, "image: " + slug, sha, token);
      }).then(function () { return path; });
    };
    var mime = m[1] || "";
    if (/jpe?g/i.test(mime) || typeof document === "undefined") return go(m[3]);
    // re-encode PNG/WebP/etc as JPEG so the .jpg name is truthful and the file is small
    return compressImage(dataUrl).then(function (j) { return go(j.split(",")[1]); });
  }

  /**
   * Publish (create or replace) an article.
   * article: { id?, slug?, title, summary, body, category, location, image, video,
   *            source_name, source_url, author, published?, breaking, important, status? }
   * opts:    { imageDataUrl?: "data:image/...;base64,...", token?: "..." }
   * If article.image itself is a data: URL it is uploaded too.
   * Resolves { article, url, commit, created }.
   */
  function publish(article, opts) {
    opts = opts || {};
    var token = opts.token;
    var dataUrl = opts.imageDataUrl || (/^data:/.test(article && article.image || "") ? article.image : null);
    var draft = normalize(Object.assign({}, article, dataUrl ? { image: "" } : {}));
    var pre = dataUrl
      ? uploadImage(draft.slug, dataUrl, { token: token }).then(function (p) { draft.image = p; })
      : Promise.resolve();
    var created = false, saved = null;
    return pre.then(function () {
      return mutate(function (list) {
        var i = findIndex(list, draft.id);
        if (i < 0 && article && article.slug) i = findIndex(list, article.slug);
        saved = normalize(draft, i >= 0 ? list[i] : null);
        if (i >= 0) {
          if (!article.published) saved.published = list[i].published || saved.published;
          if (!opts.imageDataUrl && !article.image && list[i].image) saved.image = list[i].image;
          list[i] = saved;
        } else { created = true; list.unshift(saved); }
        return { articles: list, result: saved };
      }, (draft.status === "draft" ? "draft: " : "publish: ") + draft.title, token);
    }).then(function (r) {
      return { article: r.result, url: articleUrl(r.result), commit: r.commit, created: created };
    });
  }

  /** Hide an article from the site (keeps it in the file as status "draft"). */
  function unpublish(idOrSlug, opts) {
    var token = opts && opts.token;
    return mutate(function (list) {
      var i = findIndex(list, idOrSlug);
      if (i < 0) throw PublishError("Article not found: " + idOrSlug, 404);
      list[i] = Object.assign({}, list[i], { status: "draft", updated: kabulIso() });
      return { articles: list, result: list[i] };
    }, "unpublish: " + idOrSlug, token).then(function (r) { return { article: r.result, commit: r.commit }; });
  }

  /** Remove an article from the file entirely (and its uploaded image, if any). */
  function remove(idOrSlug, opts) {
    opts = opts || {};
    var token = opts.token, gone = null;
    return mutate(function (list) {
      var i = findIndex(list, idOrSlug);
      if (i < 0) throw PublishError("Article not found: " + idOrSlug, 404);
      gone = list.splice(i, 1)[0];
      return { articles: list, result: gone };
    }, "delete: " + idOrSlug, token).then(function (r) {
      var img = r.result && r.result.image;
      if (opts.keepImage || !img || !/^images\//.test(img)) return { article: r.result, commit: r.commit };
      return fileSha(img, token).then(function (sha) {
        if (!sha) return null;
        return gh("DELETE", contentsUrl(img), { message: "delete image: " + r.result.slug, sha: sha, branch: CFG.branch }, token);
      }).catch(function () { return null; }).then(function () { return { article: r.result, commit: r.commit }; });
    });
  }

  /** Check the token: resolves { login, canPush } or rejects. */
  function verifyToken(token) {
    return gh("GET", "/repos/" + CFG.owner + "/" + CFG.repo, null, token).then(function (j) {
      return { repo: j.full_name, canPush: !!(j.permissions && (j.permissions.push || j.permissions.admin)) };
    });
  }

  /** Latest "Build site" Action run, to show the desk when the page is live. */
  function buildStatus(opts) {
    return gh("GET", "/repos/" + CFG.owner + "/" + CFG.repo + "/actions/runs?per_page=1&branch=" + CFG.branch, null, opts && opts.token)
      .then(function (j) {
        var r = j && j.workflow_runs && j.workflow_runs[0];
        return r ? { status: r.status, conclusion: r.conclusion, url: r.html_url, created_at: r.created_at, title: r.display_title } : null;
      });
  }

  var API = {
    config: CFG, TOKEN_URL: TOKEN_URL, CATEGORIES: CATEGORIES,
    getToken: getToken, setToken: setToken, clearToken: clearToken, verifyToken: verifyToken,
    listArticles: listArticles, publish: publish, unpublish: unpublish, remove: remove,
    uploadImage: uploadImage, compressImage: compressImage, makeSlug: makeSlug, articleUrl: articleUrl,
    buildStatus: buildStatus, _b64encode: b64encode, _b64decode: b64decode
  };
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  global.AlNibrasPublish = API;
})(typeof window !== "undefined" ? window : globalThis);
