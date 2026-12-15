/* ==== SKINUNLOCKER-BEGIN 0.2.0-alpha ==== */
/* Experimental Strategy-2 SkinUnlocker:
 *   1. Probe mode (default): read-only runtime symbol, CMD enum, DB schema/condition, Account surface, and NetQuery protocol capture.
 *   2. Active mode: fail-closed outbound equip-RPC interception + ownership spoof + local JSON persistence.
 *   Coexists peacefully with SpeedMod and SkinRender via CznModLoader.onGlobal / chain-preserving traps.
 */
(function () {
  'use strict';

  var G = typeof globalThis !== 'undefined' ? globalThis : (typeof global !== 'undefined' ? global : this);
  if (G.__CZN_SKINUNLOCKER_INSTALLED__) return;
  G.__CZN_SKINUNLOCKER_INSTALLED__ = true;

  var MOD_ID = 'skinunlocker';
  var VERSION = '0.2.0-alpha';
  var CONFIG_FILE = 'skin_unlocker_config.json';
  var CATALOG_FILE = 'skin_unlocker_catalog.json';
  var SYMBOLS_FILE = 'skin_unlocker_symbols.json';
  var PROBE_LOG_FILE = 'skin_unlocker_probe.log';

  var SENSITIVE_KEY_RE = /(token|password|passwd|secret|session|cookie|auth|ticket|credential|private|key)/i;
  var GLOBAL_SYMBOL_RE = /(skin|costume|char|combatant|account|user|item|inven|lobby|card|net|query)/i;
  var TARGETED_GLOBAL_RE = /(skin|costume|condition|account|userdata|inventory|combatant|card_skin|cardskin)/i;
  var KEY_CLASS_RE = /^(Account|UserData|UserInfo|Condition|Skin|ItemManager|Inventory)/i;
  var SKIN_PACKET_RE = /^Packet_To[SC]_.*(Skin|Char|Card|Item|Lobby|Account|User)/i;
  var NET_WATCH_RE = /(skin|costume|char|combatant|card|equip|lobby|account|login|sync|item|inven|shop)/i;
  var SKIN_EQUIP_CMD_RE = /(?:skin|costume).*(?:equip|set|change|wear|apply|select|update|save|unequip|clear)|(?:equip|set|change|wear|apply|select|update|save|unequip|clear).*(?:skin|costume)/i;
  var OWNERSHIP_METHOD_RE = /^(has|is|check|getOwned|canEquip|isUnlocked).*Skin/i;
  var FN_PROTO_SKIP = { call: 1, apply: 1, bind: 1, toString: 1, constructor: 1 };

  var rawOpts = (G.__CZN_MOD_OPTIONS__ && G.__CZN_MOD_OPTIONS__[MOD_ID]) || {};
  var opts = {
    probe_mode: rawOpts.probe_mode !== undefined ? !!rawOpts.probe_mode : true,
    active_unlock: rawOpts.active_unlock !== undefined ? !!rawOpts.active_unlock : false,
    log_all_netquery: rawOpts.log_all_netquery !== undefined ? !!rawOpts.log_all_netquery : true
  };

  var state = {
    version: VERSION,
    opts: opts,
    writableDir: '',
    dbReady: false,
    mlReady: false,
    netRecvHooked: false,
    netSendHooked: false,
    sendHookTargets: [],
    activeArmed: false,
    failClosedTripped: false,
    failClosedReason: '',
    spoofedTargets: [],
    blockedCount: 0,
    hydratedFromSync: 0,
    catalogSummary: {},
    recentNet: [],
    lines: []
  };

  var catalog = {
    version: 2,
    generatedAt: 0,
    tables: {},
    skinById: {},
    charSkinsByChar: {},
    cardSkinById: {},
    cardSkinsByCard: {},
    skinConditionRows: {},
    skinItemRows: {}
  };

  var localCfg = {
    version: 1,
    charSkins: {},
    cardSkins: {},
    customRules: {
      blockCmdPatterns: [],
      ownershipTargets: []
    },
    updatedAt: 0
  };

  var refs = {
    fu: null,
    db: null,
    ml: null,
    netQueryMod: null,
    networkMod: null,
    resdbMod: null
  };

  function safeType(err) {
    try {
      return String(err && err.message ? err.message : (err && err.name ? err.name : err)).slice(0, 120);
    } catch (_e) {
      return 'unknown_err';
    }
  }

  function getFU() {
    if (refs.fu) return refs.fu;
    try {
      if (typeof cc !== 'undefined' && cc.FileUtils && typeof cc.FileUtils.getInstance === 'function') {
        refs.fu = cc.FileUtils.getInstance();
      }
    } catch (_e) {}
    return refs.fu;
  }

  function pickWritableDir() {
    if (state.writableDir) return state.writableDir;
    var fu = getFU();
    if (!fu || typeof fu.writeStringToFile !== 'function' || typeof fu.getStringFromFile !== 'function') {
      return '';
    }
    var candidates = [];
    try {
      var wp = String(fu.getWritablePath() || '');
      if (wp) {
        if (!/[\\/]$/.test(wp)) wp += '/';
        candidates.push(wp);
        var cur = wp.replace(/[\\/]+$/, '');
        for (var i = 0; i < 3; i++) {
          cur = cur.replace(/[\\/][^\\/]*$/, '');
          if (!cur) break;
          candidates.push(cur + '/');
        }
      }
    } catch (_e) {}
    candidates.push('./');

    var tok = 'SU_PROBE_' + Date.now();
    for (var j = 0; j < candidates.length; j++) {
      var dir = candidates[j];
      var probeFile = dir + 'skin_unlocker_probe.tmp';
      try {
        fu.writeStringToFile(tok, probeFile);
        var rd = String(fu.getStringFromFile(probeFile) || '');
        if (rd === tok) {
          state.writableDir = dir;
          return dir;
        }
      } catch (_e2) {}
    }
    return '';
  }

  function writeTextFile(name, content) {
    var fu = getFU();
    var dir = pickWritableDir();
    if (!fu || !dir) return false;
    try {
      fu.writeStringToFile(String(content), dir + name);
      return true;
    } catch (_e) {
      return false;
    }
  }

  function readTextFile(name) {
    var fu = getFU();
    var dir = pickWritableDir();
    if (!fu || !dir) return '';
    try {
      if (typeof fu.isFileExist === 'function' && !fu.isFileExist(dir + name)) return '';
      return String(fu.getStringFromFile(dir + name) || '');
    } catch (_e) {
      return '';
    }
  }

  function flushProbeLog() {
    if (!state.lines.length) return false;
    return writeTextFile(PROBE_LOG_FILE, state.lines.join('\r\n') + '\r\n');
  }

  function log(msg) {
    var text = String(msg);
    try {
      if (G.CznModLoader && typeof G.CznModLoader.log === 'function') {
        G.CznModLoader.log(MOD_ID, text);
      } else if (typeof G._speedLog === 'function') {
        G._speedLog('[' + MOD_ID + '] ' + text);
      }
    } catch (_e) {}
    state.lines.push(Math.round(Date.now() / 1000) + ' | ' + text);
    if (state.lines.length > 800) {
      state.lines = state.lines.slice(-600);
    }
    if (/^(READY|ACTIVE|FAIL-CLOSED|BLOCKED-LOCAL|SPOOF|DB |NET |ML |CFG |FATAL)/.test(text) || state.lines.length % 10 === 0) {
      flushProbeLog();
    }
  }

  function normalizeConfigObj(raw) {
    var src = raw && typeof raw === 'object' ? raw : {};
    var rules = src.customRules && typeof src.customRules === 'object' ? src.customRules : {};
    return {
      version: 1,
      charSkins: src.charSkins && typeof src.charSkins === 'object' ? src.charSkins : {},
      cardSkins: src.cardSkins && typeof src.cardSkins === 'object' ? src.cardSkins : {},
      customRules: {
        blockCmdPatterns: Array.isArray(rules.blockCmdPatterns) ? rules.blockCmdPatterns : [],
        ownershipTargets: Array.isArray(rules.ownershipTargets) ? rules.ownershipTargets : []
      },
      updatedAt: Number(src.updatedAt) || 0
    };
  }

  function saveConfig() {
    localCfg.updatedAt = Date.now();
    return writeTextFile(CONFIG_FILE, JSON.stringify(localCfg, null, 2));
  }

  function reloadConfig() {
    var txt = readTextFile(CONFIG_FILE);
    if (!txt) {
      localCfg = normalizeConfigObj(null);
      saveConfig();
      log('CFG initialized default ' + CONFIG_FILE);
      return localCfg;
    }
    try {
      localCfg = normalizeConfigObj(JSON.parse(txt));
      log('CFG loaded chars=' + Object.keys(localCfg.charSkins).length + ' cards=' + Object.keys(localCfg.cardSkins).length);
    } catch (e) {
      log('CFG parse failed (' + safeType(e) + '), keeping in-memory config');
    }
    return localCfg;
  }

  function clearLocal() {
    localCfg.charSkins = {};
    localCfg.cardSkins = {};
    saveConfig();
    log('CFG cleared local charSkins/cardSkins');
    return true;
  }

  function setCharSkin(charId, skinId) {
    if (charId === undefined || charId === null || charId === '') return false;
    var key = String(charId);
    if (skinId === undefined || skinId === null || skinId === '' || String(skinId) === '0') {
      delete localCfg.charSkins[key];
    } else {
      localCfg.charSkins[key] = String(skinId);
    }
    saveConfig();
    return true;
  }

  function setCardSkin(cardId, cardSkinId) {
    if (cardId === undefined || cardId === null || cardId === '') return false;
    var key = String(cardId);
    if (cardSkinId === undefined || cardSkinId === null || cardSkinId === '' || String(cardSkinId) === '0') {
      delete localCfg.cardSkins[key];
    } else {
      localCfg.cardSkins[key] = String(cardSkinId);
    }
    saveConfig();
    return true;
  }

  function redactValue(val, depth) {
    if (depth === undefined) depth = 0;
    if (val === null || val === undefined) return val;
    if (typeof val === 'string') return val.length > 160 ? val.slice(0, 160) + '...(' + val.length + ')' : val;
    if (typeof val === 'number' || typeof val === 'boolean') return val;
    if (typeof val === 'function') return '[Function]';
    if (depth >= 3) return Array.isArray(val) ? '[Array:' + val.length + ']' : '[Object]';
    if (Array.isArray(val)) {
      var arr = [];
      for (var i = 0; i < val.length && i < 16; i++) {
        arr.push(redactValue(val[i], depth + 1));
      }
      if (val.length > 16) arr.push('...+' + (val.length - 16));
      return arr;
    }
    if (typeof val === 'object') {
      var out = {};
      var ks = [];
      try { ks = Object.keys(val); } catch (_e) { return '[UnreadableObject]'; }
      for (var j = 0; j < ks.length && j < 32; j++) {
        var k = ks[j];
        if (SENSITIVE_KEY_RE.test(k)) {
          var sv = val[k];
          out[k] = '<redacted:' + (typeof sv === 'string' ? sv.length : typeof sv) + '>';
        } else {
          try {
            out[k] = redactValue(val[k], depth + 1);
          } catch (_e2) {
            out[k] = '[GetterErr]';
          }
        }
      }
      if (ks.length > 32) out.__truncatedKeys = ks.length - 32;
      return out;
    }
    return String(val);
  }

  function safeStringify(obj, maxLen) {
    var s = '';
    try {
      s = JSON.stringify(redactValue(obj, 0));
    } catch (e) {
      s = '"[stringify:' + safeType(e) + ']"';
    }
    if (maxLen && s.length > maxLen) return s.slice(0, maxLen) + '...';
    return s;
  }

  function recordNetEvent(entry) {
    state.recentNet.push(entry);
    if (state.recentNet.length > 120) state.recentNet.shift();
  }

  function isActiveAllowed() {
    return !opts.probe_mode && !!opts.active_unlock && state.netSendHooked && !state.failClosedTripped;
  }

  function onGlobalCompat(propName, cb) {
    if (G.CznModLoader && typeof G.CznModLoader.onGlobal === 'function') {
      G.CznModLoader.onGlobal(propName, cb);
      return;
    }
    var pd = null;
    try { pd = Object.getOwnPropertyDescriptor(G, propName); } catch (_e) {}
    var cur = pd && 'value' in pd ? pd.value : (!pd || !pd.get ? G[propName] : undefined);
    if (cur !== undefined) {
      try { cb(cur); } catch (_e2) {}
    }
    var hold = cur;
    var origGet = pd && pd.get;
    var origSet = pd && pd.set;
    try {
      Object.defineProperty(G, propName, {
        configurable: true,
        enumerable: !(pd && pd.enumerable === false),
        get: function () { return origGet ? origGet.call(G) : hold; },
        set: function (val) {
          hold = val;
          if (origSet) origSet.call(G, val);
          try { cb(val); } catch (_e3) {}
        }
      });
    } catch (_e4) {}
  }

  function collectMemberSurface(target, includeAll) {
    var methods = [];
    var props = [];
    var seen = {};
    var cur = target;
    var lv = 0;
    var maxM = includeAll ? 200 : 80;
    var maxP = includeAll ? 120 : 60;
    while (cur && lv < 4) {
      if (cur === Object.prototype || cur === Function.prototype) break;
      var names = [];
      try { names = Object.getOwnPropertyNames(cur); } catch (_e) { break; }
      for (var i = 0; i < names.length; i++) {
        var nm = names[i];
        if (seen[nm] || nm === '__proto__') continue;
        seen[nm] = 1;
        var valType = 'unknown';
        try {
          var d = Object.getOwnPropertyDescriptor(cur, nm);
          if (d && (d.get || d.set)) valType = 'accessor';
          else valType = typeof cur[nm];
        } catch (_e2) {
          valType = 'thrown';
        }
        if (valType === 'function') {
          if (methods.length < maxM) methods.push(nm);
        } else if (props.length < maxP) {
          props.push(nm + ':' + valType);
        }
      }
      try { cur = Object.getPrototypeOf(cur); } catch (_e3) { break; }
      lv++;
    }
    return { methods: methods, props: props };
  }

  function probeGlobal(keyword) {
    var re = keyword ? new RegExp(String(keyword), 'i') : GLOBAL_SYMBOL_RE;
    var hits = [];
    var keys = [];
    try { keys = Object.getOwnPropertyNames(G); } catch (_e) { return []; }
    for (var i = 0; i < keys.length; i++) {
      var k = keys[i];
      if (!re.test(k)) continue;
      var val;
      try { val = G[k]; } catch (_e2) { val = undefined; }
      var item = { name: k, type: typeof val };
      if (val && (typeof val === 'object' || typeof val === 'function')) {
        var surf = collectMemberSurface(val, false);
        item.methods = surf.methods.slice(0, 40);
        item.props = surf.props.slice(0, 25);
        if (typeof val === 'function' && val.prototype) {
          item.protoMethods = collectMemberSurface(val.prototype, false).methods.slice(0, 40);
        }
      }
      hits.push(item);
    }
    return hits;
  }

  function extractRowsFromDB(db, tableName) {
    var rows = [];
    try {
      if (typeof db.getAllRows === 'function') {
        var arr = db.getAllRows(tableName);
        if (Array.isArray(arr)) return arr;
      }
    } catch (_e) {}
    try {
      if (typeof db.forEachRow === 'function') {
        db.forEachRow(tableName, function (row, key) {
          if (row && typeof row === 'object') {
            rows.push(row);
          } else if (key !== undefined) {
            rows.push({ _key: key, _val: row });
          }
        });
        if (rows.length) return rows;
      }
    } catch (_e2) {}
    try {
      if (typeof db.getCache === 'function') {
        var cache = db.getCache(tableName);
        if (Array.isArray(cache)) return cache;
        if (cache && typeof cache === 'object') {
          var ks = Object.keys(cache);
          for (var i = 0; i < ks.length; i++) {
            rows.push(cache[ks[i]]);
          }
        }
      }
    } catch (_e3) {}
    return rows;
  }

  function filterSkinRelatedRows(rows) {
    var matched = [];
    for (var i = 0; i < rows.length; i++) {
      var row = rows[i];
      if (!row || typeof row !== 'object') continue;
      var hit = false;
      var ks = Object.keys(row);
      for (var j = 0; j < ks.length; j++) {
        var v = row[ks[j]];
        var sv = v === null || v === undefined ? '' : String(v);
        if (/item_skin|skin_owend|card_skin|99000\d\d|98000\d\d|98200\d\d/i.test(sv)) {
          hit = true;
          break;
        }
      }
      if (hit) {
        matched.push(redactValue(row, 0));
        if (matched.length >= 80) break;
      }
    }
    return matched;
  }

  function scanDBTables() {
    var db = refs.db;
    if (!db || state.dbReady) return;
    var targetTables = [
      'item_skin',
      'combatant_skin_model',
      'shop_skin',
      'card_skin',
      'item_card_skin',
      'card_skin_package',
      'char_base'
    ];

    var anyRows = false;
    var summary = {};
    catalog.generatedAt = Date.now();
    catalog.charSkinsByChar = {};
    catalog.cardSkinsByCard = {};

    for (var i = 0; i < targetTables.length; i++) {
      var tb = targetTables[i];
      var rows = extractRowsFromDB(db, tb);
      if (rows.length > 0) anyRows = true;
      summary[tb] = rows.length;

      var fields = [];
      var samples = [];
      for (var r = 0; r < rows.length && r < 3; r++) {
        var row = rows[r];
        if (row && typeof row === 'object') {
          var rks = Object.keys(row);
          for (var f = 0; f < rks.length; f++) {
            if (fields.indexOf(rks[f]) < 0) fields.push(rks[f]);
          }
          samples.push(redactValue(row, 0));
        }
      }
      catalog.tables[tb] = {
        count: rows.length,
        fields: fields,
        samples: samples
      };

      if (tb === 'item_skin' || tb === 'combatant_skin_model') {
        for (var idx = 0; idx < rows.length; idx++) {
          var srow = rows[idx];
          if (!srow || typeof srow !== 'object') continue;
          var sid = srow.id !== undefined ? srow.id : (srow.skin_id !== undefined ? srow.skin_id : srow.item_id);
          var cid = srow.link_char_base_id !== undefined ? srow.link_char_base_id : (srow.char_id !== undefined ? srow.char_id : (srow.combatant_id !== undefined ? srow.combatant_id : srow.target_id));
          if (sid !== undefined) catalog.skinById[String(sid)] = redactValue(srow, 0);
          if (cid !== undefined && sid !== undefined) {
            var ckey = String(cid);
            if (!catalog.charSkinsByChar[ckey]) catalog.charSkinsByChar[ckey] = [];
            if (catalog.charSkinsByChar[ckey].indexOf(String(sid)) < 0) {
              catalog.charSkinsByChar[ckey].push(String(sid));
            }
          }
        }
      } else if (tb === 'card_skin' || tb === 'item_card_skin') {
        for (var cidx = 0; cidx < rows.length; cidx++) {
          var crow = rows[cidx];
          if (!crow || typeof crow !== 'object') continue;
          var csid = crow.id !== undefined ? crow.id : crow.card_skin_id;
          var cardId = crow.link_char_base_id !== undefined ? crow.link_char_base_id : (crow.card_id !== undefined ? crow.card_id : crow.target_card_id);
          if (csid !== undefined) catalog.cardSkinById[String(csid)] = redactValue(crow, 0);
          if (cardId !== undefined && csid !== undefined) {
            var cardKey = String(cardId);
            if (!catalog.cardSkinsByCard[cardKey]) catalog.cardSkinsByCard[cardKey] = [];
            if (catalog.cardSkinsByCard[cardKey].indexOf(String(csid)) < 0) {
              catalog.cardSkinsByCard[cardKey].push(String(csid));
            }
          }
        }
      }
    }

    var condCandidates = ['condition_state', 'unlock_condition_state', 'condition', 'unlock_condition'];
    for (var ci = 0; ci < condCandidates.length; ci++) {
      var ctb = condCandidates[ci];
      var crows = extractRowsFromDB(db, ctb);
      if (crows.length > 0) {
        var cmatches = filterSkinRelatedRows(crows);
        catalog.skinConditionRows[ctb] = { total: crows.length, matchedCount: cmatches.length, matched: cmatches };
      }
    }

    var itemCandidates = ['item', 'item_base', 'item_etc', 'item_consumable', 'item_material'];
    for (var ii = 0; ii < itemCandidates.length; ii++) {
      var itb = itemCandidates[ii];
      var irows = extractRowsFromDB(db, itb);
      if (irows.length > 0) {
        var imatches = filterSkinRelatedRows(irows);
        catalog.skinItemRows[itb] = { total: irows.length, matchedCount: imatches.length, matched: imatches };
      }
    }

    if (!anyRows) return;
    state.dbReady = true;
    state.catalogSummary = summary;
    writeTextFile(CATALOG_FILE, JSON.stringify(catalog, null, 2));
    log('DB scanned skin tables: ' + JSON.stringify(summary) + ' charsIndexed=' + Object.keys(catalog.charSkinsByChar).length);
  }

  function extractEquipIntent(cmd, params) {
    var p = params && typeof params === 'object' ? params : {};
    var charId = p.char_id !== undefined ? p.char_id : (p.combatant_id !== undefined ? p.combatant_id : (p.character_id !== undefined ? p.character_id : (p.hero_id !== undefined ? p.hero_id : null)));
    var cardId = p.card_id !== undefined ? p.card_id : null;
    var skinId = p.skin_id !== undefined ? p.skin_id : (p.card_skin_id !== undefined ? p.card_skin_id : (p.costume_id !== undefined ? p.costume_id : (p.item_id !== undefined ? p.item_id : null)));
    if (cardId !== null && (String(cmd).indexOf('card') >= 0 || String(p.cmd || '').indexOf('card') >= 0 || p.card_skin_id !== undefined)) {
      return { kind: 'card', targetId: String(cardId), skinId: skinId !== null ? String(skinId) : '0' };
    }
    if (charId !== null) {
      return { kind: 'char', targetId: String(charId), skinId: skinId !== null ? String(skinId) : '0' };
    }
    return null;
  }

  function matchBlockedSkinCommand(cmd, params) {
    var c = String(cmd || '');
    var sub = params && params.cmd !== undefined ? String(params.cmd) : '';
    var combined = c + ':' + sub;
    if (SKIN_EQUIP_CMD_RE.test(c) || SKIN_EQUIP_CMD_RE.test(sub) || SKIN_EQUIP_CMD_RE.test(combined)) {
      return true;
    }
    var customList = (localCfg.customRules && localCfg.customRules.blockCmdPatterns) || [];
    for (var i = 0; i < customList.length; i++) {
      var pat = customList[i];
      if (!pat) continue;
      try {
        var re = new RegExp(String(pat), 'i');
        if (re.test(c) || re.test(sub) || re.test(combined)) return true;
      } catch (_e) {}
    }
    return false;
  }

  function buildFakeLocalResponse(intent) {
    var resp = {
      res: 'ok',
      local_skin_unlocker: true,
      timestamp: Math.floor(Date.now() / 1000),
      value: {}
    };
    if (intent && intent.kind === 'char') {
      resp.value.char_id = intent.targetId;
      resp.value.skin_id = intent.skinId;
    } else if (intent && intent.kind === 'card') {
      resp.value.card_id = intent.targetId;
      resp.value.card_skin_id = intent.skinId;
    }
    return resp;
  }

  function resolveFakeAsync(handleOrNull, args, resp) {
    try {
      for (var i = 0; i < args.length; i++) {
        if (typeof args[i] === 'function') {
          try {
            var fn = args[i];
            setTimeout(function () { try { fn(resp, true); } catch (_e) {} }, 0);
          } catch (_e2) {}
        }
      }
      if (handleOrNull && typeof handleOrNull.oncomplete === 'function') {
        setTimeout(function () {
          try { handleOrNull.oncomplete(resp, true); } catch (_e3) {}
        }, 0);
      }
    } catch (_e4) {}
    return Promise.resolve(resp);
  }

  function hydrateSyncPayload(resp) {
    if (!resp || typeof resp !== 'object') return;
    if (!isActiveAllowed()) return;
    var applied = 0;
    function walk(node, depth) {
      if (!node || typeof node !== 'object' || depth > 4) return;
      if (Array.isArray(node)) {
        for (var i = 0; i < node.length && i < 200; i++) {
          var item = node[i];
          if (item && typeof item === 'object') {
            var cid = item.char_id !== undefined ? item.char_id : item.combatant_id;
            if (cid !== undefined && localCfg.charSkins[String(cid)] !== undefined && ('skin_id' in item || 'equip_skin_id' in item)) {
              var want = localCfg.charSkins[String(cid)];
              if ('skin_id' in item) item.skin_id = isNaN(Number(want)) ? want : Number(want);
              if ('equip_skin_id' in item) item.equip_skin_id = isNaN(Number(want)) ? want : Number(want);
              applied++;
            }
            var cardId = item.card_id;
            if (cardId !== undefined && localCfg.cardSkins[String(cardId)] !== undefined && ('card_skin_id' in item || 'skin_id' in item)) {
              var wantCard = localCfg.cardSkins[String(cardId)];
              if ('card_skin_id' in item) item.card_skin_id = isNaN(Number(wantCard)) ? wantCard : Number(wantCard);
              if ('skin_id' in item) item.skin_id = isNaN(Number(wantCard)) ? wantCard : Number(wantCard);
              applied++;
            }
          }
        }
        return;
      }
      var ks = Object.keys(node);
      for (var j = 0; j < ks.length; j++) {
        var k = ks[j];
        if (k === 'charSkins' || k === 'local_skin_unlocker') continue;
        walk(node[k], depth + 1);
      }
    }
    try { walk(resp, 0); } catch (_e) {}
    if (applied > 0) {
      state.hydratedFromSync += applied;
      log('NET hydrated local skins into sync response: count=' + applied);
    }
  }

  function wrapOutboundMethod(hostObj, methodName, label) {
    if (!hostObj) return false;
    if (typeof hostObj === 'function' && FN_PROTO_SKIP[methodName]) return false;
    if (!Object.prototype.hasOwnProperty.call(hostObj, methodName)) return false;
    if (typeof hostObj[methodName] !== 'function') return false;
    var orig = hostObj[methodName];
    if (orig.__suSendHooked) return true;

    var wrapped = function () {
      var cmd = '';
      var params = null;
      var handle = (this && (this.cmd !== undefined || this.params !== undefined)) ? this : null;
      if (handle && handle.cmd !== undefined) {
        cmd = String(handle.cmd || '');
        params = handle.params || (arguments[0] && typeof arguments[0] === 'object' ? arguments[0] : null);
      } else if (typeof arguments[0] === 'string') {
        cmd = arguments[0];
        params = arguments[1] && typeof arguments[1] === 'object' ? arguments[1] : null;
      } else if (arguments[0] && typeof arguments[0] === 'object') {
        cmd = String(arguments[0].cmd || arguments[0].url || arguments[0].path || '');
        params = arguments[0].params || arguments[0];
      }

      var subCmd = params && params.cmd !== undefined ? String(params.cmd) : '';
      var shouldLog = opts.log_all_netquery || NET_WATCH_RE.test(cmd) || NET_WATCH_RE.test(subCmd);
      if (shouldLog && (cmd || subCmd)) {
        recordNetEvent({
          dir: 'OUT',
          ts: Date.now(),
          via: label,
          cmd: cmd,
          subCmd: subCmd,
          params: redactValue(params, 0)
        });
        if (NET_WATCH_RE.test(cmd) || NET_WATCH_RE.test(subCmd)) {
          log('NET OUT [' + label + '] cmd=' + cmd + (subCmd ? ' sub=' + subCmd : '') + ' params=' + safeStringify(params, 320));
        }
      }

      if (isActiveAllowed() && matchBlockedSkinCommand(cmd, params)) {
        var intent = extractEquipIntent(cmd, params);
        if (intent) {
          if (intent.kind === 'char') setCharSkin(intent.targetId, intent.skinId);
          else if (intent.kind === 'card') setCardSkin(intent.targetId, intent.skinId);
        }
        state.blockedCount++;
        var fakeResp = buildFakeLocalResponse(intent);
        log('BLOCKED-LOCAL [' + label + '] cmd=' + cmd + (subCmd ? ' sub=' + subCmd : '') + ' saved=' + safeStringify(intent, 140));
        return resolveFakeAsync(handle, arguments, fakeResp);
      }

      return orig.apply(this, arguments);
    };

    wrapped.__suSendHooked = true;
    try {
      hostObj[methodName] = wrapped;
      state.netSendHooked = true;
      if (state.sendHookTargets.indexOf(label) < 0) state.sendHookTargets.push(label);
      return true;
    } catch (e) {
      log('NET failed to wrap ' + label + ': ' + safeType(e));
      return false;
    }
  }

  function hookNetworkModules(netQueryMod, networkMod) {
    refs.netQueryMod = netQueryMod || refs.netQueryMod;
    refs.networkMod = networkMod || refs.networkMod;

    var NetQueryCls = (netQueryMod && netQueryMod.NetQuery) || G.NetQuery;
    var NetQueryHandle = (netQueryMod && netQueryMod.NetQueryHandle) || G.NetQueryHandle;
    var NetQueryRequester = (netQueryMod && netQueryMod.NetQueryRequester) || G.NetQueryRequester;
    var NetworkCls = (networkMod && networkMod.Network) || G.Network;

    if (NetQueryHandle && NetQueryHandle.prototype && typeof NetQueryHandle.prototype.oncomplete === 'function') {
      if (!NetQueryHandle.prototype.oncomplete.__suRecvHooked) {
        var origComplete = NetQueryHandle.prototype.oncomplete;
        var wrappedComplete = function (resp, isOk) {
          try {
            var cmd = this && this.cmd ? String(this.cmd) : '';
            var params = this && this.params ? this.params : null;
            var subCmd = params && params.cmd !== undefined ? String(params.cmd) : '';
            if (opts.log_all_netquery || NET_WATCH_RE.test(cmd) || NET_WATCH_RE.test(subCmd)) {
              recordNetEvent({
                dir: 'IN',
                ts: Date.now(),
                cmd: cmd,
                subCmd: subCmd,
                ok: !!isOk,
                res: resp && resp.res,
                keys: resp && typeof resp === 'object' ? Object.keys(resp).slice(0, 20) : []
              });
              if (NET_WATCH_RE.test(cmd) || NET_WATCH_RE.test(subCmd)) {
                log('NET IN cmd=' + cmd + (subCmd ? ' sub=' + subCmd : '') + ' ok=' + (!!isOk) + ' resp=' + safeStringify(resp, 320));
              }
            }
            hydrateSyncPayload(resp);
          } catch (_e) {}
          return origComplete.apply(this, arguments);
        };
        wrappedComplete.__suRecvHooked = true;
        NetQueryHandle.prototype.oncomplete = wrappedComplete;
        state.netRecvHooked = true;
      }
    }

    var sendNames = ['query', 'retryQuery', 'send', 'request', 'sendQuery', 'requestQuery', 'checkin', 'enqueue', 'push', 'exec', 'post'];
    var hosts = [
      { obj: NetQueryCls, prefix: 'NetQuery' },
      { obj: NetQueryCls && NetQueryCls.prototype, prefix: 'NetQuery.proto' },
      { obj: NetQueryRequester, prefix: 'NetQueryRequester' },
      { obj: NetQueryRequester && NetQueryRequester.prototype, prefix: 'NetQueryRequester.proto' },
      { obj: NetQueryHandle && NetQueryHandle.prototype, prefix: 'NetQueryHandle.proto' },
      { obj: NetworkCls, prefix: 'Network' },
      { obj: NetworkCls && NetworkCls.prototype, prefix: 'Network.proto' }
    ];
    for (var hi = 0; hi < hosts.length; hi++) {
      var h = hosts[hi];
      if (!h.obj) continue;
      for (var si = 0; si < sendNames.length; si++) {
        var sn = sendNames[si];
        wrapOutboundMethod(h.obj, sn, h.prefix + '.' + sn);
      }
    }

    log('NET hooks: recv=' + state.netRecvHooked + ' send=' + state.netSendHooked + ' targets=' + JSON.stringify(state.sendHookTargets));
  }

  function resolvePath(root, dotted) {
    if (!root || !dotted) return root;
    var parts = String(dotted).split('.');
    var cur = root;
    for (var i = 0; i < parts.length && cur; i++) {
      cur = cur[parts[i]];
    }
    return cur;
  }

  function spoofMethod(host, methodName, returnMode, label) {
    if (!host || typeof host[methodName] !== 'function') return false;
    var orig = host[methodName];
    if (orig.__suSpoofed) return true;
    var wrapped = function () {
      var res = orig.apply(this, arguments);
      if (!isActiveAllowed()) return res;
      if (returnMode === 'array_merge_skins') {
        var out = Array.isArray(res) ? res.slice() : [];
        var allIds = Object.keys(catalog.skinById);
        for (var i = 0; i < allIds.length; i++) {
          var sid = allIds[i];
          var val = isNaN(Number(sid)) ? sid : Number(sid);
          if (out.indexOf(val) < 0 && out.indexOf(sid) < 0) out.push(val);
        }
        return out;
      }
      if (returnMode === 'number_one') return 1;
      return true;
    };
    wrapped.__suSpoofed = true;
    try {
      host[methodName] = wrapped;
      if (state.spoofedTargets.indexOf(label) < 0) state.spoofedTargets.push(label);
      return true;
    } catch (e) {
      log('SPOOF failed ' + label + ': ' + safeType(e));
      return false;
    }
  }

  function armActiveOwnershipSpoofs() {
    if (opts.probe_mode || !opts.active_unlock) return;

    if (!state.netSendHooked) {
      state.failClosedTripped = true;
      state.failClosedReason = 'outbound network send entrypoint not hooked; refusing to spoof ownership';
      log('FAIL-CLOSED ' + state.failClosedReason);
      return;
    }

    state.activeArmed = true;

    var charUtil = G.CharacterUtil;
    if (charUtil && typeof charUtil === 'object') {
      if (typeof charUtil.getCardAnimation === 'function' && !charUtil.getCardAnimation.__suCardHooked) {
        var origCardAnim = charUtil.getCardAnimation;
        var wrappedCardAnim = function (cardId) {
          var v = origCardAnim.apply(this, arguments);
          if (v || !isActiveAllowed()) return v;
          try {
            if (refs.db && typeof refs.db.get === 'function') {
              var row = refs.db.get('card', String(cardId));
              if (row && row.spine_model && row.spine_model !== 'none') return 1;
            }
          } catch (_e) {}
          return v;
        };
        wrappedCardAnim.__suCardHooked = true;
        charUtil.getCardAnimation = wrappedCardAnim;
        state.spoofedTargets.push('CharacterUtil.getCardAnimation');
      }

      var surf = collectMemberSurface(charUtil, true);
      for (var i = 0; i < surf.methods.length; i++) {
        var m = surf.methods[i];
        if (OWNERSHIP_METHOD_RE.test(m)) {
          spoofMethod(charUtil, m, /^get/i.test(m) ? 'array_merge_skins' : 'bool_true', 'CharacterUtil.' + m);
        }
      }
    }

    var customTargets = (localCfg.customRules && localCfg.customRules.ownershipTargets) || [];
    for (var j = 0; j < customTargets.length; j++) {
      var rule = customTargets[j];
      if (!rule || !rule.global || !rule.method) continue;
      var base = G[rule.global];
      var host = rule.path ? resolvePath(base, rule.path) : base;
      if (host) {
        spoofMethod(host, rule.method, rule.returnMode || 'bool_true', rule.global + (rule.path ? '.' + rule.path : '') + '.' + rule.method);
      }
    }

    log('ACTIVE armed: spoofed=' + JSON.stringify(state.spoofedTargets));
  }

  function inspectMethodBodies(target, prefix, outMap) {
    if (!target || (typeof target !== 'object' && typeof target !== 'function')) return;
    var seen = {};
    var holders = [
      { obj: target, tag: prefix },
      { obj: typeof target === 'function' ? target.prototype : null, tag: prefix + '.prototype' }
    ];
    for (var hi = 0; hi < holders.length; hi++) {
      var h = holders[hi];
      if (!h.obj) continue;
      var names = [];
      try { names = Object.getOwnPropertyNames(h.obj); } catch (_e) { continue; }
      for (var i = 0; i < names.length; i++) {
        var nm = names[i];
        if (FN_PROTO_SKIP[nm] || seen[h.tag + '.' + nm]) continue;
        seen[h.tag + '.' + nm] = 1;
        var fn;
        try { fn = h.obj[nm]; } catch (_e2) { continue; }
        if (typeof fn !== 'function') continue;
        try {
          var body = Function.prototype.toString.call(fn);
          outMap[h.tag + '.' + nm] = body.length > 600 ? body.slice(0, 600) + '...(len=' + body.length + ')' : body;
        } catch (_e3) {}
      }
    }
  }

  function dumpSymbolSnapshot(ml, phaseTag) {
    var netQueryMod = refs.netQueryMod;
    var networkMod = refs.networkMod;
    var NetQueryCls = (netQueryMod && netQueryMod.NetQuery) || G.NetQuery;
    var NetQueryHandle = (netQueryMod && netQueryMod.NetQueryHandle) || G.NetQueryHandle;
    var NetQueryRequester = (netQueryMod && netQueryMod.NetQueryRequester) || G.NetQueryRequester;
    var NetworkCls = (networkMod && networkMod.Network) || G.Network;

    var cmdEnums = {};
    var targetedGlobals = [];
    var skinPackets = [];
    var keyMethodBodies = {};
    var accountSurface = {};

    var gKeys = [];
    try { gKeys = Object.getOwnPropertyNames(G); } catch (_e) {}

    for (var i = 0; i < gKeys.length; i++) {
      var k = gKeys[i];
      var val;
      try { val = G[k]; } catch (_e2) { continue; }

      if (k.indexOf('CMD_') === 0 && val && typeof val === 'object') {
        cmdEnums[k] = redactValue(val, 2);
      }

      if (SKIN_PACKET_RE.test(k)) {
        var pInfo = { name: k, type: typeof val };
        if (val && typeof val === 'function' && val.prototype) {
          pInfo.protoMethods = collectMemberSurface(val.prototype, true).methods;
          pInfo.protoProps = collectMemberSurface(val.prototype, true).props;
        }
        skinPackets.push(pInfo);
      }

      if (TARGETED_GLOBAL_RE.test(k)) {
        var item = { name: k, type: typeof val };
        if (val && (typeof val === 'object' || typeof val === 'function')) {
          var surf = collectMemberSurface(val, true);
          item.methods = surf.methods;
          item.props = surf.props;
          if (typeof val === 'function' && val.prototype) {
            var psurf = collectMemberSurface(val.prototype, true);
            item.protoMethods = psurf.methods;
            item.protoProps = psurf.props;
          }
        }
        targetedGlobals.push(item);
      }

      if (val && (typeof val === 'object' || typeof val === 'function')) {
        if (k === 'CombatantSkinUtil' || k === 'CardSkinUtil' || k === 'CharacterModel' || KEY_CLASS_RE.test(k)) {
          inspectMethodBodies(val, k, keyMethodBodies);
        }
      }

      if (/^(Account|UserData|UserInfo|UserManager)$/i.test(k) && val) {
        var inst = null;
        try {
          if (typeof val.getShared === 'function') inst = val.getShared();
          else if (typeof val.getInstance === 'function') inst = val.getInstance();
          else if (typeof val === 'object') inst = val;
        } catch (_e3) {}
        accountSurface[k] = {
          classSurface: collectMemberSurface(val, true),
          instanceSurface: inst ? collectMemberSurface(inst, true) : null,
          instanceSkinRelatedSample: inst ? redactValue(inst, 1) : null
        };
      }
    }

    var snapshot = {
      version: VERSION,
      phase: phaseTag || 'init',
      generatedAt: Date.now(),
      cmdEnums: cmdEnums,
      targetedGlobals: targetedGlobals,
      skinPackets: skinPackets,
      keyMethodBodies: keyMethodBodies,
      accountSurface: accountSurface,
      netQueryModKeys: netQueryMod ? Object.keys(netQueryMod) : [],
      networkModKeys: networkMod ? Object.keys(networkMod) : [],
      netQueryRequesterSurface: NetQueryRequester ? {
        own: collectMemberSurface(NetQueryRequester, true),
        proto: NetQueryRequester.prototype ? collectMemberSurface(NetQueryRequester.prototype, true) : null
      } : null,
      netQueryHandleProtoSurface: NetQueryHandle && NetQueryHandle.prototype ? collectMemberSurface(NetQueryHandle.prototype, true) : null,
      networkSurface: NetworkCls ? collectMemberSurface(NetworkCls, true) : null,
      networkProtoSurface: NetworkCls && NetworkCls.prototype ? collectMemberSurface(NetworkCls.prototype, true) : null
    };
    writeTextFile(SYMBOLS_FILE, JSON.stringify(snapshot, null, 2));
    log('ML symbols written (' + (phaseTag || 'init') + '): cmds=' + Object.keys(cmdEnums).length + ' targeted=' + targetedGlobals.length + ' packets=' + skinPackets.length);
  }

  async function loadGameModule(ml, relPath) {
    var candidates = ['../' + relPath, './' + relPath, relPath];
    for (var i = 0; i < candidates.length; i++) {
      try {
        var mod = await ml.loadModule(candidates[i]);
        if (mod) return mod;
      } catch (_e) {}
    }
    return null;
  }

  async function onModulesLoaded(ml) {
    if (!ml || typeof ml.loadModule !== 'function') return;
    state.mlReady = true;
    refs.ml = ml;

    var loaded = await Promise.all([
      loadGameModule(ml, 'framework/netquery.ts'),
      loadGameModule(ml, 'framework/network.ts'),
      loadGameModule(ml, 'data/resdb.ts')
    ]);
    var nqMod = loaded[0];
    var nwMod = loaded[1];
    var rdbMod = loaded[2];
    refs.resdbMod = rdbMod;

    if (rdbMod && rdbMod.GameResDB && !refs.db) {
      refs.db = rdbMod.GameResDB;
    }
    if (!refs.db && G.GameResDB) {
      refs.db = G.GameResDB;
    }
    if (refs.db) scanDBTables();

    hookNetworkModules(nqMod, nwMod);
    dumpSymbolSnapshot(ml, 'post_load');
    armActiveOwnershipSpoofs();
    flushProbeLog();

    setTimeout(function () {
      try {
        if (refs.db && !state.dbReady) scanDBTables();
        dumpSymbolSnapshot(ml, 'post_login_8s');
        flushProbeLog();
      } catch (_e) {}
    }, 8000);
  }

  function patchModuleLoader(ml) {
    if (!ml || ml.__suPatched) return;
    ml.__suPatched = true;
    refs.ml = ml;
    if (typeof ml.loadModules === 'function') {
      var origLoad = ml.loadModules;
      ml.loadModules = async function () {
        var res = await origLoad.apply(this, arguments);
        try { await onModulesLoaded(ml); } catch (e) { log('ML hook err: ' + safeType(e)); }
        return res;
      };
    } else {
      onModulesLoaded(ml);
    }
    log('ML trap patched');
  }

  function dumpAll() {
    if (refs.db) scanDBTables();
    if (refs.ml) dumpSymbolSnapshot(refs.ml, 'manual');
    var saved = saveConfig();
    var flushed = flushProbeLog();
    return { savedConfig: saved, flushedLog: flushed, dir: pickWritableDir() };
  }

  reloadConfig();

  onGlobalCompat('GameResDB', function (db) {
    if (!db) return;
    refs.db = db;
    scanDBTables();
  });

  onGlobalCompat('ModuleLoader', function (ml) {
    if (ml) patchModuleLoader(ml);
  });

  G.skinUnlocker = {
    status: function () {
      return {
        version: state.version,
        opts: state.opts,
        writableDir: state.writableDir,
        dbReady: state.dbReady,
        mlReady: state.mlReady,
        netRecvHooked: state.netRecvHooked,
        netSendHooked: state.netSendHooked,
        sendHookTargets: state.sendHookTargets,
        activeArmed: state.activeArmed,
        failClosedTripped: state.failClosedTripped,
        failClosedReason: state.failClosedReason,
        spoofedTargets: state.spoofedTargets,
        blockedCount: state.blockedCount,
        hydratedFromSync: state.hydratedFromSync,
        catalogSummary: state.catalogSummary,
        charSkins: localCfg.charSkins,
        cardSkins: localCfg.cardSkins
      };
    },
    dump: dumpAll,
    reloadConfig: reloadConfig,
    setCharSkin: setCharSkin,
    setCardSkin: setCardSkin,
    clearLocal: clearLocal,
    probeGlobal: probeGlobal,
    recentNet: function () { return state.recentNet.slice(); }
  };

  log('READY version=' + state.version + ' probe_mode=' + opts.probe_mode + ' active_unlock=' + opts.active_unlock + ' log_all=' + opts.log_all_netquery);
})();
/* ==== SKINUNLOCKER-END 0.2.0-alpha ==== */
