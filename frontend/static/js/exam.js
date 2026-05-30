class ExamController {
    constructor(config) {
        this.examId = config.examId;
        this.questions = config.questions || [];
        this.answers = JSON.parse(localStorage.getItem(`exam_answers_${this.examId}`) || "{}");
        this.index = 0;
        this.elements = {
            counter: document.getElementById("questionCounter"),
            dots: document.getElementById("questionDots"),
            text: document.getElementById("questionText"),
            options: document.getElementById("optionList"),
            previous: document.getElementById("prevQuestion"),
            next: document.getElementById("nextQuestion")
        };
        this.bind();
        this.render();
    }

    bind() {
        this.elements.previous.addEventListener("click", (event) => {
            event.preventDefault();
            this.goTo(this.index - 1);
        });
        this.elements.next.addEventListener("click", (event) => {
            event.preventDefault();
            this.goTo(this.index + 1);
        });
    }

    render() {
        if (!this.questions.length) {
            this.elements.text.textContent = "No questions available.";
            return;
        }
        const question = this.questions[this.index];
        this.elements.counter.textContent = `Question ${this.index + 1} of ${this.questions.length}`;
        this.elements.text.textContent = question.text;
        this.elements.options.innerHTML = question.options.map((option, optionIndex) => {
            const id = `${question.id}_${optionIndex}`;
            const selected = this.answers[question.id] === option;
            return `
                <label class="option-choice ${selected ? "selected" : ""}" for="${id}">
                    <input type="radio" id="${id}" name="${window.escapeHtml(question.id)}" value="${window.escapeHtml(option)}" ${selected ? "checked" : ""}>
                    <span>${window.escapeHtml(option)}</span>
                </label>
            `;
        }).join("");
        this.elements.options.querySelectorAll("input").forEach((input) => {
            input.addEventListener("change", (event) => {
                this.answers[question.id] = event.target.value;
                localStorage.setItem(`exam_answers_${this.examId}`, JSON.stringify(this.answers));
                this.render();
            });
        });
        this.renderDots();
        this.elements.options.scrollTop = 0;
        this.elements.previous.disabled = this.index === 0;
        this.elements.next.disabled = this.index === this.questions.length - 1;
    }

    renderDots() {
        this.elements.dots.innerHTML = this.questions.map((question, idx) => {
            const classes = [idx === this.index ? "active" : "", this.answers[question.id] ? "answered" : ""].join(" ");
            return `<button class="${classes}" type="button" aria-label="Question ${idx + 1}" data-index="${idx}"></button>`;
        }).join("");
        this.elements.dots.querySelectorAll("button").forEach((button) => {
            button.addEventListener("click", () => this.goTo(Number(button.dataset.index)));
        });
    }

    goTo(index) {
        if (index < 0 || index >= this.questions.length) return;
        this.index = index;
        this.render();
    }

    getAnswers() {
        return { ...this.answers };
    }
}

window.examController = new ExamController(window.EXAM_CONFIG || {});
