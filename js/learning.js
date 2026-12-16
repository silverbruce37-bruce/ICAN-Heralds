/* ICAN Heralds — Learning Boost (js/learning.js)
 *
 * Four interactive layers, all enhanced on top of the server-rendered HTML:
 *   1. Think-First Gate  — each Conundrum step's conclusion stays shut until its check is answered
 *   2. Steelman Counter  — pick a stance, meet the sharpest attack, answer with a rebuttal frame
 *   3. Vocab Transfer    — article cloze -> my life -> DET skeleton (today's word as a required card)
 *   4. Essay Lab         — three sentences, instant rubric, teacher card for one-tap copy
 *
 * The data comes from <script id="ican-learning-data"> (built by scripts/learning_block.py).
 * Nothing here is required for reading: if the script fails, every conclusion is already visible.
 */
(function () {
    'use strict';

    var DATA = null;
    try {
        var node = document.getElementById('ican-learning-data');
        if (node) DATA = JSON.parse(node.textContent || '{}');
    } catch (e) {
        DATA = null;
    }
    DATA = DATA || {};

    var DATE = (DATA.edition_date || '').replace(/-/g, '') || 'today';
    var store = {
        get: function (key, fallback) {
            try {
                var raw = window.localStorage.getItem('ican-lb-' + DATE + '-' + key);
                return raw ? JSON.parse(raw) : fallback;
            } catch (e) { return fallback; }
        },
        set: function (key, value) {
            try { window.localStorage.setItem('ican-lb-' + DATE + '-' + key, JSON.stringify(value)); } catch (e) {}
        }
    };

    function sp(en, kr) {
        var k = (kr || en || '').replace(/</g, '&lt;');
        var e = (en || '').replace(/</g, '&lt;');
        return '<span class="en-content">' + e + '</span><span class="kr-content">' + k + '</span>';
    }
    function isKR() {
        return document.body.classList.contains('lang-kr');
    }
    function t(en, kr) {
        return isKR() ? (kr || en) : en;
    }
    function escapeHtml(s) {
        return String(s == null ? '' : s)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }
    function sentenceList(text) {
        var cleaned = String(text || '').replace(/\s+/g, ' ').trim();
        if (!cleaned) return [];
        var parts = cleaned.match(/[^.!?]+[.!?]*/g) || [];
        return parts
            .map(function (s) { return s.trim(); })
            .filter(function (s) { return s.replace(/[^A-Za-z]/g, '').length > 0; });
    }
    function wordList(text) {
        var m = String(text || '').trim().match(/[A-Za-z'’\-]+/g);
        return m || [];
    }
    function bubble(el, msg) {
        if (!el) return;
        el.innerHTML = msg;
        el.hidden = false;
    }

    /* ─────────────────────────────────────────────────────────────
     * 1. Think-First Gate
     * ───────────────────────────────────────────────────────────── */
    function initGate() {
        var track = document.querySelector('.cd-alg-track');
        if (!track) return;
        var steps = Array.prototype.slice.call(track.querySelectorAll('.cd-alg-step'));
        var gated = steps.filter(function (li) { return li.classList.contains('cd-alg-gated'); });
        if (!gated.length) return;

        track.classList.add('cd-gate-active');
        var solved = store.get('gate', []);
        if (!Array.isArray(solved)) solved = [];

        function gateOf(li) { return li.querySelector('.cd-gate'); }

        function markSolved(li, silent) {
            var gate = gateOf(li);
            var stepNo = li.getAttribute('data-step') || '';
            li.classList.add('cd-gate-solved');
            li.classList.remove('cd-gate-current', 'cd-gate-locked');
            if (gate) {
                gate.classList.add('cd-gate-passed');
                var fb = gate.querySelector('.cd-gate-fb');
                if (fb && !silent) {
                    fb.innerHTML = sp(fb.getAttribute('data-ok-en'), fb.getAttribute('data-ok-kr'));
                    fb.hidden = false;
                    fb.classList.add('is-ok');
                }
                Array.prototype.slice.call(gate.querySelectorAll('.cd-gate-opt')).forEach(function (btn) {
                    btn.disabled = true;
                    if (btn.getAttribute('data-correct') === '1') btn.classList.add('is-right');
                });
            }
            if (stepNo && solved.indexOf(stepNo) === -1) {
                solved.push(stepNo);
                store.set('gate', solved);
            }
        }

        function refresh(silent) {
            // Restore the steps solved in an earlier visit BEFORE deciding which step is next.
            if (silent && solved.length) {
                gated.forEach(function (li) {
                    if (solved.indexOf(li.getAttribute('data-step') || '') !== -1) markSolved(li, true);
                });
            }
            var unlockedNext = true;
            steps.forEach(function (li) {
                if (!li.classList.contains('cd-alg-gated')) return;
                li.classList.remove('cd-gate-current', 'cd-gate-locked');
                if (li.classList.contains('cd-gate-solved')) return;
                if (unlockedNext) {
                    li.classList.add('cd-gate-current');
                    unlockedNext = false;
                } else {
                    li.classList.add('cd-gate-locked');
                }
            });
        }

        gated.forEach(function (li) {
            var gate = gateOf(li);
            if (!gate) return;
            Array.prototype.slice.call(gate.querySelectorAll('.cd-gate-opt')).forEach(function (btn) {
                btn.addEventListener('click', function () {
                    if (li.classList.contains('cd-gate-solved')) return;
                    var fb = gate.querySelector('.cd-gate-fb');
                    if (btn.getAttribute('data-correct') === '1') {
                        markSolved(li);
                        refresh();
                        var next = li.nextElementSibling;
                        while (next && next.classList && !next.classList.contains('cd-alg-step')) next = next.nextElementSibling;
                        if (next && next.classList.contains('cd-gate-locked')) {
                            next.classList.remove('cd-gate-locked');
                            next.classList.add('cd-gate-current');
                        }
                        if (!gated.some(function (x) { return !x.classList.contains('cd-gate-solved'); })) {
                            var banner = document.querySelector('.cd-gate-done');
                            if (banner) banner.hidden = false;
                        }
                    } else {
                        btn.classList.add('is-wrong');
                        if (fb) {
                            fb.innerHTML = sp(fb.getAttribute('data-no-en'), fb.getAttribute('data-no-kr'));
                            fb.hidden = false;
                            fb.classList.remove('is-ok');
                        }
                    }
                });
            });
        });

        var showAll = document.querySelector('.cd-alg-showall');
        if (showAll) {
            showAll.addEventListener('click', function () {
                var on = track.classList.toggle('cd-gate-open-all');
                showAll.classList.toggle('is-on', on);
                if (on) {
                    showAll.innerHTML = sp('Hide conclusions (student mode)', '결론 다시 가리기 (학생 모드)');
                } else {
                    showAll.innerHTML = sp('Show all (teacher)', '전체 보기 (교사용)');
                }
            });
        }

        refresh(true);
    }

    /* ─────────────────────────────────────────────────────────────
     * 2. Steelman Counter
     * ───────────────────────────────────────────────────────────── */
    var steelmanState = { stanceId: '', stanceLabel: '', attack: '', frames: [], defence: '' };

    function initSteelman() {
        var block = document.getElementById('steelman-block');
        var stone = DATA.steelman;
        if (!block || !stone || !stone.stances || stone.stances.length < 2) return;

        var stances = stone.stances;
        var attackEl = document.getElementById('smAttackText');
        var framesEl = document.getElementById('smFrames');
        var input = document.getElementById('smInput');
        var emptyEl = document.getElementById('smEmpty');
        var bodyEl = block.querySelector('.sm-body');
        var savedEl = document.getElementById('smSaved');
        var saveBtn = document.getElementById('smSave');
        var saved = store.get('steelman', null);

        function renderFrames(stance) {
            steelmanState.frames = [];
            framesEl.innerHTML = (stance.frames || []).map(function (frame, i) {
                return '<button type="button" class="sm-frame" data-frame="' + i + '">' +
                    '<span class="sm-frame-label">' + sp(frame.label_en, frame.label_kr) + '</span>' +
                    '<span class="sm-frame-template">' + sp(frame.template_en, frame.template_kr) + '</span>' +
                    '</button>';
            }).join('');
            Array.prototype.slice.call(framesEl.querySelectorAll('.sm-frame')).forEach(function (btn) {
                btn.addEventListener('click', function () {
                    var frame = stance.frames[parseInt(btn.getAttribute('data-frame'), 10)];
                    if (!frame) return;
                    btn.classList.toggle('is-on');
                    steelmanState.frames = Array.prototype.slice
                        .call(framesEl.querySelectorAll('.sm-frame.is-on'))
                        .map(function (b) {
                            var f = stance.frames[parseInt(b.getAttribute('data-frame'), 10)];
                            return { label: f.label_en, template: f.template_en };
                        });
                    var template = isKR() ? frame.template_kr : frame.template_en;
                    var current = input.value.trim();
                    if (!current) {
                        input.value = template;
                    } else if (current.indexOf(template) === -1) {
                        input.value = current.replace(/\s*$/, ' ') + template;
                    }
                    input.focus();
                });
            });
        }

        function chooseStance(index) {
            var stance = stances[index];
            if (!stance) return;
            Array.prototype.slice.call(block.querySelectorAll('.sm-stance')).forEach(function (btn, i) {
                btn.classList.toggle('is-active', i === index);
            });
            steelmanState.stanceId = stance.id;
            steelmanState.stanceLabel = stance.label_en;
            steelmanState.attack = stance.attack_en;
            if (attackEl) attackEl.innerHTML = sp(stance.attack_en, stance.attack_kr);
            if (emptyEl) emptyEl.hidden = true;
            if (bodyEl) {
                bodyEl.hidden = false;
                bodyEl.classList.remove('sm-pop');
                void bodyEl.offsetWidth;
                bodyEl.classList.add('sm-pop');
            }
            renderFrames(stance);
            if (savedEl) savedEl.hidden = !steelmanState.defence;
        }

        Array.prototype.slice.call(block.querySelectorAll('.sm-stance')).forEach(function (btn) {
            btn.addEventListener('click', function () {
                chooseStance(parseInt(btn.getAttribute('data-index'), 10));
            });
        });

        if (saveBtn) {
            saveBtn.addEventListener('click', function () {
                var text = input ? input.value.trim() : '';
                if (!text) {
                    if (savedEl) {
                        savedEl.hidden = false;
                        savedEl.innerHTML = sp('Write one sentence first.', '한 문장을 먼저 쓰세요.');
                        savedEl.classList.remove('is-ok');
                    }
                    if (input) input.focus();
                    return;
                }
                steelmanState.defence = text;
                store.set('steelman', steelmanState);
                if (savedEl) {
                    savedEl.hidden = false;
                    savedEl.classList.add('is-ok');
                    savedEl.innerHTML = sp('Saved — this defence goes into your teacher card.', '저장됨 — 이 방어 논리가 제출 카드에 들어갑니다.');
                }
            });
        }

        if (saved && saved.stanceId) {
            var idx = -1;
            stances.forEach(function (s, i) { if (s.id === saved.stanceId) idx = i; });
            if (idx >= 0) {
                steelmanState = Object.assign({ frames: [], defence: '' }, saved);
                chooseStance(idx);
                if (saved.frames && saved.frames.length) {
                    Array.prototype.slice.call(framesEl.querySelectorAll('.sm-frame')).forEach(function (btn) {
                        var f = stances[idx].frames[parseInt(btn.getAttribute('data-frame'), 10)];
                        if (f && saved.frames.some(function (sf) { return sf.template === f.template_en; })) {
                            btn.classList.add('is-on');
                        }
                    });
                    steelmanState.frames = saved.frames;
                }
                if (input && saved.defence) input.value = saved.defence;
                if (savedEl && saved.defence) {
                    savedEl.hidden = false;
                    savedEl.innerHTML = sp('Your saved defence is loaded.', '저장한 방어 논리를 불러왔습니다.');
                }
            }
        }
    }

    /* ─────────────────────────────────────────────────────────────
     * 3. Vocab Transfer
     * ───────────────────────────────────────────────────────────── */
    var vocabState = { stage1: '', stage1ok: false, stage2: '', stage3: [] };

    function initVocabTransfer() {
        var section = document.getElementById('vocab-transfer');
        var vt = DATA.vocab_transfer;
        if (!section || !vt) return;
        var word = (vt.word || '').toLowerCase();

        /* Stage 1 — article cloze */
        var input1 = document.getElementById('vtStage1');
        var check1 = document.getElementById('vtStage1Check');
        var fb1 = document.getElementById('vtStage1Fb');
        var ex1 = document.getElementById('vtStage1Explain');
        var accept = (vt.stage1 && vt.stage1.accept ? vt.stage1.accept : [vt.word]).map(function (a) {
            return String(a).toLowerCase().trim();
        });
        function checkStage1() {
            if (!input1) return;
            var val = input1.value.trim().toLowerCase().replace(/[.,;:!?"'’]/g, '');
            var ok = accept.indexOf(val) !== -1 ||
                (val.length >= 4 && word && val.indexOf(word.slice(0, Math.max(4, word.length - 2))) === 0);
            if (ok) {
                input1.classList.add('is-ok');
                input1.classList.remove('is-wrong');
                bubble(fb1, sp('Right — that is the word in today’s article.', '정답입니다 — 오늘 기사 속 그 단어입니다.'));
                fb1.classList.add('is-ok');
                if (ex1) ex1.hidden = false;
                vocabState.stage1ok = true;
                vocabState.stage1 = (vt.stage1.sentence_en || '').replace('______', input1.value.trim());
            } else {
                input1.classList.add('is-wrong');
                input1.classList.remove('is-ok');
                bubble(fb1, sp('Not yet — look at the two meanings in the Conundrum vocabulary chips.', '아직입니다 — 난제의 연결 어휘 칩에서 두 뜻을 다시 보세요.'));
                fb1.classList.remove('is-ok');
            }
        }
        if (check1) check1.addEventListener('click', checkStage1);
        if (input1) input1.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); checkStage1(); } });

        /* Stage 2 — in my life */
        var input2 = document.getElementById('vtStage2');
        var model2 = document.getElementById('vtStage2Model');
        var modelBtn = document.getElementById('vtStage2Example');
        var count2 = document.getElementById('vtStage2Count');
        if (input2) {
            input2.addEventListener('input', function () {
                var n = wordList(input2.value).length;
                if (count2) count2.textContent = n + (isKR() ? '단어' : (n === 1 ? ' word' : ' words'));
                vocabState.stage2 = input2.value.trim();
            });
        }
        if (modelBtn && model2) {
            modelBtn.addEventListener('click', function () {
                model2.hidden = !model2.hidden;
                modelBtn.classList.toggle('is-on', !model2.hidden);
            });
        }

        /* Stage 3 — DET skeleton with today's word as a required card */
        var slots = Array.prototype.slice.call(section.querySelectorAll('.vt-slot-input'));
        var wordCard = document.getElementById('vtWordCard');
        var lastSlot = slots[0] || null;
        slots.forEach(function (slot) {
            slot.addEventListener('focus', function () { lastSlot = slot; });
            slot.addEventListener('input', function () {
                vocabState.stage3 = slots.map(function (s) { return s.value.trim(); });
            });
        });
        function insertWord() {
            if (!wordCard) return;
            var target = lastSlot || slots[0];
            if (!target) return;
            var value = target.value;
            if (value.toLowerCase().indexOf(word) === -1) {
                target.value = value ? value.replace(/\s*$/, ' ') + vt.word : vt.word;
                target.classList.add('is-filled');
            }
            target.focus();
            vocabState.stage3 = slots.map(function (s) { return s.value.trim(); });
        }
        if (wordCard) {
            wordCard.addEventListener('click', insertWord);
            wordCard.addEventListener('keydown', function (e) {
                if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); insertWord(); }
            });
        }
        var check3 = document.getElementById('vtStage3Check');
        var fb3 = document.getElementById('vtStage3Fb');
        var model3 = document.getElementById('vtModel');
        if (check3) {
            check3.addEventListener('click', function () {
                var filled = slots.filter(function (s) { return s.value.trim(); }).length;
                var hasWord = slots.some(function (s) { return s.value.toLowerCase().indexOf(word) !== -1; });
                if (filled < slots.length) {
                    bubble(fb3, sp('Fill every line — ' + filled + ' of ' + slots.length + ' done.', '모든 줄을 채우세요 — ' + slots.length + '개 중 ' + filled + '개 완료.'));
                    fb3.classList.remove('is-ok');
                    return;
                }
                if (!hasWord) {
                    bubble(fb3, sp('The required card is missing — put “' + vt.word + '” into one line.', '필수 카드가 빠졌습니다 — 한 줄에 ‘' + vt.word + '’를 넣으세요.'));
                    fb3.classList.remove('is-ok');
                    return;
                }
                bubble(fb3, sp('Skeleton complete — this is your DET answer frame.', '뼈대 완성 — 이것이 DET 답변 틀입니다.'));
                fb3.classList.add('is-ok');
                if (model3) model3.hidden = false;
                vocabState.stage3ok = true;
            });
        }
    }

    /* ─────────────────────────────────────────────────────────────
     * 4. Essay Lab — 3 sentences + instant rubric + teacher card
     * ───────────────────────────────────────────────────────────── */
    var essayState = { text: '', result: null };

    /* The rubric itself, kept free of the DOM so it can be tested and reused. */
    function computeRubric(text) {
        var rubric = DATA.rubric || {};
        var forms = (rubric.word_forms || []).map(function (f) { return String(f).toLowerCase(); });
        var evidenceWords = (rubric.evidence_words || []).map(function (w) { return String(w).toLowerCase(); });
        var linkers = (rubric.linkers || []).map(function (l) { return String(l).toLowerCase(); });
        var points = rubric.points || { word: 40, evidence: 35, linker: 25 };
        var range = rubric.sentence_range || [2, 4];
        var body = String(text || '').trim();
        var lower = body.toLowerCase();
        var sentences = sentenceList(body);
        var words = wordList(body).length;
        var wordName = (DATA.vocab_transfer && DATA.vocab_transfer.word) || 'today’s word';

        var foundLinkers = linkers.filter(function (l) {
            return new RegExp('(^|[^a-z])' + l.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '([^a-z]|$)', 'i').test(lower);
        });
        var foundEvidence = evidenceWords.filter(function (w) { return w && lower.indexOf(w) !== -1; });
        var usedStance = !!(steelmanState.stanceId && steelmanState.defence);
        var counterMarkers = ['however', 'but ', 'critic', 'opponent', 'although', 'on the other hand', 'while ']
            .filter(function (m) { return lower.indexOf(m) !== -1; });

        var wordHit = forms.some(function (f) { return f && lower.indexOf(f) !== -1; });
        var scoreWord = wordHit ? points.word : 0;

        var evidenceOk = foundEvidence.length >= 1 || usedStance || counterMarkers.length >= 1;
        var scoreEvidence = 0;
        if (evidenceOk) {
            scoreEvidence = points.evidence;
            if (foundEvidence.length === 0) scoreEvidence = Math.round(points.evidence * 0.7);
        }

        var sentenceOk = sentences.length >= range[0] && sentences.length <= range[1];
        var linkerOk = foundLinkers.length >= 1;
        var scoreLink = 0;
        if (sentenceOk && linkerOk) scoreLink = points.linker;
        else if (linkerOk || sentenceOk) scoreLink = Math.round(points.linker * 0.5);

        var total = scoreWord + scoreEvidence + scoreLink;
        var grade = total >= 90 ? 'A+' : total >= 80 ? 'A' : total >= 65 ? 'B' : total >= 50 ? 'C' : 'D';

        var evidenceNoteEn = foundEvidence.length
            ? 'Story evidence: ' + foundEvidence.slice(0, 3).join(', ')
            : (counterMarkers.length ? 'You brought a counter-view.' : '');
        var evidenceNoteKr = foundEvidence.length
            ? '기사 근거: ' + foundEvidence.slice(0, 3).join(', ')
            : (counterMarkers.length ? '반론을 고려했습니다.' : '');
        if (usedStance) {
            evidenceNoteEn += ' · stance defended in step 04-B';
            evidenceNoteKr += ' · 04-B 방어 논리 반영';
        }

        var checks = [
            {
                ok: wordHit,
                titleEn: 'Today’s word “' + wordName + '”',
                titleKr: '오늘의 단어 ‘' + wordName + '’',
                score: scoreWord + '/' + points.word,
                noteEn: wordHit ? 'Used — the word earns its own sentence.'
                    : 'Missing — put it in your reason or example sentence.',
                noteKr: wordHit ? '사용됨 — 단어가 제 문장을 얻었습니다.'
                    : '빠졌습니다 — 이유나 예시 문장에 넣어 보세요.'
            },
            {
                ok: evidenceOk,
                titleEn: 'Evidence or counter-view',
                titleKr: '근거 또는 반론 고려',
                score: scoreEvidence + '/' + points.evidence,
                noteEn: evidenceOk ? evidenceNoteEn
                    : 'Add one fact from today’s story or one line admitting the other side.',
                noteKr: evidenceOk ? evidenceNoteKr
                    : '오늘 기사 사실 하나, 또는 상대 입장을 인정하는 한 줄을 넣으세요.'
            },
            {
                ok: sentenceOk && linkerOk,
                titleEn: 'Linkers + 3 sentences',
                titleKr: '연결어 + 3문장',
                score: scoreLink + '/' + points.linker,
                noteEn: (linkerOk ? 'Linkers: ' + foundLinkers.slice(0, 3).join(', ')
                    : 'No linking word — try however / therefore / because.')
                    + ' · ' + sentences.length + ' sentence(s), target 3.',
                noteKr: (linkerOk ? '연결어: ' + foundLinkers.slice(0, 3).join(', ')
                    : '연결어가 없습니다 — however / therefore / because를 써 보세요.')
                    + ' · ' + sentences.length + '문장 (목표 3문장).'
            }
        ];

        var feedbackEn, feedbackKr;
        if (!body) {
            feedbackEn = 'Write your three sentences first.';
            feedbackKr = '먼저 세 문장을 쓰세요.';
        } else if (total >= 90) {
            feedbackEn = 'Strong answer. Read it aloud once — that is DET speed.';
            feedbackKr = '좋은 답변입니다. 한 번 소리 내어 읽어 보세요 — 그것이 DET 속도입니다.';
        } else if (!wordHit) {
            feedbackEn = 'Fix the word first: one sentence must carry today’s word.';
            feedbackKr = '단어부터 고치세요. 한 문장은 오늘의 단어를 담아야 합니다.';
        } else if (!evidenceOk) {
            feedbackEn = 'Now add the defence: what would the other side say, and why does your reason survive it?';
            feedbackKr = '이제 방어를 붙이세요. 상대는 뭐라고 할까요, 그리고 왜 당신의 이유가 살아남을까요?';
        } else {
            feedbackEn = 'Nearly there — check the sentence count and one linking word.';
            feedbackKr = '거의 다 왔습니다 — 문장 수와 연결어 하나를 점검하세요.';
        }

        return {
            total: total, grade: grade, checks: checks, words: words, sentences: sentences.length,
            wordHit: wordHit, evidenceOk: evidenceOk, sentenceOk: sentenceOk, linkerOk: linkerOk,
            foundLinkers: foundLinkers, foundEvidence: foundEvidence,
            feedbackEn: feedbackEn, feedbackKr: feedbackKr
        };
    }

    function initEssayLab() {
        var card = document.getElementById('essay-lab');
        var rubric = DATA.rubric;
        if (!card || !rubric) return;
        var input = document.getElementById('elEssay');
        var meta = document.getElementById('elMeta');
        var checkBtn = document.getElementById('elCheck');
        var resultBox = document.getElementById('elResult');
        var scoreEl = document.getElementById('elScore');
        var gradeEl = document.getElementById('elGrade');
        var checksEl = document.getElementById('elChecks');
        var feedbackEl = document.getElementById('elFeedback');
        var teacher = document.getElementById('elTeacher');
        var teacherBody = document.getElementById('elTeacherBody');
        var copyBtn = document.getElementById('elCopy');

        function updateMeta() {
            if (!meta || !input) return;
            var w = wordList(input.value).length;
            var s = sentenceList(input.value).length;
            meta.innerHTML = sp(w + (w === 1 ? ' word · ' : ' words · ') + s + (s === 1 ? ' sentence' : ' sentences'),
                w + '단어 · ' + s + '문장');
        }

        function evaluate() {
            var text = input ? input.value.trim() : '';
            essayState.text = text;
            var r = computeRubric(text);

            checksEl.innerHTML = r.checks.map(function (c) {
                return '<li class="el-check ' + (c.ok ? 'is-ok' : 'is-no') + '">' +
                    '<span class="el-check-mark">' + (c.ok ? '✓' : '·') + '</span>' +
                    '<span class="el-check-title">' + sp(c.titleEn, c.titleKr) + '</span>' +
                    '<span class="el-check-score">' + c.score + '</span>' +
                    '<span class="el-check-note">' + sp(c.noteEn, c.noteKr) + '</span></li>';
            }).join('');

            scoreEl.textContent = String(r.total);
            gradeEl.textContent = r.grade;
            gradeEl.className = 'el-grade grade-' + r.grade.replace('+', 'p');
            feedbackEl.innerHTML = sp(r.feedbackEn, r.feedbackKr);
            resultBox.hidden = false;
            essayState.result = r;
            buildTeacherCard();
            return r;
        }

        function buildTeacherCard() {
            if (!teacherBody) return;
            var vt = DATA.vocab_transfer || {};
            var r = essayState.result;
            if (!r) return;
            // Always carry a word sentence: the learner's own line if written, else the essay
            // sentence that already uses today's word.
            var wordName = String(vt.word || '').toLowerCase();
            var wordSentence = vocabState.stage2 || '';
            if (!wordSentence && wordName) {
                var sents = sentenceList(essayState.text);
                for (var i = 0; i < sents.length; i++) {
                    if (sents[i].toLowerCase().indexOf(wordName) !== -1) { wordSentence = sents[i]; break; }
                }
            }
            var lines = [];
            lines.push('ICAN HERALDS · 3-Sentence Lab');
            lines.push('Date: ' + (DATA.edition_date || ''));
            lines.push('Word of the day: ' + (vt.word || '-'));
            if (vt.stage3 && vt.stage3.prompt_en) lines.push('Question: ' + vt.stage3.prompt_en);
            lines.push('');
            lines.push('[My answer]');
            lines.push(essayState.text || '-');
            lines.push('');
            if (steelmanState.stanceId) {
                lines.push('[Stance] ' + (steelmanState.stanceLabel || steelmanState.stanceId));
                if (steelmanState.frames && steelmanState.frames.length) {
                    lines.push('[Rebuttal frame] ' + steelmanState.frames.map(function (f) { return f.label; }).join(' + '));
                }
                if (steelmanState.defence) lines.push('[Defence] ' + steelmanState.defence);
            }
            if (vocabState.stage1ok && vocabState.stage1) lines.push('[Word in the article] ' + vocabState.stage1);
            if (wordSentence) lines.push('[Word sentence] ' + wordSentence);
            if (vocabState.stage3ok) lines.push('[DET skeleton] ' + (vocabState.stage3 || []).filter(Boolean).join(' / '));
            lines.push('');
            lines.push('[Rubric] ' + r.total + '/100 · ' + r.grade + ' · ' + r.words + ' words · ' + r.sentences + ' sentences');
            r.checks.forEach(function (c) {
                var plain = String(c.titleEn || c.titleKr || '').replace(/<[^>]+>/g, '');
                lines.push('· ' + plain + ' ' + c.score);
            });
            teacherBody.textContent = lines.join('\n');
            teacher.hidden = false;
        }

        if (input) {
            input.addEventListener('input', updateMeta);
            var saved = store.get('essay', '');
            if (saved) { input.value = saved; updateMeta(); }
            input.addEventListener('input', function () { store.set('essay', input.value); });
        }
        if (checkBtn) checkBtn.addEventListener('click', evaluate);
        if (copyBtn) {
            copyBtn.addEventListener('click', function () {
                var text = teacherBody ? teacherBody.textContent : '';
                var done = function () {
                    copyBtn.innerHTML = sp('Copied ✓', '복사됨 ✓');
                    setTimeout(function () { copyBtn.innerHTML = sp('Copy card', '카드 복사'); }, 2200);
                };
                if (navigator.clipboard && navigator.clipboard.writeText) {
                    navigator.clipboard.writeText(text).then(done).catch(function () { fallbackCopy(text, done); });
                } else {
                    fallbackCopy(text, done);
                }
            });
        }
    }

    function fallbackCopy(text, done) {
        var ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.top = '-1000px';
        document.body.appendChild(ta);
        ta.select();
        try { document.execCommand('copy'); } catch (e) {}
        document.body.removeChild(ta);
        if (done) done();
    }

    /* ─────────────────────────────────────────────────────────────
     * TED-Ed Daily · Layered Learning + Space Lab
     * ───────────────────────────────────────────────────────────── */
    function readJsonScript(id) {
        try {
            var node = document.getElementById(id);
            if (!node) return null;
            return JSON.parse(node.textContent || '{}');
        } catch (e) { return null; }
    }

    function countSentences(text) {
        var cleaned = String(text || '').trim();
        if (!cleaned) return 0;
        var parts = cleaned.match(/[^.!?]+[.!?]*/g) || [];
        return parts.filter(function (p) { return /[A-Za-z]/.test(p); }).length;
    }

    function countWords(text) {
        var m = String(text || '').match(/[A-Za-z'’\-]+/g);
        return m ? m.length : 0;
    }

    function conceptHit(lowerText, keyword) {
        var kw = String(keyword || '').toLowerCase().trim();
        if (!kw) return false;
        if (kw.length <= 4 && /^[a-z]+$/.test(kw)) {
            try { return new RegExp('\\b' + kw + '\\b').test(lowerText); } catch (e) { return lowerText.indexOf(kw) !== -1; }
        }
        return lowerText.indexOf(kw) !== -1;
    }

    function evaluateOutput(text, concepts, opts) {
        opts = opts || {};
        var clean = String(text || '').trim();
        var lower = clean.toLowerCase();
        var sentences = countSentences(clean);
        var words = countWords(clean);
        var hits = 0;
        var total = concepts.length;
        var checked = concepts.map(function (c) {
            var hit = false;
            (c.keywords || []).forEach(function (kw) {
                if (!hit && conceptHit(lower, kw)) hit = true;
            });
            if (hit) hits += 1;
            return hit;
        });
        var minS = opts.min_sentences || 2;
        var maxS = opts.max_sentences || 3;
        var minW = opts.min_words || 10;
        var need = opts.pass_at_least || 2;
        var ok = clean.length > 0 && sentences >= minS && sentences <= maxS && words >= minW && hits >= need;
        return { sentences: sentences, words: words, hits: hits, total: total, checked: checked, ok: ok, minS: minS, maxS: maxS, minW: minW, need: need };
    }

    function initTedEd() {
        var sec = document.getElementById('ted-ed-daily');
        if (!sec) return;

        /* Layer 1 — open / close each step-by-step solution */
        var openState = store.get('tedOpen', []);
        if (!Array.isArray(openState)) openState = [];
        Array.prototype.slice.call(sec.querySelectorAll('.ted-open-btn')).forEach(function (btn) {
            var mech = btn.closest ? btn.closest('.ted-mech') : btn.parentNode.parentNode;
            if (!mech) return;
            var idx = btn.getAttribute('data-ted-open');
            function setOpen(open) {
                mech.classList.toggle('is-open', open);
                btn.setAttribute('aria-expanded', open ? 'true' : 'false');
                var i = openState.indexOf(idx);
                if (open && i === -1) openState.push(idx);
                if (!open && i !== -1) openState.splice(i, 1);
                store.set('tedOpen', openState);
            }
            if (openState.indexOf(idx) !== -1) setOpen(true);
            btn.addEventListener('click', function () {
                setOpen(!mech.classList.contains('is-open'));
            });
        });

        /* Layer 4 — write, instant concept check, model answer */
        var data = readJsonScript('ican-ted-ed-data') || {};
        var l4 = data.layer4 || {};
        var concepts = Array.isArray(l4.concepts) ? l4.concepts : [];
        var input = document.getElementById('tedOutInput');
        var checkBtn = document.getElementById('tedOutCheckBtn');
        var modelBtn = document.getElementById('tedOutModelBtn');
        var modelBox = document.getElementById('tedOutModel');
        var fb = document.getElementById('tedOutFb');
        var meta = document.getElementById('tedOutCount');
        var checks = Array.prototype.slice.call(sec.querySelectorAll('.ted-out-check'));

        function updateMeta() {
            if (!input || !meta) return;
            var txt = input.value || '';
            meta.textContent = countWords(txt) + ' words · ' + countSentences(txt) + ' sentences';
        }
        function markConcepts(result) {
            checks.forEach(function (li) {
                var i = parseInt(li.getAttribute('data-index'), 10);
                var ok = !!(result && result.checked && result.checked[i]);
                li.classList.toggle('is-ok', ok);
                var mark = li.querySelector('.ted-check-mark');
                if (mark) mark.textContent = ok ? '✓' : '○';
            });
        }

        if (input) {
            var saved = store.get('tedOut', '');
            if (saved) { input.value = saved; updateMeta(); }
            input.addEventListener('input', function () {
                store.set('tedOut', input.value);
                updateMeta();
            });
        }
        if (checkBtn) {
            checkBtn.addEventListener('click', function () {
                if (!input) return;
                var r = evaluateOutput(input.value, concepts, l4);
                markConcepts(r);
                if (fb) {
                    var msg;
                    if (!String(input.value || '').trim()) {
                        msg = sp('Write your answer first — two or three English sentences.', '먼저 영어 문장 2~3개로 답을 써 보세요.');
                        fb.className = 'ted-out-feedback is-warn';
                    } else if (r.ok) {
                        msg = sp('Nice work — you used ' + r.hits + ' of ' + r.total + ' key concepts in ' + r.sentences + ' sentence(s). Now compare with the model answer.', '잘했어요 — 핵심 개념 ' + r.total + '개 중 ' + r.hits + '개를 ' + r.sentences + '문장에 담았습니다. 이제 모범 답안과 비교해 보세요.');
                        fb.className = 'ted-out-feedback is-ok';
                    } else {
                        var tips = [];
                        if (r.hits < r.need) tips.push(t('add ' + (r.need - r.hits) + ' more key concept(s)', '핵심 개념 ' + (r.need - r.hits) + '개 더 넣기'));
                        if (r.sentences < r.minS) tips.push(t('write ' + r.minS + '–' + r.maxS + ' sentences', r.minS + '~' + r.maxS + '문장으로 쓰기'));
                        if (r.sentences > r.maxS) tips.push(t('shorten to ' + r.maxS + ' sentences', r.maxS + '문장 이하로 줄이기'));
                        if (r.words < r.minW) tips.push(t('use at least ' + r.minW + ' words', '최소 ' + r.minW + '단어 쓰기'));
                        msg = sp('Almost — ' + r.hits + '/' + r.total + ' key concepts in ' + r.sentences + ' sentence(s). Try to: ' + tips.join('; ') + '.', '조금만 더 — 핵심 개념 ' + r.hits + '/' + r.total + '개, ' + r.sentences + '문장입니다. 이렇게 해 보세요: ' + tips.join(', ') + '.');
                        fb.className = 'ted-out-feedback is-warn';
                    }
                    fb.innerHTML = msg;
                    fb.hidden = false;
                }
            });
        }
        if (modelBtn && modelBox) {
            modelBtn.addEventListener('click', function () {
                modelBox.hidden = !modelBox.hidden;
            });
        }
        updateMeta();

        /* Layer 4 data is also exposed for tests */
        if (window.ICANLearning) {
            window.ICANLearning.tedConcepts = concepts;
            window.ICANLearning.tedOptions = l4;
        }
    }

    function initSpaceLab() {
        var sec = document.getElementById('space-lab');
        if (!sec) return;
        var data = readJsonScript('ican-space-lab-data') || {};
        var think = data.think || {};
        var concepts = Array.isArray(think.concepts) ? think.concepts : [];
        var input = document.getElementById('spaceOutInput');
        var checkBtn = document.getElementById('spaceOutCheckBtn');
        var modelBtn = document.getElementById('spaceOutModelBtn');
        var modelBox = document.getElementById('spaceOutModel');
        var fb = document.getElementById('spaceOutFb');
        var meta = document.getElementById('spaceOutCount');
        var checks = Array.prototype.slice.call(sec.querySelectorAll('.space-out-check'));

        function updateMeta() {
            if (!input || !meta) return;
            var txt = input.value || '';
            meta.textContent = countWords(txt) + ' words · ' + countSentences(txt) + ' sentences';
        }
        function markConcepts(result) {
            checks.forEach(function (li) {
                var i = parseInt(li.getAttribute('data-index'), 10);
                var ok = !!(result && result.checked && result.checked[i]);
                li.classList.toggle('is-ok', ok);
                var mark = li.querySelector('.space-check-mark');
                if (mark) mark.textContent = ok ? '✓' : '○';
            });
        }

        if (input) {
            var saved = store.get('spaceOut', '');
            if (saved) { input.value = saved; updateMeta(); }
            input.addEventListener('input', function () {
                store.set('spaceOut', input.value);
                updateMeta();
            });
        }
        if (checkBtn) {
            checkBtn.addEventListener('click', function () {
                if (!input) return;
                var r = evaluateOutput(input.value, concepts, think);
                markConcepts(r);
                if (fb) {
                    var msg;
                    if (!String(input.value || '').trim()) {
                        msg = sp('Write your answer first — one or two English sentences.', '먼저 영어로 1~2문장 답을 써 보세요.');
                        fb.className = 'space-out-feedback is-warn';
                    } else if (r.ok) {
                        msg = sp('Great — you included ' + r.hits + ' of ' + r.total + ' key ideas in ' + r.sentences + ' sentence(s). Compare with the model answer.', '좋아요 — 핵심 아이디어 ' + r.total + '개 중 ' + r.hits + '개를 ' + r.sentences + '문장에 담았습니다. 모범 답안과 비교해 보세요.');
                        fb.className = 'space-out-feedback is-ok';
                    } else {
                        var tips = [];
                        if (r.hits < r.need) tips.push(t('add ' + (r.need - r.hits) + ' more key idea(s)', '핵심 아이디어 ' + (r.need - r.hits) + '개 더 넣기'));
                        if (r.sentences < r.minS) tips.push(t('write ' + r.minS + '–' + r.maxS + ' sentences', r.minS + '~' + r.maxS + '문장으로 쓰기'));
                        if (r.sentences > r.maxS) tips.push(t('shorten to ' + r.maxS + ' sentences', r.maxS + '문장 이하로 줄이기'));
                        if (r.words < r.minW) tips.push(t('use at least ' + r.minW + ' words', '최소 ' + r.minW + '단어 쓰기'));
                        msg = sp('Almost — ' + r.hits + '/' + r.total + ' key ideas in ' + r.sentences + ' sentence(s). Try to: ' + tips.join('; ') + '.', '조금만 더 — 핵심 아이디어 ' + r.hits + '/' + r.total + '개, ' + r.sentences + '문장입니다. 이렇게 해 보세요: ' + tips.join(', ') + '.');
                        fb.className = 'space-out-feedback is-warn';
                    }
                    fb.innerHTML = msg;
                    fb.hidden = false;
                }
            });
        }
        if (modelBtn && modelBox) {
            modelBtn.addEventListener('click', function () {
                modelBox.hidden = !modelBox.hidden;
            });
        }
        updateMeta();

        /* weekend review quiz */
        Array.prototype.slice.call(sec.querySelectorAll('.space-quiz-item')).forEach(function (item) {
            var opts = Array.prototype.slice.call(item.querySelectorAll('.space-quiz-opt'));
            opts.forEach(function (opt) {
                opt.addEventListener('click', function () {
                    var correct = opt.getAttribute('data-correct') === '1';
                    opts.forEach(function (o) { o.classList.remove('is-right', 'is-wrong'); });
                    opt.classList.add(correct ? 'is-right' : 'is-wrong');
                    if (!correct) {
                        opts.forEach(function (o) { if (o.getAttribute('data-correct') === '1') o.classList.add('is-right'); });
                    }
                    var ex = item.querySelector('.space-quiz-explain');
                    if (ex) ex.hidden = false;
                });
            });
        });

        if (window.ICANLearning) {
            window.ICANLearning.spaceConcepts = concepts;
            window.ICANLearning.spaceOptions = think;
        }
    }

    function boot() {
        try { initGate(); } catch (e) { console.warn('gate', e); }
        try { initSteelman(); } catch (e) { console.warn('steelman', e); }
        try { initVocabTransfer(); } catch (e) { console.warn('vocab', e); }
        try { initEssayLab(); } catch (e) { console.warn('essay', e); }
        try { initTedEd(); } catch (e) { console.warn('teded', e); }
        try { initSpaceLab(); } catch (e) { console.warn('spacelab', e); }
    }

    /* Small read-only API: makes the rubric testable outside the page. */
    window.ICANLearning = window.ICANLearning || {
        score: function (text) { return computeRubric(text); },
        data: DATA,
        outputScore: evaluateOutput
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        boot();
    }
})();
