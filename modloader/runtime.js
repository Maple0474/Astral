/* CZN ModLoader Runtime Header (prepended to bin/modloader.js) */
(function () {
  var G = typeof globalThis !== "undefined" ? globalThis : this;
  if (G.CznModLoader && G.CznModLoader.__initialized) return;

  var hooks = Object.create(null);
  var traps = Object.create(null);

  function log(modId, msg) {
    var line = "[" + modId + "] " + String(msg);
    try {
      if (typeof G._speedLog === "function") G._speedLog(line);
    } catch (_e) {}
  }

  function onGlobal(propName, cb) {
    if (typeof cb !== "function") return;
    if (!hooks[propName]) hooks[propName] = [];
    hooks[propName].push(cb);

    var pd = null;
    try { pd = Object.getOwnPropertyDescriptor(G, propName); } catch (_e) {}
    var cur = pd && "value" in pd ? pd.value : (!pd || !pd.get ? G[propName] : undefined);
    if (cur !== undefined) {
      try { cb(cur); } catch (_e2) {}
    }
    if (traps[propName]) return;
    traps[propName] = true;

    var hold = cur;
    var origGet = pd && pd.get;
    var origSet = pd && pd.set;
    try {
      Object.defineProperty(G, propName, {
        configurable: true,
        enumerable: !(pd && pd.enumerable === false),
        get: function () {
          return origGet ? origGet.call(G) : hold;
        },
        set: function (val) {
          hold = val;
          if (origSet) origSet.call(G, val);
          var list = hooks[propName] || [];
          for (var i = 0; i < list.length; i++) {
            try { list[i](val); } catch (_e3) {}
          }
        }
      });
    } catch (_e4) {}
  }

  G.__CZN_MOD_OPTIONS__ = G.__CZN_MOD_OPTIONS__ || Object.create(null);
  G.CznModLoader = {
    __initialized: true,
    version: "1.0.0",
    loaded: [],
    errors: [],
    log: log,
    onGlobal: onGlobal,
    error: function (modId, err) {
      var text = err && err.message ? err.message : String(err);
      this.errors.push({ id: modId, error: text });
      log("modloader", "ERROR in " + modId + ": " + text);
    }
  };
})();
