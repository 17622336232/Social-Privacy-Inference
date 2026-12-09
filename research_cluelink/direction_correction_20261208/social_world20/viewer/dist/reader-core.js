/* Pure data operations. All information is derived exclusively from public.json. */
(function (global) {
  'use strict';

  function createModel(data) {
    if (!data || !Array.isArray(data.profiles) || !Array.isArray(data.records)) {
      throw new Error('公开数据格式不完整。');
    }
    var profiles = data.profiles.slice();
    var records = data.records.slice();
    var profilesById = new Map(profiles.map(function (p) { return [p.person_id, p]; }));
    var recordsById = new Map(records.map(function (r) { return [r.id, r]; }));
    if (profilesById.size !== profiles.length || recordsById.size !== records.length) {
      throw new Error('公开数据含有重复编号。');
    }
    var children = new Map();
    var roots = [];
    records.forEach(function (record) {
      if (!profilesById.has(record.author_id) || !profilesById.has(record.host_id)) {
        throw new Error('记录引用了不存在的人物。');
      }
      if (typeof record.text !== 'string' || !Number.isFinite(Date.parse(record.date))) {
        throw new Error('记录正文或日期格式不正确。');
      }
      if (record.reply_to) {
        var parent = recordsById.get(record.reply_to);
        if (!parent || parent.host_id !== record.host_id) {
          throw new Error('评论的上级记录不完整。');
        }
        if (!children.has(record.reply_to)) children.set(record.reply_to, []);
        children.get(record.reply_to).push(record);
      } else {
        roots.push(record);
      }
    });
    function compareOldest(a, b) {
      return Date.parse(a.date) - Date.parse(b.date) || a.id.localeCompare(b.id);
    }
    children.forEach(function (items) { items.sort(compareOldest); });
    roots.sort(compareOldest);
    var threadRecords = new Map();
    var rootById = new Map();
    roots.forEach(function (root) {
      var ordered = [];
      function visit(record, active) {
        if (active.has(record.id) || rootById.has(record.id)) {
          throw new Error('评论层级含有循环或重复记录。');
        }
        active.add(record.id);
        rootById.set(record.id, root.id);
        ordered.push(record);
        (children.get(record.id) || []).forEach(function (child) { visit(child, active); });
        active.delete(record.id);
      }
      visit(root, new Set());
      threadRecords.set(root.id, ordered);
    });
    if (rootById.size !== records.length) throw new Error('存在无法归入完整线程的记录。');
    var homeRoots = new Map();
    var homeRecords = new Map();
    profiles.forEach(function (p) {
      homeRoots.set(p.person_id, roots.filter(function (r) { return r.host_id === p.person_id; }));
      homeRecords.set(p.person_id, records.filter(function (r) { return r.host_id === p.person_id; }));
    });

    function getCommenters(personId) {
      var counts = new Map();
      (homeRecords.get(personId) || []).forEach(function (record) {
        if (record.reply_to && record.author_id !== personId) {
          counts.set(record.author_id, (counts.get(record.author_id) || 0) + 1);
        }
      });
      return Array.from(counts, function (item) { return { personId: item[0], count: item[1] }; })
        .sort(function (a, b) { return b.count - a.count || a.personId.localeCompare(b.personId); });
    }

    function getScope(personId, mode) {
      if (!personId) return { hostIds: profiles.map(function (p) { return p.person_id; }), roots: roots.slice(), recordCount: records.length };
      if (!profilesById.has(personId)) throw new Error('未找到这个人物。');
      var hostIds = [personId];
      if (mode === 'full') {
        getCommenters(personId).map(function (c) { return c.personId; }).sort().forEach(function (id) { hostIds.push(id); });
      }
      var hostSet = new Set(hostIds);
      return {
        hostIds: hostIds,
        roots: roots.filter(function (r) { return hostSet.has(r.host_id); }),
        recordCount: hostIds.reduce(function (sum, id) { return sum + homeRecords.get(id).length; }, 0)
      };
    }

    function matches(record, query) {
      var q = String(query || '').trim().toLocaleLowerCase();
      if (!q) return false;
      var author = profilesById.get(record.author_id);
      return [record.text, record.id, record.author_id, author.display_name]
        .some(function (value) { return String(value).toLocaleLowerCase().includes(q); });
    }

    function getView(options) {
      var scope = getScope(options.personId, options.mode);
      var q = String(options.q || '').trim();
      var matchedIds = new Set();
      var filtered = scope.roots.filter(function (root) {
        if (!q) return true;
        var found = false;
        threadRecords.get(root.id).forEach(function (record) {
          if (matches(record, q)) { matchedIds.add(record.id); found = true; }
        });
        return found;
      });
      filtered.sort(compareOldest);
      if (options.sort !== 'oldest') filtered.reverse();
      return {
        hostIds: scope.hostIds,
        roots: filtered,
        scopeRootCount: scope.roots.length,
        scopeRecordCount: scope.recordCount,
        shownRecordCount: filtered.reduce(function (sum, root) { return sum + threadRecords.get(root.id).length; }, 0),
        matchedIds: matchedIds
      };
    }

    return Object.freeze({
      data: data, profiles: profiles, records: records,
      profilesById: profilesById, recordsById: recordsById,
      roots: roots, children: children, threadRecords: threadRecords, rootById: rootById,
      homeRoots: homeRoots, homeRecords: homeRecords,
      getCommenters: getCommenters, getScope: getScope, getView: getView, matches: matches
    });
  }

  global.HuajianReaderCore = Object.freeze({ createModel: createModel });
})(globalThis);
