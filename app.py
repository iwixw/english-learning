import os
from werkzeug.utils import secure_filename
from flask import Flask, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from flask_wtf.csrf import CSRFProtect

from config import Config
from forms import AchievementForm, LoginForm, QuestionForm, RegisterForm, TestForm
from models import Achievement, Lesson, Question, StudentAnswer, Test, TestComment, TestRating, TestResult, User, db

app = Flask(__name__)
app.config.from_object(Config)

ALLOWED_AUDIO = {"mp3", "ogg", "wav", "m4a"}
AUDIO_MIMETYPES = {
    "mp3": "audio/mpeg",
    "ogg": "audio/ogg",
    "wav": "audio/wav",
    "m4a": "audio/mp4",
}

db.init_app(app)
CSRFProtect(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.login_message = "Войдите, чтобы продолжить"
login_manager.login_message_category = "warning"


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


@app.template_filter("pct")
def pct_filter(value):
    """Display float percentage without trailing .0 (100.0 → '100', 85.5 → '85.5')"""
    return str(int(value)) if value == int(value) else str(round(value, 1))


import re as _re
from markupsafe import Markup, escape as _esc

@app.template_filter("safe_lesson")
def safe_lesson_filter(text):
    """Convert simple markdown-like lesson text to safe HTML."""
    if not text:
        return Markup("")
    # Escape HTML first
    t = str(_esc(text))
    # Headers
    t = _re.sub(r'^### (.+)$', r'<h3>\1</h3>', t, flags=_re.MULTILINE)
    t = _re.sub(r'^## (.+)$',  r'<h2>\1</h2>', t, flags=_re.MULTILINE)
    t = _re.sub(r'^# (.+)$',   r'<h1>\1</h1>', t, flags=_re.MULTILINE)
    # Bold / italic
    t = _re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', t)
    t = _re.sub(r'\*(.+?)\*',     r'<em>\1</em>', t)
    # Inline code
    t = _re.sub(r'`(.+?)`', r'<code>\1</code>', t)
    # Blockquote
    t = _re.sub(r'^&gt; (.+)$', r'<blockquote>\1</blockquote>', t, flags=_re.MULTILINE)
    # Unordered list items → collect into <ul>
    def wrap_lists(s):
        lines = s.split('\n')
        result = []
        in_ul = False
        for line in lines:
            if _re.match(r'^[-*] (.+)$', line):
                if not in_ul:
                    result.append('<ul>')
                    in_ul = True
                result.append('<li>' + _re.sub(r'^[-*] ', '', line) + '</li>')
            else:
                if in_ul:
                    result.append('</ul>')
                    in_ul = False
                result.append(line)
        if in_ul:
            result.append('</ul>')
        return '\n'.join(result)
    t = wrap_lists(t)
    # Ordered list
    def wrap_ol(s):
        lines = s.split('\n')
        result = []
        in_ol = False
        for line in lines:
            if _re.match(r'^\d+\. (.+)$', line):
                if not in_ol:
                    result.append('<ol>')
                    in_ol = True
                result.append('<li>' + _re.sub(r'^\d+\. ', '', line) + '</li>')
            else:
                if in_ol:
                    result.append('</ol>')
                    in_ol = False
                result.append(line)
        if in_ol:
            result.append('</ol>')
        return '\n'.join(result)
    t = wrap_ol(t)
    # Horizontal rule
    t = _re.sub(r'^---$', '<hr>', t, flags=_re.MULTILINE)
    # Paragraphs: double newline → paragraph breaks
    paragraphs = _re.split(r'\n{2,}', t)
    wrapped = []
    for p in paragraphs:
        p = p.strip()
        if not p:
            continue
        # Don't wrap block-level tags
        if _re.match(r'^<(h[1-6]|ul|ol|li|blockquote|hr|table)', p):
            wrapped.append(p)
        else:
            wrapped.append('<p>' + p.replace('\n', '<br>') + '</p>')
    return Markup('\n'.join(wrapped))


# ──────────────────── Auth ────────────────────


@app.route("/")
def index():
    if current_user.is_authenticated:
        if current_user.role == "teacher":
            return redirect(url_for("teacher_dashboard"))
        if current_user.role == "admin":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("student_dashboard"))
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    form = RegisterForm()
    if form.validate_on_submit():
        user = User(
            username=form.username.data,
            email=form.email.data,
            role=form.role.data,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()
        flash("Регистрация прошла успешно! Войдите в аккаунт.", "success")
        return redirect(url_for("login"))
    return render_template("auth/register.html", form=form)


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            next_page = request.args.get("next")
            flash(f"Добро пожаловать, {user.username}!", "success")
            return redirect(next_page or url_for("index"))
        flash("Неверное имя пользователя или пароль", "danger")
    return render_template("auth/login.html", form=form)


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Вы вышли из аккаунта", "info")
    return redirect(url_for("index"))


# ──────────────────── Teacher ────────────────────


@app.route("/teacher")
@login_required
def teacher_dashboard():
    if current_user.role != "teacher":
        flash("Доступ только для преподавателей", "danger")
        return redirect(url_for("index"))
    tests = current_user.tests_created.order_by(Test.created_at.desc()).all()
    return render_template("teacher/dashboard.html", tests=tests)


@app.route("/teacher/test/create", methods=["GET", "POST"])
@login_required
def create_test():
    if current_user.role != "teacher":
        flash("Доступ только для преподавателей", "danger")
        return redirect(url_for("index"))
    form = TestForm()
    if form.validate_on_submit():
        test = Test(
            title=form.title.data,
            description=form.description.data,
            difficulty=form.difficulty.data,
            category=form.category.data,
            time_limit=form.time_limit.data or None,
            allow_retake=form.allow_retake.data,
            teacher_id=current_user.id,
        )
        db.session.add(test)
        db.session.commit()
        flash("Тест создан! Добавьте вопросы.", "success")
        return redirect(url_for("edit_test", test_id=test.id))
    return render_template("teacher/create_test.html", form=form)


@app.route("/teacher/test/<int:test_id>", methods=["GET", "POST"])
@login_required
def edit_test(test_id):
    test = Test.query.get_or_404(test_id)
    if test.teacher_id != current_user.id:
        flash("Нет доступа к этому тесту", "danger")
        return redirect(url_for("teacher_dashboard"))

    form = QuestionForm()
    if form.validate_on_submit():
        question = Question(
            test_id=test.id,
            text=form.text.data,
            option_a=form.option_a.data,
            option_b=form.option_b.data,
            option_c=form.option_c.data,
            option_d=form.option_d.data,
            correct_answer=form.correct_answer.data,
            order=test.questions.count(),
        )
        db.session.add(question)
        db.session.commit()
        flash("Вопрос добавлен!", "success")
        return redirect(url_for("edit_test", test_id=test.id))

    questions = test.questions.order_by(Question.order).all()
    return render_template(
        "teacher/edit_test.html", test=test, form=form, questions=questions
    )


@app.route("/teacher/test/<int:test_id>/content", methods=["POST"])
@login_required
def save_test_content(test_id):
    test = Test.query.get_or_404(test_id)
    if test.teacher_id != current_user.id:
        flash("Нет доступа", "danger")
        return redirect(url_for("teacher_dashboard"))

    if test.category == "reading":
        test.passage = request.form.get("passage", "").strip() or None
        db.session.commit()
        flash("Текст для чтения сохранён", "success")

    elif test.category == "listening":
        file = request.files.get("audio")
        if file and file.filename:
            parts = file.filename.rsplit(".", 1)
            ext = parts[-1].lower() if len(parts) == 2 else ""
            if ext in ALLOWED_AUDIO:
                try:
                    # Store the audio bytes in the DB so they survive Render restarts
                    test.audio_data = file.read()
                    test.audio_mimetype = AUDIO_MIMETYPES.get(ext, "audio/mpeg")
                    test.audio_filename = f"test_{test_id}.{ext}"
                    db.session.commit()
                    flash("Аудиофайл загружен", "success")
                except Exception as e:
                    flash(f"Ошибка при сохранении файла: {e}", "danger")
            else:
                flash(f"Недопустимый формат «{ext}». Допустимые: mp3, ogg, wav, m4a", "danger")
        else:
            flash("Выберите файл", "danger")

    return redirect(url_for("edit_test", test_id=test_id))


@app.route("/test/<int:test_id>/audio")
def test_audio(test_id):
    test = Test.query.get_or_404(test_id)
    if not test.audio_data:
        abort(404)
    return Response(
        test.audio_data,
        mimetype=test.audio_mimetype or "audio/mpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.route("/teacher/test/<int:test_id>/toggle_retake", methods=["POST"])
@login_required
def toggle_retake(test_id):
    test = Test.query.get_or_404(test_id)
    if test.teacher_id != current_user.id:
        flash("Нет доступа", "danger")
        return redirect(url_for("teacher_dashboard"))
    test.allow_retake = not test.allow_retake
    db.session.commit()
    status = "разрешено" if test.allow_retake else "запрещено"
    flash(f"Повторное прохождение {status}", "success")
    return redirect(url_for("edit_test", test_id=test_id))


@app.route("/teacher/test/<int:test_id>/publish", methods=["POST"])
@login_required
def publish_test(test_id):
    test = Test.query.get_or_404(test_id)
    if test.teacher_id != current_user.id:
        flash("Нет доступа", "danger")
        return redirect(url_for("teacher_dashboard"))
    if test.questions.count() == 0:
        flash("Добавьте хотя бы один вопрос перед публикацией", "warning")
        return redirect(url_for("edit_test", test_id=test.id))
    test.is_published = not test.is_published
    db.session.commit()
    status = "опубликован" if test.is_published else "скрыт"
    flash(f"Тест {status}!", "success")
    return redirect(url_for("edit_test", test_id=test.id))


@app.route("/teacher/question/<int:question_id>/edit", methods=["POST"])
@login_required
def edit_question(question_id):
    question = Question.query.get_or_404(question_id)
    if question.test.teacher_id != current_user.id:
        flash("Нет доступа", "danger")
        return redirect(url_for("teacher_dashboard"))
    question.text = request.form.get("text", question.text)
    question.option_a = request.form.get("option_a", question.option_a)
    question.option_b = request.form.get("option_b", question.option_b)
    question.option_c = request.form.get("option_c", question.option_c)
    question.option_d = request.form.get("option_d", question.option_d)
    new_correct = request.form.get("correct_answer")
    if new_correct in ("a", "b", "c", "d"):
        question.correct_answer = new_correct
    db.session.commit()
    flash("Вопрос обновлён", "success")
    return redirect(url_for("edit_test", test_id=question.test_id))


@app.route("/teacher/question/<int:question_id>/delete", methods=["POST"])
@login_required
def delete_question(question_id):
    question = Question.query.get_or_404(question_id)
    test = question.test
    if test.teacher_id != current_user.id:
        flash("Нет доступа", "danger")
        return redirect(url_for("teacher_dashboard"))
    db.session.delete(question)
    db.session.commit()
    flash("Вопрос удалён", "success")
    return redirect(url_for("edit_test", test_id=test.id))


@app.route("/teacher/test/<int:test_id>/delete", methods=["POST"])
@login_required
def delete_test(test_id):
    test = Test.query.get_or_404(test_id)
    if test.teacher_id != current_user.id:
        flash("Нет доступа", "danger")
        return redirect(url_for("teacher_dashboard"))
    db.session.delete(test)
    db.session.commit()
    flash("Тест удалён", "success")
    return redirect(url_for("teacher_dashboard"))


@app.route("/teacher/test/<int:test_id>/results")
@login_required
def teacher_test_results(test_id):
    test = Test.query.get_or_404(test_id)
    if test.teacher_id != current_user.id and current_user.role != "admin":
        flash("Нет доступа", "danger")
        return redirect(url_for("teacher_dashboard"))
    results = test.results.order_by(TestResult.completed_at.desc()).all()

    # Attempt numbers per student
    student_attempt_counts = {}
    attempt_nums = {}
    for r in reversed(results):
        student_attempt_counts[r.student_id] = student_attempt_counts.get(r.student_id, 0) + 1
        attempt_nums[r.id] = student_attempt_counts[r.student_id]

    # Unique-student stats (best result per student)
    best_by_student = {}
    for r in results:
        if r.student_id not in best_by_student or r.percentage > best_by_student[r.student_id].percentage:
            best_by_student[r.student_id] = r
    unique_results = list(best_by_student.values())
    unique_count = len(unique_results)
    unique_avg = round(sum(r.percentage for r in unique_results) / unique_count, 1) if unique_count else 0
    unique_best = max((r.percentage for r in unique_results), default=0)

    return render_template(
        "teacher/test_results.html",
        test=test,
        results=results,
        attempt_nums=attempt_nums,
        unique_count=unique_count,
        unique_avg=unique_avg,
        unique_best=unique_best,
    )


# ──────────────────── Teacher Achievements ────────────────────


@app.route("/teacher/achievements")
@login_required
def teacher_achievements():
    if current_user.role != "teacher":
        return redirect(url_for("index"))
    achievements = Achievement.query.filter_by(teacher_id=current_user.id)\
        .order_by(Achievement.created_at.desc()).all()
    my_tests = current_user.tests_created.filter_by(is_published=True).all()
    form = AchievementForm()
    form.test_id.choices = [(0, "— выберите тест —")] + [(t.id, t.title) for t in my_tests]
    return render_template("teacher/achievements.html", achievements=achievements, form=form, my_tests=my_tests)


@app.route("/teacher/achievements/create", methods=["POST"])
@login_required
def create_achievement():
    if current_user.role != "teacher":
        return redirect(url_for("index"))
    my_tests = current_user.tests_created.filter_by(is_published=True).all()
    form = AchievementForm()
    form.test_id.choices = [(0, "— выберите тест —")] + [(t.id, t.title) for t in my_tests]
    if form.validate_on_submit():
        test_id = form.test_id.data if form.test_id.data != 0 else None
        ach = Achievement(
            teacher_id=current_user.id,
            name=form.name.data,
            description=form.description.data,
            icon=form.icon.data,
            color=form.color.data,
            condition_type=form.condition_type.data,
            condition_value=form.condition_value.data,
            test_id=test_id,
        )
        db.session.add(ach)
        db.session.commit()
        flash("Достижение создано!", "success")
    else:
        for field, errors in form.errors.items():
            for e in errors:
                flash(f"{e}", "danger")
    return redirect(url_for("teacher_achievements"))


@app.route("/teacher/achievements/<int:ach_id>/delete", methods=["POST"])
@login_required
def delete_achievement(ach_id):
    ach = Achievement.query.get_or_404(ach_id)
    if ach.teacher_id != current_user.id:
        flash("Нет доступа", "danger")
        return redirect(url_for("teacher_achievements"))
    db.session.delete(ach)
    db.session.commit()
    flash("Достижение удалено", "success")
    return redirect(url_for("teacher_achievements"))


# ──────────────────── Student ────────────────────


@app.route("/student")
@login_required
def student_dashboard():
    if current_user.role != "student":
        flash("Доступ только для учеников", "danger")
        return redirect(url_for("index"))
    tests = Test.query.filter_by(is_published=True).order_by(Test.created_at.desc()).all()
    my_results = {
        r.test_id: r
        for r in current_user.test_results.order_by(TestResult.completed_at.asc()).all()
    }
    avg_ratings = get_avg_ratings(tests)
    return render_template("student/dashboard.html", tests=tests, my_results=my_results, avg_ratings=avg_ratings)


def compute_builtin_achievements(user):
    """Build the 12 standard achievements + a summary for any user (student)."""
    all_results = user.test_results.order_by(TestResult.completed_at.asc()).all()
    total_attempts  = len(all_results)
    unique_tests    = len({r.test_id for r in all_results})
    perfect_count   = sum(1 for r in all_results if r.percentage == 100)
    avg_pct         = round(sum(r.percentage for r in all_results) / total_attempts, 1) if total_attempts else 0
    categories_done = {r.test.category for r in all_results}
    all_categories  = {"grammar", "vocabulary", "reading", "listening", "mixed"}
    grammar_count   = sum(1 for r in all_results if r.test.category == "grammar")
    vocab_count     = sum(1 for r in all_results if r.test.category == "vocabulary")
    timer_done      = any(r.test.time_limit for r in all_results)

    attempts_per_test = {}
    for r in all_results:
        attempts_per_test[r.test_id] = attempts_per_test.get(r.test_id, 0) + 1
    max_attempts_one_test = max(attempts_per_test.values(), default=0)

    achievements = [
        {
            "name": "Первый шаг",
            "desc": "Пройти первый тест",
            "icon": "bi-flag-fill",
            "color": "#7c3aed",
            "bg":    "#ede9fe",
            "unlocked": total_attempts >= 1,
            "progress": (min(total_attempts, 1), 1),
        },
        {
            "name": "Отличник",
            "desc": "Получить 100% в тесте",
            "icon": "bi-star-fill",
            "color": "#f59e0b",
            "bg":    "#fef3c7",
            "unlocked": perfect_count >= 1,
            "progress": (min(perfect_count, 1), 1),
        },
        {
            "name": "Хорошист",
            "desc": "Средний балл выше 80%",
            "icon": "bi-graph-up-arrow",
            "color": "#10b981",
            "bg":    "#d1fae5",
            "unlocked": avg_pct >= 80 and total_attempts > 0,
            "progress": (int(avg_pct), 80),
        },
        {
            "name": "Настойчивый",
            "desc": "Пройти 5 уникальных тестов",
            "icon": "bi-lightning-fill",
            "color": "#0ea5e9",
            "bg":    "#e0f2fe",
            "unlocked": unique_tests >= 5,
            "progress": (min(unique_tests, 5), 5),
        },
        {
            "name": "Знаток",
            "desc": "Пройти 10 уникальных тестов",
            "icon": "bi-mortarboard-fill",
            "color": "#7c3aed",
            "bg":    "#ede9fe",
            "unlocked": unique_tests >= 10,
            "progress": (min(unique_tests, 10), 10),
        },
        {
            "name": "Марафонец",
            "desc": "Сделать 10 попыток",
            "icon": "bi-activity",
            "color": "#f43f5e",
            "bg":    "#ffe4e6",
            "unlocked": total_attempts >= 10,
            "progress": (min(total_attempts, 10), 10),
        },
        {
            "name": "Перфекционист",
            "desc": "Получить 100% три раза",
            "icon": "bi-gem",
            "color": "#06b6d4",
            "bg":    "#cffafe",
            "unlocked": perfect_count >= 3,
            "progress": (min(perfect_count, 3), 3),
        },
        {
            "name": "Упорный",
            "desc": "Пройти один тест 3 и более раз",
            "icon": "bi-arrow-repeat",
            "color": "#f59e0b",
            "bg":    "#fef3c7",
            "unlocked": max_attempts_one_test >= 3,
            "progress": (min(max_attempts_one_test, 3), 3),
        },
        {
            "name": "Грамматик",
            "desc": "Пройти 3 теста по грамматике",
            "icon": "bi-pencil-fill",
            "color": "#10b981",
            "bg":    "#d1fae5",
            "unlocked": grammar_count >= 3,
            "progress": (min(grammar_count, 3), 3),
        },
        {
            "name": "Лексикон",
            "desc": "Пройти 3 теста по лексике",
            "icon": "bi-book-fill",
            "color": "#7c3aed",
            "bg":    "#ede9fe",
            "unlocked": vocab_count >= 3,
            "progress": (min(vocab_count, 3), 3),
        },
        {
            "name": "Всесторонний",
            "desc": "Пройти тесты всех 5 категорий",
            "icon": "bi-globe2",
            "color": "#0ea5e9",
            "bg":    "#e0f2fe",
            "unlocked": all_categories.issubset(categories_done),
            "progress": (len(categories_done & all_categories), 5),
        },
        {
            "name": "Быстрый ум",
            "desc": "Пройти тест с таймером",
            "icon": "bi-stopwatch-fill",
            "color": "#f43f5e",
            "bg":    "#ffe4e6",
            "unlocked": timer_done,
            "progress": (1 if timer_done else 0, 1),
        },
    ]

    summary = {
        "total_attempts": total_attempts,
        "unique_tests": unique_tests,
        "perfect_count": perfect_count,
        "avg_pct": avg_pct,
    }
    return achievements, all_results, summary


@app.route("/student/achievements")
@login_required
def student_achievements():
    if current_user.role != "student":
        flash("Доступ только для учеников", "danger")
        return redirect(url_for("index"))

    achievements, all_results, summary = compute_builtin_achievements(current_user)
    total_attempts = summary["total_attempts"]

    # ── Teacher-defined achievements ──
    all_teacher_achs = Achievement.query.all()
    # Index results by test_id for fast lookup
    results_by_test = {}
    for r in all_results:
        results_by_test.setdefault(r.test_id, []).append(r)

    teacher_defined = []
    for ach in all_teacher_achs:
        unlocked = False
        progress = (0, 1)

        if ach.condition_type == "pass_test" and ach.test_id:
            done = ach.test_id in results_by_test
            unlocked = done
            progress = (1 if done else 0, 1)

        elif ach.condition_type == "score_test" and ach.test_id and ach.condition_value:
            best = max((r.percentage for r in results_by_test.get(ach.test_id, [])), default=0)
            unlocked = best >= ach.condition_value
            progress = (int(best), ach.condition_value)

        elif ach.condition_type == "perfect_test" and ach.test_id:
            has_perfect = any(r.percentage == 100 for r in results_by_test.get(ach.test_id, []))
            unlocked = has_perfect
            progress = (1 if has_perfect else 0, 1)

        elif ach.condition_type == "n_tests_author":
            n = ach.condition_value or 1
            count = len({r.test_id for r in all_results if r.test.teacher_id == ach.teacher_id})
            unlocked = count >= n
            progress = (min(count, n), n)

        teacher_defined.append({
            "ach": ach,
            "unlocked": unlocked,
            "progress": progress,
        })

    unlocked_count = sum(1 for a in achievements if a["unlocked"])

    # Per-author achievements
    author_stats = {}
    for r in all_results:
        teacher = r.test.author
        if teacher.id not in author_stats:
            author_stats[teacher.id] = {
                "teacher": teacher,
                "count": 0,
                "total_by_teacher": teacher.tests_created.filter_by(is_published=True).count(),
            }
        author_stats[teacher.id]["count"] += 1

    author_achievements = []
    levels = [
        (1,  "Знакомый",          "bi-person",            "#6b7280", "#f3f4f6"),
        (2,  "Ученик",            "bi-person-check",      "#0ea5e9", "#e0f2fe"),
        (3,  "Постоянный ученик", "bi-person-badge",      "#10b981", "#d1fae5"),
        (5,  "Преданный ученик",  "bi-person-heart",      "#7c3aed", "#ede9fe"),
        (10, "Лучший ученик",     "bi-person-fill",       "#f59e0b", "#fef3c7"),
    ]
    for stat in author_stats.values():
        count = stat["count"]
        current_level = None
        next_level = None
        for req, title, icon, color, bg in levels:
            if count >= req:
                current_level = (req, title, icon, color, bg)
            else:
                if next_level is None:
                    next_level = (req, title, icon, color, bg)
        if current_level:
            req, title, icon, color, bg = current_level
            nreq = next_level[0] if next_level else req
            author_achievements.append({
                "teacher":       stat["teacher"],
                "count":         count,
                "total":         stat["total_by_teacher"],
                "title":         title,
                "icon":          icon,
                "color":         color,
                "bg":            bg,
                "next_req":      next_level[0] if next_level else None,
                "next_title":    next_level[1] if next_level else None,
                "progress":      (count, next_level[0] if next_level else count),
            })

    return render_template(
        "student/achievements.html",
        achievements=achievements,
        unlocked_count=unlocked_count,
        total_attempts=total_attempts,
        author_achievements=author_achievements,
        teacher_defined=teacher_defined,
    )


@app.route("/author/<int:teacher_id>")
@login_required
def author_page(teacher_id):
    # Kept for backward compatibility — now everyone has a unified profile page
    return redirect(url_for("profile", user_id=teacher_id))


@app.route("/user/<int:user_id>")
@login_required
def profile(user_id):
    user = User.query.get_or_404(user_id)

    # Results the viewing student has on each test (to show "passed" badges)
    my_results = {}
    if current_user.role == "student":
        my_results = {
            r.test_id: r
            for r in current_user.test_results.order_by(TestResult.completed_at.asc()).all()
        }

    achievements = summary = None
    unlocked_count = 0
    tests = []
    unique_students = 0

    if user.role == "student":
        achievements, _all, summary = compute_builtin_achievements(user)
        unlocked_count = sum(1 for a in achievements if a["unlocked"])
    else:
        # teacher / admin — show authored published tests
        tests = Test.query.filter_by(teacher_id=user.id, is_published=True)\
            .order_by(Test.created_at.desc()).all()
        unique_students = len({r.student_id for t in tests for r in t.results.all()})

    return render_template(
        "profile.html",
        user=user,
        my_results=my_results,
        achievements=achievements,
        summary=summary,
        unlocked_count=unlocked_count,
        tests=tests,
        unique_students=unique_students,
    )


def get_avg_ratings(tests):
    """Return dict {test_id: (avg_float, count)} for a list of tests."""
    from sqlalchemy import func
    test_ids = [t.id for t in tests]
    if not test_ids:
        return {}
    rows = db.session.query(
        TestRating.test_id,
        func.avg(TestRating.rating).label("avg"),
        func.count(TestRating.id).label("cnt"),
    ).filter(TestRating.test_id.in_(test_ids)).group_by(TestRating.test_id).all()
    return {r.test_id: (round(r.avg, 1), r.cnt) for r in rows}


@app.route("/catalog")
@login_required
def catalog():
    tests = Test.query.filter_by(is_published=True).order_by(Test.created_at.desc()).all()
    avg_ratings = get_avg_ratings(tests)
    lessons = Lesson.query.filter_by(is_published=True).order_by(Lesson.created_at.desc()).all()
    tab = request.args.get("tab", "tests")
    return render_template("catalog.html", tests=tests, avg_ratings=avg_ratings,
                           lessons=lessons, active_tab=tab)


@app.route("/student/history")
@login_required
def student_history():
    if current_user.role != "student":
        flash("Доступ только для учеников", "danger")
        return redirect(url_for("index"))

    all_results = current_user.test_results.order_by(TestResult.completed_at.desc()).all()

    # Latest result per test
    latest_by_test = {}
    for r in reversed(all_results):
        latest_by_test[r.test_id] = r

    # Stats overall
    total_attempts = len(all_results)
    unique_tests   = len(latest_by_test)
    avg_pct        = round(sum(r.percentage for r in all_results) / total_attempts, 1) if total_attempts else 0
    best_pct       = max((r.percentage for r in all_results), default=0)

    # Stats by difficulty
    diff_stats = {}
    for r in all_results:
        d = r.test.difficulty
        if d not in diff_stats:
            diff_stats[d] = {"count": 0, "total_pct": 0}
        diff_stats[d]["count"] += 1
        diff_stats[d]["total_pct"] += r.percentage
    for d in diff_stats:
        diff_stats[d]["avg"] = round(diff_stats[d]["total_pct"] / diff_stats[d]["count"], 1)

    # All attempts count per test (for display)
    attempts_by_test = {}
    for r in all_results:
        attempts_by_test[r.test_id] = attempts_by_test.get(r.test_id, 0) + 1

    return render_template(
        "student/history.html",
        all_results=all_results,
        latest_by_test=latest_by_test,
        total_attempts=total_attempts,
        unique_tests=unique_tests,
        avg_pct=avg_pct,
        best_pct=best_pct,
        diff_stats=diff_stats,
        attempts_by_test=attempts_by_test,
    )


@app.route("/student/test/<int:test_id>", methods=["GET", "POST"])
@login_required
def take_test(test_id):
    if current_user.role != "student":
        flash("Доступ только для учеников", "danger")
        return redirect(url_for("index"))

    test = Test.query.get_or_404(test_id)
    if not test.is_published:
        flash("Тест недоступен", "warning")
        return redirect(url_for("student_dashboard"))

    already_taken = TestResult.query.filter_by(
        student_id=current_user.id, test_id=test.id
    ).first()
    if already_taken and not test.allow_retake:
        flash("Повторное прохождение этого теста запрещено преподавателем.", "warning")
        return redirect(url_for("test_result", result_id=already_taken.id))

    questions = test.questions.order_by(Question.order).all()

    if request.method == "POST":
        score = 0
        total = len(questions)
        result = TestResult(
            student_id=current_user.id,
            test_id=test.id,
            score=0,
            total=total,
            percentage=0,
        )
        db.session.add(result)
        db.session.flush()

        for q in questions:
            selected = request.form.get(f"q_{q.id}", "")
            is_correct = selected == q.correct_answer
            if is_correct:
                score += 1
            answer = StudentAnswer(
                result_id=result.id,
                question_id=q.id,
                selected_answer=selected,
                is_correct=is_correct,
            )
            db.session.add(answer)

        result.score = score
        result.percentage = round(score / total * 100, 1) if total > 0 else 0
        db.session.commit()
        return redirect(url_for("test_result", result_id=result.id))

    return render_template("student/take_test.html", test=test, questions=questions)


@app.route("/student/result/<int:result_id>")
@login_required
def test_result(result_id):
    result = TestResult.query.get_or_404(result_id)
    is_owner = result.student_id == current_user.id
    is_teacher = result.test.teacher_id == current_user.id
    is_admin = current_user.role == "admin"
    if not (is_owner or is_teacher or is_admin):
        flash("Нет доступа", "danger")
        return redirect(url_for("index"))
    answers = result.answers.all()

    # Rating
    my_rating = TestRating.query.filter_by(
        test_id=result.test_id, student_id=result.student_id
    ).first() if is_owner else None
    can_rate = is_owner  # already completed the test (we have a result)

    # Comments (only top-level, replies fetched via relationship)
    comments = TestComment.query.filter_by(
        test_id=result.test_id, parent_id=None
    ).order_by(TestComment.created_at.asc()).all()

    return render_template(
        "student/result.html",
        result=result, answers=answers,
        my_rating=my_rating, can_rate=can_rate,
        comments=comments, is_teacher=is_teacher,
    )


@app.route("/test/<int:test_id>/rate", methods=["POST"])
@login_required
def rate_test(test_id):
    test = Test.query.get_or_404(test_id)
    if current_user.role != "student":
        return redirect(url_for("index"))
    # Must have completed the test
    result = TestResult.query.filter_by(
        student_id=current_user.id, test_id=test_id
    ).first()
    if not result:
        flash("Сначала пройдите тест", "warning")
        return redirect(url_for("student_dashboard"))

    rating_val = int(request.form.get("rating", 0))
    if rating_val < 1 or rating_val > 5:
        flash("Оценка должна быть от 1 до 5", "danger")
        return redirect(url_for("test_result", result_id=result.id))

    existing = TestRating.query.filter_by(
        test_id=test_id, student_id=current_user.id
    ).first()
    if existing:
        existing.rating = rating_val
    else:
        db.session.add(TestRating(
            test_id=test_id, student_id=current_user.id, rating=rating_val
        ))
    db.session.commit()
    flash("Оценка сохранена!", "success")
    return redirect(url_for("test_result", result_id=result.id))


@app.route("/test/<int:test_id>/comment", methods=["POST"])
@login_required
def add_comment(test_id):
    test = Test.query.get_or_404(test_id)
    text = request.form.get("text", "").strip()
    if not text:
        flash("Комментарий не может быть пустым", "warning")
        return redirect(request.referrer or url_for("student_dashboard"))

    # Students must have completed the test to comment
    if current_user.role == "student":
        result = TestResult.query.filter_by(
            student_id=current_user.id, test_id=test_id
        ).first()
        if not result:
            flash("Сначала пройдите тест", "warning")
            return redirect(url_for("student_dashboard"))
        redirect_to = url_for("test_result", result_id=result.id)
    else:
        # Teacher/admin can comment freely
        redirect_to = request.referrer or url_for("teacher_dashboard")

    db.session.add(TestComment(
        test_id=test_id, user_id=current_user.id, text=text
    ))
    db.session.commit()
    flash("Комментарий добавлен", "success")
    return redirect(redirect_to)


@app.route("/comment/<int:comment_id>/reply", methods=["POST"])
@login_required
def reply_comment(comment_id):
    parent = TestComment.query.get_or_404(comment_id)
    # Only teacher who owns the test can reply
    if current_user.role not in ("teacher", "admin") or \
       (current_user.role == "teacher" and parent.test.teacher_id != current_user.id):
        flash("Нет доступа", "danger")
        return redirect(request.referrer or url_for("index"))

    text = request.form.get("text", "").strip()
    if not text:
        flash("Ответ не может быть пустым", "warning")
        return redirect(request.referrer)

    db.session.add(TestComment(
        test_id=parent.test_id, user_id=current_user.id,
        text=text, parent_id=parent.id
    ))
    db.session.commit()
    flash("Ответ добавлен", "success")
    return redirect(request.referrer or url_for("index"))


@app.route("/comment/<int:comment_id>/delete", methods=["POST"])
@login_required
def delete_comment(comment_id):
    comment = TestComment.query.get_or_404(comment_id)
    is_own = comment.user_id == current_user.id
    is_test_teacher = comment.test.teacher_id == current_user.id
    is_admin = current_user.role == "admin"
    if not (is_own or is_test_teacher or is_admin):
        flash("Нет доступа", "danger")
        return redirect(request.referrer or url_for("index"))
    db.session.delete(comment)
    db.session.commit()
    flash("Комментарий удалён", "success")
    return redirect(request.referrer or url_for("index"))


# ──────────────────── Lessons ────────────────────


@app.route("/lessons")
@login_required
def lessons_list():
    level = request.args.get("level", "all")
    category = request.args.get("category", "all")
    q = Lesson.query.filter_by(is_published=True)
    if level != "all":
        q = q.filter_by(level=level)
    if category != "all":
        q = q.filter_by(category=category)
    lessons = q.order_by(Lesson.created_at.desc()).all()
    return render_template("lessons/list.html", lessons=lessons,
                           sel_level=level, sel_category=category)


@app.route("/lessons/<int:lesson_id>")
@login_required
def lesson_detail(lesson_id):
    lesson = Lesson.query.get_or_404(lesson_id)
    if not lesson.is_published and (
        current_user.role not in ("teacher", "admin") or
        (current_user.role == "teacher" and lesson.teacher_id != current_user.id)
    ):
        flash("Урок недоступен", "warning")
        return redirect(url_for("lessons_list"))
    return render_template("lessons/detail.html", lesson=lesson)


@app.route("/teacher/lessons")
@login_required
def teacher_lessons():
    if current_user.role != "teacher":
        return redirect(url_for("index"))
    lessons = Lesson.query.filter_by(teacher_id=current_user.id)\
        .order_by(Lesson.created_at.desc()).all()
    return render_template("teacher/lessons.html", lessons=lessons)


@app.route("/teacher/lessons/create", methods=["GET", "POST"])
@login_required
def create_lesson():
    if current_user.role != "teacher":
        return redirect(url_for("index"))
    if request.method == "POST":
        lesson = Lesson(
            teacher_id=current_user.id,
            title=request.form.get("title", "").strip(),
            description=request.form.get("description", "").strip(),
            level=request.form.get("level", "A1"),
            category=request.form.get("category", "grammar"),
            content=request.form.get("content", "").strip(),
            is_published=bool(request.form.get("is_published")),
        )
        if not lesson.title:
            flash("Введите название урока", "danger")
            return render_template("teacher/edit_lesson.html", lesson=None)
        db.session.add(lesson)
        db.session.commit()
        flash("Урок создан!", "success")
        return redirect(url_for("teacher_edit_lesson", lesson_id=lesson.id))
    return render_template("teacher/edit_lesson.html", lesson=None)


@app.route("/teacher/lessons/<int:lesson_id>/edit", methods=["GET", "POST"])
@login_required
def teacher_edit_lesson(lesson_id):
    lesson = Lesson.query.get_or_404(lesson_id)
    if lesson.teacher_id != current_user.id:
        flash("Нет доступа", "danger")
        return redirect(url_for("teacher_lessons"))
    if request.method == "POST":
        lesson.title       = request.form.get("title", lesson.title).strip()
        lesson.description = request.form.get("description", "").strip()
        lesson.level       = request.form.get("level", lesson.level)
        lesson.category    = request.form.get("category", lesson.category)
        lesson.content     = request.form.get("content", "").strip()
        lesson.is_published = bool(request.form.get("is_published"))
        db.session.commit()
        flash("Урок сохранён!", "success")
        return redirect(url_for("teacher_edit_lesson", lesson_id=lesson.id))
    return render_template("teacher/edit_lesson.html", lesson=lesson)


@app.route("/teacher/lessons/<int:lesson_id>/delete", methods=["POST"])
@login_required
def delete_lesson(lesson_id):
    lesson = Lesson.query.get_or_404(lesson_id)
    if lesson.teacher_id != current_user.id:
        flash("Нет доступа", "danger")
        return redirect(url_for("teacher_lessons"))
    db.session.delete(lesson)
    db.session.commit()
    flash("Урок удалён", "success")
    return redirect(url_for("teacher_lessons"))


# ──────────────────── Admin ────────────────────


def require_admin():
    if not current_user.is_authenticated or current_user.role != "admin":
        flash("Доступ только для администраторов", "danger")
        return redirect(url_for("index"))
    return None


@app.route("/admin")
@login_required
def admin_dashboard():
    if (err := require_admin()):
        return err
    total_users = User.query.count()
    total_students = User.query.filter_by(role="student").count()
    total_teachers = User.query.filter_by(role="teacher").count()
    total_tests = Test.query.count()
    total_published = Test.query.filter_by(is_published=True).count()
    total_results = TestResult.query.count()
    return render_template(
        "admin/dashboard.html",
        total_users=total_users,
        total_students=total_students,
        total_teachers=total_teachers,
        total_tests=total_tests,
        total_published=total_published,
        total_results=total_results,
    )


@app.route("/admin/users")
@login_required
def admin_users():
    if (err := require_admin()):
        return err
    users = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=users)


@app.route("/admin/user/<int:user_id>/delete", methods=["POST"])
@login_required
def admin_delete_user(user_id):
    if (err := require_admin()):
        return err
    if user_id == current_user.id:
        flash("Нельзя удалить собственный аккаунт", "warning")
        return redirect(url_for("admin_users"))
    user = User.query.get_or_404(user_id)
    db.session.delete(user)
    db.session.commit()
    flash(f"Пользователь «{user.username}» удалён", "success")
    return redirect(url_for("admin_users"))


@app.route("/admin/user/<int:user_id>/role", methods=["POST"])
@login_required
def admin_change_role(user_id):
    if (err := require_admin()):
        return err
    if user_id == current_user.id:
        flash("Нельзя изменить роль собственного аккаунта", "warning")
        return redirect(url_for("admin_users"))
    user = User.query.get_or_404(user_id)
    new_role = request.form.get("role")
    if new_role not in ("student", "teacher", "admin"):
        flash("Неверная роль", "danger")
        return redirect(url_for("admin_users"))
    user.role = new_role
    db.session.commit()
    flash(f"Роль пользователя «{user.username}» изменена на «{new_role}»", "success")
    return redirect(url_for("admin_users"))


@app.route("/admin/tests")
@login_required
def admin_tests():
    if (err := require_admin()):
        return err
    tests = Test.query.order_by(Test.created_at.desc()).all()
    return render_template("admin/tests.html", tests=tests)


@app.route("/admin/test/<int:test_id>/delete", methods=["POST"])
@login_required
def admin_delete_test(test_id):
    if (err := require_admin()):
        return err
    test = Test.query.get_or_404(test_id)
    title = test.title
    db.session.delete(test)
    db.session.commit()
    flash(f"Тест «{title}» удалён", "success")
    return redirect(url_for("admin_tests"))


@app.route("/admin/lessons")
@login_required
def admin_lessons():
    if (err := require_admin()):
        return err
    lessons = Lesson.query.order_by(Lesson.created_at.desc()).all()
    return render_template("admin/lessons.html", lessons=lessons)


@app.route("/admin/lesson/<int:lesson_id>/delete", methods=["POST"])
@login_required
def admin_delete_lesson(lesson_id):
    if (err := require_admin()):
        return err
    lesson = Lesson.query.get_or_404(lesson_id)
    title = lesson.title
    db.session.delete(lesson)
    db.session.commit()
    flash(f"Урок «{title}» удалён", "success")
    return redirect(url_for("admin_lessons"))


# ──────────────────── Init DB ────────────────────

with app.app_context():
    db.create_all()
    # Auto-migrate: add new columns to existing DB if missing
    with db.engine.connect() as conn:
        for sql in [
            "ALTER TABLE test ADD COLUMN IF NOT EXISTS category VARCHAR(50) DEFAULT 'mixed'",
            "ALTER TABLE test ADD COLUMN IF NOT EXISTS time_limit INTEGER",
            "ALTER TABLE test ADD COLUMN IF NOT EXISTS passage TEXT",
            "ALTER TABLE test ADD COLUMN IF NOT EXISTS audio_filename VARCHAR(200)",
            "ALTER TABLE test ADD COLUMN IF NOT EXISTS audio_data BYTEA",
            "ALTER TABLE test ADD COLUMN IF NOT EXISTS audio_mimetype VARCHAR(60)",
            "ALTER TABLE test ADD COLUMN IF NOT EXISTS allow_retake BOOLEAN DEFAULT 1",
            """CREATE TABLE IF NOT EXISTS test_rating (
                id INTEGER PRIMARY KEY,
                test_id INTEGER NOT NULL REFERENCES test(id),
                student_id INTEGER NOT NULL REFERENCES user(id),
                rating INTEGER NOT NULL,
                created_at DATETIME
            )""",
            """CREATE TABLE IF NOT EXISTS test_comment (
                id INTEGER PRIMARY KEY,
                test_id INTEGER NOT NULL REFERENCES test(id),
                user_id INTEGER NOT NULL REFERENCES user(id),
                text TEXT NOT NULL,
                parent_id INTEGER REFERENCES test_comment(id),
                created_at DATETIME
            )""",
            """CREATE TABLE IF NOT EXISTS achievement (
                id INTEGER PRIMARY KEY,
                teacher_id INTEGER NOT NULL REFERENCES user(id),
                name VARCHAR(100) NOT NULL,
                description VARCHAR(300) NOT NULL,
                icon VARCHAR(50) DEFAULT 'bi-award',
                color VARCHAR(20) DEFAULT '#7c3aed',
                condition_type VARCHAR(50) NOT NULL,
                condition_value INTEGER,
                test_id INTEGER REFERENCES test(id),
                created_at DATETIME
            )""",
            """CREATE TABLE IF NOT EXISTS lesson (
                id INTEGER PRIMARY KEY,
                teacher_id INTEGER NOT NULL REFERENCES user(id),
                title VARCHAR(200) NOT NULL,
                description VARCHAR(400) DEFAULT '',
                level VARCHAR(10) DEFAULT 'A1',
                category VARCHAR(50) DEFAULT 'grammar',
                content TEXT DEFAULT '',
                is_published BOOLEAN DEFAULT 0,
                created_at DATETIME
            )""",
        ]:
            try:
                conn.execute(db.text(sql))
                conn.commit()
            except Exception:
                pass

        # SQLite doesn't support "ADD COLUMN IF NOT EXISTS" — add missing columns manually
        if db.engine.dialect.name == "sqlite":
            cols = {row[1] for row in conn.execute(db.text("PRAGMA table_info(test)"))}
            sqlite_cols = {
                "category": "ALTER TABLE test ADD COLUMN category VARCHAR(50) DEFAULT 'mixed'",
                "time_limit": "ALTER TABLE test ADD COLUMN time_limit INTEGER",
                "passage": "ALTER TABLE test ADD COLUMN passage TEXT",
                "audio_filename": "ALTER TABLE test ADD COLUMN audio_filename VARCHAR(200)",
                "audio_data": "ALTER TABLE test ADD COLUMN audio_data BLOB",
                "audio_mimetype": "ALTER TABLE test ADD COLUMN audio_mimetype VARCHAR(60)",
                "allow_retake": "ALTER TABLE test ADD COLUMN allow_retake BOOLEAN DEFAULT 1",
            }
            for col, ddl in sqlite_cols.items():
                if col not in cols:
                    try:
                        conn.execute(db.text(ddl))
                        conn.commit()
                    except Exception:
                        pass

    if not User.query.filter_by(username="admin").first():
        admin = User(username="admin", email="admin@englishhub.local", role="admin")
        admin.set_password("admin")
        db.session.add(admin)
        db.session.commit()


if __name__ == "__main__":
    app.run(debug=True, port=5000)
