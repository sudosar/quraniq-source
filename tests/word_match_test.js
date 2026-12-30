/*
 * Unit tests for word audio (js/utils.js): findVerseWord() picks the verse word
 * a puzzle word stands for, and speakArabic() plays its recitation. It used to
 * throw on an undefined variable for any word not spelled exactly as in the
 * verse, and fell back to the phone's robot voice.
 * No browser and no network: utils.js runs in a sandbox with stubs.
 *
 * Run: node tests/word_match_test.js
 */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.join(__dirname, '..');
const played = [], spoken = [], warned = [];
let verse = '';
const ctx = vm.createContext({
    localStorage: { getItem: () => null, setItem() { }, removeItem() { } },
    console: { log() { }, warn: (...a) => warned.push(a), error() { } },
    Audio: class { constructor(url) { this.url = url; } play() { played.push(this.url); return Promise.resolve(); } },
    SpeechSynthesisUtterance: class { constructor(t) { this.text = t; } },
    speechSynthesis: { cancel() { }, getVoices: () => [], speak: u => spoken.push(u.text) },
    fetch: async () => ({
        ok: true,
        json: async () => ({
            verse: {
                words: verse.split(' ').map((w, i) => ({
                    char_type_name: 'word', text_uthmani: w, audio_url: `wbw/x_${String(i + 1).padStart(3, '0')}.mp3`
                }))
            }
        })
    }),
    setTimeout, clearTimeout, AbortController
});
ctx.window = ctx;
vm.runInContext(fs.readFileSync(path.join(ROOT, 'js/utils.js'), 'utf8'), ctx);

const find = (text, verseText) => ctx.findVerseWord(verseText.split(' ').map(arabic => ({ arabic })), text)?.arabic ?? null;

// Dictionary spelling against the verse's spelling and attached particles
assert.equal(find('بَصِير', 'إِنَّ ٱللَّهَ سَمِيعٌۢ بَصِيرٌ'), 'بَصِيرٌ');
assert.equal(find('عُقُود', 'أَوْفُوا۟ بِٱلْعُقُودِ أُحِلَّتْ'), 'بِٱلْعُقُودِ');
assert.equal(find('الصَّلَاةَ', 'وَأَقِيمُوا۟ ٱلصَّلَوٰةَ وَءَاتُوا۟'), 'ٱلصَّلَوٰةَ');
assert.equal(find('لِسَانًا', 'وَلِسَانًۭا وَشَفَتَيْنِ'), 'وَلِسَانًۭا');
assert.equal(find('حَسْرَةً', 'يَـٰحَسْرَةً عَلَى ٱلْعِبَادِ'), 'يَـٰحَسْرَةً');
// A loose match early on must not beat the word itself later
assert.equal(find('رَحْمَة', 'وَرَحْمَتِى وَسِعَتْ رَحْمَةً'), 'رَحْمَةً');
// Nothing alike: say so
assert.equal(find('بَصِير', 'قُلْ هُوَ ٱللَّهُ أَحَدٌ'), null);
assert.equal(find('', 'قُلْ هُوَ'), null);

// Every archived puzzle word against its own verse
let total = 0, matched = 0;
const history = path.join(ROOT, 'data/history');
fs.readdirSync(history).filter(f => f.endsWith('.json')).forEach(f => {
    const day = JSON.parse(fs.readFileSync(path.join(history, f), 'utf8'));
    const pairs = (day.connections?.categories || []).flatMap(c => c.items || []).map(i => [i?.ar, i?.verse]);
    if (day.harf) pairs.push([day.harf.display, day.harf.arabicVerse]);
    pairs.filter(([w, v]) => w && v).forEach(([w, v]) => { total++; matched += find(w, v) !== null; });
});
assert.ok(total > 4000 && matched / total > 0.97, `${matched} of ${total} archived words matched`);

(async () => {
    const speak = async (words, ...args) => {
        verse = words;
        played.length = spoken.length = warned.length = 0;
        await ctx.speakArabic(...args);
        return [played.slice(), spoken.slice(), warned.length];
    };
    // The bug: not an exact match, so it threw and used the robot voice
    assert.deepEqual(await speak('يَـٰٓأَيُّهَا أَوْفُوا۟ بِٱلْعُقُودِ أُحِلَّتْ', 'عُقُود', '5:1'),
        [['https://audio.qurancdn.com/wbw/x_003.mp3'], [], 0]);
    // A known place in the verse wins, for a word that occurs twice
    assert.deepEqual((await speak('يُسْرًا إِنَّ مَعَ يُسْرًا', 'يُسْر', '94:6', 4))[0], ['https://audio.qurancdn.com/wbw/x_004.mp3']);
    // A place outside the verse is ignored
    assert.deepEqual((await speak('قُلْ هُوَ ٱللَّهُ أَحَدٌ', 'أَحَد', '112:1', 99))[0], ['https://audio.qurancdn.com/wbw/x_004.mp3']);
    // No match, or no reference: the phone's voice
    assert.deepEqual(await speak('قَالَ فَمَا خَطْبُكُمْ أَيُّهَا', 'بَصِير', '15:57'), [[], ['بَصِير'], 0]);
    assert.deepEqual((await speak('', 'بَصِير'))[1], ['بَصِير']);
    console.log(`Word audio tests passed (${matched} of ${total} archived words matched).`);
})().catch(e => { console.error(e); process.exit(1); });
