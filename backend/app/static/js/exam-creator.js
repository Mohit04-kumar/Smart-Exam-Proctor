(function () {
    function parseQuestionsFromText(text) {
        const items = [];
        if (!text) return items;
        const blocks = text.split('\n\n').map(b => b.trim()).filter(Boolean);
        let qid = 1;
        for (const block of blocks) {
            const lines = block.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
            if (!lines.length) continue;
            const qtext = lines[0];
            const options = [];
            let correctAnswer = null;
            for (const opt of lines.slice(1)) {
                const isCorrect = opt.trimStart().startsWith('*');
                let clean = opt.replace(/^\*/, '').trim();
                if (clean.length > 2 && (clean[1] === ')' || clean[1] === '.')) {
                    clean = clean.slice(2).trim();
                }
                options.push(clean);
                if (isCorrect && correctAnswer === null) {
                    correctAnswer = clean;
                }
            }
            if (!options.length) continue;
            items.push({ id: `q${qid}`, text: qtext, options, correct_answer: correctAnswer || options[0] });
            qid += 1;
        }
        return items;
    }

    function updatePreview(form) {
        const textarea = form.querySelector('textarea[name="questions_text"]');
        const jsonInput = form.querySelector('input[name="questions_json"]');
        const countEl = form.querySelector('.question-count');
        const previewEl = form.querySelector('.questions-preview');
        const text = textarea ? textarea.value.trim() : '';
        const parsed = parseQuestionsFromText(text);
        if (countEl) countEl.textContent = parsed.length;
        if (jsonInput) jsonInput.value = JSON.stringify(parsed || []);
        if (previewEl) {
            previewEl.innerHTML = parsed.map(q => `<div class="q-preview"><strong>${escapeHtml(q.text)}</strong><ul>` + q.options.map(o => `<li>${escapeHtml(o)}${o === q.correct_answer ? ' <strong>(Correct)</strong>' : ''}</li>`).join('') + `</ul></div>`).join('') || '<p class="empty-state">No questions parsed.</p>';
        }
    }

    function escapeHtml(str) {
        return String(str).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
    }

    document.addEventListener('DOMContentLoaded', function () {
        const forms = document.querySelectorAll('form.stack-form');
        forms.forEach(form => {
            const textarea = form.querySelector('textarea[name="questions_text"]');
            if (!textarea) return;
            const previewToggle = document.createElement('button');
            previewToggle.type = 'button';
            previewToggle.className = 'btn btn-ghost';
            previewToggle.style.marginLeft = '0.5rem';
            previewToggle.textContent = 'Preview Questions';
            const title = form.querySelector('.section-title');
            if (title) title.appendChild(previewToggle);

            // create preview area
            const preview = document.createElement('div');
            preview.className = 'questions-preview panel-block';
            preview.style.display = 'none';
            textarea.parentNode.insertAdjacentElement('afterend', preview);

            const countLine = document.createElement('div');
            countLine.className = 'form-help';
            countLine.innerHTML = 'Parsed questions: <strong class="question-count">0</strong>';
            preview.parentNode.insertBefore(countLine, preview);

            textarea.addEventListener('input', () => updatePreview(form));

            previewToggle.addEventListener('click', () => {
                if (preview.style.display === 'none') {
                    updatePreview(form);
                    preview.style.display = '';
                    previewToggle.textContent = 'Hide Preview';
                } else {
                    preview.style.display = 'none';
                    previewToggle.textContent = 'Preview Questions';
                }
            });

            form.addEventListener('submit', (e) => {
                const docxInput = form.querySelector('input[name="docx_file"]');
                const hasDocx = Boolean(docxInput && docxInput.files && docxInput.files.length > 0);
                if (hasDocx && !textarea.value.trim()) {
                    return;
                }
                updatePreview(form);
                const jsonInput = form.querySelector('input[name="questions_json"]');
                const parsed = JSON.parse(jsonInput.value || '[]');
                if (!parsed || parsed.length === 0) {
                    e.preventDefault();
                    if (window.showToast) window.showToast('Validation', 'Please add at least one question or upload a DOCX file before saving the template.', 'warning');
                }
            });
        });
    });
})();
