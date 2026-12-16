/* ==== SKINUNLOCKER-BEGIN 0.9.4-beta ==== */
/* Strategy-2 SkinUnlocker:
 *   1. Active mode (!probe_mode && active_unlock, default ON):
 *      - Fail-closed gate: requires Network.prototype.query + NetQueryHandle.prototype.oncomplete hooked.
 *      - Per-account persistence keyed by user_id in skin_unlocker_config.json (v2).
 *      - Injects synthetic ITEM_CHAR_SKIN / ITEM_CARD_SKIN ownership on item/get_item_list.
 *      - Excursion / Visit isolation: filters unowned skin-exclusive town_normal_visit rows and blocks unowned visit RPCs.
 *      - Intercepts character/set_char_skin & card_skin/(un)equip_card_skin RPCs locally (including vanilla unequip).
 *      - Fail-closed multiplay/battle payload scan: blocks multi_lobby/multi_battle/battle RPCs carrying unowned skin ids.
 *      - Foreign partner isolation: never applies local char/card skins to other players' lobby/battle objects or during MultiplaySkinUtil resolution.
 *      - Hydrates load/user equipped_skins & card_skin_equip_entities[char].equip_info and overrides CharacterModel / CombatantSkinUtil / CardSkinUtil.
 *      - Gates battle model overrides strictly to battle-capable skins (Deluxe/Special or model_data/<skin>.srcs).
 *   2. Probe mode (probe_mode=true): 100% read-only DB catalog, symbol, and NetQuery capture.
 */
(function () {
  'use strict';

  var G = typeof globalThis !== 'undefined' ? globalThis : (typeof global !== 'undefined' ? global : this);
  if (G.__CZN_SKINUNLOCKER_INSTALLED__) return;
  G.__CZN_SKINUNLOCKER_INSTALLED__ = true;

  var MOD_ID = 'skinunlocker';
  var VERSION = '0.9.4-beta';
  var CONFIG_FILE = 'skin_unlocker_config.json';
  var CATALOG_FILE = 'skin_unlocker_catalog.json';
  var SYMBOLS_FILE = 'skin_unlocker_symbols.json';
  var PROBE_LOG_FILE = 'skin_unlocker_probe.log';
  var AUDIT_FILE = 'skin_unlocker_messenger_audit.json';

  var SENSITIVE_KEY_RE = /(token|password|passwd|secret|session|cookie|auth|ticket|credential|private|key)/i;
  var GLOBAL_SYMBOL_RE = /(skin|costume|char|combatant|account|user|item|inven|lobby|card|net|query)/i;
  var TARGETED_GLOBAL_RE = /(skin|costume|condition|account|userdata|inventory|combatant|card_skin|cardskin)/i;
  var KEY_CLASS_RE = /^(Account|UserData|UserInfo|Condition|Skin|ItemManager|Inventory)/i;
  var SKIN_PACKET_RE = /^Packet_To[SC]_.*(Skin|Char|Card|Item|Lobby|Account|User)/i;
  var NET_WATCH_RE = /(skin|costume|char|combatant|card|equip|lobby|account|login|sync|item|inven|shop|load|user|town|visit|business_card|profile|sticker|style|savedata|bookmark|deco)/i;
  var SKIN_EQUIP_CMD_RE = /(?:skin|costume).*(?:equip|set|change|wear|apply|select|update|save|unequip|clear)|(?:equip|set|change|wear|apply|select|update|save|unequip|clear).*(?:skin|costume)/i;
  var READONLY_SUBCMD_RE = /^(get_list|get_item_list|lobby_update|history|gacha_run|get_state|get_visit_list|load_sort_setting|sync_mission|user|touch_to_start|client_resdb_override|load_town_hide_ids)$/i;
  var SKIN_PARAM_KEY_RE = /^(skin_id|combatant_skin_id|char_skin_id|card_skin_id|skin_model_id|model_id|costume_id)$/i;
  var CHAR_SKIN_FIELD_RE = /(skin_model|char_skin|skin_id|costume_id|equip_skin|skin)/i;
  var CHAR_PARENT_LOG_RE = /^(characters|enter_chars|stage_chars|chars|char_visits)$/i;
  var VISIT_SUBCMD_RE = /(visit|excursion|outing|story|messenger)/i;
  var OWNERSHIP_METHOD_RE = /^(has|is|check|getOwned|canEquip|isUnlocked).*Skin/i;
  var FN_PROTO_SKIP = { call: 1, apply: 1, bind: 1, toString: 1, constructor: 1 };
  var LOCKED_COND_SENTINEL = '__su_locked_unowned_skin__';
  var ASSET_TABLE_RE = /(portrait|profile|business_card|honor|outline|title|medal|lobby|emblem|avatar|frame|banner|visit|messenger|sticker|emoji|illust|cutin|background|bg|deco|style|savedata|bookmark|stamp|badge)/i;
  var EMBED_SKIN_TABLE_RE = /(portrait|profile|business_card|honor|outline|title|medal|avatar|frame|lobby|sticker|deco|style|savedata|bookmark|stamp|badge)/i;
  var PROFILE_WRITE_SUBCMD_RE = /^(set_profile_portrait|set_profile_outline|set_profile_title|update_profile_style|update_medal|update_representative_cards)$/i;
  var ITEM_STYLE_WRITE_SUBCMD_RE = /^(savedata_bookmark_style|style_bookmark_save|savedata_style_save|save_savedata_style|update_savedata_style|set_sticker|save_sticker|update_sticker)$/i;
  var CORE_SKIN_TABLES = {
    combatant_skin_model: 1,
    shop_skin: 1,
    item: 1,
    card_skin: 1,
    card_skin_package: 1,
    item_skin: 1,
    item_card_skin: 1,
    unlock_condition_state: 1,
    constant_meta: 1,
    char_base: 1
  };

  var rawOpts = (G.__CZN_MOD_OPTIONS__ && G.__CZN_MOD_OPTIONS__[MOD_ID]) || {};
  var opts = {
    probe_mode: rawOpts.probe_mode !== undefined ? !!rawOpts.probe_mode : false,
    active_unlock: rawOpts.active_unlock !== undefined ? !!rawOpts.active_unlock : true,
    log_all_netquery: rawOpts.log_all_netquery !== undefined ? !!rawOpts.log_all_netquery : false
  };

  function isVerboseLog() {
    return !!(opts.probe_mode || opts.log_all_netquery);
  }

  var state = {
    version: VERSION,
    opts: opts,
    writableDir: '',
    userId: '',
    dbReady: false,
    mlReady: false,
    netRecvHooked: false,
    netSendHooked: false,
    queryHooked: false,
    dbReadFilterHooked: false,
    sendHookTargets: [],
    activeArmed: false,
    failClosedTripped: false,
    failClosedReason: '',
    spoofedTargets: [],
    realOwnedSkinItems: [],
    realOwnedLookup: {},
    unownedSkinItemIds: [],
    skinExclusiveVisits: {},
    blockedVisitIds: {},
    blockedExcursionCount: 0,
    blockedAssetCount: 0,
    blockedMultiplayCount: 0,
    inForeignSkinResolveDepth: 0,
    foreignSkippedChars: 0,
    foreignSkippedContainers: 0,
    foreignSkinBypassCount: 0,
    loggedForeignSkip: {},
    loggedPartnerCallCounts: {},
    foreignCharIds: {},
    ownCharIds: {},
    loggedCardSkinCalls: {},
    filteredVisitRowCount: 0,
    filteredAssetRowCount: 0,
    seenAssetTables: {},
    dynamicSkinLinkedTables: {},
    skinLinkedAssetIndex: {},
    injectedSkinItemsCount: 0,
    blockedCount: 0,
    hydratedFromSync: 0,
    inSkinConfirmDepth: 0,
    inCardSkinEquipDepth: 0,
    lastConfirmTs: 0,
    inSkinPreviewDepth: 0,
    skinPreviewActive: false,
    skinPreviewCharId: '',
    skinPreviewSlotIndex: -1,
    loggedRealQueryRet: false,
    loggedLoadUserKeys: false,
    loggedCharParentKeys: {},
    discoveredCharSkinKeys: [],
    skippedBattleSkins: {},
    battleSkinCache: {},
    liveEquippedSkinsRef: null,
    serverEquippedSkins: {},
    liveCardSkinEntitiesRef: null,
    liveCharRefs: {},
    liveCharDefaults: {},
    uiContext: {
      charId: '',
      skinId: '',
      slotIndex: -1,
      sampledFields: false
    },
    loggedArgShapes: {},
    catalogSummary: {},
    recentNet: [],
    lines: []
  };

  var catalog = {
    version: 6,
    generatedAt: 0,
    tables: {},
    skinById: {},
    charSkinsByChar: {},
    cardSkinById: {},
    cardSkinsByCard: {},
    charSkinItemIds: {},
    skinToItemId: {},
    cardSkinItemIds: {},
    skinConditionRows: {},
    skinItemRows: {},
    skinExcursionRows: {}
  };

  var localCfg = {
    version: 2,
    users: {},
    charSkins: {},
    cardSkins: {},
    customRules: {
      blockCmdPatterns: [],
      ownershipTargets: []
    },
    legacy: null,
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

  function isObjOrFn(v) {
    return !!v && (typeof v === 'object' || typeof v === 'function');
  }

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
    if (state.lines.length > 8000) {
      state.lines = state.lines.slice(-6000);
    }
    if (/^(READY|ACTIVE|FAIL-CLOSED|BLOCKED-(LOCAL|EXCURSION|UNOWNED-ASSET)|SPOOF|DB |NET |UI |ML |CFG |FATAL)/.test(text) || state.lines.length % 10 === 0) {
      flushProbeLog();
    }
  }

  function isSkinValidForChar(charId, skinId) {
    var cid = String(charId || '').trim();
    var sid = String(skinId || '').trim();
    if (!cid || !sid) return false;
    var row = catalog.skinById[sid];
    if (row && row.link_char_base_id !== undefined && row.link_char_base_id !== null) {
      return String(row.link_char_base_id) === cid;
    }
    return sid.indexOf(cid + '_') === 0;
  }

  function sanitizeCharSkinsMap(rawMap) {
    var clean = {};
    if (!rawMap || typeof rawMap !== 'object' || Array.isArray(rawMap)) return clean;
    var cks = Object.keys(rawMap);
    for (var i = 0; i < cks.length; i++) {
      var k = cks[i];
      var v = rawMap[k];
      if (Number(k) >= 1000 && v && isSkinValidForChar(k, String(v))) clean[k] = String(v);
    }
    return clean;
  }

  function sanitizeCardSkinsMap(rawMap) {
    var clean = {};
    if (!rawMap || typeof rawMap !== 'object' || Array.isArray(rawMap)) return clean;
    var cks = Object.keys(rawMap);
    for (var i = 0; i < cks.length; i++) {
      var k = cks[i];
      var v = rawMap[k];
      if (k && v && String(v) !== '0') clean[String(k)] = String(v);
    }
    return clean;
  }

  function normalizeUserBucket(raw) {
    var src = raw && typeof raw === 'object' ? raw : {};
    return {
      charSkins: sanitizeCharSkinsMap(src.charSkins),
      cardSkins: sanitizeCardSkinsMap(src.cardSkins),
      updatedAt: Number(src.updatedAt) || 0
    };
  }

  function normalizeConfigObj(raw) {
    var src = raw && typeof raw === 'object' ? raw : {};
    var rules = src.customRules && typeof src.customRules === 'object' ? src.customRules : {};
    var users = {};
    var legacy = null;

    if (src.users && typeof src.users === 'object' && !Array.isArray(src.users)) {
      var uids = Object.keys(src.users);
      for (var i = 0; i < uids.length; i++) {
        var uid = String(uids[i]).trim();
        if (!uid) continue;
        users[uid] = normalizeUserBucket(src.users[uid]);
      }
      if (src.legacy && typeof src.legacy === 'object') {
        legacy = {
          charSkins: sanitizeCharSkinsMap(src.legacy.charSkins),
          cardSkins: sanitizeCardSkinsMap(src.legacy.cardSkins)
        };
      }
    } else {
      var legacyChars = sanitizeCharSkinsMap(src.charSkins);
      var legacyCards = sanitizeCardSkinsMap(src.cardSkins);
      if (Object.keys(legacyChars).length > 0 || Object.keys(legacyCards).length > 0) {
        legacy = { charSkins: legacyChars, cardSkins: legacyCards };
      }
    }

    return {
      version: 2,
      users: users,
      charSkins: {},
      cardSkins: {},
      customRules: {
        blockCmdPatterns: Array.isArray(rules.blockCmdPatterns) ? rules.blockCmdPatterns : [],
        ownershipTargets: Array.isArray(rules.ownershipTargets) ? rules.ownershipTargets : []
      },
      legacy: legacy,
      updatedAt: Number(src.updatedAt) || 0
    };
  }

  function ensureUserBucket(uid) {
    var key = String(uid || '').trim();
    if (!key) return null;
    if (!localCfg.users[key] || typeof localCfg.users[key] !== 'object') {
      localCfg.users[key] = { charSkins: {}, cardSkins: {}, updatedAt: 0 };
    }
    return localCfg.users[key];
  }

  function bindActiveUser(uid) {
    var key = String(uid || '').trim();
    if (!key || key === '0') return false;
    var prevUid = state.userId;
    if (prevUid === key && localCfg.users[key] && localCfg.charSkins === localCfg.users[key].charSkins && localCfg.cardSkins === localCfg.users[key].cardSkins) {
      return false;
    }
    if (prevUid && prevUid !== key) {
      state.liveCharRefs = {};
      state.liveCharDefaults = {};
      state.serverEquippedSkins = {};
      state.liveEquippedSkinsRef = null;
      state.liveCardSkinEntitiesRef = null;
      state.realOwnedSkinItems = [];
      state.realOwnedLookup = {};
      state.blockedVisitIds = {};
      state.loggedLoadUserKeys = false;
      state.loggedCharParentKeys = {};
    }
    state.userId = key;
    var bucket = ensureUserBucket(key);
    localCfg.charSkins = bucket.charSkins;
    localCfg.cardSkins = bucket.cardSkins;
    log('CFG bound userId=' + key + ' chars=' + Object.keys(bucket.charSkins).length + ' cards=' + Object.keys(bucket.cardSkins).length);
    return true;
  }

  function saveConfig() {
    var now = Date.now();
    localCfg.updatedAt = now;
    if (state.userId && localCfg.users[state.userId]) {
      localCfg.users[state.userId].updatedAt = now;
    }
    var payload = {
      version: 2,
      users: localCfg.users,
      customRules: localCfg.customRules,
      updatedAt: now
    };
    if (localCfg.legacy) {
      payload.legacy = localCfg.legacy;
    }
    return writeTextFile(CONFIG_FILE, JSON.stringify(payload, null, 2));
  }

  function reloadConfig() {
    var txt = readTextFile(CONFIG_FILE);
    if (!txt) {
      localCfg = normalizeConfigObj(null);
      if (state.userId) {
        var b0 = ensureUserBucket(state.userId);
        localCfg.charSkins = b0.charSkins;
        localCfg.cardSkins = b0.cardSkins;
      }
      saveConfig();
      log('CFG initialized default ' + CONFIG_FILE + ' (v2 per-user)');
      return localCfg;
    }
    try {
      var parsed = JSON.parse(txt);
      var wasV1 = !(parsed && parsed.users && typeof parsed.users === 'object');
      localCfg = normalizeConfigObj(parsed);
      if (state.userId) {
        var b = ensureUserBucket(state.userId);
        localCfg.charSkins = b.charSkins;
        localCfg.cardSkins = b.cardSkins;
      }
      log('CFG loaded users=' + Object.keys(localCfg.users).length + (wasV1 ? ' (upgraded v1->v2)' : ''));
      if (wasV1) saveConfig();
    } catch (e) {
      log('CFG parse failed (' + safeType(e) + '), keeping in-memory config');
    }
    return localCfg;
  }

  function clearLocal() {
    if (state.userId && localCfg.users[state.userId]) {
      localCfg.users[state.userId].charSkins = {};
      localCfg.users[state.userId].cardSkins = {};
      localCfg.charSkins = localCfg.users[state.userId].charSkins;
      localCfg.cardSkins = localCfg.users[state.userId].cardSkins;
    } else {
      localCfg.charSkins = {};
      localCfg.cardSkins = {};
    }
    if (state.liveEquippedSkinsRef && typeof state.liveEquippedSkinsRef === 'object') {
      var eqKeys = Object.keys(state.liveEquippedSkinsRef);
      for (var ei = 0; ei < eqKeys.length; ei++) {
        var ek = eqKeys[ei];
        if (state.serverEquippedSkins && Object.prototype.hasOwnProperty.call(state.serverEquippedSkins, ek)) {
          state.liveEquippedSkinsRef[ek] = state.serverEquippedSkins[ek];
        } else {
          delete state.liveEquippedSkinsRef[ek];
        }
      }
    }
    saveConfig();
    var cids = Object.keys(state.liveCharRefs);
    for (var i = 0; i < cids.length; i++) {
      applyLocalCharSkinToLiveObjects(cids[i], '', '');
    }
    log('CFG cleared local charSkins/cardSkins for userId=' + (state.userId || 'unbound'));
    return true;
  }

  function findCharSkinFields(obj) {
    var found = [];
    if (!obj || typeof obj !== 'object') return found;
    var ks = Object.keys(obj);
    for (var i = 0; i < ks.length; i++) {
      var k = ks[i];
      if (/card_skin|skin_item/i.test(k)) continue;
      if (CHAR_SKIN_FIELD_RE.test(k)) found.push(k);
    }
    return found;
  }

  function isForeignCharObject(obj) {
    if (!obj || typeof obj !== 'object') return false;
    if (Object.prototype.hasOwnProperty.call(obj, 'is_own')) {
      var v = obj.is_own;
      if (v === false || v === 0 || v === '0' || v === 'false' || v === 'FALSE') return true;
    }
    if (obj.user_id !== undefined && obj.user_id !== null && state.userId && String(obj.user_id) !== String(state.userId)) {
      return true;
    }
    return false;
  }

  function isForeignContainerKey(key) {
    return /^(peer_lobby|peer|partner|partners|participants|other_players|other_users|other_members)$/i.test(String(key || ''));
  }

  function normalizeCharId(raw) {
    if (raw === undefined || raw === null) return '';
    if (typeof raw === 'object') {
      raw = raw.res_id !== undefined ? raw.res_id : (raw.char_res_id !== undefined ? raw.char_res_id : (raw.char_id !== undefined ? raw.char_id : raw.character_id));
    }
    if (raw === undefined || raw === null) return '';
    var s = String(raw).trim();
    if (!s || isNaN(Number(s)) || Number(s) < 1000) return '';
    return s;
  }

  function markForeignCharId(raw) {
    var cid = normalizeCharId(raw);
    if (cid) state.foreignCharIds[cid] = (state.foreignCharIds[cid] || 0) + 1;
  }

  function markOwnCharId(raw) {
    var cid = normalizeCharId(raw);
    if (cid) state.ownCharIds[cid] = true;
  }

  function isForeignOnlyCharId(raw) {
    var cid = normalizeCharId(raw);
    return !!(cid && state.foreignCharIds[cid] && !state.ownCharIds[cid]);
  }

  function isPartnerCallStack() {
    try {
      var st = String((new Error()).stack || '');
      return /(multiplay|partner|peer_lobby|peerprofile|peer_info|other_player)/i.test(st);
    } catch (_e) {
      return false;
    }
  }

  function lookupConfiguredCardSkin(cardId) {
    var cid = String(cardId || '').trim();
    if (!cid) return '';
    if (Object.prototype.hasOwnProperty.call(localCfg.cardSkins, cid) && localCfg.cardSkins[cid]) {
      return String(localCfg.cardSkins[cid]);
    }
    return '';
  }

  function toggleLbkCardId(cardId) {
    var cid = String(cardId || '').trim();
    if (!cid) return '';
    if (/_lbk$/i.test(cid)) return cid.replace(/_lbk$/i, '');
    return cid + '_lbk';
  }

  function resolveLocalCardSkin(cardId) {
    var cid = String(cardId || '').trim();
    if (!cid) return '';
    var exact = lookupConfiguredCardSkin(cid);
    if (exact) return exact;
    var hasMut = /_mut\d+(?:_rsp\d+)*$/i.test(cid);
    var sparkBase = cid.replace(/(?:_rsp\d+)+$/i, '');
    if (sparkBase !== cid) {
      var sparkSkin = lookupConfiguredCardSkin(sparkBase);
      if (sparkSkin) return sparkSkin;
      if (!hasMut && !/_mut\d+$/i.test(sparkBase)) {
        var sparkLbkSkin = lookupConfiguredCardSkin(toggleLbkCardId(sparkBase));
        if (sparkLbkSkin) return sparkLbkSkin;
      }
      return '';
    }
    if (hasMut) return '';
    var lbkSkin = lookupConfiguredCardSkin(toggleLbkCardId(cid));
    if (lbkSkin) return lbkSkin;
    return '';
  }

  function collectForeignCharIdsFromNode(node, depth) {
    if (!node || typeof node !== 'object' || depth > 6) return;
    if (Array.isArray(node)) {
      for (var i = 0; i < node.length && i < 300; i++) collectForeignCharIdsFromNode(node[i], depth + 1);
      return;
    }
    var cid = normalizeCharId(node);
    if (cid) markForeignCharId(cid);
    var ks = Object.keys(node);
    for (var j = 0; j < ks.length && j < 120; j++) {
      var v = node[ks[j]];
      if (v && typeof v === 'object') collectForeignCharIdsFromNode(v, depth + 1);
    }
  }

  function applyLocalCharSkinToLiveObjects(charId, skinId, rawParamVal) {
    var key = String(charId);
    var list = state.liveCharRefs[key];
    if (!list || !list.length) return 0;
    var defs = state.liveCharDefaults[key] || {};
    var count = 0;
    for (var i = 0; i < list.length; i++) {
      var obj = list[i];
      if (!obj || typeof obj !== 'object') continue;
      if (isForeignCharObject(obj)) continue;
      var fields = findCharSkinFields(obj);
      if (skinId) {
        if (fields.indexOf('skin_model_id') < 0) {
          obj.skin_model_id = String(skinId);
          count++;
        }
        for (var fi = 0; fi < fields.length; fi++) {
          obj[fields[fi]] = String(skinId);
          count++;
        }
      } else {
        for (var ri = 0; ri < fields.length; ri++) {
          var f = fields[ri];
          if (Object.prototype.hasOwnProperty.call(defs, f)) {
            if (defs[f] === undefined) delete obj[f];
            else obj[f] = defs[f];
          } else if (rawParamVal !== undefined) {
            obj[f] = rawParamVal;
          } else {
            delete obj[f];
          }
          count++;
        }
      }
    }
    return count;
  }

  function isUnequipValue(charId, skinId) {
    if (skinId === undefined || skinId === null) return true;
    var val = String(skinId).trim();
    return !val || val === '0' || val === 'none' || val === 'default' || val === String(charId);
  }

  function setCharSkin(charId, skinId, rawParamVal) {
    if (charId === undefined || charId === null || charId === '') return false;
    var key = String(charId);
    if (isNaN(Number(key)) || Number(key) < 1000) return false;
    if (isUnequipValue(key, skinId)) {
      delete localCfg.charSkins[key];
      if (state.liveEquippedSkinsRef && typeof state.liveEquippedSkinsRef === 'object') {
        delete state.liveEquippedSkinsRef[key];
      }
      applyLocalCharSkinToLiveObjects(key, '', rawParamVal);
    } else {
      var cleanVal = String(skinId).trim();
      if (!isSkinValidForChar(key, cleanVal)) {
        log('CFG rejected mismatched skin ' + cleanVal + ' for char ' + key);
        return false;
      }
      localCfg.charSkins[key] = cleanVal;
      if (state.liveEquippedSkinsRef && typeof state.liveEquippedSkinsRef === 'object') {
        state.liveEquippedSkinsRef[key] = cleanVal;
      }
      applyLocalCharSkinToLiveObjects(key, cleanVal, rawParamVal);
    }
    saveConfig();
    return true;
  }

  function resolveCardSkinCharBaseId(cardSkinId) {
    var sid = String(cardSkinId || '').trim();
    if (!sid) return '';
    var row = catalog.cardSkinById[sid];
    if (!row && refs.db && typeof refs.db.get === 'function') {
      try {
        row = refs.db.get('card_skin', isNaN(Number(sid)) ? sid : Number(sid));
      } catch (_e) {}
    }
    if (row && row.link_char_base_id !== undefined && row.link_char_base_id !== null) {
      return String(row.link_char_base_id);
    }
    return '';
  }

  function syncCardSkinToLiveEntities(cardId, cardSkinId) {
    var entities = state.liveCardSkinEntitiesRef;
    if (!entities || typeof entities !== 'object') return false;
    var key = String(cardId || '').trim();
    if (!key) return false;
    var val = cardSkinId === undefined || cardSkinId === null ? '' : String(cardSkinId).trim();

    if (!val || val === '0' || val === 'none' || val === 'default') {
      var eKeys = Object.keys(entities);
      var removed = false;
      for (var i = 0; i < eKeys.length; i++) {
        var ent = entities[eKeys[i]];
        if (ent && typeof ent === 'object' && ent.equip_info && typeof ent.equip_info === 'object') {
          if (Object.prototype.hasOwnProperty.call(ent.equip_info, key)) {
            delete ent.equip_info[key];
            removed = true;
          }
        }
      }
      return removed;
    }

    var charBaseId = resolveCardSkinCharBaseId(val);
    if (!charBaseId) return false;
    var targetEnt = entities[charBaseId];
    if (!targetEnt || typeof targetEnt !== 'object') {
      targetEnt = {
        user_id: state.userId || '0',
        char_base_id: isNaN(Number(charBaseId)) ? charBaseId : Number(charBaseId),
        equip_info: {},
        version: 0
      };
      entities[charBaseId] = targetEnt;
    }
    if (!targetEnt.equip_info || typeof targetEnt.equip_info !== 'object') {
      targetEnt.equip_info = {};
    }
    targetEnt.equip_info[key] = isNaN(Number(val)) ? val : Number(val);
    return true;
  }

  function setCardSkin(cardId, cardSkinId) {
    if (cardId === undefined || cardId === null || cardId === '') return false;
    var key = String(cardId);
    var val = cardSkinId === undefined || cardSkinId === null ? '' : String(cardSkinId).trim();
    if (!val || val === '0' || val === 'none' || val === 'default') {
      delete localCfg.cardSkins[key];
      syncCardSkinToLiveEntities(key, '');
    } else {
      localCfg.cardSkins[key] = val;
      syncCardSkinToLiveEntities(key, val);
    }
    saveConfig();
    return true;
  }

  function hasBattleModelForSkin(skinId) {
    var sid = String(skinId || '').trim();
    if (!sid) return false;
    if (Object.prototype.hasOwnProperty.call(state.battleSkinCache, sid)) {
      return state.battleSkinCache[sid];
    }

    var capable = false;
    var row = catalog.skinById[sid];
    if (row) {
      var rar = String(row.rarity || '');
      if (rar === 'RARITY_DELUXE' || rar === 'RARITY_SPECIAL' || row.sandbox_show === 'YES') {
        capable = true;
      }
    }

    if (!capable) {
      var cu = G.CombatantSkinUtil;
      try {
        if (cu && typeof cu.isDeluxe === 'function' && cu.isDeluxe(sid)) capable = true;
        else if (cu && typeof cu.isSpecial === 'function' && cu.isSpecial(sid)) capable = true;
      } catch (_e) {}
    }

    if (!capable) {
      var fu = getFU();
      if (fu && typeof fu.isFileExist === 'function') {
        try {
          if (fu.isFileExist('model_data/' + sid + '.srcs')) capable = true;
        } catch (_e2) {}
      }
    }

    state.battleSkinCache[sid] = capable;
    return capable;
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
    return !opts.probe_mode && !!opts.active_unlock && state.queryHooked && state.netRecvHooked && !state.failClosedTripped;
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
      if (isObjOrFn(val)) {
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

  function findSkinRefInRow(row) {
    if (!row || typeof row !== 'object') return null;
    var ks = Object.keys(row);
    var skinItemId = '';
    var condId = '';
    var skinModelId = '';
    var charId = '';
    for (var i = 0; i < ks.length; i++) {
      var k = ks[i];
      var val = row[k];
      if (val === null || val === undefined) continue;
      var sv = String(val);
      var mOwend = sv.match(/item_skin_owend_(\d+)/i);
      if (mOwend) {
        condId = sv;
        skinItemId = mOwend[1];
      }
      if (/^99000\d\d$/.test(sv)) {
        skinItemId = sv;
      }
      if (catalog.skinById[sv]) {
        skinModelId = sv;
      }
      if (/char.*id/i.test(k) && !isNaN(Number(sv)) && Number(sv) >= 1000) {
        charId = sv;
      }
    }
    if (!skinItemId && skinModelId && catalog.skinToItemId[skinModelId]) {
      skinItemId = catalog.skinToItemId[skinModelId];
    }
    if (!skinItemId && !skinModelId) return null;
    return {
      skinItemId: skinItemId,
      skinModelId: skinModelId || (skinItemId ? catalog.charSkinItemIds[skinItemId] || '' : ''),
      condId: condId,
      charId: charId
    };
  }

  function recomputeBlockedVisits() {
    var owned = state.realOwnedLookup;
    var unowned = [];
    var allCharSkinItems = Object.keys(catalog.charSkinItemIds);
    for (var i = 0; i < allCharSkinItems.length; i++) {
      var sid = allCharSkinItems[i];
      if (!owned[sid]) unowned.push(sid);
    }
    state.unownedSkinItemIds = unowned;

    var blockedVisits = {};
    for (var j = 0; j < unowned.length; j++) {
      var itemId = unowned[j];
      var entries = state.skinExclusiveVisits[itemId] || [];
      for (var ei = 0; ei < entries.length; ei++) {
        var ent = entries[ei];
        if (ent.rowId !== undefined && ent.rowId !== null && ent.rowId !== '') {
          blockedVisits[String(ent.rowId)] = { itemId: itemId, table: ent.table, condId: ent.condId };
        }
      }
    }
    state.blockedVisitIds = blockedVisits;
    log('DB excursion isolation: unownedSkinItems=' + unowned.length + ' blockedVisitIds=' + Object.keys(blockedVisits).length);
  }

  function isAssetFilterCandidateTable(tb) {
    if (!tb || CORE_SKIN_TABLES[tb]) return false;
    return tb === 'town_story_visit' ||
      tb === 'town_normal_visit' ||
      tb === 'char_messenger_condition' ||
      !!state.dynamicSkinLinkedTables[tb] ||
      ASSET_TABLE_RE.test(tb);
  }

  function hasConditionField(row) {
    if (!row || typeof row !== 'object') return false;
    var ks = Object.keys(row);
    for (var i = 0; i < ks.length; i++) {
      var k = ks[i];
      if (/unlock.*condition|condition_id|condition/i.test(k) && typeof row[k] === 'string') {
        var val = row[k].trim();
        if (val && val !== 'none') return true;
      }
    }
    return false;
  }

  function recordObservedAssetTable(tb) {
    if (!tb || CORE_SKIN_TABLES[tb] || !ASSET_TABLE_RE.test(tb)) return;
    if (!state.seenAssetTables[tb]) {
      state.seenAssetTables[tb] = 1;
      log('DB observed asset table: ' + tb);
    }
  }

  function matchSkinModelInString(str) {
    if (!str || typeof str !== 'string') return '';
    var sv = str.trim();
    if (!sv || sv.indexOf('_') < 0) return '';
    if (catalog.skinToItemId[sv]) return sv;
    var skinModels = Object.keys(catalog.skinToItemId);
    for (var i = 0; i < skinModels.length; i++) {
      var sm = skinModels[i];
      var idx = sv.indexOf(sm);
      if (idx < 0) continue;
      var beforeCh = idx > 0 ? sv.charAt(idx - 1) : '';
      var afterPos = idx + sm.length;
      var afterCh = afterPos < sv.length ? sv.charAt(afterPos) : '';
      var beforeOk = !beforeCh || !/[0-9]/.test(beforeCh);
      var afterOk = !afterCh || !/[0-9]/.test(afterCh);
      if (beforeOk && afterOk) return sm;
    }
    return '';
  }

  function findEmbeddedSkinModelInRow(row) {
    if (!row || typeof row !== 'object') return '';
    var ks = Object.keys(row);
    for (var i = 0; i < ks.length; i++) {
      var v = row[ks[i]];
      if (typeof v !== 'string') continue;
      var sm = matchSkinModelInString(v);
      if (sm) return sm;
    }
    return '';
  }

  function isSkinItemOrModelUnowned(skinItemId, skinModelId) {
    if (skinItemId) return !state.realOwnedLookup[skinItemId];
    if (skinModelId) {
      var mappedItem = catalog.skinToItemId[skinModelId] || '';
      if (mappedItem) return !state.realOwnedLookup[mappedItem];
      if (catalog.skinById[skinModelId]) return !state.realOwnedLookup[skinModelId];
    }
    return false;
  }

  function isRowLinkedToUnownedSkin(tableName, row) {
    if (!isActiveAllowed() || !row || typeof row !== 'object') return false;
    if (!isAssetFilterCandidateTable(tableName)) return false;

    var resolvedItemId = '';
    var resolvedModelId = '';

    var linkedSkinModel = row.link_combatant_skin_model_id;
    if (linkedSkinModel !== undefined && linkedSkinModel !== null && String(linkedSkinModel).trim() !== '' && String(linkedSkinModel).trim() !== 'none') {
      resolvedModelId = String(linkedSkinModel).trim();
      resolvedItemId = catalog.skinToItemId[resolvedModelId] || '';
    }

    if (!resolvedItemId && !resolvedModelId) {
      var ref = findSkinRefInRow(row);
      if (ref && (ref.skinItemId || ref.skinModelId)) {
        resolvedItemId = ref.skinItemId || '';
        resolvedModelId = ref.skinModelId || '';
      }
    }

    if (!resolvedItemId && !resolvedModelId && EMBED_SKIN_TABLE_RE.test(tableName)) {
      var embModel = findEmbeddedSkinModelInRow(row);
      if (embModel) {
        resolvedModelId = embModel;
        resolvedItemId = catalog.skinToItemId[embModel] || '';
      }
    }

    if (!resolvedItemId && !resolvedModelId) return false;

    state.dynamicSkinLinkedTables[tableName] = 1;
    var rowId = row.id !== undefined ? row.id : row._key;
    if (rowId !== undefined && rowId !== null && rowId !== '') {
      state.skinLinkedAssetIndex[String(rowId)] = {
        table: tableName,
        skinItemId: resolvedItemId,
        skinModelId: resolvedModelId
      };
    }

    return isSkinItemOrModelUnowned(resolvedItemId, resolvedModelId);
  }

  function shouldHideRowRatherThanLock(tableName, row) {
    if (tableName === 'town_normal_visit') return true;
    return !hasConditionField(row);
  }

  function lockRowConditionCopy(row) {
    var copy = Object.assign({}, row);
    var ks = Object.keys(copy);
    for (var i = 0; i < ks.length; i++) {
      var k = ks[i];
      if (/unlock.*condition|condition_id|condition/i.test(k) && typeof copy[k] === 'string') {
        copy[k] = LOCKED_COND_SENTINEL;
      }
    }
    return copy;
  }

  function filterExcursionRowList(tb, rows) {
    if (!Array.isArray(rows)) return rows;
    var isVisitNormal = (tb === 'town_normal_visit');
    var changed = false;
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      if (r && isRowLinkedToUnownedSkin(tb, r)) {
        changed = true;
        if (shouldHideRowRatherThanLock(tb, r)) {
          if (isVisitNormal) state.filteredVisitRowCount++;
          else state.filteredAssetRowCount++;
        } else {
          if (!isVisitNormal) state.filteredAssetRowCount++;
          out.push(lockRowConditionCopy(r));
        }
      } else {
        out.push(r);
      }
    }
    return changed ? out : rows;
  }

  function hookGameResDBReadFilters(db) {
    if (!db || state.dbReadFilterHooked) return;
    if (!isActiveAllowed()) return;

    var wrapped = 0;
    if (typeof db.get === 'function' && !db.get.__suExcursionFilter) {
      var origGet = db.get;
      var wGet = function (table, key) {
        var tb = String(table);
        recordObservedAssetTable(tb);
        var row = origGet.apply(this, arguments);
        if (row && isRowLinkedToUnownedSkin(tb, row)) {
          if (shouldHideRowRatherThanLock(tb, row)) {
            if (tb === 'town_normal_visit') state.filteredVisitRowCount++;
            else state.filteredAssetRowCount++;
            return undefined;
          }
          if (tb !== 'town_normal_visit') state.filteredAssetRowCount++;
          return lockRowConditionCopy(row);
        }
        return row;
      };
      wGet.__suExcursionFilter = true;
      db.get = wGet;
      wrapped++;
    }
    if (typeof db.getAllRows === 'function' && !db.getAllRows.__suExcursionFilter) {
      var origAll = db.getAllRows;
      var wAll = function (table) {
        var tb = String(table);
        recordObservedAssetTable(tb);
        var rows = origAll.apply(this, arguments);
        if (!Array.isArray(rows) || !isAssetFilterCandidateTable(tb)) {
          return rows;
        }
        return filterExcursionRowList(tb, rows);
      };
      wAll.__suExcursionFilter = true;
      db.getAllRows = wAll;
      wrapped++;
    }
    if (typeof db.getArrayByKey === 'function' && !db.getArrayByKey.__suExcursionFilter) {
      var origArrByKey = db.getArrayByKey;
      var wArrByKey = function (table) {
        var tb = String(table);
        recordObservedAssetTable(tb);
        var rows = origArrByKey.apply(this, arguments);
        if (!Array.isArray(rows) || !isAssetFilterCandidateTable(tb)) {
          return rows;
        }
        return filterExcursionRowList(tb, rows);
      };
      wArrByKey.__suExcursionFilter = true;
      db.getArrayByKey = wArrByKey;
      wrapped++;
    }
    if (typeof db.forEachRow === 'function' && !db.forEachRow.__suExcursionFilter) {
      var origForEach = db.forEachRow;
      var wForEach = function (table, cb) {
        var tb = String(table);
        recordObservedAssetTable(tb);
        if (typeof cb !== 'function' || !isAssetFilterCandidateTable(tb)) {
          return origForEach.apply(this, arguments);
        }
        return origForEach.call(this, table, function (row, key) {
          if (row && isRowLinkedToUnownedSkin(tb, row)) {
            if (shouldHideRowRatherThanLock(tb, row)) {
              if (tb === 'town_normal_visit') state.filteredVisitRowCount++;
              else state.filteredAssetRowCount++;
              return;
            }
            if (tb !== 'town_normal_visit') state.filteredAssetRowCount++;
            return cb(lockRowConditionCopy(row), key);
          }
          return cb(row, key);
        });
      };
      wForEach.__suExcursionFilter = true;
      db.forEachRow = wForEach;
      wrapped++;
    }
    if (typeof db.find === 'function' && !db.find.__suExcursionFilter) {
      var origFind = db.find;
      var wFind = function (table, pred) {
        var tb = String(table);
        recordObservedAssetTable(tb);
        if (!isAssetFilterCandidateTable(tb)) {
          return origFind.apply(this, arguments);
        }
        var res;
        if (typeof pred === 'function') {
          res = origFind.call(this, table, function (row, key) {
            if (row && isRowLinkedToUnownedSkin(tb, row) && shouldHideRowRatherThanLock(tb, row)) {
              if (tb === 'town_normal_visit') state.filteredVisitRowCount++;
              else state.filteredAssetRowCount++;
              return false;
            }
            return pred(row, key);
          });
        } else {
          res = origFind.apply(this, arguments);
        }
        if (res && isRowLinkedToUnownedSkin(tb, res)) {
          if (shouldHideRowRatherThanLock(tb, res)) {
            if (tb === 'town_normal_visit') state.filteredVisitRowCount++;
            else state.filteredAssetRowCount++;
            return undefined;
          }
          if (tb !== 'town_normal_visit') state.filteredAssetRowCount++;
          return lockRowConditionCopy(res);
        }
        return res;
      };
      wFind.__suExcursionFilter = true;
      db.find = wFind;
      wrapped++;
    }

    if (wrapped > 0) {
      state.dbReadFilterHooked = true;
      if (state.spoofedTargets.indexOf('GameResDB.excursionFilter') < 0) {
        state.spoofedTargets.push('GameResDB.excursionFilter');
      }
      log('DB excursion read filter hooked methods=' + wrapped);
    }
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
    catalog.charSkinItemIds = {};
    catalog.skinToItemId = {};
    catalog.cardSkinItemIds = {};
    catalog.skinExcursionRows = {};
    state.skinExclusiveVisits = {};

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

    var condCandidates = ['unlock_condition_state', 'condition_state', 'condition'];
    for (var ci = 0; ci < condCandidates.length; ci++) {
      var ctb = condCandidates[ci];
      var crows = extractRowsFromDB(db, ctb);
      if (crows.length > 0) {
        var cmatches = filterSkinRelatedRows(crows);
        catalog.skinConditionRows[ctb] = { total: crows.length, matchedCount: cmatches.length, matched: cmatches };
      }
    }

    var itemRows = extractRowsFromDB(db, 'item');
    if (itemRows.length > 0) {
      var imatches = filterSkinRelatedRows(itemRows);
      catalog.skinItemRows.item = { total: itemRows.length, matchedCount: imatches.length, matched: imatches };
      for (var iri = 0; iri < itemRows.length; iri++) {
        var irow = itemRows[iri];
        if (!irow || typeof irow !== 'object') continue;
        if (irow.item_type === 'ITEM_CHAR_SKIN' && irow.id !== undefined) {
          var itemKey = String(irow.id);
          var linkSkin = irow.multiple_link !== undefined && irow.multiple_link !== 'none' ? String(irow.multiple_link) : '';
          catalog.charSkinItemIds[itemKey] = linkSkin;
          if (linkSkin) catalog.skinToItemId[linkSkin] = itemKey;
        } else if (irow.item_type === 'ITEM_CARD_SKIN' && irow.id !== undefined) {
          catalog.cardSkinItemIds[String(irow.id)] = String(irow.id);
        }
      }
    }

    var excursionTables = ['town_story_visit', 'town_normal_visit', 'char_messenger_condition', 'char_messenger_char_list', 'town_char'];
    for (var ei = 0; ei < excursionTables.length; ei++) {
      var etb = excursionTables[ei];
      var erows = extractRowsFromDB(db, etb);
      if (!erows.length) continue;
      var matchedEx = [];
      for (var eri = 0; eri < erows.length; eri++) {
        var erow = erows[eri];
        var sref = findSkinRefInRow(erow);
        if (sref) {
          matchedEx.push(redactValue(erow, 0));
          if (sref.skinItemId) {
            if (!state.skinExclusiveVisits[sref.skinItemId]) state.skinExclusiveVisits[sref.skinItemId] = [];
            state.skinExclusiveVisits[sref.skinItemId].push({
              table: etb,
              rowId: erow.id !== undefined ? erow.id : erow._key,
              condId: sref.condId,
              charId: sref.charId
            });
          }
        }
      }
      catalog.skinExcursionRows[etb] = { total: erows.length, matchedCount: matchedEx.length, matched: matchedEx };
    }

    var preIndexAssetTables = ['style', 'profile_asset'];
    var preIndexedAssetCount = 0;
    for (var pi = 0; pi < preIndexAssetTables.length; pi++) {
      var atb = preIndexAssetTables[pi];
      var arows = extractRowsFromDB(db, atb);
      if (!arows.length) continue;
      for (var ari = 0; ari < arows.length; ari++) {
        var arow = arows[ari];
        if (!arow || typeof arow !== 'object') continue;
        var aItemId = '';
        var aModelId = '';
        var linkedModel = arow.link_combatant_skin_model_id;
        if (linkedModel !== undefined && linkedModel !== null && String(linkedModel).trim() !== '' && String(linkedModel).trim() !== 'none') {
          aModelId = String(linkedModel).trim();
          aItemId = catalog.skinToItemId[aModelId] || '';
        }
        if (!aItemId && !aModelId) {
          var aref = findSkinRefInRow(arow);
          if (aref && (aref.skinItemId || aref.skinModelId)) {
            aItemId = aref.skinItemId || '';
            aModelId = aref.skinModelId || '';
          }
        }
        if (!aItemId && !aModelId) {
          var aemb = findEmbeddedSkinModelInRow(arow);
          if (aemb) {
            aModelId = aemb;
            aItemId = catalog.skinToItemId[aemb] || '';
          }
        }
        if (aItemId || aModelId) {
          state.dynamicSkinLinkedTables[atb] = 1;
          var aRowId = arow.id !== undefined ? arow.id : arow._key;
          if (aRowId !== undefined && aRowId !== null && aRowId !== '') {
            state.skinLinkedAssetIndex[String(aRowId)] = {
              table: atb,
              skinItemId: aItemId,
              skinModelId: aModelId
            };
            preIndexedAssetCount++;
          }
        }
      }
    }
    if (preIndexedAssetCount > 0) {
      log('DB pre-indexed skin assets: count=' + preIndexedAssetCount + ' tables=' + JSON.stringify(Object.keys(state.dynamicSkinLinkedTables)));
    }

    if (!anyRows) return;
    state.dbReady = true;
    state.catalogSummary = summary;
    recomputeBlockedVisits();
    if (isVerboseLog()) {
      writeTextFile(CATALOG_FILE, JSON.stringify(catalog, null, 2));
    }
    log('DB scanned skin tables: ' + JSON.stringify(summary) +
      ' charSkinItems=' + Object.keys(catalog.charSkinItemIds).length +
      ' cardSkinItems=' + Object.keys(catalog.cardSkinItemIds).length +
      ' excursionSkinLinks=' + Object.keys(state.skinExclusiveVisits).length);
  }

  function collectAllDBTableNames(db) {
    var set = {};
    function addName(n) {
      if (typeof n !== 'string') return;
      var s = n.trim();
      if (!s || s.length < 2 || s.length > 80) return;
      if (!/^[a-z][a-z0-9_]+$/i.test(s)) return;
      set[s] = 1;
    }

    var fallbackNames = [
      'char_messenger_condition', 'char_messenger_char_list', 'char_messenger_define',
      'char_messenger_group', 'char_messenger_chat', 'char_messenger_chat_list',
      'char_messenger_story', 'char_messenger_script', 'char_messenger_room',
      'char_messenger_talk', 'char_messenger_episode', 'char_messenger_event',
      'char_messenger_message', 'char_messenger_reward', 'char_messenger_profile',
      'char_messenger_unlock', 'char_messenger_info', 'char_messenger_data',
      'char_messenger_dialog', 'char_messenger_mission', 'char_messenger_event_define',
      'char_messenger_choice', 'char_messenger_important', 'char_messenger_skin',
      'messenger_define', 'messenger_mission', 'messenger_event_define', 'messenger_choice',
      'messenger_group', 'messenger_chat', 'messenger_condition', 'messenger_char_list',
      'messenger_story', 'messenger_talk', 'messenger_script', 'messenger_room',
      'messenger_event', 'messenger_profile', 'messenger_message', 'messenger_reward',
      'town_story_visit', 'town_normal_visit', 'town_visit', 'town_event',
      'town_char', 'town_talk', 'town_place', 'town_area',
      'char_story', 'char_talk', 'char_episode', 'char_voice', 'char_profile',
      'char_friendship', 'char_lobby', 'char_illust', 'char_cutin',
      'story_condition', 'story_unlock', 'story_group', 'story_episode',
      'lobby_setting', 'lobby_illust', 'lobby_bg', 'lobby_background', 'lobby_cutin', 'lobby_character',
      'profile_portrait', 'profile_icon', 'profile_outline', 'profile_title', 'profile_honor', 'profile_asset',
      'business_card_portrait', 'business_card_outline', 'business_card_title', 'business_card_style', 'business_card_medal',
      'account_profile_portrait', 'account_profile_outline', 'account_profile_title', 'account_profile_honor',
      'user_portrait', 'user_profile', 'portrait',
      'sticker', 'profile_sticker', 'business_card_sticker', 'savedata_sticker', 'savedata_style',
      'savedata_bookmark', 'savedata_deco', 'profile_style', 'profile_bg', 'profile_background',
      'deco_sticker', 'deco_item', 'stamp', 'emoji', 'style', 'style_tag_word',
      'achievement', 'mission', 'quest', 'archive_story', 'archive_char'
    ];
    for (var fi = 0; fi < fallbackNames.length; fi++) addName(fallbackNames[fi]);

    var listFns = ['getTableNames', 'getAllTableNames', 'listTables', 'getTables'];
    for (var li = 0; li < listFns.length; li++) {
      try {
        if (typeof db[listFns[li]] === 'function') {
          var res = db[listFns[li]]();
          if (Array.isArray(res)) {
            for (var ri = 0; ri < res.length; ri++) addName(res[ri]);
          }
        }
      } catch (_e) {}
    }

    function harvestMapOrObj(container) {
      if (!container || typeof container !== 'object') return;
      try {
        if (typeof Map !== 'undefined' && container instanceof Map) {
          container.forEach(function (_v, k) { addName(k); });
          return;
        }
      } catch (_e1) {}
      try {
        var ks = Object.keys(container);
        if (ks.length >= 5) {
          var lowerCount = 0;
          for (var i = 0; i < ks.length && i < 40; i++) {
            if (/^[a-z][a-z0-9_]+$/.test(ks[i])) lowerCount++;
          }
          if (lowerCount >= 3) {
            for (var j = 0; j < ks.length; j++) addName(ks[j]);
          }
        }
      } catch (_e2) {}
    }

    try {
      var dbKeys = Object.getOwnPropertyNames(db);
      for (var di = 0; di < dbKeys.length; di++) {
        var dk = dbKeys[di];
        var dv;
        try { dv = db[dk]; } catch (_e3) { continue; }
        harvestMapOrObj(dv);
        if (dv && typeof dv === 'object') {
          var subSql = dv;
          try {
            if (typeof subSql.exec === 'function') {
              var qr = subSql.exec("SELECT name FROM sqlite_master WHERE type='table'");
              if (Array.isArray(qr) && qr[0] && Array.isArray(qr[0].values)) {
                for (var qi = 0; qi < qr[0].values.length; qi++) addName(qr[0].values[qi][0]);
              }
            }
          } catch (_e4) {}
        }
      }
    } catch (_e5) {}

    try {
      if (refs.resdbMod && typeof refs.resdbMod === 'object') {
        var mks = Object.keys(refs.resdbMod);
        for (var mi = 0; mi < mks.length; mi++) {
          var mv = refs.resdbMod[mks[mi]];
          if (typeof mv === 'string') addName(mv);
          else if (mv && typeof mv === 'object') harvestMapOrObj(mv);
        }
      }
    } catch (_e6) {}

    return Object.keys(set).sort();
  }

  function hasAnySkinFieldOrRef(row) {
    if (!row || typeof row !== 'object') return null;
    var ref = findSkinRefInRow(row);
    if (ref) return { reason: 'skinRef', ref: ref };
    var ks = Object.keys(row);
    for (var i = 0; i < ks.length; i++) {
      var k = ks[i];
      if (!/(^|_)skin($|_)/i.test(k)) continue;
      var v = row[k];
      if (v === null || v === undefined) continue;
      var sv = String(v).trim();
      if (!sv || sv === '0' || sv === 'none' || sv === 'NO' || sv === 'false' || sv === '[]') continue;
      return { reason: 'skinField:' + k, value: sv.slice(0, 120) };
    }
    return null;
  }

  function runSkinRefAudit(forceWrite) {
    var db = refs.db;
    if (!db) return null;
    if (!forceWrite && !isVerboseLog()) {
      return null;
    }

    var coreSkip = {
      combatant_skin_model: 1,
      shop_skin: 1,
      item: 1,
      card_skin: 1,
      card_skin_package: 1,
      item_skin: 1,
      item_card_skin: 1,
      unlock_condition_state: 1
    };

    var tableNames = collectAllDBTableNames(db);
    var nonEmptyTables = {};
    var messengerAndVisitTables = {};
    var otherTablesWithSkinRefs = {};

    for (var i = 0; i < tableNames.length; i++) {
      var tb = tableNames[i];
      var rows = extractRowsFromDB(db, tb);
      if (!rows || !rows.length) continue;
      nonEmptyTables[tb] = rows.length;

      if (/messenger|chat|talk|visit|story/i.test(tb)) {
        var fields = [];
        var samples = [];
        for (var r = 0; r < rows.length && r < 2; r++) {
          var row0 = rows[r];
          if (row0 && typeof row0 === 'object') {
            var rks = Object.keys(row0);
            for (var f = 0; f < rks.length; f++) {
              if (fields.indexOf(rks[f]) < 0) fields.push(rks[f]);
            }
            samples.push(redactValue(row0, 0));
          }
        }
        messengerAndVisitTables[tb] = { count: rows.length, fields: fields, samples: samples };
      }

      if (coreSkip[tb]) continue;
      var matched = [];
      for (var ri = 0; ri < rows.length; ri++) {
        var hit = hasAnySkinFieldOrRef(rows[ri]);
        if (hit) {
          if (matched.length < 30) {
            matched.push({ hit: hit, row: redactValue(rows[ri], 0) });
          } else {
            matched.push(null);
          }
        }
      }
      if (matched.length > 0) {
        otherTablesWithSkinRefs[tb] = {
          total: rows.length,
          matchedCount: matched.length,
          samples: matched.filter(function (x) { return !!x; })
        };
      }
    }

    var messengerCmds = {};
    try {
      var gks = Object.getOwnPropertyNames(G);
      for (var gi = 0; gi < gks.length; gi++) {
        var gk = gks[gi];
        if (!/^CMD_/i.test(gk)) continue;
        var gv = G[gk];
        if (!gv || typeof gv !== 'object') continue;
        if (/messenger|char|town|visit|story/i.test(gk)) {
          messengerCmds[gk] = redactValue(gv, 1);
        } else {
          var subks = Object.keys(gv);
          for (var si = 0; si < subks.length; si++) {
            if (/messenger|visit|skin/i.test(subks[si])) {
              if (!messengerCmds[gk]) messengerCmds[gk] = {};
              messengerCmds[gk][subks[si]] = gv[subks[si]];
            }
          }
        }
      }
    } catch (_e7) {}

    var dbMethodSnippets = {};
    var inspectFns = ['get', 'getAllRows', 'getCache', 'getArrayByKey', 'forEachRow'];
    for (var ii = 0; ii < inspectFns.length; ii++) {
      var fnName = inspectFns[ii];
      try {
        if (typeof db[fnName] === 'function') {
          dbMethodSnippets[fnName] = Function.prototype.toString.call(db[fnName]).slice(0, 420);
        }
      } catch (_e8) {}
    }

    var messengerUtilSnippets = {};
    try {
      var mu = G.MessengerUtil;
      if (mu) {
        var muFns = [
          'isUnlockMessenger', 'getSkinMessengerDesc', 'isDefineOpen',
          'getAbleDefineList', 'getCurrentDefineList', 'requestStartDefine',
          'requestClearDefine', 'requestChoiceStory', 'requestClearMission',
          'loadMessenger'
        ];
        for (var mui = 0; mui < muFns.length; mui++) {
          var muf = muFns[mui];
          if (typeof mu[muf] === 'function') {
            messengerUtilSnippets[muf] = Function.prototype.toString.call(mu[muf]).slice(0, 1800);
          }
        }
      }
    } catch (_e9) {}

    var messengerResIndexSnippets = {};
    try {
      var mri = G.MessengerResIndex;
      if (mri) {
        if (typeof mri === 'function') {
          messengerResIndexSnippets.__ctor = Function.prototype.toString.call(mri).slice(0, 2000);
        }
        var mriOwn = Object.getOwnPropertyNames(mri);
        for (var mi1 = 0; mi1 < mriOwn.length; mi1++) {
          var mk1 = mriOwn[mi1];
          if (typeof mri[mk1] === 'function') {
            messengerResIndexSnippets['static.' + mk1] = Function.prototype.toString.call(mri[mk1]).slice(0, 1200);
          }
        }
        if (mri.prototype) {
          var mriProto = Object.getOwnPropertyNames(mri.prototype);
          for (var mi2 = 0; mi2 < mriProto.length; mi2++) {
            var mk2 = mriProto[mi2];
            if (mk2 === 'constructor') continue;
            if (typeof mri.prototype[mk2] === 'function') {
              messengerResIndexSnippets['proto.' + mk2] = Function.prototype.toString.call(mri.prototype[mk2]).slice(0, 1200);
            }
          }
        }
      }
    } catch (_e10) {}

    var report = {
      auditSchema: 2,
      version: VERSION,
      generatedAt: Date.now(),
      tablesCheckedCount: tableNames.length,
      nonEmptyTableCount: Object.keys(nonEmptyTables).length,
      nonEmptyTables: nonEmptyTables,
      messengerAndVisitTables: messengerAndVisitTables,
      otherTablesWithSkinRefs: otherTablesWithSkinRefs,
      messengerGlobals: probeGlobal('messenger'),
      messengerUtilSnippets: messengerUtilSnippets,
      messengerResIndexSnippets: messengerResIndexSnippets,
      messengerCmds: messengerCmds,
      seenAssetTables: Object.keys(state.seenAssetTables),
      dynamicSkinLinkedTables: Object.keys(state.dynamicSkinLinkedTables),
      skinLinkedAssetCount: Object.keys(state.skinLinkedAssetIndex).length,
      dbSurface: collectMemberSurface(db, true),
      dbMethodSnippets: dbMethodSnippets
    };

    writeTextFile(AUDIT_FILE, JSON.stringify(report, null, 2));
    log('AUDIT written ' + AUDIT_FILE +
      ' checked=' + tableNames.length +
      ' nonEmpty=' + Object.keys(nonEmptyTables).length +
      ' messengerTables=' + JSON.stringify(Object.keys(messengerAndVisitTables)) +
      ' otherSkinRefTables=' + JSON.stringify(Object.keys(otherTablesWithSkinRefs)));
    return report;
  }

  function extractCharIdValue(v) {
    if (v === undefined || v === null) return '';
    if (typeof v === 'number' || typeof v === 'string') {
      var n = Number(v);
      return (!isNaN(n) && n >= 1000) ? String(v) : '';
    }
    if (typeof v === 'object') {
      var tableCand = (v.table && typeof v.table === 'object')
        ? (v.table.char_res_id !== undefined ? v.table.char_res_id : (v.table.res_id !== undefined ? v.table.res_id : v.table.id))
        : undefined;
      var cand = v.char_res_id !== undefined ? v.char_res_id : (v.res_id !== undefined ? v.res_id : (v.char_base_id !== undefined ? v.char_base_id : (v.link_char_base_id !== undefined ? v.link_char_base_id : (v.char_id !== undefined ? v.char_id : (v.combatant_id !== undefined ? v.combatant_id : (v.id !== undefined ? v.id : tableCand))))));
      if (cand !== undefined && cand !== null) {
        var cn = Number(cand);
        if (!isNaN(cn) && cn >= 1000) return String(cand);
      }
    }
    return '';
  }

  function extractIdValue(v) {
    if (v === undefined || v === null) return '';
    if (typeof v === 'number' || typeof v === 'string') return String(v);
    if (typeof v === 'object') {
      var cand = v.card_id !== undefined ? v.card_id
        : (v.card_res_id !== undefined ? v.card_res_id
        : (v.card_base_id !== undefined ? v.card_base_id
        : (v.base_card_id !== undefined ? v.base_card_id
        : (v.res_id !== undefined ? v.res_id
        : (v.char_res_id !== undefined ? v.char_res_id
        : (v.char_base_id !== undefined ? v.char_base_id
        : (v.link_char_base_id !== undefined ? v.link_char_base_id
        : (v.char_id !== undefined ? v.char_id
        : (v.combatant_id !== undefined ? v.combatant_id : v.id)))))))));
      if (cand !== undefined && cand !== null) return String(cand);
    }
    return '';
  }

  function hasExplicitSkinParam(p) {
    if (!p || typeof p !== 'object') return false;
    return ('skin_model_id' in p) || ('skin_id' in p) || ('combatant_skin_id' in p) || ('char_skin_id' in p) || ('costume_id' in p);
  }

  function getExplicitSkinParam(p) {
    if (!p || typeof p !== 'object') return undefined;
    if ('skin_model_id' in p) return p.skin_model_id;
    if ('skin_id' in p) return p.skin_id;
    if ('combatant_skin_id' in p) return p.combatant_skin_id;
    if ('char_skin_id' in p) return p.char_skin_id;
    if ('costume_id' in p) return p.costume_id;
    return undefined;
  }

  function extractEquipIntent(cmd, params) {
    var p = params && typeof params === 'object' ? params : {};
    var c = String(cmd || '');
    var sub = p.cmd !== undefined ? String(p.cmd) : '';
    var charId = p.char_res_id !== undefined ? p.char_res_id : (p.char_id !== undefined ? p.char_id : (p.combatant_id !== undefined ? p.combatant_id : (p.character_id !== undefined ? p.character_id : (p.hero_id !== undefined ? p.hero_id : (p.res_id !== undefined ? p.res_id : null)))));
    var cardId = p.card_id !== undefined ? p.card_id : (p.card_res_id !== undefined ? p.card_res_id : null);

    if (c === 'card_skin' || sub === 'equip_card_skin' || sub === 'unequip_card_skin' || (cardId !== null && p.card_skin_id !== undefined)) {
      var targetCard = cardId !== null ? String(cardId) : (p.target_id !== undefined ? String(p.target_id) : '');
      var rawCardSkin = p.card_skin_id !== undefined ? p.card_skin_id : (p.skin_id !== undefined ? p.skin_id : '0');
      var targetCardSkin = sub === 'unequip_card_skin' ? '0' : String(rawCardSkin);
      if (targetCard) return { kind: 'card', targetId: targetCard, skinId: targetCardSkin, rawSkinParam: rawCardSkin };
    }

    var hasExplicit = hasExplicitSkinParam(p);
    var rawSkinParam = hasExplicit ? getExplicitSkinParam(p) : (p.model_id !== undefined ? p.model_id : (p.item_id !== undefined ? p.item_id : undefined));
    var skinId = rawSkinParam;
    if (skinId !== undefined && skinId !== null && catalog.charSkinItemIds[String(skinId)]) {
      skinId = catalog.charSkinItemIds[String(skinId)];
    }

    if (charId !== null && Number(charId) >= 1000) {
      if (hasExplicit) {
        return {
          kind: 'char',
          targetId: String(charId),
          skinId: skinId !== undefined && skinId !== null ? String(skinId) : '',
          rawSkinParam: rawSkinParam
        };
      }
      var fallbackSkin = (skinId !== undefined && skinId !== null)
        ? String(skinId)
        : (state.uiContext.skinId && isSkinValidForChar(charId, state.uiContext.skinId) ? state.uiContext.skinId : '');
      if (!fallbackSkin) return null;
      return { kind: 'char', targetId: String(charId), skinId: fallbackSkin, rawSkinParam: rawSkinParam };
    }

    if (skinId !== undefined && skinId !== null && catalog.skinById[String(skinId)]) {
      var row = catalog.skinById[String(skinId)];
      if (row && row.link_char_base_id !== undefined) {
        return { kind: 'char', targetId: String(row.link_char_base_id), skinId: String(skinId), rawSkinParam: rawSkinParam };
      }
    }

    if (state.uiContext.charId && Number(state.uiContext.charId) >= 1000) {
      if (!state.uiContext.skinId || isSkinValidForChar(state.uiContext.charId, state.uiContext.skinId)) {
        return { kind: 'char', targetId: state.uiContext.charId, skinId: state.uiContext.skinId || '', rawSkinParam: state.uiContext.skinId };
      }
    }
    return null;
  }

  function hasSkinPayloadHint(params) {
    if (!params || typeof params !== 'object') return false;
    var ks = Object.keys(params);
    for (var i = 0; i < ks.length; i++) {
      var k = ks[i];
      if (SKIN_PARAM_KEY_RE.test(k)) return true;
      var v = params[k];
      if (v === null || v === undefined) continue;
      var sv = String(v);
      if (catalog.skinById[sv] || catalog.charSkinItemIds[sv] || catalog.cardSkinItemIds[sv]) {
        return true;
      }
    }
    return false;
  }

  function matchBlockedExcursionCommand(cmd, params) {
    if (!isActiveAllowed()) return false;
    var c = String(cmd || '');
    var p = params && typeof params === 'object' ? params : {};
    var sub = p.cmd !== undefined ? String(p.cmd) : '';
    if ((c === 'town' || c === 'character') && VISIT_SUBCMD_RE.test(sub)) {
      if (READONLY_SUBCMD_RE.test(sub)) return false;
      var ks = Object.keys(p);
      for (var i = 0; i < ks.length; i++) {
        var v = p[ks[i]];
        if (v === null || v === undefined) continue;
        var sv = String(v);
        if (state.blockedVisitIds[sv] || state.unownedSkinItemIds.indexOf(sv) >= 0) {
          return true;
        }
        var skinRow = catalog.skinById[sv];
        if (skinRow && catalog.skinToItemId[sv] && !state.realOwnedLookup[catalog.skinToItemId[sv]]) {
          return true;
        }
      }
    }
    return false;
  }

  function findUnownedSkinReasonInValue(val, depth) {
    if (val === null || val === undefined || depth > 4) return '';
    if (typeof val === 'string' || typeof val === 'number') {
      var sv = String(val).trim();
      if (!sv) return '';
      var assetEnt = state.skinLinkedAssetIndex[sv];
      if (assetEnt && isSkinItemOrModelUnowned(assetEnt.skinItemId, assetEnt.skinModelId)) {
        return 'asset:' + assetEnt.table + ':' + sv + '->' + (assetEnt.skinItemId || assetEnt.skinModelId);
      }
      if (catalog.skinToItemId[sv] && !state.realOwnedLookup[catalog.skinToItemId[sv]]) {
        return 'skinModel:' + sv;
      }
      if ((catalog.charSkinItemIds[sv] || catalog.cardSkinItemIds[sv]) && !state.realOwnedLookup[sv]) {
        return 'skinItem:' + sv;
      }
      if (typeof val === 'string') {
        var embModel = matchSkinModelInString(sv);
        if (embModel && !state.realOwnedLookup[catalog.skinToItemId[embModel]]) {
          return 'embeddedSkinModel:' + embModel + ' in ' + sv;
        }
      }
      return '';
    }
    if (Array.isArray(val)) {
      for (var i = 0; i < val.length && i < 64; i++) {
        var r1 = findUnownedSkinReasonInValue(val[i], depth + 1);
        if (r1) return r1;
      }
      return '';
    }
    if (typeof val === 'object') {
      var ks = Object.keys(val);
      for (var j = 0; j < ks.length && j < 48; j++) {
        if (ks[j] === 'cmd') continue;
        var r2 = findUnownedSkinReasonInValue(val[ks[j]], depth + 1);
        if (r2) return r2;
      }
    }
    return '';
  }

  function matchBlockedAssetCommand(cmd, params) {
    if (!isActiveAllowed()) return '';
    var c = String(cmd || '');
    var p = params && typeof params === 'object' ? params : {};
    var sub = p.cmd !== undefined ? String(p.cmd) : '';
    var isProfileHost = (c === 'business_card' || c === 'friend' || c === 'profile');
    var isTarget = (isProfileHost && PROFILE_WRITE_SUBCMD_RE.test(sub)) ||
      (c === 'lobby' && sub === 'apply_lobby_setting') ||
      ((c === 'item' || c === 'savedata' || c === 'business_card' || c === 'friend') && ITEM_STYLE_WRITE_SUBCMD_RE.test(sub)) ||
      (/(sticker|style|deco)/i.test(sub) && !READONLY_SUBCMD_RE.test(sub) && (c === 'item' || c === 'savedata' || isProfileHost));
    if (!isTarget) return '';
    return findUnownedSkinReasonInValue(p, 0);
  }

  function matchBlockedSkinCommand(cmd, params) {
    var c = String(cmd || '');
    var sub = params && params.cmd !== undefined ? String(params.cmd) : '';
    var combined = c + ':' + sub;

    if (c === 'shop' || READONLY_SUBCMD_RE.test(sub)) {
      return false;
    }

    if (c === 'character' && (sub === 'set_char_skin' || sub === 'equip_char_skin' || sub === 'unequip_char_skin')) {
      return true;
    }

    if (c === 'card_skin' && (sub === 'equip_card_skin' || sub === 'unequip_card_skin')) {
      return true;
    }

    if (SKIN_EQUIP_CMD_RE.test(c) || SKIN_EQUIP_CMD_RE.test(sub) || SKIN_EQUIP_CMD_RE.test(combined)) {
      return true;
    }

    if (state.inSkinConfirmDepth > 0 || state.inCardSkinEquipDepth > 0) {
      if (c !== 'lobby' || sub !== 'lobby_update') return true;
    }

    if (hasSkinPayloadHint(params)) {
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

  function findUnownedSkinRefDeep(val, depth) {
    if (val === null || val === undefined || depth > 8) return '';
    if (typeof val === 'string' || typeof val === 'number') {
      var sv = String(val).trim();
      if (!sv) return '';
      var assetEnt = state.skinLinkedAssetIndex[sv];
      if (assetEnt && isSkinItemOrModelUnowned(assetEnt.skinItemId, assetEnt.skinModelId)) {
        return 'asset:' + assetEnt.table + ':' + sv;
      }
      if (catalog.skinToItemId[sv] && !state.realOwnedLookup[catalog.skinToItemId[sv]]) {
        return 'skinModel:' + sv + '->' + catalog.skinToItemId[sv];
      }
      if ((catalog.charSkinItemIds[sv] || catalog.cardSkinItemIds[sv]) && !state.realOwnedLookup[sv]) {
        return 'skinItem:' + sv;
      }
      if (typeof val === 'string') {
        var embModel = matchSkinModelInString(sv);
        if (embModel && catalog.skinToItemId[embModel] && !state.realOwnedLookup[catalog.skinToItemId[embModel]]) {
          return 'embeddedSkinModel:' + embModel + ' in ' + sv;
        }
      }
      return '';
    }
    if (Array.isArray(val)) {
      for (var i = 0; i < val.length && i < 256; i++) {
        var r1 = findUnownedSkinRefDeep(val[i], depth + 1);
        if (r1) return r1;
      }
      return '';
    }
    if (typeof val === 'object') {
      var ks = Object.keys(val);
      for (var j = 0; j < ks.length && j < 128; j++) {
        if (ks[j] === 'cmd') continue;
        var r2 = findUnownedSkinRefDeep(val[ks[j]], depth + 1);
        if (r2) return r2;
      }
    }
    return '';
  }

  function matchBlockedMultiplaySkinPayload(cmd, params) {
    if (!isActiveAllowed()) return '';
    if (!state.injectedSkinItemsCount) return '';
    var c = String(cmd || '');
    var p = params && typeof params === 'object' ? params : {};
    var sub = p.cmd !== undefined ? String(p.cmd) : '';
    if (!(c === 'multi_lobby' || c === 'multi_battle' || c === 'battle')) return '';
    if (READONLY_SUBCMD_RE.test(sub)) return '';
    return findUnownedSkinRefDeep(p, 0);
  }

  function findUnownedSkinReasonInValue(val, depth) {
    if (val === null || val === undefined || depth > 4) return '';
    if (typeof val === 'string' || typeof val === 'number') {
      var sv = String(val).trim();
      if (!sv) return '';
      var assetEnt = state.skinLinkedAssetIndex[sv];
      if (assetEnt && isSkinItemOrModelUnowned(assetEnt.skinItemId, assetEnt.skinModelId)) {
        return 'asset:' + assetEnt.table + ':' + sv + '->' + (assetEnt.skinItemId || assetEnt.skinModelId);
      }
      if (catalog.skinToItemId[sv] && !state.realOwnedLookup[catalog.skinToItemId[sv]]) {
        return 'skinModel:' + sv;
      }
      if ((catalog.charSkinItemIds[sv] || catalog.cardSkinItemIds[sv]) && !state.realOwnedLookup[sv]) {
        return 'skinItem:' + sv;
      }
      if (typeof val === 'string') {
        var embModel = matchSkinModelInString(sv);
        if (embModel && !state.realOwnedLookup[catalog.skinToItemId[embModel]]) {
          return 'embeddedSkinModel:' + embModel + ' in ' + sv;
        }
      }
      return '';
    }
    if (Array.isArray(val)) {
      for (var i = 0; i < val.length && i < 64; i++) {
        var r1 = findUnownedSkinReasonInValue(val[i], depth + 1);
        if (r1) return r1;
      }
      return '';
    }
    if (typeof val === 'object') {
      var ks = Object.keys(val);
      for (var j = 0; j < ks.length && j < 48; j++) {
        if (ks[j] === 'cmd') continue;
        var r2 = findUnownedSkinReasonInValue(val[ks[j]], depth + 1);
        if (r2) return r2;
      }
    }
    return '';
  }

  function matchBlockedAssetCommand(cmd, params) {
    if (!isActiveAllowed()) return '';
    var c = String(cmd || '');
    var p = params && typeof params === 'object' ? params : {};
    var sub = p.cmd !== undefined ? String(p.cmd) : '';
    var isProfileHost = (c === 'business_card' || c === 'friend' || c === 'profile');
    var isTarget = (isProfileHost && PROFILE_WRITE_SUBCMD_RE.test(sub)) ||
      (c === 'lobby' && sub === 'apply_lobby_setting') ||
      ((c === 'item' || c === 'savedata' || c === 'business_card' || c === 'friend') && ITEM_STYLE_WRITE_SUBCMD_RE.test(sub)) ||
      (/(sticker|style|deco)/i.test(sub) && !READONLY_SUBCMD_RE.test(sub) && (c === 'item' || c === 'savedata' || isProfileHost));
    if (!isTarget) return '';
    return findUnownedSkinReasonInValue(p, 0);
  }

  function buildFakeLocalResponse(cmd, params, intent) {
    var sub = params && params.cmd !== undefined ? String(params.cmd) : '';
    var resp = {
      res: 'ok',
      local_skin_unlocker: true,
      service_server_time: Math.floor(Date.now() / 1000),
      reset_resp: {},
      qid: 0,
      value: {}
    };
    if (cmd === 'card_skin' || sub === 'equip_card_skin' || sub === 'unequip_card_skin') {
      if (state.liveCardSkinEntitiesRef && typeof state.liveCardSkinEntitiesRef === 'object') {
        resp.card_skin_equip_entities = state.liveCardSkinEntitiesRef;
      } else {
        var entMap = {};
        var cardKeys = Object.keys(localCfg.cardSkins);
        for (var i = 0; i < cardKeys.length; i++) {
          var ck = cardKeys[i];
          var csVal = localCfg.cardSkins[ck];
          var cbid = resolveCardSkinCharBaseId(csVal);
          if (!cbid) continue;
          if (!entMap[cbid]) {
            entMap[cbid] = {
              user_id: state.userId || '0',
              char_base_id: isNaN(Number(cbid)) ? cbid : Number(cbid),
              equip_info: {},
              version: 0
            };
          }
          entMap[cbid].equip_info[ck] = isNaN(Number(csVal)) ? csVal : Number(csVal);
        }
        resp.card_skin_equip_entities = entMap;
      }
    }
    if (intent && intent.kind === 'char') {
      var cidNum = Number(intent.targetId);
      var appliedSkin = localCfg.charSkins[intent.targetId];
      var isUnequip = isUnequipValue(intent.targetId, intent.rawSkinParam) || !appliedSkin;
      var echoSkin = appliedSkin !== undefined
        ? appliedSkin
        : (intent.rawSkinParam === null ? null : (intent.rawSkinParam !== undefined ? intent.rawSkinParam : ''));
      resp.char_res_id = isNaN(cidNum) ? intent.targetId : cidNum;
      resp.skin_model_id = echoSkin;
      resp.value.char_res_id = resp.char_res_id;
      resp.value.char_id = resp.char_res_id;
      resp.value.skin_model_id = echoSkin;
      resp.value.skin_id = echoSkin;

      var mergedEq = {};
      var srvKeys = Object.keys(state.serverEquippedSkins || {});
      for (var si = 0; si < srvKeys.length; si++) {
        mergedEq[srvKeys[si]] = state.serverEquippedSkins[srvKeys[si]];
      }
      var locKeys = Object.keys(localCfg.charSkins);
      for (var li = 0; li < locKeys.length; li++) {
        mergedEq[locKeys[li]] = localCfg.charSkins[locKeys[li]];
      }
      if (isUnequip) {
        delete mergedEq[intent.targetId];
      }
      resp.equipped_skins = mergedEq;
      resp.value.equipped_skins = mergedEq;

      var liveList = state.liveCharRefs[intent.targetId];
      if (liveList && liveList.length && liveList[0]) {
        resp.character = liveList[0];
        resp.char_info = liveList[0];
      }
    } else if (intent && intent.kind === 'card') {
      resp.value.card_id = intent.targetId;
      resp.value.card_skin_id = localCfg.cardSkins[intent.targetId] || '';
    }
    return resp;
  }

  function resolveFakeAsync(cmd, params, handleOrNull, args, resp) {
    var p = Promise.resolve(resp);
    try {
      for (var i = 0; i < args.length; i++) {
        if (typeof args[i] === 'function') {
          (function (cb) {
            setTimeout(function () { try { cb(resp, true); } catch (_e) {} }, 0);
          })(args[i]);
        }
      }
      if (handleOrNull && typeof handleOrNull.oncomplete === 'function') {
        setTimeout(function () {
          try { handleOrNull.oncomplete(resp, true); } catch (_e2) {}
        }, 0);
      }
    } catch (_e3) {}

    if (handleOrNull) return p;

    var fakeHandle = {
      qid: 0,
      cmd: cmd,
      params: params,
      seqnum: 0,
      deferrable: false,
      hasSeqnum: function () { return false; },
      assignSeqnum: function () {},
      checkin: function () { return p; },
      oncomplete: function () {},
      promise: function () { return p; },
      then: function (onFulfilled, onRejected) { return p.then(onFulfilled, onRejected); },
      catch: function (onRejected) { return p.catch(onRejected); },
      finally: function (onFinally) { return p.finally(onFinally); }
    };
    return fakeHandle;
  }

  function injectSyntheticSkinItems(resp) {
    if (!resp || !Array.isArray(resp.items) || !isActiveAllowed()) return;
    var existing = {};
    var realOwned = [];
    var realLookup = {};
    var uid = state.userId;

    for (var i = 0; i < resp.items.length; i++) {
      var it = resp.items[i];
      if (!it || it.res_id === undefined) continue;
      if (!uid && it.user_id) uid = String(it.user_id);
      var rid = String(it.res_id);
      existing[rid] = it;
      if ((catalog.charSkinItemIds[rid] !== undefined || catalog.cardSkinItemIds[rid] !== undefined) && Number(it.amount) > 0) {
        realOwned.push(rid);
        realLookup[rid] = true;
      }
    }
    if (uid) bindActiveUser(uid);
    state.realOwnedSkinItems = realOwned;
    state.realOwnedLookup = realLookup;
    recomputeBlockedVisits();
    hookGameResDBReadFilters(refs.db);

    var allSkinItemIds = Object.keys(catalog.charSkinItemIds).concat(Object.keys(catalog.cardSkinItemIds));
    var injected = 0;
    for (var j = 0; j < allSkinItemIds.length; j++) {
      var sid = allSkinItemIds[j];
      var cur = existing[sid];
      if (cur && Number(cur.amount) > 0) continue;
      if (cur) {
        cur.amount = 1;
      } else {
        resp.items.push({
          user_id: uid || '0',
          res_id: Number(sid),
          amount: 1,
          version: 0
        });
      }
      injected++;
    }
    state.injectedSkinItemsCount = injected;
    log('NET injected synthetic skin items=' + injected + ' realOwned=' + JSON.stringify(realOwned));
  }

  function registerLiveCharObject(obj, parentKey, forceAsCharacter) {
    if (!obj || typeof obj !== 'object') return '';
    if (isForeignCharObject(obj)) {
      markForeignCharId(obj);
      state.foreignSkippedChars++;
      var foreignKey = 'char:' + String(parentKey || '') + ':' + String(obj.res_id !== undefined ? obj.res_id : (obj.char_res_id !== undefined ? obj.char_res_id : obj.char_id));
      if (!state.loggedForeignSkip[foreignKey]) {
        state.loggedForeignSkip[foreignKey] = true;
        log('NET foreign char skipped key=' + foreignKey + ' is_own=' + safeStringify(obj.is_own, 20) + ' user_id=' + safeStringify(obj.user_id, 30));
      }
      return '';
    }
    var rawId = obj.res_id !== undefined ? obj.res_id : (obj.char_res_id !== undefined ? obj.char_res_id : obj.char_id);
    if (rawId === undefined || rawId === null) return '';
    var numId = Number(rawId);
    if (isNaN(numId) || numId < 1000) return '';

    var ptag = parentKey || 'object';
    if (isVerboseLog() && CHAR_PARENT_LOG_RE.test(ptag) && !state.loggedCharParentKeys[ptag]) {
      state.loggedCharParentKeys[ptag] = true;
      log('NET charKeys(' + ptag + ')=' + JSON.stringify(Object.keys(obj)));
    }

    var skinFields = findCharSkinFields(obj);
    if (!forceAsCharacter && !skinFields.length) return '';

    for (var fi = 0; fi < skinFields.length; fi++) {
      if (state.discoveredCharSkinKeys.indexOf(skinFields[fi]) < 0) {
        state.discoveredCharSkinKeys.push(skinFields[fi]);
      }
    }

    var key = String(rawId);
    if (obj.is_own === true || /^(enter_chars|stage_chars|chars)$/i.test(String(parentKey || '')) ||
        (obj.user_id !== undefined && obj.user_id !== null && state.userId && String(obj.user_id) === String(state.userId))) {
      markOwnCharId(key);
    }
    if (!state.liveCharRefs[key]) state.liveCharRefs[key] = [];
    if (state.liveCharRefs[key].indexOf(obj) < 0) {
      state.liveCharRefs[key].push(obj);
    }
    if (!state.liveCharDefaults[key]) state.liveCharDefaults[key] = {};
    for (var di = 0; di < skinFields.length; di++) {
      var sf = skinFields[di];
      if (!Object.prototype.hasOwnProperty.call(state.liveCharDefaults[key], sf)) {
        state.liveCharDefaults[key][sf] = obj[sf];
      }
    }
    if (forceAsCharacter && !Object.prototype.hasOwnProperty.call(state.liveCharDefaults[key], 'skin_model_id')) {
      state.liveCharDefaults[key].skin_model_id = obj.skin_model_id;
    }
    return key;
  }

  function hydrateTopLevelSkinContainers(resp) {
    if (!resp || typeof resp !== 'object') return 0;
    var hydrated = 0;
    var rks = Object.keys(resp);
    for (var i = 0; i < rks.length; i++) {
      var k = rks[i];
      if (!/skin/i.test(k) || k === 'local_skin_unlocker') continue;
      var val = resp[k];
      if (isVerboseLog() && !state.loggedCharParentKeys['top:' + k]) {
        state.loggedCharParentKeys['top:' + k] = true;
        log('NET load/user skinKey ' + k + '=' + safeStringify(val, 240));
      }
      if (k !== 'equipped_skins' && isActiveAllowed() && /char.*skin/i.test(k) && val && typeof val === 'object' && !Array.isArray(val)) {
        var cids = Object.keys(localCfg.charSkins);
        for (var ci = 0; ci < cids.length; ci++) {
          val[cids[ci]] = localCfg.charSkins[cids[ci]];
          hydrated++;
        }
      }
    }

    if (!resp.equipped_skins || typeof resp.equipped_skins !== 'object' || Array.isArray(resp.equipped_skins)) {
      resp.equipped_skins = {};
    }
    var eqObj = resp.equipped_skins;
    var srvSnap = {};
    var skKeys = Object.keys(eqObj);
    for (var si = 0; si < skKeys.length; si++) {
      srvSnap[skKeys[si]] = eqObj[skKeys[si]];
    }
    state.serverEquippedSkins = srvSnap;
    state.liveEquippedSkinsRef = eqObj;

    if (isActiveAllowed()) {
      var localCids = Object.keys(localCfg.charSkins);
      for (var li = 0; li < localCids.length; li++) {
        var cid = localCids[li];
        eqObj[cid] = localCfg.charSkins[cid];
        hydrated++;
      }
      if (localCids.length > 0) {
        log('NET hydrated equipped_skins count=' + localCids.length + ' keys=' + JSON.stringify(localCids));
      }
    }
    return hydrated;
  }

  function hydrateSyncPayload(cmd, subCmd, resp) {
    if (!resp || typeof resp !== 'object') return;

    var incomingUid = '';
    if (resp.user && typeof resp.user === 'object' && resp.user.id !== undefined && resp.user.id !== null) {
      incomingUid = String(resp.user.id);
    } else if (resp.user_id !== undefined && resp.user_id !== null) {
      incomingUid = String(resp.user_id);
    }
    if (incomingUid && incomingUid !== '0') {
      bindActiveUser(incomingUid);
    }

    if (cmd === 'load' && subCmd === 'user') {
      if (isVerboseLog() && !state.loggedLoadUserKeys) {
        state.loggedLoadUserKeys = true;
        log('NET load/user topKeys=' + JSON.stringify(Object.keys(resp)));
        if (resp.user && typeof resp.user === 'object') {
          log('NET load/user.user keys=' + JSON.stringify(Object.keys(resp.user)));
        }
      }
      hydrateTopLevelSkinContainers(resp);
    }

    if (cmd === 'item' && subCmd === 'get_item_list' && isActiveAllowed()) {
      injectSyntheticSkinItems(resp);
    }

    if (cmd === 'card_skin' && subCmd === 'get_list' && isActiveAllowed()) {
      if (!resp.card_skin_equip_entities || typeof resp.card_skin_equip_entities !== 'object' || Array.isArray(resp.card_skin_equip_entities)) {
        resp.card_skin_equip_entities = {};
      }
      state.liveCardSkinEntitiesRef = resp.card_skin_equip_entities;
      var cks = Object.keys(localCfg.cardSkins);
      var hydratedCards = 0;
      for (var ci = 0; ci < cks.length; ci++) {
        if (syncCardSkinToLiveEntities(cks[ci], localCfg.cardSkins[cks[ci]])) {
          hydratedCards++;
        }
      }
      if (hydratedCards > 0) {
        log('NET hydrated card_skin equip_info count=' + hydratedCards);
      }
    }

    var applied = 0;
    var captured = 0;
    function walk(node, depth, parentKey, foreignScope) {
      if (!node || typeof node !== 'object' || depth > 4) return;
      if (Array.isArray(node)) {
        if (foreignScope) {
          collectForeignCharIdsFromNode(node, depth);
          state.foreignSkippedContainers++;
          var ckey = 'container:' + String(parentKey || '');
          if (!state.loggedForeignSkip[ckey]) {
            state.loggedForeignSkip[ckey] = true;
            log('NET foreign container skipped key=' + ckey + ' depth=' + depth);
          }
          return;
        }
        var isCharArr = /^(characters|enter_chars|stage_chars|chars)$/i.test(parentKey || '');
        for (var i = 0; i < node.length && i < 300; i++) {
          var item = node[i];
          if (item && typeof item === 'object') {
            if (!state.userId && item.user_id) bindActiveUser(String(item.user_id));
            var cid = registerLiveCharObject(item, parentKey, isCharArr);
            if (cid) {
              captured++;
              if (isActiveAllowed() && localCfg.charSkins[cid]) {
                applied += applyLocalCharSkinToLiveObjects(cid, localCfg.charSkins[cid]);
              }
            }
          }
        }
        return;
      }
      var singleCid = foreignScope ? '' : registerLiveCharObject(node, parentKey, false);
      if (singleCid) {
        captured++;
        if (isActiveAllowed() && localCfg.charSkins[singleCid]) {
          applied += applyLocalCharSkinToLiveObjects(singleCid, localCfg.charSkins[singleCid]);
        }
      }
      var ks = Object.keys(node);
      for (var j = 0; j < ks.length; j++) {
        var k = ks[j];
        if (k === 'charSkins' || k === 'local_skin_unlocker' || k === 'items') continue;
        var childForeign = foreignScope || isForeignContainerKey(k);
        walk(node[k], depth + 1, k, childForeign);
      }
    }
    try { walk(resp, 0, '', false); } catch (_e) {}
    if (applied > 0 || captured > 0) {
      state.hydratedFromSync += applied;
      if (isVerboseLog()) {
        log('NET sync scan cmd=' + cmd + '/' + subCmd + ' capturedChars=' + captured + ' hydratedFields=' + applied);
      }
    }
  }

  function wrapOutboundMethod(hostObj, methodName, label, isPrimaryQuery) {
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
      var isMpAudit = (cmd === 'multi_lobby') ||
        (cmd === 'battle' && /^(prebattle_start|battle_start)$/i.test(subCmd)) ||
        (isVerboseLog() && (cmd === 'multi_battle' || cmd === 'multi_lobby' || cmd === 'battle'));
      if (isMpAudit) {
        var mpAuditLeak = isActiveAllowed() ? findUnownedSkinRefDeep(params, 0) : '';
        recordNetEvent({
          dir: 'OUT-MP',
          ts: Date.now(),
          via: label,
          cmd: cmd,
          subCmd: subCmd,
          leak: mpAuditLeak,
          params: redactValue(params, 0)
        });
        log('MP-OUT [' + label + '] cmd=' + cmd + (subCmd ? ' sub=' + subCmd : '') + ' leak=' + (mpAuditLeak || 'none') + ' params=' + safeStringify(params, 1200));
      }
      var shouldLog = isVerboseLog() || state.inSkinConfirmDepth > 0;
      if (shouldLog && (cmd || subCmd)) {
        recordNetEvent({
          dir: 'OUT',
          ts: Date.now(),
          via: label,
          cmd: cmd,
          subCmd: subCmd,
          confirmDepth: state.inSkinConfirmDepth,
          params: redactValue(params, 0)
        });
        if (isVerboseLog() && (NET_WATCH_RE.test(cmd) || NET_WATCH_RE.test(subCmd) || state.inSkinConfirmDepth > 0)) {
          log('NET OUT [' + label + '] cmd=' + cmd + (subCmd ? ' sub=' + subCmd : '') + ' params=' + safeStringify(params, 360));
        }
      }

      if (matchBlockedExcursionCommand(cmd, params)) {
        state.blockedExcursionCount++;
        log('BLOCKED-EXCURSION [' + label + '] cmd=' + cmd + ' sub=' + subCmd + ' params=' + safeStringify(params, 260));
        return resolveFakeAsync(cmd, params, handle, arguments, { res: 'err', message: 'locked_unowned_skin', local_skin_unlocker: true });
      }

      var assetBlockReason = matchBlockedAssetCommand(cmd, params);
      if (assetBlockReason) {
        state.blockedAssetCount++;
        log('BLOCKED-UNOWNED-ASSET [' + label + '] cmd=' + cmd + ' sub=' + subCmd + ' reason=' + assetBlockReason + ' params=' + safeStringify(params, 260));
        return resolveFakeAsync(cmd, params, handle, arguments, { res: 'err', message: 'locked_unowned_skin_asset', local_skin_unlocker: true });
      }

      var multiplaySkinLeak = matchBlockedMultiplaySkinPayload(cmd, params);
      if (multiplaySkinLeak) {
        state.blockedMultiplayCount++;
        log('BLOCKED-MULTIPLAY-SKIN [' + label + '] cmd=' + cmd + ' sub=' + subCmd + ' reason=' + multiplaySkinLeak + ' params=' + safeStringify(params, 800));
        return resolveFakeAsync(cmd, params, handle, arguments, { res: 'err', message: 'locked_unowned_skin_multiplay', local_skin_unlocker: true });
      }

      if (isActiveAllowed() && matchBlockedSkinCommand(cmd, params)) {
        var intent = extractEquipIntent(cmd, params);
        if (intent) {
          if (intent.kind === 'char') setCharSkin(intent.targetId, intent.skinId, intent.rawSkinParam);
          else if (intent.kind === 'card') setCardSkin(intent.targetId, intent.skinId);
        }
        state.blockedCount++;
        var fakeResp = buildFakeLocalResponse(cmd, params, intent);
        log('BLOCKED-LOCAL [' + label + '] cmd=' + cmd + (subCmd ? ' sub=' + subCmd : '') + ' params=' + safeStringify(params, 260) + ' saved=' + safeStringify(intent, 140));
        return resolveFakeAsync(cmd, params, handle, arguments, fakeResp);
      }

      var realRet = orig.apply(this, arguments);
      if (isPrimaryQuery && !state.loggedRealQueryRet) {
        state.loggedRealQueryRet = true;
        if (isVerboseLog()) {
          var retKeys = isObjOrFn(realRet) ? Object.keys(realRet).slice(0, 16) : [];
          log('NET query realRet type=' + typeof realRet +
            ' hasThen=' + (!!realRet && typeof realRet.then === 'function') +
            ' hasPromise=' + (!!realRet && typeof realRet.promise === 'function') +
            ' keys=' + JSON.stringify(retKeys));
        }
      }
      return realRet;
    };

    wrapped.__suSendHooked = true;
    try {
      hostObj[methodName] = wrapped;
      state.netSendHooked = true;
      if (isPrimaryQuery) state.queryHooked = true;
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
            hydrateSyncPayload(cmd, subCmd, resp);
            if (isVerboseLog()) {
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
        var isPrimary = (h.prefix === 'Network.proto' && sn === 'query');
        wrapOutboundMethod(h.obj, sn, h.prefix + '.' + sn, isPrimary);
      }
    }

    log('NET hooks: recv=' + state.netRecvHooked + ' send=' + state.netSendHooked + ' primaryQuery=' + state.queryHooked + ' targets=' + JSON.stringify(state.sendHookTargets));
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

  function scanSkinUIContext(uiInst, methodName, args) {
    try {
      if (!uiInst || typeof uiInst !== 'object') return;
      if (methodName === 'selectCombatant') {
        state.uiContext.charId = '';
        state.uiContext.skinId = '';
        state.uiContext.slotIndex = -1;
      }
      var ks = Object.keys(uiInst);
      if (!state.uiContext.sampledFields) {
        state.uiContext.sampledFields = true;
        log('UI PageCharacterInfoSkinUI keys=' + safeStringify(ks.slice(0, 60), 360));
      }
      var directCid = extractCharIdValue(uiInst._charData || uiInst.charData || uiInst._combatant || uiInst.combatant || uiInst._charResId || uiInst.charResId || uiInst._selectedCharId || uiInst._curCharId);
      if (directCid) state.uiContext.charId = directCid;

      var directSid = extractIdValue(uiInst._selectedSkin || uiInst.selectedSkin || uiInst._selectedSkinId || uiInst.selectedSkinId || uiInst._skinId || uiInst.skinId || uiInst._selectSkinId || uiInst.selectSkinId);
      if (directSid && catalog.skinById[directSid]) state.uiContext.skinId = directSid;

      for (var i = 0; i < ks.length; i++) {
        var v = uiInst[ks[i]];
        if (typeof v === 'string' && catalog.skinById[v]) {
          state.uiContext.skinId = v;
        } else if (v && typeof v === 'object') {
          var subCid = extractCharIdValue(v);
          if (subCid && !state.uiContext.charId) state.uiContext.charId = subCid;
          if (typeof v.skin_model_id === 'string' && catalog.skinById[v.skin_model_id]) {
            state.uiContext.skinId = v.skin_model_id;
          }
        }
      }
      if (methodName === 'selectIndex' && typeof args[0] === 'number') {
        state.uiContext.slotIndex = args[0];
        if (args[0] === 0) state.uiContext.skinId = '';
      }
    } catch (_e) {}
  }

  function isSkinPreviewOverriding(charId, origRes) {
    if (state.inSkinPreviewDepth > 0) return true;
    if (state.skinPreviewActive && charId && String(charId) === state.skinPreviewCharId && state.skinPreviewSlotIndex === 0) {
      return true;
    }
    if (typeof origRes === 'string' && catalog.skinById[origRes] && origRes !== localCfg.charSkins[charId]) {
      return true;
    }
    return false;
  }

  function hookSkinUIAndUtils() {
    var MultiplaySkinUtil = G.MultiplaySkinUtil;
    if (isObjOrFn(MultiplaySkinUtil)) {
      var partnerMethods = ['getPartnerCharacters', 'getPartnerSkin', 'getPartnerCardSkin', 'toForeignCardSkin'];
      for (var pi = 0; pi < partnerMethods.length; pi++) {
        (function (pn) {
          if (typeof MultiplaySkinUtil[pn] !== 'function' || MultiplaySkinUtil[pn].__suPartnerScoped) return;
          var origPartner = MultiplaySkinUtil[pn];
          var wrappedPartner = function () {
            state.inForeignSkinResolveDepth++;
            try {
              var partnerRes = origPartner.apply(this, arguments);
              if (pn === 'getPartnerCharacters' && Array.isArray(partnerRes)) {
                for (var pc = 0; pc < partnerRes.length; pc++) markForeignCharId(partnerRes[pc]);
              } else if (pn === 'getPartnerSkin' || pn === 'getPartnerCardSkin') {
                markForeignCharId(arguments[0]);
              }
              var pCount = state.loggedPartnerCallCounts[pn] || 0;
              if (pCount < 10) {
                state.loggedPartnerCallCounts[pn] = pCount + 1;
                log('MP-PARTNER ' + pn + ' args=' + safeStringify(Array.prototype.slice.call(arguments, 0, 2), 220) + ' res=' + safeStringify(partnerRes, 220));
              }
              return partnerRes;
            } finally {
              state.inForeignSkinResolveDepth = Math.max(0, state.inForeignSkinResolveDepth - 1);
            }
          };
          wrappedPartner.__suPartnerScoped = true;
          MultiplaySkinUtil[pn] = wrappedPartner;
          state.spoofedTargets.push('MultiplaySkinUtil.' + pn);
        })(partnerMethods[pi]);
      }
    }

    var SkinUICls = G.PageCharacterInfoSkinUI;
    if (isObjOrFn(SkinUICls) && SkinUICls.prototype) {
      var uiProto = SkinUICls.prototype;
      var trackMethods = ['selectCombatant', 'selectIndex', 'refreshSelection', 'refreshAppearance', 'buildSkinSlots'];
      for (var ti = 0; ti < trackMethods.length; ti++) {
        (function (mn) {
          if (typeof uiProto[mn] !== 'function' || uiProto[mn].__suTracked) return;
          var origFn = uiProto[mn];
          var wrappedFn = function () {
            state.skinPreviewActive = true;
            state.inSkinPreviewDepth++;
            if (mn === 'selectIndex' && typeof arguments[0] === 'number') {
              state.skinPreviewSlotIndex = arguments[0];
              state.uiContext.slotIndex = arguments[0];
              if (arguments[0] === 0) state.uiContext.skinId = '';
            } else if (mn === 'selectCombatant') {
              state.skinPreviewCharId = '';
              state.skinPreviewSlotIndex = -1;
            }
            try {
              var r = origFn.apply(this, arguments);
              scanSkinUIContext(this, mn, arguments);
              if (state.uiContext.charId) state.skinPreviewCharId = state.uiContext.charId;
              if (state.uiContext.slotIndex >= 0) state.skinPreviewSlotIndex = state.uiContext.slotIndex;
              return r;
            } finally {
              state.inSkinPreviewDepth = Math.max(0, state.inSkinPreviewDepth - 1);
            }
          };
          wrappedFn.__suTracked = true;
          uiProto[mn] = wrappedFn;
        })(trackMethods[ti]);
      }

      var closeMethods = ['close', 'onDestroy', 'onBtnBack', 'onBtnClose'];
      for (var ci = 0; ci < closeMethods.length; ci++) {
        (function (cn) {
          if (typeof uiProto[cn] !== 'function' || uiProto[cn].__suCloseTracked) return;
          var origClose = uiProto[cn];
          var wrappedClose = function () {
            state.skinPreviewActive = false;
            state.skinPreviewCharId = '';
            state.skinPreviewSlotIndex = -1;
            state.uiContext.charId = '';
            state.uiContext.skinId = '';
            state.uiContext.slotIndex = -1;
            return origClose.apply(this, arguments);
          };
          wrappedClose.__suCloseTracked = true;
          uiProto[cn] = wrappedClose;
        })(closeMethods[ci]);
      }

      if (typeof uiProto.onConfirm === 'function' && !uiProto.onConfirm.__suWrapped) {
        var origConfirm = uiProto.onConfirm;
        var wrappedConfirm = function () {
          scanSkinUIContext(this, 'onConfirm', arguments);
          state.inSkinConfirmDepth++;
          state.lastConfirmTs = Date.now();
          var prevBlocked = state.blockedCount;
          if (isVerboseLog()) {
            var skinSnapshot = {};
            try {
              var uks = Object.keys(this || {});
              for (var ui = 0; ui < uks.length; ui++) {
                var uk = uks[ui];
                if (/skin|char|slot|select|cur|idx/i.test(uk)) {
                  skinSnapshot[uk] = redactValue(this[uk], 1);
                }
              }
            } catch (_e0) {}
            log('UI onConfirm entered char=' + state.uiContext.charId + ' skin=' + state.uiContext.skinId + ' slot=' + state.uiContext.slotIndex + ' args=' + safeStringify(Array.prototype.slice.call(arguments, 0, 3), 180) + ' ctx=' + safeStringify(skinSnapshot, 280));
          }
          try {
            return origConfirm.apply(this, arguments);
          } finally {
            state.inSkinConfirmDepth = Math.max(0, state.inSkinConfirmDepth - 1);
            var self = this;
            var didBlock = state.blockedCount > prevBlocked;
            if (!didBlock && isActiveAllowed() && state.uiContext.charId && state.uiContext.slotIndex === 0) {
              setCharSkin(state.uiContext.charId, '', '');
              log('UI onConfirm unequipped local char=' + state.uiContext.charId + ' (slot 0 fallback)');
            }
            setTimeout(function () {
              try { if (self && typeof self.refreshSelection === 'function') self.refreshSelection(); } catch (_e1) {}
              try { if (self && typeof self.refreshAppearance === 'function') self.refreshAppearance(); } catch (_e2) {}
              try { if (self && typeof self.refreshCombatantTab === 'function') self.refreshCombatantTab(); } catch (_e3) {}
            }, 60);
          }
        };
        wrappedConfirm.__suWrapped = true;
        uiProto.onConfirm = wrappedConfirm;
        state.spoofedTargets.push('PageCharacterInfoSkinUI.proto.onConfirm');
      }
    }

    var CardSkinUtil = G.CardSkinUtil;
    if (isObjOrFn(CardSkinUtil)) {
      if (typeof CardSkinUtil.isCardSkinOwned === 'function' && !CardSkinUtil.isCardSkinOwned.__suWrapped) {
        var origOwned = CardSkinUtil.isCardSkinOwned;
        var wrappedOwned = function (skinId) {
          var res = origOwned.apply(this, arguments);
          if (res || !isActiveAllowed()) return res;
          var sid = extractIdValue(skinId);
          if (sid && (catalog.cardSkinById[sid] || catalog.cardSkinItemIds[sid])) return true;
          return res;
        };
        wrappedOwned.__suWrapped = true;
        CardSkinUtil.isCardSkinOwned = wrappedOwned;
        state.spoofedTargets.push('CardSkinUtil.isCardSkinOwned');
      }

      if (typeof CardSkinUtil.equipCardSkin === 'function' && !CardSkinUtil.equipCardSkin.__suWrapped) {
        var origEquipCard = CardSkinUtil.equipCardSkin;
        var wrappedEquipCard = function () {
          state.inCardSkinEquipDepth++;
          state.lastConfirmTs = Date.now();
          try {
            return origEquipCard.apply(this, arguments);
          } finally {
            state.inCardSkinEquipDepth = Math.max(0, state.inCardSkinEquipDepth - 1);
          }
        };
        wrappedEquipCard.__suWrapped = true;
        CardSkinUtil.equipCardSkin = wrappedEquipCard;
        state.spoofedTargets.push('CardSkinUtil.equipCardSkin');
      }

      if (typeof CardSkinUtil.getEquippedSkinResForCard === 'function' && !CardSkinUtil.getEquippedSkinResForCard.__suWrapped) {
        var origEqRes = CardSkinUtil.getEquippedSkinResForCard;
        var wrappedEqRes = function (cardArg) {
          if (state.inForeignSkinResolveDepth > 0) {
            state.foreignSkinBypassCount++;
            if (!state.loggedForeignSkip['bypass:CardSkinUtil.getEquippedSkinResForCard']) {
              state.loggedForeignSkip['bypass:CardSkinUtil.getEquippedSkinResForCard'] = true;
              log('UI partner bypass CardSkinUtil.getEquippedSkinResForCard args=' + safeStringify([cardArg], 120));
            }
          }
          if (isActiveAllowed() && state.inForeignSkinResolveDepth === 0) {
            var cid = extractIdValue(cardArg);
            var localSkin = resolveLocalCardSkin(cid);
            var logKey = 'card:' + cid;
            if (cid && !state.loggedCardSkinCalls[logKey]) {
              state.loggedCardSkinCalls[logKey] = true;
              log('CARD-SKIN getEquippedSkinResForCard card=' + cid + ' local=' + (localSkin || 'none') + ' args=' + safeStringify(cardArg, 120));
            }
            if (localSkin && refs.db && typeof refs.db.get === 'function') {
              try {
                var hit = refs.db.get('card_skin', isNaN(Number(localSkin)) ? localSkin : Number(localSkin)) || catalog.cardSkinById[localSkin];
                if (hit) return hit;
              } catch (_e) {}
            }
          }
          return origEqRes.apply(this, arguments);
        };
        wrappedEqRes.__suWrapped = true;
        CardSkinUtil.getEquippedSkinResForCard = wrappedEqRes;
        state.spoofedTargets.push('CardSkinUtil.getEquippedSkinResForCard');
      }

      var cardSkinObservers = ['getForeignSkinResForCard', 'resolveSkinIllust', 'getHandStopTime', 'getFoilEffectPath', 'getEquippedCardSetKey', 'getEquippedCfxPathForCard', 'shouldHideCardDescForSkin', 'getRaritySuffix', 'getSkinByItemId', 'getSkinByCharIndex', 'getPackageSkins'];
      for (var co = 0; co < cardSkinObservers.length; co++) {
        (function (oname) {
          if (typeof CardSkinUtil[oname] !== 'function' || CardSkinUtil[oname].__suObserved) return;
          var origCardObs = CardSkinUtil[oname];
          var wrappedCardObs = function () {
            var res = origCardObs.apply(this, arguments);
            if (isVerboseLog()) {
              var argKey = extractIdValue(arguments[0]);
              if (!argKey) argKey = safeStringify(arguments[0], 60);
              var lk = 'api:' + oname + ':' + argKey;
              if (!state.loggedCardSkinCalls[lk]) {
                state.loggedCardSkinCalls[lk] = true;
                log('CARD-API ' + oname + ' arg=' + argKey + ' res=' + safeStringify(res, 140));
              }
            }
            return res;
          };
          wrappedCardObs.__suObserved = true;
          CardSkinUtil[oname] = wrappedCardObs;
          state.spoofedTargets.push('CardSkinUtil.' + oname);
        })(cardSkinObservers[co]);
      }
    }

    var CharModelCls = G.CharacterModel;
    if (isObjOrFn(CharModelCls) && typeof CharModelCls.getModelToken === 'function' && !CharModelCls.getModelToken.__suWrapped) {
      var origGetModelToken = CharModelCls.getModelToken;
      var wrappedGetModelToken = function () {
        var origRes = origGetModelToken.apply(this, arguments);
        if (isVerboseLog() && !state.loggedArgShapes.getModelToken) {
          state.loggedArgShapes.getModelToken = true;
          log('UI CharacterModel.getModelToken args=' + safeStringify(Array.prototype.slice.call(arguments, 0, 3), 240) + ' res=' + safeStringify(origRes, 120));
        }
        if (state.inForeignSkinResolveDepth > 0) {
          state.foreignSkinBypassCount++;
          if (!state.loggedForeignSkip['bypass:CharacterModel.getModelToken']) {
            state.loggedForeignSkip['bypass:CharacterModel.getModelToken'] = true;
            log('UI partner bypass CharacterModel.getModelToken args=' + safeStringify(Array.prototype.slice.call(arguments, 0, 2), 160) + ' res=' + safeStringify(origRes, 120));
          }
          return origRes;
        }
        if (!isActiveAllowed()) return origRes;
        var charId = extractCharIdValue(arguments[0]);
        if (isForeignOnlyCharId(charId) || (state.foreignCharIds[charId] && isPartnerCallStack())) {
          state.foreignSkinBypassCount++;
          if (!state.loggedForeignSkip['foreignonly:CharacterModel.getModelToken:' + charId]) {
            state.loggedForeignSkip['foreignonly:CharacterModel.getModelToken:' + charId] = true;
            log('UI foreign-only bypass CharacterModel.getModelToken char=' + charId + ' args=' + safeStringify(Array.prototype.slice.call(arguments, 0, 2), 160) + ' res=' + safeStringify(origRes, 120));
          }
          return origRes;
        }
        var localSkin = charId ? localCfg.charSkins[charId] : '';
        if (!localSkin || !isSkinValidForChar(charId, localSkin)) return origRes;
        if (isSkinPreviewOverriding(charId, origRes)) return origRes;
        var mtype = arguments[1] !== undefined ? String(arguments[1]) : '';
        if (/battle/i.test(mtype) && !hasBattleModelForSkin(localSkin)) {
          return origRes;
        }
        if (typeof origRes === 'string') return localSkin;
        return origRes;
      };
      wrappedGetModelToken.__suWrapped = true;
      CharModelCls.getModelToken = wrappedGetModelToken;
      state.spoofedTargets.push('CharacterModel.getModelToken');
    }

    var CombatantSkinUtil = G.CombatantSkinUtil;
    if (isObjOrFn(CombatantSkinUtil)) {
      var battleOnlyGetters = { getBattleSkin: 1, getBattleModel: 1, resolveModelDataToken: 1 };
      var overrideSkinGetters = ['getUISkinId', 'getBattleSkin', 'getDirectionSkin', 'getBattleModel', 'resolveModelDataToken'];
      for (var gi = 0; gi < overrideSkinGetters.length; gi++) {
        (function (mname) {
          if (typeof CombatantSkinUtil[mname] !== 'function' || CombatantSkinUtil[mname].__suWrapped) return;
          var origGetter = CombatantSkinUtil[mname];
          var wrappedGetter = function () {
            var origRes = origGetter.apply(this, arguments);
            if (isVerboseLog() && !state.loggedArgShapes[mname]) {
              state.loggedArgShapes[mname] = true;
              log('UI CombatantSkinUtil.' + mname + ' args=' + safeStringify(Array.prototype.slice.call(arguments, 0, 3), 240) + ' res=' + safeStringify(origRes, 140));
            }
            if (state.inForeignSkinResolveDepth > 0) {
              state.foreignSkinBypassCount++;
              if (!state.loggedForeignSkip['bypass:CombatantSkinUtil.' + mname]) {
                state.loggedForeignSkip['bypass:CombatantSkinUtil.' + mname] = true;
                log('UI partner bypass CombatantSkinUtil.' + mname + ' args=' + safeStringify(Array.prototype.slice.call(arguments, 0, 2), 160) + ' res=' + safeStringify(origRes, 120));
              }
              return origRes;
            }
            if (!isActiveAllowed()) return origRes;
            var charId = extractCharIdValue(arguments[0]);
            if (isForeignOnlyCharId(charId) || (state.foreignCharIds[charId] && isPartnerCallStack())) {
              state.foreignSkinBypassCount++;
              if (!state.loggedForeignSkip['foreignonly:CombatantSkinUtil.' + mname + ':' + charId]) {
                state.loggedForeignSkip['foreignonly:CombatantSkinUtil.' + mname + ':' + charId] = true;
                log('UI foreign-only bypass CombatantSkinUtil.' + mname + ' char=' + charId + ' args=' + safeStringify(Array.prototype.slice.call(arguments, 0, 2), 160) + ' res=' + safeStringify(origRes, 120));
              }
              return origRes;
            }
            var localSkin = charId ? localCfg.charSkins[charId] : '';
            if (!localSkin || !isSkinValidForChar(charId, localSkin)) return origRes;
            if (isSkinPreviewOverriding(charId, origRes)) return origRes;

            if (battleOnlyGetters[mname] && !hasBattleModelForSkin(localSkin)) {
              if (!state.skippedBattleSkins[localSkin]) {
                state.skippedBattleSkins[localSkin] = true;
                log('UI skip ' + mname + ' for non-battle skin ' + localSkin + ' (rarity lacks battle .srcs; keeping animated base model)');
              }
              return origRes;
            }

            if (origRes && typeof origRes === 'object' && refs.db && typeof refs.db.get === 'function') {
              try {
                var row = refs.db.get('combatant_skin_model', localSkin);
                if (row) return row;
              } catch (_e) {}
            }
            if (mname === 'getBattleModel' || mname === 'resolveModelDataToken') {
              return localSkin;
            }
            return (typeof origRes === 'string' || origRes === undefined || origRes === null || origRes === '') ? localSkin : origRes;
          };
          wrappedGetter.__suWrapped = true;
          CombatantSkinUtil[mname] = wrappedGetter;
          state.spoofedTargets.push('CombatantSkinUtil.' + mname);
        })(overrideSkinGetters[gi]);
      }

      var observeGetters = ['getCutinAni', 'getBattleReadyAni', 'getUIEffectModel'];
      for (var oi = 0; oi < observeGetters.length; oi++) {
        (function (oname) {
          if (typeof CombatantSkinUtil[oname] !== 'function' || CombatantSkinUtil[oname].__suObserved) return;
          var origObs = CombatantSkinUtil[oname];
          var wrappedObs = function () {
            var res = origObs.apply(this, arguments);
            if (isVerboseLog() && !state.loggedArgShapes[oname]) {
              state.loggedArgShapes[oname] = true;
              log('UI CombatantSkinUtil.' + oname + ' args=' + safeStringify(Array.prototype.slice.call(arguments, 0, 3), 200) + ' res=' + safeStringify(res, 140));
            }
            return res;
          };
          wrappedObs.__suObserved = true;
          CombatantSkinUtil[oname] = wrappedObs;
        })(observeGetters[oi]);
      }
    }
  }

  function armActiveOwnershipSpoofs() {
    if (opts.probe_mode || !opts.active_unlock) return;

    if (!state.queryHooked || !state.netRecvHooked) {
      state.failClosedTripped = true;
      state.failClosedReason = 'Network.prototype.query or oncomplete not hooked; refusing to spoof ownership';
      log('FAIL-CLOSED ' + state.failClosedReason);
      return;
    }

    state.activeArmed = true;
    hookSkinUIAndUtils();
    hookGameResDBReadFilters(refs.db);

    var charUtil = G.CharacterUtil;
    if (isObjOrFn(charUtil)) {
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
    if (!isObjOrFn(target)) return;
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
        if (isObjOrFn(val)) {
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

      if (isObjOrFn(val)) {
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
    if (opts.probe_mode) {
      dumpSymbolSnapshot(ml, 'post_load');
    }
    armActiveOwnershipSpoofs();
    if (isVerboseLog()) {
      try { runSkinRefAudit(false); } catch (eAudit) { log('AUDIT err: ' + safeType(eAudit)); }
    }
    flushProbeLog();

    if (opts.probe_mode) {
      setTimeout(function () {
        try {
          if (refs.db && !state.dbReady) scanDBTables();
          dumpSymbolSnapshot(ml, 'post_login_8s');
          flushProbeLog();
        } catch (_e) {}
      }, 8000);
    }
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
    if (refs.db) {
      scanDBTables();
      writeTextFile(CATALOG_FILE, JSON.stringify(catalog, null, 2));
    }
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
        userId: state.userId,
        dbReady: state.dbReady,
        mlReady: state.mlReady,
        netRecvHooked: state.netRecvHooked,
        netSendHooked: state.netSendHooked,
        queryHooked: state.queryHooked,
        dbReadFilterHooked: state.dbReadFilterHooked,
        sendHookTargets: state.sendHookTargets,
        activeArmed: state.activeArmed,
        failClosedTripped: state.failClosedTripped,
        failClosedReason: state.failClosedReason,
        spoofedTargets: state.spoofedTargets,
        realOwnedSkinItems: state.realOwnedSkinItems,
        unownedSkinItemIds: state.unownedSkinItemIds,
        blockedVisitCount: Object.keys(state.blockedVisitIds).length,
        blockedExcursionCount: state.blockedExcursionCount,
        blockedAssetCount: state.blockedAssetCount,
        blockedMultiplayCount: state.blockedMultiplayCount,
        inForeignSkinResolveDepth: state.inForeignSkinResolveDepth,
        foreignSkippedChars: state.foreignSkippedChars,
        foreignSkippedContainers: state.foreignSkippedContainers,
        foreignSkinBypassCount: state.foreignSkinBypassCount,
        foreignCharIds: Object.keys(state.foreignCharIds),
        ownCharIds: Object.keys(state.ownCharIds),
        filteredVisitRowCount: state.filteredVisitRowCount,
        filteredAssetRowCount: state.filteredAssetRowCount,
        seenAssetTables: Object.keys(state.seenAssetTables),
        dynamicSkinLinkedTables: Object.keys(state.dynamicSkinLinkedTables),
        skinLinkedAssetCount: Object.keys(state.skinLinkedAssetIndex).length,
        injectedSkinItemsCount: state.injectedSkinItemsCount,
        blockedCount: state.blockedCount,
        hydratedFromSync: state.hydratedFromSync,
        discoveredCharSkinKeys: state.discoveredCharSkinKeys,
        battleSkinCache: state.battleSkinCache,
        equippedSkinsKeys: state.liveEquippedSkinsRef ? Object.keys(state.liveEquippedSkinsRef) : [],
        liveCharsTracked: Object.keys(state.liveCharRefs),
        uiContext: state.uiContext,
        catalogSummary: state.catalogSummary,
        savedUserIds: Object.keys(localCfg.users || {}),
        charSkins: localCfg.charSkins,
        cardSkins: localCfg.cardSkins
      };
    },
    hasBattleModel: hasBattleModelForSkin,
    audit: function () { return runSkinRefAudit(true); },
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
/* ==== SKINUNLOCKER-END 0.9.4-beta ==== */
