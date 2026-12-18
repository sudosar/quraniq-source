/*
 * Unit tests for player levels, days played, backup/restore and the score
 * submission (js/utils.js), plus the Apps Script's active-player filter.
 * No browser and no network: utils.js runs in a sandbox with stubs.
 *
 * Run: node tests/levels_test.js
 */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.join(__dirname, '..');

/** Load utils.js as a page with the given localStorage contents would. */
function loadUtils(store = {}, fetchStub = async () => { throw new Error('offline'); }) {
    const data = Object.fromEntries(Object.entries(store).map(([k, v]) => [k, typeof v === 'string' ? v : JSON.stringify(v)]));
    const ctx = vm.createContext({
        localStorage: {
            getItem: k => (k in data ? data[k] : null),
            setItem: (k, v) => { data[k] = String(v); },
            removeItem: k => { delete data[k]; }
        },
        crypto: require('crypto').webcrypto,
        console: { log() { }, warn() { }, error() { } },
        fetch: (...a) => fetchStub(...a),
        btoa, atob, escape, unescape, setTimeout, clearTimeout, AbortController
    });
    const run = code => vm.runInContext(code, ctx);
    run(fs.readFileSync(path.join(ROOT, 'js/utils.js'), 'utf8'));
    return { run, data, json: code => JSON.parse(run(`JSON.stringify(${code})`)) };
}

const mode = (played, won, maxStreak, lastDay = 700) =>
    ({ played, won, streak: 0, maxStreak, lastDay, distribution: {} });
// n distinct refs, spread over the first `surahs` surahs
const refs = (n, surahs) => Array.from({ length: n }, (_, i) => `${(i % surahs) + 1}:${Math.floor(i / surahs) + 1}`);

const tests = {
    'each gate is exact, and missing any one holds the level back'() {
        const { run, json } = loadUtils();
        const levels = json('PLAYER_LEVELS');
        assert.deepStrictEqual(levels.map(l => l.icon), ['🔍', '🌱', '📗', '📚', '🌙', '🌟', '🏆', '👑']);
        levels.forEach(l => {
            const exact = { days: 0, verses: 0, surahs: 0, play: 0, ...l.gates };
            assert.strictEqual(run(`computeLevel(${JSON.stringify(exact)})`), l.level, l.title);
            Object.keys(l.gates).forEach(g => {
                const short = { ...exact, [g]: exact[g] - 1 };
                assert(run(`computeLevel(${JSON.stringify(short)})`) < l.level, `${l.title} without ${g}`);
            });
        });
    },
    'review examples land where the review said'() {
        const { run } = loadUtils();
        const level = m => run(`computeLevel(${JSON.stringify(m)})`);
        assert.strictEqual(level({ days: 89, verses: 1829, surahs: 111, play: 94 }), 5);
        assert.strictEqual(level({ days: 200, verses: 3742, surahs: 114, play: 33 }), 5); // weak but daily
        assert.strictEqual(level({ days: 40, verses: 624, surahs: 80, play: 97 }), 4);    // strong, 10% coverage
        assert.strictEqual(level({ days: 400, verses: 4989, surahs: 114, play: 99 }), 7); // Hafiz needs 100
    },
    'play score ignores Hive wins, and 100 survives 1 loss in 140 but not in 139'() {
        const { run } = loadUtils();
        const play = s => run(`getPlayScore(${JSON.stringify(s)})`);
        assert.strictEqual(play({ harf: mode(10, 5, 3), roothive: mode(100, 100, 3) }), 38);
        assert.strictEqual(play({ harf: mode(140, 139, 30) }), 100);
        assert.strictEqual(play({ harf: mode(139, 138, 30) }), 99);
        assert.strictEqual(play({ harf: mode(500, 500, 90) }), 100);
        assert.strictEqual(play({}), 0);
    },
    'days start from the most-played game and each new day counts once'() {
        const { run, json } = loadUtils({ quraniq_stats_v2: { harf: mode(89, 88, 30, 715), scramble: mode(50, 40, 9, 716) } });
        assert.strictEqual(json('loadProgress()').days, 89);
        run('recordDayPlayed(716); recordDayPlayed(717); recordDayPlayed(717); recordDayPlayed(717);');
        assert.deepStrictEqual(json('loadProgress()'), { days: 90, lastDay: 717, highestLevel: 0, showNote: true });
    },
    'a brand new player gets no "levels changed" note'() {
        assert.strictEqual(loadUtils().json('loadProgress()').showNote, false);
    },
    'an earned level is kept after a bad run'() {
        const { run, data } = loadUtils({
            quraniq_stats_v2: { harf: mode(60, 40, 10) }, quraniq_verses: { refs: refs(1248, 100) }
        });
        assert.strictEqual(run('getPlayerLevel().level'), 5);
        data.quraniq_stats_v2 = JSON.stringify({ harf: mode(300, 40, 10) }); // play score now 19
        assert.strictEqual(run('getPlayerLevel().level'), 5);
        assert.strictEqual(run('getPlayerLevel().next.title'), 'Distinguished Student');
    },
    'next-step text lists only unmet requirements'() {
        const { run } = loadUtils({
            quraniq_stats_v2: { harf: mode(89, 87, 40) }, quraniq_verses: { refs: refs(1829, 111) }
        });
        assert.strictEqual(run('nextLevelText(getPlayerLevel())'), '1,289 more verses and 31 more days to Distinguished Student');
        assert.strictEqual(run('nextLevelText({ next: PLAYER_LEVELS[7], unmet: [{ gate: "days", have: 364, need: 365 }, { gate: "play", have: 97, need: 100 }] })'),
            '1 more day and a play score of 100 (yours is 97) to Hafiz');
    },
    'impossible refs never count as a surah'() {
        const { run } = loadUtils({ quraniq_verses: { refs: ['1:1', '115:1'] } });
        assert.strictEqual(run('getVerseStats().uniqueSurahs'), 1);
    },
    'backup carries days and highest level to a new device'() {
        const a = loadUtils({
            quraniq_stats_v2: { harf: mode(5, 1, 1, 700) },
            quraniq_progress_v1: { days: 150, lastDay: 700, highestLevel: 6, showNote: false }
        });
        const b = loadUtils({ quraniq_progress_v1: { days: 1, lastDay: 701, highestLevel: 1, showNote: false } });
        assert.strictEqual(b.json(`importProgress(${JSON.stringify(a.run('exportProgress()'))})`).success, true);
        assert.deepStrictEqual(b.json('loadProgress()'), { days: 151, lastDay: 701, highestLevel: 6, showNote: false });
        assert.strictEqual(b.run('getPlayerLevel().level'), 6);
    },
    'a backup from before levels existed starts from its stats'() {
        const old = 'QIQ:' + btoa(JSON.stringify({ v: 2, stats: { wordle: mode(89, 80, 20, 650) }, verses: { refs: ['1:1'] } }));
        const b = loadUtils();
        b.run(`importProgress('${old}')`);
        assert.strictEqual(b.json('loadProgress()').days, 89);
    },
    'current streak reads 0 after a missed day'() {
        const { run } = loadUtils();
        assert.strictEqual(run('liveStreak({ streak: 9, lastDay: getDayNumber() })'), 9);
        assert.strictEqual(run('liveStreak({ streak: 9, lastDay: getDayNumber() - 1 })'), 9);
        assert.strictEqual(run('liveStreak({ streak: 9, lastDay: getDayNumber() - 2 })'), 0);
    },
    async 'scores send again for a player migrated from wordle to harf'() {
        let sent = null;
        const { run, data } = loadUtils({ quraniq_stats_v2: { wordle: mode(10, 9, 5), scramble: mode(4, 2, 2) } }, async (url, opts) => {
            sent = JSON.parse(opts.body);
            return { ok: true, json: async () => ({ percentile: 70, totalPlayers: 12, activeDays: 30 }) };
        });
        assert.strictEqual((await run('submitScore()')).percentile, 70);
        assert.strictEqual(sent.games, 14);
        assert.strictEqual(sent.wins, 11);
        assert.strictEqual(JSON.parse(data.quraniq_percentile).totalPlayers, 12);
    },
    async 'a refusal or error reply is never a ranking and never overwrites the last real one'() {
        const saved = JSON.stringify({ percentile: 61, totalPlayers: 41, updated: '2026-02-12T00:00:00Z' });
        const replies = [
            { ok: false, status: 403 },
            { ok: true, json: async () => ({ error: 'Invalid data' }) },
            { ok: true, json: async () => JSON.parse('<html>') }
        ];
        for (const reply of replies) {
            const { run, data } = loadUtils({ quraniq_percentile: saved }, async () => reply);
            assert.strictEqual(await run('submitScore()'), null);
            assert.strictEqual(data.quraniq_percentile, saved);
        }
    },
    'Apps Script counts only recently active players'() {
        const ago = d => new Date(Date.now() - d * 86400000);
        const rows = [
            ['id', 'score', 'games', 'wins', 'streak', 'versesExplored', 'timestamp'],
            ['old', 10, 1, 1, 1, 1, ago(200).toISOString()],
            ['new', 20, 1, 1, 1, 1, ago(2)],           // Sheets may hand back a Date
            ['blank', 30, 1, 1, 1, 1, '']
        ];
        const cells = a1 => { // 'A2:G5' style ranges
            const [, c1, r1, c2, r2] = a1.match(/([A-G])(\d+):([A-G])(\d+)/);
            return rows.slice(r1 - 1, r2).map(r => r.slice(c1.charCodeAt() - 65, c2.charCodeAt() - 64));
        };
        const sheet = {
            getLastRow: () => rows.length,
            getRange: (a, ...n) => typeof a === 'string'
                ? { getValues: () => cells(a) }
                : { setValues: v => { rows[a - 1] = v[0]; } },
            appendRow: r => rows.push(r)
        };
        const ctx = vm.createContext({
            SpreadsheetApp: { getActiveSpreadsheet: () => ({ getSheetByName: () => sheet }) },
            ContentService: { MimeType: {}, createTextOutput: t => ({ setMimeType: () => t }) }
        });
        vm.runInContext(fs.readFileSync(path.join(ROOT, 'docs/google_apps_script.js'), 'utf8'), ctx);
        const post = body => JSON.parse(ctx.doPost({ postData: { contents: JSON.stringify(body) } }));
        const reply = post({ id: 'me', score: 50 });
        assert.deepStrictEqual([reply.totalPlayers, reply.percentile, reply.activeDays], [2, 50, 30]);
        assert.strictEqual(post({ id: 'old', score: 5 }).totalPlayers, 3); // returning player counts again
        assert.strictEqual(JSON.parse(ctx.doGet({})).totalPlayers, 3);
    }
};

(async () => {
    let failed = 0;
    for (const [name, fn] of Object.entries(tests)) {
        try { await fn(); console.log(`ok   ${name}`); }
        catch (e) { failed++; console.log(`FAIL ${name}\n     ${e.message}`); }
    }
    console.log(failed ? `\n${failed} failed` : `\nAll ${Object.keys(tests).length} level tests passed.`);
    process.exit(failed ? 1 : 0);
})();
